"""Publication checks, evaluated against the old catalog inside the publishing transaction."""

from sqlalchemy import select

from .curriculum_progress import progress_views, published_points
from .db import Attempt, PresetTask, User


def added_prerequisites(previous, point):
    return (
        point
        and point.status == "published"
        and (set(point.prerequisite_ids) - set(previous.data["prerequisite_ids"]))
    )


def preserve_access(db, incoming):
    added = {
        key
        for key, previous in published_points(db).items()
        if added_prerequisites(previous, incoming.get(key))
    }
    if not added:
        return
    # Lock learners before points, in the same order as create/submit. Only a graph
    # change adding prerequisites needs an old-graph snapshot, never a normal read.
    query = select(User).where(User.role == "student").order_by(User.id).with_for_update()
    for user in db.scalars(query.execution_options(yield_per=64, populate_existing=True)):
        old = progress_views(db, user.id)
        keep = {key for key in added if old[key]["unlocked"]}
        if keep:
            user.preserved_access = sorted(keep.union(user.preserved_access or []))


def check_open_practice(db, current):
    if not current.data.get("final_blueprint"):
        return
    preset = current.data["preset_set"]
    submitted = select(Attempt.id).where(Attempt.task_id == PresetTask.task_id).exists()
    pending = select(PresetTask.task_id).where(
        PresetTask.preset_set_id == preset["id"],
        PresetTask.preset_set_version == preset["version"],
        ~submitted,
    )
    if db.scalar(pending.limit(1)):
        raise ValueError("当前知识点仍有未提交的普通练习，保留原卷，暂不能更换题库版本")


def readiness(db):
    """Inspect actual publication policy and bank support without changing or padding content."""
    from collections import Counter

    from .adaptive_selection import LEVELS
    from .db import Question

    points = published_points(db)
    levels = dict(
        db.execute(select(Question.key, Question.level).where(Question.status == "published")).all()
    )
    items = []
    for point in points.values():
        blueprint = point.data.get("final_blueprint")
        keys = point.data["preset_set"]["question_keys"]
        counts = Counter(levels.get(key) for key in keys)
        minimum = min(counts[level] for level in LEVELS)
        items.append(
            {
                "knowledge_id": point.id,
                "blueprint": blueprint,
                "counts": {level: counts[level] for level in LEVELS},
                "first_ready": bool(blueprint) and minimum >= 3,
                "all_allocations_ready": bool(blueprint) and minimum >= 6,
            }
        )
    return {
        "total": len(items),
        "ready_count": sum(item["first_ready"] for item in items),
        "legacy_count": sum(not item["blueprint"] for item in items),
        "items": items,
    }
