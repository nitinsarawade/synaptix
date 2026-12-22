"""Document chunk ORM model (DOC-06 §5.3, OD-01, OD-04, TU-02).

Per TU-02 (`APPROVED BY OWNER`): `document_chunks.embedding_dimensions` is NOT added;
dimension metadata (1536) is retained in model/index configuration and validated
against `vector(1536)`.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    FetchedValue,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import PortableEmbedding, PortableJSON, PortableTSVector, PortableUUID


class DocumentChunk(Base):
    """Structure-aware text/table chunk with vector(1536) and lexical provenance."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        CheckConstraint("chunk_type IN ('text', 'table')", name="chunk_type_enum"),
        Index("idx_chunks_ws_doc", "workspace_id", "document_id"),
    )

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
    section_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("extracted_sections.id", ondelete="SET NULL"), nullable=True
    )
    table_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("extracted_tables.id", ondelete="SET NULL"), nullable=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content_text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False)
    bbox_json: Mapped[dict[str, Any] | None] = mapped_column(PortableJSON(), nullable=True)
    # OD-01 approved lock: 1536 dimensions for OpenAI text-embedding-3-small.
    embedding: Mapped[list[float]] = mapped_column(PortableEmbedding(1536), nullable=False)
    # PostgreSQL fills this generated column from content_text; never insert it.
    search_tsv: Mapped[str | None] = mapped_column(
        PortableTSVector(), nullable=True, server_default=FetchedValue()
    )
    embedding_model: Mapped[str] = mapped_column(
        String(64), nullable=False, default="text-embedding-3-small"
    )
    chunking_strategy_version: Mapped[str] = mapped_column(
        String(32), nullable=False, default="v1.0"
    )
    # OD-04 approved additions:
    chunk_type: Mapped[str] = mapped_column(String(32), nullable=False, default="text")
    ocr_confidence: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
