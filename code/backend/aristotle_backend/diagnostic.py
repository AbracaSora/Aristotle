"""Fixed diagnostic blueprints and student-visible round progress."""

from collections import Counter, defaultdict

from aristotle_core.policy import LEVELS, question_practice_order
from sqlalchemy import func, select

from .db import Attempt, LearningScope, Question, Task, TaskProgress
from .round_selection import selection_for


def last_answered_by_question(db, user_id):
    """Keep exposure to older versions even after the answered version is retired."""
    rows = db.execute(
        select(Question.question_id, func.max(Attempt.created_at))
        .join(Attempt, Attempt.question_key == Question.key)
        .where(Attempt.user_id == user_id)
        .group_by(Question.question_id)
    )
    return {question_id: at for question_id, at in rows}


def build_blueprint(targets, levels, questions, last_answered):
    grouped = defaultdict(list)
    for question in sorted(
        questions, key=lambda q: question_practice_order(q.question_id, q.key, last_answered)
    ):
        grouped[question.knowledge_id, question.level].append(question)
    blueprint = []
    for target in targets:
        for level in levels:
            available = grouped[target, level][:3]
            if available:
                blueprint.append(
                    {
                        "knowledge_id": target,
                        "level": level,
                        "keys": [q.key for q in available],
                        "fresh_count": sum(q.question_id not in last_answered for q in available),
                    }
                )
    return blueprint


def chapter_preview(scope, questions):
    groups = build_blueprint(scope.knowledge_ids, LEVELS, questions, {})
    return {
        "point_count": len(scope.knowledge_ids),
        "question_count": sum(len(entry["keys"]) for entry in groups),
        "segment_count": len(groups),
    }


def segment_decision(entry, policy_version):
    warnings = []
    if len(entry["keys"]) < 3:
        warnings.append("该认知维度题量不足，完成后仍可能显示证据不足")
    repeats = len(entry["keys"]) - entry["fresh_count"]
    if repeats:
        warnings.append(f"本段 {len(entry['keys'])} 道题中有 {repeats} 道曾练习过，复测结果可能受记忆影响。")
    return {
        "knowledge_id": entry["knowledge_id"],
        "target_level": entry["level"],
        "question_keys": entry["keys"],
        "reason": "本段诊断用于收集特定知识点和认知活动的证据，不要求先修已掌握，也不意味着已完成学习。",
        "warnings": warnings,
        "policy_version": policy_version,
        "material_ids": [],
        "status": "ready",
    }


def diagnostic_view(db, row):
    tasks = db.execute(
        select(Task, TaskProgress, func.count(Attempt.id))
        .join(TaskProgress, TaskProgress.task_id == Task.id)
        .outerjoin(Attempt, Attempt.task_id == Task.id)
        .where(TaskProgress.round_id == row.id)
        .group_by(Task.id, TaskProgress.task_id)
    ).all()
    entries = []
    for t, p, answered in tasks:
        entries.append(
            {
                "task_id": t.id,
                "knowledge_id": t.decision["knowledge_id"],
                "level": t.decision["target_level"],
                "question_count": len(t.decision["question_keys"]),
                "answered": answered,
                "status": p.status,
            }
        )
    # blueprint ordering, not random UUID ordering, determines student progression.
    order = {(b["knowledge_id"], b["level"]): i for i, b in enumerate(row.blueprint)}
    entries.sort(key=lambda e: order[(e["knowledge_id"], e["level"])])
    selection = selection_for(row, db.get(LearningScope, row.scope_id))
    return {
        "id": row.id,
        "kind": selection["kind"],
        "question_count": sum(e["question_count"] for e in entries),
        "missing": missing_groups(selection, order),
        "scope_id": row.scope_id,
        "status": row.status,
        "created_at": row.created_at,
        "segments": entries,
        "completed_segments": sum(e["status"] == "completed" for e in entries),
        "notice": "演示题诊断采用规则基线，尚未验证测量效度；阅读不会增加掌握证据。",
    }


def missing_groups(selection, groups):
    return [
        {"knowledge_id": point, "level": level}
        for point in selection["knowledge_ids"]
        for level in selection["levels"]
        if (point, level) not in groups
    ]


def coverage_view(scope, questions):
    counts = Counter((q.knowledge_id, q.level) for q in questions)
    groups = [
        {"knowledge_id": point, "level": level, "available": counts[point, level]}
        for point in scope.knowledge_ids
        for level in LEVELS
    ]
    return {
        "scope_id": scope.id,
        **chapter_preview(scope, questions),
        "groups": groups,
        "empty_groups": sum(g["available"] == 0 for g in groups),
        "partial_groups": sum(0 < g["available"] < 3 for g in groups),
        "sufficient_groups": sum(g["available"] >= 3 for g in groups),
    }
