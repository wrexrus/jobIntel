"""Offline checks for the skill pair endpoint."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from psycopg.errors import QueryCanceled

from backend.main import app

URL = "/api/v1/skill-combinations"


@pytest.fixture
def api():
    pool = MagicMock()
    cursor = pool.connection.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = []
    with patch("backend.main.create_pool", return_value=pool), TestClient(app) as client:
        yield client, cursor


def test_default_pairs(api):
    client, cursor = api
    row = dict(skill_a_id=1, skill_a_name="Python", skill_b_id=2,
               skill_b_name="SQL", jobs=25, demand_pct=2.5)
    cursor.fetchall.return_value = [row]
    assert client.get(URL).json() == [row]
    query, params = cursor.execute.call_args.args
    assert params == {"skill": None, "minimum": 1, "limit": 10}
    assert 'ORDER BY "jobs" DESC' in query.as_string()
    assert 'm."total_jobs"' in query.as_string()


@pytest.mark.parametrize("key", ["jobs", "demand_pct", "skill_a_name", "skill_b_name"])
def test_filtered_pairs(api, key):
    client, cursor = api
    response = client.get(URL, params=dict(skill=" C++ ", min_jobs=3, limit=100,
                                          deduplicated=True, sort_by=key, order="asc"))
    assert response.json() == []
    query, params = cursor.execute.call_args.args
    assert params == {"skill": "C++", "minimum": 3, "limit": 100}
    statement = query.as_string()
    assert f'ORDER BY "{key}" ASC' in statement
    assert 'p."deduplicated_jobs"' in statement and 'm."deduplicated_jobs"' in statement
    assert "C++" not in statement


@pytest.mark.parametrize("params", [
    {"limit": 0}, {"limit": 101}, {"min_jobs": 0}, {"skill": "   "},
    {"skill": "x" * 101}, {"sort_by": "jobs desc"}, {"order": "bad"}, {"deduplicated": "bad"},
])
def test_invalid_options(api, params):
    client, cursor = api
    assert client.get(URL, params=params).status_code == 422
    cursor.execute.assert_not_called()


def test_failure_and_recovery(api):
    client, cursor = api
    cursor.execute.side_effect = QueryCanceled("private detail")
    response = client.get(URL)
    assert response.status_code == 503
    assert response.json() == {"error": {"code": "ANALYTICS_UNAVAILABLE", "message": "Analytics unavailable"}}
    cursor.execute.side_effect = None
    assert client.get(URL).status_code == 200
