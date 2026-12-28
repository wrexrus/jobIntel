"""Opt in with JOBINTEL_API_INTEGRATION=1. Uses only the read-only API login."""

import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from psycopg_pool import PoolClosed

from backend.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("JOBINTEL_API_INTEGRATION") != "1",
    reason="Requires .api.env and the seven PostgreSQL reporting views",
)
BASE = "/api/v1"


@pytest.fixture
def api():
    with TestClient(app) as client:
        pool = app.state.pool
        pool.wait(timeout=10)
        with pool.connection() as conn:
            identity = conn.execute(
                "SELECT current_database(), current_user, current_setting('transaction_read_only')"
            ).fetchone()
            assert identity == ("jobintel", "jobintel_api", "on")
        yield client, pool
        stats = pool.get_stats()
        assert stats["requests_waiting"] == 0
        assert stats["pool_available"] == stats["pool_size"]
    assert pool.closed


def test_overview_and_search_totals(api):
    client, pool = api
    with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM analytics.mart_market_overview")
        expected = cur.fetchone()
    assert client.get(BASE + "/overview").json() == expected
    for mode, key in [(False, "total_jobs"), (True, "deduplicated_jobs")]:
        result = client.get(BASE + "/jobs", params={"deduplicated": mode}).json()
        assert result["total_jobs"] == expected[key]
        assert len(result["items"]) == min(20, expected[key])
        if mode:
            assert all(not job["is_duplicate"] for job in result["items"])


@pytest.mark.parametrize("route,view", [
    ("skills", "mart_skill_demand"),
    ("skill-combinations", "mart_skill_combinations"),
    ("companies", "mart_company_hiring"),
    ("locations", "mart_location_demand"),
    ("trends", "mart_job_trends"),
])
def test_analytics_counts(api, route, view):
    client, pool = api
    query = f"SELECT total_jobs FROM analytics.{view}"
    if route == "locations":
        query += " WHERE location IS NOT NULL"
    query += " ORDER BY total_jobs DESC"
    if route != "trends":
        query += " LIMIT 10"
    with pool.connection() as conn:
        counts = [row[0] for row in conn.execute(query)]
    response = client.get(f"{BASE}/{route}", params={"sort_by": "jobs", "order": "desc"})
    assert response.status_code == 200
    assert [row["jobs"] for row in response.json()] == counts


def test_concurrent_requests_queue_and_resume(api):
    client, pool = api
    size = pool.max_size
    with ThreadPoolExecutor(max_workers=size * 2) as workers:
        with ExitStack() as held:
            for _ in range(size):
                held.enter_context(pool.connection())
            pending = [
                workers.submit(client.get, BASE + "/jobs", params={"page": page, "page_size": 1})
                for page in range(1, size * 2 + 1)
            ]
            deadline = monotonic() + 3
            while pool.get_stats()["requests_waiting"] < len(pending) and monotonic() < deadline:
                sleep(0.01)
            stats = pool.get_stats()
            assert stats["requests_waiting"] == len(pending)
            assert stats["pool_size"] == size
        responses = [task.result(timeout=12) for task in pending]
    assert all(r.status_code == 200 for r in responses)
    pages = [r.json() for r in responses]
    assert [p["page"] for p in pages] == list(range(1, len(pages) + 1))
    ids = [item["job_id"] for p in pages for item in p["items"]]
    assert len(set(ids)) == len(ids) == min(len(pages), pages[0]["total_jobs"])


def test_exhaustion_and_recovery(api):
    client, pool = api
    with ExitStack() as held:
        for _ in range(pool.max_size):
            held.enter_context(pool.connection())
        assert pool.get_stats()["pool_available"] == 0
        with ThreadPoolExecutor(max_workers=2) as workers:
            ready = workers.submit(client.get, BASE + "/ready")
            overview = workers.submit(client.get, BASE + "/overview")
            assert client.get(BASE + "/health").json() == {"status": "ok"}
            for task, code in [(ready, "NOT_READY"), (overview, "ANALYTICS_UNAVAILABLE")]:
                response = task.result(timeout=10)
                assert response.status_code == 503
                assert response.json()["error"]["code"] == code
    for path in ("/ready", "/overview"):
        assert client.get(BASE + path).status_code == 200


def test_shutdown_closes_sessions_and_restart_uses_new_pool():
    with TestClient(app) as client:
        pool = app.state.pool
        with ExitStack() as held:
            sessions = [held.enter_context(pool.connection()) for _ in range(pool.max_size)]
        assert client.get(BASE + "/ready").status_code == 200
    assert pool.closed and all(conn.closed for conn in sessions)
    with pytest.raises(PoolClosed):
        with pool.connection():
            pytest.fail("Closed pool issued a connection")
    with TestClient(app) as restarted:
        assert app.state.pool is not pool
        assert restarted.get(BASE + "/ready").status_code == 200
    assert app.state.pool.closed
