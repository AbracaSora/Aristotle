"""Project committed evidence onto the published graph for learners and publishers."""

from datetime import datetime, timezone

from sqlalchemy import case, func, select

from .adaptive_history import adaptive_progress
from .db import Attempt, CurriculumChapter, CurriculumPoint, CurriculumSubject, FinalTest, Question, User
from .prerequisites import qualifying_points, threshold

POLICY = "mastery-v3"


def iso(at):
    return datetime.fromtimestamp(at, timezone.utc).isoformat().replace("+00:00", "Z")


def published_points(db):
    subjects = {s.id for s in db.scalars(select(CurriculumSubject)) if s.data["status"] == "published"}
    chapters = {
        c.id
        for c in db.scalars(select(CurriculumChapter))
        if c.data["status"] == "published" and c.subject_id in subjects
    }
    return {
        p.id: p
        for p in db.scalars(select(CurriculumPoint))
        if p.data["status"] == "published" and p.chapter_id in chapters
    }


def attempt_statistics(db, user_id):
    """Return one aggregate per question; never hydrate the learner's entire history."""
    key = Attempt.question_key
    ranked = (
        select(
            key,
            func.count().over(partition_by=key).label("count"),
            func.sum(case((Attempt.correct.is_(True), 1), else_=0)).over(partition_by=key).label("correct"),
            Attempt.created_at.label("updated_at"),
            Attempt.correct.label("latest_correct"),
            func.row_number()
            .over(partition_by=key, order_by=(Attempt.created_at.desc(), Attempt.id.desc()))
            .label("rank"),
        )
        .join(Question, Question.key == key)
        .where(Attempt.user_id == user_id, Question.status == "published")
        .subquery()
    )
    return {row.question_key: row for row in db.execute(select(ranked).where(ranked.c.rank == 1))}


def test_statistics(db, user_id):
    """Read only summary fields, excluding papers, prompts and feedback payloads."""
    grouped: dict[str, dict] = {}
    query = (
        select(
            FinalTest.id,
            FinalTest.knowledge_id,
            FinalTest.status,
            FinalTest.result["passed"].as_boolean().label("passed"),
            func.coalesce(FinalTest.submitted_at, FinalTest.created_at).label("updated_at"),
        )
        .where(FinalTest.user_id == user_id)
        .order_by(FinalTest.version)
    )
    for row in db.execute(query):
        stats = grouped.setdefault(row.knowledge_id, {"latest": None, "passed": None, "updated_at": 0})
        stats["latest"] = row.id
        stats["updated_at"] = max(stats["updated_at"], row.updated_at)
        if row.status == "submitted" and row.passed:
            stats["passed"] = row.id
    return grouped


def mastery_status(completed, total, passed):
    if passed:
        return "mastered"
    if total and completed == total:
        return "covered"
    return "learning" if completed else "new"


def latest_errors(rows, status):
    if status == "mastered":
        return []
    return [row.question_key for row in rows if not row.latest_correct]


def point_progress(point, attempts, tests, earned):
    preset = point.data["preset_set"]
    rows = [attempts[key] for key in preset["question_keys"] if key in attempts]
    total, completed = len(preset["question_keys"]), len(rows)
    current = tests.get(point.id, {})
    count, correct = sum(row.count for row in rows), sum(row.correct for row in rows)
    latest_correct = sum(row.latest_correct for row in rows)
    status = mastery_status(completed, total, current.get("passed"))
    return {
        "knowledge_id": point.id,
        "policy_version": POLICY,
        "preset_set_id": preset["id"],
        "preset_set_version": preset["version"],
        "mastery_status": status,
        "preset_total": total,
        "preset_completed": completed,
        "correction_question_keys": latest_errors(rows, status),
        "latest_correct_count": latest_correct,
        "required_correct_count": threshold(total),
        "prerequisite_qualified": status == "mastered" or point.id in earned,
        "completion_rate": completed / total if total else None,
        "attempt_count": count,
        "correct_attempt_count": correct,
        "accuracy": correct / count if count else None,
        "ai_test": {
            "eligible": False,
            "latest_test_id": current.get("latest"),
            "passed_test_id": current.get("passed"),
        },
        "updated_at": iso(
            max([point.updated_at, current.get("updated_at", 0)] + [row.updated_at for row in rows])
        ),
    }


def apply_unlock(point, values, preserved):
    unmet = [
        key
        for key in point.data["prerequisite_ids"]
        if key not in values or not values[key]["prerequisite_qualified"]
    ]
    if point.id in preserved:
        unmet = []
    value = values[point.id]
    value["unlocked"], value["unmet_prerequisite_ids"] = not unmet, unmet
    if point.data.get("final_blueprint"):
        value["ai_test"]["eligible"] &= not unmet
    else:
        value["ai_test"]["eligible"] = not unmet and value["mastery_status"] == "covered"


def progress_views(db, user_id):
    points = published_points(db)
    if not points:
        return {}
    attempts, tests = attempt_statistics(db, user_id), test_statistics(db, user_id)
    adaptive = adaptive_progress(db, user_id, points)
    groups = {
        p.id: [] if p.id in adaptive else p.data["preset_set"]["question_keys"] for p in points.values()
    }
    earned = qualifying_points(db, user_id, groups)
    values = {p.id: point_progress(p, attempts, tests, earned) for p in points.values()}
    for key, stats in adaptive.items():
        stats.apply(values[key], iso)
    preserved = db.scalar(select(User.preserved_access).where(User.id == user_id)) or []
    for point in points.values():
        apply_unlock(point, values, preserved)
    return values
