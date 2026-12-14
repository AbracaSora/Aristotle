from uuid import uuid4

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from aristotle_backend.db import (
    Attempt,
    Base,
    CurriculumChapter,
    CurriculumPoint,
    CurriculumSubject,
    LearningPortrait,
    LearningScope,
    Question,
    Task,
    User,
    create_database_engine,
    open_database,
)
from aristotle_backend.migrations import upgrade_database
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker


def answer(app, *, question="l1:v1", correct=False, at=1, user="student1", review=False):
    with app.state.sessions() as db:
        task = Task(
            id=str(uuid4()),
            user_id=user,
            mode="practice",
            graph_version="demo-v1",
            decision={"graph_practice": True, "is_review": review},
            evidence_snapshot=[],
            created_at=at,
        )
        db.add(task)
        db.flush()
        db.add(
            Attempt(
                id=str(uuid4()),
                user_id=user,
                task_id=task.id,
                question_key=question,
                submission_id=str(uuid4()),
                selected="test",
                correct=correct,
                created_at=at,
            )
        )
        db.commit()


def generate(client, headers, request_id=None):
    return client.post(
        "/api/v1/me/learning-portrait", headers=headers, json={"request_id": request_id or str(uuid4())}
    )


def test_empty_portrait_is_read_only_and_generation_requires_valid_answers(client, login, app):
    headers = login()
    assert client.get("/api/v1/me/learning-portrait", headers=headers).json() == {"portrait": None}
    assert generate(client, headers).status_code == 409
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(LearningPortrait)) == 0
    answer(app)
    with app.state.sessions() as db:
        db.get(Question, "l1:v1").status = "retired"
        db.commit()
    assert generate(client, headers).status_code == 409
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Attempt)) == 1


def test_snapshot_counts_all_answers_and_corrections_but_uses_latest_distinct_questions(client, login, app):
    headers = login()
    for i in range(203):
        answer(app, at=i + 1)
    answer(app, correct=True, at=205, review=True)
    answer(app, question="c1:v1", correct=False, at=206)
    result = generate(client, headers)
    assert result.status_code == 200, result.text
    portrait = result.json()["portrait"]
    assert portrait["window"]["attempt_count"] == 205
    assert portrait["window"]["question_count"] == 2
    assert portrait["statistics"]["correct"] == 1
    assert portrait["statistics"]["accuracy"] == 1 / 205
    assert portrait["preferences"] == []
    dimensions = {row["id"]: row for row in portrait["statistics"]["dimensions"]}
    assert dimensions["remember"]["total"] == 204
    assert dimensions["create"]["accuracy"] is None
    assert any(
        row["id"] == "remember" and row["correct"] == row["total"] == 1 for row in portrait["strengths"]
    )
    assert [row["id"] for row in portrait["needs_practice"]] == ["understand"]
    assert all(row["id"] != "create" for row in portrait["needs_practice"])
    answer(app, question="c1:v1", correct=True, at=207, review=True)
    assert client.get("/api/v1/me/learning-portrait", headers=headers).json()["portrait"] == portrait


def test_snapshot_idempotency_and_user_isolation(client, login, app):
    first, other = login(), login("student2")
    answer(app)
    request_id = str(uuid4())
    saved = generate(client, first, request_id).json()
    answer(app, correct=True, at=2)
    assert generate(client, first, request_id).json() == saved
    assert client.get("/api/v1/me/learning-portrait", headers=other).json() == {"portrait": None}
    assert generate(client, other, request_id).status_code == 409
    answer(app, user="student2", correct=True)
    second = generate(client, other, request_id).json()["portrait"]
    assert second["id"] != saved["portrait"]["id"]
    assert second["statistics"]["total"] == 1
    updated = generate(client, first).json()["portrait"]
    assert updated["statistics"]["total"] == 2
    assert client.get("/api/v1/me/learning-portrait", headers=first).json()["portrait"] == updated


def test_request_validation_and_roles(client, login):
    assert client.get("/api/v1/me/learning-portrait").status_code == 401
    assert generate(client, login("editor")).status_code == 403
    for body in ({}, {"request_id": "invalid"}, {"request_id": str(uuid4()), "user_id": "student2"}):
        assert client.post("/api/v1/me/learning-portrait", headers=login(), json=body).status_code == 422


def test_subject_chapter_unclassified_and_question_versions(client, login, app):
    with app.state.sessions() as db:
        db.add(CurriculumSubject(id="ds", data={"name": "数据结构", "status": "published"}))
        db.flush()
        db.add(
            CurriculumChapter(id="chapter", subject_id="ds", data={"name": "线性结构", "status": "published"})
        )
        db.flush()
        db.add(
            CurriculumPoint(
                id="linear",
                chapter_id="chapter",
                graph_version="v1",
                data={"status": "published"},
                updated_at=1,
            )
        )
        original = db.get(Question, "l1:v1")
        db.add(
            Question(
                key="l1:v2",
                question_id="l1",
                version=2,
                knowledge_id="linear",
                prompt="new",
                options=[],
                answer="a",
                explanation="",
                source="",
                status="published",
                level=original.level,
            )
        )
        db.commit()
    answer(app, at=1)
    answer(app, question="l1:v2", correct=True, at=2, review=True)
    answer(app, question="c1:v1", at=3)
    with app.state.sessions() as db:
        db.get(Question, "c1:v1").level = None
        db.commit()
    portrait = generate(client, login()).json()["portrait"]
    assert portrait["window"]["question_count"] == 2
    subject = next(s for s in portrait["statistics"]["subjects"] if s["id"] == "ds")
    assert (subject["total"], subject["correct"], subject["accuracy"]) == (2, 1, 0.5)
    assert any(s["label"] == "未归类" for s in portrait["statistics"]["subjects"])
    assert any(s["label"] == "未标注" for s in portrait["statistics"]["dimensions"])
    assert any(s["id"] == "remember" and s["total"] == 1 for s in portrait["strengths"])


def test_graph_scope_taxonomy_and_relative_findings(client, login, app):
    with app.state.sessions() as db:
        db.add(
            LearningScope(
                id="graph-scope",
                title="数据结构 · 线性结构",
                knowledge_ids=["linear"],
                published=True,
                description="",
            )
        )
        db.add(
            LearningScope(
                id="hidden", title="隐藏 · 未发布", knowledge_ids=["stack"], published=False, description=""
            )
        )
        db.commit()
    answer(app, correct=True)
    answer(app, question="l2:v1", correct=False, at=2)
    portrait = generate(client, login()).json()["portrait"]
    assert portrait["statistics"]["subjects"] == [
        {"id": "数据结构", "label": "数据结构", "total": 2, "correct": 1, "accuracy": 0.5, "subject_id": None}
    ]
    assert portrait["statistics"]["chapters"][0]["label"] == "线性结构"
    assert portrait["strengths"] == []
    assert portrait["needs_practice"][0]["id"] == "remember"
    assert "记忆" in portrait["next_step"]


def test_migration_from_previous_head_preserves_existing_data(tmp_path):
    url = f"sqlite:///{tmp_path / 'old.db'}"
    upgrade_database(url, "0005_personal_papers")
    engine = create_database_engine(url)
    with sessionmaker(engine)() as db:
        db.add(User(id="existing", username="existing", password_hash=uuid4().hex, role="student"))
        db.commit()
    engine.dispose()
    upgrade_database(url)
    upgrade_database(url)
    engine, sessions = open_database(url)
    try:
        with sessions() as db:
            assert db.get(User, "existing").username == "existing"
            assert db.scalar(select(func.count()).select_from(LearningPortrait)) == 0
        with engine.connect() as con:
            assert compare_metadata(MigrationContext.configure(con), Base.metadata) == []
    finally:
        engine.dispose()


def test_generation_order_at_same_clock_and_unseen_suggestion(client, login, app):
    headers = login()
    fixed = app.state.clock()
    app.state.clock = lambda: fixed
    answer(app, correct=True)
    first = generate(client, headers).json()["portrait"]
    second = generate(client, headers).json()["portrait"]
    assert first["id"] != second["id"]
    assert "可以试一道理解题" in second["next_step"]
    assert (
        client.get("/api/v1/me/learning-portrait", headers=headers).json()["portrait"]["id"] == second["id"]
    )


def test_complete_coverage_has_general_next_step(client, login, app):
    with app.state.sessions() as db:
        for i, level in enumerate(("remember", "understand", "apply", "analyze", "evaluate", "create")):
            db.add(
                Question(
                    key=f"level-{i}",
                    question_id=f"level-{i}",
                    version=1,
                    knowledge_id="linear",
                    prompt=level,
                    options=[],
                    answer="a",
                    explanation="",
                    source="",
                    level=level,
                    status="published",
                )
            )
        db.commit()
    for i in range(6):
        answer(app, question=f"level-{i}", correct=True)
    portrait = generate(client, login()).json()["portrait"]
    assert len(portrait["strengths"]) == 6
    assert portrait["needs_practice"] == []
    assert portrait["next_step"] == "可以尝试新的知识点，继续覆盖不同题型。"


def test_unpublished_taxonomy_labels_are_not_exposed(client, login, app):
    with app.state.sessions() as db:
        db.add(CurriculumSubject(id="public", data={"name": "公开科目", "status": "published"}))
        db.add(CurriculumSubject(id="private", data={"name": "私有科目", "status": "draft"}))
        db.flush()
        db.add(
            CurriculumChapter(
                id="private-chapter", subject_id="private", data={"name": "私有章节", "status": "published"}
            )
        )
        db.flush()
        db.add(
            CurriculumPoint(
                id="linear",
                chapter_id="private-chapter",
                graph_version="v1",
                data={"status": "published"},
                updated_at=1,
            )
        )
        db.add(
            CurriculumPoint(
                id="stack",
                chapter_id="private-chapter",
                graph_version="v1",
                data={"status": "draft"},
                updated_at=1,
            )
        )
        db.commit()
    answer(app, correct=True)
    result = generate(client, login())
    assert result.status_code == 200
    assert "私有" not in result.text
    assert any(s["label"] == "未归类" for s in result.json()["portrait"]["statistics"]["subjects"])


def test_empty_and_unsplit_scopes(client, login, app):
    with app.state.sessions() as db:
        db.add(LearningScope(id="empty", title="空章节", knowledge_ids=[], published=True, description=""))
        db.add(
            LearningScope(id="single", title="基础", knowledge_ids=["linear"], published=True, description="")
        )
        db.commit()
    answer(app, correct=True)
    stats = generate(client, login()).json()["portrait"]["statistics"]
    assert stats["subjects"][0]["label"] == "学习章节"
    assert stats["chapters"][0]["label"] == "基础"
