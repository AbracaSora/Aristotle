"""Same-student invariants across devices, publication revisions and generation jobs."""

from uuid import uuid4

from .helpers import finish, new_test, state, submit_sheet, task
from .test_adaptive_corrections import answer_variant, create_variant
from .test_adaptive_flow import ROOT, TASKS, retry, submit


def publish(client, login, catalog):
    return client.post("/api/v1/admin/curriculum", headers=login("editor"), json=catalog)


def test_changed_graph_preserves_open_points_without_granting_new_accounts(
    rich_bank, client, login, provider
):
    h = login()
    first = task(client, h)
    submit(client, h, first, [])
    assert submit_sheet(client, h, new_test(client, h).json()["test_id"])[0].json()["passed"]
    finish(client, h, "other", "A")
    assert state(client, h, "child")["unlocked"]
    rich_bank["graph_version"] = "changed"
    rich_bank["knowledge_points"][0]["prerequisite_ids"] = ["empty"]
    rich_bank["knowledge_points"][2]["prerequisite_ids"].append("empty")
    assert publish(client, login, rich_bank).status_code == 200
    assert state(client, h)["status"] == "mastered"
    assert state(client, h, "child")["unlocked"]
    assert task(client, h, "child")
    assert retry(client, h, first)["stage"] == "review"
    assert not state(client, login("student2"), "child")["unlocked"]
    assert state(client, login("student2"))["unlocked"]  # root was available before the edit


def test_draft_blocks_new_preset_until_submission(rich_bank, client, login):
    h = login()
    first = task(client, h)
    path = TASKS + first["id"]
    key = first["question_keys"][0]
    saved = client.put(path + "/draft", headers=h, json={"revision": 0, "answers": {key: "A"}})
    assert saved.status_code == 200
    rich_bank["knowledge_points"][0]["preset_set"]["version"] += 1
    assert publish(client, login, rich_bank).status_code == 422
    assert task(client, h)["draft_answers"] == {key: "A"}
    submit(client, h, first, [])
    assert publish(client, login, rich_bank).status_code == 200


def test_cross_device_submit_checks_revision_before_scoring(rich_bank, client, login):
    h = login()
    first = task(client, h)
    path = TASKS + first["id"]
    for rev, choice in enumerate(("B", "A")):
        saved = {"answers": dict.fromkeys(first["question_keys"], choice), "revision": rev}
        assert client.put(path + "/draft", headers=h, json=saved).status_code == 200
    choices = [
        dict(question_key=k, submission_id=str(uuid4()), selected_option_id="B")
        for k in first["question_keys"]
    ]
    for extra in ({}, {"draft_revision": 1}):
        r = client.post(path + "/submit", headers=h, json={"answers": choices, **extra})
        assert r.status_code == 409
    assert task(client, h)["draft_answers"] == saved["answers"]
    assert state(client, h)["completed_count"] == 0
    body = {"answers": choices, "draft_revision": 2}
    for _ in range(2):
        assert client.post(path + "/submit", headers=h, json=body).status_code == 200
    assert client.get(ROOT + "/progress-detail", headers=h).json()["attempt_count"] == 12


def test_failed_generation_does_not_replace_exclusions_or_spend_version(rich_bank, provider, client, login):
    h = login()
    submit(client, h, task(client, h), [])
    first = new_test(client, h).json()
    assert not submit_sheet(client, h, first["test_id"], "B")[0].json()["passed"]
    provider[1]["fail_generation"] = True
    failed = new_test(client, h, request_id="retry-me").json()
    provider[1]["fail_generation"] = False
    replay = new_test(client, h, request_id="retry-me").json()
    assert replay["test_id"] == failed["test_id"] and replay["status"] == "generation_failed"
    assert client.get(ROOT + "/ai-tests", headers=h).json()["total"] == 1
    assert (
        client.get(ROOT + "/progress-detail", headers=h).json()["ai_test"]["latest_test_id"]
        == first["test_id"]
    )
    next_paper = new_test(client, h).json()
    assert len(provider[0][-1]["excluded_stems"]) == 8
    assert next_paper["version"] == 2
    assert client.get(ROOT + "/ai-tests", headers=h).json()["total"] == 2


def test_mastery_closes_outstanding_correction(rich_bank, provider, client, login):
    h = login()
    first = task(client, h)
    submit(client, h, first, [])
    second = retry(client, h, first)
    submit(client, h, second, second["question_keys"][:1])
    history, url = create_variant(client, h, second)
    assert submit_sheet(client, h, new_test(client, h).json()["test_id"])[0].json()["passed"]
    assert client.get(url, headers=h).json()["status"] == "abandoned"
    assert answer_variant(client, h, url, "A").status_code == 409
    assert client.get(history, headers=h).json()["items"][0]["status"] == "abandoned"
