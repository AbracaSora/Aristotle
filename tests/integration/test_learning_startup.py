import pytest
from aristotle_backend.config import PROJECT_ROOT
from aristotle_backend.curriculum import subjects_view
from aristotle_backend.db import (
    Graph,
    LearningScope,
    Question,
    StandardQuestion,
    User,
    open_database,
)
from aristotle_backend.learning_startup import prepare_learning_space
from aristotle_backend.practice_bank import course_v1_resources
from aristotle_backend.resource_seed import _load_bundle, resource_version, store_resources
from sqlalchemy import func, select


@pytest.fixture
def local_dev(monkeypatch):
    monkeypatch.setenv("ARISTOTLE_ENV", "development")


def test_first_start_creates_schema_without_accounts_or_courses(local_dev, test_database_url, monkeypatch):
    assert "No legacy" in prepare_learning_space(test_database_url)
    engine, sessions = open_database(test_database_url)
    try:
        with sessions() as db:
            assert subjects_view(db) == []
            assert db.scalar(select(User)) is None
        monkeypatch.setenv("ARISTOTLE_ENV", "test")
        assert "disabled" in prepare_learning_space(test_database_url)
    finally:
        engine.dispose()


def legacy_rows(db, *, original=False):
    bundle = _load_bundle(PROJECT_ROOT / "resource")
    if original:
        bundle = course_v1_resources(bundle)
    db.add(Graph(version=resource_version(bundle), nodes=bundle.graph["nodes"]))
    store_resources(db, bundle)
    for subject, chapter, members in bundle.chapter_groups():
        db.add(
            LearningScope(
                id=f"resource-{subject['subject_code']}-{chapter}",
                title="原章节",
                description="原说明",
                published=True,
                knowledge_ids=[p["id"] for p in members],
            )
        )


@pytest.mark.parametrize("original, expected", [(True, 650), (False, 2030)])
def test_legacy_demo_recovers_once_without_replacing_scopes(local_dev, test_database_url, original, expected):
    prepare_learning_space(test_database_url)
    engine, sessions = open_database(test_database_url)
    try:
        with sessions.begin() as db:
            legacy_rows(db, original=original)
        assert "Restored" in prepare_learning_space(test_database_url)
        assert "preserved" in prepare_learning_space(test_database_url)
        with sessions() as db:
            subjects = subjects_view(db)
            assert len(subjects) == 4
            chapters = [chapter for subject in subjects for chapter in subject["chapters"]]
            assert len(chapters) == 24
            assert sum(len(chapter["knowledge_points"]) for chapter in chapters) == 203
            assert db.scalar(select(func.count()).select_from(StandardQuestion)) == expected
            assert set(db.scalars(select(LearningScope.description))) == {"原说明"}
            assert db.scalar(select(func.count()).select_from(Question)) == expected
    finally:
        engine.dispose()


def test_question_changes_block_legacy_recovery(local_dev, test_database_url):
    prepare_learning_space(test_database_url)
    engine, sessions = open_database(test_database_url)
    try:
        with sessions.begin() as db:
            legacy_rows(db)
            db.scalars(select(Question)).first().status = "retired"
        assert "questions differ" in prepare_learning_space(test_database_url)
        with sessions() as db:
            assert subjects_view(db) == []
            assert db.scalar(select(StandardQuestion)) is None
    finally:
        engine.dispose()


def test_incomplete_schema_cannot_be_reported_ready(local_dev, tmp_path):
    url = f"sqlite:///{tmp_path / 'incomplete.db'}"
    prepare_learning_space(url)
    engine, _ = open_database(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("DROP TABLE standard_questions")
        with pytest.raises(RuntimeError, match="standard_questions"):
            prepare_learning_space(url)
    finally:
        engine.dispose()


def test_launcher_bootstraps_practice_and_keeps_registration(local_dev, test_database_url):
    from uuid import uuid4

    from aristotle_backend.app import create_app
    from fastapi.testclient import TestClient

    assert "初始化" in prepare_learning_space(test_database_url, ensure_courses=True)
    app = create_app(test_database_url)
    with TestClient(app) as client:
        with app.state.sessions() as db:
            assert db.scalar(select(User)) is None
        signup = client.post("/api/v1/auth/register", json={"username": "learner", "password": uuid4().hex})
        assert signup.status_code == 201
        headers = {"Authorization": "Bearer " + signup.json()["access_token"]}
        subjects = client.get("/api/v1/subjects", headers=headers).json()
        assert len(subjects) == 4
        assert sum(len(subject["chapters"]) for subject in subjects) == 24
        rows = client.get("/api/v1/progress", headers=headers).json()
        assert len(rows) == 203
        point = next(row for row in rows if row["knowledge_id"] == "DS-basics")
        assert point["unlocked"]
        body = {"knowledge_id": point["knowledge_id"], "mode": "practice"}
        task = client.post("/api/v1/tasks", json=body, headers=headers).json()
        assert task["next_question_key"] and task["questions"]
        assert task.get("policy_version") == "mastery-v4"
        assert task["stage"] == "first"
        assert len(set(task["question_keys"])) == 12
        assert all("answer" not in item for item in task["questions"])
        assert "preserved" in prepare_learning_space(test_database_url, ensure_courses=True)
        resumed = client.post("/api/v1/tasks", json=body, headers=headers).json()
        assert resumed["id"] == task["id"]


def test_launcher_requires_open_questions_and_preserves_retirement(local_dev, test_database_url):
    from aristotle_backend.db import CurriculumSubject
    from sqlalchemy import update

    prepare_learning_space(test_database_url, ensure_courses=True)
    engine, sessions = open_database(test_database_url)
    try:
        with sessions.begin() as db:
            db.execute(update(Question).values(status="retired"))
        with pytest.raises(RuntimeError, match="起始知识点"):
            prepare_learning_space(test_database_url, ensure_courses=True)
        with sessions.begin() as db:
            assert set(db.scalars(select(Question.status))) == {"retired"}
            for row in db.scalars(select(CurriculumSubject)):
                row.data = {**row.data, "status": "retired"}
        with pytest.raises(RuntimeError, match="课程发布状态"):
            prepare_learning_space(test_database_url, ensure_courses=True)
        with sessions() as db:
            assert subjects_view(db) == []
    finally:
        engine.dispose()


def test_launcher_never_seeds_in_other_environments(test_database_url, monkeypatch):
    from aristotle_backend.learning_startup import local_development

    monkeypatch.setenv("ARISTOTLE_ENV", "development")
    assert not local_development("postgresql://remote.example/course")
    assert not local_development("postgresql://localhost/course?host=remote.example")
    monkeypatch.setenv("ARISTOTLE_ENV", "production")
    assert not local_development("postgresql://localhost/course")
    monkeypatch.setenv("ARISTOTLE_ENV", "test")
    with pytest.raises(RuntimeError, match="disabled"):
        prepare_learning_space(test_database_url, ensure_courses=True)
    engine, sessions = open_database(test_database_url)
    try:
        with sessions() as db:
            assert db.scalar(select(Graph)) is None
    finally:
        engine.dispose()


def test_empty_start_rolls_back_if_no_entry_passes(local_dev, test_database_url, monkeypatch):
    from aristotle_backend import learning_startup

    monkeypatch.setattr(learning_startup, "available_entry", lambda db, point: False)
    with pytest.raises(RuntimeError, match="起始知识点"):
        prepare_learning_space(test_database_url, ensure_courses=True)
    engine, sessions = open_database(test_database_url)
    try:
        with sessions() as db:
            assert learning_startup.empty_database(db)
    finally:
        engine.dispose()
