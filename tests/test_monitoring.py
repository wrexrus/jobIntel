import json
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.monitoring import Metrics


def test_recent_percentile_and_lifetime_counts():
    metrics = Metrics()
    metrics.record("/jobs", 503, 999)
    for ms in range(1, 101):
        metrics.record("/jobs", 200, ms)
    assert metrics.snapshot()["/jobs"] == {
        "requests": 101, "statuses": {503: 1, 200: 100},
        "recent_samples": 100, "p95_ms": 95,
    }


def test_route_logs_and_metrics_exclude_private_input():
    with patch("backend.main.create_pool") as pool, TestClient(app) as client, \
            patch("backend.monitoring.logger.info") as log:
        pool.return_value.get_stats.return_value = {"pool_size": 2, "other": "PRIVATE"}
        assert client.get("/api/v1/jobs?search=PRIVATE&page=0").status_code == 422
        assert client.get("/PRIVATE").status_code == 404
        response = client.get("/api/v1/metrics")
        assert response.headers["cache-control"] == "no-store"
        data = response.json()
        assert data["pool"] == {"pool_size": 2}
        assert data["routes"]["/jobs"]["statuses"] == {"422": 1}
        assert "PRIVATE" not in response.text + str(log.call_args_list)
        assert [json.loads(c.args[0])["status"] for c in log.call_args_list] == [422, 404, 200]
