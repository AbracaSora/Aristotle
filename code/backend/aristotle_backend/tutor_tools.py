"""Request-scoped tutoring capabilities. Only the server selects the learner and point."""

from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import Field

from .curriculum_progress import progress_views, published_points
from .providers import ProviderFailure, fingerprint
from .record_history import statistics, timeline
from .record_model import authorize
from .record_summary import bounded_timeline
from .retrieval import keyword_search
from .schemas import Input, Text
from .source_units import SourceScope, SourceUnit
from .tutor_boundary import mask, masked_content


class NoArguments(Input):
    pass


class MaterialQuery(Input):
    query: Text = Field(max_length=120, description="本知识点的检索关键词，尽量简短")


@dataclass(frozen=True)
class ReadTool:
    description: str
    reader: Callable
    arguments: type[Input] = NoArguments

    def schema(self, name):
        return {
            "type": "function",
            "function": {
                "name": name,
                "description": self.description,
                "parameters": self.arguments.model_json_schema(),
            },
        }


@dataclass
class TutorScope:
    sessions: Callable
    student: str
    point: str | None
    cutoff: float
    masked: bool = field(default=False, init=False)
    excerpts: list[SourceUnit] = field(default_factory=list, init=False)

    def available(self, body):
        if not self.point:
            return {}
        tools = {"knowledge_graph": ReadTool("查当前知识点的直接前驱和后继，不含学习成绩。", self.neighbors)}
        if body.include_statistics:
            tools.update(
                learning_statistics=ReadTool(
                    "查本人本点各认知维度的答对数、加权正确率和薄弱项。", self.performance
                ),
                learning_timeline=ReadTool(
                    "查本人本点历次作答的时序、来源、提示和对错，不含题目答案。", self.history
                ),
                learning_progress=ReadTool("查本人本点解锁、先修达标、掌握状态和小测资格。", self.progress),
            )
        if body.include_materials:
            tools["search_materials"] = ReadTool(
                "按关键词查本人授权用于解释的本点和所属章节笔记，返回片段及出处。", self.search, MaterialQuery
            )
        return tools

    def check(self, db):
        authorize(db, self.student)
        points = published_points(db) if self.point else {}
        if self.point and self.point not in points:
            raise ProviderFailure("source_unavailable", "当前知识点已撤下，请刷新后重试。")
        if self.excerpts:
            SourceScope(db, self.student, self.point).require_current(self.excerpts)
        return points

    def validate(self):
        with self.sessions() as db:
            self.check(db)

    def neighbors(self):
        with self.sessions() as db:
            points = self.check(db)
            before = points[self.point].data.get("prerequisite_ids", [])
            return {
                "prerequisites": [points[k].data["name"] for k in before if k in points],
                "successors": sorted(
                    p.data["name"]
                    for p in points.values()
                    if self.point in p.data.get("prerequisite_ids", [])
                ),
            }

    def events(self):
        with self.sessions() as db:
            self.check(db)
            return timeline(db, self.student, self.cutoff, self.point)

    def performance(self):
        return {"statistics": statistics(self.events())}

    def history(self):
        return bounded_timeline(self.events())

    def progress(self):
        with self.sessions() as db:
            self.check(db)
            state = progress_views(db, self.student)[self.point]
            keys = (
                "mastery_status",
                "unlocked",
                "independent_correct_count",
                "preset_completed",
                "preset_total",
            )
            return {
                **{k: state[k] for k in keys if k in state},
                "qualifies_as_predecessor": state["prerequisite_qualified"],
                "quiz_eligible": state["ai_test"]["eligible"],
                "quiz_rule": quiz_rule(state),
            }

    def search(self, query):
        with self.sessions() as db:
            self.check(db)
            sources = SourceScope(db, self.student, self.point).authorized()
            hits = keyword_search([unit for unit in sources.values() if unit.material_id], query, 3)
            self.excerpts.extend(sources[row["id"]] for row in hits)
            items = [{key: row[key] for key in ("title", "location", "text")} for row in hits]
            clean = masked_content(items)
            self.masked |= items != clean
            return {"mode": "keyword", "items": clean}

    def references(self, include_ids=False):
        result = []
        for unit in {x.key: x for x in self.excerpts}.values():
            entry = {"title": mask(unit.title), "location": mask(unit.location)}
            if include_ids:
                entry["reference_id"] = reference_id(unit, self.point)
            result.append(entry)
        return result


def reference_id(unit, point):
    return fingerprint([unit.owner_id, point, unit.key, unit.revision, unit.content_hash])


def load_reference(ctx, point, key):
    current = SourceScope(ctx.db, ctx.user.id, point).authorized()
    for unit in current.values():
        if unit.material_id and reference_id(unit, point) == key:
            return {"title": unit.title, "location": unit.location, "text": unit.text}
    return None


def quiz_rule(state):
    if state["mastery_status"] == "mastered":
        return "本点已经掌握，无需再次参加小测。"
    if not state["unlocked"]:
        return "本点尚未解锁。"
    if state["ai_test"]["eligible"]:
        return "已取得小测资格。"
    if "independent_correct_count" in state:
        return "小测要求同一轮普通练习全部答对或完成错题的变式订正。后继解锁门槛不用于小测。"
    return "旧版练习完成本点全部预设题后可参加小测。后继解锁门槛不用于小测。"
