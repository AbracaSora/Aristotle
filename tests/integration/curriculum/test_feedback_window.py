"""The feedback model sees recent corrections, bounded at twenty individual answers."""

from uuid import uuid4

from .helpers import finish, new_test, submit_sheet


def correct_round(client, headers, task):
    response = client.post(f"/api/v1/tasks/{task['id']}/retry-preset", headers=headers)
    assert response.status_code == 201
    repeat = response.json()
    for question in repeat["questions"]:
        answer = client.post(
            f"/api/v1/tasks/{repeat['id']}/attempts",
            headers=headers,
            json={
                "question_key": question["key"],
                "selected_option_id": "A",
                "submission_id": str(uuid4()),
            },
        )
        assert answer.status_code == 200 and answer.json()["correct"]
    return repeat


def test_all_three_mistakes_and_corrections_reach_feedback(curriculum, provider, client, login):
    headers = login()
    correct_round(client, headers, finish(client, headers, "other"))
    finish(client, login("student2"), "root")
    tid = new_test(client, headers, "other").json()["test_id"]
    result, _ = submit_sheet(client, headers, tid)
    assert result.json()["learning_feedback"]["history_count"] == 6
    history = provider[0][-1]["recent_history"]
    assert [item["correct"] for item in history] == [True] * 3 + [False] * 3
    assert {row["question_key"] for row in history[:3]} == {row["question_key"] for row in history[3:]}
    assert all(row["knowledge_id"] == "other" for row in history)


def test_feedback_caps_combined_history_before_current_paper(curriculum, provider, client, login):
    headers = login()
    task = finish(client, headers)
    for _ in range(3):
        task = correct_round(client, headers, task)
    first = new_test(client, headers).json()["test_id"]
    assert not submit_sheet(client, headers, first, option="B")[0].json()["passed"]
    second = new_test(client, headers).json()["test_id"]
    result, _ = submit_sheet(client, headers, second)
    assert result.json()["learning_feedback"]["history_count"] == 20
    history = provider[0][-1]["recent_history"]
    assert len(history) == 20
    assert all(item["question_key"].startswith(f"ai-{first}-") for item in history[:2])
    assert [item["correct"] for item in history[2:]] == [True] * 15 + [False] * 3
