"""Offline checks of the market overview HTTP contract."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from psycopg.errors import InsufficientPrivilege
from psycopg_pool import PoolTimeout

from backend.main import app

URL = "/api/v1/overview"
COUNTS = {
    "total_jobs": 9, "deduplicated_jobs": 7,
    "total_companies": 5, "deduplicated_companies": 4,
    "total_skills": 12, "deduplicated_skills": 10,
}


@pytest.fixture
def api():
    pool = MagicMock()
    conn = pool.connection.return_value.__enter__.return_value
    with patch("backend.main.create_pool", return_value=pool), TestClient(app) as client:
        yield client, pool, conn.cursor.return_value.__enter__.return_value


@pytest.mark.parametrize("counts", [COUNTS, dict.fromkeys(COUNTS, 0)])
def test_overview(api, counts):
    client, pool, cursor = api
    cursor.fetchall.return_value = [counts]
    response = client.get(URL)
    assert response.status_code == 200
    assert response.json() == counts
    assert "analytics.mart_market_overview" in cursor.execute.call_args.args[0]
    pool.connection.return_value.__exit__.assert_called_once()


@pytest.mark.parametrize("rows", [[], [COUNTS, COUNTS]])
def test_requires_one_summary_row(api, rows):
    client, _, cursor = api
    cursor.fetchall.return_value = rows
    assert client.get(URL).status_code == 503


@pytest.mark.parametrize("failure", ["pool", "query"])
def test_unavailable_and_recovery(api, failure, caplog):
    client, pool, cursor = api
    if failure == "pool":
        pool.connection.side_effect = PoolTimeout("private detail")
    else:
        cursor.execute.side_effect = InsufficientPrivilege("private detail")
    response = client.get(URL)
    assert response.status_code == 503
    assert response.json() == {"error": {"code": "ANALYTICS_UNAVAILABLE", "message": "Analytics unavailable"}}
    assert "private detail" not in caplog.text
    pool.connection.side_effect = cursor.execute.side_effect = None
    cursor.fetchall.return_value = [COUNTS]
    assert client.get(URL).json() == COUNTS
