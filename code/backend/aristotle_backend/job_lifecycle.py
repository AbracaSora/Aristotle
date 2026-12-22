"""Deadlines, claim ownership and redacted failures shared by background jobs."""

from .model_policy import ProviderFailure

# Processing budget ends first. Only allow a short grace period for durable result storage.
RECOVERY_GRACE = 30
LEGACY_CLAIM_TTL = 30 * 60
LEGACY_REPORT_TTL = 120
IMPORT_QUEUE_TTL = 24 * 60 * 60
PDF_TIMEOUT = 30
MINERU_TIMEOUT = 180
MINERU_REQUEST_TIMEOUT = 30
IMPORT_LOCAL_TTL = PDF_TIMEOUT + RECOVERY_GRACE
IMPORT_CLOUD_TTL = IMPORT_LOCAL_TTL + MINERU_TIMEOUT
HINT_CLAIM_TTL = 180


def task_window(created_at, config):
    until = created_at + config.total_budget
    return {"budget_until": until, "deadline": until + RECOVERY_GRACE}


def owns_claim(job, key, token):
    return job is not None and job.status == "running" and job.result.get(key) == token


def job_failure(error, message):
    if isinstance(error, ProviderFailure):
        return {"error_code": error.code, "error": str(error), "retryable": error.retryable}
    return {"error_code": "internal_error", "error": message, "retryable": False}


def interrupt(job, message, code="interrupted"):
    job.status = "failed"
    job.result = {
        "implementation": job.result.get("implementation"),
        "error_code": code,
        "error": message,
        "retryable": False,
    }
