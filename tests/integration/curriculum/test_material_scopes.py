"""Synthetic personal material authorization and multi-target contracts."""

import json
from types import SimpleNamespace

import httpx
import pytest
from aristotle_backend.db import Material, ServiceJob, SourceEmbedding, User
from aristotle_backend.material_practice import practice_context, validate_context
from aristotle_backend.model_jobs import run_job
from aristotle_backend.providers import ProviderFailure
from sqlalchemy import func, select

API = "/api/v1/"


def upload(client, headers, **extra):
    body = dict(source_type="text", title="自编笔记", text="root 个人讲义", targets=["point:root"])
    response = client.post(API + "material-imports/selected", headers=headers, json={**body, **extra})
    assert response.status_code == 202, response.text
    result = client.post(API + "jobs/" + response.json()["id"] + "/run", headers=headers).json()
    assert result["status"] == "succeeded", result
    return result["result"]["material_id"]


def consent(client, h, mid, purpose, allowed=True):
    result = client.patch(
        API + f"materials/{mid}/external-consent", headers=h, json={"purpose": purpose, "allowed": allowed}
    )
    assert result.status_code == 200, result.text


def test_multi_target_union_replacement_and_empty(curriculum, app, client, login):
    h = login()
    mid = upload(client, h, targets=["chapter:chapter-a", "point:root", "point:child", "point:root"])
    rows = client.get(API + "materials", headers=h).json()["items"]
    row = next(r for r in rows if r["id"] == mid)
    assert len(row["targets"]) == 3 and len(row["chunks"]) == 1
    for key in ("root", "child", "empty", "chapter:chapter-b"):
        hits = client.get(API + "retrieval/sources", headers=h, params={"knowledge_id": key}).json()["items"]
        assert len([r for r in hits if r["material_id"] == mid]) == 1
    consent(client, h, mid, "practice")
    path = API + f"materials/{mid}/target"
    assert client.patch(path, headers=login("student2"), json={"targets": ["point:root"]}).status_code == 404
    assert client.patch(
        path, headers=h, json={"targets": ["point:child", "point:root", "chapter:chapter-a"]}
    ).is_success
    with app.state.sessions() as db:
        assert db.get(Material, mid).practice_allowed
    assert client.patch(path, headers=h, json={"targets": ["point:root"]}).is_success
    with app.state.sessions() as db:
        assert not db.get(Material, mid).practice_allowed
    for body in ({"targets": []}, {"target": "point:root", "targets": ["point:root"]}, {}):
        assert client.patch(path, headers=h, json=body).status_code == 422
    base = dict(source_type="text", title="笔记", text="root")
    for extra in ({}, {"targets": []}, {"targets": ["point:missing"]}):
        assert (
            client.post(API + "material-imports/selected", headers=h, json={**base, **extra}).status_code
            == 422
        )


def test_practice_ephemeral_portrait_permissions_and_version(curriculum, app, client, login):
    h = login()
    mid = upload(client, h)
    with app.state.sessions() as db:
        user = db.scalar(select(User).where(User.username == "student1"))
        row = SimpleNamespace(user_id=user.id, knowledge_id="root", rules={})
        assert not practice_context(db, row)["material_sources"]
    consent(client, h, mid, "embedding")
    consent(client, h, mid, "explanation")
    with app.state.sessions() as db:
        assert not practice_context(db, row)["material_sources"]
    consent(client, h, mid, "practice")
    with app.state.sessions() as db:
        context = practice_context(db, row)
        assert context["portrait"]["knowledge_id"] == "root"
        assert len(context["material_sources"]) == 1
        validate_context(db, row, context, lock=False)
        other = db.scalar(select(User).where(User.username == "student2"))
        foreign = SimpleNamespace(user_id=other.id, knowledge_id="root", rules={})
        assert not practice_context(db, foreign)["material_sources"]
        row.rules = {"correction_task_id": "ordinary-task"}
        assert practice_context(db, row) == {}
        row.rules = {}
    consent(client, h, mid, "practice", False)
    consent(client, h, mid, "practice", True)
    with app.state.sessions() as db:
        with pytest.raises(ProviderFailure, match="资料授权"):
            validate_context(db, row, context)


@pytest.fixture
def embeddings(monkeypatch):
    for key, value in {
        "BASE_URL": "https://fixture.invalid/v1",
        "MODEL": "fixture",
        "API_KEY": "synthetic",
        "DIMENSIONS": "3",
    }.items():
        monkeypatch.setenv("ARISTOTLE_EMBEDDING_" + key, value)
    monkeypatch.setenv("ARISTOTLE_MODEL_DAILY_LIMIT", "200")
    monkeypatch.setenv("ARISTOTLE_MODEL_RETRIES", "0")
    calls = []

    def reply(request):
        body = json.loads(request.content)
        calls.append(body["input"])
        return httpx.Response(
            200,
            json={"data": [dict(index=i, embedding=[1.0, 0.0, 0.0]) for i, _ in enumerate(body["input"])]},
        )

    return calls, reply


def queued(app, mid):
    with app.state.sessions() as db:
        return db.scalar(
            select(ServiceJob.id)
            .where(ServiceJob.kind == "live_index", ServiceJob.params["material_id"].as_string() == mid)
            .order_by(ServiceJob.created_at.desc())
        )


def test_index_job_links_only_to_owners_material(curriculum, client, login, embeddings):
    h = login()
    mid = upload(client, h, embedding_allowed=True)
    jobs = client.get(API + "jobs", headers=h).json()["items"]
    index = next(job for job in jobs if job["kind"] == "live_index")
    assert index["material_id"] == mid
    assert "params" not in index
    path = API + "jobs/" + index["id"]
    assert client.get(path, headers=h).json()["material_id"] == mid
    assert client.get(path, headers=login("student2")).status_code == 404


def test_single_document_automatic_batches_over_200(curriculum, app, client, login, embeddings):
    h = login()
    upload(client, h, text="root NEVER SEND THIS OTHER FILE", embedding_allowed=True)
    mid = upload(
        client, h, text="\n\n".join("root section " + str(i) for i in range(205)), embedding_allowed=True
    )
    assert not embeddings[0]
    from aristotle_backend.source_units import SourceScope
    from sqlalchemy import event

    statements = []

    def capture(_conn, _cursor, statement, _params, _context, _many):
        statements.append(statement)

    event.listen(app.state.engine, "before_cursor_execute", capture)
    try:
        with app.state.sessions() as db:
            material = db.get(Material, mid)
            statements.clear()
            scope = SourceScope(db, material.user_id, None, purpose="embedding", material_id=mid)
            units = scope.authorized()
            assert len(units) == 205
            assert {u.material_id for u in units.values()} == {mid}
            assert len(statements) <= 8, len(statements)
    finally:
        event.remove(app.state.engine, "before_cursor_execute", capture)
    job = queued(app, mid)
    assert job
    result = run_job(app.state.sessions, job, httpx.MockTransport(embeddings[1]))
    assert result["status"] == "succeeded", result
    assert len(embeddings[0]) == 26
    assert all("OTHER FILE" not in text for batch in embeddings[0] for text in batch)
    with app.state.sessions() as db:
        assert (
            db.scalar(
                select(func.count()).select_from(SourceEmbedding).where(SourceEmbedding.material_id == mid)
            )
            == 205
        )
    from aristotle_backend.retrieval import index_document

    with app.state.sessions() as db:
        material = db.get(Material, mid)
        assert index_document(db, material.user_id, mid, httpx.MockTransport(embeddings[1]))["reused"] == 205
    assert len(embeddings[0]) == 26
    with app.state.sessions() as db:
        revision = db.get(Material, mid).processing_revision
        count = db.scalar(select(func.count()).select_from(ServiceJob))
    consent(client, h, mid, "embedding")
    with app.state.sessions() as db:
        assert db.get(Material, mid).processing_revision == revision
        assert db.scalar(select(func.count()).select_from(ServiceJob)) == count
    for purpose in ("practice", "explanation"):
        consent(client, h, mid, purpose)
        consent(client, h, mid, purpose, False)
        with app.state.sessions() as db:
            assert db.get(Material, mid).embedding_allowed
            assert (
                db.scalar(
                    select(func.count())
                    .select_from(SourceEmbedding)
                    .where(SourceEmbedding.material_id == mid)
                )
                == 205
            )


def test_late_consent_revoke_while_indexing(curriculum, app, client, login, embeddings):
    h = login()
    mid = upload(client, h, text="\n\n".join("root part " + str(i) for i in range(20)))
    assert not queued(app, mid) and not embeddings[0]
    consent(client, h, mid, "embedding")
    job = queued(app, mid)

    def revoke(request):
        consent(client, h, mid, "embedding", False)
        return embeddings[1](request)

    run_job(app.state.sessions, job, httpx.MockTransport(revoke))
    assert len(embeddings[0]) == 1
    with app.state.sessions() as db:
        assert not db.scalar(select(SourceEmbedding.id).where(SourceEmbedding.material_id == mid))
    consent(client, h, mid, "embedding")
    result = run_job(app.state.sessions, queued(app, mid), httpx.MockTransport(embeddings[1]))
    assert result["status"] == "succeeded", result
    assert len(embeddings[0]) == 4


def test_selected_pdf_targets_and_generic_job_isolation(curriculum, app, client, login):
    from pathlib import Path

    h = login()
    data = Path("code/frontend/tests/e2e/fixtures/linear-notes.pdf").read_bytes()
    url = API + "material-imports/pdf/selected"
    assert client.post(url, headers=h, files={"file": ("notes.pdf", data)}).status_code == 422
    result = client.post(
        url, headers=h, data={"targets": ["point:root", "point:child"]}, files={"file": ("notes.pdf", data)}
    )
    assert result.status_code == 202, result.text
    imported = client.post(API + "jobs/" + result.json()["id"] + "/run", headers=h).json()
    assert imported["status"] == "succeeded", imported
    with app.state.sessions() as db:
        user = db.scalar(select(User).where(User.username == "student1"))
        for kind in ("learning_report", "final_generation_failure"):
            db.add(
                ServiceJob(
                    id="blocked-" + kind,
                    user_id=user.id,
                    kind=kind,
                    status="failed",
                    params={},
                    result={"retryable": True},
                    created_at=1.0,
                )
            )
        db.commit()
    for kind in ("learning_report", "final_generation_failure"):
        for action in ("run", "retry"):
            response = client.post(API + "jobs/blocked-" + kind + "/" + action, headers=h)
            assert response.status_code == 409, response.text
    with app.state.sessions() as db:
        assert db.get(ServiceJob, "blocked-learning_report").result == {"retryable": True}


def test_question_history_is_owned_linked_and_revocable(curriculum, client, login, monkeypatch):
    monkeypatch.setenv("ARISTOTLE_INLINE_WORKER", "0")
    monkeypatch.setenv("ARISTOTLE_LLM_BASE_URL", "https://fixture.invalid/v1")
    monkeypatch.setenv("ARISTOTLE_LLM_API_KEY", "synthetic")
    monkeypatch.setenv("ARISTOTLE_LLM_MODEL", "fixture")
    h = login()
    mid = upload(client, h, explanation_allowed=True)
    sources = client.get(API + "retrieval/sources?knowledge_id=root", headers=h).json()["items"]
    key = next(s["id"] for s in sources if s["material_id"] == mid)
    body = dict(knowledge_id="root", query="第一问", source_keys=[key], allow_external=True)
    url = API + "explanations"
    first = client.post(url, headers=h, json=body)
    assert first.status_code == 202, first.text
    previous = first.json()["id"]
    jobs = API + "jobs"
    path = jobs + "/" + previous
    assert client.get(path, headers=login("student2")).status_code == 404
    assert client.get(path, headers=h).json()["query"] == "第一问"
    imported = next(j for j in client.get(jobs, headers=h).json()["items"] if j["kind"] == "import")
    body.update(query="第二问", previous_job_id=imported["id"])
    assert client.post(url, headers=h, json=body).status_code == 409
    body["previous_job_id"] = previous
    second = client.post(url, headers=h, json=body)
    assert second.status_code == 202, second.text
    row = next(j for j in client.get(jobs, headers=h).json()["items"] if j["id"] == second.json()["id"])
    assert row["query"] == "第二问" and row["previous_job_id"] == previous
    assert "params" not in row
    source = next(s for s in sources if s["id"] == key)
    assert row["selected_sources"] == [{"title": source["title"], "location": source["location"]}]
    consent(client, h, mid, "explanation", False)
    assert client.get(path, headers=h).json()["selected_sources"] == []
    assert client.get(path, headers=h).json()["query"] is None
    assert client.post(url, headers=h, json=body).status_code == 409
