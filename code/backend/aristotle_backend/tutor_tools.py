"""Request-scoped tutoring capabilities. Only the server selects the learner and point."""

from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import Field

from .curriculum_progress import progress_views, published_points
from .providers import ProviderFailure, fingerprint
from .record_history import statistics, timeline
from .record_model import authorize
from .record_summary import bounded_timeline
from .schemas import Input, Text
from .source_units import SourceScope, SourceUnit
from .tutor_boundary import mask, masked_content
from .tutor_retrieval import Notes, TutorSearch


class NoArguments(Input):
    pass


class MaterialQuery(Input):
    query: Text = Field(max_length=120, description="当前概念的简短问题或检索词，不含个人信息")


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
    retrieval: TutorSearch = field(default_factory=TutorSearch, init=False)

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
                "在本人授权的本点及所属章节笔记中检索，返回匹配片段、出处与检索方式。",
                self.search,
                MaterialQuery,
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
        if not self.point:
            raise ProviderFailure("source_unavailable", "请先指定知识点，再查询笔记。")
        with self.sessions() as db:
            self.check(db)
            safe = mask(query)
            self.masked |= safe != query
            context = Notes(db, self.student, self.point, self.validate)
            hits = self.retrieval.lookup(context, safe)
            self.excerpts.extend(hits)
            items = [{"title": u.title, "location": u.location, "text": u.text} for u in hits]
            clean = masked_content(items)
            self.masked |= items != clean
            return {**self.retrieval.trace[-1], "items": clean}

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
