"""Run with JOBINTEL_INTEGRATION=1 and pytest -s for a private password prompt."""

import json
import os
from getpass import getpass
from unittest.mock import patch

import psycopg
import pytest

from database import load


def counts(cursor):
    return cursor.execute("""
        SELECT (SELECT count(*) FROM ingestion.extraction_runs),
               (SELECT count(*) FROM ingestion.jobs),
               (SELECT count(*) FROM ingestion.job_observations)
    """).fetchone()


@pytest.fixture(scope="module")
def connection():
    if os.getenv("JOBINTEL_INTEGRATION") != "1":
        pytest.skip("Set JOBINTEL_INTEGRATION=1 to use local PostgreSQL")
    with psycopg.connect(
        host="localhost", port=5432, dbname="jobintel_test", user="jobintel_test_user",
        password=getpass("Password for jobintel_test_user: "),
        autocommit=True, connect_timeout=10,
    ) as conn:
        identity = conn.execute("""
            SELECT current_database(), current_user, session_user,
                   has_database_privilege('jobintel', 'CONNECT')
        """).fetchone()
        if identity != ("jobintel_test", "jobintel_test_user", "jobintel_test_user", False):
            pytest.fail("Unsafe test connection")
        with conn.cursor() as cur:
            if counts(cur) != (0, 0, 0):
                pytest.fail("Expected empty test tables. Inspect before testing.")
        yield conn


@pytest.fixture
def db(connection):
    with connection.transaction(force_rollback=True), connection.cursor() as cur:
        yield cur
    with connection.cursor() as cur:
        assert counts(cur) == (0, 0, 0), "Test writes survived rollback"


@pytest.fixture
def job():
    return dict(slug="example", title="Engineer", company_name="Example",
                description="Original", remote=True, url="https://example.org",
                created_at=1704067200, tags=["Python"], job_types=[])


def snapshot(root, day, *rows):
    directory = root / f"202601{day:02d}T120000000000Z"
    directory.mkdir()
    (directory / "page-001.json").write_text(
        json.dumps({"data": rows, "links": {"next": None}}), encoding="utf-8"
    )
    return directory


def test_insert_and_replay(db, tmp_path, job):
    path = snapshot(tmp_path, 1, job)
    assert load.process_run(db, path) == "completed"
    assert load.process_run(db, path) == "skipped"
    assert counts(db) == (1, 1, 1)
    assert db.execute("""
        SELECT source_job_id, raw_data, load_status, source_checksum
        FROM ingestion.jobs JOIN ingestion.job_observations USING (job_id)
        JOIN ingestion.extraction_runs USING (run_id)
    """).fetchone() == ("example", job, "completed", load.checksum(path))


@pytest.mark.parametrize("order", [(1, 2), (2, 1)])
def test_upsert_preserves_history(db, tmp_path, job, order):
    paths = {1: snapshot(tmp_path, 1, job),
             2: snapshot(tmp_path, 2, {**job, "description": "Updated"})}
    for day in order:
        assert load.process_run(db, paths[day]) == "completed"
    assert counts(db) == (2, 1, 2)
    assert db.execute("""
        SELECT description, first_seen_at = min(observed_at), last_seen_at = max(observed_at),
               array_agg(raw_data->>'description' ORDER BY observed_at)
        FROM ingestion.jobs JOIN ingestion.job_observations USING (job_id)
        GROUP BY job_id, description, first_seen_at, last_seen_at
    """).fetchone() == ("Updated", True, True, ["Original", "Updated"])


def test_conflict_keeps_first(db, tmp_path, job):
    path = snapshot(tmp_path, 1, job, job, {**job, "title": "Other"})
    assert load.process_run(db, path) == "completed"
    assert counts(db) == (1, 1, 1)
    assert db.execute("""
        SELECT duplicate_records, conflict_records, has_conflict, raw_data
        FROM ingestion.extraction_runs JOIN ingestion.job_observations USING (run_id)
    """).fetchone() == (2, 1, True, job)


def test_modified_snapshot_blocked(db, tmp_path, job):
    path = snapshot(tmp_path, 1, job)
    assert load.process_run(db, path) == "completed"
    original = load.checksum(path)
    (path / "page-001.json").write_text("{}", encoding="utf-8")
    assert load.process_run(db, path) == "modified"
    assert counts(db) == (1, 1, 1)
    assert db.execute("SELECT source_checksum FROM ingestion.extraction_runs").fetchone() == (original,)


def test_bad_jsonb_row_isolated_by_savepoint(db, tmp_path, job):
    # PostgreSQL JSONB rejects a null character even in an extra source field.
    bad = {**job, "slug": "bad", "extra": "\x00"}
    path = snapshot(tmp_path, 1, job, bad, {**job, "slug": "last"})
    assert load.process_run(db, path) == "partial"
    assert load.process_run(db, path) == "partial"
    assert counts(db) == (1, 2, 2)
    assert db.execute("SELECT source_job_id FROM ingestion.jobs ORDER BY 1").fetchall() == [
        ("example",), ("last",)
    ]
    assert db.execute("""
        SELECT loaded_records, rejected_records FROM ingestion.extraction_runs
    """).fetchone() == (2, 1)


def test_failure_rolls_back_upsert_then_retries(db, tmp_path, job):
    assert load.process_run(db, snapshot(tmp_path, 1, job)) == "completed"
    path = snapshot(tmp_path, 2, {**job, "description": "Updated"})
    with patch.object(load, "reconcile", side_effect=ValueError("forced mismatch")) as check:
        assert load.process_run(db, path) == "failed"
        check.assert_called_once()
    assert counts(db) == (2, 1, 1)
    assert db.execute("SELECT description FROM ingestion.jobs").fetchone() == ("Original",)
    assert db.execute("""
        SELECT load_status FROM ingestion.extraction_runs WHERE source_run_id = %s
    """, (path.name,)).fetchone() == ("failed",)
    assert load.process_run(db, path) == "completed"
    assert counts(db) == (2, 1, 2)
    assert db.execute("SELECT description FROM ingestion.jobs").fetchone() == ("Updated",)


def test_unique_observation_constraint(db, tmp_path, job):
    assert load.process_run(db, snapshot(tmp_path, 1, job)) == "completed"
    with pytest.raises(psycopg.errors.UniqueViolation), db.connection.transaction():
        db.execute("""
            INSERT INTO ingestion.job_observations
                (job_id, run_id, observed_at, raw_data, page_number, record_position)
            SELECT job_id, run_id, observed_at, raw_data, page_number, record_position
            FROM ingestion.job_observations
        """)
    assert counts(db) == (1, 1, 1)
