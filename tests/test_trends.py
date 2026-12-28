"""Offline HTTP checks for daily posting trends."""

from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from psycopg.errors import QueryCanceled

from backend.main import app

URL = "/api/v1/trends"


@pytest.fixture
def api():
    pool = MagicMock()
    conn = pool.connection.return_value.__enter__.return_value
    cursor = conn.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = []
    with patch("backend.main.create_pool", return_value=pool), TestClient(app) as client:
        yield client, cursor


def test_default_trends(api):
    client, cursor = api
    cursor.fetchall.return_value = [{"posted_date": date(2026, 12, 18), "jobs": 42}]
    response = client.get(URL)
    assert response.status_code == 200
    assert response.json() == [{"posted_date": "2026-12-18", "jobs": 42}]
    query, params = cursor.execute.call_args.args
    assert params == {"start": None, "end": None}
    assert '"total_jobs" AS jobs' in query.as_string()
    assert 'ORDER BY "posted_date" ASC' in query.as_string()


@pytest.mark.parametrize("start,end", [
    ("2026-12-18", None), (None, "2026-12-19"),
    ("2026-12-18", "2026-12-18"), ("2026-12-18", "2026-12-19"),
])
def test_filtered_ranking(api, start, end):
    client, cursor = api
    params = {"sort_by": "jobs", "order": "desc", "deduplicated": True}
    if start:
        params["start_date"] = start
    if end:
        params["end_date"] = end
    response = client.get(URL, params=params)
    assert response.json() == []
    query, bound = cursor.execute.call_args.args
    assert bound == {"start": start and date.fromisoformat(start),
                     "end": end and date.fromisoformat(end)}
    assert '"deduplicated_jobs" AS jobs' in query.as_string()
    assert 'ORDER BY "jobs" DESC, posted_date ASC' in query.as_string()


@pytest.mark.parametrize("params", [
    {"start_date": "2026-12-19", "end_date": "2026-12-18"},
    {"start_date": "2026-02-30"}, {"end_date": "bad"}, {"sort_by": "invalid"},
    {"order": "random"}, {"deduplicated": "bad"},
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
