import uuid
from sqlalchemy import String, Text, Integer, Float
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID, JSONB
from pgvector.sqlalchemy import Vector
from app.database import Base


class ExtractedChunk(Base):
    __tablename__ = "extracted_chunks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    file_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    chunk_type: Mapped[str] = mapped_column(String(50))  # text|table|heading
    text: Mapped[str] = mapped_column(Text, nullable=False)
    page: Mapped[int | None] = mapped_column(Integer)
    section_path: Mapped[str | None] = mapped_column(String(1000))
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536))
    meta_json: Mapped[dict | None] = mapped_column(JSONB, default=dict)


class ExampleSnippet(Base):
    __tablename__ = "example_snippets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    file_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    chunk_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536))
    # generic_boilerplate | context_specific
    snippet_kind: Mapped[str] = mapped_column(String(50), nullable=False, default="generic_boilerplate")
    topics_json: Mapped[list | None] = mapped_column(JSONB, default=list)
    # JSON rules: {all: [...], any: [...]} evaluated against Project Profile
    applicability_rules_json: Mapped[dict | None] = mapped_column(JSONB, default=dict)
    # contains_numbers | mentions_specific_models | mentions_staff_counts
    risk_flags_json: Mapped[list | None] = mapped_column(JSONB, default=list)
    source_group: Mapped[str | None] = mapped_column(String(100))  # proektirane|inzhenerng|stroitelstvo
    template_id: Mapped[str | None] = mapped_column(String(200))
    heading_path: Mapped[str | None] = mapped_column(String(1000))
    block_type: Mapped[str | None] = mapped_column(String(100))
