"""Business policy lifecycle, permission and Business-mode filtering helpers."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentVersion
from app.models.policy import (
    POLICY_STATUS_APPROVED,
    POLICY_STATUS_DRAFT,
    POLICY_STATUS_PUBLISHED,
    POLICY_STATUS_UNDER_REVIEW,
    BusinessPolicy,
    PolicyVersion,
)
from app.models.workspace import WorkspaceMembership
from app.services.access_service import readable_documents_filter

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def utc_today() -> date:
    """Current UTC calendar date used for policy effective/expiry checks."""
    return datetime.now(UTC).date()


def policy_is_effective(policy: BusinessPolicy, today: date | None = None) -> bool:
    """True when a published policy is inside its effective date window."""
    if policy.status != POLICY_STATUS_PUBLISHED:
        return False
    current = today or utc_today()
    if policy.effective_date is not None and policy.effective_date > current:
        return False
    return not (policy.expiry_date is not None and policy.expiry_date < current)


def validate_policy_dates(
    effective_date: date | None, expiry_date: date | None
) -> None:
    if effective_date is not None and expiry_date is not None and expiry_date < effective_date:
        raise HTTPException(
            status_code=400,
            detail="Expiry date cannot be earlier than the effective date.",
        )


async def business_policy_document_ids(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    accessible_ids: set[uuid.UUID],
) -> set[uuid.UUID]:
    """Documents backing published, effective policies readable by this user.

    Only these documents may ground Business-mode answers. A policy built on a document
    the user cannot read (or that was deleted) is never included.
    """
    if not accessible_ids:
        return set()
    today = utc_today()
    stmt = (
        select(BusinessPolicy.document_id)
        .join(Document, Document.id == BusinessPolicy.document_id)
        .where(
            BusinessPolicy.workspace_id == workspace_id,
            BusinessPolicy.status == POLICY_STATUS_PUBLISHED,
            BusinessPolicy.document_id.in_(accessible_ids),
            Document.deleted_at.is_(None),
            readable_documents_filter(user_id),
            or_(BusinessPolicy.effective_date.is_(None), BusinessPolicy.effective_date <= today),
            or_(BusinessPolicy.expiry_date.is_(None), BusinessPolicy.expiry_date >= today),
        )
    )
    rows = (await session.execute(stmt)).scalars().all()
    return set(rows)


def policies_readable_query(
    workspace_id: uuid.UUID, user_id: uuid.UUID
) -> Select[BusinessPolicy]:
    """Base query returning policies whose source document the user may read."""
    return (
        select(BusinessPolicy)
        .join(Document, Document.id == BusinessPolicy.document_id)
        .where(
            BusinessPolicy.workspace_id == workspace_id,
            Document.deleted_at.is_(None),
            readable_documents_filter(user_id),
        )
    )


async def get_readable_policy(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    policy_id: uuid.UUID,
    user_id: uuid.UUID,
) -> BusinessPolicy:
    """Return a policy only when its source document is readable by the user."""
    policy = (
        await session.execute(
            policies_readable_query(workspace_id, user_id).where(BusinessPolicy.id == policy_id)
        )
    ).scalar_one_or_none()
    if policy is None:
        raise HTTPException(status_code=404, detail="Policy not found.")
    return policy


async def require_workspace_member(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> WorkspaceMembership:
    """Ensure a designated owner/approver actually belongs to the workspace."""
    membership = (
        await session.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise HTTPException(status_code=400, detail="User is not a member of this workspace.")
    return membership


def can_edit_policy(
    policy: BusinessPolicy, user_id: uuid.UUID, membership: WorkspaceMembership
) -> bool:
    """Policy owner, creator or workspace administrator may manage the policy."""
    return (
        membership.role == "owner"
        or policy.owner_user_id == user_id
        or policy.created_by_user_id == user_id
    )


def can_approve_policy(
    policy: BusinessPolicy, user_id: uuid.UUID, membership: WorkspaceMembership
) -> bool:
    """Designated approver or workspace administrator may approve/return a policy."""
    return membership.role == "owner" or policy.approver_user_id == user_id


async def latest_document_version_id(
    session: AsyncSession, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> uuid.UUID | None:
    """Return the newest DocumentVersion id for a document, when available."""
    row = (
        await session.execute(
            select(DocumentVersion.id)
            .where(
                DocumentVersion.document_id == document_id,
                DocumentVersion.workspace_id == workspace_id,
            )
            .order_by(DocumentVersion.version_number.desc())
        )
    ).scalars().first()
    return row


async def current_policy_version(
    session: AsyncSession, workspace_id: uuid.UUID, policy: BusinessPolicy
) -> PolicyVersion | None:
    """Return the newest recorded version for a policy."""
    return (
        await session.execute(
            select(PolicyVersion)
            .where(
                PolicyVersion.workspace_id == workspace_id,
                PolicyVersion.policy_id == policy.id,
            )
            .order_by(PolicyVersion.created_at.desc())
        )
    ).scalars().first()


async def version_text(
    session: AsyncSession, workspace_id: uuid.UUID, version: PolicyVersion
) -> str:
    """Structured text of the document version recorded for a policy version."""
    stmt = select(DocumentChunk.content_text).where(
        DocumentChunk.workspace_id == workspace_id,
        DocumentChunk.document_id == version.document_id,
    )
    if version.document_version_id is not None:
        scoped = (
            await session.execute(
                stmt.where(DocumentChunk.version_id == version.document_version_id).order_by(
                    DocumentChunk.chunk_index
                )
            )
        ).scalars().all()
        if scoped:
            return "\n".join(scoped)
    rows = (
        await session.execute(stmt.order_by(DocumentChunk.chunk_index))
    ).scalars().all()
    return "\n".join(rows)


@dataclass(frozen=True)
class PolicyDiffLine:
    kind: str  # "add" | "remove" | "equal" | "header"
    text: str


def build_policy_diff(from_text: str, to_text: str) -> tuple[list[PolicyDiffLine], int, int, bool]:
    """Line/sentence diff between two policy versions for reviewer comparison."""
    import difflib

    def clean_lines(text: str) -> list[str]:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if len(lines) <= 1:
            parts = _SENTENCE_SPLIT_RE.split(text.strip())
            lines = [part.strip() for part in parts if part.strip()]
        return lines

    diff = list(
        difflib.unified_diff(
            clean_lines(from_text),
            clean_lines(to_text),
            fromfile="previous version",
            tofile="new version",
            lineterm="",
        )
    )
    added = sum(1 for line in diff if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in diff if line.startswith("-") and not line.startswith("---"))
    truncated = len(diff) > 400
    output: list[PolicyDiffLine] = []
    for line in diff[:400]:
        if line.startswith("+++") or line.startswith("---") or line.startswith("@@"):
            output.append(PolicyDiffLine("header", line))
        elif line.startswith("+"):
            output.append(PolicyDiffLine("add", line[1:]))
        elif line.startswith("-"):
            output.append(PolicyDiffLine("remove", line[1:]))
        else:
            output.append(PolicyDiffLine("equal", line[1:] if line.startswith(" ") else line))
    return output, added, removed, truncated


def expiring_soon_cutoff(today: date | None = None) -> date:
    return (today or utc_today()) + timedelta(days=30)


__all__ = [
    "POLICY_STATUS_APPROVED",
    "POLICY_STATUS_DRAFT",
    "POLICY_STATUS_PUBLISHED",
    "POLICY_STATUS_UNDER_REVIEW",
    "BusinessPolicy",
    "PolicyDiffLine",
    "build_policy_diff",
    "business_policy_document_ids",
    "can_approve_policy",
    "can_edit_policy",
    "current_policy_version",
    "expiring_soon_cutoff",
    "get_readable_policy",
    "latest_document_version_id",
    "policies_readable_query",
    "policy_is_effective",
    "require_workspace_member",
    "utc_today",
    "validate_policy_dates",
    "version_text",
]
