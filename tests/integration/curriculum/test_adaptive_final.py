"""Frozen adaptive-final contract checks without provider calls."""

from types import SimpleNamespace

import pytest
from aristotle_backend.curriculum_schemas import KnowledgePoint
from aristotle_backend.final_generation import generated_questions
from aristotle_backend.final_papers import submission_result


@pytest.mark.parametrize(
    "value",
    [
        {"remember": 2},
        dict(remember=True, understand=2, apply=2, analyze=2),
        dict(remember=-1, understand=3, apply=3, analyze=3),
        dict(remember=0, understand=0, apply=0, analyze=0),
    ],
)
def test_blueprint_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        KnowledgePoint.valid_final_blueprint(value)


def test_blueprint_accepts_zero_dimension():
    value = dict(remember=0, understand=2, apply=2, analyze=2)
    assert KnowledgePoint.valid_final_blueprint(value) == value


def test_v4_grading_cannot_lower_threshold():
    row = SimpleNamespace(
        id="test",
        knowledge_id="point",
        rules={"pass_score": 0.1, "final_blueprint": dict(remember=2, understand=2, apply=2, analyze=2)},
    )
    result = submission_result(row, [{"correct": True}, {"correct": False}], 1)
    assert result["passed"] is False


def test_generation_rejects_wrong_dimension():
    question = dict(
        stem="new",
        options=[{"id": "A", "text": "yes"}, {"id": "B", "text": "no"}],
        answer={"option_id": "A"},
        explanation="because",
        bloom_level="remember",
    )
    row = SimpleNamespace(
        rules={"question_count": 1, "bloom_level": "apply"}, generation_context={"examples": []}
    )
    with pytest.raises(ValueError, match="维度"):
        generated_questions(row, 1, {"questions": [question]})


def test_adaptive_final_server_contract(rich_bank, provider, client, login):
    from collections import Counter

    from .helpers import new_test, task

    headers = login()
    paper = task(client, headers)
    submitted = client.post(
        f"/api/v1/tasks/{paper['id']}/submit",
        headers=headers,
        json={
            "answers": [
                {
                    "question_key": q["key"],
                    "selected_option_id": "A",
                    "submission_id": q["key"].replace(":", "-"),
                }
                for q in paper["questions"]
            ],
        },
    )
    assert submitted.status_code == 200, submitted.text
    created = new_test(client, headers, request_id="frozen-final")
    assert created.status_code == 202, created.text
    tid = created.json()["test_id"]
    response = client.get(f"/api/v1/ai-tests/{tid}", headers=headers)
    assert response.status_code == 200, response.text
    detail = response.json()
    assert detail["status"] == "ready", detail
    assert detail["rules"]["question_count"] == 8
    assert detail["rules"]["pass_score"] == 1
    assert Counter(q["bloom_level"] for q in detail["questions"]) == dict.fromkeys(
        ("remember", "understand", "apply", "analyze"), 2
    )
    assert new_test(client, headers, request_id="frozen-final").json()["test_id"] == tid
    answers = [{"question_key": q["key"], "selected_option_id": "A"} for q in detail["questions"]]
    answers[0]["selected_option_id"] = "B"
    result = client.post(
        f"/api/v1/ai-tests/{tid}/submit",
        headers=headers,
        json={"submission_id": "one-wrong", "answers": answers},
    )
    assert result.status_code == 200, result.text
    assert result.json()["passed"] is False


def test_frozen_blueprint_rejects_same_revision_change(rich_bank, app):
    from copy import deepcopy

    from aristotle_backend.curriculum_publication import publish_curriculum
    from aristotle_backend.curriculum_schemas import CurriculumPublication

    changed = deepcopy(rich_bank)
    changed["knowledge_points"][0]["final_blueprint"].update(remember=3, understand=1)
    with app.state.sessions() as db, pytest.raises(ValueError, match="蓝图"):
        publish_curriculum(db, CurriculumPublication.model_validate(changed))


def test_v4_rejects_insufficient_preset_bank(rich_bank, app):
    from copy import deepcopy

    from aristotle_backend.curriculum_publication import publish_curriculum
    from aristotle_backend.curriculum_schemas import CurriculumPublication

    changed = deepcopy(rich_bank)
    preset = changed["knowledge_points"][0]["preset_set"]
    preset.update(version=3, question_keys=preset["question_keys"][:2])
    with app.state.sessions() as db, pytest.raises(ValueError, match="每维"):
        publish_curriculum(db, CurriculumPublication.model_validate(changed))


@pytest.mark.parametrize("total", [5, 6, 7, 8, 9, 10, 11])
def test_adaptive_blueprint_total_boundaries(total):
    value = dict(remember=1, understand=1, apply=2, analyze=total - 4)
    if total in (5, 11):
        with pytest.raises(ValueError, match="小测总题数"):
            KnowledgePoint.valid_final_blueprint(value)
    else:
        assert KnowledgePoint.valid_final_blueprint(value) == value
