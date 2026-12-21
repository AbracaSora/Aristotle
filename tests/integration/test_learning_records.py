"""Isolated SQLite, synthetic immutable records, mocked provider protocol only."""

import json

import httpx
import pytest
from aristotle_backend.db import (
    ServiceJob,
    Task,
    User,
)
from aristotle_backend.record_history import history, timeline
from aristotle_backend.record_reports import KIND, latest, run_report
from record_support import seed_legacy, seed_partial, seed_rounds
from sqlalchemy import func, select


def test_four_rounds_39_answers_and_variants_nested(app, client, login):
    seed_rounds(app)
    headers = login()
    response = client.get("/api/v1/learning-records?knowledge_id=stack&limit=2", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 4 and response.json()["attempt_count"] == 39
    assert len(response.json()["items"]) == 2
    row = client.get("/api/v1/learning-records/task:first", headers=headers).json()
    assert (row["correct"], row["total"]) == (7, 12)
    assert sum(len(q["variants"]) for q in row["questions"]) == 5
    assert sum(q["hinted"] for q in row["questions"]) == 2
    assert client.get("/api/v1/learning-records/task:first", headers=login("student2")).status_code == 404
    with app.state.sessions() as db:
        events = timeline(db, db.scalar(select(User.id).where(User.username == "student1")), 100)
        assert len(events) == 39 and [e["submitted_at"] for e in events] == sorted(
            e["submitted_at"] for e in events
        )


def test_personal_abandoned_counts_submitted_only(app, client, login):
    uid = seed_rounds(app)
    seed_partial(app, uid)
    result = client.get("/api/v1/learning-records", headers=login()).json()
    assert (result["total"], result["attempt_count"]) == (5, 40)
    detail = client.get("/api/v1/learning-records/practice:partial", headers=login()).json()
    assert detail["total"] == 1 and detail["questions"][0]["hinted"]


@pytest.fixture
def model(app, monkeypatch):
    monkeypatch.setenv("ARISTOTLE_LLM_BASE_URL", "https://model.test/v1")
    monkeypatch.setenv("ARISTOTLE_LLM_MODEL", "synthetic")
    monkeypatch.setenv("ARISTOTLE_LLM_API_KEY", "test-only")
    monkeypatch.setenv("ARISTOTLE_MODEL_RETRIES", "0")
    calls = []

    def respond(request):
        body = json.loads(request.content)
        calls.append(body)
        names = {tool["function"]["name"] for tool in body.get("tools", [])}
        if "learning_timeline" in names and body["messages"][-1]["role"] == "user":
            call = {
                "id": "q",
                "type": "function",
                "function": {"name": "learning_timeline", "arguments": "{}"},
            }
            return httpx.Response(200, json={"choices": [{"message": {"tool_calls": [call]}}]})
        output = {"report": "合成报告"} if "learning_report" in str(body) else {"answer": "聊天合成题"}
        # The report system intentionally does not need a literal purpose name.
        if "整体学习报告" in body["messages"][0]["content"]:
            output = {"report": "合成报告"}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(output)}}]})

    app.state.model_transport = httpx.MockTransport(respond)
    return calls


def test_explicit_report_full_timeline_read_only_failure_and_isolation(app, client, login, model):
    seed_rounds(app)
    h = login()
    assert client.get("/api/v1/me/learning-report", headers=h).json() == {"report": None}
    assert not model
    response = client.post("/api/v1/me/learning-report", headers=h, json={"request_id": "one"})
    assert response.status_code == 202, response.text
    report = client.get("/api/v1/me/learning-report", headers=h).json()["report"]
    assert report["report"] == "合成报告"
    content = json.loads(model[0]["messages"][-1]["content"])
    assert len(content["timeline"]) == 39
    assert client.get("/api/v1/me/learning-report", headers=login("student2")).json() == {"report": None}
    client.post("/api/v1/me/learning-report", headers=h, json={"request_id": "one"})
    assert len(model) == 1
    app.state.model_transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": []}))
    client.post("/api/v1/me/learning-report", headers=h, json={"request_id": "two"})
    assert client.get("/api/v1/me/learning-report", headers=h).json()["report"] == report


def test_late_older_success_never_replaces_new_success(app, model):
    uid = seed_rounds(app)
    with app.state.sessions() as db:
        for key, at in (("old", 100), ("new", 200)):
            db.add(
                ServiceJob(
                    id=key,
                    user_id=uid,
                    kind=KIND,
                    status="queued",
                    params={"data_cutoff": at},
                    result={},
                    created_at=at,
                )
            )
        db.commit()
    run_report(app.state.sessions, "new", app.state.model_transport)
    run_report(app.state.sessions, "old", app.state.model_transport)
    run_report(app.state.sessions, "new", app.state.model_transport)
    with app.state.sessions() as db:
        assert latest(db, uid)["data_cutoff"] == 200
    assert len(model) == 2


def test_assistant_no_learning_writes_context_on_demand(app, client, login, model):
    uid = seed_rounds(app)
    h = login()
    with app.state.sessions() as db:
        before = history(db, uid)
        jobs = db.scalar(select(func.count()).select_from(ServiceJob))
    body = {"message": "给我出五道题并记录成绩"}
    response = client.post("/api/v1/learning-assistant", headers=h, json=body)
    assert response.status_code == 200, response.text
    assert json.loads(model[-1]["messages"][-1]["content"]) == body
    assert "tools" not in model[-1]
    body.update(include_statistics=True, knowledge_id="stack")
    assert client.post("/api/v1/learning-assistant", headers=h, json=body).status_code == 200
    assert "timeline" not in json.loads(model[1]["messages"][-1]["content"])
    assert model[-1]["messages"][-1]["role"] == "tool"
    assert len(json.loads(model[-1]["messages"][-1]["content"])["timeline"]) == 39
    assert_blocked_contexts(client, h)
    assert len(model) == 3
    with app.state.sessions() as db:
        assert history(db, uid) == before
        assert db.scalar(select(func.count()).select_from(ServiceJob)) == jobs


def test_report_empty_history_status_and_first_failure(app, client, login, model):
    app.state.model_transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": []}))
    h = login()
    response = client.post("/api/v1/me/learning-report", headers=h, json={"request_id": "empty"})
    assert response.status_code == 202
    path = "/api/v1/me/learning-report/jobs/" + response.json()["id"]
    assert client.get(path, headers=h).json()["status"] == "failed"
    assert client.get("/api/v1/me/learning-report", headers=h).json() == {"report": None}
    assert client.get(path, headers=login("student2")).status_code == 404
    assert client.get(path, headers=login("editor")).status_code == 403


def test_large_timeline_aggregation_preserves_old_and_new_counts(monkeypatch):
    from aristotle_backend.record_summary import bounded_timeline

    events = [
        {
            "round_id": str(i // 12),
            "source": "practice",
            "knowledge_id": "stack",
            "level": "apply",
            "hinted": i % 2 == 0,
            "correct": i % 3 == 0,
            "submitted_at": i * 86400,
            "scope": {},
        }
        for i in range(10000)
    ]
    output = bounded_timeline(events)
    assert output["time_granularity"] != "answer"
    assert sum(r["total"] for r in output["timeline"]) == 10000
    assert sum(r["correct"] for r in output["timeline"]) == 3334
    assert min(r["first_at"] for r in output["timeline"]) == 0
    assert max(r["last_at"] for r in output["timeline"]) == 9999 * 86400


def test_worker_rechecks_role_and_chat_stat_scope(app, client, login, model):
    uid = seed_rounds(app)
    h = login()
    assert (
        client.post(
            "/api/v1/learning-assistant", headers=h, json={"message": "表现", "include_statistics": True}
        ).status_code
        == 422
    )
    assert not model
    with app.state.sessions() as db:
        db.add(
            ServiceJob(
                id="revoked-role",
                user_id=uid,
                kind=KIND,
                status="queued",
                params={"data_cutoff": 100},
                result={},
                created_at=100,
            )
        )
        db.get(User, uid).role = "maintainer"
        db.commit()
    run_report(app.state.sessions, "revoked-role", app.state.model_transport)
    with app.state.sessions() as db:
        assert db.get(ServiceJob, "revoked-role").status == "failed"
    assert not model


def test_frozen_option_permutation_and_order(app, client, login):
    seed_rounds(app)
    with app.state.sessions() as db:
        task = db.get(Task, "first")
        decision = dict(task.decision)
        decision.update(
            graph_practice=True,
            option_orders={"record0:v1": [1, 0]},
            question_keys=list(reversed(decision["question_keys"])),
        )
        task.decision = decision
        db.commit()
    row = client.get("/api/v1/learning-records/task:first", headers=login()).json()
    assert row["questions"][0]["question_key"] == "record11:v1"
    question_row = row["questions"][-1]
    assert question_row["selected_option_id"] == "B"
    assert question_row["answer"] == {"option_id": "B"}
    assert question_row["options"] == [{"id": "A", "text": "B"}, {"id": "B", "text": "A"}]
    assert row["corrections"]["corrected"] == 5


def assert_blocked_contexts(client, h):
    for rid in ("final:unsubmitted", "practice:variant0", "task:another-user"):
        assert (
            client.post(
                "/api/v1/learning-assistant",
                headers=h,
                json={"message": "答案", "round_id": rid, "question_key": "x"},
            ).status_code
            == 404
        )


def test_corrections_separate_wrong_and_optional_hinted_and_nonordinary(app, client, login):
    seed_rounds(app)
    h = login()
    first = client.get("/api/v1/learning-records/task:first", headers=h).json()["corrections"]
    assert first["required"] == 5 and first["corrected"] == 5
    assert first["optional_hint_total"] == 2 and first["hint_supplemented"] == 0
    assert first["independent_correct"] == 10
    for rid in ("task:review", "final:final1"):
        row = client.get("/api/v1/learning-records/" + rid, headers=h).json()
        assert row["corrections"]["required"] == 0 and row["corrections"]["pending"] == 0


def test_legacy_correction_and_standard_stable_option_ids(app, client, login):
    seed_legacy(app)
    row = client.get("/api/v1/learning-records/task:first", headers=login()).json()
    first = row["questions"][0]
    assert first["options"][0]["id"] == "B" and first["selected_option_id"] == "A"
    assert first["variants"][0]["task_id"] == "legacy-fix"
    assert row["corrections"]["hint_supplemented"] == 1
    assert client.get("/api/v1/learning-records", headers=login()).json()["attempt_count"] == 40


def test_report_interrupted_reclaimed_on_status_and_new_request(app, client, login, model):
    uid = seed_rounds(app)
    with app.state.sessions() as db:
        for key, state in (("stale-running", "running"), ("stale-queued", "queued")):
            db.add(
                ServiceJob(
                    id=key,
                    user_id=uid,
                    kind=KIND,
                    status=state,
                    params={"deadline": 1},
                    result={},
                    created_at=0,
                )
            )
        db.commit()
    h = login()
    status = client.get("/api/v1/me/learning-report/jobs/stale-running", headers=h).json()
    assert status["status"] == "failed" and status["error_code"] == "interrupted"
    run_report(app.state.sessions, "stale-running", app.state.model_transport)
    assert not model
    assert (
        client.post("/api/v1/me/learning-report", headers=h, json={"request_id": "after-crash"}).status_code
        == 202
    )
    assert len(model) == 1
