"""Manual document targets. A chapter is a lookup filter, never a knowledge node."""

from typing import Annotated, TypedDict

from fastapi import HTTPException
from pydantic import Field, model_validator
from sqlalchemy import select

from .db import CurriculumChapter, CurriculumPoint, CurriculumSubject, Graph, LearningScope
from .schemas import Identifier, Input

Target = Annotated[str, Field(pattern=r"^(chapter:[a-zA-Z0-9_-]{1,72}|point:[a-zA-Z0-9_-]{1,64})$")]
RetrievalKey = Identifier | Annotated[str, Field(pattern=r"^chapter:[a-zA-Z0-9_-]{1,72}$")]


class TargetChoice(Input):
    target: Target | None = None
    targets: list[Target] | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def selected(self):
        normalize_targets(self.target, self.targets)
        return self


def normalize_targets(target=None, targets=None):
    if target is not None and targets is not None:
        raise ValueError("不能同时提交 target 和 targets")
    values = targets if targets is not None else [target] if target else []
    if not values:
        raise ValueError("请至少选择一个章节或知识点")
    return sorted(set(values))


def material_targets(material):
    return material.rag_targets or ([material.rag_target] if material.rag_target else [])


def require_targets(db, values):
    points = [require_target(db, value) for value in values]
    return points[0] if len(points) == 1 else ""


class Chapter(TypedDict):
    name: str
    points: list[str]


def course_chapters(db, names) -> dict[str, Chapter]:
    chapters: dict[str, Chapter] = {}
    for chapter, subject in db.execute(select(CurriculumChapter, CurriculumSubject).join(CurriculumSubject)):
        title = f"{subject.data['name']} · {chapter.data['name']}"
        chapters[chapter.id] = {"name": title, "points": []}
    for point in db.scalars(select(CurriculumPoint)):
        if point.id in names:
            chapters[point.chapter_id]["points"].append(point.id)
    return chapters


def catalog(db):
    """Same published hierarchy as the map, including graph-only installations."""
    graph = db.scalar(select(Graph).order_by(Graph.sequence.desc()).limit(1))
    names = {n["id"]: n["name"] for n in graph.nodes} if graph else {}
    if db.scalar(select(CurriculumSubject.id).limit(1)):
        chapters = course_chapters(db, names)
    else:
        chapters = {
            scope.id: {"name": scope.title, "points": [k for k in scope.knowledge_ids if k in names]}
            for scope in db.scalars(select(LearningScope).where(LearningScope.published.is_(True)))
        }
    return names, {k: v for k, v in chapters.items() if v["points"]}


def require_target(db, target):
    names, chapters = catalog(db)
    kind, key = target.split(":", 1)
    if key not in (chapters if kind == "chapter" else names):
        raise HTTPException(422, "请选择当前目录中的章节或知识点")
    return key if kind == "point" else ""


def matching_targets(db, key):
    names, chapters = catalog(db)
    if key is None:
        return [*("point:" + k for k in names), *("chapter:" + k for k in chapters)]
    if key.startswith("chapter:"):
        chapter = chapters.get(key.removeprefix("chapter:"))
        return [key, *("point:" + k for k in chapter["points"])] if chapter else []
    if key not in names:
        return []
    return ["point:" + key, *("chapter:" + k for k, c in chapters.items() if key in c["points"])]
