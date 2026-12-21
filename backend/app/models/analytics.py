"""Analyses, normalized datasets and ECharts visualization ORM models (DOC-06 §5.5, OD-08)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import PortableJSON, PortableUUID


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Analysis(Base):
    """Deep document extraction, insights, and cross-document comparison outputs."""

    __tablename__ = "analyses"
    __table_args__ = (
        CheckConstraint(
            "analysis_type IN ('summary', 'extraction', 'comparison')",
            name="analysis_type_enum",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'partial_success', 'failed')",
            name="analysis_status_enum",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    analysis_type: Mapped[str] = mapped_column(String(32), nullable=False)
    input_doc_ids: Mapped[list[str]] = mapped_column(PortableJSON(), nullable=False, default=list)
    result_json: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), nullable=False, default=dict
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class Dataset(Base):
    """Normalized tabular dataset backed by Parquet + DuckDB execution (OD-08)."""

    __tablename__ = "datasets"

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_doc_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_table_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("extracted_tables.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, default="Extracted Dataset")
    schema_json: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), nullable=False, default=dict
    )
    unit_metadata_json: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), nullable=False, default=dict
    )
    cleaning_audit_json: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), nullable=False, default=dict
    )
    parquet_storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class Chart(Base):
    """Persisted Apache ECharts configuration + AnalyticsQuerySpec lineage (OD-08)."""

    __tablename__ = "charts"
    __table_args__ = (
        CheckConstraint(
            "chart_type IN ('bar', 'grouped_bar', 'line', 'scatter', "
            "'histogram', 'box', 'pie', 'waterfall', 'table')",
            name="chart_type_enum",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chart_type: Mapped[str] = mapped_column(String(32), nullable=False)
    query_spec_json: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), nullable=False, default=dict
    )
    echarts_config_json: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), nullable=False, default=dict
    )
    lineage_json: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
