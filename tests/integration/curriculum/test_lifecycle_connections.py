"""End-to-end API checks, with the OpenAI transport as the only model double."""

from uuid import uuid4

import httpx
from aristotle_backend.db import FinalTest, PracticeSheet

from .helpers import new_test, state, submit_sheet, task
from .test_adaptive_corrections import answer_variant, create_variant
from .test_adaptive_flow import ROOT, portrait, retry, submit
from .test_material_scopes import consent, upload

RECORDS = "/api/v1/learning-records"
TESTS = "/api/v1/ai-tests/"


def test_published_readiness_and_four_rounds(rich_bank, client, login, provider):
    h = login()
    path = "/api/v1/admin/curriculum/readiness"
    assert client.get(path, headers=h).status_code == 403
    report = client.get(path, headers=login("editor")).json()
    assert report["ready_count"] == 1 and report["legacy_count"] == 4
    assert next(x for x in report["items"] if x["knowledge_id"] == "root")["all_allocations_ready"]
    p = task(client, h)
    submit(client, h, p, p["question_keys"][:5])
    for i, k in enumerate(p["question_keys"][:5]):
        _, url = create_variant(client, h, dict(p, question_keys=[k]))
        assert answer_variant(client, h, url, "A").json()["correct"]
        detail = client.get(ROOT + "/progress-detail", headers=h).json()
        assert detail["independent_correct_count"] == 8 + i
        assert detail["latest_correct_count"] == 7 and detail["prerequisite_qualified"]
        assert detail["ai_test"]["eligible"] == (i == 4)
    for i in range(2):
        tid = new_test(client, h).json()["test_id"]
        path = TESTS + tid
        questions = client.get(path, headers=h).json()["questions"]
        answers = [dict(question_key=q["key"], selected_option_id="A") for q in questions]
        if i == 0:
            answers[0]["selected_option_id"] = "B"
        body = {"submission_id": str(uuid4()), "answers": answers}
        for replay in [False, True]:
            r = client.post(path + "/submit", headers=h, json=body).json()
            assert r["passed"] == bool(i) and r["replayed"] == replay
    review = retry(client, h, p)
    submit(client, h, review, review["question_keys"])
    assert state(client, h)["status"] == "mastered"
    records = client.get(RECORDS + "?knowledge_id=root", headers=h).json()
    assert records["attempt_count"] == sum(x["total"] for x in portrait(client, h).values()) == 39
    assert records["total"] == 4
    assert [(x["correct"], x["total"]) for x in records["items"]] == [(0, 6), (8, 8), (7, 8), (7, 12)]
    assert records["items"][-1]["corrections"]["corrected"] == 5
    assert records["items"][0]["corrections"]["pending"] == 0


def test_drill_dispatch_scoped_ephemeral_only(rich_bank, provider, client, login, app):
    h = login()
    mid = upload(client, h, practice_allowed=True)
    upload(client, h, text="root unrelated", targets=["point:other"], practice_allowed=True)
    p = task(client, h)
    submit(client, h, p, p["question_keys"][:1])
    request = client.post(ROOT + "/ai-practices", headers=h, json={"request_id": "one", "question_count": 1})
    key = request.json()["practice_id"]
    payload = provider[0][-1]
    (src,) = payload["material_sources"]
    assert set(src) == {"title", "text", "location"} and "个人讲义" in src["text"]
    assert sum(x["total"] for x in payload["portrait"]["dimensions"]) == 12
    with app.state.sessions() as db:
        assert "个人讲义" not in str(db.get(PracticeSheet, key).generation_context)
    url = "/api/v1/ai-practices/" + key
    assert answer_variant(client, h, url, "A").json()["correct"]
    _, variant = create_variant(client, h, p)
    assert "material_sources" not in provider[0][-1]
    assert answer_variant(client, h, variant, "A").json()["correct"]
    assert new_test(client, h).status_code == 202
    assert "material_sources" not in provider[0][-1]
    consent(client, h, mid, "practice", False)
    client.post(ROOT + "/ai-practices", headers=h, json={"request_id": "two"}).raise_for_status()
    assert provider[0][-1]["material_sources"] == []


def test_revocation_before_model_returns_rejects_sheet(rich_bank, provider, client, login, app):
    h = login()
    mid = upload(client, h, practice_allowed=True)
    original = app.state.model_transport

    def revoke(request):
        consent(client, h, mid, "practice", False)
        return original.handle_request(request)

    app.state.model_transport = httpx.MockTransport(revoke)
    created = client.post(ROOT + "/ai-practices", headers=h, json={"request_id": "revoked"})
    row = client.get("/api/v1/ai-practices/" + created.json()["practice_id"], headers=h).json()
    assert row["status"] == "generation_failed" and row["questions"] == []
    assert row["error"]["code"] == "source_unavailable"


def test_timeout_and_failed_job_receipt(rich_bank, provider, client, login, app, monkeypatch):
    h = login()
    submit(client, h, task(client, h), [])
    seen = []

    def unavailable(request):
        seen.append(request.extensions["timeout"]["read"])
        raise httpx.ReadTimeout("fixture")

    monkeypatch.setenv("ARISTOTLE_FINAL_TEST_TIMEOUT", "123")
    app.state.model_transport = httpx.MockTransport(unavailable)
    tid = new_test(client, h).json()["test_id"]
    assert seen == [123]
    assert client.get(TESTS + tid, headers=h).json()["error"]["code"] == "timeout"
    assert client.get(TESTS + tid, headers=login("student2")).status_code == 404
    assert client.post(TESTS + tid + "/abandon", headers=h).status_code == 409
    with app.state.sessions() as db:
        assert db.get(FinalTest, tid) is None
    assert client.get(ROOT + "/ai-tests", headers=h).json()["total"] == 0
    assert state(client, h)["ai_test_eligible"]


def test_mastery_keeps_existing_nine_then_six(rich_bank, provider, client, login):
    h = login()
    p = task(client, h)
    submit(client, h, p, [])
    tid = new_test(client, h).json()["test_id"]
    draft = retry(client, h, p)
    assert submit_sheet(client, h, tid)[0].json()["passed"]
    assert task(client, h) == draft and len(draft["questions"]) == 9
    submit(client, h, draft, draft["question_keys"])
    assert not client.get(ROOT + "/progress-detail", headers=h).json()["correction_question_keys"]
    assert len(retry(client, h, draft)["questions"]) == 6


def test_chat_open_question_is_read_only_and_answer_free(rich_bank, client, login, app, provider):
    import json

    called = []
    answer = "概念讲解"

    def reply(request):
        called.append(json.loads(json.loads(request.content)["messages"][-1]["content"]))
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps({"answer": answer})}}]}
        )

    app.state.model_transport = httpx.MockTransport(reply)
    h = login()
    p = task(client, h)
    # A balanced two-option paper always contains at least one reversed item.
    shown = next(q for q in p["questions"] if q["options"][0]["id"] == "B")
    body = {
        "message": "接着解释",
        "exchanges": [{"question": "如何理解", "response": "先回忆定义"}],
        "knowledge_id": "root",
        "round_id": "task:" + p["id"],
        "question_key": shown["key"],
    }
    path = "/api/v1/learning-assistant"
    assert client.post(path, headers=h, json=body).status_code == 200
    assert set(called[0]["question"]) == {"stem", "options", "submitted"}
    assert called[0]["question"]["options"] == shown["options"]
    assert called[0]["exchanges"] == body["exchanges"]
    assert client.post(path, headers=login("student2"), json=body).status_code == 404
    assert client.get(RECORDS, headers=h).json()["total"] == 0
    for answer in (
        "答案是 A",
        "正确选项为：**Ｂ**。",
        "错误选项",
        "先看题干。答案是正确选项，接下来再讨论。",
    ):
        blocked = client.post(path, headers=h, json=body)
        assert blocked.status_code == 502 and answer not in blocked.text
    answer = "答案是 A"
    submit(client, h, p, [])
    assert client.get(ROOT + "/progress-detail", headers=h).json()["independent_correct_count"] == 12
    assert client.post(path, headers=h, json=body).json()["answer"] == answer
    assert called[-1]["question"]["correct"]
    assert called[-1]["question"]["options"] == shown["options"]
    assert client.post(path, headers=h, json={"message": "讲解聊天里的自编题"}).json()["answer"] == answer


def test_queued_paper_timeout_allows_retry(rich_bank, provider, client, login, app, monkeypatch):
    from aristotle_backend import curriculum_routes

    h = login()
    submit(client, h, task(client, h), [])
    monkeypatch.setattr(curriculum_routes, "run_generation", lambda *args: None)
    old = new_test(client, h).json()
    with app.state.sessions() as db:
        db.get(FinalTest, old["test_id"]).created_at -= 1900
        db.commit()
    fresh = new_test(client, h)
    assert fresh.status_code == 202 and fresh.json()["version"] == 1
    assert client.get(TESTS + old["test_id"], headers=h).json()["error"]["code"] == "interrupted"


def test_retrieval_unavailable_falls_back_to_point(rich_bank, provider, client, login, monkeypatch):
    from aristotle_backend import material_practice

    def timeout(*args):
        raise TimeoutError()

    monkeypatch.setattr(material_practice, "keyword_search", timeout)
    h = login()
    r = client.post(ROOT + "/ai-practices", headers=h, json={"request_id": "search-down"})
    key = r.json()["practice_id"]
    assert client.get("/api/v1/ai-practices/" + key, headers=h).json()["status"] == "ready"
    assert provider[0][-1]["material_sources"] == [] and provider[0][-1]["knowledge_name"] == "root"


def test_report_and_assistant_statistics_match_the_point_profile(rich_bank, provider, client, login, app):
    from aristotle_backend.db import User
    from aristotle_backend.record_history import scope_totals, statistics, timeline
    from sqlalchemy import select

    h = login()
    p = task(client, h)
    key = p["question_keys"][0]
    submit(client, h, p, [key])
    _, variant = create_variant(client, h, p)
    assert answer_variant(client, h, variant, "A").json()["correct"]
    with app.state.sessions() as db:
        uid = db.scalar(select(User.id).where(User.username == "student1"))
        events = timeline(db, uid, app.state.clock() + 1)
    assert len(events) == 13
    assert [s["total"] for s in scope_totals(events)] == [13, 13]
    real = portrait(client, h)
    for dim in statistics(events):
        for field in ("total", "correct", "weight", "accuracy", "weak"):
            assert dim[field] == real[dim["level"]][field]
