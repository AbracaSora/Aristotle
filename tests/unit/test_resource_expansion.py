"""Resource quantity boundaries and independent answer-check regressions."""

import copy
import importlib
import json
import re
from pathlib import Path

import pytest

RESOURCE = Path(__file__).resolve().parents[2] / "resource"


@pytest.fixture
def builder(monkeypatch):
    monkeypatch.syspath_prepend(str(RESOURCE / "scripts"))
    return importlib.import_module("build_resources")


@pytest.fixture
def subject(builder):
    folder = RESOURCE / "data-structures"
    return [
        "DS",
        "数据结构",
        builder.read_jsonl(folder / "knowledge_points.jsonl"),
        builder.read_jsonl(folder / "questions.jsonl"),
        builder.read_jsonl(folder / "relations.jsonl"),
        json.loads((folder / "syllabus.json").read_text()),
    ]


def test_all_subjects_and_exports_have_ten_questions_per_point(builder):
    report = builder.build()
    assert report["total_nodes"] == 203
    assert report["total_questions"] == 2030
    assert report["integration_status"] == "passed_request_models"


@pytest.mark.parametrize("count", [9, 11])
def test_canonical_rejects_underfilled_and_overfilled_points(builder, subject, count):
    questions = subject[3]
    if count == 9:
        questions.pop(0)
    else:
        extra = copy.deepcopy(questions[0])
        extra["id"] = "EXTRA-DS-basics"
        extra["stem"] += "（额外记录）"
        questions.append(extra)
    with pytest.raises(ValueError, match="exactly 10"):
        builder.check_canonical(*subject)


def test_repeated_stems_cannot_fill_the_question_quota(builder, subject):
    subject[3][1]["stem"] = subject[3][0]["stem"]
    with pytest.raises(ValueError, match="duplicate stem"):
        builder.check_canonical(*subject)


def test_image_dependent_prompt_is_rejected(builder, subject):
    subject[3][0]["stem"] = "根据下图选择正确结果。"
    with pytest.raises(ValueError, match="requires image"):
        builder.check_canonical(*subject)


@pytest.mark.parametrize("field", ["stem", "answer"])
def test_new_computed_case_detects_changed_conditions_or_wrong_answer(builder, monkeypatch, tmp_path, field):
    verifier = builder.verify_answers
    for folder in verifier.FOLDERS.values():
        target = tmp_path / folder
        target.mkdir()
        questions = builder.read_jsonl(RESOURCE / folder / "questions.jsonl")
        for question in questions:
            if question["id"] == "CO-pipeline-04":
                if field == "stem":
                    question["stem"] = question["stem"].replace("8条", "9条")
                else:
                    question["answer"] = next(k for k in "ABCD" if k != question["answer"])
        (target / "questions.jsonl").write_text(builder.json_text(questions, True))
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/answer_cases.json").write_bytes(
        (RESOURCE / "scripts/answer_cases.json").read_bytes()
    )
    monkeypatch.setattr(verifier, "ROOT", tmp_path)
    error = "question changed" if field == "stem" else "marked="
    with pytest.raises(ValueError, match=error):
        verifier.run()


@pytest.mark.parametrize("question_id", ["KEW-DS-basics-01", "CO-basics-01", "DS-basics-1", "DS-basics-00"])
def test_question_id_requires_point_prefix_and_positive_padded_sequence(builder, subject, question_id):
    subject[3][0]["id"] = question_id
    with pytest.raises(ValueError, match="invalid question ID format"):
        builder.check_canonical(*subject)


def test_canonical_and_supplement_ids_share_one_collision_free_namespace(builder):
    questions = [
        question for path in RESOURCE.glob("*/questions.jsonl") for question in builder.read_jsonl(path)
    ]
    supplements = builder.read_jsonl(RESOURCE / "supplemental_diagnostics.jsonl")
    combined = questions + supplements
    assert len({q["id"] for q in combined}) == len(combined) == 2039
    for question in combined:
        pattern = re.escape(question["knowledge_point_id"]) + r"-(?:0[1-9]|[1-9][0-9]+)"
        assert re.fullmatch(pattern, question["id"])
    assert {q["id"] for q in questions if q["knowledge_point_id"] == "DS-stack"} == {
        f"DS-stack-{number:02}" for number in range(1, 11)
    }
    assert {q["id"] for q in supplements} == {f"DS-stack-{number:02}" for number in range(11, 20)}
