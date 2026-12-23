"""Bind each LangGraph turn to an authenticated question and optional read permissions."""

import re
import time
import unicodedata

from pydantic import Field

from .api_access import fail
from .curriculum import point_or_404
from .model_jobs import ensure_enabled
from .providers import ModelContext, ProviderFailure, start_task_budget
from .record_history import history
from .schemas import Input, Text
from .tutor_agent import Turn, run
from .tutor_boundary import Notice, boundary, finish_reply, masked_content
from .tutor_retrieval import TutorSearch
from .tutor_tools import TutorScope


class Exchange(Input):
    question: Text = Field(max_length=4000)
    response: Text = Field(max_length=8000)


class ChatRequest(Input):
    exchanges: list[Exchange] = Field(default_factory=list, max_length=8)
    message: Text = Field(max_length=4000)
    knowledge_id: str | None = Field(default=None, max_length=100)
    round_id: str | None = Field(default=None, max_length=100)
    question_key: str | None = Field(default=None, max_length=100)
    include_statistics: bool = Field(default=False, strict=True)
    include_reference_ids: bool = Field(default=False, strict=True)
    redact_private: bool = Field(default=False, strict=True)
    include_materials: bool = Field(default=False, strict=True)
    allow_external_query: bool = Field(default=False, strict=True)


class ChatOutput(Input):
    answer: Text = Field(max_length=8000)


class Reference(Input):
    title: str
    location: str
    reference_id: str | None = None


class ChatResult(ChatOutput):
    sources: list[str]
    tool_trace: list[str]
    references: list[Reference]
    notice: Notice | None = None
    retrieval_trace: list[dict[str, str]] | None = None


def plain_text(value):
    return re.sub(r"[\s`*]", "", unicodedata.normalize("NFKC", value)).rstrip("。,!.！")


def decode_reply(data, question):
    output = ChatOutput.model_validate(data).model_dump()
    if question.get("submitted") is not False:
        return output
    # Compare explicit choices only on an open, platform-bound question.
    text = plain_text(output["answer"])
    options = question["options"]
    choices = {plain_text(o["text"]) for o in options} | {o["id"] for o in options}
    match = re.search(r"(?:答案|正确选项|应选|本题选)(?:是|为)?[:]?(?:选项)?([^。,;！？!?]+)", text)
    if text in choices or (match and match[1] in choices):
        raise ProviderFailure("invalid_output", "回复直接给出了选项。交卷前请换个角度询问解题思路。")
    return output


def knowledge_context(db, key):
    point = point_or_404(db, key)
    return {k: point.data.get(k) for k in ("name", "description")}


def context(ctx, body):
    content = {"message": body.message}
    if body.exchanges:
        content["exchanges"] = [turn.model_dump() for turn in body.exchanges]
    if body.knowledge_id:
        content["knowledge"] = knowledge_context(ctx.db, body.knowledge_id)
    if body.round_id or body.question_key:
        content["question"] = submitted_question(ctx, body)
    if (body.include_statistics or body.include_materials) and not body.knowledge_id:
        fail(422, "答疑查询需指定当前知识点")
    return content


def chat(ctx, body):
    started = time.time()
    raw = context(ctx, body)
    previous = body.exchanges[-1].question if body.exchanges else ""
    warning = boundary(body.message, body.redact_private, previous)
    if warning:
        return {
            "answer": warning.message,
            "notice": warning,
            "sources": [],
            "tool_trace": [],
            "references": [],
        }
    content = masked_content(raw)
    ensure_enabled(ctx.db)
    start_task_budget(ctx.db, started, "learning_chat")
    app = ctx.request.app.state
    scope = TutorScope(app.sessions, ctx.user.id, body.knowledge_id, app.clock())
    transport = getattr(app, "model_transport", None)
    scope.retrieval = TutorSearch(
        body.allow_external_query,
        getattr(app, "embedding_transport", transport),
        ctx.db.info["model_deadline"],
    )
    turn = Turn(
        ModelContext(ctx.db, ctx.user.id, transport),
        scope.available(body),
        scope.validate,
        lambda data: decode_reply(data, content.get("question", {})),
    )
    ctx.db.rollback()
    reply = finish_reply(run(turn, content), scope, raw != content)
    sources = set(content) - {"message"}
    sources.update(name.removeprefix("learning_") for name in reply["tool_trace"])
    return {
        **reply,
        "sources": sorted(sources),
        "references": scope.references(body.include_reference_ids),
        "retrieval_trace": scope.retrieval.trace or None,
    }


def submitted_question(ctx, body):
    rounds = history(ctx.db, ctx.user.id, body.knowledge_id)
    row = next((r for r in rounds if r["id"] == body.round_id), None)
    if row is None:
        return open_question(ctx, body)
    question = next((q for q in row["questions"] if q["question_key"] == body.question_key), None)
    if question is None:
        return open_question(ctx, body)
    return {k: v for k, v in question.items() if k != "variants"}


def open_question(ctx, body):
    from .db import PracticeSheet, Task
    from .hint_routes import available_question, owned_target

    kind, _, key = (body.round_id or "").partition(":")
    model = {"task": Task, "practice": PracticeSheet}.get(kind)
    if not model or not key or not body.question_key:
        fail(404, "本题不可用于对话")
    row = owned_target(ctx, (model, key, body.question_key))
    point = row.decision.get("knowledge_id") if kind == "task" else row.knowledge_id
    if body.knowledge_id and body.knowledge_id != point:
        fail(404, "本题不属于当前知识点")
    if kind == "practice" and row.rules.get("correction_task_id"):
        fail(404, "未提交变式不可用于对话")
    item = available_question(ctx, row, body.question_key)
    return {"submitted": False, "stem": item["stem"], "options": item["options"]}
