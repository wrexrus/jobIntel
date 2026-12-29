from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.documentation import EXAMPLES
from backend.main import app
from backend.routes import assistant
from backend.routes.jobs import JobPreview

JOB = JobPreview(**EXAMPLES["jobs"]["items"][0])


@pytest.fixture
def api():
    with patch("backend.main.create_pool"), TestClient(app) as client:
        yield client


@pytest.mark.parametrize("question", ["  ", "x"*401])
def test_bounds(api, question):
    assert api.post("/api/v1/assistant", json={"question":question}).status_code == 422


@pytest.mark.parametrize("refs", [[], [2], [0], [-1], [True], ["1"], [1, 999]])
def test_reject_unknown_sources(refs):
    answer = assistant.grounded({"answer":"unverified", "sources":refs}, [JOB])
    assert answer.sources == []
    assert "unverified" not in answer.answer


def test_supported_answer(api):
    with patch.object(assistant, "retrieve", return_value=[JOB]), patch.object(
        assistant, "generate", return_value={"answer":"Practice Python.", "sources":[1,1]}
    ):
        response = api.post("/api/v1/assistant", json={"question":"What should I learn?"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["sources"] == [JOB.model_dump(mode="json")]


def test_unsupported(api):
    with patch.object(assistant, "retrieve") as retrieve:
        result = api.post("/api/v1/assistant", json={"question":"What salary can I get?"})
    assert result.json()["sources"] == []
    retrieve.assert_not_called()


def test_no_matches(api):
    with patch.object(assistant, "retrieve", return_value=[]), patch.object(assistant,"generate") as generate:
        result = api.post("/api/v1/assistant", json={"question":"Who invented pizza?"})
    assert result.json()["sources"] == []
    generate.assert_not_called()


def test_unrelated_question_skips_inference():
    with patch.object(assistant, "similarity") as embed:
        assert assistant.retrieve(None, "Who invented pizza?") == []
    embed.assert_not_called()


def test_must_cover_both_requested_skills():
    from unittest.mock import MagicMock
    partial = JOB.model_copy(update={"job_id": 9, "skills": ["SQL"]})
    with patch.object(assistant, "similarity", return_value={1: .5, 9: .6}), patch.object(
            assistant, "ranked_page", return_value=MagicMock(items=[partial, JOB])):
        assert assistant.retrieve(MagicMock(), "Which jobs mention Python and SQL?") == [JOB]

@pytest.fixture
def provider_api(api, monkeypatch, tmp_path):
    from collections import deque
    key = tmp_path / "test.key"
    key.write_text("gsk_fake")
    monkeypatch.setattr(assistant, "GROQ_KEY", key)
    monkeypatch.setattr(assistant, "_calls", deque())
    with patch.object(assistant, "retrieve", return_value=[JOB]), patch.object(
            assistant, "build_opener") as opener:
        yield api, opener.return_value.open


def test_primary_groq(provider_api):
    import json
    client, send = provider_api
    send.return_value.__enter__.return_value.read.return_value = json.dumps({
        "choices":[{"message":{"content":json.dumps({"answer":"Try SQL.", "sources":[1]})}}]})
    response = client.post("/api/v1/assistant", json={"question":"Tell me about SQL"})
    assert response.json()["provider"] == "groq"
    assert response.json()["model"] == "openai/gpt-oss-20b"
    req = send.call_args.args[0]
    assert req.full_url == "https://api.groq.com/openai/v1/chat/completions"
    assert b"excerpt" not in req.data
    assert b"gsk_fake" not in req.data
    assert "gsk_fake" not in response.text


@pytest.mark.parametrize("status,expected", [(401,503),(403,503),(429,429),(500,503)])
def test_groq_stops_on_error(provider_api, status, expected):
    client, send = provider_api
    send.side_effect = assistant.HTTPError("url",status,"private",{},None)
    response = client.post("/api/v1/assistant", json={"question":"Python jobs"})
    assert response.status_code == expected
    assert "private" not in response.text
    assert send.call_count == 1


def test_other_provider_rejected(provider_api):
    client, send = provider_api
    result = client.post("/api/v1/assistant", json={"question":"Python jobs","provider":"other"})
    assert result.status_code == 422
    send.assert_not_called()


def test_no_key(provider_api):
    client, send = provider_api
    assistant.GROQ_KEY.unlink()
    response = client.post("/api/v1/assistant", json={"question":"Python jobs"})
    assert response.json()["error"]["code"] == "GROQ_NOT_CONFIGURED"
    send.assert_not_called()


@pytest.mark.parametrize("prior,age", [(4,0),(80,120)])
def test_request_cap(provider_api, prior, age):
    client, send = provider_api
    assistant._calls.extend([assistant.monotonic()-age]*prior)
    result = client.post("/api/v1/assistant", json={"question":"Python jobs"})
    assert result.status_code == 429
    send.assert_not_called()

@pytest.mark.parametrize("failure,code", [
    (assistant.HTTPError("url", 429, "private", {}, None), "GROQ_LIMIT"),
    (assistant.HTTPError("url", 502, "private", {}, None), "GROQ_UNAVAILABLE"),
    (TimeoutError("private"), "GROQ_TIMEOUT"),
    (assistant.URLError(TimeoutError("private")), "GROQ_TIMEOUT"),
    (assistant.URLError("private"), "GROQ_UNAVAILABLE"),
])
def test_recovery_requires_another_question(provider_api, failure, code):
    import json
    client, send = provider_api
    send.side_effect = failure
    url = "/api/v1/assistant"
    body = {"question":"Show SQL jobs"}
    result = client.post(url, json=body)
    assert result.status_code == (429 if code == "GROQ_LIMIT" else 503)
    assert result.json()["error"]["code"] == code
    assert "private" not in result.text
    assert client.get("/api/v1/health").status_code == 200
    assert send.call_count == 1
    send.side_effect = None
    send.return_value.__enter__.return_value.read.return_value = json.dumps({
        "choices":[{"message":{"content":json.dumps({"answer":"SQL", "sources":[1]})}}]})
    assert client.post(url, json=body).json()["provider"] == "groq"
    assert send.call_count == 2


@pytest.mark.parametrize("limit,span", [(4,60),(80,86400)])
def test_quota_window_reopens(provider_api, monkeypatch, limit, span):
    client, send = provider_api
    assistant._calls.extend([0] * limit)
    monkeypatch.setattr(assistant, "monotonic", lambda: span-1)
    assert client.post("/api/v1/assistant", json={"question":"Python jobs"}).status_code == 429
    send.assert_not_called()
    monkeypatch.setattr(assistant, "monotonic", lambda: span)
    assistant.reserve_request()
    assert assistant._calls[-1] == span
