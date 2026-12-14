"""Check the actual 12-item demonstration and compatibility with historical tasks."""

from collections import Counter
from uuid import uuid4

from aristotle_backend.db import Question, Task
from aristotle_backend.design_seed import seed_design_flow
from aristotle_backend.option_order import balanced_orders, display_options
from sqlalchemy import select


def test_linear_and_stack_answer_positions_in_initial_and_review_rounds(app, client, login):
    seed_design_flow(app.state.sessions)
    headers = login()
    with app.state.sessions() as db:
        answers = dict(db.execute(select(Question.key, Question.answer)).all())
    for point, count in [("linear", 1), ("stack", 3)]:
        for review in (False, True):
            response = client.post(f"/api/v1/knowledge-points/{point}/reviews", headers=headers)
            assert response.status_code == 201, response.text
            task = response.json()
            assert task["is_review"] is review
            path = f"/api/v1/tasks/{task['id']}"
            positions = Counter()
            for q in task["questions"]:
                key = q["key"]
                positions[q["options"].index(answers[key])] += 1
                body = {"question_key": key, "selected": answers[key], "submission_id": str(uuid4())}
                assert client.post(path + "/attempts", headers=headers, json=body).json()["correct"]
            assert positions == {0: count, 1: count, 2: count}
            assert client.post(path + "/actions", headers=headers, json={"action": "complete"}).is_success
            assert client.get(path, headers=headers).json()["questions"] == task["questions"]


def test_historical_order_and_position_dependent_choices():
    options = ["栈", "队列", "以上都对"]
    q = Question(key="fixed", prompt="哪些属于线性结构？", options=options, answer=options[2], explanation="")
    assert balanced_orders([q]) == {}
    assert display_options(Task(decision={}), q.key, options) == options
