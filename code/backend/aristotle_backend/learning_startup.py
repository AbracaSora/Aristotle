"""Prepare the local learning space before starting any API or worker process."""

from fastapi import HTTPException
from sqlalchemy import inspect, select
from sqlalchemy.engine import make_url

from .config import PROJECT_ROOT, database_url, deployment_mode
from .curriculum import preset_questions, published_points
from .curriculum_publication import lock_catalog, persist_catalog
from .db import (
    Base,
    CurriculumChapter,
    CurriculumPoint,
    CurriculumSubject,
    Graph,
    LearningScope,
    PresetSet,
    Question,
    StandardQuestion,
    SystemSetting,
    open_database,
)
from .migrations import upgrade_database
from .practice_bank import course_v1_resources, practice_demo
from .resource_seed import _load_bundle, resource_publication, resource_version, store_demo_bundle


def catalog_exists(db):
    models = (CurriculumSubject, CurriculumChapter, CurriculumPoint, StandardQuestion, PresetSet)
    return any(db.scalar(select(model).limit(1)) is not None for model in models) or (
        db.get(SystemSetting, "curriculum-tags") is not None
    )


def matches_question(row, item):
    if not row or row.dataset != "demo-seed" or row.status != "published":
        return False
    expected = (
        item["id"],
        item["version"],
        item["knowledge_point_id"],
        item["stem"],
        list(item["options"].values()),
        item["options"][item["answer"]],
        item["explanation"],
        item["cognitive_level_candidate"],
    )
    actual = (
        row.question_id,
        row.version,
        row.knowledge_id,
        row.prompt,
        row.options,
        row.answer,
        row.explanation,
        row.level,
    )
    return actual == expected


def matches_resources(db, bundle):
    scopes = {
        f"resource-{subject['subject_code']}-{number}": [p["id"] for p in members]
        for subject, number, members in bundle.chapter_groups()
    }
    active = select(LearningScope.id, LearningScope.knowledge_ids).where(LearningScope.published)
    if dict(db.execute(active).all()) != scopes:
        return False
    items = {f"{q['id']}:v{q['version']}": q for q in bundle.questions}
    rows = db.scalars(select(Question).where(Question.key.in_(items.keys())).with_for_update()).all()
    by_key = {row.key: row for row in rows}
    return all(matches_question(by_key.get(key), item) for key, item in items.items())


def restore_legacy_catalog(db):
    """Only project a previously imported demo. Never seed accounts, questions or scopes."""
    if catalog_exists(db):
        return "Existing curriculum preserved."
    graph = db.scalar(select(Graph).order_by(Graph.sequence.desc()).limit(1))
    if not graph or not graph.version.startswith("resource-demo-"):
        return "No legacy resource demo. Publish a curriculum to populate the map."
    lock_catalog(db)
    if catalog_exists(db):
        return "Existing curriculum preserved."
    bundle = _load_bundle(PROJECT_ROOT / "resource")
    if graph.version != resource_version(bundle) or graph.nodes != bundle.graph["nodes"]:
        return "Legacy graph differs. Skipping catalog recovery."
    if not matches_resources(db, bundle):
        bundle = course_v1_resources(bundle)
        if not matches_resources(db, bundle):
            return "Legacy scopes or questions differ. Skipping catalog recovery."
    body = resource_publication(db, graph.version, bundle)
    persist_catalog(db, body, demo=True)
    return f"Restored local demo catalog: {len(body.subjects)} subjects, {len(body.knowledge_points)} points."


def empty_database(db):
    return not any(
        db.scalar(select(1).select_from(table).limit(1)) for table in Base.metadata.tables.values()
    )


def available_entry(db, point):
    if point.data["prerequisite_ids"]:
        return False
    preset = point.data["preset_set"]
    snapshot = db.get(PresetSet, (preset["id"], preset["version"]))
    if not snapshot or snapshot.knowledge_id != point.id or snapshot.question_keys != preset["question_keys"]:
        return False
    try:
        return bool(preset_questions(db, point))
    except HTTPException as error:
        if error.status_code != 409:
            raise
        return False


def prepare_catalog(db, local, ensure_courses):
    result = "Schema ready. Catalog recovery disabled outside local development."
    if local:
        result = restore_legacy_catalog(db)
    if not ensure_courses:
        return result
    if local and empty_database(db):
        lock_catalog(db)
        if empty_database(db):
            store_demo_bundle(db, practice_demo())
            result = "已初始化本地四科演示课程，请注册学生账号。"
    points = published_points(db)
    if not any(available_entry(db, point) for point in points.values()):
        raise RuntimeError(
            f"{result} 未找到已发布且有可用预设题的起始知识点。"
            "请核对数据库连接、课程发布状态及预设题版本。已有数据不会被自动覆盖。"
        )
    return f"{result} 已验证学习入口，已发布知识点 {len(points)} 个。"


def local_development(url):
    parsed = make_url(url)
    if deployment_mode() != "development":
        return False
    if parsed.get_backend_name() == "sqlite":
        return True
    if any(key in parsed.query for key in ("host", "hostaddr", "service")):
        return False
    return parsed.host in ("localhost", "127.0.0.1", "::1")


def prepare_learning_space(url, *, ensure_courses=False):
    upgrade_database(url)
    engine, sessions = open_database(url)
    try:
        missing = set(Base.metadata.tables) - set(inspect(engine).get_table_names())
        if missing:
            raise RuntimeError(f"Schema is incomplete after migration: {sorted(missing)}")
        with sessions() as db, db.begin():
            return prepare_catalog(db, local_development(url), ensure_courses)
    finally:
        engine.dispose()


if __name__ == "__main__":
    print(prepare_learning_space(database_url(), ensure_courses=True))
