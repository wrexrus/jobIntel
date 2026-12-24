"""Offline loader checks using synthetic Arbeitnow snapshots."""

import json
from datetime import datetime, timezone

import pytest

from database.load import checksum, prepare_jobs, stop_reason, validate_job


@pytest.fixture
def job():
    return {
        "slug": "engineer",
        "company_name": "Example",
        "title": "Engineer",
        "description": "Build pipelines",
        "url": "https://example.org/jobs/engineer",
        "remote": False,
        "tags": ["Python"],
        "job_types": [],
        "created_at": 1704067200,
    }


@pytest.fixture
def snapshot(tmp_path):
    directory = tmp_path / "20261224T104209791550Z"
    directory.mkdir()
    return directory


def write_page(directory, number, records, next_url=None):
    path = directory / f"page-{number:03d}.json"
    page = {"data": records, "links": {"next": next_url}}
    path.write_text(json.dumps(page), encoding="utf-8")
    return path


@pytest.mark.parametrize("field", [
    "slug", "company_name", "title", "description", "url",
    "remote", "tags", "job_types", "created_at",
])
def test_missing_required_field(job, field):
    del job[field]
    with pytest.raises(ValueError, match=field):
        validate_job(job)


@pytest.mark.parametrize("field, value", [
    ("slug", "  "), ("company_name", None), ("title", 42),
    ("description", ""), ("url", " "), ("location", []),
    ("remote", 1), ("tags", "Python"), ("job_types", ["full-time", None]),
    ("created_at", True), ("created_at", "1704067200"), ("created_at", 10**30),
])
def test_invalid_field(job, field, value):
    with pytest.raises(ValueError, match=field):
        validate_job({**job, field: value})


@pytest.mark.parametrize("location, expected", [(None, None), ("  ", None), (" Berlin ", "Berlin")])
def test_normalization_preserves_raw_data(snapshot, job, location, expected):
    job["location"] = location
    write_page(snapshot, 1, [job])
    run = prepare_jobs(snapshot)
    prepared = run.jobs["engineer"]
    assert prepared.location == expected
    assert prepared.raw_data == job
    assert prepared.source_created_at == datetime(2024, 1, 1, tzinfo=timezone.utc)
    assert run.observed_at == datetime(2026, 12, 24, 10, 42, 9, 791550, tzinfo=timezone.utc)


def test_invalid_rows_logged_and_later_valid_copy_kept(snapshot, job, caplog):
    write_page(snapshot, 1, [None, {**job, "title": ""}, job])
    run = prepare_jobs(snapshot)
    assert (run.total_records, run.rejected, len(run.jobs)) == (3, 2, 1)
    saved = run.jobs["engineer"]
    assert saved.record_position == 3
    assert saved.location is None
    assert not saved.has_conflict
    assert "page-001.json row 1 skipped: expected a job object" in caplog.text
    assert "page-001.json row 2 skipped: missing or blank title" in caplog.text


@pytest.mark.parametrize("changed", [False, True])
def test_first_copy_wins_across_pages(snapshot, job, changed):
    duplicate = {**job, "title": "Senior Engineer"} if changed else job
    write_page(snapshot, 2, [duplicate, job])
    write_page(snapshot, 1, [job], "page2")
    run = prepare_jobs(snapshot)
    assert (run.total_records, run.rejected, len(run.jobs)) == (3, 0, 1)
    saved = run.jobs["engineer"]
    assert saved.raw_data == job
    assert (saved.page_number, saved.record_position) == (1, 1)
    assert saved.has_conflict is changed


def test_broken_json_stops_preparation(snapshot, job):
    write_page(snapshot, 1, [job], "page2")
    (snapshot / "page-002.json").write_text('{"data":', encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        prepare_jobs(snapshot)


@pytest.mark.parametrize("page", [[], {}, {"data": {}}])
def test_invalid_page_shape(snapshot, page):
    (snapshot / "page-001.json").write_text(json.dumps(page), encoding="utf-8")
    with pytest.raises(ValueError, match="requires a data list"):
        prepare_jobs(snapshot)


def test_missing_pages(snapshot):
    with pytest.raises(ValueError, match="no page files"):
        prepare_jobs(snapshot)
    write_page(snapshot, 1, [], "page2")
    write_page(snapshot, 3, [])
    with pytest.raises(ValueError, match="expected page 2"):
        prepare_jobs(snapshot)


def test_unfinished_snapshot_vs_end_of_pages(snapshot):
    write_page(snapshot, 1, [], "page2")
    with pytest.raises(ValueError, match="Unfinished snapshot"):
        stop_reason(snapshot)
    write_page(snapshot, 2, [])
    assert stop_reason(snapshot) == "end_of_pages"


def test_page_limit_with_more_results(snapshot):
    for number in range(1, 6):
        write_page(snapshot, number, [], f"page{number + 1}")
    assert stop_reason(snapshot) == "page_limit"


def test_checksum_tracks_page_content_and_names_only(snapshot, job):
    page = write_page(snapshot, 1, [job])
    original = checksum(snapshot)
    (snapshot / "notes.txt").write_text("ignored", encoding="utf-8")
    assert checksum(snapshot) == original
    write_page(snapshot, 1, [{**job, "remote": True}])
    assert checksum(snapshot) != original
    write_page(snapshot, 1, [job])
    assert checksum(snapshot) == original
    page.rename(snapshot / "page-002.json")
    assert checksum(snapshot) != original
