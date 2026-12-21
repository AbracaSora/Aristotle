"""Graph rounds persist every answer without changing historical diagnosis."""

from uuid import uuid4

import pytest
from aristotle_backend.db import Attempt, Graph, Question, Task, TaskQuestion
from sqlalchemy import func, select


@pytest.fixture
def graph_bank(app):
    with app.state.sessions.begin() as db:
        db.add(
            Graph(
                version="practice-test",
                nodes=[
                    {"id": "root", "name": "基础", "prerequisites": []},
                    {"id": "child", "name": "后继", "prerequisites": ["root", "empty"]},
                    {"id": "next", "name": "后续", "prerequisites": ["root"]},
                    {"id": "empty", "name": "空点", "prerequisites": []},
                ],
            )
        )
        for kid, count in [("root", 4), ("child", 1), ("next", 1)]:
            for i in range(count):
                qid = f"graph_{kid}_{i}"
                db.add(
                    Question(
                        key=qid + ":v1",
                        question_id=qid,
                        version=1,
                        knowledge_id=kid,
                        prompt=f"题目{i}",
                        options=["对", "错"],
                        answer="对",
                        explanation="解析",
                        source="测试",
                        status="published",
                        level="remember",
                        dataset="test",
                    )
                )
    return app


def enter(client, h, knowledge="root"):
    return client.post(f"/api/v1/knowledge-points/{knowledge}/reviews", headers=h)


def answer(client, h, task, key, correct=True, submission=None):
    return client.post(
        f"/api/v1/tasks/{task['id']}/attempts",
        headers=h,
        json={
            "question_key": key,
            "selected": "对" if correct else "错",
            "submission_id": submission or str(uuid4()),
        },
    )


def complete(client, h, task):
    return client.post(f"/api/v1/tasks/{task['id']}/actions", headers=h, json={"action": "complete"})


def progress(client, h):
    return client.get("/api/v1/curriculum-progress", headers=h).json()


def test_all_questions_resume_review_and_diagnostic_isolation(graph_bank, client, login, monkeypatch):
    h, other = login(), login("student2")
    before = client.get("/api/v1/learning-state", headers=h).json()
    first = enter(client, h)
    assert first.status_code == 201, first.text
    task = first.json()
    assert not task["is_review"] and len(task["questions"]) == 4
    assert all("answer" not in q for q in task["questions"])
    assert complete(client, h, task).status_code == 409
    key, submission = task["question_keys"][0], str(uuid4())
    assert answer(client, h, task, key, False, submission).status_code == 200
    assert answer(client, h, task, key, False, submission).json()["replayed"]
    assert answer(client, h, task, key, True, submission).status_code == 409
    resumed = enter(client, h)
    assert resumed.status_code == 200 and resumed.json()["id"] == task["id"]
    assert resumed.json()["question_keys"] == task["question_keys"]
    assert len(resumed.json()["attempts"]) == 1
    assert client.get(f"/api/v1/tasks/{task['id']}", headers=other).status_code == 404
    for key in task["question_keys"][1:]:
        assert answer(client, h, task, key, False).status_code == 200
    assert complete(client, h, task).json()["task"]["lifecycle"] == "completed"
    assert complete(client, h, task).status_code == 200
    monkeypatch.setattr(
        "aristotle_backend.graph_practice.SystemRandom.shuffle", lambda _, keys: keys.reverse()
    )
    review = enter(client, h).json()
    assert review["is_review"] and review["id"] != task["id"]
    assert review["question_keys"] == task["question_keys"][::-1]
    assert enter(client, h).json()["question_keys"] == review["question_keys"]
    assert client.get("/api/v1/learning-state", headers=h).json() == before
    assert client.get("/api/v1/history", headers=h).json()["total"] == 4
    assert progress(client, other)["root"]["completed"] == 0


def test_each_latest_answer_unlocks_and_mistakes_preserve_existing_tasks(graph_bank, client, login):
    h = login()
    assert enter(client, h, "next").status_code == 409
    first = enter(client, h).json()
    for key in first["question_keys"]:
        assert answer(client, h, first, key, False).status_code == 200
    assert complete(client, h, first).status_code == 200
    review = enter(client, h).json()
    for index, key in enumerate(review["question_keys"][:3]):
        assert answer(client, h, review, key).status_code == 200
        value = progress(client, h)
        assert value["root"]["latest_correct_count"] == index + 1
        assert value["root"]["required_correct_count"] == 3
        assert value["next"]["unlocked"] == (index == 2)
    assert not progress(client, h)["child"]["unlocked"]
    assert progress(client, h)["child"]["unmet_prerequisite_ids"] == ["empty"]
    child = enter(client, h, "next").json()
    assert answer(client, h, review, review["question_keys"][3], False).status_code == 200
    assert complete(client, h, review).status_code == 200
    next_review = enter(client, h).json()
    previously_correct = review["question_keys"][0]
    assert answer(client, h, next_review, previously_correct, False).status_code == 200
    assert progress(client, h)["next"]["unlocked"]
    assert progress(client, h)["root"]["latest_correct_count"] == 2
    assert answer(client, h, child, child["question_keys"][0]).status_code == 200
    assert complete(client, h, child).status_code == 200


def test_question_set_change_supersedes_round_and_latest_version_only(graph_bank, client, login):
    h = login()
    first = enter(client, h).json()
    old = first["question_keys"][0]
    with graph_bank.state.sessions.begin() as db:
        q = db.get(Question, old)
        db.add(
            Question(
                key=q.question_id + ":v2",
                question_id=q.question_id,
                version=2,
                knowledge_id=q.knowledge_id,
                prompt=q.prompt,
                options=q.options,
                answer=q.answer,
                explanation=q.explanation,
                source=q.source,
                status="published",
                level=q.level,
            )
        )
    assert answer(client, h, first, old).status_code == 409
    current = enter(client, h).json()
    assert current["id"] != first["id"] and old not in current["question_keys"]
    assert progress(client, h)["root"]["total"] == 4
    with graph_bank.state.sessions() as db:
        assert db.get(Task, first["id"]).decision["lifecycle"] == "superseded"
        positions = list(
            db.scalars(
                select(TaskQuestion.question_key)
                .where(TaskQuestion.task_id == current["id"])
                .order_by(TaskQuestion.position)
            )
        )
        assert positions == current["question_keys"]
        assert db.scalar(select(func.count()).select_from(Attempt)) == 0
    assert enter(client, h, "missing").status_code == 404
    assert enter(client, h, "empty").status_code == 409


def test_legacy_answers_count_but_new_rounds_never_overwrite_them(graph_bank, client, login):
    h = login()
    with graph_bank.state.sessions.begin() as db:
        keys = [f"graph_root_{i}:v1" for i in range(4)]
        old = Task(
            id="historical",
            user_id="student1",
            mode="diagnostic",
            graph_version="practice-test",
            decision={"knowledge_id": "root", "question_keys": keys},
            evidence_snapshot=[],
            created_at=1,
        )
        db.add(old)
        db.flush()
        for index, key in enumerate(keys):
            db.add(
                Attempt(
                    id=f"old-{index}",
                    user_id="student1",
                    task_id=old.id,
                    question_key=key,
                    submission_id=f"old-{index}",
                    selected="对",
                    correct=True,
                    created_at=2,
                )
            )
    assert progress(client, h)["next"]["unlocked"]
    task = enter(client, h).json()
    assert task["is_review"]
    assert answer(client, h, task, keys[0], False).status_code == 200
    assert progress(client, h)["root"]["latest_correct_count"] == 3
    with graph_bank.state.sessions() as db:
        assert all(db.get(Attempt, f"old-{index}").correct for index in range(4))


def test_empty_graph_error_latest_unlabelled_and_closed_round_rejected(graph_bank, client, login):
    h = login()
    task = enter(client, h).json()
    assert (
        client.post(
            f"/api/v1/tasks/{task['id']}/actions", headers=h, json={"action": "skip", "reason": "退出"}
        ).status_code
        == 409
    )
    for key in task["question_keys"]:
        assert answer(client, h, task, key).status_code == 200
    assert complete(client, h, task).status_code == 200
    from aristotle_backend.graph_practice import assert_graph_actionable
    from fastapi import HTTPException

    with graph_bank.state.sessions() as db:
        with pytest.raises(HTTPException, match="本轮已结束"):
            assert_graph_actionable(db, db.get(Task, task["id"]))
    with graph_bank.state.sessions.begin() as db:
        q = db.get(Question, task["question_keys"][0])
        db.add(
            Question(
                key=q.question_id + ":v2",
                question_id=q.question_id,
                version=2,
                knowledge_id=q.knowledge_id,
                prompt=q.prompt,
                options=q.options,
                answer=q.answer,
                explanation=q.explanation,
                source=q.source,
                status="published",
                level=None,
            )
        )
    assert progress(client, h)["root"]["total"] == 3
    current = enter(client, h).json()
    with graph_bank.state.sessions.begin() as db:
        db.add(
            Graph(
                version="new-structure",
                nodes=db.scalar(select(Graph).where(Graph.version == "practice-test")).nodes,
            )
        )
    assert answer(client, h, current, current["question_keys"][0]).status_code == 409
    assert enter(client, h).status_code == 201


def test_published_curriculum_closes_old_graph_submission(graph_bank, client, login):
    from aristotle_backend.db import CurriculumChapter, CurriculumPoint, CurriculumSubject

    h = login()
    task = enter(client, h).json()
    with graph_bank.state.sessions.begin() as db:
        db.add(CurriculumSubject(id="published-subject", data={"status": "published"}))
        db.flush()
        db.add(
            CurriculumChapter(
                id="published-chapter", subject_id="published-subject", data={"status": "published"}
            )
        )
        db.flush()
        db.add(
            CurriculumPoint(
                id="published-point",
                chapter_id="published-chapter",
                graph_version="practice-test",
                data={"status": "published"},
                updated_at=1,
            )
        )
    assert enter(client, h).status_code == 409
    assert answer(client, h, task, task["question_keys"][0]).status_code == 409
    assert complete(client, h, task).status_code == 409


@pytest.mark.parametrize(
    "levels,expected", [(["apply"], "apply"), (["evaluate"], "evaluate"), (["remember", "analyze"], None)]
)
def test_graph_target_uses_actual_question_dimensions(graph_bank, client, login, levels, expected):
    with graph_bank.state.sessions.begin() as db:
        rows = list(
            db.scalars(select(Question).where(Question.knowledge_id == "root").order_by(Question.key))
        )
        for index, question in enumerate(rows):
            question.level = levels[index % len(levels)]
    h = login()
    first = enter(client, h)
    assert first.status_code == 201, first.text
    task = first.json()
    assert task["target_level"] == expected
    assert {q["level"] for q in task["questions"]} == set(levels)
    restored = enter(client, h)
    assert restored.status_code == 200 and restored.json()["id"] == task["id"]
    assert restored.json()["target_level"] == expected
    fetched = client.get(f"/api/v1/tasks/{task['id']}", headers=h)
    assert fetched.status_code == 200 and fetched.json()["target_level"] == expected
    for key in task["question_keys"]:
        assert answer(client, h, task, key).status_code == 200
    finished = complete(client, h, task)
    assert finished.status_code == 200, finished.text
    assert finished.json()["task"]["target_level"] == expected
    assert complete(client, h, task).json()["task"]["target_level"] == expected
    reviewed = enter(client, h).json()
    assert reviewed["is_review"] and reviewed["target_level"] == expected
    with graph_bank.state.sessions() as db:
        assert db.get(Task, reviewed["id"]).decision["target_level"] == expected


def test_mixed_graph_attempt_can_request_explanation_without_task_target(
    graph_bank, client, login, monkeypatch
):
    from aristotle_backend.db import LearningResource, ServiceJob

    monkeypatch.setenv("ARISTOTLE_LLM_LOCAL", "1")
    monkeypatch.setenv("ARISTOTLE_LLM_BASE_URL", "http://127.0.0.1")
    monkeypatch.setenv("ARISTOTLE_LLM_MODEL", "graph-contract")
    monkeypatch.setenv("ARISTOTLE_INLINE_WORKER", "0")
    with graph_bank.state.sessions.begin() as db:
        db.get(Question, "graph_root_0:v1").level = "apply"
        db.add(
            LearningResource(
                id="root-source",
                knowledge_id="root",
                title="基础资料",
                text="授权的公开概念资料",
                source="公开测试来源",
            )
        )
    h = login()
    task = enter(client, h).json()
    assert task["target_level"] is None
    attempt = answer(client, h, task, task["question_keys"][0]).json()
    deprecated = client.post(f"/api/v1/tasks/{task['id']}/explanation", headers=h)
    assert deprecated.status_code == 501
    response = client.post(
        "/api/v1/explanations",
        headers=h,
        json={
            "knowledge_id": "root",
            "query": "请解释这道题",
            "source_keys": ["public:root-source:0"],
            "allow_external": True,
            "attempt_id": attempt["id"],
        },
    )
    assert response.status_code == 202, response.text
    with graph_bank.state.sessions() as db:
        job = db.get(ServiceJob, response.json()["id"])
        assert job.params["attempt_id"] == attempt["id"]
        assert "target_level" not in job.params
        assert db.get(Task, task["id"]).decision["target_level"] is None


def test_option_order_is_balanced_stable_and_graded_as_displayed(graph_bank, client, login):
    h = login()
    task = enter(client, h).json()
    questions = task["questions"]
    assert "option_orders" not in task
    assert sorted(q["options"].index("对") for q in questions) == [0, 0, 1, 1]
    q = next(q for q in questions if q["options"][1] == "对")
    path = f"/api/v1/tasks/{task['id']}"
    body = {"question_key": q["key"], "selected_option_id": "B", "submission_id": str(uuid4())}
    result = client.post(path + "/attempts", headers=h, json=body).json()
    assert result["correct"] and result["answer"] == {"option_id": "B"}
    assert client.post(path + "/attempts", headers=h, json=body).json()["replayed"]
    assert client.get(path, headers=h).json()["questions"] == questions
    assert enter(client, h).json()["questions"] == questions
    with graph_bank.state.sessions() as db:
        assert db.get(Question, q["key"]).options == ["对", "错"]


def test_graph_sheet_atomic_resume_and_replay(graph_bank, client, login):
    h = login()
    task = enter(client, h).json()
    url = f"/api/v1/tasks/{task['id']}/submit"
    items = [
        {"question_key": q["key"], "selected": "对", "submission_id": str(uuid4())} for q in task["questions"]
    ]

    def send(rows):
        return client.post(url, headers=h, json={"answers": rows})

    assert client.post(url, headers=login("student2"), json={"answers": items}).status_code == 404
    assert send(items[:-1]).status_code == 422
    assert send(items + items[:1]).status_code == 422
    assert send([*items[:-1], dict(items[-1], selected="无效")]).status_code == 422
    assert progress(client, h)["root"]["completed"] == 0
    assert answer(client, h, task, items[0]["question_key"], False, items[0]["submission_id"]).is_success
    assert send(items).status_code == 409
    assert send([dict(items[1], submission_id=items[0]["submission_id"]), *items[2:]]).status_code == 409
    result = send(items[1:])
    assert result.status_code == 200, result.text
    saved = result.json()
    assert saved["lifecycle"] == "completed" and saved["feedback"]["correct"] == 3
    assert progress(client, h)["next"]["unlocked"]
    assert send(items[1:]).json()["attempts"] == saved["attempts"]
    assert send([dict(items[1], selected="错"), *items[2:]]).status_code == 409
    assert client.get("/api/v1/history", headers=h).json()["total"] == 4
    again = enter(client, h).json()
    assert again["is_review"] and again["id"] != task["id"]
    url = f"/api/v1/tasks/{again['id']}/submit"
    assert send([dict(item, selected="错") for item in items]).json()["feedback"]["correct"] == 0
    assert progress(client, h)["next"]["unlocked"]
