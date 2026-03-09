from __future__ import annotations
from typing import Literal, Any
from pydantic import BaseModel, Field
import uuid
from app.schemas.common import SCHEMA_VERSION, Warning, SourceRef


class ScheduleTask(BaseModel):
    mpp_task_uid: int
    wbs: str | None = None
    name: str
    start: str | None = None   # YYYY-MM-DD
    finish: str | None = None  # YYYY-MM-DD
    duration_days: int | None = None
    resources: list[str] = Field(default_factory=list)
    predecessors: list[int] = Field(default_factory=list)
    source_ref: SourceRef


class ScheduleResource(BaseModel):
    name: str
    type: Literal["machine", "person", "material", "other"]
    qty: float | None = None
    source_ref: SourceRef


class ScheduleSource(BaseModel):
    file_id: str
    source_type: str
    file_hash: str
    extracted_at: str


class ScheduleData(BaseModel):
    schedule_snapshot_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    source: ScheduleSource
    tasks: list[ScheduleTask] = Field(default_factory=list)
    resources: list[ScheduleResource] = Field(default_factory=list)


class ScheduleAgentOutput(BaseModel):
    schema_version: str = SCHEMA_VERSION
    status: Literal["ok", "needs_confirmation", "needs_user_action", "error"]
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    schedule: ScheduleData | None = None
    actions_required: list[str] = Field(default_factory=list)
    warnings: list[Warning] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
