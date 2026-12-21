"""Persist server-approved generation models without disclosing credentials to the UI."""

import json

import httpx
import pytest
from aristotle_backend.db import ModelCall, ServiceJob, SystemSetting, User
from aristotle_backend.design_seed import seed_design_flow
from aristotle_backend.model_jobs import create_job, run_job
from aristotle_backend.providers import provider_config
from sqlalchemy import select

URL = "/api/v1/admin/provider-settings"


@pytest.fixture
def choices(app, monkeypatch, tmp_path):
    seed_design_flow(app.state.sessions)
    secret = tmp_path / "fixture"
    secret.write_text("file-only-credential\n")
    monkeypatch.delenv("ARISTOTLE_LLM_API_KEY", raising=False)
    for name, value in {
        "LLM_MODEL": "one",
        "LLM_MODELS": "one, two ,two",
        "LLM_LOCAL": "0",
        "MODEL_RETRIES": "0",
        "MODEL_TIMEOUT": "4.5",
        "LLM_BASE_URL": "https://fixture.invalid/v1",
        "LLM_API_KEY_FILE": str(secret),
        "EMBEDDING_MODEL": "unchanged",
        "INLINE_WORKER": "0",
    }.items():
        monkeypatch.setenv("ARISTOTLE_" + name, value)
    return secret


def test_admin_change_reaches_both_chat_and_generation(choices, app, client, login):
    admin, student = login("admin"), login()
    assert client.patch(URL, headers=student, json={"generation_model": "two"}).status_code == 403
    before = client.get(URL, headers=admin).json()
    assert before["generation"]["models"] == ["one", "two"]
    assert before["generation"]["model"] == "one"
    for data in (
        {"generation_model": "unknown"},
        {"api_key": "forbidden"},
        {"base_url": "http://other.invalid"},
    ):
        assert client.patch(URL, headers=admin, json=data).status_code == 422
    response = client.patch(
        URL, headers=admin, json={"mode": "live", "generation_model": "two", "retries": 0}
    )
    assert response.status_code == 200, response.text
    assert (
        client.patch(URL, headers=admin, json={"timeout_seconds": 7}).json()["generation"]["model"] == "two"
    )
    status = client.get("/api/v1/model-status", headers=student).json()
    assert status["generation"]["configured"] and status["generation"]["model"] == "two"
    assert status["embedding"]["model"] == "unchanged"
    assert client.post("/api/v1/admin/providers/live", headers=admin).json()["model"] == "two"
    assert not any(
        word in response.text for word in ("file-only-credential", str(choices), "fixture.invalid")
    )
    seen = []

    def send(req):
        assert req.headers["Authorization"] == "Bearer file-only-credential"
        data = json.loads(req.content)
        seen.append(data["model"])
        output = {"answer": "举例"} if len(seen) == 1 else {"report": "合成报告"}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(output)}}]})

    app.state.model_transport = httpx.MockTransport(send)
    client.post(
        "/api/v1/learning-assistant", headers=student, json={"message": "举个例子"}
    ).raise_for_status()
    client.post(
        "/api/v1/me/learning-report", headers=student, json={"request_id": "select"}
    ).raise_for_status()
    assert seen == ["two", "two"]
    with app.state.sessions() as db:
        assert list(db.scalars(select(ModelCall.model))) == seen
        assert "file-only-credential" not in str(db.get(SystemSetting, "provider").data)
    reset = client.patch(URL, headers=admin, json={"generation_model": None}).json()
    assert reset["generation"]["model"] == "one"


def test_queue_does_not_silently_change_model(choices, app, client, login):
    admin = login("admin")
    with app.state.sessions() as db:
        job = create_job(db, db.get(User, "student1"), "live_explanation", {"knowledge_id": "stack"})
        key = job.id
    client.patch(URL, headers=admin, json={"generation_model": "two"}).raise_for_status()
    run_job(app.state.sessions, key, httpx.MockTransport(lambda req: pytest.fail("unexpected call")))
    with app.state.sessions() as db:
        assert db.get(ServiceJob, key).result["error_code"] == "settings_changed"


def test_selection_removed_and_key_rotation(choices, app, client, login, monkeypatch):
    admin = login("admin")
    client.patch(URL, headers=admin, json={"generation_model": "two"}).raise_for_status()
    monkeypatch.setenv("ARISTOTLE_LLM_MODELS", "")
    assert not client.get(URL, headers=admin).json()["generation"]["configured"]
    assert not client.get("/api/v1/model-status", headers=admin).json()["generation"]["configured"]
    client.patch(URL, headers=admin, json={"generation_model": None}).raise_for_status()
    choices.unlink()
    assert not provider_config("generation").configured
    monkeypatch.setenv("ARISTOTLE_LLM_API_KEY", "fixture-new")
    assert provider_config("generation").api_key == "fixture-new"


def test_report_does_not_change_provider_between_queue_and_execution(
    choices, client, login, app, monkeypatch
):
    from aristotle_backend import learning_records
    from aristotle_backend.record_reports import run_report

    monkeypatch.setattr(learning_records, "run_report", lambda *a: None)
    queued = client.post("/api/v1/me/learning-report", headers=login(), json={"request_id": "version"})
    job_id = queued.json()["id"]
    client.patch(URL, headers=login("admin"), json={"generation_model": "two"}).raise_for_status()
    run_report(app.state.sessions, job_id, httpx.MockTransport(lambda req: pytest.fail("unexpected call")))
    with app.state.sessions() as db:
        assert db.get(ServiceJob, job_id).result["error_code"] == "settings_changed"


def test_model_only_update_keeps_effective_limits(choices, client, login):
    admin = login("admin")
    before = client.get(URL, headers=admin).json()
    limits = before["active_limits"]
    assert limits["retries"] == 0 and limits["timeout_seconds"] == 4.5
    assert limits.items() <= before["settings"].items()
    updated = client.patch(URL, headers=admin, json={"generation_model": "two"}).json()
    assert updated["active_limits"] == limits
    form = {k: v for k, v in updated["settings"].items() if k != "revision"}
    form["generation_model"] = None
    saved = client.patch(URL, headers=admin, json=form).json()
    assert saved["generation"]["model"] == "one"
    assert saved["active_limits"] == limits
