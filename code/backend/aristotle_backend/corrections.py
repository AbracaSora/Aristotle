"""Create a single-question correction from the learner's latest marked preset attempt."""

from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select

from .curriculum import assert_unlocked, fail, lock_user, preset_task_view
from .db import Attempt, Question, Task
from .task_storage import store_task


def start_correction(ctx, point_id, question_key):
    db, user = ctx.db, ctx.user
    lock_user(db, user.id)
    point = assert_unlocked(db, user.id, point_id)
    if point.data.get("final_blueprint"):
        fail(409, "新版练习请使用任务错题变式订正")
    preset = point.data["preset_set"]
    if question_key not in preset["question_keys"]:
        fail(404, "题目不在当前预设集合")
    previous = latest_error(db, user.id, question_key)
    key = str(uuid5(NAMESPACE_URL, f"aristotle:correction:{previous.id}:{preset['id']}:{preset['version']}"))
    task = db.get(Task, key)
    if task is None:
        task = Task(
            id=key,
            user_id=user.id,
            mode="practice",
            graph_version=point.graph_version,
            decision={
                "knowledge_id": point_id,
                "preset_set_id": preset["id"],
                "preset_set_version": preset["version"],
                "question_keys": [question_key],
                "corrects_attempt_id": previous.id,
                "policy_version": "preset-correction-v1",
            },
            evidence_snapshot=[],
            created_at=ctx.request.app.state.clock(),
        )
        store_task(db, task)
        db.commit()
    return preset_task_view(db, task)


def latest_error(db, user_id, question_key):
    previous = db.scalar(
        select(Attempt)
        .join(Question)
        .where(
            Attempt.user_id == user_id, Attempt.question_key == question_key, Question.status == "published"
        )
        .order_by(Attempt.created_at.desc(), Attempt.id.desc())
        .limit(1)
    )
    if not previous or previous.correct:
        fail(409, "该题当前没有需要订正的有效错答")
    return previous
