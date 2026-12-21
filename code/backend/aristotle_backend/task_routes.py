from uuid import uuid4

from aristotle_core.policy import POLICY_VERSION, assemble_practice
from fastapi import Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.sql.functions import count

from .api_access import current_user, fail, get_db, student, student_session
from .api_views import active_graph, attempt_view, learning_run, learning_state, owned, task_view
from .curriculum import (
    assert_unlocked,
    create_preset_task,
    iso,
    lock_user,
    progress_views,
)
from .curriculum import (
    feedback as preset_feedback,
)
from .curriculum_schemas import PresetTaskView, QuestionFeedback
from .db import (
    Attempt,
    CurriculumPoint,
    Material,
    Question,
    StandardQuestion,
    Task,
    TaskProgress,
    TaskQuestion,
)
from .graph_practice import assert_graph_actionable, complete_graph_round, create_graph_round, graph_progress
from .option_order import submission_options
from .practice_sheet import PracticeDraft, PracticeSheet, normalize_selection, pending_answers, save_draft
from .prerequisites import submission_time
from .round_selection import require_completed_diagnostic
from .schemas import (
    AttemptInput,
    AttemptView,
    CurriculumProgressView,
    GraphProgressView,
    HistoryView,
    LearningStateView,
    TaskInput,
    TaskView,
)
from .task_storage import store_task
from .workflow import (
    assert_task_actionable,
    create_point_practice,
    in_learning_scope,
    practice_evidence,
    selected_scope,
)


def install_task_routes(app):
    @app.get("/api/v1/knowledge", tags=["学习"])
    def knowledge(user=Depends(current_user), db=Depends(get_db)):
        graph = active_graph(db)
        return {"version": graph.version, "nodes": in_learning_scope(db, user, graph.nodes)}

    @app.get("/api/v1/learning-state", response_model=LearningStateView, tags=["学习"])
    def state(request: Request, user=Depends(student), db=Depends(get_db)):
        graph, _, states = learning_state(db, user, request.app.state.clock())
        return {
            "graph_version": graph.version,
            "policy_version": POLICY_VERSION,
            "window_days": 14,
            "states": states,
            "notice": "这是多题作答的规则摘要，不是学生总体认知等级或经验证的能力测量。",
        }

    @app.get(
        "/api/v1/curriculum-progress",
        response_model=dict[str, GraphProgressView | CurriculumProgressView],
        tags=["学习"],
    )
    def curriculum_progress(user=Depends(student), db=Depends(get_db)):
        if db.scalar(select(CurriculumPoint.id).limit(1)):
            return {
                key: {"total": v["preset_total"], "completed": v["preset_completed"]}
                for key, v in progress_views(db, user.id).items()
            }
        return graph_progress(db, user.id)

    @app.post(
        "/api/v1/knowledge-points/{knowledge_id}/reviews",
        status_code=201,
        response_model=TaskView,
        responses={200: {"model": TaskView, "description": "恢复未完成轮次"}},
        tags=["学习"],
    )
    def graph_review(knowledge_id: str, response: Response, ctx=Depends(student_session)):
        task, created = create_graph_round(ctx.db, ctx.user, knowledge_id, ctx.request.app.state.clock())
        ctx.db.commit()
        response.status_code = 201 if created else 200
        return task_view(ctx.db, task)

    @app.post("/api/v1/tasks", status_code=201, response_model=TaskView | PresetTaskView, tags=["学习"])
    def create_task(body: TaskInput, response: Response, ctx=Depends(student_session)):
        now = ctx.request.app.state.clock()
        if body.mode == "practice" and ctx.db.scalar(select(CurriculumPoint.id).limit(1)):
            task, created = create_preset_task(ctx.db, ctx.user, body.knowledge_id, now)
            ctx.db.commit()
            response.status_code = 201 if created else 200
            return task_view(ctx.db, task)
        lock_user(ctx.db, ctx.user.id)
        run = learning_run(ctx.db, ctx.user, now)
        if scope := selected_scope(ctx.db, ctx.user):
            if body.mode == "diagnostic":
                fail(409, "请选择诊断流程接口创建独立诊断轮次")
            task = scoped_practice(run, scope, body)
            ctx.db.commit()
            return task_view(ctx.db, task)
        return legacy_task(ctx, body, run)

    @app.get("/api/v1/tasks/{task_id}", response_model=TaskView | PresetTaskView, tags=["学习"])
    def get_task(task_id: str, user=Depends(student), db=Depends(get_db)):
        return task_view(db, owned(db, Task, task_id, user))

    @app.put("/api/v1/tasks/{task_id}/draft", response_model=TaskView | PresetTaskView, tags=["学习"])
    def update_draft(task_id: str, body: PracticeDraft, ctx=Depends(student_session)):
        lock_user(ctx.db, ctx.user.id)
        task = owned(ctx.db, Task, task_id, ctx.user)
        save_draft(ctx.db, task, body)
        ctx.db.commit()
        return task_view(ctx.db, task)

    @app.post("/api/v1/tasks/{task_id}/submit", response_model=TaskView | PresetTaskView, tags=["学习"])
    def submit_practice(task_id: str, body: PracticeSheet, ctx=Depends(student_session)):
        lock_user(ctx.db, ctx.user.id)
        task = owned(ctx.db, Task, task_id, ctx.user)
        try:
            submitted_at = submission_time(ctx.db, ctx.user.id, ctx.request.app.state.clock())
            for question, item in pending_answers(ctx.db, task, body):
                record_attempt(ctx.db, task, (question, item), submitted_at)
            if task.decision.get("policy_version") == "mastery-v4":
                task.decision = {**task.decision, "draft_answers": {}}
            ctx.db.flush()
            if task.decision.get("graph_practice"):
                complete_graph_round(ctx.db, task, "complete", ctx.request.app.state.clock())
            result = task_view(ctx.db, task)
            ctx.db.commit()
            return result
        except IntegrityError:
            ctx.db.rollback()
            fail(409, "本轮作答已更新，请重新打开练习")

    @app.post(
        "/api/v1/tasks/{task_id}/attempts", response_model=AttemptView | QuestionFeedback, tags=["学习"]
    )
    def submit(task_id: str, body: AttemptInput, ctx=Depends(student_session)):
        lock_user(ctx.db, ctx.user.id)
        task = owned(ctx.db, Task, task_id, ctx.user)
        if task.decision.get("policy_version") == "mastery-v4" and "corrects_attempt_id" not in task.decision:
            fail(409, "本轮练习须完成整卷后一次交卷")
        q = ctx.db.get(Question, body.question_key)
        if not q or not ctx.db.get(TaskQuestion, (task_id, body.question_key)):
            fail(404, "题目不属于该任务")

        options = submission_options(task, q)
        normalize_selection(body, options)

        def result_view(row, replayed):
            if body.selected_option_id is not None:
                if not task.decision.get("graph_practice") and ctx.db.get(StandardQuestion, q.key):
                    return preset_feedback(ctx.db, row, replayed)
                return {
                    "attempt_id": row.id,
                    "question_key": q.key,
                    "selected_option_id": body.selected_option_id,
                    "correct": row.correct,
                    "answer": {"option_id": chr(65 + options.index(q.answer))},
                    "explanation": q.explanation,
                    "replayed": replayed,
                    "created_at": iso(row.created_at),
                }
            return {**attempt_view(row, q, ctx.db), "replayed": replayed}

        def existing_result():
            by_submission = ctx.db.scalar(
                select(Attempt).where(
                    Attempt.user_id == ctx.user.id,
                    Attempt.task_id == task_id,
                    Attempt.submission_id == body.submission_id,
                )
            )
            by_question = ctx.db.scalar(
                select(Attempt).where(Attempt.task_id == task_id, Attempt.question_key == body.question_key)
            )
            if by_submission and (
                by_submission.question_key != body.question_key or by_submission.selected != body.selected
            ):
                fail(409, "同一 submission_id 不能用于不同作答")
            row = by_submission or by_question
            if row and row.selected != body.selected:
                fail(409, "本任务的该题已经提交，不能覆盖首次答案")
            return row

        existing = existing_result()
        if existing:
            return result_view(existing, True)
        validate_new_attempt(ctx, task, q, body)
        submitted_at = submission_time(ctx.db, ctx.user.id, ctx.request.app.state.clock())
        row = record_attempt(ctx.db, task, (q, body), submitted_at)
        try:
            ctx.db.commit()
        except IntegrityError:
            ctx.db.rollback()
            row = existing_result()
            if not row:
                fail(409, "作答保存冲突，请重试")
            return result_view(row, True)
        return result_view(row, False)

    @app.get("/api/v1/history", response_model=HistoryView, tags=["学习"])
    def history(
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
        user=Depends(student),
        db=Depends(get_db),
    ):
        rows = db.execute(
            select(Attempt, Question)
            .join(Question, Attempt.question_key == Question.key)
            .where(Attempt.user_id == user.id)
            .order_by(Attempt.created_at.desc(), Attempt.id)
            .offset(offset)
            .limit(limit)
        ).all()
        total = db.scalar(select(count()).select_from(Attempt).where(Attempt.user_id == user.id))
        correct_total = db.scalar(
            select(count()).select_from(Attempt).where(Attempt.user_id == user.id, Attempt.correct.is_(True))
        )
        return {
            "items": [{**attempt_view(a, q, db), "prompt": q.prompt} for a, q in rows],
            "limit": limit,
            "offset": offset,
            "total": total,
            "correct_total": correct_total,
        }


def question_candidates(db):
    latest = latest_published(db)
    candidates = [
        {"key": q.key, "question_id": q.question_id, "knowledge_id": q.knowledge_id, "level": q.level}
        for q in latest.values()
    ]
    return candidates


def latest_published(db):
    latest: dict[str, Question] = {}
    for q in db.scalars(select(Question).where(Question.status == "published")):
        if q.question_id not in latest or q.version > latest[q.question_id].version:
            latest[q.question_id] = q
    return latest


def link_task_materials(ctx, decision):
    materials = ctx.db.scalars(
        select(Material).where(
            Material.user_id == ctx.user.id,
            Material.deleted.is_(False),
            Material.confirmed.is_(True),
            Material.rag_target.is_(None),
            Material.knowledge_id == decision["knowledge_id"],
        )
    ).all()
    decision["material_ids"] = [m.id for m in materials]
    decision["status"] = (
        "ready" if decision["question_keys"] else ("material_review" if materials else "content_unavailable")
    )


def scoped_practice(run, scope, body):
    """Reuse only an unfinished task for the student's explicit point and optional level."""
    existing = run.db.scalar(
        select(Task)
        .join(TaskProgress)
        .where(
            Task.user_id == run.user.id,
            TaskProgress.scope_id == scope.id,
            TaskProgress.round_id.is_(None),
            TaskProgress.status.in_(["pending", "accepted", "active"]),
            Task.decision["knowledge_id"].as_string() == body.knowledge_id,
        )
        .order_by(Task.created_at.desc(), Task.id.desc())
        .limit(1)
    )
    if existing:
        require_completed_diagnostic(run.db, run.user, scope)
        if body.target_level and existing.decision["target_level"] != body.target_level:
            fail(409, f"当前任务 {existing.id} 与指定维度不同，请完成或跳过后再申请")
        return existing
    return create_point_practice(run, body.knowledge_id, body.target_level)


def legacy_task(ctx, body, run):
    candidates = question_candidates(ctx.db)
    try:
        decision = assemble_practice(
            practice_evidence(run),
            candidates,
            body.knowledge_id,
            body.target_level,
        )
    except ValueError as e:
        fail(409, str(e))
    link_task_materials(ctx, decision)
    task = Task(
        id=str(uuid4()),
        user_id=ctx.user.id,
        mode=body.mode,
        graph_version=run.graph.version,
        decision=decision,
        evidence_snapshot=run.states,
        created_at=run.now,
    )
    store_task(ctx.db, task)
    ctx.db.commit()
    return task_view(ctx.db, task)


def validate_new_attempt(ctx, task, q, body):
    if task.decision.get("graph_practice"):
        assert_graph_actionable(ctx.db, task)
    if task.mode == "practice" and ctx.db.get(CurriculumPoint, q.knowledge_id):
        assert_unlocked(ctx.db, ctx.user.id, q.knowledge_id)
    if "corrects_attempt_id" in task.decision:
        point = ctx.db.get(CurriculumPoint, q.knowledge_id)
        preset = point.data["preset_set"]
        if (preset["id"], preset["version"]) != (
            task.decision["preset_set_id"],
            task.decision["preset_set_version"],
        ):
            fail(409, "预设集合已变更，请重新查看待订正题目")
    if "preset_set_id" not in task.decision:
        assert_task_actionable(ctx.db, task)
    if q.status != "published":
        fail(409, "题目已停用，不接受新作答；请重新请求任务")
    if body.selected not in q.options:
        fail(422, "提交答案必须属于题目选项")


def record_attempt(db, task, answer, submitted_at):
    q, body = answer
    row = Attempt(
        id=str(uuid4()),
        user_id=task.user_id,
        task_id=task.id,
        question_key=q.key,
        submission_id=body.submission_id,
        selected=body.selected,
        correct=body.selected == q.answer,
        created_at=submitted_at,
    )
    progress = db.get(TaskProgress, task.id)
    db.add(row)
    if progress:
        progress.status = "active"
    return row
