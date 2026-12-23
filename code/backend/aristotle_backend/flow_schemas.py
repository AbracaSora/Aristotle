from typing import Annotated, Literal

from pydantic import Field

from .material_targets import Target
from .model_policy import INTERACTIVE_TIMEOUT, LONG_MAX, SYNC_BUDGET
from .schemas import Identifier, Input, Level, Text


class ScopeChoice(Input):
    scope_id: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,72}$")]


class DiagnosticInput(Input):
    knowledge_id: Identifier | None = None
    target_level: Literal["remember", "understand", "apply", "analyze"] | None = None


class TaskAction(Input):
    action: Literal["accept", "start", "complete", "skip", "replace"]
    reason: Annotated[str, Field(max_length=1000)] = ""


class ImportInput(Input):
    target: Target | None = None
    targets: list[Target] | None = Field(default=None, min_length=1, max_length=100)
    embedding_allowed: bool = False
    explanation_allowed: bool = False
    practice_allowed: bool = False
    source_type: Literal["text", "pdf_mock"]
    title: Annotated[Text, Field(max_length=80)]
    text: Annotated[str, Field(max_length=20000)] = ""
    scenario: Literal["normal", "scanned", "encrypted", "oversize", "timeout"] = "normal"


class ChunkChoice(Input):
    knowledge_id: Identifier
    status: Literal["confirmed", "rejected", "pending"]


class ModelJobInput(Input):
    scenario: Literal["normal", "timeout", "rate_limited", "invalid_output", "stale_version"] = "normal"
    suggested_level: Level = Level.understand


class ReportInput(Input):
    final_test_id: Identifier | None = None
    practice_sheet_id: Identifier | None = None
    question_key: str
    category: Literal["answer", "explanation", "label"]
    message: Annotated[Text, Field(max_length=1000)]


class ReportResolution(Input):
    action: Literal["retire", "resolve", "dismiss"]
    reason: Annotated[Text, Field(max_length=1000)]


class ProviderSettings(Input):
    mode: Literal["mock", "live", "disabled"] = "mock"
    model_name: Literal["mock-bloom-v1"] = "mock-bloom-v1"
    generation_model: str | None = Field(default=None, min_length=1, max_length=128)
    final_timeout_seconds: int | None = Field(default=None, ge=1, le=LONG_MAX)
    final_budget_seconds: int | None = Field(default=None, ge=1, le=LONG_MAX)
    agent_timeout_seconds: float | None = Field(default=None, ge=1, le=SYNC_BUDGET)
    agent_budget_seconds: int | None = Field(default=None, ge=1, le=SYNC_BUDGET)
    embedding_timeout_seconds: float | None = Field(default=None, ge=1, le=SYNC_BUDGET)
    embedding_budget_seconds: int | None = Field(default=None, ge=1, le=SYNC_BUDGET)
    timeout_seconds: float = Field(
        default=INTERACTIVE_TIMEOUT, ge=1, le=INTERACTIVE_TIMEOUT, allow_inf_nan=False
    )
    retries: int = Field(default=1, ge=0, le=1)
    total_budget_seconds: int = Field(default=SYNC_BUDGET, ge=1, le=SYNC_BUDGET)
    daily_annotation_limit: int = Field(default=200, ge=1, le=200)


class RoleChange(Input):
    role: Literal["student", "maintainer", "admin"]
