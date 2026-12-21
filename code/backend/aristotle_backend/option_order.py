"""Freeze a balanced display permutation per practice task, never in the item bank."""

import re
from collections import defaultdict
from random import SystemRandom

from sqlalchemy import select

from .db import Question

# Reordering can change the meaning of references to other options or their positions.
_POSITIONAL = re.compile(
    r"(?:以上|上述|前[两二三四]|下列各项)(?:选项|说法)?(?:都|均|皆|全)|"
    r"选项\s*[A-H]|[A-H]\s*(?:项|选项)|(?:正确答案|答案为|应选|故选)\s*[A-H]|"
    r"[A-H]\s*[、和与及或]\s*[A-H]\s*(?:都|均|皆)?(?:正确|错误|不对)|"
    r"(?:all|none) of the above|(?:option|choice)\s+[A-H]\b",
    re.IGNORECASE,
)


def freeze_option_orders(db, task):
    decision = task.decision
    if not decision.get("graph_practice") and "preset_set_id" not in decision:
        return
    rows = db.scalars(select(Question).where(Question.key.in_(decision["question_keys"])))
    task.decision = {**decision, "option_orders": balanced_orders(rows)}


def balanced_orders(questions):
    groups = defaultdict(list)
    for q in questions:
        if not _POSITIONAL.search("\n".join([q.prompt, *q.options, q.explanation])):
            groups[len(q.options)].append(q)

    rng = SystemRandom()
    orders = {}
    for size, group in groups.items():
        # Sample the remainder uniformly, then hide the sequence of answer slots.
        cycles, remainder = divmod(len(group), size)
        slots = list(range(size)) * cycles + rng.sample(range(size), remainder)
        rng.shuffle(slots)
        for q, slot in zip(group, slots, strict=True):
            correct = q.options.index(q.answer)
            distractors = [i for i in range(size) if i != correct]
            rng.shuffle(distractors)
            distractors.insert(slot, correct)
            orders[q.key] = distractors
    return orders


def display_options(task, key, options):
    order = task.decision.get("option_orders", {}).get(key)
    return [options[i] for i in order] if order else options


def display_questions(task, questions):
    return [{**q, "options": display_options(task, q["key"], q["options"])} for q in questions]


def submission_options(task, question):
    # Graph choices are strings with implicit A-H positions. Presets carry stable IDs.
    if task.decision.get("graph_practice"):
        return display_options(task, question.key, question.options)
    return question.options
