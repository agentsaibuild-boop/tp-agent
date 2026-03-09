from __future__ import annotations
from typing import Literal, Any
from pydantic import BaseModel, Field
import uuid
from app.schemas.common import SCHEMA_VERSION, Warning, QuestionToUser


class OutlineSection(BaseModel):
    section_uid: str = Field(default_factory=lambda: str(uuid.uuid4()))
    numbering: str
    title: str
    origin: Literal["tender_required", "tender_inferred", "template", "user_added"] = "tender_required"
    children: list["OutlineSection"] = Field(default_factory=list)


class TPOutlineJSON(BaseModel):
    title: str = "Техническо предложение"
    sections: list[OutlineSection] = Field(default_factory=list)


class TenderStructureOutput(BaseModel):
    schema_version: str = SCHEMA_VERSION
    status: Literal["ok", "needs_confirmation", "needs_user_action", "error"]
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    outline_version: int = 1
    outline: TPOutlineJSON
    required_sources: list[str] = Field(default_factory=list)
    questions_to_user: list[QuestionToUser] = Field(default_factory=list)
    warnings: list[Warning] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
