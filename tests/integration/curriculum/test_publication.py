"""Publication validation, revision history and public API contracts."""

import copy
import json
from pathlib import Path

import pytest
from aristotle_backend.curriculum import publish_curriculum
from aristotle_backend.curriculum_schemas import CurriculumPublication
from aristotle_backend.db import Attempt, Question
from sqlalchemy import func, select

from .helpers import finish, new_test, state, submit_sheet, task


@pytest.mark.parametrize(
    "change",
    ["cycle", "dangling", "chapter", "unknown_tag", "unreviewed", "answer", "duplicate", "preset_change"],
)
def test_publication_rejects_invalid_content(curriculum, client, login, app, change):
    data = copy.deepcopy(curriculum)
    if change == "cycle":
        data["knowledge_points"][0]["prerequisite_ids"] = ["child"]
    elif change == "dangling":
        data["knowledge_points"][0]["prerequisite_ids"] = ["missing"]
    elif change == "chapter":
        data["knowledge_points"][0]["subject_id"] = "operating-systems"
    elif change == "unknown_tag":
        data["knowledge_points"][0]["tag_ids"] = ["invented"]
    elif change == "unreviewed":
        data["questions"][0]["review_status"] = "pending_review"
    elif change == "answer":
        data["questions"][0]["answer"] = {"option_id": "Z"}
    elif change == "duplicate":
        data["questions"][0]["options"][1]["text"] = data["questions"][0]["options"][0]["text"]
    else:
        data["knowledge_points"][0]["preset_set"]["question_keys"].pop()
    response = client.post("/api/v1/admin/curriculum", headers=login("editor"), json=data)
    assert response.status_code == 422, response.text
    assert state(client, login())["total_count"] == 5


def test_new_preset_version_resets_pass_evidence_preserves_history(curriculum, provider, client, login, app):
    h = login()
    finish(client, h)
    first = new_test(client, h).json()["test_id"]
    submit_sheet(client, h, first)
    assert state(client, h)["status"] == "mastered"
    # Same questions, new set version: completion evidence is retained, pass belongs to old snapshot.
    data = copy.deepcopy(curriculum)
    data["knowledge_points"][0]["preset_set"]["version"] = 2
    response = client.post("/api/v1/admin/curriculum", headers=login("editor"), json=data)
    assert response.status_code == 200, response.text
    assert state(client, h)["status"] == "completed" and state(client, h)["passed_test_id"] is None
    assert client.get(f"/api/v1/ai-tests/{first}", headers=h).json()["result"]["passed"]
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Attempt)) == 5
    assert new_test(client, h).json()["version"] == 2


def test_question_revision_recalculates_denominator_and_keeps_old_task(curriculum, client, login, app):
    h = login()
    old_task = finish(client, h)
    data = copy.deepcopy(curriculum)
    q = copy.deepcopy(data["questions"][0])
    q["key"], q["version"], q["stem"] = "fixture-root-0:v2", 2, "修订后的题干"
    with app.state.sessions() as db:
        old = db.get(Question, "fixture-root-0:v1")
        db.add(
            Question(
                key=q["key"],
                question_id=old.question_id,
                version=2,
                knowledge_id=old.knowledge_id,
                prompt=q["stem"],
                options=old.options,
                answer=old.answer,
                explanation=old.explanation,
                source=old.source,
                status="published",
                level=old.level,
                dataset=old.dataset,
            )
        )
        db.commit()
    data["questions"].append(q)
    data["knowledge_points"][0]["preset_set"]["version"] = 2
    data["knowledge_points"][0]["preset_set"]["question_keys"][0] = q["key"]
    r = client.post("/api/v1/admin/curriculum", headers=login("editor"), json=data)
    assert r.status_code == 200, r.text
    assert state(client, h)["completed_count"] == 4 and not state(client, h)["ai_test_eligible"]
    restored_old = client.get(f"/api/v1/tasks/{old_task['id']}", headers=h).json()
    assert restored_old["questions"][0]["key"] == "fixture-root-0:v1" and len(restored_old["attempts"]) == 5
    new_task = task(client, h)
    assert new_task["id"] != old_task["id"] and new_task["questions"][0]["key"] == q["key"]
    assert len(new_task["questions"]) == 5


def test_cannot_replace_preset_under_an_active_test(curriculum, provider, client, login):
    h = login()
    finish(client, h)
    tid = new_test(client, h).json()["test_id"]
    changed = copy.deepcopy(curriculum)
    changed["knowledge_points"][0]["preset_set"]["version"] = 2
    response = client.post("/api/v1/admin/curriculum", headers=login("editor"), json=changed)
    assert response.status_code == 422
    assert client.get(f"/api/v1/ai-tests/{tid}", headers=h).json()["status"] == "ready"
    assert submit_sheet(client, h, tid)[0].json()["knowledge_status"] == "mastered"


def test_openapi_exposes_new_contract_and_public_question_has_no_answer(client):
    schema = client.get("/openapi.json").json()
    exported = Path(__file__).resolve().parents[3] / "docs/software/openapi.json"
    assert schema == json.loads(exported.read_text())
    required = [
        "/api/v1/subjects",
        "/api/v1/progress",
        "/api/v1/knowledge-points/{knowledge_id}/questions",
        "/api/v1/knowledge-points/{knowledge_id}/progress",
        "/api/v1/knowledge-points/{knowledge_id}/ai-tests",
        "/api/v1/ai-tests/{test_id}",
        "/api/v1/ai-tests/{test_id}/submit",
    ]
    assert all(p in schema["paths"] for p in required)
    public = schema["components"]["schemas"]["QuestionPublic"]["properties"]
    assert "answer" not in public and "explanation" not in public
    assert (
        schema["paths"]["/api/v1/subjects"]["get"]["responses"]["200"]["content"]["application/json"][
            "schema"
        ]["type"]
        == "array"
    )


@pytest.mark.parametrize(
    "change",
    [
        "duplicate_ids",
        "missing_subject",
        "chapter_subject",
        "subject_retired",
        "chapter_retired",
        "unknown_preset_question",
        "question_metadata",
    ],
)
def test_publication_rejects_additional_inconsistent_references(curriculum, app, change):
    data = copy.deepcopy(curriculum)
    if change == "duplicate_ids":
        data["chapters"].append(copy.deepcopy(data["chapters"][0]))
    elif change == "missing_subject":
        data["subjects"].pop()
    elif change == "chapter_subject":
        data["chapters"][0]["subject_id"] = "unknown"
    elif change == "subject_retired":
        data["subjects"][0]["status"] = "retired"
    elif change == "chapter_retired":
        data["chapters"][0]["status"] = "retired"
    elif change == "unknown_preset_question":
        data["knowledge_points"][0]["preset_set"]["question_keys"].append("missing:v1")
    else:
        data["questions"][0]["stem"] = "不能覆盖已发布题目版本"
    with app.state.sessions() as db:
        with pytest.raises(ValueError):
            publish_curriculum(db, CurriculumPublication.model_validate(data))
        db.rollback()
    # Failed publication cannot replace the live immutable configuration.
    with app.state.sessions() as db:
        from aristotle_backend.db import CurriculumPoint

        assert (
            db.get(CurriculumPoint, "root").data["preset_set"]["question_keys"]
            == curriculum["knowledge_points"][0]["preset_set"]["question_keys"]
        )


def test_publication_retires_removed_point_without_deleting_history(curriculum, app):
    from aristotle_backend.curriculum import published_points
    from aristotle_backend.db import CurriculumPoint

    data = copy.deepcopy(curriculum)
    data["knowledge_points"] = [point for point in data["knowledge_points"] if point["id"] != "empty-child"]
    data["questions"] = [
        question for question in data["questions"] if question["knowledge_id"] != "empty-child"
    ]
    data["graph_version"] = "fixture-with-retirement"
    with app.state.sessions() as db:
        publish_curriculum(db, CurriculumPublication.model_validate(data))
        db.commit()
        assert db.get(CurriculumPoint, "empty-child").data["status"] == "retired"
        assert "empty-child" not in published_points(db)
        assert "root" in published_points(db)
        assert db.get(Question, "fixture-empty-child-0:v1") is not None


@pytest.mark.parametrize(
    ("field", "timestamp"),
    [("created_at", "0001-01-01T00:00:00+01:00"), ("updated_at", "9999-12-31T23:59:59-01:00")],
)
def test_publication_rejects_unrepresentable_utc_dates(curriculum, client, login, field, timestamp):
    from fastapi.testclient import TestClient

    payload = copy.deepcopy(curriculum)
    payload["questions"][0][field] = timestamp
    editor = login("editor")
    with TestClient(client.app, raise_server_exceptions=False) as http:
        result = http.post("/api/v1/admin/curriculum", headers=editor, json=payload)
    assert result.status_code == 422
    assert client.post("/api/v1/admin/curriculum", headers=editor, json=curriculum).status_code == 200


def test_republishing_chapter_updates_scope_and_keeps_previous_answers(curriculum, client, login, app):
    from aristotle_backend.curriculum import publish_curriculum
    from aristotle_backend.curriculum_schemas import CurriculumPublication

    headers = login()
    scope = next(
        s
        for s in client.get("/api/v1/scopes", headers=headers).json()["items"]
        if s["id"] == "chapter-chapter-a"
    )
    assert set(scope["knowledge_ids"]) == {
        p["id"] for p in curriculum["knowledge_points"] if p["chapter_id"] == "chapter-a"
    }
    client.patch("/api/v1/learning-scope", headers=headers, json={"scope_id": scope["id"]}).raise_for_status()
    started = client.post("/api/v1/diagnostics", headers=headers, json={}).json()
    segment = next(s for s in started["segments"] if s["knowledge_id"] == "root")
    path = "/api/v1/tasks/" + segment["task_id"]
    task = client.post(path + "/actions", headers=headers, json={"action": "accept"}).json()["task"]
    q = task["questions"][0]
    client.post(
        path + "/attempts",
        headers=headers,
        json={"question_key": q["key"], "selected": q["options"][0], "submission_id": "chapter-membership"},
    ).raise_for_status()
    for point in curriculum["knowledge_points"]:
        if point["id"] == "other":
            point["chapter_id"] = "chapter-b"
            point["subject_id"] = curriculum["chapters"][1]["subject_id"]
    with app.state.sessions() as db:
        publish_curriculum(db, CurriculumPublication.model_validate(curriculum))
        db.commit()
    context = client.get("/api/v1/learning-context", headers=headers).json()
    assert "other" not in context["selected_scope"]["knowledge_ids"]
    assert context["diagnostic"] is None
    old = client.get("/api/v1/diagnostics/" + started["id"], headers=headers).json()
    assert old["status"] == "superseded"
    assert client.get(path, headers=headers).json()["attempts"][0]["question_key"] == q["key"]
    assert client.post("/api/v1/diagnostics", headers=headers, json={}).status_code == 201
