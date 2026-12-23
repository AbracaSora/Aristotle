"""Authenticated round history, explicit reports and read-only tutoring routes."""

from fastapi import BackgroundTasks, Depends, Query, Response

from .api_access import fail, student_session
from .curriculum import point_or_404
from .db import ServiceJob
from .providers import ProviderFailure
from .record_chat import ChatRequest, ChatResult, chat
from .record_history import attempt_count, history
from .record_reports import KIND, allocate, expire_jobs, job_view, report_view, run_report
from .schemas import Identifier, Input
from .tutor_tools import load_reference


class Excerpt(Input):
    title: str
    location: str
    text: str


class ReportRequest(Input):
    request_id: Identifier


def install(app):
    @app.get("/api/v1/learning-records", tags=["学习记录"])
    def rounds(
        knowledge_id: str | None = None,
        offset: int = Query(0, ge=0),
        limit: int = Query(20, ge=1, le=100),
        ctx=Depends(student_session),
    ):
        rows = history(ctx.db, ctx.user.id, knowledge_id)
        page = list(reversed(rows))[offset : offset + limit]
        items = [{k: v for k, v in r.items() if k != "questions"} for r in page]
        return {
            "items": items,
            "total": len(rows),
            "attempt_count": attempt_count(rows),
            "offset": offset,
            "limit": limit,
        }

    @app.get("/api/v1/learning-records/{round_id}", tags=["学习记录"])
    def detail(round_id: str, ctx=Depends(student_session)):
        row = next((r for r in history(ctx.db, ctx.user.id) if r["id"] == round_id), None)
        if row is None:
            fail(404, "学习记录不存在")
        return row

    @app.get("/api/v1/me/learning-report", tags=["学习记录"])
    def report(ctx=Depends(student_session)):
        return report_view(ctx.db, ctx.user.id)

    @app.post("/api/v1/me/learning-report", status_code=202, tags=["学习记录"])
    def generate(body: ReportRequest, background: BackgroundTasks, ctx=Depends(student_session)):
        try:
            row, created = allocate(ctx, body.request_id)
        except ProviderFailure as exc:
            fail(503, str(exc))
        response = job_view(row)
        if created:
            background.add_task(
                run_report,
                ctx.request.app.state.sessions,
                row.id,
                getattr(ctx.request.app.state, "model_transport", None),
            )
        return response

    @app.get("/api/v1/me/learning-report/jobs/{job_id}", tags=["学习记录"])
    def status(job_id: str, ctx=Depends(student_session)):
        expire_jobs(ctx.db, ctx.user.id, ctx.request.app.state.clock())
        ctx.db.commit()
        row = ctx.db.get(ServiceJob, job_id)
        if row is None or row.user_id != ctx.user.id or row.kind != KIND:
            fail(404, "报告任务不存在")
        return job_view(row)

    @app.get(
        "/api/v1/learning-assistant/references/{reference_id}", response_model=Excerpt, tags=["学习记录"]
    )
    def reference(
        reference_id: Identifier, knowledge_id: Identifier, response: Response, ctx=Depends(student_session)
    ):
        point_or_404(ctx.db, knowledge_id)
        excerpt = load_reference(ctx, knowledge_id, reference_id)
        if not excerpt:
            fail(404, "引用已不可用，请核对资料授权并重新提问。")
        response.headers["Cache-Control"] = "no-store"
        return excerpt

    @app.post(
        "/api/v1/learning-assistant",
        response_model=ChatResult,
        response_model_exclude_none=True,
        tags=["学习记录"],
    )
    def assistant(body: ChatRequest, ctx=Depends(student_session)):
        try:
            return chat(ctx, body)
        except ProviderFailure as exc:
            fail(502, str(exc))
