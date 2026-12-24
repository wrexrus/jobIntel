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
    return stages


@pytest.mark.parametrize("status", [0, 1], ids=["success", "runs-need-attention"])
def test_pipeline_returns_loader_status(stages, status):
    stages.load_runs.return_value = status

    assert pipeline.main() == status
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
