from __future__ import annotations
from typing import Literal, Any
from pydantic import BaseModel, Field
import uuid


SCHEMA_VERSION = "v1.3"


class SourceRef(BaseModel):
    source_type: Literal["mpp", "pdf_export", "excel_export"]
    schedule_snapshot_id: str | None = None
    file_id: str | None = None
    mpp_task_uid: int | None = None
    mpp_resource_uid: int | None = None
    mpp_assignment_uid: int | None = None


class Warning(BaseModel):
    code: str
    severity: Literal["info", "warning", "error"]
    message: str
    location: dict[str, Any] | None = None


class Conflict(BaseModel):
    conflict_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    source_a: dict[str, Any]
    source_b: dict[str, Any]
    summary: str
    required_action: str


class QuestionToUser(BaseModel):
    field: str
    question: str


class AgentRequest(BaseModel):
    schema_version: str = SCHEMA_VERSION
    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str
    agent: str
    action: str
    input: dict[str, Any] = Field(default_factory=dict)
    meta: dict[str, Any] = Field(default_factory=dict)
