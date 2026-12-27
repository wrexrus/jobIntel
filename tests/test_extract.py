import json
import logging
import re
import shutil
import subprocess
import sys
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


def page(data, next_url=None):
    return {"data": data, "links": {"next": next_url}}


@pytest.fixture
def pages(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(extract, "RAW_DATA_DIR", tmp_path)
    caplog.set_level(logging.INFO, logger=extract.logger.name)
    with patch.object(extract, "fetch_jobs", return_value=page([1])) as fetch:
        yield fetch


def test_pages_saved_in_order(pages, tmp_path):
    responses = [page([1, 2], "second"), page([3, 4], "third"), page([5])]
    pages.side_effect = responses
    extract.extract_jobs()
    assert pages.call_args_list == [call(extract.API_URL), call("second"), call("third")]
    folder, = tmp_path.iterdir()
    files = sorted(folder.iterdir())
    assert [f.name for f in files] == ["page-001.json", "page-002.json", "page-003.json"]
    assert [json.loads(f.read_text(encoding="utf-8")) for f in files] == responses


def test_null_next_ends_run(pages, caplog):
    extract.extract_jobs()
    pages.assert_called_once_with(extract.API_URL)
    assert "All available pages fetched." in caplog.messages


def test_stop_at_five_pages(pages, tmp_path):
    pages.side_effect = [page([i], f"page-{i+1}") for i in range(1, 6)]
    extract.extract_jobs()
    assert pages.call_count == 5
    assert len(list(tmp_path.glob("*/*.json"))) == 5


def test_cycle_stops_before_repeated_request(pages):
    pages.side_effect = [page([1], "second"), page([2], extract.API_URL)]
    with pytest.raises(RuntimeError, match="Repeated pagination URL"):
        extract.extract_jobs()
    assert pages.call_count == 2


def test_invalid_data_rejected_before_save(pages, tmp_path):
    pages.return_value = page("invalid")
    with pytest.raises(ValueError, match="Expected 'data' to be a list"):
        extract.extract_jobs()
    assert not list(tmp_path.rglob("*.json"))


def test_empty_page_still_follows_next(pages, tmp_path):
    pages.side_effect = [page([], "second"), page([1])]
    extract.extract_jobs()
    first, second = sorted(tmp_path.glob("*/*.json"))
    assert json.loads(first.read_text()) == page([], "second")
    assert json.loads(second.read_text()) == page([1])


def test_failure_preserves_previous_page(pages, tmp_path):
    pages.side_effect = [page([1], "second"), requests.Timeout()]
    with pytest.raises(requests.Timeout):
        extract.extract_jobs()
    saved, = tmp_path.glob("*/*.json")
    assert json.loads(saved.read_text()) == page([1], "second")


def test_retry_publishes_only_complete_snapshot(pages, tmp_path, monkeypatch):
    from database import load

    monkeypatch.setattr(load, "RAW_DIR", tmp_path)
    pages.side_effect = [page([1], "second"), requests.Timeout(), page([2])]
    with pytest.raises(requests.Timeout):
        extract.extract_jobs()
    assert load.snapshot_directories() == []
    extract.extract_jobs()
    completed, = load.snapshot_directories()
    datetime.strptime(completed.name, "%Y%m%dT%H%M%S%fZ")
    assert load.read_json_file(completed / "page-001.json") == [2]
    partial, = tmp_path.glob(".partial-*")
    assert load.read_json_file(partial / "page-001.json") == [1]


def test_interrupted_save_is_invisible_to_loader(pages, tmp_path, monkeypatch):
    from database import load

    monkeypatch.setattr(load, "RAW_DIR", tmp_path)
    with patch.object(extract, "save_raw_data", side_effect=KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            extract.extract_jobs()
    assert load.snapshot_directories() == []


def test_start_log(pages, caplog):
    extract.extract_jobs()
    assert (extract.logger.name, logging.INFO, "Extraction started") in caplog.record_tuples


def test_saved_count_log(pages, caplog):
    pages.return_value = page([1, 2])
    extract.extract_jobs()
    message = "Saved 2 jobs to page-001.json"
    assert (extract.logger.name, logging.INFO, message) in caplog.record_tuples


def test_timeout_warning(api, caplog):
    get, sleep = api
    get.side_effect = [requests.Timeout(), response(200)]
    extract.fetch_jobs(extract.API_URL)
    sleep.assert_called_once_with(2)
    message = "Timeout. Retrying in 2.0 seconds (1/3)"
    assert (extract.logger.name, logging.WARNING, message) in caplog.record_tuples


def test_completion_summary(pages, caplog):
    pages.side_effect = [page([1], "second"), page([2, 3])]
    extract.extract_jobs()
    assert "Extraction completed" in caplog.messages
    assert "Total pages fetched: 2" in caplog.messages
    assert "Total job records fetched: 3" in caplog.messages
    assert re.search(r"Extraction duration: \d+\.\d{2} seconds", caplog.text)


def test_limit_log_distinguishes_partial_run(pages, caplog):
    pages.side_effect = [page([i], f"page-{i+1}") for i in range(1, 6)]
    extract.extract_jobs()
    assert "Page limit of 5 reached. More pages available." in caplog.messages
    assert "All available pages fetched." not in caplog.messages


@pytest.fixture
def run_cli(tmp_path):
    # Copy the entry point so its __file__-relative data and logs stay in tmp_path.
    script = tmp_path / "ingestion" / "extract.py"
    script.parent.mkdir()
    shutil.copyfile(extract.__file__, script)
    driver = """
import runpy, sys
from unittest.mock import patch
import requests

result = requests.Response()
result.status_code = int(sys.argv[1])
result._content = b'{"data": [], "links": {"next": null}}'
with patch("requests.get", return_value=result):
    runpy.run_path("ingestion/extract.py", run_name="__main__")
"""

    def run(status):
        return subprocess.run(
            [sys.executable, "-c", driver, str(status)],
            cwd=tmp_path, capture_output=True, text=True, timeout=30,
        )

    return run


def test_cli_failure_logs_traceback(run_cli, tmp_path):
    result = run_cli(404)
    assert result.returncode == 1
    log = (tmp_path / "logs/extraction.log").read_text(encoding="utf-8")
    assert "ERROR | Extraction failed." in log
    assert "Traceback" in log and "HTTPError: 404" in log
    assert "Extraction completed" not in log


def test_cli_appends_logs(run_cli, tmp_path):
    log = tmp_path / "logs/extraction.log"
    assert run_cli(200).returncode == 0
    first = log.read_text(encoding="utf-8")
    assert "Extraction completed" in first
    assert run_cli(200).returncode == 0
    combined = log.read_text(encoding="utf-8")
    assert combined.startswith(first)
    assert combined.count("Extraction completed") == 2
