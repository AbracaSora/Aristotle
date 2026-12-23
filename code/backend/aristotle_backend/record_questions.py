"""Frozen question presentation and source-specific answer identities."""

from .db import StandardQuestion
from .option_order import display_options, submission_options


def task_answer(db, task, attempt, question):
    texts = submission_options(task, question)
    standard = db.get(StandardQuestion, question.key)
    if standard and not task.decision.get("graph_practice"):
        options = standard.data["options"]
    else:
        options = [{"id": chr(65 + i), "text": text} for i, text in enumerate(texts)]
    ids = {text: options[i]["id"] for i, text in enumerate(texts)}
    if standard and not task.decision.get("graph_practice"):
        options = display_options(task, question.key, options)
    return {
        "correct": attempt.correct,
        "selected_option_id": ids.get(attempt.selected),
        "selected_text": attempt.selected,
        "options": options,
        "answer": {"option_id": ids.get(question.answer)},
        "explanation": question.explanation,
    }


def correction_summary(row):
    items = row["questions"]
    ordinary = row["source"] not in ("review", "final_test", "personal_practice")
    originals = items if ordinary else []
    wrong = [q for q in originals if not q["correct"]]
    hinted = [q for q in originals if q["correct"] and q["hinted"]]
    corrected = successful_variants(wrong)
    supplemented = successful_variants(hinted)
    independent = sum(q["correct"] and not q["hinted"] for q in items) + corrected + supplemented
    return {
        "required": len(wrong),
        "corrected": corrected,
        "pending": len(wrong) - corrected,
        "optional_hint_total": len(hinted),
        "hint_supplemented": supplemented,
        "independent_correct": independent,
    }


def attach_legacy(db, user_id, rounds):
    """Old correction tasks retain their original attempt linkage and are not new rounds."""
    from sqlalchemy import select

    from .db import Attempt, Question, Task

    originals = {(r["id"], q["question_key"]): q for r in rounds for q in r["questions"]}
    query = (
        select(Task, Attempt, Question)
        .join(Attempt, Attempt.task_id == Task.id)
        .join(Question, Question.key == Attempt.question_key)
        .where(
            Task.user_id == user_id,
            Attempt.user_id == user_id,
            Task.decision["corrects_attempt_id"].as_string().is_not(None),
        )
    )
    for task, attempt, q in db.execute(query):
        parent = db.get(Attempt, task.decision["corrects_attempt_id"])
        if parent is None or parent.user_id != user_id:
            continue
        target = originals.get(("task:" + parent.task_id, parent.question_key))
        if target is not None:
            target["variants"].append(
                {
                    "question_key": q.key,
                    "knowledge_id": q.knowledge_id,
                    "level": q.level,
                    "prompt": q.prompt,
                    **task_answer(db, task, attempt, q),
                    "submitted_at": attempt.created_at,
                    "hinted": False,
                    "variants": [],
                    "task_id": task.id,
                }
            )


def successful_variants(items):
    return sum(any(v["correct"] for v in q["variants"]) for q in items)
