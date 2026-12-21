"""Workspace groups, explicit document sharing grants and ACL ORM models.

Default security rule: a document uploaded by a user is private to that uploader until
the owner explicitly shares it with a user, a group, or the whole workspace.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import PortableUUID


def _utcnow() -> datetime:
    return datetime.now(UTC)


class WorkspaceGroup(Base):
    """Named group of workspace members used as an explicit sharing audience."""

    __tablename__ = "workspace_groups"
    __table_args__ = (
        UniqueConstraint("workspace_id", "name", name="uq_workspace_groups_ws_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class WorkspaceGroupMember(Base):
    """Membership mapping users to workspace sharing groups."""

    __tablename__ = "workspace_group_members"
    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="uq_group_members_group_user"),
        Index("idx_group_members_ws_user", "workspace_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    group_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(),
        ForeignKey("workspace_groups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    added_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class DocumentShare(Base):
    """Explicit, revocable read grant from a document owner to a user or group."""

    __tablename__ = "document_shares"
    __table_args__ = (
        CheckConstraint(
            "(grantee_user_id IS NOT NULL AND grantee_group_id IS NULL) OR "
            "(grantee_user_id IS NULL AND grantee_group_id IS NOT NULL)",
            name="document_share_single_grantee",
        ),
        Index(
            "uq_document_shares_doc_user",
            "document_id",
            "grantee_user_id",
            unique=True,
        ),
        Index(
            "uq_document_shares_doc_group",
            "document_id",
            "grantee_group_id",
            unique=True,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    grantee_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    grantee_group_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(),
        ForeignKey("workspace_groups.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    granted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
