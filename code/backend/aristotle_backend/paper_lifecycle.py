"""Version-neutral failure receipts and retirement of unsubmitted correction sheets."""

from sqlalchemy import select, update

from .db import FinalTest, PracticeSheet, ServiceJob

FAILED_JOB = "final_generation_failure"


def failed_paper(db, user_id, *, request_id=None, test_id=None):
    query = select(ServiceJob).where(ServiceJob.user_id == user_id, ServiceJob.kind == FAILED_JOB)
    if request_id is not None:
        query = query.where(ServiceJob.params["request_id"].as_string() == request_id)
    else:
        query = query.where(ServiceJob.id == test_id)
    job = db.scalar(query)
    if not job:
        return None
    # A transient response for idempotent retries and polling. Never reinsert the paper.
    return FinalTest(
        id=job.id,
        user_id=user_id,
        created_at=job.created_at,
        status="generation_failed",
        knowledge_id=job.params["knowledge_id"],
        request_id=job.params["request_id"],
        version=job.params["version"],
        generation_context=job.params,
        error=job.result["error"],
    )


def mark_failed(db, row, error):
    if isinstance(row, FinalTest) and row.rules.get("final_blueprint"):
        db.add(
            ServiceJob(
                id=row.id,
                user_id=row.user_id,
                kind=FAILED_JOB,
                status="failed",
                created_at=row.created_at,
                params={
                    "knowledge_id": row.knowledge_id,
                    "request_id": row.request_id,
                    "version": row.version,
                    "requested_rules": row.generation_context["requested_rules"],
                },
                result={"implementation": "openai-compatible", "error": error},
            )
        )
        db.delete(row)
        db.flush()
    else:
        row.status, row.error = "generation_failed", error


def retire_variants(db, user_id, knowledge_id, task_id=None):
    key = PracticeSheet.rules["correction_task_id"].as_string()
    db.execute(
        update(PracticeSheet)
        .where(
            PracticeSheet.user_id == user_id,
            PracticeSheet.knowledge_id == knowledge_id,
            key == task_id if task_id else key.is_not(None),
            PracticeSheet.status.in_(("ready", "generating")),
        )
        .values(status="abandoned")
        .execution_options(synchronize_session="fetch")
    )


def recover_expired(db, user_id, point_id, now):
    """Also recover abandoned worker claims when the API stays up after a worker crash."""
    expired = db.scalars(
        select(FinalTest)
        .where(
            FinalTest.user_id == user_id,
            FinalTest.knowledge_id == point_id,
            FinalTest.status == "generating",
            FinalTest.created_at < now - 1800,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    for row in expired:
        mark_failed(db, row, {"code": "interrupted", "message": "此前生成任务已过期，可重新申请"})
