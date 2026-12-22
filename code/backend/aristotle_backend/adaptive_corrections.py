"""Task-bound AI variants for completed adaptive practice errors."""

from uuid import uuid4

from sqlalchemy import select

from .api_access import fail
from .curriculum import assert_unlocked, lock_user, progress_views
from .db import Attempt, PracticeSheet, Question, Task
from .final_papers import published_examples, service_ready
from .job_lifecycle import task_window
from .paper_lifecycle import recover_expired
from .practice_sheet import check_current
from .schemas import Identifier, Input


class CorrectionRequest(Input):
    request_id: Identifier


def eligible(ctx, task_id, key):
    task = ctx.db.get(Task, task_id)
    if not task or task.user_id != ctx.user.id:
        fail(404, "练习不存在")
    if task.decision.get("policy_version") != "mastery-v4":
        fail(409, "本接口仅支持新版练习")
    point = assert_unlocked(ctx.db, ctx.user.id, task.decision["knowledge_id"])
    if not point.data.get("final_blueprint"):
        fail(409, "知识点未配置新版练习")
    if progress_views(ctx.db, ctx.user.id)[point.id]["mastery_status"] == "mastered":
        fail(409, "已掌握知识点无需订正")
    check_current(ctx.db, task)
    rows = list(ctx.db.scalars(select(Attempt).where(Attempt.task_id == task.id)))
    answers = {a.question_key: a for a in rows}
    if set(answers) != set(task.decision["question_keys"]):
        fail(409, "请先完整提交原卷")
    require_evidence_target(task, key, answers)
    return task, point


def require_evidence_target(task, key, answers):
    if key not in answers:
        fail(409, "题目不属于本轮")
    if answers[key].correct and key not in task.decision.get("hinted_keys", []):
        fail(409, "该题无需补充独立证据")


def related(ctx, task_id, key):
    return list(
        ctx.db.scalars(
            select(PracticeSheet)
            .where(
                PracticeSheet.user_id == ctx.user.id,
                PracticeSheet.rules["correction_task_id"].as_string() == task_id,
                PracticeSheet.rules["correction_key"].as_string() == key,
            )
            .order_by(PracticeSheet.created_at.desc(), PracticeSheet.id.desc())
        )
    )


def validate_pending(ctx, row):
    if row.rules.get("correction_task_id"):
        eligible(ctx, row.rules["correction_task_id"], row.rules["correction_key"])


def allocate(ctx, task_id, key, body):
    lock_user(ctx.db, ctx.user.id)
    task, point = eligible(ctx, task_id, key)
    recover_expired(ctx.db, ctx.user.id, point.id, ctx.request.app.state.clock())
    previous = ctx.db.scalar(
        select(PracticeSheet).where(
            PracticeSheet.user_id == ctx.user.id, PracticeSheet.request_id == body.request_id
        )
    )
    if previous:
        if (previous.rules.get("correction_task_id"), previous.rules.get("correction_key")) != (task_id, key):
            fail(409, "请求编号已用于其他练习")
        return previous, False
    history = related(ctx, task_id, key)
    if any(any(s["correct"] for s in r.submissions) for r in history):
        fail(409, "该错题已订正正确")
    if any(r.status in ("ready", "generating") for r in history):
        fail(409, "请先完成当前订正")
    return save_variant(ctx, task, body, (point, key, history))


def save_variant(ctx, task, body, source):
    point, key, history = source
    now = ctx.request.app.state.clock()
    cfg = service_ready(ctx.db, "practice_generation")
    question = ctx.db.get(Question, key)
    row = PracticeSheet(
        id=str(uuid4()),
        user_id=ctx.user.id,
        knowledge_id=point.id,
        request_id=body.request_id,
        status="generating",
        questions=[],
        submissions=[],
        rules={
            "question_count": 1,
            "correction_task_id": task.id,
            "correction_key": key,
            "bloom_level": question.level,
        },
        generation_context={
            "namespace": cfg.namespace,
            **task_window(now, cfg),
            "knowledge_name": point.data["name"],
            "description": point.data["description"],
            "examples": published_examples(ctx.db, [key]),
            "excluded_stems": [q["stem"] for r in history[:1] for q in r.questions[:1]],
        },
        created_at=now,
    )
    ctx.db.add(row)
    ctx.db.commit()
    return row, True


def correction_target(task_id: str, question_key: str):
    return task_id, question_key
