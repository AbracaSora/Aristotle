"""Derive adaptive practice from committed papers, never from a draft or a model report."""

from collections import defaultdict
from dataclasses import dataclass, field
from itertools import groupby
from operator import attrgetter

from sqlalchemy import select

from .adaptive_selection import LEVELS, POLICY, Evidence, counts, deficits, draw, settings
from .db import Attempt, FinalTest, PracticeSheet, PresetTask, Question, Task
from .prerequisites import threshold


def paper_rows(db, user_id, points):
    decision = Task.decision
    point = decision["knowledge_id"].as_string()
    query = (
        select(
            Attempt.task_id,
            point.label("point"),
            decision["question_keys"].label("keys_frozen"),
            decision["hinted_keys"].label("hinted_keys"),
            Attempt.question_key,
            Attempt.correct,
            Attempt.created_at,
            Question.level,
        )
        .join_from(Attempt, Task, Task.id == Attempt.task_id)
        .join(Question, Question.key == Attempt.question_key)
        .where(
            Attempt.user_id == user_id,
            Task.user_id == user_id,
            point.in_(list(points)),
            decision["preset_set_id"].as_string().is_not(None),
            decision["corrects_attempt_id"].as_string().is_(None),
        )
        .order_by(Attempt.task_id, Attempt.question_key)
        .execution_options(yield_per=256)
    )
    for task_id, items in groupby(db.execute(query), attrgetter("task_id")):
        rows = list(items)
        if {r.question_key for r in rows} == set(rows[0].keys_frozen):
            yield task_id, rows


def ai_rows(db, user_id, points):
    query = select(
        PracticeSheet.knowledge_id,
        PracticeSheet.rules,
        PracticeSheet.questions,
        PracticeSheet.submissions,
        PracticeSheet.created_at,
    ).where(
        PracticeSheet.user_id == user_id,
        PracticeSheet.knowledge_id.in_(list(points)),
        PracticeSheet.status.in_(("ready", "completed", "abandoned")),
    )
    return db.execute(query.execution_options(yield_per=64))


def corrections(db, user_id, points):
    fixed: dict[str, dict[str, float]] = defaultdict(dict)
    query = select(PracticeSheet.rules, PracticeSheet.submissions).where(
        PracticeSheet.user_id == user_id,
        PracticeSheet.knowledge_id.in_(list(points)),
        PracticeSheet.status == "completed",
        PracticeSheet.rules["correction_task_id"].as_string().is_not(None),
    )
    for rules, submissions in db.execute(query):
        if any(item["correct"] for item in submissions):
            fixed[rules["correction_task_id"]][rules["correction_key"]] = max(
                item.get("submitted_at", 0) for item in submissions if item["correct"]
            )
    return fixed


@dataclass
class Progress:
    active: str | None = None
    size: int = 12
    completed: int = 0
    right: int = 0
    submitted: bool = False
    qualified: bool = False
    eligible: bool = False
    attempts: int = 0
    correct: int = 0
    errors: list[str] = field(default_factory=list)
    updated: float = 0
    independent: int = 0
    supplemental: list[str] = field(default_factory=list)
    qualification: list[dict] = field(default_factory=list)

    def add(self, task_id, rows, fixed):
        size = len(rows)
        wrong = {r.question_key for r in rows if not r.correct}
        pending = wrong - fixed.keys()
        hinted = set(rows[0].hinted_keys or [])
        independent = size - len((wrong | hinted) - fixed.keys())
        self.submitted = True
        self.attempts += size
        self.correct += size - len(wrong)
        self.updated = max(self.updated, max(r.created_at for r in rows), max(fixed.values(), default=0))
        self.qualified |= independent >= threshold(size)
        self.remember_qualification(task_id, independent, size)
        self.eligible |= not pending
        if self.active == task_id:
            self.independent = independent
            self.supplemental = [k for k in rows[0].keys_frozen if k in hinted - wrong - fixed.keys()]
            self.completed = size
            self.right = size - len(wrong)
            self.errors = [k for k in rows[0].keys_frozen if k in pending]

    def remember_qualification(self, task_id, independent, size):
        if independent >= threshold(size):
            self.qualification.append(
                {"task_id": task_id, "independent_correct_count": independent, "total": size}
            )

    def status(self):
        if self.completed:
            return "covered"
        return "learning" if self.submitted else "new"

    def apply(self, view, timestamp):
        mastered = view["mastery_status"] == "mastered"
        if not self.active:
            self.size = 6 if mastered else 9 if self.submitted else 12
        view.update(
            policy_version=POLICY,
            preset_total=self.size,
            preset_completed=self.completed,
            required_correct_count=threshold(self.size),
            latest_correct_count=self.right,
            independent_correct_count=self.independent,
            supplemental_question_keys=[] if mastered else self.supplemental,
            qualification_papers=self.qualification,
            completion_rate=self.completed / self.size,
            correction_question_keys=[] if mastered else self.errors,
            attempt_count=self.attempts,
            correct_attempt_count=self.correct,
            accuracy=self.correct / self.attempts if self.attempts else None,
            prerequisite_qualified=view["prerequisite_qualified"] or self.qualified,
            updated_at=max(view["updated_at"], timestamp(self.updated)),
        )
        if not mastered:
            view["mastery_status"] = self.status()
        view["ai_test"]["eligible"] = self.eligible and not mastered


def adaptive_progress(db, user_id, points):
    active = {k: Progress() for k, p in points.items() if p.data.get("final_blueprint")}
    if not active:
        return active
    query = (
        select(Task.id, Task.decision)
        .join_from(PresetTask, Task, PresetTask.task_id == Task.id)
        .where(PresetTask.user_id == user_id, Task.decision["policy_version"].as_string() == POLICY)
    )
    for task_id, decision in db.execute(query):
        key = decision["knowledge_id"]
        if key in active and matches(decision, points[key].data["preset_set"]):
            active[key].active = task_id
            active[key].size = len(decision["question_keys"])
    fixed = corrections(db, user_id, active)
    for task_id, rows in paper_rows(db, user_id, active):
        active[rows[0].point].add(task_id, rows, fixed.get(task_id, {}))
    return active


def matches(decision, preset):
    return (decision["preset_set_id"], decision["preset_set_version"]) == (preset["id"], preset["version"])


def generated_answers(groups, questions, items, timing):
    fallback, scale, seconds = timing
    levels = {q["key"]: q["bloom_level"] for q in questions}
    for item in items:
        level = levels.get(item["question_key"])
        if level in groups:
            weight = scale * (0.5 if item.get("hinted") and item["correct"] else 1.0)
            groups[level].add((item.get("submitted_at", fallback), item["correct"], weight), seconds)


def hint_weight(correct, key, hinted):
    return 0.5 if correct and key in (hinted or []) else 1.0


def generated_items(row):
    correction = bool(row.rules.get("correction_task_id"))
    hinted = [] if correction else row.rules.get("hinted_keys", [])
    items = [{**item, "hinted": item["question_key"] in hinted} for item in row.submissions]
    return items, 0.5 if correction else 1.0


def point_evidence(db, user_id, point_id, policy):
    groups = {d: Evidence() for d in LEVELS}
    seen = set()
    seconds = policy.half_life_days * 86400
    for _, rows in paper_rows(db, user_id, [point_id]):
        at = max(r.created_at for r in rows)
        for row in rows:
            seen.add(row.question_key)
            if row.level in groups:
                weight = hint_weight(row.correct, row.question_key, row.hinted_keys)
                groups[row.level].add((at, row.correct, weight), seconds)
    for row in ai_rows(db, user_id, [point_id]):
        items, scale = generated_items(row)
        generated_answers(groups, row.questions, items, (row.created_at, scale, seconds))
    query = select(FinalTest.questions, FinalTest.result["feedback"], FinalTest.submitted_at).where(
        FinalTest.user_id == user_id, FinalTest.knowledge_id == point_id, FinalTest.status == "submitted"
    )
    for questions, feedback, at in db.execute(query.execution_options(yield_per=64)):
        generated_answers(groups, questions, feedback, (at, 1.0, seconds))
    return groups, seen


def point_portrait(db, user_id, point_id):
    policy = settings()
    groups, _ = point_evidence(db, user_id, point_id, policy)
    gaps = deficits(groups, policy)
    return {
        "knowledge_id": point_id,
        "threshold": policy.threshold,
        "dimensions": [
            {
                "level": d,
                "total": v.total,
                "correct": v.correct,
                "weight": v.weight,
                "accuracy": v.accuracy,
                "weak": gaps[d] > 0,
            }
            for d, v in groups.items()
        ],
    }


def paper_assignment(db, user_id, point):
    policy = settings()
    groups, seen = point_evidence(db, user_id, point.id, policy)
    passed = db.scalar(
        select(FinalTest.id)
        .where(
            FinalTest.user_id == user_id,
            FinalTest.knowledge_id == point.id,
            FinalTest.status == "submitted",
            FinalTest.result["passed"].as_boolean().is_(True),
        )
        .limit(1)
    )
    stage = "review" if passed else "retry" if seen else "first"
    targets = counts(groups, stage, policy)
    keys = point.data["preset_set"]["question_keys"]
    bank = db.execute(
        select(Question.key, Question.level).where(
            Question.key.in_(keys), Question.knowledge_id == point.id, Question.status == "published"
        )
    )
    return {"policy_version": POLICY, "stage": stage, "question_keys": draw(bank, targets, seen)}
