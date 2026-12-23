"""Hints are a platform event, not a client declaration or a chat inference."""

import json
from uuid import uuid4

import httpx
import pytest
from aristotle_backend.db import Task
from aristotle_backend.hint_routes import decode_hint

from .helpers import task
from .test_adaptive_corrections import answer_variant
from .test_adaptive_flow import portrait, retry, submit


@pytest.fixture
def hint_provider(app, provider):
    old = app.state.model_transport
    calls, control = [], {"fail": False, "hint": "先回顾相关概念，再逐步分析题干。", "during": None}

    def reply(request):
        payload = json.loads(request.content)
        if "practice_hint" not in payload.get("metadata", {}).values():
            # Purpose is audit metadata, not necessarily sent to the provider.
            system = payload["messages"][0]["content"]
            if "概念性思路" not in system:
                return old.handle_request(request)
        calls.append(json.loads(payload["messages"][-1]["content"]))
        if control["during"]:
            control["during"]()
        if control["fail"]:
            return httpx.Response(500)
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps({"hint": control["hint"]})}}]}
        )

    app.state.model_transport = httpx.MockTransport(reply)
    return calls, control


def state(client, headers):
    value = client.get("/api/v1/knowledge-points/root/progress-detail", headers=headers).json()
    return {**value, "ai_test_eligible": value["ai_test"]["eligible"]}


def hint_url(paper, key=None):
    return f"/api/v1/tasks/{paper['id']}/hints/{key or paper['question_keys'][0]}"


def test_five_hints_original_score_and_supplement(rich_bank, hint_provider, client, login, app):
    h = login()
    paper = task(client, h)
    shown = next(q for q in paper["questions"] if q["options"][0]["id"] == "B")
    keys = [shown["key"]] + [k for k in paper["question_keys"] if k != shown["key"]][:4]
    for key in keys:
        response = client.post(hint_url(paper, key), headers=h)
        assert response.status_code == 200, response.text
    assert client.post(hint_url(paper, keys[0]), headers=h).json()["replayed"]
    assert hint_provider[0][0]["options"] == shown["options"]
    assert len(hint_provider[0]) == 5
    assert all("answer" not in c and "explanation" not in c for c in hint_provider[0])
    submit(client, h, paper, set())
    value = state(client, h)
    assert value["latest_correct_count"] == 12
    assert value["independent_correct_count"] == 7
    assert not value["prerequisite_qualified"] and value["ai_test_eligible"]
    assert value["correction_question_keys"] == []
    assert set(value["supplemental_question_keys"]) == set(keys)
    assert client.post(hint_url(paper), headers=h).status_code == 409
    before = value["updated_at"]
    now = app.state.clock()
    app.state.clock = lambda: now + 300
    result = client.post(
        f"/api/v1/tasks/{paper['id']}/corrections/{keys[0]}", headers=h, json={"request_id": str(uuid4())}
    )
    assert result.status_code == 202, result.text
    url = "/api/v1/ai-practices/" + result.json()["practice_id"]
    variant = client.get(url, headers=h).json()
    assert client.post(url + "/hints/" + variant["questions"][0]["key"], headers=h).status_code == 409
    assert answer_variant(client, h, url, "A").status_code == 200
    value = state(client, h)
    assert value["independent_correct_count"] == 8 and value["prerequisite_qualified"]
    assert value["latest_correct_count"] == 12 and value["updated_at"] > before
    assert value["qualification_papers"][0]["task_id"] == paper["id"]
    later = retry(client, h, paper)
    submit(client, h, later, set(later["question_keys"]))
    value = state(client, h)
    assert value["latest_correct_count"] == 0 and value["prerequisite_qualified"]
    assert value["qualification_papers"][0]["task_id"] == paper["id"]


def test_failure_ownership_and_hint_weight(rich_bank, hint_provider, client, login, app):
    h = login()
    paper = task(client, h)
    url = hint_url(paper)
    assert client.post(url, headers=login("student2")).status_code == 404
    hint_provider[1]["fail"] = True
    assert client.post(url, headers=h).status_code == 502
    with app.state.sessions() as db:
        assert not db.get(Task, paper["id"]).decision.get("hinted_keys")
    hint_provider[1]["fail"] = False
    keys = paper["question_keys"][:2]
    for key in keys:
        assert client.post(hint_url(paper, key), headers=h).status_code == 200
    submit(client, h, paper, {keys[1]})
    dimensions = portrait(client, h)
    # One assisted correct contributes 0.5; assisted wrong keeps 1.0.
    assert sum(d["weight"] for d in dimensions.values()) == pytest.approx(11.5)
    assert sum(d["total"] for d in dimensions.values()) == 12


def test_pending_duplicate_and_submission_during_model(rich_bank, hint_provider, client, login, app):
    h = login()
    paper = task(client, h)
    url = hint_url(paper)
    observed = []

    def during():
        observed.append(client.post(url, headers=h).status_code)
        submit(client, h, paper, set())

    hint_provider[1]["during"] = during
    assert client.post(url, headers=h).status_code == 409
    assert observed == [409] and len(hint_provider[0]) == 1
    with app.state.sessions() as db:
        row = db.get(Task, paper["id"])
        assert not row.decision.get("hinted_keys")
        assert not row.decision.get("hint_pending")
    assert state(client, h)["independent_correct_count"] == 12


def test_private_hint_and_submitted_question(rich_bank, hint_provider, client, login):
    h = login()
    response = client.post(
        "/api/v1/knowledge-points/root/ai-practices",
        headers=h,
        json={"request_id": str(uuid4()), "question_count": 2},
    )
    url = "/api/v1/ai-practices/" + response.json()["practice_id"]
    page = client.get(url, headers=h).json()
    key = page["questions"][0]["key"]
    assert client.post(url + "/hints/" + key, headers=h).status_code == 200
    assert client.post(url + "/hints/" + key, headers=h).json()["replayed"]
    assert (
        client.post(
            url + "/answers",
            headers=h,
            json={"question_key": key, "submission_id": str(uuid4()), "selected_option_id": "A"},
        ).status_code
        == 200
    )
    assert client.post(url + "/hints/" + key, headers=h).status_code == 409
    assert portrait(client, h)["apply"]["weight"] == 0.5
    assert not state(client, h)["prerequisite_qualified"]


@pytest.mark.parametrize("text", ["答案为A", "正确选项", "原题解析", "choose B"])
def test_answer_leak_is_rejected(text):
    with pytest.raises(ValueError):
        decode_hint({"answer": "正确选项", "explanation": "原题解析"}, {"hint": text})


@pytest.mark.parametrize("change", ["mode", "missing-preset", "correction", "retired", "foreign-key"])
def test_invalid_task_target_is_rejected(rich_bank, hint_provider, client, login, app, change):
    from aristotle_backend.db import Question

    h = login()
    paper = task(client, h)
    key = paper["question_keys"][0]
    with app.state.sessions() as db:
        row = db.get(Task, paper["id"])
        data = dict(row.decision)
        if change == "mode":
            row.mode = "diagnostic"
        elif change == "missing-preset":
            data.pop("preset_set_id")
        elif change == "correction":
            data["corrects_attempt_id"] = "other"
        elif change == "retired":
            db.get(Question, key).status = "retired"
        row.decision = data
        db.commit()
    url = hint_url(paper, "foreign:v1" if change == "foreign-key" else key)
    assert client.post(url, headers=h).status_code == 409
    assert not hint_provider[0]


def test_expired_claim_can_retry_and_output_leak_does_not_count(rich_bank, hint_provider, client, login, app):
    h = login()
    paper = task(client, h)
    key = paper["question_keys"][0]
    with app.state.sessions() as db:
        row = db.get(Task, paper["id"])
        row.decision = {
            **row.decision,
            "hint_pending": {key: {"token": "expired", "started_at": app.state.clock() - 181}},
        }
        db.commit()
    hint_provider[1]["hint"] = "答案是A"
    assert client.post(hint_url(paper), headers=h).status_code == 502
    with app.state.sessions() as db:
        assert not db.get(Task, paper["id"]).decision.get("hinted_keys")
    hint_provider[1]["hint"] = "先回顾基本概念。"
    assert client.post(hint_url(paper), headers=h).status_code == 200


def test_private_wrong_target_and_wrong_answer_weight(rich_bank, hint_provider, client, login):
    h = login()
    response = client.post(
        "/api/v1/knowledge-points/root/ai-practices",
        headers=h,
        json={"request_id": str(uuid4()), "question_count": 2},
    )
    url = "/api/v1/ai-practices/" + response.json()["practice_id"]
    page = client.get(url, headers=h).json()
    key = page["questions"][0]["key"]
    assert client.post(url + "/hints/foreign:v1", headers=h).status_code == 404
    assert client.post(url + "/hints/" + key, headers=h).status_code == 200
    assert (
        client.post(
            url + "/answers",
            headers=h,
            json={"question_key": key, "submission_id": str(uuid4()), "selected_option_id": "B"},
        ).status_code
        == 200
    )
    assert portrait(client, h)["apply"]["weight"] == 1
    assert client.post(url + "/abandon", headers=h).status_code == 200
    assert client.post(url + "/hints/" + page["questions"][1]["key"], headers=h).status_code == 409
