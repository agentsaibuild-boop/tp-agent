from __future__ import annotations
from typing import Literal, Any
from pydantic import BaseModel, Field
import uuid
from app.schemas.common import SCHEMA_VERSION, Warning, QuestionToUser


class UsedSource(BaseModel):
    type: Literal["tender_doc", "schedule", "lex", "example_tp"]
    # tender_doc
    file_id: str | None = None
    chunk_id: str | None = None
    page: int | None = None
    # schedule
    schedule_snapshot_id: str | None = None
    mpp_task_uid: int | None = None
    field: str | None = None  # e.g. "duration_days"
    # lex
    snapshot_id: str | None = None
    act_name: str | None = None
    article_ref: str | None = None
    # example_tp
    snippet_kind: str | None = None


class EvidenceParagraph(BaseModel):
    paragraph_uid: str = Field(default_factory=lambda: str(uuid.uuid4()))
    evidence_status: Literal["fresh", "stale", "missing"] = "fresh"
    used_sources: list[UsedSource] = Field(default_factory=list)


class DraftingAgentOutput(BaseModel):
    schema_version: str = SCHEMA_VERSION
    status: Literal["ok", "needs_user_action", "error"]
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    section_uid: str
    variant: Literal["A", "B"] = "A"
    outline_version: int = 1
    schedule_snapshot_id: str | None = None
    text: str
    evidence_map: list[EvidenceParagraph] = Field(default_factory=list)
    questions_to_user: list[QuestionToUser] = Field(default_factory=list)
    warnings: list[Warning] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
