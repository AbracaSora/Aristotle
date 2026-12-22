"""Private AI exercises with immediate feedback and no mastery or diagnostic side effects."""

from uuid import uuid4

from fastapi import BackgroundTasks, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from .adaptive_corrections import CorrectionRequest, correction_target, related, validate_pending
from .adaptive_corrections import allocate as allocate_variant
from .api_access import fail, student_session
from .curriculum import assert_unlocked, iso, lock_user, public_question
from .curriculum_schemas import QuestionPublic, TestAnswer, TestError, TestQuestionFeedback
from .db import PracticeSheet, Question, Task
from .final_generation import run_generation
from .final_papers import published_examples, service_ready
from .job_lifecycle import task_window
from .paper_lifecycle import check_polled_paper, recover_expired
from .schemas import Identifier, Input


class NewPractice(Input):
    request_id: Identifier
    question_count: int = Field(default=3, ge=1, le=20, strict=True)


class PracticeAnswer(TestAnswer):
    submission_id: Identifier


class PracticeSummary(BaseModel):
    practice_id: str
    knowledge_id: str
    status: str
    question_count: int
    answered: int
    correct: int
    created_at: str


class PracticeDetail(PracticeSummary):
    questions: list[QuestionPublic]
    feedback: list[TestQuestionFeedback]
    error: TestError | None


class PracticeHistory(BaseModel):
    items: list[PracticeSummary]
    total: int
    offset: int
    limit: int


def summary(row):
    return {
        "practice_id": row.id,
        "knowledge_id": row.knowledge_id,
        "status": row.status,
        "question_count": row.rules["question_count"],
        "answered": len(row.submissions),
        "correct": sum(item["correct"] for item in row.submissions),
        "created_at": iso(row.created_at),
    }


def own(ctx, key):
    row = ctx.db.get(PracticeSheet, key)
    if not row or row.user_id != ctx.user.id:
        fail(404, "加练记录不存在")
    return row


def generation_context(db, point, now):
    cfg = service_ready(db, "practice_generation")
    keys = list(
        db.scalars(
            select(Question.key)
            .where(
                Question.status == "published", Question.key.in_(point.data["preset_set"]["question_keys"])
            )
            .order_by(Question.key)
            .limit(3)
        )
    )

    return {
        "namespace": cfg.namespace,
        **task_window(now, cfg),
        "knowledge_name": point.data["name"],
        "description": point.data["description"],
        "examples": published_examples(db, keys),
    }


def check_available(db, user_id, knowledge_id):
    active = select(PracticeSheet.id).where(
        PracticeSheet.user_id == user_id,
        PracticeSheet.knowledge_id == knowledge_id,
        PracticeSheet.status.in_(("ready", "generating")),
        PracticeSheet.rules["correction_task_id"].as_string().is_(None),
    )
    if db.scalar(active.limit(1)):
        fail(409, "请先继续或结束现有加练")


def allocate(ctx, knowledge_id, body):
    db, user = ctx.db, ctx.user
    lock_user(db, user.id)
    now = ctx.request.app.state.clock()
    recover_expired(db, user.id, knowledge_id, now)
    previous = db.scalar(
        select(PracticeSheet).where(
            PracticeSheet.user_id == user.id, PracticeSheet.request_id == body.request_id
        )
    )
    if previous:
        if (
            previous.rules.get("correction_task_id")
            or previous.knowledge_id != knowledge_id
            or previous.rules["question_count"] != body.question_count
        ):
            fail(409, "同一请求不能改变加练目标或题数")
        return previous, False
    point = assert_unlocked(db, user.id, knowledge_id)
    check_available(db, user.id, knowledge_id)
    row = PracticeSheet(
        id=str(uuid4()),
        user_id=user.id,
        knowledge_id=knowledge_id,
        request_id=body.request_id,
        status="generating",
        rules={"question_count": body.question_count},
        questions=[],
        submissions=[],
        generation_context=generation_context(db, point, now),
        created_at=now,
    )
    db.add(row)
    db.commit()
    return row, True


def record_answer(row, body, submitted_at):
    q = next((q for q in row.questions if q["key"] == body.question_key), None)
    if not q or body.selected_option_id not in {o["id"] for o in q["options"]}:
        fail(422, "题目或选项不属于本次加练")
    if any(item["question_key"] == q["key"] for item in row.submissions):
        fail(409, "本题已提交")
    item = {
        **body.model_dump(),
        "submitted_at": submitted_at,
        "correct": body.selected_option_id == q["answer"]["option_id"],
        "answer": q["answer"],
        "explanation": q["explanation"],
    }
    row.submissions = [*row.submissions, item]
    if len(row.submissions) == len(row.questions):
        row.status = "completed"
    return item


def install_practice_routes(app):
    install_variant_routes(app)
    base = "/api/v1/knowledge-points/{knowledge_id}/ai-practices"
    detail_path = "/api/v1/ai-practices/{practice_id}"
    tags = ["个人 AI 加练"]

    @app.post(base, status_code=202, response_model=PracticeSummary, tags=tags)
    def create(
        knowledge_id: str, body: NewPractice, background: BackgroundTasks, ctx=Depends(student_session)
    ):
        row, created = allocate(ctx, knowledge_id, body)
        return start_generation(ctx, background, row, created)

    @app.get(base, response_model=PracticeHistory, tags=tags)
    def history(
        knowledge_id: str,
        limit: int = Query(20, ge=1, le=100),
        offset: int = Query(0, ge=0),
        ctx=Depends(student_session),
    ):
        where = (
            PracticeSheet.user_id == ctx.user.id,
            PracticeSheet.knowledge_id == knowledge_id,
            PracticeSheet.rules["correction_task_id"].as_string().is_(None),
        )
        rows = ctx.db.scalars(
            select(PracticeSheet)
            .where(*where)
            .order_by(PracticeSheet.created_at.desc(), PracticeSheet.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return {
            "items": [summary(r) for r in rows],
            "limit": limit,
            "offset": offset,
            "total": ctx.db.scalar(select(func.count()).select_from(PracticeSheet).where(*where)),
        }

    @app.get(detail_path, response_model=PracticeDetail, tags=tags)
    def detail(practice_id: str, ctx=Depends(student_session)):
        row = own(ctx, practice_id)
        if check_polled_paper(ctx.db, row):
            row = own(ctx, practice_id)
        return {
            **summary(row),
            "questions": [public_question(q) for q in row.questions],
            "feedback": row.submissions,
            "error": row.error,
        }

    @app.post(detail_path + "/answers", response_model=TestQuestionFeedback, tags=tags)
    def answer(practice_id: str, body: PracticeAnswer, ctx=Depends(student_session)):
        lock_user(ctx.db, ctx.user.id)
        row = own(ctx, practice_id)
        old = next((i for i in row.submissions if i["submission_id"] == body.submission_id), None)
        if old:
            if any(old[k] != v for k, v in body.model_dump().items()):
                fail(409, "提交编号已用于不同答案")
            return old
        if row.status != "ready":
            fail(409, "当前加练未开放作答")
        assert_unlocked(ctx.db, ctx.user.id, row.knowledge_id)
        validate_pending(ctx, row)
        item = record_answer(row, body, ctx.request.app.state.clock())
        ctx.db.commit()
        return item

    @app.post(detail_path + "/abandon", response_model=PracticeSummary, tags=tags)
    def abandon(practice_id: str, ctx=Depends(student_session)):
        lock_user(ctx.db, ctx.user.id)
        row = own(ctx, practice_id)
        ctx.db.refresh(row, with_for_update=True)
        if row.status in ("ready", "generating"):
            row.status = "abandoned"
            ctx.db.commit()
        elif row.status != "abandoned":
            fail(409, "本次加练已结束")
        return summary(row)


def install_variant_routes(app):
    @app.post(
        "/api/v1/tasks/{task_id}/corrections/{question_key}",
        status_code=202,
        response_model=PracticeSummary,
        tags=["个人 AI 订正"],
    )
    def create(
        body: CorrectionRequest,
        background: BackgroundTasks,
        target=Depends(correction_target),
        ctx=Depends(student_session),
    ):
        row, created = allocate_variant(ctx, target[0], target[1], body)
        return start_generation(ctx, background, row, created)

    @app.get(
        "/api/v1/tasks/{task_id}/corrections/{question_key}",
        response_model=PracticeHistory,
        tags=["个人 AI 订正"],
    )
    def history(
        limit: int = Query(20, ge=1, le=100),
        offset: int = Query(0, ge=0),
        target=Depends(correction_target),
        ctx=Depends(student_session),
    ):
        task = ctx.db.get(Task, target[0])
        if not task or task.user_id != ctx.user.id:
            fail(404, "练习不存在")
        rows = related(ctx, target[0], target[1])
        return {
            "items": [summary(r) for r in rows[offset : offset + limit]],
            "total": len(rows),
            "offset": offset,
            "limit": limit,
        }


def start_generation(ctx, background, row, created):
    if created:
        state = ctx.request.app.state
        background.add_task(
            run_generation, state.sessions, row.id, getattr(state, "model_transport", None), PracticeSheet
        )
    return summary(row)
