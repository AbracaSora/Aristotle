"""Use the same published course or scope taxonomy as the student map."""

from sqlalchemy import select

from .db import CurriculumChapter, CurriculumPoint, CurriculumSubject, LearningScope


def catalog_groups(db):
    subjects = {
        s.id: s.data["name"] for s in db.scalars(select(CurriculumSubject)) if s.data["status"] == "published"
    }
    if not subjects:
        return scope_groups(db)
    chapters = {
        c.id: {"name": c.data["name"], "subject_id": c.subject_id}
        for c in db.scalars(select(CurriculumChapter))
        if c.data["status"] == "published" and c.subject_id in subjects
    }
    points = {}
    for p in db.scalars(select(CurriculumPoint)):
        if p.data["status"] != "published":
            continue
        c = chapters.get(p.chapter_id)
        if c:
            points[p.id] = ((c["subject_id"], subjects[c["subject_id"]]), (p.chapter_id, c["name"]))
    return subjects, chapters, points


def scope_groups(db):
    subjects, chapters, points = {}, {}, {}
    for scope in db.scalars(select(LearningScope).where(LearningScope.published.is_(True))):
        if not scope.knowledge_ids:
            continue
        parts = scope.title.split(" · ")
        subject = parts.pop(0) if len(parts) > 1 else "学习章节"
        chapter = " · ".join(parts)
        subjects[subject] = subject
        chapters[scope.id] = {"name": chapter, "subject_id": subject}
        for key in scope.knowledge_ids:
            points[key] = ((subject, subject), (scope.id, chapter))
    return subjects, chapters, points
