from __future__ import annotations
from typing import Literal, Any
from pydantic import BaseModel, Field
import uuid
from app.schemas.common import SCHEMA_VERSION, Warning, QuestionToUser


class SuggestedPatch(BaseModel):
    patch_type: Literal["replace_text", "remove_claim", "add_evidence"]
    paragraph_uid: str
    replacement_text: str | None = None


class VerifierWarning(BaseModel):
    code: str
    severity: Literal["info", "warning", "error", "critical"]
    message: str
    location: dict[str, Any] | None = None
    fix_type: Literal[
        "remove_claim", "soften_wording", "request_input",
        "update_schedule", "update_docs", "re_lock"
    ] | None = None
    suggested_patch: SuggestedPatch | None = None
    suggested_actions: list[str] = Field(default_factory=list)


class VerifierConflict(BaseModel):
    conflict_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    source_a: dict[str, Any]
    source_b: dict[str, Any]
    summary: str
    required_action: str


class VerifierAgentOutput(BaseModel):
    schema_version: str = SCHEMA_VERSION
    status: Literal["ok", "needs_user_action", "error"]
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    section_uid: str
    outline_version: int = 1
    schedule_snapshot_id: str | None = None
    warnings: list[VerifierWarning] = Field(default_factory=list)
    conflicts: list[VerifierConflict] = Field(default_factory=list)
    questions_to_user: list[QuestionToUser] = Field(default_factory=list)
    needs_user_action: bool = False
    errors: list[str] = Field(default_factory=list)
