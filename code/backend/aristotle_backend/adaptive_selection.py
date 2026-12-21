"""Allocate a fixed paper using only evidence from this student and point."""

import os
from dataclasses import dataclass
from math import exp2, floor, fsum, isclose, isfinite
from random import SystemRandom

from .api_access import fail

POLICY = "mastery-v4"
LEVELS = ("remember", "understand", "apply", "analyze")
RNG = SystemRandom()


@dataclass(frozen=True)
class Policy:
    threshold: float = 0.70
    half_life_days: float = 30
    full_weight: float = 6

    def __post_init__(self):
        values = (self.threshold, self.half_life_days, self.full_weight)
        if self.threshold > 1 or not all(isfinite(x) and x > 0 for x in values):
            raise ValueError("组卷配置须为有限正数，薄弱阈值不得超过 1")


def settings():
    return Policy(
        float(os.getenv("ARISTOTLE_WEAK_THRESHOLD", "0.70")),
        float(os.getenv("ARISTOTLE_HALF_LIFE_DAYS", "30")),
        float(os.getenv("ARISTOTLE_FULL_WEIGHT", "6")),
    )


@dataclass
class Evidence:
    """Moving reference time keeps old-only groups stable even after years of inactivity."""

    latest: float | None = None
    total: int = 0
    correct: int = 0
    weight: float = 0
    right: float = 0

    def add(self, answer, half_life):
        at, correct, source = answer
        reference = at if self.latest is None else self.latest
        factor = exp2(-abs(at - reference) / half_life)
        if at > reference:
            self.weight *= factor
            self.right *= factor
        else:
            source *= factor
        self.latest = max(at, reference)
        self.weight += source
        self.right += source * correct
        self.total += 1
        self.correct += int(correct)

    @property
    def accuracy(self):
        return self.right / self.weight if self.weight else None


def deficits(groups, policy):
    def gap(value):
        score = value.accuracy
        if score is None or isclose(score, policy.threshold, rel_tol=1e-15):
            return 0.0
        return max(0.0, policy.threshold - score)

    return {d: gap(v) for d, v in groups.items()}


def allocation(groups, policy):
    gaps = deficits(groups, policy)
    total = fsum(gaps.values())
    if not total:
        return dict.fromkeys(LEVELS, 0.25)
    target = {d: gaps[d] / total for d in LEVELS}
    strength = fsum(target[d] * min(1, groups[d].weight / policy.full_weight) for d in LEVELS)
    return {d: (1 - strength) / 4 + strength * target[d] for d in LEVELS}


def counts(groups, stage, policy):
    if stage == "first":
        return dict.fromkeys(LEVELS, 3)
    extra = {"retry": 5, "review": 2}[stage]
    shares = allocation(groups, policy)
    quotas = {d: extra * shares[d] for d in LEVELS}
    result = {d: 1 + floor(quotas[d]) for d in LEVELS}
    order = list(LEVELS)
    RNG.shuffle(order)

    def priority(d):
        # Cancel floating point noise only in tied remainders, never at the weakness cutoff.
        remainder = round(quotas[d] - floor(quotas[d]), 12)
        score = groups[d].accuracy
        return -remainder, score if score is not None else 1.0

    order.sort(key=priority)
    for d in order[: extra + 4 - sum(result.values())]:
        result[d] += 1
    return result


def draw(bank, targets, seen):
    """Sample without replacement, preferring previously unseen questions within a level."""
    available: dict[str, list[str]] = {d: [] for d in LEVELS}
    for key, level in bank:
        if level in available:
            available[level].append(key)
    result = []
    for level, number in targets.items():
        keys = available[level]
        if len(keys) < number:
            fail(409, f"{level} 维度可用题目不足，本轮需要 {number} 题，请维护者补充题库")
        RNG.shuffle(keys)
        keys.sort(key=seen.__contains__)
        result.extend(keys[:number])
    RNG.shuffle(result)
    return result
