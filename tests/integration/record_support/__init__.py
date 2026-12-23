"""Synthetic record fixtures; no production or user history is copied."""

from uuid import uuid4

from aristotle_backend.db import (
    Attempt,
    CurriculumChapter,
    CurriculumPoint,
    CurriculumSubject,
    FinalTest,
    PracticeSheet,
    Question,
    Task,
    User,
)
from sqlalchemy import select


def question(key):
    return {
        "key": key,
        "stem": "合成题",
        "bloom_level": "apply",
        "options": [{"id": "A", "text": "甲"}],
        "answer": {"option_id": "A"},
        "explanation": "合成解析",
    }


def feedback(key, correct=True):
    return {
        "question_key": key,
        "selected_option_id": "A",
        "correct": correct,
        "answer": {"option_id": "A"},
        "explanation": "合成解析",
    }


def seed_scope(db, uid):
    db.add(CurriculumSubject(id="records-subject", data={"status": "published"}))
    db.flush()
    db.add(
        CurriculumChapter(id="records-chapter", subject_id="records-subject", data={"status": "published"})
    )
    db.flush()
    db.add(
        CurriculumPoint(
            id="stack",
            chapter_id="records-chapter",
            graph_version="test",
            data={"status": "published", "name": "栈"},
            updated_at=1,
        )
    )
    db.flush()


def seed_bank(db, uid):
    for index in range(12):
        key = f"record{index}:v1"
        db.add(
            Question(
                key=key,
                question_id=f"record{index}",
                version=1,
                knowledge_id="stack",
                prompt="合成原题",
                options=["A", "B"],
                answer="A",
                explanation="解析",
                source="测试合成",
                status="published",
                level="apply",
            )
        )
    db.flush()


def seed_tasks(db, uid):
    for rid, count, right, at in (("first", 12, 7, 10), ("review", 6, 0, 50)):
        keys = [f"record{i}:v1" for i in range(count)]
        db.add(
            Task(
                id=rid,
                user_id=uid,
                mode="practice",
                graph_version="test",
                decision={
                    "question_keys": keys,
                    "knowledge_id": "stack",
                    "hinted_keys": keys[:2],
                    "stage": "review" if rid == "review" else "first",
                },
                evidence_snapshot=[],
                created_at=at,
            )
        )
        db.flush()
        seed_answers(db, uid, keys, (rid, right, at))
    db.flush()


def seed_variants(db, uid):
    for index in range(5):
        key = f"v{index}"
        db.add(
            PracticeSheet(
                id=f"variant{index}",
                user_id=uid,
                knowledge_id="stack",
                request_id=f"variant{index}",
                status="completed",
                rules={"correction_task_id": "first", "correction_key": f"record{index + 7}:v1"},
                questions=[question(key)],
                submissions=[{**feedback(key), "submitted_at": 20}],
                generation_context={},
                created_at=15,
            )
        )


def seed_finals(db, uid):
    for version, right in ((1, 7), (2, 8)):
        db.add(
            FinalTest(
                id=f"final{version}",
                user_id=uid,
                knowledge_id="stack",
                version=version,
                request_id=f"final{version}",
                preset_set_id="test",
                preset_set_version=1,
                status="submitted",
                rules={},
                generation_context={},
                questions=[question(f"f{i}") for i in range(8)],
                result={
                    "passed": right == 8,
                    "feedback": [feedback(f"f{i}", i < right) for i in range(8)],
                },
                client_context={},
                created_at=25,
                submitted_at=version * 10 + 20,
            )
        )


def seed_rounds(app):
    with app.state.sessions() as db:
        uid = db.scalar(select(User.id).where(User.username == "student1"))
        for seed in (seed_scope, seed_bank, seed_tasks, seed_variants, seed_finals):
            seed(db, uid)
        db.commit()
        return uid


def seed_answers(db, uid, keys, paper):
    rid, right, at = paper
    for index, key in enumerate(keys):
        db.add(
            Attempt(
                id=uuid4().hex,
                user_id=uid,
                task_id=rid,
                question_key=key,
                submission_id=uuid4().hex,
                selected="A",
                correct=index < right,
                created_at=at,
            )
        )


def seed_partial(app, uid):
    with app.state.sessions() as db:
        db.add(
            PracticeSheet(
                id="partial",
                user_id=uid,
                knowledge_id="stack",
                request_id="partial",
                status="abandoned",
                rules={"hinted_keys": ["p0"]},
                questions=[question(f"p{i}") for i in range(3)],
                submissions=[{**feedback("p0"), "submitted_at": 60}],
                generation_context={},
                created_at=55,
            )
        )
        db.add(
            Task(
                id="draft",
                user_id=uid,
                mode="practice",
                graph_version="test",
                decision={"question_keys": ["record0:v1", "record1:v1"]},
                evidence_snapshot=[],
                created_at=65,
            )
        )
        db.flush()
        seed_draft_answer(db, uid)
        db.commit()


def seed_draft_answer(db, uid):
    db.add(
        Attempt(
            id="draftanswer",
            user_id=uid,
            task_id="draft",
            question_key="record0:v1",
            submission_id="draftanswer",
            selected="A",
            correct=True,
            created_at=65,
        )
    )


def seed_legacy(app):
    from aristotle_backend.db import Attempt, StandardQuestion

    uid = seed_rounds(app)
    with app.state.sessions() as db:
        original = db.scalar(
            select(Attempt).where(Attempt.task_id == "first", Attempt.question_key == "record0:v1")
        )
        db.add(
            StandardQuestion(
                key="record0:v1", data={"options": [{"id": "A", "text": "A"}, {"id": "B", "text": "B"}]}
            )
        )
        task = db.get(Task, "first")
        task.decision = {**task.decision, "option_orders": {"record0:v1": [1, 0]}}
        db.add(
            Task(
                id="legacy-fix",
                user_id=uid,
                mode="practice",
                graph_version="test",
                decision={"corrects_attempt_id": original.id, "question_keys": ["record0:v1"]},
                evidence_snapshot=[],
                created_at=70,
            )
        )
        db.flush()
        db.add(
            Attempt(
                id="legacy-answer",
                user_id=uid,
                task_id="legacy-fix",
                question_key="record0:v1",
                submission_id="legacy-answer",
                selected="A",
                correct=True,
                created_at=70,
            )
        )
        db.commit()
