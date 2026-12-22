"""Validate the 408 practice sets, preserving AI attribution and editorial review status."""

import hashlib
import json
import unicodedata
from collections import Counter, defaultdict
from dataclasses import replace
from typing import Literal

from aristotle_core.policy import LEVELS
from pydantic import Field, TypeAdapter

from .config import PROJECT_ROOT, require_demo_mode
from .curriculum_schemas import KnowledgePoint
from .resource_seed import _load_bundle, validate_bundle
from .schemas import Identifier, Input, Text

BANK = PROJECT_ROOT / "code/backend/practice_bank.json"


class Item(Input):
    level: Literal["remember", "understand", "apply", "analyze"]
    stem: Text
    options: list[Text] = Field(min_length=4, max_length=4)
    answer: Literal["A", "B", "C", "D"]
    explanation: Text


class Pack(Input):
    point: Identifier
    version: int = Field(strict=True, ge=2)
    blueprint: dict[str, int] = Field(strict=True)
    questions: list[Item] = Field(min_length=1, max_length=80)


def normalize(text):
    return "".join(unicodedata.normalize("NFC", text).split()).casefold()


def as_demo_question(point, item):
    options = dict(zip("ABCD", item.options, strict=True))
    if len(set(map(normalize, item.options))) != 4:
        raise ValueError(f"{point} 选项存在重复")
    # Bind the ID to content, independent of file order. Never reuse a frozen key for changed content.
    identity = point + item.model_dump_json()
    return {
        "id": "AI408-" + hashlib.sha256(identity.encode()).hexdigest()[:32],
        "version": 1,
        "knowledge_point_id": point,
        "secondary_knowledge_point_ids": [],
        "stem": item.stem,
        "options": options,
        "answer": item.answer,
        "explanation": item.explanation,
        "cognitive_level_candidate": item.level,
        "source_type": "ai_generated",
        "review_status": "pending_review",
        "year": None,
        "original_question_number": None,
        "source_url": None,
    }


def check_pool(pool, key):
    levels = Counter(q["cognitive_level_candidate"] for q in pool)
    if any(levels[level] < 6 for level in LEVELS):
        raise ValueError(f"{key} 题库不足以覆盖重练，每维至少 6 题")
    if len({normalize(q["stem"]) for q in pool}) != len(pool):
        raise ValueError(f"{key} 题干存在重复")


def with_practice_bank(bundle, packs):
    points = {p["id"]: dict(p) for p in bundle.points}
    questions = list(bundle.questions)
    grouped = defaultdict(list)
    for question in questions:
        grouped[question["knowledge_point_id"]].append(question)
    for pack in packs:
        point = points.get(pack.point)
        if not point or point.get("final_blueprint"):
            raise ValueError(f"未知或重复知识点 {pack.point}")
        blueprint = KnowledgePoint.valid_final_blueprint(pack.blueprint)
        extra = [as_demo_question(pack.point, q) for q in pack.questions]
        check_pool(grouped[pack.point] + extra, pack.point)
        point.update(final_blueprint=blueprint, preset_version=pack.version)
        questions.extend(extra)
    members = list(points.values())
    validate_bundle(bundle.graph, members, questions + bundle.supplemental)
    return replace(bundle, points=members, questions=questions)


def course_v1_resources(bundle):
    """Keep the original course roster, published keys and digest independent of resource expansion."""
    index = json.loads(BANK.with_name("course_v1.json").read_text(encoding="utf-8"))
    current = {q["id"]: q for q in bundle.questions}
    questions = [dict(current[key], id=published) for key, published in index["question_ids"]]
    manifest = dict(bundle.manifest, subjects=index["subjects"], total_questions=len(questions))
    return replace(bundle, questions=questions, manifest=manifest)


def bundled_practice():
    packs = TypeAdapter(list[Pack]).validate_json(BANK.read_bytes(), strict=True)
    resources = _load_bundle(PROJECT_ROOT / "resource")
    return with_practice_bank(course_v1_resources(resources), packs)


def practice_demo():
    require_demo_mode()
    return bundled_practice()
