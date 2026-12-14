"""Persistent student state survives sessions and server restarts on either database."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from threading import Barrier
from uuid import uuid4

from aristotle_backend.app import create_app
from aristotle_backend.db import LearningPortrait, Task
from fastapi.testclient import TestClient
from sqlalchemy import func, select

API = "/api/v1"
REVIEWS = API + "/knowledge-points/linear/reviews"
PORTRAIT = API + "/me/learning-portrait"


def post_twice(clients, path, concurrent, body=None):
    if not concurrent:
        return [client.post(path, json=body) for client in clients]
    barrier = Barrier(2)

    def post(client):
        barrier.wait(timeout=10)
        return client.post(path, json=body)

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(post, clients))


def submit(client, task, question, correct):
    answer = {"l1": "一对一", "l2": "0", "l3": "连续存储空间"}[question["question_id"]]
    body = {
        "question_key": question["key"],
        "submission_id": str(uuid4()),
        "selected": next(text for text in question["options"] if (text == answer) == correct),
    }
    path = f"{API}/tasks/{task['id']}/attempts"
    result = client.post(path, json=body)
    assert result.status_code == 200, result.text
    assert result.json()["correct"] is correct
    replay = client.post(path, json=body)
    assert replay.status_code == 200, replay.text
    assert replay.json()["replayed"] and replay.json()["id"] == result.json()["id"]


def unlocked(client):
    response = client.get(API + "/curriculum-progress")
    assert response.status_code == 200, response.text
    return response.json()["stack"]["unlocked"]


def test_concurrent_sessions_and_restart_preserve_round_portrait_and_owner(app, login, test_database_url):
    headers = [login(), login(), login("student2")]
    concurrent = app.state.engine.dialect.name == "postgresql"
    with ExitStack() as stack:
        sessions = [stack.enter_context(TestClient(create_app(test_database_url))) for _ in headers]
        for session, auth in zip(sessions, headers, strict=True):
            session.headers.update(auth)
        first, second, other = sessions
        responses = post_twice([first, second], REVIEWS, concurrent)
        assert sorted(response.status_code for response in responses) == [200, 201]
        task = responses[0].json()
        assert responses[1].json()["id"] == task["id"]
        assert not task["is_review"] and len(task["questions"]) == 3
        for question in task["questions"]:
            assert "answer" not in question
            submit(first, task, question, False)
        assert not unlocked(second)
        done = second.post(f"{API}/tasks/{task['id']}/actions", json={"action": "complete"})
        assert done.status_code == 200, done.text
        response = second.post(REVIEWS)
        assert response.status_code == 201, response.text
        review = response.json()
        assert review["is_review"] and review["id"] != task["id"]
        submit(first, review, review["questions"][0], True)
        assert not unlocked(second)
        submit(second, review, review["questions"][1], True)
        assert unlocked(first)
        assert first.get(API + "/history").json()["total"] == 5
        assert first.get(PORTRAIT).json() == {"portrait": None}
        request_id = str(uuid4())
        responses = post_twice([first, second], PORTRAIT, concurrent, {"request_id": request_id})
        assert all(response.status_code == 200 for response in responses)
        snapshot = responses[0].json()
        assert responses[1].json() == snapshot
        statistics = snapshot["portrait"]["statistics"]
        assert (statistics["total"], statistics["correct"], statistics["question_count"]) == (5, 2, 3)
        assert other.get(PORTRAIT).json() == {"portrait": None}
        assert other.get(f"{API}/tasks/{review['id']}").status_code == 404
        assert not unlocked(other)
    with TestClient(create_app(test_database_url)) as restarted:
        restarted.headers.update(headers[0])
        assert restarted.get(PORTRAIT).json() == snapshot
        response = restarted.post(REVIEWS)
        assert response.status_code == 200, response.text
        restored = response.json()
        assert restored["id"] == review["id"] and restored["question_keys"] == review["question_keys"]
        assert restored["questions"] == review["questions"]
        assert len(restored["attempts"]) == 2 and unlocked(restarted)
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Task).where(Task.user_id == "student1")) == 2
        assert (
            db.scalar(
                select(func.count())
                .select_from(LearningPortrait)
                .where(LearningPortrait.user_id == "student1", LearningPortrait.request_id == request_id)
            )
            == 1
        )
