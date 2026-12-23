"""Reconstruct submitted rounds and their corrections from immutable answer sources."""

from collections import defaultdict

from sqlalchemy import select

from .adaptive_selection import Evidence, deficits, settings
from .db import Attempt, CurriculumPoint, FinalTest, PracticeSheet, Question, Task, TaskQuestion
from .record_questions import attach_legacy, correction_summary, task_answer


def entry(question, item, timing, hinted=False):
    key, point, level, prompt = question
    selected = item.get("selected_option_id")
    options = item.get("options", [])
    text = next((o["text"] for o in options if o["id"] == selected), None)
    return {
        "question_key": key,
        "knowledge_id": point,
        "level": level,
        "prompt": prompt,
        "correct": item["correct"],
        "selected_option_id": item.get("selected_option_id"),
        "answer": item.get("answer"),
        "options": item.get("options", []),
        "selected_text": item.get("selected_text") or text,
        "explanation": item.get("explanation", ""),
        "submitted_at": item.get("submitted_at", timing),
        "hinted": hinted,
        "variants": [],
    }


def round_view(key, point, source, items):
    return {
        "id": key,
        "knowledge_id": point,
        "source": source,
        "submitted_at": max(i["submitted_at"] for i in items),
        "total": len(items),
        "correct": sum(i["correct"] for i in items),
        "questions": items,
    }


def task_rounds(db, user_id):
    query = (
        select(Task, Attempt, Question)
        .join(Attempt, Attempt.task_id == Task.id)
        .join(Question, Question.key == Attempt.question_key)
        .where(Task.user_id == user_id, Attempt.user_id == user_id)
        .order_by(Task.id, Attempt.created_at, Attempt.id)
    )
    groups = defaultdict(list)
    tasks = {}
    for task, attempt, q in db.execute(query):
        tasks[task.id] = task
        item = task_answer(db, task, attempt, q)
        question = (q.key, q.knowledge_id, q.level, q.prompt)
        groups[task.id].append(
            entry(question, item, attempt.created_at, q.key in task.decision.get("hinted_keys", []))
        )
    rounds = []
    for key, items in groups.items():
        task = tasks[key]
        frozen = task.decision.get("question_keys")
        if frozen is None:
            frozen = list(db.scalars(select(TaskQuestion.question_key).where(TaskQuestion.task_id == key)))
        if task.decision.get("corrects_attempt_id"):
            continue
        if frozen and set(frozen) != {i["question_key"] for i in items}:
            continue
        order = {key: i for i, key in enumerate(frozen or [])}
        items.sort(key=lambda item: order.get(item["question_key"], 0))
        source = task.decision.get("stage", task.mode)
        rounds.append(round_view("task:" + key, items[0]["knowledge_id"], source, items))
    return rounds


def generated_items(row, submissions, at):
    questions = {q["key"]: q for q in row.questions}
    items = []
    for item in submissions:
        q = questions.get(item["question_key"])
        if q is None:
            continue
        question = (q["key"], row.knowledge_id, q["bloom_level"], q["stem"])
        items.append(
            entry(
                question, {**item, "options": q["options"]}, at, q["key"] in row.rules.get("hinted_keys", [])
            )
        )
    return items


def add_sheets(db, user_id, rounds):
    originals = {(r["id"], q["question_key"]): q for r in rounds for q in r["questions"]}
    query = select(PracticeSheet).where(
        PracticeSheet.user_id == user_id, PracticeSheet.status.in_(("ready", "completed", "abandoned"))
    )
    for row in db.scalars(query.order_by(PracticeSheet.created_at, PracticeSheet.id)):
        items = generated_items(row, row.submissions, row.created_at)
        if not items:
            continue
        parent = row.rules.get("correction_task_id")
        if parent:
            target = originals.get(("task:" + parent, row.rules.get("correction_key")))
            if target is not None:
                target["variants"].extend({**i, "practice_id": row.id} for i in items)
        else:
            rounds.append(round_view("practice:" + row.id, row.knowledge_id, "personal_practice", items))


def add_final_rounds(db, user_id, rounds):
    for row in db.scalars(
        select(FinalTest).where(FinalTest.user_id == user_id, FinalTest.status == "submitted")
    ):
        items = generated_items(row, (row.result or {}).get("feedback", []), row.submitted_at)
        if items:
            result = round_view("final:" + row.id, row.knowledge_id, "final_test", items)
            result["passed"] = (row.result or {}).get("passed", False)
            rounds.append(result)


def history(db, user_id, knowledge_id=None):
    rounds = task_rounds(db, user_id)
    add_sheets(db, user_id, rounds)
    attach_legacy(db, user_id, rounds)
    add_final_rounds(db, user_id, rounds)
    names = {
        k: name
        for k, name in db.execute(select(CurriculumPoint.id, CurriculumPoint.data["name"].as_string()))
    }
    for row in rounds:
        row["knowledge_name"] = names.get(row["knowledge_id"]) or row["knowledge_id"]
        row["corrections"] = correction_summary(row)
    return sorted(
        (r for r in rounds if knowledge_id is None or r["knowledge_id"] == knowledge_id),
        key=lambda r: (r["submitted_at"], r["id"]),
    )


def attempt_count(rounds):
    return sum(r["total"] + sum(len(q["variants"]) for q in r["questions"]) for r in rounds)


def timeline(db, user_id, cutoff, knowledge_id=None):
    """Every submitted answer is retained; no latest-answer or recent-N truncation."""
    rounds = history(db, user_id, knowledge_id)
    points = {p.id: p.data for p in db.scalars(select(CurriculumPoint))}
    events = []
    for row in rounds:
        for q in row["questions"]:
            for item in [q, *q["variants"]]:
                events.append(
                    {
                        "round_id": row["id"],
                        "source": "variant" if item is not q else row["source"],
                        **{
                            k: item[k] for k in ("knowledge_id", "level", "correct", "hinted", "submitted_at")
                        },
                        "knowledge_name": points.get(item["knowledge_id"], {}).get(
                            "name", item["knowledge_id"]
                        ),
                        "scope": {
                            key: points.get(item["knowledge_id"], {}).get(key)
                            for key in ("subject_id", "chapter_id")
                        },
                    }
                )
    return sorted(
        (e for e in events if e["submitted_at"] <= cutoff), key=lambda e: (e["submitted_at"], e["round_id"])
    )


def statistics(events):
    policy = settings()
    groups: dict[tuple[str, str], Evidence] = defaultdict(Evidence)
    for item in events:
        value = groups[(item["knowledge_id"], item["level"])]
        assisted = item["hinted"] and item["correct"]
        weight = 0.5 if item["source"] == "variant" or assisted else 1.0
        value.add((item["submitted_at"], item["correct"], weight), policy.half_life_days * 86400)
    gaps = deficits(groups, policy)
    return [
        {
            "knowledge_id": key[0],
            "level": key[1],
            "total": value.total,
            "correct": value.correct,
            "weight": value.weight,
            "accuracy": value.accuracy,
            "weak": gaps[key] > 0,
        }
        for key, value in sorted(groups.items(), key=str)
    ]


def scope_totals(events):
    totals: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: {"total": 0, "correct": 0})
    for event in events:
        for kind, key in event["scope"].items():
            if key:
                group = totals[kind, key]
                group["total"] += 1
                group["correct"] += event["correct"]
    return [{kind: key, **value} for (kind, key), value in sorted(totals.items())]
