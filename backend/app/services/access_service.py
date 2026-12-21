"""Document-level access control service (private-by-default, explicit sharing).

Enforcement rules:
  - A document uploaded by a user belongs to that uploader (`owner_user_id`).
  - By default only the owner can read, search, cite, download or derive answers from it.
  - Access is granted only by explicit, revocable records (`document_shares`) to a user
    or a workspace group, or by the owner explicitly publishing to `visibility='workspace'`.
  - Workspace administrators manage members, groups and configuration, but do NOT gain
    content-reading access unless they are the owner or hold an explicit share.
  - Legacy rows with `owner_user_id IS NULL` stay readable by workspace members.

Filtering happens in SQL before retrieval, so restricted content is never scored,
embedded into answers, cited, exported or counted for unauthorised users.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.models.access import DocumentShare, WorkspaceGroupMember
from app.models.analytics import Dataset
from app.models.document import Document
from app.models.workflow import AuditEvent
from app.models.workspace import WorkspaceMembership

VISIBILITY_PRIVATE = "private"
VISIBILITY_WORKSPACE = "workspace"


def readable_documents_filter(user_id: uuid.UUID) -> ColumnElement[bool]:
    """SQL predicate matching documents the given user is allowed to read."""
    user_share = exists().where(
        and_(
            DocumentShare.document_id == Document.id,
            DocumentShare.grantee_user_id == user_id,
        )
    )
    group_share = exists().where(
        and_(
            DocumentShare.document_id == Document.id,
            DocumentShare.grantee_group_id == WorkspaceGroupMember.group_id,
            WorkspaceGroupMember.user_id == user_id,
        )
    )
    return or_(
        Document.owner_user_id == user_id,
        Document.owner_user_id.is_(None),
        Document.visibility == VISIBILITY_WORKSPACE,
        user_share,
        group_share,
    )


async def get_accessible_document(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Document:
    """Return a non-deleted document only when the user may read it; otherwise 404.

    A missing document and a restricted document both return 404 so the response never
    reveals that a restricted document exists.
    """
    doc = (
        await session.execute(
            select(Document).where(
                Document.id == document_id,
                Document.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
                readable_documents_filter(user_id),
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return doc


async def accessible_document_ids(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> set[uuid.UUID]:
    """Return IDs of all active documents the user may read in the workspace."""
    rows = (
        await session.execute(
            select(Document.id).where(
                Document.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
                readable_documents_filter(user_id),
            )
        )
    ).scalars().all()
    return set(rows)


async def get_accessible_dataset(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    dataset_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Dataset:
    """Return a dataset only when its source document is readable by the user."""
    dataset = (
        await session.execute(
            select(Dataset)
            .join(Document, Document.id == Dataset.source_doc_id)
            .where(
                Dataset.id == dataset_id,
                Dataset.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
                readable_documents_filter(user_id),
            )
        )
    ).scalar_one_or_none()
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return dataset


def can_manage_document(
    document: Document,
    user_id: uuid.UUID,
    membership: WorkspaceMembership,
) -> bool:
    """Sharing/deletion authority: the uploader, or a workspace owner for legacy rows."""
    if document.owner_user_id is not None:
        return document.owner_user_id == user_id
    return membership.user_id == user_id and membership.role == "owner"


async def require_document_owner(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    membership: WorkspaceMembership,
) -> Document:
    """Load a readable document and require sharing/management authority over it."""
    doc = await get_accessible_document(session, workspace_id, document_id, membership.user_id)
    if not can_manage_document(doc, membership.user_id, membership):
        raise HTTPException(
            status_code=403,
            detail="Only the document owner can manage sharing or visibility.",
        )
    return doc


def record_audit_event(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    event_type: str,
    resource_type: str,
    resource_id: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Queue an audit event on the current session (caller commits)."""
    session.add(
        AuditEvent(
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            event_type=event_type,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata_json=metadata or {},
        )
    )


def analysis_visible_to_user(
    input_doc_ids_json: list[str] | None,
    accessible_ids: set[uuid.UUID],
) -> bool:
    """An analysis is visible only when every input document is readable by the user."""
    if not input_doc_ids_json:
        return True
    try:
        return all(uuid.UUID(str(did)) in accessible_ids for did in input_doc_ids_json)
    except (ValueError, TypeError):
        return False


def export_visible_to_user(
    created_by_user_id: uuid.UUID | None,
    user_id: uuid.UUID,
    membership: WorkspaceMembership,
) -> bool:
    """Exports are private to their creator; legacy exports belong to workspace administrators."""
    if created_by_user_id is None:
        return membership.role == "owner"
    return created_by_user_id == user_id
