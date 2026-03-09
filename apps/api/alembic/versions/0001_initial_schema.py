"""Initial schema - all tables + pgvector

Revision ID: 0001
Revises:
Create Date: 2026-03-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # pgvector extension - must exist before any vector column
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # ------------------------------------------------------------------
    # projects
    # ------------------------------------------------------------------
    op.create_table(
        "projects",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("location", sa.String(500)),
        sa.Column("description", sa.Text()),
        sa.Column("contracting_authority", sa.String(500)),
        sa.Column("tender_date", sa.Date()),
        sa.Column("meta_json", JSONB, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # ------------------------------------------------------------------
    # project_files
    # ------------------------------------------------------------------
    op.create_table(
        "project_files",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("module", sa.String(50), nullable=False),
        sa.Column("filename", sa.String(500), nullable=False),
        sa.Column("storage_key", sa.String(1000), nullable=False),
        sa.Column("file_hash", sa.String(64)),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("version", sa.Integer(), server_default="1"),
        sa.Column("ingest_status", sa.String(50), server_default="'pending'"),
        sa.Column("ingest_error", sa.Text()),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_project_files_project_id", "project_files", ["project_id"])

    # ------------------------------------------------------------------
    # extracted_chunks  (vector embedding added via raw DDL)
    # ------------------------------------------------------------------
    op.create_table(
        "extracted_chunks",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("file_id", UUID(as_uuid=True), nullable=False),
        sa.Column("chunk_type", sa.String(50)),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("page", sa.Integer()),
        sa.Column("section_path", sa.String(1000)),
        sa.Column("meta_json", JSONB, server_default="{}"),
    )
    op.execute("ALTER TABLE extracted_chunks ADD COLUMN embedding vector(1536)")
    op.create_index("ix_extracted_chunks_project_id", "extracted_chunks", ["project_id"])
    op.create_index("ix_extracted_chunks_file_id", "extracted_chunks", ["file_id"])
    op.execute("""
        CREATE INDEX ix_extracted_chunks_embedding_hnsw
        ON extracted_chunks USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)

    # ------------------------------------------------------------------
    # example_snippets  (vector embedding added via raw DDL)
    # ------------------------------------------------------------------
    op.create_table(
        "example_snippets",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("file_id", UUID(as_uuid=True), nullable=False),
        sa.Column("chunk_id", UUID(as_uuid=True), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("snippet_kind", sa.String(50), nullable=False, server_default="'generic_boilerplate'"),
        sa.Column("topics_json", JSONB, server_default="[]"),
        sa.Column("applicability_rules_json", JSONB, server_default="{}"),
        sa.Column("risk_flags_json", JSONB, server_default="[]"),
        sa.Column("source_group", sa.String(100)),
        sa.Column("template_id", sa.String(200)),
        sa.Column("heading_path", sa.String(1000)),
        sa.Column("block_type", sa.String(100)),
    )
    op.execute("ALTER TABLE example_snippets ADD COLUMN embedding vector(1536)")
    op.create_index("ix_example_snippets_project_id", "example_snippets", ["project_id"])
    op.execute("""
        CREATE INDEX ix_example_snippets_embedding_hnsw
        ON example_snippets USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)

    # ------------------------------------------------------------------
    # tp_outlines
    # ------------------------------------------------------------------
    op.create_table(
        "tp_outlines",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("outline_json", JSONB, nullable=False, server_default="{}"),
        sa.Column("status_locked", sa.Boolean(), server_default="false"),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("approved_by", sa.String(200)),
        sa.Column("version", sa.Integer(), server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_tp_outlines_project_id", "tp_outlines", ["project_id"])

    # ------------------------------------------------------------------
    # schedule_snapshots
    # ------------------------------------------------------------------
    op.create_table(
        "schedule_snapshots",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("file_id", UUID(as_uuid=True), nullable=False),
        sa.Column("file_hash", sa.String(64), nullable=False),
        sa.Column("extracted_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("parser_version", sa.String(50), server_default="'1.0'"),
        sa.Column("status", sa.String(50), server_default="'pending'"),
        sa.Column("error_message", sa.Text()),
    )
    op.create_index("ix_schedule_snapshots_project_id", "schedule_snapshots", ["project_id"])

    # ------------------------------------------------------------------
    # schedule_normalized
    # ------------------------------------------------------------------
    op.create_table(
        "schedule_normalized",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("schedule_snapshot_id", UUID(as_uuid=True), nullable=False),
        sa.Column("schedule_json", JSONB, nullable=False, server_default="{}"),
        sa.Column("status_locked", sa.Boolean(), server_default="false"),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("approved_by", sa.String(200)),
        sa.Column("version", sa.Integer(), server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_schedule_normalized_project_id", "schedule_normalized", ["project_id"])

    # ------------------------------------------------------------------
    # schedule_mpp_tasks
    # ------------------------------------------------------------------
    op.create_table(
        "schedule_mpp_tasks",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("schedule_snapshot_id", UUID(as_uuid=True), nullable=False),
        sa.Column("mpp_task_uid", sa.Integer(), nullable=False),
        sa.Column("raw_json", JSONB, nullable=False, server_default="{}"),
    )
    op.create_index("ix_mpp_tasks_project_snapshot", "schedule_mpp_tasks", ["project_id", "schedule_snapshot_id"])

    # ------------------------------------------------------------------
    # schedule_mpp_resources
    # ------------------------------------------------------------------
    op.create_table(
        "schedule_mpp_resources",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("schedule_snapshot_id", UUID(as_uuid=True), nullable=False),
        sa.Column("mpp_resource_uid", sa.Integer(), nullable=False),
        sa.Column("raw_json", JSONB, nullable=False, server_default="{}"),
    )
    op.create_index("ix_mpp_resources_project_snapshot", "schedule_mpp_resources", ["project_id", "schedule_snapshot_id"])

    # ------------------------------------------------------------------
    # schedule_mpp_assignments
    # ------------------------------------------------------------------
    op.create_table(
        "schedule_mpp_assignments",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("schedule_snapshot_id", UUID(as_uuid=True), nullable=False),
        sa.Column("mpp_assignment_uid", sa.Integer(), nullable=False),
        sa.Column("raw_json", JSONB, nullable=False, server_default="{}"),
    )
    op.create_index("ix_mpp_assignments_project_snapshot", "schedule_mpp_assignments", ["project_id", "schedule_snapshot_id"])

    # ------------------------------------------------------------------
    # lex_snapshots  (immutable after insert - append-only)
    # ------------------------------------------------------------------
    op.create_table(
        "lex_snapshots",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("act_name", sa.String(500), nullable=False),
        sa.Column("lex_url", sa.String(2000), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("snapshot_id", UUID(as_uuid=True), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("parser_version", sa.String(50), server_default="'1.0'"),
        sa.Column("storage_keys", JSONB, server_default="{}"),
    )
    op.create_index("ix_lex_snapshots_project_id", "lex_snapshots", ["project_id"])
    op.create_index("ix_lex_snapshots_snapshot_id", "lex_snapshots", ["snapshot_id"])

    # ------------------------------------------------------------------
    # lex_chunks  (vector embedding added via raw DDL)
    # ------------------------------------------------------------------
    op.create_table(
        "lex_chunks",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("snapshot_id", UUID(as_uuid=True), nullable=False),
        sa.Column("act_name", sa.String(500), nullable=False),
        sa.Column("article_ref", sa.String(200), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
    )
    op.execute("ALTER TABLE lex_chunks ADD COLUMN embedding vector(1536)")
    op.create_index("ix_lex_chunks_project_id", "lex_chunks", ["project_id"])
    op.create_index("ix_lex_chunks_snapshot_id", "lex_chunks", ["snapshot_id"])
    op.execute("""
        CREATE INDEX ix_lex_chunks_embedding_hnsw
        ON lex_chunks USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)

    # ------------------------------------------------------------------
    # generations
    # ------------------------------------------------------------------
    op.create_table(
        "generations",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("section_uid", UUID(as_uuid=True), nullable=False),
        sa.Column("variant", sa.String(10), server_default="'A'"),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("evidence_map_json", JSONB, server_default="[]"),
        sa.Column("used_sources_json", JSONB, server_default="[]"),
        sa.Column("flags_json", JSONB, server_default="{}"),
        sa.Column("outline_version", sa.Integer(), server_default="1"),
        sa.Column("schedule_snapshot_id", UUID(as_uuid=True)),
        sa.Column("trace_id", UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_generations_project_id", "generations", ["project_id"])
    op.create_index("ix_generations_section_uid", "generations", ["section_uid"])


def downgrade() -> None:
    op.drop_table("generations")
    op.drop_table("lex_chunks")
    op.drop_table("lex_snapshots")
    op.drop_table("schedule_mpp_assignments")
    op.drop_table("schedule_mpp_resources")
    op.drop_table("schedule_mpp_tasks")
    op.drop_table("schedule_normalized")
    op.drop_table("schedule_snapshots")
    op.drop_table("tp_outlines")
    op.drop_table("example_snippets")
    op.drop_table("extracted_chunks")
    op.drop_table("project_files")
    op.drop_table("projects")
    op.execute("DROP EXTENSION IF EXISTS vector")
