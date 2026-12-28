"""Offline checks for location rankings."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from psycopg.errors import QueryCanceled

from backend.main import app

URL = "/api/v1/locations"


@pytest.fixture
def api():
    pool = MagicMock()
    conn = pool.connection.return_value.__enter__.return_value
    cursor = conn.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = []
    with patch("backend.main.create_pool", return_value=pool), TestClient(app) as client:
        yield client, cursor


def test_default_ranking(api):
    client, cursor = api
    rows = [{"location": "Example", "jobs": 4}]
    cursor.fetchall.return_value = rows
    response = client.get(URL)
    assert response.status_code == 200
    assert response.json() == rows
    query, params = cursor.execute.call_args.args
    assert params == {"search": None, "unknown": False, "minimum": 1, "maximum": None, "limit": 10}
    assert '"total_jobs" AS jobs' in query.as_string()
    assert 'ORDER BY "jobs" DESC NULLS LAST, location ASC' in query.as_string()


def test_literal_search_and_deduplicated_bounds(api):
    client, cursor = api
    response = client.get(URL, params=dict(search=" O'Neil_% ", min_jobs=3, max_jobs=3,
                                          limit=100, sort_by="location", order="asc",
                                          deduplicated=True))
    assert response.json() == []
    query, params = cursor.execute.call_args.args
    assert params == {"search": "O'Neil_%", "unknown": False, "minimum": 3, "maximum": 3, "limit": 100}
    statement = query.as_string()
    assert "O'Neil" not in statement
    assert '"deduplicated_jobs" AS jobs' in statement
    assert '"total_jobs"' not in statement
    assert 'ORDER BY "location" ASC' in statement


@pytest.mark.parametrize("params", [
    {"limit": 0}, {"limit": 101}, {"min_jobs": 0}, {"max_jobs": 0},
    {"min_jobs": 3, "max_jobs": 2}, {"search": "  "}, {"search": "x" * 101},
    {"include_unknown": "invalid"}, {"order": "random"}, {"sort_by": "jobs desc"}, {"deduplicated": "invalid"},
])
def test_invalid_options(api, params):
    client, cursor = api
    assert client.get(URL, params=params).status_code == 422
    cursor.execute.assert_not_called()


def test_query_failure_and_recovery(api):
    client, cursor = api
    cursor.execute.side_effect = QueryCanceled("private detail")
    response = client.get(URL)
    assert response.status_code == 503
    assert response.json() == {"error": {"code": "ANALYTICS_UNAVAILABLE", "message": "Analytics unavailable"}}
    cursor.execute.side_effect = None
    assert client.get(URL).status_code == 200


def test_include_unknown(api):
    client, cursor = api
    cursor.fetchall.return_value = [{"location": None, "jobs": 8}]
    response = client.get(URL, params={"include_unknown": True})
    assert response.json() == [{"location": None, "jobs": 8}]
    assert cursor.execute.call_args.args[1]["unknown"] is True
