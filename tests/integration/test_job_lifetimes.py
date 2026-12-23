"""Recovery checks use isolated databases and never replay paid requests."""

import time

import httpx
import pytest
from aristotle_backend.db import ModelCall, ServiceJob
from aristotle_backend.import_jobs import run_import
from aristotle_backend.model_jobs import expire_running
from aristotle_backend.providers import (
    ModelContext,
    ModelRequest,
    ProviderConfig,
    ProviderFailure,
    request_model,
)
from aristotle_backend.record_reports import run_report
from sqlalchemy import select

REPORT = "/api/v1/me/learning-report"


def test_learner_can_resume_polling_after_leaving_without_resubmitting(app, client, login, monkeypatch):
    from aristotle_backend import learning_records

    monkeypatch.setattr(learning_records, "run_report", lambda *a: None)
    h = login()
    key = client.post(REPORT, headers=h, json={"request_id": "resume"}).json()["id"]
    assert client.get(REPORT, headers=h).json()["pending_job"]["id"] == key
    assert "pending_job" not in client.get(REPORT, headers=login("student2")).json()
    expire_running(app.state.sessions, time.time() + 1000)
    with app.state.sessions() as db:
        assert db.get(ServiceJob, key).result["error_code"] == "interrupted"
        assert "pending_job" not in client.get(REPORT, headers=h).json()
    run_report(app.state.sessions, key, httpx.MockTransport(lambda r: pytest.fail("replayed")))


def test_running_job_without_claim_timestamp_is_reclaimed(app):
    with app.state.sessions() as db:
        db.add(
            ServiceJob(
                id="lost",
                user_id="student1",
                kind="live_index",
                created_at=1,
                status="running",
                result={},
                params={},
            )
        )
        db.commit()
    expire_running(app.state.sessions, now=3600)
    with app.state.sessions() as db:
        assert db.get(ServiceJob, "lost").status == "failed"


def test_expired_queued_import_cannot_reach_parser(app, monkeypatch):
    from aristotle_backend import import_jobs

    with app.state.sessions() as db:
        db.add(
            ServiceJob(
                id="old",
                user_id="student1",
                kind="import",
                created_at=1,
                status="queued",
                result={},
                params={"source_type": "pdf", "pdf_base64": "fixture"},
            )
        )
        db.commit()
    monkeypatch.setattr(import_jobs, "prepare_import", lambda *a: pytest.fail("expired upload"))
    run_import(app.state.sessions, "old")
    with app.state.sessions() as db:
        job = db.get(ServiceJob, "old")
        assert job.status == "failed" and job.result["error_code"] == "expired"
        assert "pdf_base64" not in job.params


@pytest.mark.parametrize(
    "error,code", [(httpx.ReadTimeout, "timeout"), (httpx.ConnectError, "network_error")]
)
@pytest.mark.parametrize("purpose", ["learning_report", "annotation", "learning_chat", "embedding"])
def test_unknown_generation_outcome_never_repeats_at_transport(app, error, code, purpose):
    calls = []

    def disconnected(request):
        calls.append(1)
        raise error("private")

    with app.state.sessions() as db:
        ctx = ModelContext(db, "student1", httpx.MockTransport(disconnected))
        cfg = ProviderConfig("generation", "https://fixture.invalid", "local", "", retries=1, local=True)
        with pytest.raises(ProviderFailure) as exc:
            request_model(ctx, purpose, cfg, ModelRequest({}, lambda value: value))
        assert exc.value.code == code
        assert calls == [1]
        assert db.scalar(select(ModelCall)).external_calls == 1


def test_known_rate_limit_can_use_reserved_retry(app):
    calls = []

    def limited(request):
        calls.append(1)
        return httpx.Response(429) if len(calls) == 1 else httpx.Response(200, json={"ok": True})

    with app.state.sessions() as db:
        ctx = ModelContext(db, "student1", httpx.MockTransport(limited))
        cfg = ProviderConfig("generation", "https://fixture.invalid", "local", "", retries=1, local=True)
        result, receipt = request_model(ctx, "learning_report", cfg, ModelRequest({}, lambda value: value))
        assert result == {"ok": True} and calls == [1, 1]
        assert receipt["external_calls"] == db.scalar(select(ModelCall)).reserved_requests == 2


def test_expired_report_rejects_result_from_previous_owner(app, client, login, monkeypatch):
    from aristotle_backend import record_reports

    def late(db, row, transport):
        expire_running(app.state.sessions, time.time() + 1000)
        return {"report": "late"}

    monkeypatch.setattr(record_reports, "generate_report", late)
    h = login()
    job = client.post(REPORT, headers=h, json={"request_id": "late"}).json()
    assert client.get(REPORT + "/jobs/" + job["id"], headers=h).json()["error_code"] == "interrupted"
    assert client.get(REPORT, headers=h).json() == {"report": None}


@pytest.mark.parametrize("kind", ["live_index", "import"])
def test_status_read_reclaims_overdue_owned_job_without_worker(client, app, login, kind):
    with app.state.sessions() as db:
        job = ServiceJob(
            id="stopped",
            user_id="student1",
            kind=kind,
            status="queued",
            created_at=1,
            params={"deadline": 1},
            result={},
        )
        db.add(job)
        db.commit()
    url = "/api/v1/jobs/stopped"
    assert client.get(url, headers=login("student2")).status_code == 404
    assert client.get(url, headers=login()).json()["status"] == "failed"


def test_student_job_list_can_reclaim_own_expired_entries(client, app, login):
    with app.state.sessions() as db:
        db.add(
            ServiceJob(
                id="expired",
                user_id="student1",
                kind="import",
                status="queued",
                created_at=1,
                params={"pdf_base64": "discard"},
                result={},
            )
        )
        db.commit()
    assert client.get("/api/v1/jobs", headers=login("student2")).json()["items"] == []
    jobs = client.get("/api/v1/jobs", headers=login()).json()["items"]
    assert jobs[0]["status"] == "failed"
    with app.state.sessions() as db:
        assert db.get(ServiceJob, "expired").params.get("pdf_base64") is None
