from __future__ import annotations
from typing import Literal, Any
from pydantic import BaseModel, Field
import uuid
from app.schemas.common import SCHEMA_VERSION, Warning


class OrchestratorState(BaseModel):
    phase: Literal["ingest", "outline", "schedule", "drafting", "verify", "export"]
    tp_outline_locked: bool = False
    schedule_locked: bool = False
    outline_version: int = 0
    schedule_snapshot_id: str | None = None


class UIAction(BaseModel):
    type: Literal[
        "show_outline", "show_schedule",
        "request_lock_outline", "request_lock_schedule",
        "show_evidence", "show_questions",
        "show_preexport_report", "request_export_confirmation",
    ]
    payload: dict[str, Any] = Field(default_factory=dict)


class NextCall(BaseModel):
    agent: Literal["examples", "tender_struct", "schedule", "legislation", "drafting", "verifier"]
    action: str
    input: dict[str, Any] = Field(default_factory=dict)


class OrchestratorOutput(BaseModel):
    schema_version: str = SCHEMA_VERSION
    status: Literal["ok", "needs_confirmation", "needs_user_action", "error"]
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    assistant_message: str
    ui_actions: list[UIAction] = Field(default_factory=list)
    next_calls: list[NextCall] = Field(default_factory=list)
    state: OrchestratorState
    warnings: list[Warning] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
