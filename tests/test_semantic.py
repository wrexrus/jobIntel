from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from backend.main import app
from backend.routes import semantic


def test_rank_drops_unindexed_and_breaks_ties():
    rows = [dict(job_id=i, job_title="Cyber Security Analyst" if i < 3 else "Manager", skills=[])
            for i in (3, 2, 1, 4)]
    result = semantic.rank("protecting networks from cyber threats", {1: .4, 2: .4, 3: .5}, rows)
    assert [row["job_id"] for row in result] == [1, 2, 3]


def test_skill_tokens():
    assert {"c++", "c#", "sql"} <= semantic.terms("C++ C# SQL")


@pytest.mark.parametrize("query", [" ", "a" * 301])
def test_invalid_query(query):
    with patch("backend.main.create_pool"), TestClient(app) as client:
        assert client.get("/api/v1/jobs/semantic", params={"q": query}).status_code == 422


def test_missing_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(semantic, "ROOT", tmp_path)
    with patch("backend.main.create_pool"), TestClient(app) as client:
        response = client.get("/api/v1/jobs/semantic", params={"q":"cloud"})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "SEMANTIC_UNAVAILABLE"
        assert client.get("/api/v1/health").status_code == 200
