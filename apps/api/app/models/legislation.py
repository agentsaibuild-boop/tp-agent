import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID, JSONB
from pgvector.sqlalchemy import Vector
from app.database import Base


class LexSnapshot(Base):
    """Immutable snapshot of a normative act from Lex.bg. Append-only."""
    __tablename__ = "lex_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    act_name: Mapped[str] = mapped_column(String(500), nullable=False)
    lex_url: Mapped[str] = mapped_column(String(2000), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    snapshot_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, default=uuid.uuid4)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # sha256
    parser_version: Mapped[str] = mapped_column(String(50), default="1.0")
    # Storage keys in MinIO: {raw_html: "...", normalized_text: "..."}
    storage_keys: Mapped[dict] = mapped_column(JSONB, default=dict)
    # Warnings from H1/page-integrity check: list[str]
    verification_warnings: Mapped[list] = mapped_column(JSONB, default=list)


class LexChunk(Base):
    """Addressable chunk from a Lex snapshot (chl./al./t.)."""
    __tablename__ = "lex_chunks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    act_name: Mapped[str] = mapped_column(String(500), nullable=False)
    article_ref: Mapped[str] = mapped_column(String(200), nullable=False)  # "чл. 12, ал. 3"
    text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536))
