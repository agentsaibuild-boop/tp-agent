from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field
from app.schemas.common import SCHEMA_VERSION, Warning


class ExtractionResult(BaseModel):
    text_extracted: bool
    ocr_used: bool
    num_chunks: int
    notes: list[str] = Field(default_factory=list)


class FileProcessed(BaseModel):
    file_id: str
    module: Literal["examples", "tender_docs", "schedule", "legislation"]
    file_hash: str
    extraction: ExtractionResult


class IngestOutput(BaseModel):
    schema_version: str = SCHEMA_VERSION
    status: Literal["ok", "needs_user_action", "error"]
    project_id: str
    trace_id: str
    files_processed: list[FileProcessed] = Field(default_factory=list)
    warnings: list[Warning] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
