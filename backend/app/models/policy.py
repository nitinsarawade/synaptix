"""Business policy collections, policies and version history ORM models.

Policies are workspace records linked to a source document and follow an explicit
lifecycle: draft -> under_review -> approved -> published -> superseded / withdrawn.
Only published, effective policies that the current user is authorised to read may
ground Business-mode answers.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import PortableUUID

POLICY_STATUSES = (
    "draft",
    "under_review",
    "approved",
    "published",
    "superseded",
    "withdrawn",
)

POLICY_STATUS_DRAFT = "draft"
POLICY_STATUS_UNDER_REVIEW = "under_review"
POLICY_STATUS_APPROVED = "approved"
POLICY_STATUS_PUBLISHED = "published"
POLICY_STATUS_SUPERSEDED = "superseded"
POLICY_STATUS_WITHDRAWN = "withdrawn"


def _utcnow() -> datetime:
    return datetime.now(UTC)


class PolicyCollection(Base):
    """Named grouping of business policies (for example HR or Finance)."""

    __tablename__ = "policy_collections"
    __table_args__ = (
        UniqueConstraint("workspace_id", "name", name="uq_policy_collections_ws_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class BusinessPolicy(Base):
    """Official company policy with owner, approver, dates and lifecycle state."""

    __tablename__ = "business_policies"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'under_review', 'approved', 'published', "
            "'superseded', 'withdrawn')",
            name="business_policy_status_enum",
        ),
        Index("idx_business_policies_ws_status", "workspace_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    collection_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(),
        ForeignKey("policy_collections.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    approver_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=POLICY_STATUS_DRAFT)
    version_label: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PolicyVersion(Base):
    """Immutable record of each policy version and its source document version."""

    __tablename__ = "policy_versions"
    __table_args__ = (Index("idx_policy_versions_policy", "policy_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(),
        ForeignKey("business_policies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_label: Mapped[str] = mapped_column(String(32), nullable=False)
    document_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_version_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(),
        ForeignKey("document_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=POLICY_STATUS_DRAFT)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
