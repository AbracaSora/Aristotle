"""Read only the question versions involved in a publication, with bounded SQL parameters."""

from dataclasses import dataclass

from sqlalchemy import select

from .db import Question, StandardQuestion


def by_key(db, model, keys):
    rows: dict = {}
    for start in range(0, len(keys), 500):
        query = select(model).where(model.key.in_(keys[start : start + 500]))
        rows.update((row.key, row) for row in db.scalars(query))
    return rows


@dataclass
class QuestionRows:
    items: dict
    frozen: dict

    @classmethod
    def load(cls, db, keys):
        return cls(by_key(db, Question, keys), by_key(db, StandardQuestion, keys))
