"""Check frozen assignment, irreversible progression and isolated evidence over real HTTP routes."""

from collections import Counter
from uuid import uuid4

import httpx2
import pytest

from .helpers import finish, new_test, state, submit_sheet, task
from .test_adaptive_corrections import answer_variant

ROOT = "/api/v1/knowledge-points/root"
TASKS = "/api/v1/tasks/"


def submit(client, headers, paper, wrong):
    data = {
        "answers": [
            {
                "question_key": k,
                "submission_id": str(uuid4()),
                "selected_option_id": "B" if k in wrong else "A",
            }
            for k in paper["question_keys"]
        ]
    }
    result = client.post(TASKS + paper["id"] + "/submit", headers=headers, json=data)
    result.raise_for_status()
    return data


def retry(client, headers, paper):
    url = TASKS + paper["id"] + "/retry-preset"
    created = client.post(url, headers=headers)
    assert created.status_code == 201, created.text
    assert client.post(url, headers=headers).json() == created.json()
    return created.json()


def portrait(client, headers):
    data = client.get(ROOT + "/portrait", headers=headers).json()["dimensions"]
    return {x["level"]: x for x in data}


def test_first_to_review_including_retries(rich_bank, provider, client, login, app):
    now = app.state.clock()
    app.state.clock = lambda: now
    h = login()
    first = task(client, h)
    assert first["stage"] == "first" and len(set(first["question_keys"])) == 12
    assert state(client, h)["required_correct_count"] == 8
    assert set(Counter(q["bloom_level"] for q in first["questions"]).values()) == {3}
    wrong = next(q["key"] for q in first["questions"] if q["bloom_level"] == "apply")
    data = submit(client, h, first, {wrong})
    assert state(client, h)["prerequisite_qualified"] and not state(client, h)["ai_test_eligible"]
    assert new_test(client, h).status_code == 409
    assert portrait(client, h)["apply"]["accuracy"] == pytest.approx(2 / 3)
    assert all(d["accuracy"] is None for d in portrait(client, login("student2")).values())
    second = retry(client, h, first)
    assert second["stage"] == "retry" and len(second["questions"]) == 9
    assert not set(second["question_keys"]).intersection(first["question_keys"])
    assert sum(q["bloom_level"] == "apply" for q in second["questions"]) == 4
    assert state(client, h)["required_correct_count"] == 6
    assert client.post(TASKS + first["id"] + "/submit", headers=h, json=data).status_code == 200
    assert task(client, h) == second
    submit(client, h, second, set())
    assert state(client, h)["ai_test_eligible"]
    paper = new_test(client, h).json()["test_id"]
    assert not submit_sheet(client, h, paper, "B")[0].json()["passed"]
    assert sum(v["total"] for v in portrait(client, h).values()) == 29
    next_id = new_test(client, h).json()["test_id"]
    assert submit_sheet(client, h, next_id)[0].json()["passed"]
    review = retry(client, h, second)
    assert review["stage"] == "review" and len(review["question_keys"]) == 6
    submit(client, h, review, review["question_keys"])
    detail = client.get(ROOT + "/progress-detail", headers=h).json()
    assert detail["mastery_status"] == "mastered" and detail["prerequisite_qualified"]
    assert detail["correction_question_keys"] == [] and detail["latest_correct_count"] == 0
    assert sum(v["total"] for v in portrait(client, h).values()) == 43


def test_eligibility_earned_by_variant_is_permanent(rich_bank, provider, client, login, app):
    now = app.state.clock()
    app.state.clock = lambda: now
    h = login()
    first = task(client, h)
    q = first["questions"][0]
    submit(client, h, first, {q["key"]})
    path = TASKS + first["id"] + "/corrections/" + q["key"]
    result = client.post(path, headers=h, json={"request_id": "fix"})
    url = "/api/v1/ai-practices/" + result.json()["practice_id"]
    assert answer_variant(client, h, url, "A").json()["correct"]
    item = portrait(client, h)[q["bloom_level"]]
    assert item["accuracy"] == pytest.approx(2.5 / 3.5)
    assert item["weight"] == 3.5 and item["total"] == 4
    assert state(client, h)["ai_test_eligible"] and state(client, h)["latest_correct_count"] == 11
    assert client.get(ROOT + "/progress-detail", headers=h).json()["correction_question_keys"] == []
    second = retry(client, h, first)
    submit(client, h, second, second["question_keys"])
    assert state(client, h)["ai_test_eligible"] and new_test(client, h).status_code == 202


def test_abandoned_first_and_private_ai_cannot_unlock(rich_bank, provider, client, login):
    h = login()
    old = task(client, h)
    first = retry(client, h, old)
    assert first["stage"] == "first"
    with pytest.raises(httpx2.HTTPStatusError) as exc:
        submit(client, h, old, set())
    assert exc.value.response.status_code == 409
    creation = client.post(
        ROOT + "/ai-practices", headers=h, json={"request_id": "daily", "question_count": 1}
    )
    url = "/api/v1/ai-practices/" + creation.json()["practice_id"]
    assert answer_variant(client, h, url, "A").json()["correct"]
    assert portrait(client, h)["apply"]["total"] == 1
    assert task(client, h) == first
    assert not state(client, h)["prerequisite_qualified"]
    submit(client, h, first, first["question_keys"][7:])
    assert not state(client, h)["prerequisite_qualified"]
    second = retry(client, h, first)
    submit(client, h, second, second["question_keys"][5:])
    assert not state(client, h)["prerequisite_qualified"]
    third = retry(client, h, second)
    submit(client, h, third, third["question_keys"][6:])
    assert state(client, h)["prerequisite_qualified"] and not state(client, h)["ai_test_eligible"]


@pytest.mark.parametrize("scenario", ["completed", "qualified", "perfect", "mastered"])
def test_legacy_upgrade_keeps_earned_progress(curriculum, provider, client, login, request, scenario):
    h = login()
    finish(client, h, "other", "A")
    old = task(client, h)
    wrong = {"completed": 5, "qualified": 1, "perfect": 0, "mastered": 1}[scenario]
    submit(client, h, old, old["question_keys"][:wrong])
    if scenario == "mastered":
        paper = new_test(client, h).json()["test_id"]
        assert submit_sheet(client, h, paper)[0].json()["passed"]
    was_open = state(client, h, "child")["unlocked"]
    request.getfixturevalue("rich_bank")
    assert state(client, h, "child")["unlocked"] == was_open
    assert state(client, h)["ai_test_eligible"] == (scenario == "perfect")
    assert (state(client, h)["status"] == "mastered") == (scenario == "mastered")
    assert task(client, h)["stage"] == ("review" if scenario == "mastered" else "retry")
