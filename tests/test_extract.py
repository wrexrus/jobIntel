import json
from datetime import datetime, timezone
from unittest.mock import call, patch

import pytest
import requests

from ingestion import extract
from ingestion.extract import get_retry_delay


@pytest.mark.parametrize(
    "attempt, retry_after, expected_delay",
    [
        (0, None, 2),
        (1, None, 4),
        (2, None, 8),
        (0, "60", 60),
        (1, "2", 4),
        (0, "invalid", 2),
    ],
)
def test_retry_delay(attempt, retry_after, expected_delay):
    assert get_retry_delay(attempt, retry_after) == expected_delay


def test_retry_after_http_date():
    with patch.object(extract, "datetime") as clock:
        clock.now.return_value = datetime(2026, 12, 18, 12, 59, tzinfo=timezone.utc)
        assert get_retry_delay(0, "Fri, 18 Dec 2026 13:00:00 GMT") == 60


@pytest.fixture
def api():
    with patch("ingestion.extract.requests.get") as get, patch("ingestion.extract.time.sleep") as sleep:
        yield get, sleep


def response(status, retry_after=None):
    result = requests.Response()
    result.status_code = status
    result._content = b'{"data": [{"title": "Data Engineer"}]}'
    if retry_after is not None:
        result.headers["Retry-After"] = retry_after
    return result


def test_fetch_jobs_success(api):
    get, sleep = api
    get.return_value = response(200)
    assert extract.fetch_jobs(extract.API_URL) == {"data": [{"title": "Data Engineer"}]}
    get.assert_called_once_with(extract.API_URL, timeout=30)
    sleep.assert_not_called()


@pytest.mark.parametrize(
    "failure, delay",
    [(requests.Timeout(), 2), (response(429, "60"), 60), (response(503), 2)],
    ids=["timeout", "rate-limit", "unavailable"],
)
def test_retry_same_page(api, failure, delay):
    get, sleep = api
    url = extract.API_URL + "?page=2"
    get.side_effect = [failure, response(200)]
    assert extract.fetch_jobs(url)["data"][0]["title"] == "Data Engineer"
    assert get.call_args_list == [call(url, timeout=30)] * 2
    sleep.assert_called_once_with(delay)


def test_connection_retries_exhausted(api):
    get, sleep = api
    get.side_effect = requests.ConnectionError("offline")
    with pytest.raises(requests.ConnectionError, match="offline"):
        extract.fetch_jobs(extract.API_URL)
    assert get.call_count == 4
    assert sleep.call_args_list == [call(2), call(4), call(8)]


@pytest.mark.parametrize(
    "failure, expected",
    [(response(404), requests.HTTPError),
     (requests.exceptions.SSLError(), requests.exceptions.SSLError)],
    ids=["missing", "ssl"],
)
def test_fail_without_retry(api, failure, expected):
    get, sleep = api
    get.side_effect = [failure]
    with pytest.raises(expected):
        extract.fetch_jobs(extract.API_URL)
    get.assert_called_once()
    sleep.assert_not_called()


def test_invalid_json(api):
    get, sleep = api
    get.return_value = response(200)
    get.return_value._content = b"invalid"
    with pytest.raises(requests.exceptions.JSONDecodeError):
        extract.fetch_jobs(extract.API_URL)
    get.assert_called_once()
    sleep.assert_not_called()


def test_create_run_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(extract, "RAW_DATA_DIR", tmp_path / "raw")
    folder = extract.create_run_directory()
    assert folder.is_dir() and folder.parent == tmp_path / "raw"
    datetime.strptime(folder.name, "%Y%m%dT%H%M%S%fZ")


def test_save_json(tmp_path):
    path = extract.save_raw_data({"data": []}, tmp_path, 1)
    assert path.is_file()
    assert json.loads(path.read_text(encoding="utf-8")) == {"data": []}


def test_page_filename(tmp_path):
    assert extract.save_raw_data({}, tmp_path, 12) == tmp_path / "page-012.json"


def test_preserve_response(tmp_path):
    page = {"data": [{"id": 1}], "links": {"next": None}, "meta": {"current_page": 1}}
    path = extract.save_raw_data(page, tmp_path, 1)
    assert json.loads(path.read_text(encoding="utf-8")) == page


def test_prevent_overwrite(tmp_path):
    path = extract.save_raw_data({"data": [1]}, tmp_path, 1)
    original = path.read_bytes()
    with pytest.raises(FileExistsError):
        extract.save_raw_data({"data": []}, tmp_path, 1)
    assert path.read_bytes() == original


def test_unicode_storage(tmp_path):
    path = extract.save_raw_data({"location": "München"}, tmp_path, 1)
    assert "München" in path.read_text(encoding="utf-8")
