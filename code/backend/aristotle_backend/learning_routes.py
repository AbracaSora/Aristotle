from fastapi import Depends, Query, Request, Response
from sqlalchemy import func, select

from .api_access import student_session
from .api_views import learning_run
from .curriculum import lock_user, locked_course_points
from .db import (
    DiagnosticRound,
    LearnerProfile,
    LearningScope,
    Task,
    TaskProgress,
)
from .diagnostic import chapter_preview, coverage_view
from .flow_schemas import (
    DiagnosticInput,
    ScopeChoice,
    TaskAction,
)
from .graph_practice import complete_graph_round
from .round_selection import chapter_rounds, require_completed_diagnostic, selection_for
from .schemas import TaskInput
from .workflow import (
    FLOW_VERSION,
    assert_task_actionable,
    available_questions,
    create_diagnostic,
    create_recommendation,
    diagnostic_view,
    finish_task,
    reject,
    selected_scope,
)


def install(app, dependencies, services):
    get_db = dependencies.get_db
    current_user = dependencies.current_user
    student = dependencies.student
    state_of, graph_of, task_view, owned, audit_record = services

    def scope_view(scope):
        return {
            "id": scope.id,
            "title": scope.title,
            "knowledge_ids": scope.knowledge_ids,
            "published": scope.published,
            "description": scope.description,
        }

    @app.get("/api/v1/capabilities", tags=["学习流程"])
    def capabilities(user=Depends(current_user)):
        from .providers import ProviderFailure, provider_config

        def configured(kind):
            try:
                return provider_config(kind).configured
            except ProviderFailure:
                return False

        return {
            "flow_version": FLOW_VERSION,
            "modules": {
                "identity_and_storage": "implemented",
                "scope_and_task_lifecycle": "implemented",
                "diagnosis_and_recommendation": "rule-baseline",
                "content_bank": "versioned-published-questions",
                "pdf_extraction": "pypdf-text",
                "knowledge_association": "name-match-v1-requires-confirmation",
                "knowledge_map": "interactive-prerequisite-map",
                "semantic_retrieval": "pgvector" if configured("embedding") else "not-configured",
                "llm_annotation": "openai-compatible" if configured("generation") else "not-configured",
                "llm_explanation": "grounded-openai-compatible"
                if configured("generation")
                else "not-configured",
                "backup_and_performance_acceptance": "deployment-verification-required",
            },
        }

    @app.get("/api/v1/admin/scopes/{scope_id}/question-coverage", tags=["408 内容维护"])
    def question_coverage(scope_id: str, user=Depends(dependencies.maintainer), db=Depends(get_db)):
        scope = db.get(LearningScope, scope_id)
        if not scope or not scope.published:
            reject(404, "开放章节不存在")
        pool = available_questions(db, [{"id": key} for key in scope.knowledge_ids])
        return coverage_view(scope, pool)

    @app.get("/api/v1/scopes", tags=["学习流程"])
    def scopes(user=Depends(current_user), db=Depends(get_db)):
        return {"items": [scope_view(s) for s in db.scalars(select(LearningScope))]}

    @app.patch("/api/v1/learning-scope", tags=["学习流程"])
    def choose_scope(body: ScopeChoice, user=Depends(student), db=Depends(get_db)):
        lock_user(db, user.id)
        scope = db.get(LearningScope, body.scope_id)
        if not scope or not scope.published:
            reject(409, "该范围尚未开放，不会删除你的其他学习记录")
        graph_ids = {n["id"] for n in graph_of(db).nodes}
        if not scope.knowledge_ids or not set(scope.knowledge_ids) <= graph_ids:
            reject(409, "范围引用的知识结构尚未发布")
        profile = db.get(LearnerProfile, user.id)
        if profile:
            profile.scope_id = scope.id
        else:
            db.add(LearnerProfile(user_id=user.id, scope_id=scope.id))
        db.commit()
        return {"selected_scope": scope_view(scope), "history_preserved": True}

    @app.get("/api/v1/learning-context", tags=["学习流程"])
    def context(user=Depends(student), db=Depends(get_db)):
        scope = selected_scope(db, user)
        if not scope:
            return {
                "selected_scope": None,
                "initial_completed": False,
                "diagnostic": None,
                "current_task": None,
                "last_feedback": None,
                "stage": "scope",
            }
        ongoing, initial = chapter_rounds(db, user, scope)
        diagnostic = ongoing or initial
        active, feedback = scope_activity(db, user, scope)
        view = diagnostic_view(db, diagnostic) if diagnostic else None
        return {
            "selected_scope": scope_view(scope),
            "initial_completed": initial is not None,
            "diagnostic": view,
            "initial_preview": None
            if diagnostic
            else chapter_preview(
                scope, available_questions(db, [{"id": key} for key in scope.knowledge_ids])
            ),
            "current_task": task_view(db, active) if active else None,
            "last_feedback": feedback,
            "stage": learning_stage(view, initial, active),
        }

    @app.post("/api/v1/diagnostics", status_code=201, tags=["学习流程"])
    def start_diagnostic(body: DiagnosticInput, request: Request, user=Depends(student), db=Depends(get_db)):
        lock_user(db, user.id)
        run = learning_run(db, user, request.app.state.clock())
        row = create_diagnostic(
            run,
            body.knowledge_id,
            body.target_level,
        )
        db.commit()
        return diagnostic_view(db, row)

    @app.get("/api/v1/diagnostics/{round_id}", tags=["学习流程"])
    def get_diagnostic(round_id: str, user=Depends(student), db=Depends(get_db)):
        return diagnostic_view(db, owned(db, DiagnosticRound, round_id, user))

    @app.post("/api/v1/diagnostics/{round_id}/cancel", tags=["学习流程"])
    def cancel_retest(round_id: str, ctx=Depends(student_session)):
        lock_user(ctx.db, ctx.user.id)
        row = owned(ctx.db, DiagnosticRound, round_id, ctx.user)
        scope = selected_scope(ctx.db, ctx.user, True)
        if row.scope_id != scope.id or selection_for(row, scope)["kind"] != "retest":
            reject(409, "只能结束当前章节的知识点复测")
        if row.status == "active":
            supersede_round(ctx.db, row)
            ctx.db.commit()
        elif row.status != "superseded":
            reject(409, "已完成的复测不能撤销")
        return diagnostic_view(ctx.db, row)

    @app.post("/api/v1/diagnostics/{round_id}/restart", status_code=201, tags=["学习流程"])
    def restart_diagnostic(round_id: str, response: Response, ctx=Depends(student_session)):
        db, user = ctx.db, ctx.user
        lock_user(db, user.id)
        old = owned(db, DiagnosticRound, round_id, user)
        scope = selected_scope(db, user, True)
        if old.status != "active" or old.scope_id != scope.id:
            reject(409, "只能重建当前范围的未完成诊断")
        selection = selection_for(old, scope)
        supersede_round(db, old)
        run = learning_run(db, user, ctx.request.app.state.clock())
        if selection["kind"] == "retest" and not has_retest_questions(run, selection):
            db.commit()
            response.status_code = 200
            return diagnostic_view(db, old)
        row = create_diagnostic(run, restart=None if selection["kind"] == "initial" else selection)
        db.commit()
        return diagnostic_view(db, row)

    @app.post("/api/v1/recommendations", status_code=201, tags=["学习流程"])
    def recommendation(body: TaskInput, request: Request, user=Depends(student), db=Depends(get_db)):
        lock_user(db, user.id)
        run = learning_run(db, user, request.app.state.clock())
        scope = selected_scope(db, user, True)
        require_completed_diagnostic(db, user, scope)
        existing = pending_recommendation(db, user, scope)
        locked = locked_course_points(db, user.id)
        if body.knowledge_id in locked:
            reject(409, "请先完成各直接前驱预设并达到三分之二正确率")
        if existing:
            if existing.decision["knowledge_id"] not in locked:
                check_requested_goal(existing, body)
                return task_view(db, existing)
            old = db.get(TaskProgress, existing.id)
            old.status = "superseded"
            old.data = {
                **old.data,
                "reason": "先修正确率回落，请先复习前驱",
                "ended_at": request.app.state.clock(),
            }
        task = create_recommendation(
            run,
            body.knowledge_id,
            body.target_level,
        )
        db.commit()
        return task_view(db, task)

    @app.post("/api/v1/tasks/{task_id}/actions", tags=["学习流程"])
    def task_action(task_id: str, body: TaskAction, ctx=Depends(student_session)):
        lock_user(ctx.db, ctx.user.id)
        task = owned(ctx.db, Task, task_id, ctx.user)
        if task.decision.get("graph_practice"):
            complete_graph_round(ctx.db, task, body.action, ctx.request.app.state.clock())
            ctx.db.commit()
            return {"task": task_view(ctx.db, task), "replacement": None}
        progress = ctx.db.get(TaskProgress, task.id)
        if not progress:
            reject(409, "这是旧版练习记录，请从学习计划请求新任务")
        scope = selected_scope(ctx.db, ctx.user, True)
        if progress.scope_id != scope.id:
            reject(409, "请先切回任务所属范围")
        if progress.status == "completed" and body.action == "complete":
            return {"task": task_view(ctx.db, task), "replacement": None}
        validate_transition(ctx, task, progress, body)
        replacement = apply_transition(ctx, task, progress, body)
        ctx.db.commit()
        return {
            "task": task_view(ctx.db, task),
            "replacement": task_view(ctx.db, replacement) if replacement else None,
        }

    @app.post(
        "/api/v1/tasks/{task_id}/explanation",
        deprecated=True,
        summary="旧解释入口，请使用 POST /api/v1/explanations",
        tags=["学习流程"],
    )
    def explanation_placeholder(task_id: str, user=Depends(student), db=Depends(get_db)):
        owned(db, Task, task_id, user)
        reject(501, "请使用 POST /api/v1/explanations，提交已获授权的来源和作答 ID")

    @app.get("/api/v1/learning-timeline", tags=["学习流程"])
    def timeline(
        limit: int = Query(100, ge=1, le=100), offset: int = Query(0, ge=0), ctx=Depends(student_session)
    ):
        db, user = ctx.db, ctx.user
        rows = db.execute(
            select(Task, TaskProgress)
            .join(TaskProgress)
            .where(Task.user_id == user.id)
            .order_by(Task.created_at.desc(), Task.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        return {
            "total": db.scalar(
                select(func.count()).select_from(Task).join(TaskProgress).where(Task.user_id == user.id)
            ),
            "limit": limit,
            "offset": offset,
            "items": [
                {
                    "id": t.id,
                    "scope_id": p.scope_id,
                    "mode": t.mode,
                    "status": p.status,
                    "goal": p.data.get("goal"),
                    "activity": p.data.get("activity"),
                    "created_at": t.created_at,
                    "feedback": p.data.get("feedback"),
                    "policy_version": t.decision["policy_version"],
                }
                for t, p in rows
            ],
        }


def learning_stage(view, initial, active):
    if not initial or view["status"] == "active":
        return "retest" if (view or {}).get("kind") == "retest" else "diagnosis"
    return "activity" if active else "recommendation"


def scope_activity(db, user, scope):
    tasks = db.execute(
        select(Task, TaskProgress)
        .join(TaskProgress)
        .where(Task.user_id == user.id, TaskProgress.scope_id == scope.id)
        .order_by(Task.created_at.desc(), Task.id.desc())
    ).all()
    locked = locked_course_points(db, user.id)
    active = next(
        (
            t
            for t, p in tasks
            if p.status in ("recommended", "accepted", "active")
            and not p.round_id
            and t.decision["knowledge_id"] not in locked
        ),
        None,
    )
    completed = [p for _, p in tasks if p.status == "completed"]
    feedback = (
        max(completed, key=lambda p: p.data.get("completed_at", 0)).data.get("feedback")
        if completed
        else None
    )
    return active, feedback


def pending_recommendation(db, user, scope):
    existing = db.scalar(
        select(Task)
        .join(TaskProgress)
        .where(
            Task.user_id == user.id,
            TaskProgress.scope_id == scope.id,
            TaskProgress.round_id.is_(None),
            TaskProgress.status.in_(["recommended", "accepted", "active"]),
        )
        .order_by(Task.created_at.desc())
        .limit(1)
    )
    return existing


def validate_transition(ctx, task, progress, body):
    if progress.status in ("completed", "skipped", "superseded"):
        reject(409, "该任务已结束")
    if progress.round_id and body.action in ("skip", "replace"):
        reject(409, "诊断片段需要完成才能汇总；可以关闭并稍后继续")
    if not progress.round_id and body.action in ("accept", "start", "complete"):
        if task.decision["knowledge_id"] in locked_course_points(ctx.db, ctx.user.id):
            reject(409, "先修条件已变化，请先复习前驱知识点")


def apply_transition(ctx, task, progress, body):
    replacement = None
    if body.action in ("accept", "start"):
        if task.decision["status"] == "content_unavailable":
            reject(409, "内容不足，不能接受为空任务")
        progress.status = "accepted" if body.action == "accept" else "active"
        progress.data = {**progress.data, "accepted_at": ctx.request.app.state.clock()}
    elif body.action == "complete":
        finish_with_feedback(ctx, task, progress)
    else:
        progress.status = "skipped" if body.action == "skip" else "superseded"
        progress.data = {
            **progress.data,
            "reason": body.reason,
            "ended_at": ctx.request.app.state.clock(),
        }
        if body.action == "replace":
            run = learning_run(ctx.db, ctx.user, ctx.request.app.state.clock())
            replacement = create_recommendation(
                run,
                task.decision["knowledge_id"],
                task.decision["target_level"],
                task.decision["question_keys"],
            )
    return replacement


def supersede_round(db, row):
    for progress in db.scalars(select(TaskProgress).where(TaskProgress.round_id == row.id)):
        if progress.status != "completed":
            progress.status = "superseded"
    row.status = "superseded"
    db.flush()


def has_retest_questions(run, selection):
    nodes = [n for n in run.graph.nodes if n["id"] in selection["knowledge_ids"]]
    return any(q.level in selection["levels"] for q in available_questions(run.db, nodes))


def check_requested_goal(task, body):
    for key in ("knowledge_id", "target_level"):
        requested = getattr(body, key)
        if requested is not None and requested != task.decision[key]:
            reject(409, f"当前任务 {task.id} 与指定目标不同，请完成或跳过当前任务再申请")


def finish_with_feedback(ctx, task, progress):
    assert_task_actionable(ctx.db, task)
    run = learning_run(ctx.db, ctx.user, ctx.request.app.state.clock())
    feedback = finish_task(run, task, progress)
    if progress.round_id and task.decision.get("assessment_kind") == "retest":
        states = learning_run(ctx.db, ctx.user, run.now).states
        state = next((s for s in states if s["knowledge_id"] == feedback["knowledge_id"]), None)
        progress.data = {**progress.data, "feedback": {**feedback, "state": state}}
