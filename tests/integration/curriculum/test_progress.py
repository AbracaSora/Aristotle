"""Prerequisites, corrections, practice history and task recovery."""

import json
from uuid import uuid4

import pytest
from aristotle_backend.db import Attempt, Task, TaskQuestion
from sqlalchemy import func, select

from .helpers import finish, new_test, state, submit_sheet, task


def test_latest_answers_gate_each_completed_predecessor(curriculum, client, login):
    h, other = login(), login("student2")
    structure = client.get("/api/v1/subjects", headers=h).json()
    assert len(structure) == 4 and isinstance(structure, list)
    assert structure[0]["chapters"][0]["knowledge_points"][0]["preset_set"]["question_count"] == 5
    assert "mastery_status" not in json.dumps(structure)
    assert state(client, h, "child")["unmet_prerequisite_ids"] == ["root", "other"]
    assert client.get("/api/v1/knowledge-points/child/questions", headers=h).status_code == 409
    assert (
        client.post(
            "/api/v1/tasks", headers=h, json={"mode": "practice", "knowledge_id": "child"}
        ).status_code
        == 409
    )
    original = finish(client, h)
    assert state(client, h)["status"] == "completed"
    assert state(client, h, "child")["unmet_prerequisite_ids"] == ["root", "other"]
    three = task(client, h, "other")
    for i, q in enumerate(three["questions"]):
        res = client.post(
            f"/api/v1/tasks/{three['id']}/attempts",
            headers=h,
            json={
                "question_key": q["key"],
                "selected_option_id": "A" if i < 2 else "B",
                "submission_id": str(uuid4()),
            },
        )
        assert res.status_code == 200
        assert state(client, h, "other")["prerequisite_qualified"] == (i == 2)
    assert state(client, h, "child")["unmet_prerequisite_ids"] == ["root"]
    assert state(client, other)["completed_count"] == 0
    detail = client.get("/api/v1/knowledge-points/root/progress-detail", headers=h).json()
    assert detail["mastery_status"] == "covered" and detail["accuracy"] == 0
    assert detail["preset_completed"] == 5 and detail["attempt_count"] == 5
    retry_url = f"/api/v1/tasks/{original['id']}/retry-preset"
    assert client.post(retry_url, headers=other).status_code == 404
    retry = client.post(retry_url, headers=h)
    assert retry.status_code == 201, retry.text
    repeat = retry.json()
    assert client.post(retry_url, headers=h).json()["id"] == repeat["id"] == task(client, h)["id"]
    for i, q in enumerate(repeat["questions"]):
        response = client.post(
            f"/api/v1/tasks/{repeat['id']}/attempts",
            headers=h,
            json={"question_key": q["key"], "selected_option_id": "A", "submission_id": str(uuid4())},
        )
        assert response.status_code == 200, response.text
        assert state(client, h, "child")["unlocked"] == (i >= 3)
    assert state(client, h)["completed_count"] == 5
    assert state(client, h)["latest_correct_count"] == 5
    assert state(client, other, "child")["status"] == "locked"
    third = client.post(f"/api/v1/tasks/{repeat['id']}/retry-preset", headers=h).json()
    for q in third["questions"][:2]:
        client.post(
            f"/api/v1/tasks/{third['id']}/attempts",
            headers=h,
            json={"question_key": q["key"], "selected_option_id": "B", "submission_id": str(uuid4())},
        )
    assert state(client, h)["latest_correct_count"] == 3
    assert state(client, h)["prerequisite_qualified"]
    assert state(client, h, "child")["unmet_prerequisite_ids"] == []
    batch = client.get("/api/v1/progress", headers=h).json()
    assert all(v == state(client, h, v["knowledge_id"]) for v in batch)
    assert len(client.get("/api/v1/progress?subject_id=computer-organization", headers=h).json()) == 1
    assert client.get("/api/v1/progress?subject_id=unknown", headers=h).status_code == 404
    assert state(client, h, "empty")["status"] == "available"
    assert not state(client, h, "empty")["ai_test_eligible"]
    empty = client.get("/api/v1/knowledge-points/empty/progress-detail", headers=h).json()
    assert empty["completion_rate"] is None and empty["accuracy"] is None and empty["mastery_status"] == "new"
    assert state(client, h, "empty-child")["status"] == "locked"
    assert new_test(client, h, "empty").status_code == 409


def test_unlocked_child_keeps_issued_tasks_and_papers(curriculum, provider, client, login, app):
    h = login()
    finish(client, h, option="A")
    other = finish(client, h, "other", option="A")
    child = finish(client, h, "child", option="A")
    paper = new_test(client, h, "child").json()["test_id"]
    child_retry = client.post(f"/api/v1/tasks/{child['id']}/retry-preset", headers=h).json()
    # Keep the clock fixed so two successive corrections cannot rely on UUID ordering.
    timestamp = app.state.clock()
    app.state.clock = lambda: timestamp

    def answer(t, number, option):
        return client.post(
            f"/api/v1/tasks/{t['id']}/attempts",
            headers=h,
            json={
                "question_key": t["questions"][number]["key"],
                "selected_option_id": option,
                "submission_id": str(uuid4()),
            },
        )

    repeat = client.post(f"/api/v1/tasks/{other['id']}/retry-preset", headers=h).json()
    for i in range(3):
        assert answer(repeat, i, "B").status_code == 200
    assert state(client, h, "other")["latest_correct_count"] == 0
    assert state(client, h, "child")["unlocked"]
    assert answer(child_retry, 0, "A").status_code == 200
    response, sheet = submit_sheet(client, h, paper)
    assert response.status_code == 200 and response.json()["passed"]
    assert state(client, h, "child")["passed_test_id"] == paper
    # Replay an earlier answer without recording another attempt.
    assert answer(child, 0, "A").json()["replayed"]
    corrections = client.post(f"/api/v1/tasks/{repeat['id']}/retry-preset", headers=h).json()
    for i in range(2):
        assert answer(corrections, i, "A").status_code == 200
    assert state(client, h, "other")["latest_correct_count"] == 2
    assert state(client, h, "child")["unlocked"]
    assert answer(child_retry, 0, "A").status_code == 200
    result = client.post(f"/api/v1/ai-tests/{paper}/submit", headers=h, json=sheet)
    assert result.status_code == 200 and result.json()["passed"]
    assert state(client, h, "root")["passed_test_id"] is None


@pytest.mark.parametrize("scope_ids", [["root", "other", "child"], ["child"]])
def test_map_uses_course_gate_after_corrections(curriculum, app, client, login, scope_ids):
    from aristotle_backend.db import DiagnosticRound, LearningScope

    h = login()
    with app.state.sessions() as db:
        scope = LearningScope(
            id="contract",
            title="课程",
            published=True,
            description="测试",
            knowledge_ids=scope_ids,
        )
        db.add(scope)
        db.flush()
        db.add(
            DiagnosticRound(
                id="historical",
                scope_id="contract",
                user_id="student1",
                blueprint=[],
                selection={"kind": "initial", "knowledge_ids": scope_ids, "levels": ["understand"]},
                status="completed",
                created_at=1,
            )
        )
        db.commit()
    assert client.patch("/api/v1/learning-scope", headers=h, json={"scope_id": "contract"}).status_code == 200
    path = "/api/v1/tasks"
    assert client.post(path, headers=h, json={}).status_code == 422
    assert client.post(path, headers=h, json={"knowledge_id": "child"}).status_code == 409
    finish(client, h, option="A")
    other = finish(client, h, "other", option="B")
    url = f"/api/v1/tasks/{other['id']}/retry-preset"
    repeat = client.post(url, headers=h).json()
    for i, q in enumerate(repeat["questions"]):
        client.post(
            f"/api/v1/tasks/{repeat['id']}/attempts",
            headers=h,
            json={
                "question_key": q["key"],
                "selected_option_id": "A" if i < 2 else "B",
                "submission_id": str(uuid4()),
            },
        ).raise_for_status()
    eligible = client.post("/api/v1/tasks", headers=h, json={"knowledge_id": "child"})
    assert eligible.status_code == 201, eligible.text
    active = eligible.json()["id"]
    wrong = client.post(f"/api/v1/tasks/{repeat['id']}/retry-preset", headers=h).json()
    client.post(
        f"/api/v1/tasks/{wrong['id']}/attempts",
        headers=h,
        json={
            "question_key": repeat["questions"][0]["key"],
            "selected_option_id": "B",
            "submission_id": str(uuid4()),
        },
    ).raise_for_status()
    context = client.get("/api/v1/learning-context", headers=h).json()
    assert context["current_task"] is None
    assert context["stage"] == "map"
    assert client.get(f"/api/v1/tasks/{active}", headers=h).is_success
    resumed = client.post(path, headers=h, json={"knowledge_id": "child"})
    assert resumed.status_code == 200 and resumed.json()["id"] == active
    assert client.post(path, headers=h, json={}).status_code == 422


def test_hundred_submissions_survive_response_loss_and_app_restart(
    curriculum, client, login, test_database_url
):
    from aristotle_backend.app import create_app
    from fastapi.testclient import TestClient

    h = login()
    current = task(client, h)
    saved = []

    def submit_fifty(active, round_offset):
        nonlocal current
        for r in range(round_offset, round_offset + 10):
            if r:
                repeat = active.post(f"/api/v1/tasks/{current['id']}/retry-preset", headers=h)
                assert repeat.status_code == 201
                current = repeat.json()
            for i, q in enumerate(current["questions"]):
                path = f"/api/v1/tasks/{current['id']}/attempts"
                body = {
                    "question_key": q["key"],
                    "selected_option_id": "B" if i == 4 else "A",
                    "submission_id": str(uuid4()),
                }
                # Drop the first response. The caller only sees its idempotent retry.
                active.post(path, headers=h, json=body)
                replay = active.post(path, headers=h, json=body)
                assert replay.status_code == 200, replay.text
                result = replay.json()
                assert result["replayed"] and result["correct"] == (i != 4)
                saved.append((path, body, result["attempt_id"]))

    submit_fifty(client, 0)
    restarted = create_app(test_database_url)
    try:
        with TestClient(restarted) as second:
            for path, body, attempt_id in saved:
                replay = second.post(path, headers=h, json=body).json()
                assert replay["replayed"] and replay["attempt_id"] == attempt_id
            submit_fifty(second, 10)
            detail = second.get("/api/v1/knowledge-points/root/progress-detail", headers=h).json()
            assert (detail["attempt_count"], detail["correct_attempt_count"]) == (100, 80)
            assert (detail["preset_completed"], detail["latest_correct_count"]) == (5, 4)
            assert detail["prerequisite_qualified"] and detail["mastery_status"] == "covered"
            assert len({attempt_id for _, _, attempt_id in saved}) == 100
    finally:
        restarted.state.engine.dispose()


def test_preset_complete_bank_resume_privacy_and_text_compatibility(curriculum, client, login, app):
    h, other = login(), login("student2")
    public = client.get("/api/v1/knowledge-points/root/questions", headers=h).json()
    assert len(public) == 5 and all("answer" not in q and "explanation" not in q for q in public)
    t = task(client, h)
    assert len(t["questions"]) == 5  # Old recommender only provided 3.
    assert client.get(f"/api/v1/tasks/{t['id']}", headers=other).status_code == 404
    path = f"/api/v1/tasks/{t['id']}/attempts"
    body = {"question_key": public[0]["key"], "selected_option_id": "B", "submission_id": "fixed-submission"}
    first = client.post(path, headers=h, json=body)
    assert first.status_code == 200, first.text
    assert first.json()["answer"] == {"option_id": "A"} and not first.json()["correct"]
    assert client.post(path, headers=h, json=body).json()["replayed"]
    assert client.post(path, headers=h, json={**body, "selected_option_id": "A"}).status_code == 409
    assert client.post(path, headers=h, json={**body, "selected": "正确选项"}).status_code == 422
    assert client.post(path, headers=h, json={**body, "selected_option_id": "Z"}).status_code == 422
    assert client.post(path, headers=other, json=body).status_code == 404
    legacy = client.post(
        path,
        headers=h,
        json={"question_key": public[1]["key"], "selected": "正确选项", "submission_id": "legacy-selection"},
    )
    assert legacy.status_code == 200 and legacy.json()["answer"] == "正确选项"
    resumed = client.post("/api/v1/tasks", headers=h, json={"mode": "practice", "knowledge_id": "root"})
    assert resumed.status_code == 200
    assert resumed.json()["id"] == t["id"] and len(resumed.json()["attempts"]) == 2
    assert resumed.json()["next_question_key"] == public[2]["key"]
    assert state(client, h)["completed_count"] == 2
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Attempt)) == 2


def test_diagnostic_history_counts_and_does_not_inflate_repeats(curriculum, client, login, app):
    h = login()
    with app.state.sessions() as db:
        t = Task(
            id="historical",
            user_id="student1",
            mode="diagnostic",
            graph_version="contract-fixture",
            decision={},
            evidence_snapshot=[],
            created_at=1,
        )
        db.add(t)
        db.flush()
        key = curriculum["questions"][0]["key"]
        db.add(TaskQuestion(task_id=t.id, question_key=key, position=0))
        db.add(
            Attempt(
                id="historical-answer",
                user_id="student1",
                task_id=t.id,
                question_key=key,
                submission_id="historical-submit",
                selected="错误选项",
                correct=False,
                created_at=1,
            )
        )
        db.commit()
    assert state(client, h)["completed_count"] == 1
    finish(client, h, option="A")
    detail = client.get("/api/v1/knowledge-points/root/progress-detail", headers=h).json()
    assert detail["preset_completed"] == 5 and detail["attempt_count"] == 6
    assert detail["accuracy"] == pytest.approx(5 / 6)


def test_submission_id_scope_is_user_and_task(curriculum, client, login):
    h = login()
    for kid in ["root", "other"]:
        t = task(client, h, kid)
        r = client.post(
            f"/api/v1/tasks/{t['id']}/attempts",
            headers=h,
            json={"question_key": t["question_keys"][0], "selected_option_id": "B", "submission_id": "s"},
        )
        assert r.status_code == 200, r.text
    assert state(client, h)["completed_count"] == state(client, h, "other")["completed_count"] == 1


def test_repractice_shuffles_full_set_and_persists_resume_order(curriculum, app, client, login, monkeypatch):
    h = login()
    original = finish(client, h)
    monkeypatch.setattr("aristotle_backend.task_storage.SystemRandom.shuffle", lambda _, keys: keys.reverse())
    url = f"/api/v1/tasks/{original['id']}/retry-preset"
    response = client.post(url, headers=h)
    assert response.status_code == 201, response.text
    repeat = response.json()
    assert repeat["question_keys"] == original["question_keys"][::-1]
    assert [q["key"] for q in repeat["questions"]] == repeat["question_keys"]
    restored = client.post(url, headers=h)
    assert restored.status_code == 200
    assert restored.json()["question_keys"] == repeat["question_keys"]
    assert task(client, h)["question_keys"] == repeat["question_keys"]
    with app.state.sessions() as db:
        positions = list(
            db.scalars(
                select(TaskQuestion.question_key)
                .where(TaskQuestion.task_id == repeat["id"])
                .order_by(TaskQuestion.position)
            )
        )
        assert positions == repeat["question_keys"]


def test_preset_display_keeps_published_option_ids(curriculum, client, login):
    h = login()
    first = task(client, h)
    options = [q["options"] for q in first["questions"]]
    assert "option_orders" not in first
    assert sorted([o["id"] for o in row].index("A") for row in options) in (
        [0, 0, 0, 1, 1],
        [0, 0, 1, 1, 1],
    )
    q = next(q for q in first["questions"] if q["options"][1]["id"] == "A")
    assert q["options"][1]["text"] == "正确选项"
    path = f"/api/v1/tasks/{first['id']}"
    body = {"question_key": q["key"], "selected_option_id": "A", "submission_id": "stable-option"}
    result = client.post(path + "/attempts", headers=h, json=body).json()
    assert result["correct"] and result["answer"] == {"option_id": "A"}
    assert client.get(path, headers=h).json()["questions"] == first["questions"]


def test_preset_sheet_preserves_option_ids_and_supports_retry(curriculum, client, login):
    h = login()
    original = task(client, h)
    url = f"/api/v1/tasks/{original['id']}/submit"
    body = {
        "answers": [
            {"question_key": q["key"], "selected_option_id": "A", "submission_id": str(uuid4())}
            for q in original["questions"]
        ]
    }
    response = client.post(url, headers=h, json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["next_question_key"] is None
    assert len(result["attempts"]) == 5
    assert all(a["selected_option_id"] == "A" for a in result["attempts"])
    assert client.post(url, headers=h, json=body).json() == result
    assert state(client, h)["completed_count"] == 5
