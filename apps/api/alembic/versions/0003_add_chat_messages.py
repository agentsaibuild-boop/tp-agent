"""Add chat_messages table for persistent conversation history.

Revision ID: 0003
Revises: 0002
Create Date: 2026-03-06
"""
from typing import Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_messages",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("ui_actions_json", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("warnings_json", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("trace_id", UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
    )
    # Composite index: project + time order (used for loading history)
    op.create_index(
        "ix_chat_messages_project_created",
        "chat_messages",
        ["project_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_chat_messages_project_created", "chat_messages")
    op.drop_table("chat_messages")
