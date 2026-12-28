"""Exercise the HTTP contract without opening a PostgreSQL connection."""

from unittest.mock import MagicMock, patch

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg_pool import PoolClosed, PoolTimeout

from backend.main import app
from backend.routes.health import CHECK_MARTS


@pytest.fixture
def api():
    pool = MagicMock()
    with patch("backend.main.create_pool", return_value=pool), TestClient(app) as client:
        yield client, pool


def test_ready(api):
    client, pool = api
    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    assert response.headers["cache-control"] == "no-store"
    pool.connection.return_value.__enter__.return_value.execute.assert_called_with(CHECK_MARTS)
    pool.connection.return_value.__exit__.assert_called_once()


@pytest.mark.parametrize("error", [PoolClosed, PoolTimeout, psycopg.OperationalError])
def test_unavailable_pool_and_recovery(api, error, caplog):
    client, pool = api
    pool.connection.side_effect = error("private-connection-detail")
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    pool.connection.assert_not_called()
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json() == {"error": {"code": "NOT_READY", "message": "Database not ready"}}
    assert "private-connection-detail" not in caplog.text
    pool.connection.side_effect = None
    assert client.get("/api/v1/ready").status_code == 200


@pytest.mark.parametrize("error", [
    psycopg.errors.InsufficientPrivilege, psycopg.errors.UndefinedTable,
    psycopg.errors.QueryCanceled,
])
def test_query_failure_returns_connection(api, error):
    client, pool = api
    context = pool.connection.return_value
    context.__enter__.return_value.execute.side_effect = [None, error("private-query-detail")]
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json() == {"error": {"code": "NOT_READY", "message": "Database not ready"}}
    context.__exit__.assert_called_once()
    assert context.__exit__.call_args.args[0] is error
