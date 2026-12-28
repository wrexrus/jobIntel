"""Offline HTTP checks for skill rankings."""

from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from psycopg.errors import QueryCanceled

from backend.main import app

URL = "/api/v1/skills"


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
    cursor.fetchall.return_value = [
        dict(skill_id=1, skill_name="SQL", jobs=7, demand_pct=Decimal("12.50"))
    ]
    response = client.get(URL)
    assert response.status_code == 200
    assert response.json() == [dict(skill_id=1, skill_name="SQL", jobs=7, demand_pct=12.5)]
    query, params = cursor.execute.call_args.args
    assert params == (10,)
    assert '"total_jobs" AS jobs, "demand_pct" AS demand_pct' in query.as_string()
    assert 'ORDER BY "jobs" DESC, skill_name ASC, skill_id ASC' in query.as_string()


@pytest.mark.parametrize("key", ["jobs", "skill_name", "demand_pct"])
def test_deduplicated_ranking(api, key):
    client, cursor = api
    response = client.get(URL, params=dict(limit=1, sort_by=key, order="asc", deduplicated=True))
    assert response.json() == []
    query, params = cursor.execute.call_args.args
    assert params == (1,)
    assert '"deduplicated_jobs" AS jobs, "deduplicated_demand_pct" AS demand_pct' in query.as_string()
    assert f'ORDER BY "{key}" ASC' in query.as_string()


@pytest.mark.parametrize("params", [
    {"limit": 0}, {"limit": 101}, {"limit": "bad"}, {"order": "random"},
    {"sort_by": "jobs desc"}, {"deduplicated": "invalid"},
])
def test_invalid_options(api, params):
    client, cursor = api
    assert client.get(URL, params=params).status_code == 422
    cursor.execute.assert_not_called()


def test_timeout_and_recovery(api):
    client, cursor = api
    cursor.execute.side_effect = QueryCanceled("private detail")
    response = client.get(URL)
    assert response.status_code == 503
    assert response.json() == {"error": {"code": "ANALYTICS_UNAVAILABLE", "message": "Analytics unavailable"}}
    cursor.execute.side_effect = None
    assert client.get(URL).status_code == 200
