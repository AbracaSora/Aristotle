"""Queued generation, feedback, claims and recovery."""

import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
import pytest
from aristotle_backend.db import FinalTest
from aristotle_backend.final_tests import expire_generating, run_generation
from aristotle_backend.learning_context import LearnerAction
from sqlalchemy import select

from .helpers import finish, new_test, submit_sheet


def test_generation_recovery_claim_once(curriculum, provider, client, login, app, monkeypatch):
    from aristotle_backend import curriculum_routes

    monkeypatch.setattr(curriculum_routes, "run_generation", lambda *args: None)
    h = login()
    finish(client, h)
    tid = new_test(client, h).json()["test_id"]
    assert client.get(f"/api/v1/ai-tests/{tid}", headers=h).json()["status"] == "generating"
    assert run_generation(app.state.sessions, tid, app.state.model_transport)["status"] == "ready"
    assert run_generation(app.state.sessions, tid, app.state.model_transport) is None
    assert len(provider[0]) == 1
    with app.state.sessions() as db:
        row = db.get(FinalTest, tid)
        row.status, row.started_at = "generating", 1
        db.commit()
    expire_generating(app.state.sessions, now=2000)
    assert client.get(f"/api/v1/ai-tests/{tid}", headers=h).json()["error"]["code"] == "interrupted"
    assert run_generation(app.state.sessions, tid, app.state.model_transport) is None


def test_feedback_claim_is_once_and_interrupted_feedback_falls_back(
    curriculum, provider, client, login, app, monkeypatch
):
    from aristotle_backend import final_tests

    h = login()
    finish(client, h)
    tid = new_test(client, h).json()["test_id"]
    paper = client.get(f"/api/v1/ai-tests/{tid}", headers=h).json()
    result = client.post(
        f"/api/v1/ai-tests/{tid}/submit",
        headers=h,
        json={
            "submission_id": "feedback-claim",
            "answers": [{"question_key": q["key"], "selected_option_id": "A"} for q in paper["questions"]],
        },
    )
    assert result.status_code == 200
    with app.state.sessions() as db:
        row = db.get(FinalTest, tid)
        original_score = row.result["score"]
        row.result = {
            **row.result,
            "learning_feedback": {**row.result["learning_feedback"], "status": "pending", "claimed_at": None},
        }
        db.commit()
    calls = []

    def generated(*args, **kwargs):
        calls.append(1)
        return final_tests.LearningFeedback(summary="保持复习", suggestions=[]), {}

    monkeypatch.setattr(final_tests, "generate", generated)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: final_tests.enrich_feedback(app.state.sessions, tid), range(2)))
    assert len(calls) == 1
    with app.state.sessions() as db:
        row = db.get(FinalTest, tid)
        assert row.result["score"] == original_score
        row.result = {
            **row.result,
            "learning_feedback": {**row.result["learning_feedback"], "status": "pending", "claimed_at": 1},
        }
        db.commit()
    final_tests.recover_feedback(app.state.sessions, now=2000)
    with app.state.sessions() as db:
        row = db.get(FinalTest, tid)
        assert row.result["learning_feedback"]["status"] == "fallback"
        assert row.result["learning_feedback"]["error_code"] == "interrupted"
        assert row.result["score"] == original_score
    assert len(calls) == 1


@pytest.mark.parametrize("change", ["role", "model", "disabled", "duplicate", "copied"])
def test_queued_final_test_revalidates_authority_model_and_generated_content(
    curriculum, provider, client, login, app, monkeypatch, change
):
    from aristotle_backend.curriculum_schemas import CreateTest
    from aristotle_backend.db import SystemSetting, User
    from aristotle_backend.final_tests import create_test

    headers = login()
    finish(client, headers)
    with app.state.sessions() as db:
        user = db.scalar(select(User).where(User.username == "student1"))
        row, created = create_test(
            LearnerAction(db, user, app.state.clock()),
            "root",
            CreateTest(request_id="queued-boundary", rules={"question_count": 2, "pass_score": 0.8}),
        )
        assert created
        test_id = row.id
        if change == "role":
            user.role = "maintainer"
        elif change == "disabled":
            db.add(SystemSetting(key="provider", data={"mode": "disabled"}))
        db.commit()
    if change == "model":
        monkeypatch.setenv("ARISTOTLE_LLM_MODEL", "changed-after-queue")
    if change in ("duplicate", "copied"):

        def malformed(request):
            content = json.loads(json.loads(request.content)["messages"][-1]["content"])
            stem = content["examples"][0]["stem"] if change == "copied" else "重复题干"
            sheet = {
                "questions": [
                    {
                        "stem": stem,
                        "options": [{"id": "A", "text": "正确"}, {"id": "B", "text": "错误"}],
                        "answer": {"option_id": "A"},
                        "explanation": "自编",
                        "bloom_level": "apply",
                    }
                    for _ in range(2)
                ]
            }
            if change == "copied":
                sheet["questions"][1]["stem"] = "另一道自编题"
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(sheet)}}]})

        transport = httpx.MockTransport(malformed)
    else:
        transport = app.state.model_transport
    result = run_generation(app.state.sessions, test_id, transport)
    assert result["status"] == "generation_failed"
    with app.state.sessions() as db:
        row = db.get(FinalTest, test_id)
        expected = {"role": "role_changed", "model": "settings_changed", "disabled": "disabled"}.get(
            change, "invalid_output"
        )
        assert row.error["code"] == expected
        assert row.questions == []
    assert run_generation(app.state.sessions, "nonexistent", transport) is None


def test_final_test_worker_once_closes_engine(app, monkeypatch):
    from aristotle_backend import db as database
    from aristotle_backend import final_tests

    class Engine:
        closed = False

        def dispose(self):
            self.closed = True

    engine = Engine()
    monkeypatch.setattr(database, "open_database", lambda url: (engine, app.state.sessions))
    monkeypatch.setattr("sys.argv", ["final-tests-worker", "--once"])
    final_tests.main()
    assert engine.closed


def test_delayed_feedback_uses_history_at_submission(curriculum, provider, client, login, app, monkeypatch):
    from aristotle_backend import curriculum_routes, final_tests

    monkeypatch.setattr(curriculum_routes, "enrich_feedback", lambda *args: None)
    headers = login()
    finish(client, headers)
    first = new_test(client, headers).json()["test_id"]
    assert not submit_sheet(client, headers, first, option="B")[0].json()["passed"]
    finish(client, headers, "other")
    second = new_test(client, headers).json()["test_id"]
    assert submit_sheet(client, headers, second)[0].json()["passed"]
    final_tests.enrich_feedback(app.state.sessions, first, app.state.model_transport)
    keys = {item["question_key"] for item in provider[0][-1]["recent_history"]}
    assert keys == {f"fixture-root-{i}:v1" for i in range(5)}


def test_feedback_recovery_ignores_active_claims_before_batch_limit(
    curriculum, provider, client, login, app, monkeypatch
):
    from aristotle_backend import curriculum_routes, final_tests

    monkeypatch.setattr(curriculum_routes, "enrich_feedback", lambda *args: None)
    headers = login()
    finish(client, headers)
    tid = new_test(client, headers).json()["test_id"]
    assert submit_sheet(client, headers, tid)[0].status_code == 200
    with app.state.sessions() as db:
        row = db.get(FinalTest, tid)
        # Twenty other workers hold recent claims. The next queued paper must still be found.
        for i in range(20):
            values = {c.name: getattr(row, c.name) for c in FinalTest.__table__.columns}
            feedback = {**row.result["learning_feedback"], "claimed_at": row.submitted_at}
            db.add(
                FinalTest(
                    **{
                        **values,
                        "id": str(uuid4()),
                        "request_id": str(uuid4()),
                        "version": i + 2,
                        "submitted_at": row.submitted_at - 1,
                        "result": {**row.result, "learning_feedback": feedback},
                    }
                )
            )
        now = row.submitted_at
        db.commit()
    recovered = []
    monkeypatch.setattr(final_tests, "enrich_feedback", lambda sessions, test_id: recovered.append(test_id))
    final_tests.recover_feedback(app.state.sessions, now=now)
    assert recovered == [tid]


@pytest.mark.parametrize("response_status", [200, 503])
def test_expired_generation_does_not_overwrite_recovery(
    curriculum, provider, client, login, app, monkeypatch, response_status
):
    from time import time

    from aristotle_backend import curriculum_routes

    monkeypatch.setattr(curriculum_routes, "run_generation", lambda *args: None)
    headers = login()
    finish(client, headers)
    tid = new_test(client, headers).json()["test_id"]
    replies = app.state.model_transport
    requests = []

    def interrupted(request):
        requests.append(request.url.path)
        expire_generating(app.state.sessions, now=time() + 1801)
        return replies.handle_request(request) if response_status == 200 else httpx.Response(503)

    result = run_generation(app.state.sessions, tid, httpx.MockTransport(interrupted))
    assert result == {"test_id": tid, "status": "generation_failed"}
    detail = client.get(f"/api/v1/ai-tests/{tid}", headers=headers).json()
    assert detail["error"]["code"] == "interrupted" and detail["questions"] == []
    assert run_generation(app.state.sessions, tid, app.state.model_transport) is None
    assert len(requests) == 1


@pytest.mark.parametrize("event", ["role_change", "worker_interrupted"])
def test_delayed_feedback_preserves_grade_and_fallback(
    curriculum, provider, client, login, app, monkeypatch, event
):
    from time import time

    from aristotle_backend import curriculum_routes, final_tests
    from aristotle_backend.db import User

    monkeypatch.setattr(curriculum_routes, "enrich_feedback", lambda *args: None)
    headers = login()
    finish(client, headers)
    tid = new_test(client, headers).json()["test_id"]
    submitted = submit_sheet(client, headers, tid)[0].json()
    assert submitted["passed"]
    if event == "role_change":
        with app.state.sessions() as db:
            user = db.get(User, db.get(FinalTest, tid).user_id)
            user.role = "maintainer"
            db.commit()

    calls = []

    def late_reply(request):
        calls.append(request.url.path)
        final_tests.recover_feedback(app.state.sessions, now=time() + 1801)
        return app.state.model_transport.handle_request(request)

    final_tests.enrich_feedback(app.state.sessions, tid, httpx.MockTransport(late_reply))
    with app.state.sessions() as db:
        result = db.get(FinalTest, tid).result
        assert result["score"] == submitted["score"] and result["events"] == submitted["events"]
        feedback = result["learning_feedback"]
        assert feedback["source"] == "rule" and feedback["status"] == "fallback"
        assert feedback["error_code"] == ("role_changed" if event == "role_change" else "interrupted")
    assert len(calls) == int(event == "worker_interrupted")
