from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field
from app.schemas.common import SCHEMA_VERSION, Warning


class ActInfo(BaseModel):
    act_name: str
    lex_url: str
    snapshot_id: str
    fetched_at: str
    content_hash: str


class RelevantPassage(BaseModel):
    act_name: str
    snapshot_id: str
    chunk_id: str
    article_ref: str  # "чл. 12, ал. 3"
    quote: str
    reason: str


class LegislationAgentOutput(BaseModel):
    schema_version: str = SCHEMA_VERSION
    status: Literal["ok", "needs_user_action", "error"]
    trace_id: str = Field(default_factory=lambda: __import__("uuid").uuid4().__str__())
    acts: list[ActInfo] = Field(default_factory=list)
    relevant_passages: list[RelevantPassage] = Field(default_factory=list)
    warnings: list[Warning] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
