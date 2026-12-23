"""One authoritative completion/unlock calculation for the 408 curriculum.

Progress is derived from committed attempts and final-test results, so no mutable
cache can disagree with scoring. Old diagnostic evidence remains a separate API.
"""

from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.sql.functions import count

from .adaptive_history import matches, paper_assignment
from .curriculum_progress import POLICY
from .curriculum_progress import attempt_statistics as attempt_statistics
from .curriculum_progress import iso as iso
from .curriculum_progress import progress_views as progress_views
from .curriculum_progress import published_points as published_points
from .curriculum_publication import publish_curriculum as publish_curriculum
from .curriculum_schemas import QuestionPublic
from .db import (
    Attempt,
    CurriculumChapter,
    CurriculumPoint,
    CurriculumSubject,
    PresetTask,
    Question,
    StandardQuestion,
    Task,
    User,
)
from .option_order import display_questions
from .paper_lifecycle import retire_variants
from .task_storage import shuffle_task, store_task


def fail(status, message):
    raise HTTPException(status, message)


def lock_user(db, user_id):
    # Also acquires a write lock under SQLite tests. PostgreSQL locks just this row.
    db.execute(update(User).where(User.id == user_id).values(id=User.id))


def point_or_404(db, knowledge_id):
    p = published_points(db).get(knowledge_id)
    if not p:
        fail(404, "知识点不存在或未发布")
    return p


def subjects_view(db):
    points = published_points(db)
    chapters = list(db.scalars(select(CurriculumChapter)))
    result = []

    def order(x):
        return (x.data["order"], x.id)

    for s in sorted(db.scalars(select(CurriculumSubject)), key=order):
        if s.data["status"] != "published":
            continue
        nested = []
        for c in sorted(chapters, key=order):
            if c.subject_id == s.id and c.data["status"] == "published":
                nested.append(
                    {
                        **c.data,
                        "knowledge_points": [
                            {**p.data, "updated_at": iso(p.updated_at)}
                            for p in sorted(points.values(), key=order)
                            if p.chapter_id == c.id
                        ],
                    }
                )
        result.append({**s.data, "chapters": nested})
    return result


def practice_states(db, user_id, evidence):
    progress = progress_views(db, user_id)
    return [
        {**state, "unmet_prerequisites": progress[key]["unmet_prerequisite_ids"]}
        if (key := state["knowledge_id"]) in progress
        else state
        for state in evidence
    ]


def locked_course_points(db, user_id):
    return {key for key, value in progress_views(db, user_id).items() if not value["unlocked"]}


def summary(v):
    return {
        "knowledge_id": v["knowledge_id"],
        "unlocked": v["unlocked"],
        "status": "locked"
        if not v["unlocked"]
        else {"new": "available", "learning": "available", "covered": "completed", "mastered": "mastered"}[
            v["mastery_status"]
        ],
        "completed_count": v["preset_completed"],
        "total_count": v["preset_total"],
        "latest_correct_count": v["latest_correct_count"],
        "required_correct_count": v["required_correct_count"],
        "prerequisite_qualified": v["prerequisite_qualified"],
        "unmet_prerequisite_ids": v["unmet_prerequisite_ids"],
        "ai_test_eligible": v["ai_test"]["eligible"],
        "passed_test_id": v["ai_test"]["passed_test_id"],
    }


def assert_unlocked(db, user_id, knowledge_id):
    point = point_or_404(db, knowledge_id)
    if not progress_views(db, user_id)[knowledge_id]["unlocked"]:
        fail(409, "每个直接前驱须完成预设并曾达到三分之二正确率，或已通过最终小测")
    return point


def public_question(data):
    keys = (
        "type",
        "content_format",
        "secondary_bloom_levels",
        "review_status",
        "question_id",
        "version",
        "key",
        "knowledge_id",
        "related_knowledge_ids",
        "stem",
        "options",
        "source",
        "bloom_level",
        "difficulty",
        "tag_ids",
        "dataset",
    )
    return QuestionPublic.model_validate({key: data[key] for key in keys if key in data}).model_dump(
        mode="json"
    )


def preset_questions(db, point):
    result = []
    for key in point.data["preset_set"]["question_keys"]:
        q, snapshot = db.get(Question, key), db.get(StandardQuestion, key)
        if not q or q.status != "published" or not snapshot:
            fail(409, "预设题版本已停用或不可用，请维护者发布新的预设集合")
        result.append(public_question(snapshot.data))
    return result


def feedback(db, attempt, replayed=False):
    data = db.get(StandardQuestion, attempt.question_key).data
    return {
        "attempt_id": attempt.id,
        "question_key": attempt.question_key,
        "selected_option_id": next(o["id"] for o in data["options"] if o["text"] == attempt.selected),
        "correct": attempt.correct,
        "answer": data["answer"],
        "explanation": data["explanation"],
        "replayed": replayed,
        "created_at": iso(attempt.created_at),
        "events": [],
    }


def preset_task_view(db, task):
    keys = task.decision["question_keys"]
    attempts = list(
        db.scalars(select(Attempt).where(Attempt.task_id == task.id).order_by(Attempt.created_at, Attempt.id))
    )
    answered = {a.question_key for a in attempts}
    return {
        "id": task.id,
        "mode": "practice",
        "activity": "preset_practice",
        "graph_version": task.graph_version,
        **task.decision,
        "questions": display_questions(
            task, [public_question(db.get(StandardQuestion, key).data) for key in keys]
        ),
        "attempts": [feedback(db, a) for a in attempts],
        "next_question_key": next((key for key in keys if key not in answered), None),
        "created_at": task.created_at,
    }


def create_preset_task(db, user, knowledge_id, now):
    lock_user(db, user.id)
    db.get(CurriculumPoint, knowledge_id, with_for_update=True, populate_existing=True)
    point = assert_unlocked(db, user.id, knowledge_id)
    if not point.data.get("final_blueprint"):
        preset_questions(db, point)
    preset = point.data["preset_set"]
    binding = db.get(PresetTask, (user.id, preset["id"], preset["version"]))
    if binding:
        return db.get(Task, binding.task_id), False
    return allocate_preset_task(db, user.id, point, now), True


def allocate_preset_task(db, user_id, point, now):
    preset = point.data["preset_set"]
    task = Task(
        id=str(uuid4()),
        user_id=user_id,
        mode="practice",
        graph_version=point.graph_version,
        decision={
            "knowledge_id": point.id,
            "preset_set_id": preset["id"],
            "preset_set_version": preset["version"],
            "question_keys": preset["question_keys"],
            "policy_version": POLICY,
            **(paper_assignment(db, user_id, point) if point.data.get("final_blueprint") else {}),
        },
        evidence_snapshot=[],
        created_at=now,
    )
    store_task(db, task)
    db.merge(
        PresetTask(
            user_id=user_id, preset_set_id=preset["id"], preset_set_version=preset["version"], task_id=task.id
        )
    )
    db.flush()
    return task


def require_legacy_completion(db, task_id, point):
    submitted = db.scalar(select(count()).select_from(Attempt).where(Attempt.task_id == task_id))
    if not submitted or submitted != len(point.data["preset_set"]["question_keys"]):
        fail(409, "请先完成本轮预设练习")
    preset_questions(db, point)


def retry_preset(db, user_id, task_id, now):
    lock_user(db, user_id)
    previous = db.get(Task, task_id)
    if not previous or previous.user_id != user_id or "preset_set_id" not in previous.decision:
        fail(404, "预设练习不存在")
    db.get(CurriculumPoint, previous.decision["knowledge_id"], with_for_update=True, populate_existing=True)
    point = assert_unlocked(db, user_id, previous.decision["knowledge_id"])
    preset = point.data["preset_set"]
    if not matches(previous.decision, preset):
        fail(409, "预设集合已经更新，请重新进入练习")
    if "corrects_attempt_id" in previous.decision:
        fail(409, "请从当前待订正列表创建下一项订正")
    if successor := previous.decision.get("retry_task_id"):
        return db.get(Task, successor), False
    if not point.data.get("final_blueprint"):
        require_legacy_completion(db, task_id, point)
    task = allocate_preset_task(db, user_id, point, now)
    if not point.data.get("final_blueprint"):
        shuffle_task(db, task)
    retire_variants(db, user_id, point.id, task_id)
    previous.decision = {**previous.decision, "retry_task_id": task.id, "draft_answers": {}}
    return task, True
