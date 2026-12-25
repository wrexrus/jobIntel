"""Check orchestration without fetching pages, writing logs or loading data."""

from unittest.mock import Mock, call

import pytest

import pipeline


@pytest.fixture
def stages(monkeypatch):
    stages = Mock()
    monkeypatch.setattr(pipeline, "setup_logging", stages.setup_logging)
    monkeypatch.setattr(pipeline, "extract_jobs", stages.extract_jobs)
    monkeypatch.setattr(pipeline, "load_runs", stages.load_runs)
    monkeypatch.setattr(pipeline, "run_processing", stages.run_processing)
    return stages


def test_success_processes_after_ingestion(stages):
    stages.load_runs.return_value = 0

    assert pipeline.main() == 0
    assert stages.mock_calls == [
        call.setup_logging(), call.extract_jobs(), call.load_runs(commit=True),
        call.run_processing(commit=True),
    ]


def test_ingestion_issues_skip_processing(stages, caplog):
    stages.load_runs.return_value = 1

    assert pipeline.main() == 1
    assert "Ingestion needs attention. Processing skipped." in caplog.messages
    assert stages.mock_calls == [
        call.setup_logging(), call.extract_jobs(), call.load_runs(commit=True)
    ]


def test_extraction_failure_skips_loading(stages, caplog):
    stages.extract_jobs.side_effect = TimeoutError("API timed out")

    assert pipeline.main() == 1
    assert stages.mock_calls == [call.setup_logging(), call.extract_jobs()]
    assert "Extraction failed. Loading skipped." in caplog.messages


def test_loader_exception_does_not_repeat_extraction(stages, caplog):
    stages.load_runs.side_effect = ConnectionError("Database unavailable")

    assert pipeline.main() == 1
    assert stages.mock_calls == [
        call.setup_logging(), call.extract_jobs(), call.load_runs(commit=True)
    ]
    assert "Loading stopped. Check pending snapshots before retrying." in caplog.messages


def test_processing_failure_reports_retry_without_refetching(stages, caplog):
    stages.load_runs.return_value = 0
    stages.run_processing.side_effect = ValueError("Skill mismatch")

    assert pipeline.main() == 1
    assert stages.mock_calls == [
        call.setup_logging(), call.extract_jobs(), call.load_runs(commit=True),
        call.run_processing(commit=True),
    ]
    assert "python -m database.process --commit" in caplog.text
