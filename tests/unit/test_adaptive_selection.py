from itertools import product
from types import SimpleNamespace

import pytest
from aristotle_backend.adaptive_history import generated_answers, generated_items
from aristotle_backend.adaptive_selection import (
    LEVELS,
    Evidence,
    Policy,
    allocation,
    counts,
    deficits,
    draw,
)
from fastapi import HTTPException


def groups(scores, weight=6):
    return {
        d: Evidence(weight=weight, right=x * weight) if x is not None else Evidence()
        for d, x in zip(LEVELS, scores, strict=True)
    }


def test_time_decay_source_weight_and_permutation():
    for sequence in ((0, 30), (30, 0)):
        evidence = Evidence()
        for t in sequence:
            evidence.add((t, t == 0, 1), 30)
        assert evidence.accuracy == pytest.approx(1 / 3)
        evidence.add((30, True, 0.5), 30)
        assert evidence.accuracy == 0.5
        assert evidence.total == 3 and evidence.correct == 2


def test_smoothing_and_ties():
    opts = Policy()
    initial = groups([1, 1, 2 / 3, 1], 3)
    assert allocation(initial, opts)["apply"] == pytest.approx(0.625)
    result = counts(initial, "retry", opts)
    assert result["apply"] == 4 and sorted(result.values()) == [1, 2, 2, 4]
    strong = groups([0.95, 0.85, 0.6, 0.4])
    assert list(counts(strong, "retry", opts).values()) == [1, 1, 2, 5]
    assert list(counts(strong, "review", opts).values()) == [1, 1, 1, 3]
    mixed = groups([1, 1, 0.6, 0.4])
    mixed["apply"] = initial["apply"]
    assert allocation(mixed, opts)["analyze"] < allocation(groups([1, 1, 2 / 3, 0.4]), opts)["analyze"]


def test_unseen_threshold_and_balanced_branch():
    opts = Policy()
    evidence = groups([None, 0.70, 0.6999, 0.7001], 10)
    assert [k for k, v in deficits(evidence, opts).items() if v] == ["apply"]
    assert counts(evidence, "retry", opts)["apply"] == 6
    for weight in [0.5, 3, 6, 10]:
        for scores in product([None, 0.4, 0.7, 1], repeat=4):
            pool = groups(scores, weight)
            for stage, n in (("first", 12), ("retry", 9), ("review", 6)):
                values = counts(pool, stage, opts).values()
                assert sum(values) == n and min(values) >= 1
                if all(s is None or s >= 0.7 for s in scores):
                    assert max(values) - min(values) <= 1


def test_config_limits_and_short_bank():
    for params in ({"threshold": 1.1}, {"full_weight": 0}, {"half_life_days": float("nan")}):
        with pytest.raises(ValueError):
            Policy(**params)
    with pytest.raises(HTTPException) as exc:
        draw([("a", "remember")], {"remember": 2}, set())
    assert exc.value.status_code == 409


@pytest.mark.parametrize(
    ("correction", "hinted", "correct", "expected"),
    [
        (False, False, True, 1),
        (False, True, True, 0.5),
        (False, True, False, 1),
        (True, True, True, 0.5),
        (True, False, False, 0.5),
    ],
)
def test_practice_and_correction_never_double_discount(correction, hinted, correct, expected):
    rules = {"hinted_keys": ["q"] if hinted else []}
    if correction:
        rules["correction_task_id"] = "parent"
    row = SimpleNamespace(rules=rules, submissions=[{"question_key": "q", "correct": correct}])
    items, scale = generated_items(row)
    evidence = {"apply": Evidence()}
    generated_answers(evidence, [{"key": "q", "bloom_level": "apply"}], items, (12, scale, 30))
    assert evidence["apply"].weight == pytest.approx(expected)
    assert evidence["apply"].total == 1
