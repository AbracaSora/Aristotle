"""Structured, evidence-limited summaries of all valid committed answers."""

from math import inf, nextafter
from uuid import uuid4

from sqlalchemy import func, select

from .api_access import fail
from .curriculum import iso, lock_user
from .db import Attempt, LearningPortrait, Question, Task
from .portrait_statistics import next_step, portrait_statistics


def latest_portrait(db, user_id):
    row = db.scalar(
        select(LearningPortrait)
        .where(LearningPortrait.user_id == user_id)
        .order_by(LearningPortrait.generated_at.desc(), LearningPortrait.id.desc())
        .limit(1)
    )
    return row.data if row else None


def generate_portrait(db, user_id, request_id, now):
    lock_user(db, user_id)
    previous = db.scalar(
        select(LearningPortrait).where(
            LearningPortrait.user_id == user_id, LearningPortrait.request_id == request_id
        )
    )
    if previous:
        return previous.data
    rows = db.execute(
        select(Attempt, Question)
        .join(Question, Attempt.question_key == Question.key)
        .join(Task, Attempt.task_id == Task.id)
        .where(Attempt.user_id == user_id, Task.user_id == user_id, Question.status == "published")
        .order_by(Attempt.created_at, Attempt.id)
    ).all()
    if not rows:
        fail(409, "尚无有效作答，完成第一次作答后即可生成学习画像")
    latest = db.scalar(
        select(func.max(LearningPortrait.generated_at)).where(LearningPortrait.user_id == user_id)
    )
    now = now if latest is None or now > latest else nextafter(latest, inf)
    data = snapshot(db, rows, now)
    db.add(
        LearningPortrait(id=data["id"], user_id=user_id, request_id=request_id, generated_at=now, data=data)
    )
    db.commit()
    return data


def snapshot(db, rows, now):
    statistics, strengths, needs_practice = portrait_statistics(db, rows)
    return {
        "id": str(uuid4()),
        "generated_at": iso(now),
        "window": {
            "kind": "all_history",
            "started_at": iso(rows[0][0].created_at),
            "ended_at": iso(rows[-1][0].created_at),
            "attempt_count": len(rows),
            "question_count": statistics["question_count"],
        },
        "statistics": statistics,
        "preferences": [],
        "strengths": strengths,
        "needs_practice": needs_practice,
        "next_step": next_step(statistics, needs_practice),
        "limitations": [
            "统计覆盖生成时全部有效作答，包括复习和订正；不包含已停用或未发布的题目。",
            "强项为不同题目最近有效作答中正确率最高且至少答对一题的维度；待巩固项为错题最多且至少有错的维度。同项重合时优先列为待巩固，不代表掌握认证。",
            "未作答的维度正确率为空，不列为弱项；少量样本不能稳定反映能力。",
            "尚无可确认的主动选题偏好证据，因此不推断学习偏好。",
        ],
    }
