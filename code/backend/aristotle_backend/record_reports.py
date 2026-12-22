"""Explicit durable whole-history reports; newest successful request wins reads."""

import time
from uuid import NAMESPACE_URL, uuid5

from pydantic import Field
from sqlalchemy import func, select, true, update

from .curriculum import lock_user
from .db import ServiceJob
from .job_lifecycle import LEGACY_REPORT_TTL, job_failure, task_window
from .providers import (
    GenerationPrompt,
    ModelContext,
    generate,
    start_task_budget,
    task_config,
)
from .record_history import scope_totals, statistics, timeline
from .record_model import authorize
from .record_summary import bounded_timeline
from .schemas import Input, Text

KIND = "learning_report"
SYSTEM = (
    "根据本人完整时序和统计写整体学习报告。区分原始练习、提示和变式；无样本不推断弱项。"
    "说明样本范围及覆盖差异，只有可比多轮才谨慎讨论变化。建议不改变资格。返回JSON对象report字符串。"
)


class ReportOutput(Input):
    report: Text = Field(max_length=16000)


def latest(db, user_id):
    row = db.scalar(
        select(ServiceJob)
        .where(ServiceJob.user_id == user_id, ServiceJob.kind == KIND, ServiceJob.status == "succeeded")
        .order_by(ServiceJob.created_at.desc(), ServiceJob.id.desc())
        .limit(1)
    )
    return row.result if row else None


def report_view(db, user_id):
    pending = db.scalar(
        select(ServiceJob)
        .where(
            ServiceJob.user_id == user_id,
            ServiceJob.kind == KIND,
            ServiceJob.status.in_(("queued", "running")),
        )
        .order_by(ServiceJob.created_at.desc(), ServiceJob.id.desc())
        .limit(1)
    )
    view = {"report": latest(db, user_id)}
    if pending:
        view["pending_job"] = job_view(pending)
    return view


def job_view(row):
    return {
        "id": row.id,
        "status": row.status,
        "created_at": row.created_at,
        "error_code": row.result.get("error_code"),
    }


def allocate(ctx, request_id):
    db, user_id = ctx.db, ctx.user.id
    key = str(uuid5(NAMESPACE_URL, f"{KIND}:{user_id}:{request_id}"))
    lock_user(db, user_id)
    now = ctx.request.app.state.clock()
    expire_jobs(db, user_id, now)
    row = db.get(ServiceJob, key)
    if row:
        db.commit()
        return row, False
    cfg = task_config(db, KIND)
    events = timeline(db, user_id, now)
    content = {
        **bounded_timeline(events),
        "statistics": statistics(events),
        "scope_totals": scope_totals(events),
        "data_cutoff": now,
        "answer_count": len(events),
        **task_window(now, cfg),
        "provider_namespace": cfg.namespace,
    }
    previous = db.scalar(
        select(ServiceJob.created_at)
        .where(ServiceJob.user_id == user_id, ServiceJob.kind == KIND)
        .order_by(ServiceJob.created_at.desc())
        .limit(1)
    )
    order = max(now, previous + 0.000001) if previous is not None else now
    row = ServiceJob(
        id=key, user_id=user_id, kind=KIND, status="queued", params=content, result={}, created_at=order
    )
    db.add(row)
    db.commit()
    return row, True


def generate_report(db, row, transport):
    user_id, content = row.user_id, dict(row.params)
    expected = content.pop("provider_namespace", None)
    created = row.created_at
    content.pop("deadline", None)
    budget_until = content.pop("budget_until", None)
    db.rollback()
    if budget_until is not None:
        start_task_budget(db, created, KIND, budget_until=budget_until)
    output, _ = generate(
        ModelContext(db, user_id, transport, expected),
        GenerationPrompt(KIND, SYSTEM, content, 4000),
        lambda data: ReportOutput.model_validate(data).model_dump(),
        validate_sources=lambda: authorize(db, user_id),
    )
    authorize(db, user_id)
    return {**output, "generated_at": time.time(), "data_cutoff": content["data_cutoff"]}


def run_report(sessions, job_id, transport=None):
    with sessions() as db:
        claimed = db.execute(
            update(ServiceJob)
            .where(ServiceJob.id == job_id, ServiceJob.kind == KIND, ServiceJob.status == "queued")
            .values(status="running")
        )
        db.commit()
        if not claimed.rowcount:
            return
        row = db.get(ServiceJob, job_id)
        try:
            result = generate_report(db, row, transport)
            status = "succeeded"
        except Exception as exc:
            db.rollback()
            result = job_failure(exc, "报告生成失败")
            status = "failed"
        db.execute(
            update(ServiceJob)
            .where(ServiceJob.id == job_id, ServiceJob.status == "running")
            .values(status=status, result=result)
        )
        db.commit()


def expire_jobs(db, user_id, now):
    db.execute(
        update(ServiceJob)
        .where(
            ServiceJob.user_id == user_id if user_id is not None else true(),
            ServiceJob.kind == KIND,
            ServiceJob.status.in_(("queued", "running")),
            func.coalesce(ServiceJob.params["deadline"].as_float(), ServiceJob.created_at + LEGACY_REPORT_TTL)
            < now,
        )
        .values(status="failed", result={"error_code": "interrupted", "error": "报告任务已超时，请主动重试"})
    )
