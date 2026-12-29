"""Offline HTTP contract checks for job search."""

from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from psycopg.errors import QueryCanceled

from backend.main import app

URL = "/api/v1/jobs"


@pytest.fixture
def api():
    pool = MagicMock()
    conn = pool.connection.return_value.__enter__.return_value
    cursor = conn.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = {"total_jobs": 0, "items": None}
    with patch("backend.main.create_pool", return_value=pool), TestClient(app) as client:
        yield client, cursor


def test_preview(api):
    client, cursor = api
    row = dict(job_id=5, job_title="Engineer", company_name="Example", location=None,
               posted_date="2026-12-18", is_remote=True, is_duplicate=True,
               skills=[], description_preview="Short preview")
    cursor.fetchone.return_value = {"total_jobs": 1, "items": [dict(row, clean_description="private")]}
    assert client.get(URL).json() == dict(items=[row], page=1, page_size=20, total_jobs=1,
                                         total_pages=1, has_previous=False, has_next=False)
    query, params = cursor.execute.call_args.args
    query = query.as_string()
    assert 'ORDER BY "posted_date" DESC, job_id DESC' in query
    assert "description_preview" not in query.split("LIMIT %(limit)s")[0]
    assert "analytics.mart_job_search" in query and "clean_description" not in query
    assert params["limit"] == 20 and params["remote"] is None and not params["deduplicated"]


def test_combined_filters(api):
    client, cursor = api
    day = date(2026, 12, 18)
    response = client.get(URL, params=dict(
        search=" O'Neil_% ", title="Analyst", company="Example", location="London",
        skill="C++", remote=False, start_date=day, end_date=day, deduplicated=True, limit=100,
    ))
    assert response.status_code == 200
    assert response.json() == dict(items=[], page=1, page_size=100, total_jobs=0,
                                   total_pages=0, has_previous=False, has_next=False)
    query, params = cursor.execute.call_args.args
    assert "O'Neil" not in query.as_string()
    assert params == dict(search="O'Neil_%", title="Analyst", company="Example",
                          location="London", skill="C++", remote=False, start=day,
                          end=day, deduplicated=True, limit=100, offset=0)


@pytest.mark.parametrize("key", ["posted_date", "job_title", "company_name"])
@pytest.mark.parametrize("order", ["asc", "desc"])
def test_sort_and_offset(api, key, order):
    client, cursor = api
    cursor.fetchone.return_value = {"total_jobs": 41, "items": []}
    result = client.get(URL, params=dict(page=2, page_size=20, sort_by=key, order=order)).json()
    query, params = cursor.execute.call_args.args
    assert f'ORDER BY "{key}" {order.upper()}, job_id {order.upper()}' in query.as_string()
    assert params["offset"] == 20 and params["limit"] == 20
    assert result["total_pages"] == 3 and result["has_previous"] and result["has_next"]


@pytest.mark.parametrize("total,page,pages", [(40, 2, 2), (41, 3, 3), (40, 3, 2)])
def test_page_totals(api, total, page, pages):
    client, cursor = api
    rows = [
        dict(job_id=i, job_title="Engineer", company_name="Example", location=None,
             posted_date="2024-02-29", is_remote=False, is_duplicate=False,
             skills=[], description_preview="x" * 240)
        for i in range(total - (page - 1) * 20, 0, -1)
    ]
    cursor.fetchone.return_value = {"total_jobs": total, "items": rows or None}
    result = client.get(URL, params={"page": page}).json()
    assert result["total_jobs"] == total and result["total_pages"] == pages
    assert not result["has_next"] and result["has_previous"]
    assert result["items"] == rows


@pytest.mark.parametrize("size", [1, 100])
def test_matching_size_aliases_and_large_empty_page(api, size):
    client, cursor = api
    page = 2_147_483_647
    response = client.get(URL, params=dict(page=page, page_size=size, limit=size))
    assert response.status_code == 200
    assert response.json() == dict(page=page, page_size=size, items=[], total_jobs=0,
                                   total_pages=0, has_previous=False, has_next=False)
    assert cursor.execute.call_args.args[1]["offset"] == (page - 1) * size


@pytest.mark.parametrize("field", ["search", "title", "company", "location", "skill"])
def test_text_boundaries(api, field):
    client, cursor = api
    value = "ü" * 150
    assert client.get(URL, params={field: value}).status_code == 200
    assert cursor.execute.call_args.args[1][field] == value
    cursor.reset_mock()
    assert client.get(URL, params={field: value + "x"}).status_code == 422
    cursor.execute.assert_not_called()


@pytest.mark.parametrize("params", [
    {"search": " "}, {"skill": ""}, {"company": "x" * 151}, {"location": " "},
    {"title": ""}, {"remote": "invalid"}, {"deduplicated": "bad"}, {"limit": 0},
    {"limit": 101}, {"start_date": "2026-02-30"}, {"end_date": "invalid"},
    {"start_date": "2026-12-19", "end_date": "2026-12-18"},
    {"page": 0}, {"page": -1}, {"page_size": 0}, {"page_size": 101},
    {"page_size": 10, "limit": 5}, {"sort_by": "job_id desc"}, {"order": "random"},
    {"page": 2_147_483_648}, {"page": "1.5"}, {"page_size": "many"},
    {"start_date": "2025-02-29"},
])
def test_invalid_filters(api, params):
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
