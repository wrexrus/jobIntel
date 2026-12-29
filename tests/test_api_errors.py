"""Cross-route error responses and the reporting view readiness contract."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.routes.health import CHECK_MARTS


@pytest.fixture
def api():
    pool = MagicMock()
    with patch("backend.main.create_pool", return_value=pool):
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, pool


def test_seven_views():
    names = {token for token in CHECK_MARTS.split() if token.startswith("analytics.")}
    assert names == {"analytics.mart_" + name for name in (
        "market_overview", "skill_demand", "skill_combinations", "company_hiring",
        "location_demand", "job_trends", "job_search",
    )}


@pytest.mark.parametrize("path,code", [
    ("jobs?start_date=2025-01-02&end_date=2025-01-01", "INVALID_DATE_RANGE"),
    ("trends?start_date=2025-01-02&end_date=2025-01-01", "INVALID_DATE_RANGE"),
    ("jobs?limit=1&page_size=2", "CONFLICTING_PAGE_SIZE"),
    ("companies?min_jobs=3&max_jobs=1", "INVALID_JOB_RANGE"),
    ("locations?min_jobs=3&max_jobs=1", "INVALID_JOB_RANGE"),
    ("jobs?page=private-value", "VALIDATION_ERROR"),
])
def test_validation(api, path, code):
    client, _ = api
    response = client.get("/api/v1/" + path)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["message"]
    assert "private-value" not in response.text


def test_routing_errors(api):
    client, _ = api
    missing = client.get("/api/v1/missing")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "NOT_FOUND"
    method = client.post("/api/v1/jobs")
    assert method.status_code == 405 and method.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert "GET" in method.headers["allow"]


def test_unexpected_failure(api):
    client, pool = api
    pool.connection.side_effect = RuntimeError("private detail")
    response = client.get("/api/v1/jobs")
    assert response.status_code == 500
    assert response.json() == {"error": {"code": "INTERNAL_ERROR", "message": "Internal server error"}}


def test_openapi_error_models(api):
    client, _ = api
    for path, methods in client.get("/openapi.json").json()["paths"].items():
        operation = next(iter(methods.values()))
        responses = operation["responses"]
        expected = {"500"}
        if not path.endswith(("/health", "/metrics")):
            expected.add("503")
        if path.endswith("/resume"):
            expected.update({"413", "415", "422"})
        if operation.get("parameters") or operation.get("requestBody"):
            expected.add("422")
        for status in expected:
            schema = responses[status]["content"]["application/json"]["schema"]
            assert schema["$ref"].endswith("/ErrorResponse")
