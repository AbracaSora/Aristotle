"""LangGraph sees only currently authorized, point-scoped evidence."""

import json

import httpx
import pytest
from aristotle_backend.db import Material, ModelCall
from aristotle_backend.retrieval import index_document
from sqlalchemy import select

from .test_material_scopes import consent, upload
from .test_tutor_agent import ANSWER, PATH, QUESTION, tool


@pytest.fixture
def notes(app, curriculum, scripted, monkeypatch, login, client):
    h = login()
    for key, value in {
        "BASE_URL": "http://127.0.0.1:11435/v1",
        "LOCAL": "1",
        "MODEL": "test-bge",
        "API_KEY": "",
        "DIMENSIONS": "3",
    }.items():
        monkeypatch.setenv("ARISTOTLE_EMBEDDING_" + key, value)
    mid = upload(client, h, text="最后入栈的数据先被移除。", targets=["chapter:chapter-a"])
    consent(client, h, mid, "explanation")
    calls = []

    def reply(request):
        payload = json.loads(request.content)
        calls.extend(payload["input"])
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0, 0.0, 0.0]}]})

    app.state.embedding_transport = httpx.MockTransport(reply)
    return h, mid, calls


def index(app, client, h, mid):
    consent(client, h, mid, "embedding")
    with app.state.sessions() as db:
        owner = db.get(Material, mid).user_id
        index_document(db, owner, mid, app.state.embedding_transport)


def ask(client, scripted, h, query="LIFO", **fields):
    scripted[1].extend([{"tool_calls": [tool("search_materials", query=query)]}, ANSWER])
    body = dict(QUESTION, include_materials=True, include_reference_ids=True, **fields)
    return client.post(PATH, headers=h, json=body)


def test_local_hybrid_matches_synonym_and_keeps_authorization_scope(app, client, notes, scripted, login):
    h, mid, calls = notes
    index(app, client, h, mid)
    other = login("student2")
    for who, target, allowed in [(other, "root", True), (h, "child", True), (h, "root", False)]:
        wrong = upload(client, who, text="LIFO 未获授权", targets=["point:" + target])
        if allowed:
            consent(client, who, wrong, "explanation")
        index(app, client, who, wrong)
    calls.clear()
    response = ask(client, scripted, h)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["retrieval_trace"] == [{"mode": "hybrid"}]
    assert calls == ["LIFO 栈"]
    seen = json.loads(scripted[0][-1]["messages"][-1]["content"])
    assert seen["mode"] == "hybrid"
    assert [row["text"] for row in seen["items"]] == ["最后入栈的数据先被移除。"]
    ref = PATH + "/references/" + data["references"][0]["reference_id"] + "?knowledge_id=root"
    assert client.get(ref, headers=h).status_code == 200
    assert client.get(ref, headers=other).status_code == 404
    consent(client, h, mid, "explanation", False)
    assert client.get(ref, headers=h).status_code == 404


def test_no_vector_without_consent_or_index(client, notes, scripted):
    h, mid, calls = notes
    data = ask(client, scripted, h, "入栈").json()
    assert data["references"] and data["retrieval_trace"][0]["mode"] == "keyword"
    consent(client, h, mid, "embedding")
    assert ask(client, scripted, h).json()["retrieval_trace"][0]["reason"] == "no_index"
    assert not calls


def test_remote_query_must_be_explicit_even_with_local_flag(app, client, scripted, notes, monkeypatch):
    h, mid, calls = notes
    monkeypatch.setenv("ARISTOTLE_EMBEDDING_BASE_URL", "https://fixture.invalid/v1")
    index(app, client, h, mid)
    calls.clear()
    result = ask(client, scripted, h).json()
    assert result["retrieval_trace"][0]["reason"] == "query_consent"
    assert not result["references"] and not calls
    data = ask(client, scripted, h, "LIFO 13800000000", allow_external_query=True).json()
    assert data["retrieval_trace"] == [{"mode": "hybrid"}]
    assert len(calls) == 1 and "13800000000" not in calls[0]
    assert data["notice"]["kind"] == "redacted"


def test_failed_vector_preserves_keyword_access_and_logs_failure(app, client, scripted, notes):
    h, mid, _ = notes
    index(app, client, h, mid)
    app.state.embedding_transport = httpx.MockTransport(lambda _: httpx.Response(503))
    result = ask(client, scripted, h, "入栈").json()
    assert result["retrieval_trace"] == [{"mode": "keyword", "reason": "unavailable"}]
    assert result["references"]
    with app.state.sessions() as db:
        failed = select(ModelCall).where(ModelCall.status == "failed", ModelCall.purpose == "embedding")
        assert db.scalar(failed).error_code == "unavailable"


def test_revoked_while_embedding_cannot_expose_material(app, client, scripted, notes):
    h, mid, _ = notes
    index(app, client, h, mid)

    def revoke(_):
        consent(client, h, mid, "explanation", False)
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0, 0.0, 0.0]}]})

    app.state.embedding_transport = httpx.MockTransport(revoke)
    result = ask(client, scripted, h, "入栈")
    assert result.status_code == 200, result.text
    assert not result.json()["references"] and result.json()["notice"]["kind"] == "no_evidence"
    assert "最后入栈" not in json.dumps(scripted[0], ensure_ascii=False)


def test_weak_vector_and_incidental_character_are_not_evidence(app, client, scripted, notes):
    h, mid, _ = notes
    index(app, client, h, mid)
    weak = {"data": [{"index": 0, "embedding": [0.4, 0.9, 0.0]}]}
    app.state.embedding_transport = httpx.MockTransport(lambda _: httpx.Response(200, json=weak))
    result = ask(client, scripted, h, "今天的天气").json()
    assert result["retrieval_trace"] == [{"mode": "hybrid"}]
    assert not result["references"] and result["notice"]["kind"] == "no_evidence"


def test_keyword_only_note_still_available_with_partially_indexed_pool(app, client, scripted, notes):
    h, mid, _ = notes
    index(app, client, h, mid)
    plain = upload(client, h, text="顺序存储时需要检查容量。")
    consent(client, h, plain, "explanation")
    result = ask(client, scripted, h, "容量").json()
    assert result["retrieval_trace"] == [{"mode": "hybrid"}]
    ref = result["references"][0]["reference_id"]
    text = client.get(PATH + "/references/" + ref + "?knowledge_id=root", headers=h).json()["text"]
    assert "容量" in text


def test_model_change_before_query_stops_request(app, client, scripted, notes, monkeypatch):
    from dataclasses import replace

    from aristotle_backend import tutor_retrieval
    from aristotle_backend.providers import provider_config

    h, mid, calls = notes
    index(app, client, h, mid)
    calls.clear()
    cfg = provider_config("embedding")

    def change(*args, **kwargs):
        monkeypatch.setenv("ARISTOTLE_EMBEDDING_BASE_URL", "https://other.invalid/v1")
        return replace(cfg, local=True)

    monkeypatch.setattr(tutor_retrieval, "provider_config", change)
    response = ask(client, scripted, h)
    assert response.status_code == 502 and "向量模型已切换" in response.text
    assert not calls


def test_query_opt_in_cannot_be_forged_by_a_tool_or_coerced(client, notes, scripted):
    h, _, calls = notes
    body = dict(QUESTION, include_materials=True)
    bad = client.post(PATH, headers=h, json=dict(body, allow_external_query="true"))
    assert bad.status_code == 422
    invocation = tool("search_materials", query="LIFO", allow_external_query=True)
    scripted[1].append({"tool_calls": [invocation]})
    rejected = client.post(PATH, headers=h, json=body)
    assert rejected.status_code == 502 and not calls


def test_only_leading_semantic_result_can_lack_keyword_support(app, client, scripted, notes):
    h, mid, _ = notes
    index(app, client, h, mid)
    other = upload(client, h, title="缓存讲义", text="直接映射缓存按块号定位。")
    consent(client, h, other, "explanation")
    normal = app.state.embedding_transport
    distractor = {"data": [{"index": 0, "embedding": [0.6, 0.8, 0.0]}]}
    app.state.embedding_transport = httpx.MockTransport(lambda _: httpx.Response(200, json=distractor))
    index(app, client, h, other)
    app.state.embedding_transport = normal
    data = ask(client, scripted, h, "LIFO").json()
    assert len(data["references"]) == 1
    assert data["references"][0]["title"] != "缓存讲义"
    both = ask(client, scripted, h, "缓存").json()
    assert len(both["references"]) == 2


def test_read_tool_refuses_unscoped_note_lookup():
    from aristotle_backend.providers import ProviderFailure
    from aristotle_backend.tutor_tools import TutorScope

    scope = TutorScope(lambda: pytest.fail("不应读取数据库"), "student", None, 0)
    with pytest.raises(ProviderFailure, match="请先指定知识点"):
        scope.search("LIFO")
