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


def submit_bank(client, headers, paper, sessions):
    with sessions() as db:
        answers = [
            {
                "question_key": key,
                "submission_id": str(uuid4()),
                "selected_option_id": db.get(StandardQuestion, key).data["answer"]["option_id"],
            }
            for key in paper["question_keys"]
        ]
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
        submit_bank(client, headers, paper, sessions)
        progress = state(client, headers, kid)
        assert progress["prerequisite_qualified"] and progress["ai_test_eligible"]
        assert progress["status"] == "completed" and progress["passed_test_id"] is None
        next_round = retry(client, headers, paper)
        assert len(next_round["questions"]) == 9 and next_round["stage"] == "retry"
        assert set(next_round["question_keys"]).isdisjoint(paper["question_keys"])
