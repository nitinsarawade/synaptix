"""Document ingestion, structure and job tracking ORM models (DOC-06, OD-03, OD-04, OD-07)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.job_status import JOB_STATUS_QUEUED, PARSE_STATUS_QUEUED
from app.db.base import Base
from app.db.types import PortableJSON, PortableUUID


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Document(Base):
    """Logical workspace document record supporting immediate soft revocation (`deleted_at`)."""

    __tablename__ = "documents"
    __table_args__ = (
        Index("idx_docs_ws_created", "workspace_id", "created_at"),
        CheckConstraint(
            "visibility IN ('private', 'workspace')", name="doc_visibility_enum"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Access control (default private): owner is the uploader. NULL marks legacy rows created
    # before access control existed; those stay readable by workspace members for compatibility.
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    visibility: Mapped[str] = mapped_column(String(16), nullable=False, default="private")
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags_json: Mapped[list[str]] = mapped_column(PortableJSON(), nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    versions: Mapped[list[DocumentVersion]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentVersion(Base):
    """Immutable binary upload version + persisted overview JSON (OD-04)."""

    __tablename__ = "document_versions"
    __table_args__ = (
        CheckConstraint(
            "parse_status IN ('queued', 'processing', 'completed', "
            "'completed_with_warnings', 'failed', 'quarantined')",
            name="parse_status_enum",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parse_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=PARSE_STATUS_QUEUED
    )
    ocr_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # OD-04 approved addition: cached 150-word overview + outline + metadata.
    overview_json: Mapped[dict[str, Any] | None] = mapped_column(PortableJSON(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    document: Mapped[Document] = relationship(back_populates="versions")


class ProcessingJob(Base):
    """Background processing job tracker (`status` kept un-constrained per C6 isolation)."""

    __tablename__ = "processing_jobs"
    __table_args__ = (Index("idx_proc_jobs_status", "status", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_type: Mapped[str] = mapped_column(String(64), nullable=False, default="document_ingest")
    # C6 unresolved: isolated as VARCHAR(32) without hard SQL CHECK constraint until C6 resolves.
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=JOB_STATUS_QUEUED)
    progress_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # OD-04 approved additions:
    current_stage: Mapped[str | None] = mapped_column(String(32), nullable=True)
    partial_errors_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        PortableJSON(), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class ExtractedSection(Base):
    """Logical heading outline extracted from document."""

    __tablename__ = "extracted_sections"
    __table_args__ = (Index("idx_sections_doc", "document_id", "version_id", "section_order"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parent_section_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("extracted_sections.id", ondelete="SET NULL"), nullable=True
    )
    heading_level: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    page_start: Mapped[int] = mapped_column(Integer, nullable=False)
    page_end: Mapped[int] = mapped_column(Integer, nullable=False)
    section_order: Mapped[int] = mapped_column(Integer, nullable=False)


class ExtractedTable(Base):
    """Structured table extracted during layout/tabular parsing."""

    __tablename__ = "extracted_tables"
    __table_args__ = (Index("idx_tables_doc", "document_id", "version_id"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    table_index: Mapped[int] = mapped_column(Integer, nullable=False)
    caption: Mapped[str | None] = mapped_column(Text, nullable=True)
    headers_json: Mapped[list[str]] = mapped_column(PortableJSON(), nullable=False, default=list)
    preview_rows_json: Mapped[list[list[Any]]] = mapped_column(
        PortableJSON(), nullable=False, default=list
    )
    parquet_storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    col_count: Mapped[int] = mapped_column(Integer, nullable=False)
    # OD-04 approved addition: normalized [0.0-1.0] page coordinates.
    bbox_json: Mapped[dict[str, Any] | None] = mapped_column(PortableJSON(), nullable=True)
