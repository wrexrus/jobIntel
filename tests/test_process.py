from datetime import date, datetime
from unittest.mock import MagicMock

import pytest

from database import process


@pytest.fixture
def job():
    return dict(job_id=7, company_name="Example", title="DATA ENGINEER (m/f/d)",
                description="<p>Postgres / PostgreSQL</p>", location="London, UK",
                remote=False, tags=[], job_types=["Full time"],
                source_created_at=datetime.fromisoformat("2026-01-01T02:00:00+05:30"))


def test_prepare_maps_all_columns(job):
    batch = process.prepare([job])
    assert batch.jobs == [(7, "Data Engineer", "Example", "London", "Postgres / PostgreSQL",
                           date(2025, 12, 31), False, ["tags"], 7)]
    assert batch.mentions == {(7, "PostgreSQL")}


def test_group_members_retain_separate_links(job):
    batch = process.prepare([job, dict(job, job_id=5)])
    assert [(row[0], row[-1]) for row in batch.jobs] == [(5, 5), (7, 5)]
    assert batch.mentions == {(5, "PostgreSQL"), (7, "PostgreSQL")}


def test_missing_location_and_no_skills(job):
    batch = process.prepare([dict(job, location=None, description="Welcome")])
    assert batch.jobs[0][3] is None
    assert batch.jobs[0][7] == ["location", "tags"]
    assert not batch.mentions


def test_empty_cleaned_description_blocks_trial(job):
    with pytest.raises(ValueError, match="description"):
        process.prepare([dict(job, description="<br>")])


def test_wrong_database_stops_before_processing(monkeypatch):
    connection = MagicMock()
    monkeypatch.setattr(process, "get_connection", lambda: connection)
    conn = connection.__enter__.return_value
    cur = conn.cursor.return_value.__enter__.return_value
    cur.execute.return_value.fetchone.return_value = ("other", "jobintel_user")
    with pytest.raises(RuntimeError, match="Expected"):
        process.run_trial()
    conn.transaction.assert_called_once_with(force_rollback=True)
    cur.execute.assert_called_once_with("SELECT current_database(), current_user")


@pytest.mark.parametrize("commit, expected_id", [(False, -1), (True, 42)])
def test_skill_id_mode_and_link(commit, expected_id):
    cur = MagicMock()
    cur.rowcount = 0
    cur.fetchone.return_value = (42,)
    batch = process.Batch([], {(7, "Python")})
    assert process._sync(cur, batch, commit=commit) == 2
    sql, params = cur.execute.call_args_list[1].args
    if commit:
        assert "RETURNING skill_id" in sql
        assert params == ("Python",)
    else:
        assert "OVERRIDING SYSTEM VALUE" in sql
        assert params == (-1, "Python")
    assert cur.executemany.call_args.args[1] == [(7, expected_id)]


def test_failed_verification_exits_commit_transaction_with_error(monkeypatch, job):
    connection = MagicMock()
    monkeypatch.setattr(process, "get_connection", lambda: connection)
    conn = connection.__enter__.return_value
    cur = conn.cursor.return_value.__enter__.return_value
    cur.execute.return_value.fetchone.return_value = ("jobintel", "jobintel_user")
    cur.execute.return_value.fetchall.return_value = [job]
    monkeypatch.setattr(process, "_sync", MagicMock(return_value=1))
    monkeypatch.setattr(process, "_verify", MagicMock(side_effect=ValueError("Mismatch")))
    with pytest.raises(ValueError, match="Mismatch"):
        process.run_processing(commit=True)
    conn.transaction.assert_called_once_with(force_rollback=False)
    assert conn.transaction.return_value.__exit__.call_args.args[0] is ValueError
