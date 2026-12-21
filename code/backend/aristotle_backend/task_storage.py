"""Persist the assigned question order and task snapshot in the caller's transaction."""

from random import SystemRandom

from .db import TaskQuestion
from .option_order import freeze_option_orders


def store_task(db, task):
    freeze_option_orders(db, task)
    db.add(task)
    db.flush()
    for position, key in enumerate(task.decision["question_keys"]):
        db.add(TaskQuestion(task_id=task.id, question_key=key, position=position))


def shuffle_task(db, task):
    keys = list(task.decision["question_keys"])
    SystemRandom().shuffle(keys)
    task.decision = {**task.decision, "question_keys": keys}
    db.flush()
    for position, key in enumerate(keys):
        db.get(TaskQuestion, (task.id, key)).position = position
