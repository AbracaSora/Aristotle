"""Public immutable snapshot contract for the student learning record."""

from typing import Literal

from pydantic import BaseModel


class PortraitMetric(BaseModel):
    id: str
    label: str
    total: int
    correct: int
    accuracy: float | None
    subject_id: str | None = None


class PortraitFinding(PortraitMetric):
    kind: Literal["dimensions"]


class PortraitWindow(BaseModel):
    kind: Literal["all_history"]
    started_at: str
    ended_at: str
    attempt_count: int
    question_count: int


class PortraitStatistics(BaseModel):
    total: int
    correct: int
    accuracy: float
    question_count: int
    dimensions: list[PortraitMetric]
    subjects: list[PortraitMetric]
    chapters: list[PortraitMetric]


class PortraitView(BaseModel):
    id: str
    generated_at: str
    window: PortraitWindow
    statistics: PortraitStatistics
    preferences: list[str]
    strengths: list[PortraitFinding]
    needs_practice: list[PortraitFinding]
    next_step: str
    limitations: list[str]


class PortraitResponse(BaseModel):
    portrait: PortraitView | None
