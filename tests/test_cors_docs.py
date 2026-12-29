"""Browser access and generated API documentation checks."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.main import app

LOCAL = "http://localhost:5173"


@pytest.fixture
def api():
    pool = MagicMock()
    with patch("backend.main.create_pool", return_value=pool):
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, pool


@pytest.mark.parametrize("origin", [LOCAL, "http://127.0.0.1:5173"])
def test_vite_access(api, origin):
    client, pool = api
    pool.connection.side_effect = RuntimeError("private")
    for path, status in [("health", 200), ("missing", 404), ("overview", 500)]:
        response = client.get("/api/v1/" + path, headers={"Origin": origin})
        assert response.status_code == status
        assert response.headers["access-control-allow-origin"] == origin
        assert "access-control-allow-credentials" not in response.headers
        assert "private" not in response.text


@pytest.mark.parametrize("origin,method,status", [
    (LOCAL, "GET", 200), (LOCAL, "POST", 200),
    ("http://localhost:5174", "GET", 400), ("https://example.org", "GET", 400),
])
def test_preflight(api, origin, method, status):
    client, _ = api
    response = client.options("/api/v1/jobs", headers={
        "Origin": origin, "Access-Control-Request-Method": method,
    })
    assert response.status_code == status
    assert response.headers["access-control-allow-methods"] == "GET, POST"


def test_other_origins_cannot_read_responses(api):
    client, pool = api
    pool.connection.side_effect = RuntimeError("private")
    for path in ("health", "overview"):
        response = client.get("/api/v1/" + path, headers={"Origin": "https://example.org"})
        assert "access-control-allow-origin" not in response.headers


def test_documentation(api):
    client, _ = api
    for url in ("/docs", "/redoc"):
        assert client.get(url).status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert len(paths) == 13
    for methods in paths.values():
        operation = next(iter(methods.values()))
        assert operation["description"]
        assert operation["responses"]["200"]["content"]["application/json"]["example"]
        for param in operation.get("parameters", []):
            assert param["description"], param["name"]
