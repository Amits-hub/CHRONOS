"""Initial schema: documents, sections, clauses, clause_lineage + pgvector.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-09-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

transition_type = postgresql.ENUM(
    "EXACT",
    "COSMETIC",
    "SUBSTANTIVE_EDIT",
    "RENUMBER",
    "SPLIT",
    "MERGE",
    "ADD",
    "DELETE",
    name="transition_type",
    create_type=False,
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    transition_type.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("title", sa.String(length=16), nullable=False),
        sa.Column("label", sa.String(length=256), nullable=True),
    )
    op.create_index("ix_documents_title", "documents", ["title"])

    op.create_table(
        "sections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=16), nullable=False),
        sa.Column("section_number", sa.String(length=64), nullable=False),
        sa.Column("part", sa.String(length=256), nullable=True),
        sa.Column("chapter", sa.String(length=256), nullable=True),
        sa.Column("current_heading", sa.Text(), nullable=True),
        sa.Column("is_range", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index(
        "ix_sections_title_section_number",
        "sections",
        ["title", "section_number"],
        unique=True,
    )

    op.create_table(
        "clauses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "section_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("clause_key", sa.String(length=512), nullable=False),
        sa.Column(
            "reconstructed_path",
            sa.String(length=256),
            nullable=False,
            server_default="",
        ),
        sa.Column("depth", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "is_ambiguous",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("normalized_text", sa.Text(), nullable=False),
        sa.Column("text_hash", sa.String(length=64), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "transaction_time",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("embedding", Vector(384), nullable=True),
    )
    op.create_index(
        "ix_clauses_key_validity",
        "clauses",
        ["clause_key", "valid_from", "valid_to"],
    )
    op.create_index("ix_clauses_text_hash", "clauses", ["text_hash"])
    op.create_index(
        "uq_clauses_active_key",
        "clauses",
        ["clause_key"],
        unique=True,
        postgresql_where=sa.text("is_active IS TRUE"),
    )

    op.create_table(
        "clause_lineage",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "source_clause_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("clauses.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "target_clause_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("clauses.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("transition_type", transition_type, nullable=False),
        sa.Column("commit_sha", sa.String(length=40), nullable=False),
        sa.Column(
            "confidence_score",
            sa.Float(),
            nullable=False,
            server_default="1.0",
        ),
    )


def downgrade() -> None:
    op.drop_table("clause_lineage")
    op.drop_index("uq_clauses_active_key", table_name="clauses")
    op.drop_index("ix_clauses_text_hash", table_name="clauses")
    op.drop_index("ix_clauses_key_validity", table_name="clauses")
    op.drop_table("clauses")
    op.drop_index("ix_sections_title_section_number", table_name="sections")
    op.drop_table("sections")
    op.drop_index("ix_documents_title", table_name="documents")
    op.drop_table("documents")
    transition_type.drop(op.get_bind(), checkfirst=True)
