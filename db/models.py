"""SQLAlchemy 2.0 declarative models for CHRONOS bitemporal clause store."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class TransitionType(str, enum.Enum):
    EXACT = "EXACT"
    COSMETIC = "COSMETIC"
    SUBSTANTIVE_EDIT = "SUBSTANTIVE_EDIT"
    RENUMBER = "RENUMBER"
    SPLIT = "SPLIT"
    MERGE = "MERGE"
    ADD = "ADD"
    DELETE = "DELETE"


class Document(Base):
    """Title-level registry (e.g. CFR Title 17)."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    title: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    label: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)

    sections: Mapped[list[Section]] = relationship(back_populates="document")


class Section(Base):
    """One CFR section (keyed by title + section_number, never by filesystem path)."""

    __tablename__ = "sections"
    __table_args__ = (
        Index("ix_sections_title_section_number", "title", "section_number", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(16), nullable=False)
    section_number: Mapped[str] = mapped_column(String(64), nullable=False)
    part: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    chapter: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    current_heading: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_range: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    document: Mapped[Document] = relationship(back_populates="sections")
    clauses: Mapped[list[Clause]] = relationship(back_populates="section")


class Clause(Base):
    """Chunk version store — bitemporal core."""

    __tablename__ = "clauses"
    __table_args__ = (
        Index("ix_clauses_key_validity", "clause_key", "valid_from", "valid_to"),
        Index("ix_clauses_text_hash", "text_hash"),
        Index(
            "uq_clauses_active_key",
            "clause_key",
            unique=True,
            postgresql_where=text("is_active IS TRUE"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    section_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sections.id", ondelete="CASCADE"), nullable=False
    )
    clause_key: Mapped[str] = mapped_column(String(512), nullable=False)
    reconstructed_path: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_ambiguous: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_text: Mapped[str] = mapped_column(Text, nullable=False)
    text_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_to: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    transaction_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    embedding: Mapped[Optional[list[float]]] = mapped_column(Vector(384), nullable=True)

    section: Mapped[Section] = relationship(back_populates="clauses")


class ClauseLineage(Base):
    """Change transition register between clause versions."""

    __tablename__ = "clause_lineage"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_clause_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("clauses.id", ondelete="SET NULL"),
        nullable=True,
    )
    target_clause_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("clauses.id", ondelete="SET NULL"),
        nullable=True,
    )
    transition_type: Mapped[TransitionType] = mapped_column(
        Enum(TransitionType, name="transition_type", native_enum=True),
        nullable=False,
    )
    commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
