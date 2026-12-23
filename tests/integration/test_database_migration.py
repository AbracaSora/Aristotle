import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from aristotle_backend import config as settings
from aristotle_backend.app import create_app
from aristotle_backend.config import database_url
from aristotle_backend.db import Base, Graph, Material, create_database_engine, open_database
from aristotle_backend.design_seed import seed_design_flow
from aristotle_backend.import_sqlite import import_snapshot, snapshot_sqlite
from aristotle_backend.migrations import migration_config, schema_head, upgrade_database
from aristotle_backend.seed import seed_demo
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker


def test_unmigrated_database_fails_startup_without_silently_creating_tables(tmp_path):
    url = f"sqlite:///{tmp_path / 'blank.db'}"
    with pytest.raises(RuntimeError, match="not migrated"):
        create_app(url)
    engine = create_database_engine(url)
    with engine.connect() as con:
        assert inspect(con).get_table_names() == []
    engine.dispose()


def test_schema_upgrade_is_repeatable_and_matches_models(test_database_url):
    upgrade_database(test_database_url)
    upgrade_database(test_database_url)
    engine, sessions = open_database(test_database_url)
    try:
        with engine.connect() as con:
            assert set(inspect(con).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
            assert compare_metadata(MigrationContext.configure(con), Base.metadata) == []
        assert seed_demo(sessions)
        assert not seed_demo(sessions)
    finally:
        engine.dispose()


def test_outdated_schema_fails_startup(tmp_path):
    url = f"sqlite:///{tmp_path / 'outdated.db'}"
    upgrade_database(url)
    engine = create_database_engine(url)
    with engine.begin() as con:
        con.execute(text("UPDATE alembic_version SET version_num='old_revision'"))
    engine.dispose()
    with pytest.raises(RuntimeError, match="out of date"):
        create_app(url)


def test_sqlite_import_preserves_all_rows_source_and_next_graph_id(tmp_path, test_database_url):
    source = tmp_path / "source.db"
    url = f"sqlite:///{source}"
    upgrade_database(url)
    old_engine, sessions = open_database(url)
    seed_demo(sessions)
    seed_design_flow(sessions)
    with sessions() as db:
        db.add_all(
            Material(id=f"笔记-{i}", user_id="student1", title="笔记", text=f"原文 {i}", knowledge_id="stack")
            for i in range(501)
        )
        db.commit()
    old_engine.dispose()
    before = source.read_bytes()
    snapshot = snapshot_sqlite(source, tmp_path / "backups")
    upgrade_database(test_database_url)
    counts = import_snapshot(snapshot, test_database_url)
    assert source.read_bytes() == before
    assert len(counts) == len(Base.metadata.tables) and counts["users"] == 4 and counts["materials"] == 501
    engine, destination = open_database(test_database_url)
    try:
        with destination() as db:
            assert db.get(Material, "笔记-500").text == "原文 500"
            last = db.scalar(select(func.max(Graph.sequence)))
            graph = Graph(version="after-import", nodes=[])
            db.add(graph)
            db.commit()
            assert graph.sequence > last
        with pytest.raises(ValueError, match="Target contains"):
            import_snapshot(snapshot, test_database_url)
    finally:
        engine.dispose()


def test_import_schema_failure_rolls_back_every_table(tmp_path, test_database_url):
    source = tmp_path / "broken.db"
    url = f"sqlite:///{source}"
    upgrade_database(url)
    engine, sessions = open_database(url)
    seed_demo(sessions)
    with engine.begin() as con:
        con.exec_driver_sql("ALTER TABLE users ADD COLUMN unexpected TEXT")
    engine.dispose()
    upgrade_database(test_database_url)
    with pytest.raises(ValueError, match="different schema"):
        import_snapshot(source, test_database_url)
    engine, _ = open_database(test_database_url)
    with engine.connect() as con:
        assert all(con.scalar(select(func.count()).select_from(t)) == 0 for t in Base.metadata.sorted_tables)
    engine.dispose()


def test_initial_migration_can_be_reversed_on_disposable_database(tmp_path):
    url = f"sqlite:///{tmp_path / 'reverse.db'}"
    upgrade_database(url)
    engine = create_database_engine(url)
    with engine.begin() as con:
        config = migration_config()
        config.attributes["connection"] = con
        command.downgrade(config, "base")
        assert set(inspect(con).get_table_names()) == {"alembic_version"}
    engine.dispose()


def test_postgresql_schema_sql_is_renderable_offline(tmp_path):
    path = tmp_path / "postgresql.sql"
    with path.open("w") as output:
        config = migration_config()
        config.output_buffer = output
        config.attributes["url"] = "postgresql+psycopg://unused:unused@127.0.0.1/unused"
        command.upgrade(config, "head", sql=True)
    sql = path.read_text()
    assert "CREATE TABLE graphs" in sql
    assert "SERIAL" in sql and "FOREIGN KEY" in sql
    assert schema_head() in sql and sql.count("CREATE TABLE") == len(Base.metadata.tables) + 1
    assert "CREATE EXTENSION IF NOT EXISTS vector" in sql and "vector VECTOR" in sql


def test_postgres_url_uses_psycopg_and_explicit_sqlite_is_preserved():
    assert database_url("postgresql://user:p%40ss@localhost/db").startswith("postgresql+psycopg://")
    assert database_url("sqlite:///:memory:") == "sqlite:///:memory:"


def test_default_is_postgresql_and_env_file_does_not_override_shell(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "PROJECT_ROOT", tmp_path)
    # Exercise dotenv only against this test's temporary project directory.
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    monkeypatch.delenv("ARISTOTLE_DATABASE_URL", raising=False)
    assert database_url().startswith("postgresql+psycopg://")
    (tmp_path / ".env").write_text("ARISTOTLE_DATABASE_URL=postgresql://env-user:local@localhost/file_db\n")
    assert database_url().endswith("/file_db")
    monkeypatch.setenv("ARISTOTLE_DATABASE_URL", "postgresql://shell-user:local@localhost/shell_db")
    assert database_url().endswith("/shell_db")


def test_health_identifies_actual_database(client, app):
    assert client.get("/health").json()["database"] == app.state.engine.dialect.name


def test_old_eleven_table_source_can_be_imported_without_fabricating_new_records(tmp_path, test_database_url):
    path = tmp_path / "legacy.db"
    url = f"sqlite:///{path}"
    upgrade_database(url)
    engine, sessions = open_database(url)
    seed_demo(sessions)
    legacy = {
        "users",
        "login_sessions",
        "graphs",
        "questions",
        "annotations",
        "reviews",
        "tasks",
        "task_questions",
        "attempts",
        "materials",
        "audit",
    }
    with engine.begin() as con:
        for table in reversed(Base.metadata.sorted_tables):
            if table.name not in legacy:
                table.drop(con)
    engine.dispose()
    upgrade_database(test_database_url)
    counts = import_snapshot(path, test_database_url)
    assert counts["users"] == 3 and counts["questions"] == 12
    assert all(counts[name] == 0 for name in set(Base.metadata.tables) - legacy)


def test_foreign_key_constraints_are_enforced(test_database_url):
    upgrade_database(test_database_url)
    engine, sessions = open_database(test_database_url)
    try:
        with sessions() as db:
            db.add(Material(id="orphan", user_id="missing", title="x", text="x", knowledge_id="stack"))
            with pytest.raises(IntegrityError):
                db.commit()
    finally:
        engine.dispose()


def test_curriculum_upgrade_preserves_existing_attempts_and_supports_roundtrip(tmp_path):
    from aristotle_backend.db import Attempt, Task, TaskQuestion

    url = f"sqlite:///{tmp_path / 'pre-curriculum.db'}"
    upgrade_database(url, "0002_semantic_learning")
    engine = create_database_engine(url)
    sessions = sessionmaker(engine)
    seed_demo(sessions)
    with sessions() as db:
        db.add(
            Task(
                id="before",
                user_id="student1",
                mode="diagnostic",
                graph_version="ds-demo-v1",
                decision={},
                evidence_snapshot=[],
                created_at=1,
            )
        )
        db.flush()
        db.add(TaskQuestion(task_id="before", question_key="l1:v1", position=0))
        db.add(
            Attempt(
                id="before-answer",
                user_id="student1",
                task_id="before",
                question_key="l1:v1",
                submission_id="before-submission",
                selected="一对一",
                correct=True,
                created_at=1,
            )
        )
        db.commit()
    upgrade_database(url)
    with sessions() as db:
        a = db.get(Attempt, "before-answer")
        assert a.selected == "一对一" and a.correct and a.created_at == 1
    with engine.begin() as con:
        config = migration_config()
        config.attributes["connection"] = con
        command.downgrade(config, "0002_semantic_learning")
    upgrade_database(url)
    with sessions() as db:
        assert db.get(Attempt, "before-answer").submission_id == "before-submission"
    engine.dispose()


def test_published_chapter_becomes_selectable_on_upgrade_without_republishing(tmp_path):
    from aristotle_backend.db import CurriculumChapter, CurriculumPoint, CurriculumSubject, LearningScope

    url = f"sqlite:///{tmp_path / 'published.db'}"
    upgrade_database(url, "0003_curriculum_tests")
    engine = create_database_engine(url)
    sessions = sessionmaker(engine)
    try:
        base = {"status": "published", "order": 0}
        with sessions.begin() as db:
            db.add(CurriculumSubject(id="ds", data={**base, "name": "数据结构"}))
            db.flush()
            db.add(CurriculumChapter(id="linear", subject_id="ds", data={**base, "name": "线性结构"}))
            db.flush()
            db.add(
                CurriculumPoint(id="stack", chapter_id="linear", data=base, graph_version="v1", updated_at=1)
            )
            db.add(
                LearningScope(
                    id="old-topic", title="旧专题", knowledge_ids=["stack"], published=True, description=""
                )
            )
        upgrade_database(url)
        with sessions() as db:
            chapter = db.get(LearningScope, "chapter-linear")
            assert chapter.published and chapter.title == "数据结构 · 线性结构"
            assert chapter.knowledge_ids == ["stack"]
            assert not db.get(LearningScope, "old-topic").published
    finally:
        engine.dispose()


def test_previous_demo_snapshot_restores_old_round_without_promoting_it(tmp_path, test_database_url):
    from aristotle_backend.db import DiagnosticRound, LearningScope

    path = tmp_path / "old-demo.db"
    url = f"sqlite:///{path}"
    upgrade_database(url, "0003_curriculum_tests")
    original = create_database_engine(url)
    with original.begin() as db:
        db.execute(
            text("INSERT INTO users (id,username,role,password_hash) VALUES ('s','s','student','fixture')")
        )
        db.execute(
            text("""INSERT INTO learning_scopes (id,title,knowledge_ids,published,description)
            VALUES ('stack','旧主题','["linear","stack"]',true,''),
                   ('stack-analysis','旧扩展','["linear","stack","stack_ops"]',true,'')""")
        )
        db.execute(
            text("""INSERT INTO diagnostic_rounds (id,user_id,scope_id,status,blueprint,created_at)
            VALUES ('old','s','stack','completed','[{"knowledge_id":"stack","level":"apply"}]',1)""")
        )
    original.dispose()
    upgrade_database(test_database_url)
    before = path.read_bytes()
    import_snapshot(path, test_database_url)
    assert path.read_bytes() == before
    engine, sessions = open_database(test_database_url)
    try:
        with sessions() as db:
            assert db.get(LearningScope, "demo-stack-operations").knowledge_ids == ["stack_ops"]
            assert not db.get(LearningScope, "stack-analysis").published
            assert db.get(DiagnosticRound, "old").selection is None
            assert "演示章" in db.get(LearningScope, "stack").title
    finally:
        engine.dispose()


def test_login_upgrade_preserves_session_and_refuses_audit_loss(test_database_url):
    from aristotle_backend.db import LoginEvent, LoginSession

    upgrade_database(test_database_url, "0009_point_access")
    engine = create_database_engine(test_database_url)
    sessions = sessionmaker(engine)
    try:
        seed_demo(sessions)
        with sessions.begin() as db:
            db.add(LoginSession(token_hash="prior-session", user_id="student1", expires_at=10))
        upgrade_database(test_database_url)
        with sessions.begin() as db:
            assert db.get(LoginSession, "prior-session").user_id == "student1"
            db.add(LoginEvent(id="example", trace="window", event="failed", at=1))
        with pytest.raises(RuntimeError, match="登录审计数据"), engine.begin() as con:
            config = migration_config()
            config.attributes["connection"] = con
            command.downgrade(config, "0009_point_access")
        with sessions() as db:
            assert db.get(LoginEvent, "example").event == "failed"
            assert db.get(LoginSession, "prior-session").expires_at == 10
    finally:
        engine.dispose()
