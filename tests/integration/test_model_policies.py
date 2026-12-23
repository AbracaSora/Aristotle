"""Exercise policy selection at the HTTP boundary without a live provider."""

import json
import time

import httpx
import pytest
from aristotle_backend.db import ModelCall, ServiceJob
from aristotle_backend.providers import GenerationPrompt, ModelContext, generate
from sqlalchemy import select

SETTINGS = "/api/v1/admin/provider-settings"
REPORT = "/api/v1/me/learning-report"


@pytest.fixture
def calls(app, monkeypatch):
    from aristotle_backend.design_seed import seed_design_flow

    seed_design_flow(app.state.sessions)
    for key, value in {
        "LLM_BASE_URL": "https://fixture.invalid/v1",
        "LLM_LOCAL": "1",
        "LLM_API_KEY": "",
        "LLM_API_KEY_FILE": "",
        "LLM_MODEL": "fixture",
        "MODEL_TIMEOUT": "30",
        "MODEL_RETRIES": "0",
        "FINAL_TEST_TIMEOUT": "120",
        "FINAL_TEST_BUDGET": "240",
    }.items():
        monkeypatch.setenv("ARISTOTLE_" + key, value)
    seen = []

    def send(request):
        seen.append(request.extensions["timeout"]["read"])
        reply = {"content": json.dumps({"report": "ok"})}
        return httpx.Response(200, json={"choices": [{"message": reply}]})

    app.state.model_transport = httpx.MockTransport(send)
    return seen


def test_long_report_uses_approved_limits_and_keeps_last_success(app, client, login, calls):
    h = login()
    admin = login("admin")
    client.patch(
        SETTINGS, headers=admin, json={"final_timeout_seconds": 105, "final_budget_seconds": 150}
    ).raise_for_status()
    job = client.post(REPORT, headers=h, json={"request_id": "long"}).json()
    assert calls == [105]
    with app.state.sessions() as db:
        row = db.get(ServiceJob, job["id"])
        assert row.params["deadline"] - row.created_at == pytest.approx(180)
        assert row.params["budget_until"] - row.created_at == pytest.approx(150)
    old = client.get(REPORT, headers=h).json()
    assert old["report"]["report"] == "ok"

    def fail(req):
        raise httpx.ReadTimeout("private")

    app.state.model_transport = httpx.MockTransport(fail)
    retry = client.post(REPORT, headers=h, json={"request_id": "second"}).json()
    assert client.get(REPORT + "/jobs/" + retry["id"], headers=h).json()["error_code"] == "timeout"
    assert client.get(REPORT, headers=h).json() == old


def test_each_purpose_uses_the_limits_shown_to_admin(app, client, login, calls):
    admin = login("admin")
    data = {
        "timeout_seconds": 7,
        "total_budget_seconds": 15,
        "agent_timeout_seconds": 35,
        "agent_budget_seconds": 50,
        "embedding_timeout_seconds": 12,
        "embedding_budget_seconds": 40,
    }
    res = client.patch(SETTINGS, headers=admin, json=data)
    assert res.status_code == 200, res.text
    limits = res.json()["policy_limits"]
    assert client.get(SETTINGS, headers=admin).json()["policy_limits"] == limits
    expected = {
        "interactive": (7, 15),
        "long_generation": (120, 240),
        "agent": (35, 50),
        "embedding": (12, 40),
    }
    assert {k: (v["timeout_seconds"], v["total_budget_seconds"]) for k, v in limits.items()} == expected
    assert res.json()["final_test_limits"]["timeout_seconds"] == 120
    with app.state.sessions() as db:
        ctx = ModelContext(db, "student1", app.state.model_transport)
        for purpose in (
            "final_test_generation",
            "practice_generation",
            "learning_report",
            "learning_chat",
            "practice_hint",
            "final_test_feedback",
            "annotation",
            "explanation",
        ):
            generate(ctx, GenerationPrompt(purpose, "fixture", {}), lambda value: value)
        assert calls == [120, 120, 120, 35, 7, 7, 7, 7]


def test_expired_report_cannot_start_an_external_call(app, client, login, calls, monkeypatch):
    from aristotle_backend import learning_records
    from aristotle_backend.record_reports import run_report

    monkeypatch.setattr(learning_records, "run_report", lambda *args: None)
    job_id = client.post(REPORT, headers=login(), json={"request_id": "queued"}).json()["id"]
    with app.state.sessions() as db:
        row = db.get(ServiceJob, job_id)
        row.params = {**row.params, "budget_until": time.time() - 1}
        db.commit()
    run_report(app.state.sessions, job_id, app.state.model_transport)
    with app.state.sessions() as db:
        assert not calls and db.scalar(select(ModelCall)) is None
        assert db.get(ServiceJob, job_id).result["error_code"] == "timeout"


def test_embedding_uses_vector_budget_and_reset_inherits_global(app, client, login, calls, monkeypatch):
    from aristotle_backend.providers import embed, start_task_budget

    admin = login("admin")
    for name, value in {
        "MODEL": "vec",
        "BASE_URL": "https://vec.invalid/v1",
        "LOCAL": "1",
        "API_KEY": "",
        "API_KEY_FILE": "",
        "DIMENSIONS": "1",
    }.items():
        monkeypatch.setenv("ARISTOTLE_EMBEDDING_" + name, value)
    overrides = {"timeout_seconds": 7, "embedding_timeout_seconds": 42, "embedding_budget_seconds": 60}
    client.patch(SETTINGS, headers=admin, json=overrides).raise_for_status()

    def send(request):
        calls.append(request.extensions["timeout"]["read"])
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [0.5]}]})

    with app.state.sessions() as db:
        start_task_budget(db, time.time() - 10, "embedding")
        embed(ModelContext(db, "student1", httpx.MockTransport(send)), ["demo"])
        assert calls == [42]
    reset = client.patch(
        SETTINGS, headers=admin, json={"embedding_timeout_seconds": None, "embedding_budget_seconds": None}
    )
    assert reset.json()["policy_limits"]["embedding"]["timeout_seconds"] == 7


def test_invalid_limits_and_unknown_purposes_fail_before_spending(app, client, login, calls):
    from aristotle_backend.providers import ProviderFailure

    admin = login("admin")
    for data in (
        {"final_budget_seconds": 100},
        {"agent_budget_seconds": 66},
        {"timeout_seconds": 32},
        {"agent_timeout_seconds": 30, "agent_budget_seconds": 15},
        {"embedding_timeout_seconds": 0},
    ):
        assert client.patch(SETTINGS, headers=admin, json=data).status_code == 422
    with app.state.sessions() as db:
        ctx = ModelContext(db, "student1", app.state.model_transport)
        with pytest.raises(ProviderFailure, match="用途未配置"):
            generate(ctx, GenerationPrompt("unknown", "test", {}), lambda value: value)
        assert not calls and db.scalar(select(ModelCall)) is None
