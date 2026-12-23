"""Reconstruct first qualification from immutable submissions without a new student state."""

from collections import defaultdict
from dataclasses import dataclass, field
from itertools import groupby
from math import inf, nextafter
from operator import attrgetter

from sqlalchemy import and_, func, or_, select
from sqlalchemy.sql.functions import coalesce

from .adaptive_selection import POLICY
from .db import Attempt, PresetSet, Task


def submission_time(db, user_id, now):
    """Under the learner lock each transaction gets one ordered timestamp, including a whole sheet."""
    latest = db.scalar(select(func.max(Attempt.created_at)).where(Attempt.user_id == user_id))
    return now if latest is None or now > latest else nextafter(latest, inf)


def threshold(size):
    return (2 * size + 2) // 3


@dataclass(eq=False)
class _QuestionSet:
    point: str
    size: int
    until: float
    latest: dict[str, bool] = field(default_factory=dict)
    correct: int = 0

    def observe(self, key, correct):
        self.correct += int(correct) - int(self.latest.get(key, False))
        self.latest[key] = correct

    def qualified(self):
        return len(self.latest) == self.size and self.correct >= threshold(self.size)


def previous_sets(db, user_id):
    """Only full rounds define historical question sets. A correction is never a one-item set."""
    end = (
        select(Attempt.task_id, func.max(Attempt.created_at).label("last_answer"))
        .where(Attempt.user_id == user_id)
        .group_by(Attempt.task_id)
        .subquery()
    )
    data = Task.decision
    point = data["knowledge_id"].as_string()
    binding = and_(
        PresetSet.id == data["preset_set_id"].as_string(),
        PresetSet.version == data["preset_set_version"].as_integer(),
        PresetSet.knowledge_id == point,
    )
    # Corrections extend the original set's history, without shrinking its denominator.
    keys = coalesce(PresetSet.question_keys, data["question_keys"])
    return db.execute(
        select(point, keys, end.c.last_answer)
        .join_from(Task, end, Task.id == end.c.task_id)
        .outerjoin(PresetSet, binding)
        .where(
            Task.user_id == user_id,
            coalesce(data["policy_version"].as_string(), "") != POLICY,
            or_(data["graph_practice"].as_boolean().is_(True), PresetSet.id.is_not(None)),
        )
    )


def question_index(db, user_id, groups):
    # Never use a later answer on a replacement set to newly qualify against a retired set.
    limits = {(point, frozenset(keys)): inf for point, keys in groups.items() if keys}
    for point, keys, end in previous_sets(db, user_id):
        if point in groups and keys:
            pair = point, frozenset(keys)
            limits[pair] = max(limits.get(pair, end), end)
    index = defaultdict(list)
    for (point, keys), cutoff in limits.items():
        window = _QuestionSet(point, len(keys), cutoff)
        for key in keys:
            index[key].append(window)
    return index


def update_windows(index, answers, earned, at):
    changed = set()
    for answer in answers:
        for window in index.get(answer.question_key, ()):
            if at <= window.until and window.point not in earned:
                window.observe(answer.question_key, answer.correct)
                changed.add(window)
    earned.update(w.point for w in changed if w.qualified())


def qualifying_points(db, user_id, groups):
    """Check only committed boundaries. Do not pool correct answers from different rounds."""
    index = question_index(db, user_id, groups)
    earned: set[str] = set()
    query = (
        select(Attempt.created_at, Attempt.question_key, Attempt.correct)
        .join(Task, Task.id == Attempt.task_id)
        .where(
            Attempt.user_id == user_id, coalesce(Task.decision["policy_version"].as_string(), "") != POLICY
        )
        .order_by(Attempt.created_at, Attempt.id)
        .execution_options(yield_per=512)
    )
    for at, answers in groupby(db.execute(query), attrgetter("created_at")):
        update_windows(index, answers, earned, at)
    return earned
