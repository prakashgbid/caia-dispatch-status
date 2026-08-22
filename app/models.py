"""Pydantic models for caia-dispatch-status (CP-16).

Boilerplate CRUD schemas — per policy this class of work is meant to be
routed to qwen-coder-free via LiteLLM/OpenRouter. This sandbox has no
outbound network access (confirmed: proxy returns 403 on any external
host), so the call could not actually be placed. Written directly instead
and flagged in the completion report rather than faking a delegation.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


class TaskStatus(str, Enum):
    in_progress = "in_progress"
    success = "success"
    failed = "failed"


class TaskCreate(BaseModel):
    id: str | None = Field(default=None, description="Client-supplied UUID; server generates one if omitted")
    title: str
    model: str = Field(description="haiku|sonnet|opus|fable or an OpenRouter model id")
    estimated_min: int = Field(gt=0)
    started_at: datetime | None = None


class ProgressUpdate(BaseModel):
    stage: str
    detail: str | None = None
    eta_min: int | None = None


class CompleteRequest(BaseModel):
    status: TaskStatus
    summary: str
    elapsed_min: float | None = None
    tokens_est: int | None = None


class ProgressEntry(BaseModel):
    ts: datetime
    stage: str
    detail: str | None = None
    eta_min: int | None = None


class Task(BaseModel):
    id: str
    title: str
    model: str
    status: TaskStatus = TaskStatus.in_progress
    estimated_min: int
    started_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
    elapsed_min: float | None = None
    tokens_est: int | None = None
    summary: str | None = None
    phases: list[ProgressEntry] = Field(default_factory=list)

    def elapsed_now_min(self) -> float:
        end = self.completed_at or now_utc()
        return round((end - self.started_at).total_seconds() / 60.0, 1)

    def current_stage(self) -> str:
        if self.phases:
            return self.phases[-1].stage
        return "started"

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")
