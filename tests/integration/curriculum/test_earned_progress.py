"""One-way progression, including existing students, independent of visit order."""

from copy import deepcopy
from uuid import uuid4

from .helpers import finish, new_test, state, submit_sheet, task


def submit_round(client, headers, current, correct_keys):
    url = f"/api/v1/tasks/{current['id']}/submit"
    answers = [
        {
            "question_key": key,
            "selected_option_id": "A" if key in correct_keys else "B",
            "submission_id": str(uuid4()),
        }
        for key in current["question_keys"]
    ]
    answers.sort(key=lambda item: item["selected_option_id"])
    client.post(url, headers=headers, json={"answers": answers}).raise_for_status()


def test_mastery_is_sufficient_and_later_mistakes_only_change_history(curriculum, provider, client, login):
    h = login()
    finish(client, h, "other", "A")
    original = finish(client, h)
    assert not state(client, h, "child")["unlocked"]
    paper = new_test(client, h).json()["test_id"]
    assert submit_sheet(client, h, paper)[0].json()["passed"]
    assert state(client, h, "child")["unlocked"]
    retry = client.post(f"/api/v1/tasks/{original['id']}/retry-preset", headers=h).json()
    submit_round(client, h, retry, set())
    detail = client.get("/api/v1/knowledge-points/root/progress-detail", headers=h).json()
    assert detail["mastery_status"] == "mastered" and detail["ai_test"]["passed_test_id"] == paper
    assert detail["prerequisite_qualified"] and not detail["ai_test"]["eligible"]
    assert detail["attempt_count"] == 10 and detail["latest_correct_count"] == 0
    assert detail["correction_question_keys"] == []
    assert state(client, h, "child")["unlocked"]
    assert not state(client, login("student2"), "child")["unlocked"]


def test_whole_sheet_cannot_unlock_from_transient_or_pooled_answers(curriculum, client, login, app):
    h = login()
    now = app.state.clock()
    app.state.clock = lambda: now
    first = task(client, h, "other")
    keys = first["question_keys"]
    for i, correct in enumerate(([keys[0]], [keys[1]], [keys[2]], keys[:2], [])):
        if i:
            first = client.post(f"/api/v1/tasks/{first['id']}/retry-preset", headers=h).json()
        submit_round(client, h, first, correct)
        assert state(client, h, "other")["prerequisite_qualified"] == (i >= 3)
    # The first prerequisite is now at zero. The second qualifies later.
    assert not state(client, h, "child")["unlocked"]
    finish(client, h, "root", "A")
    assert state(client, h, "child")["unlocked"]


def test_previous_full_set_survives_new_content_but_corrections_are_not_full_sets(curriculum, client, login):
    h, other = login(), login("student2")
    for headers, number in ((h, 2), (other, 1)):
        finish(client, headers, "root", "A")
        original = finish(client, headers, "other")
        for key in original["question_keys"][:number]:
            single = client.post(f"/api/v1/knowledge-points/other/corrections/{key}", headers=headers).json()
            client.post(
                f"/api/v1/tasks/{single['id']}/attempts",
                headers=headers,
                json={"question_key": key, "selected_option_id": "A", "submission_id": "fix"},
            ).raise_for_status()
    assert state(client, h, "child")["unlocked"]
    assert not state(client, other, "child")["unlocked"]
    revised = deepcopy(curriculum)
    preset = revised["knowledge_points"][1]["preset_set"]
    preset.update(version=2, question_keys=[])
    client.post("/api/v1/admin/curriculum", headers=login("editor"), json=revised).raise_for_status()
    assert state(client, h, "other")["total_count"] == 0
    assert state(client, h, "child")["unlocked"]
    assert not state(client, other, "child")["unlocked"]
