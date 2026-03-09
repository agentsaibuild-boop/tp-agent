import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID, JSONB
from app.database import Base


class Generation(Base):
    __tablename__ = "generations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    section_uid: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    # A | B (template-based vs from-scratch)
    variant: Mapped[str] = mapped_column(String(10), default="A")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # [{paragraph_uid, evidence_status, used_sources:[...]}]
    evidence_map_json: Mapped[list] = mapped_column(JSONB, default=list)
    # Flat list of all used source refs
    used_sources_json: Mapped[list] = mapped_column(JSONB, default=list)
    # warnings, missing_info, stale markers
    flags_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    outline_version: Mapped[int] = mapped_column(default=1)
    schedule_snapshot_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    trace_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
