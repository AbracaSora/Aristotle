"""A chapter initial assessment and a targeted retest have different completion gates."""

from aristotle_core.policy import LEVELS
from fastapi import HTTPException
from sqlalchemy import select

from .db import DiagnosticRound


def selection_for(row, scope):
    if row.selection:
        return row.selection
    points = sorted({entry["knowledge_id"] for entry in row.blueprint})
    levels = sorted({entry["level"] for entry in row.blueprint})
    # An old filtered request could specify one point, one level, or both.
    # Only multiple points AND levels can prove the old request was unrestricted.
    proven = len(points) > 1 and len(levels) > 1 and set(points) == set(scope.knowledge_ids)
    return {"kind": "initial" if proven else "legacy", "knowledge_ids": points, "levels": levels}


def chapter_rounds(db, user, scope):
    rows = db.scalars(
        select(DiagnosticRound)
        .where(DiagnosticRound.user_id == user.id, DiagnosticRound.scope_id == scope.id)
        .order_by(DiagnosticRound.created_at.desc(), DiagnosticRound.id.desc())
    )
    active = initial = None
    for row in rows:
        if row.status == "active" and active is None:
            active = row
        if row.status == "completed" and initial is None:
            target = selection_for(row, scope)
            if target["kind"] == "initial" and set(target["knowledge_ids"]) == set(scope.knowledge_ids):
                initial = row
    return active, initial


def require_completed_diagnostic(db, user, scope):
    active, initial = chapter_rounds(db, user, scope)
    if active:
        raise HTTPException(409, "请先完成当前测试")
    if not initial:
        raise HTTPException(409, "请先完成所选章节的初始诊断")


def requested_selection(scope, knowledge_id, level):
    if level and not knowledge_id:
        raise HTTPException(422, "请选择复测知识点")
    if knowledge_id and knowledge_id not in scope.knowledge_ids:
        raise HTTPException(422, "复测目标不属于所选章节")
    return {
        "kind": "retest" if knowledge_id or level else "initial",
        "knowledge_ids": [knowledge_id] if knowledge_id else list(scope.knowledge_ids),
        "levels": [level] if level else list(LEVELS),
    }
