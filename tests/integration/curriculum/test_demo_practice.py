"""Verify real bundled options, prerequisite progression and demo-only provenance."""

from collections import Counter
from uuid import uuid4

import pytest
from aristotle_backend.config import PROJECT_ROOT
from aristotle_backend.db import StandardQuestion
from aristotle_backend.practice_bank import BANK, Pack, practice_demo, with_practice_bank
from aristotle_backend.publication_access import readiness
from aristotle_backend.resource_seed import _load_bundle, store_demo_bundle
from pydantic import TypeAdapter

from .helpers import state, task
from .test_adaptive_flow import retry


def test_invalid_packs_fail_before_import(monkeypatch):
    bundle = _load_bundle(PROJECT_ROOT / "resource")
    first = TypeAdapter(list[Pack]).validate_json(BANK.read_bytes())[0]
    with pytest.raises(ValueError, match="未知或重复"):
        with_practice_bank(bundle, [first, first])
    with pytest.raises(ValueError, match="每维至少"):
        with_practice_bank(bundle, [first.model_copy(update={"questions": first.questions[:-1]})])
    with pytest.raises(ValueError, match="题干存在重复"):
        with_practice_bank(bundle, [first.model_copy(update={"questions": first.questions * 2})])
    first.questions[0].options[1] = first.questions[0].options[0]
    with pytest.raises(ValueError, match="选项存在重复"):
        with_practice_bank(bundle, [first])
    monkeypatch.setenv("ARISTOTLE_ENV", "production")
    with pytest.raises(RuntimeError, match="disabled"):
        practice_demo()


def test_pack_fills_all_entry_points_without_replacing_originals():
    bundle = practice_demo()
    original = _load_bundle(PROJECT_ROOT / "resource")
    assert bundle.questions[:650] == original.questions
    assert len(bundle.questions) == 795
    selected = {p["id"] for p in bundle.points if p.get("final_blueprint")}
    roots = {n["id"] for n in bundle.graph["nodes"] if not n["prerequisites"]}
    assert selected == roots | {"DS-list", "DS-stack"}
    for point in selected:
        pool = [q for q in bundle.questions if q["knowledge_point_id"] == point]
        assert Counter(q["answer"] for q in pool) == dict.fromkeys("ABCD", 6)
    for q in bundle.questions[650:]:
        assert q["source_type"] == "ai_generated" and q["review_status"] == "pending_review"


def responses(sessions, paper, weak=None):
    answers = []
    with sessions() as db:
        for q in paper["questions"]:
            key = q["key"]
            selected = db.get(StandardQuestion, key).data["answer"]["option_id"]
            if q["bloom_level"] == weak:
                selected = next(o["id"] for o in q["options"] if o["id"] != selected)
            answers.append(dict(question_key=key, submission_id=str(uuid4()), selected_option_id=selected))
    return answers


def submit_bank(client, headers, paper, answers):
    result = client.post(f"/api/v1/tasks/{paper['id']}/submit", headers=headers, json={"answers": answers})
    result.raise_for_status()


def test_real_pack_reaches_stack_and_preserves_paper(app, client, login):
    sessions = app.state.sessions
    with sessions.begin() as db:
        store_demo_bundle(db, practice_demo())
        report = readiness(db)
        assert report["ready_count"] == 7 and report["legacy_count"] == 196
        assert sum(item["all_allocations_ready"] for item in report["items"]) == 7
    headers = login()
    for kid in ["DS-basics", "DS-list", "DS-stack"]:
        paper = task(client, headers, kid)
        assert paper["stage"] == "first"
        assert Counter(q["bloom_level"] for q in paper["questions"]) == dict.fromkeys(
            ("remember", "understand", "apply", "analyze"), 3
        )
        assert task(client, headers, kid)["questions"] == paper["questions"]
        assert all("explanation" not in q and "answer" not in q for q in paper["questions"])
        submit_bank(client, headers, paper, responses(sessions, paper))
        progress = state(client, headers, kid)
        assert progress["prerequisite_qualified"] and progress["ai_test_eligible"]
        assert progress["status"] == "completed" and progress["passed_test_id"] is None
        next_round = retry(client, headers, paper)
        assert len(next_round["questions"]) == 9 and next_round["stage"] == "retry"
        assert set(next_round["question_keys"]).isdisjoint(paper["question_keys"])


def test_same_score_changes_retry_with_personal_weakness(app, client, login):
    now = app.state.clock()
    app.state.clock = lambda: now
    kid = "DS-basics"
    with app.state.sessions.begin() as db:
        store_demo_bundle(db, practice_demo())
    students = [(login(), "apply"), (login("student2"), "analyze")]
    for h, weak in students:
        first = task(client, h, kid)
        submit_bank(client, h, first, responses(app.state.sessions, first, weak))
        flags = state(client, h, kid)
        assert flags["prerequisite_qualified"] and not flags["ai_test_eligible"]
        again = retry(client, h, first)
        split = Counter(q["bloom_level"] for q in again["questions"])
        assert len(again["question_keys"]) == 9 and split[weak] == 4
        assert len(split) == 4 and max(n for level, n in split.items() if level != weak) <= 2
        # Six items per level. All three unseen items must be used before repeating one.
        seen = set(first["question_keys"])
        repeated = [q["bloom_level"] for q in again["questions"] if q["key"] in seen]
        assert repeated == [weak]
    for h, weak in students:
        url = f"/api/v1/knowledge-points/{kid}/portrait"
        data = client.get(url, headers=h).json()["dimensions"]
        assert {item["level"] for item in data if item["weak"]} == {weak}
        assert sum(v["correct"] for v in data) == 9
        assert sum(v["total"] for v in data) == 12


def test_all_demo_blueprints_reach_mastery_with_controlled_generation(app, client, login, provider):
    from .helpers import new_test, submit_sheet

    with app.state.sessions.begin() as db:
        store_demo_bundle(db, practice_demo())
    packs = TypeAdapter(list[Pack]).validate_json(BANK.read_bytes())
    plans = {p.point: p.blueprint for p in packs}
    order = ["DS-basics", "DS-list", "DS-stack", "CO-system", "CO-radix", "OS-basics", "CN-basics"]
    assert set(plans) == set(order)
    h = login()
    for kid in order:
        paper = task(client, h, kid)
        submit_bank(client, h, paper, responses(app.state.sessions, paper))
        assert state(client, h, kid)["status"] == "completed"
        start = new_test(client, h, kid)
        assert start.status_code == 202, start.text
        key = start.json()["test_id"]
        final = client.get(f"/api/v1/ai-tests/{key}", headers=h).json()
        assert final["status"] == "ready", final
        assert final["rules"]["pass_score"] == 1
        assert Counter(q["bloom_level"] for q in final["questions"]) == plans[kid]
        result = submit_sheet(client, h, key)[0]
        assert result.json()["passed"] and state(client, h, kid)["passed_test_id"] == key
