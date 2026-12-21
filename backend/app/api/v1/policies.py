"""Business policy management centre: collections, lifecycle, versions and comparison."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_workspace
from app.db.session import get_db_session
from app.models.document import Document
from app.models.policy import (
    POLICY_STATUS_APPROVED,
    POLICY_STATUS_DRAFT,
    POLICY_STATUS_PUBLISHED,
    POLICY_STATUS_SUPERSEDED,
    POLICY_STATUS_UNDER_REVIEW,
    POLICY_STATUS_WITHDRAWN,
    POLICY_STATUSES,
    BusinessPolicy,
    PolicyCollection,
    PolicyVersion,
)
from app.models.workspace import User, WorkspaceMembership
from app.services.access_service import (
    get_accessible_document,
    readable_documents_filter,
    record_audit_event,
)
from app.services.policy_service import (
    build_policy_diff,
    can_approve_policy,
    can_edit_policy,
    current_policy_version,
    expiring_soon_cutoff,
    get_readable_policy,
    latest_document_version_id,
    policies_readable_query,
    policy_is_effective,
    require_workspace_member,
    utc_today,
    validate_policy_dates,
    version_text,
)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["policies"])


class PolicyCollectionCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)


class PolicyCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    document_id: uuid.UUID
    collection_id: uuid.UUID | None = None
    description: str | None = Field(default=None, max_length=4000)
    owner_user_id: uuid.UUID | None = None
    approver_user_id: uuid.UUID | None = None
    version_label: str = Field(default="1.0", min_length=1, max_length=32)
    effective_date: date | None = None
    expiry_date: date | None = None
    change_summary: str | None = Field(default=None, max_length=2000)


class PolicyUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=4000)
    collection_id: uuid.UUID | None = None
    owner_user_id: uuid.UUID | None = None
    approver_user_id: uuid.UUID | None = None
    effective_date: date | None = None
    expiry_date: date | None = None


class PolicyTransitionRequest(BaseModel):
    action: Literal[
        "submit", "return_to_draft", "approve", "publish", "supersede", "withdraw"
    ]
    note: str | None = Field(default=None, max_length=2000)


class PolicyVersionCreateRequest(BaseModel):
    document_id: uuid.UUID
    version_label: str = Field(min_length=1, max_length=32)
    change_summary: str | None = Field(default=None, max_length=2000)
    effective_date: date | None = None
    expiry_date: date | None = None


async def _require_collection(
    session: AsyncSession, workspace_id: uuid.UUID, collection_id: uuid.UUID
) -> PolicyCollection:
    collection = (
        await session.execute(
            select(PolicyCollection).where(
                PolicyCollection.id == collection_id,
                PolicyCollection.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if collection is None:
        raise HTTPException(status_code=404, detail="Policy collection not found.")
    return collection


async def _context_maps(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    policies: list[BusinessPolicy],
    user_id: uuid.UUID,
) -> tuple[dict[uuid.UUID, str], dict[uuid.UUID, str], dict[uuid.UUID, str], dict[uuid.UUID, int]]:
    collection_ids = {p.collection_id for p in policies if p.collection_id is not None}
    user_ids = {
        uid
        for p in policies
        for uid in (p.owner_user_id, p.approver_user_id, p.created_by_user_id)
        if uid is not None
    }
    doc_ids = {p.document_id for p in policies}

    collections: dict[uuid.UUID, str] = {}
    if collection_ids:
        collections = dict(
            (
                await session.execute(
                    select(PolicyCollection.id, PolicyCollection.name).where(
                        PolicyCollection.workspace_id == workspace_id,
                        PolicyCollection.id.in_(collection_ids),
                    )
                )
            ).all()
        )
    users: dict[uuid.UUID, str] = {}
    if user_ids:
        for uid, full_name, email in (
            await session.execute(
                select(User.id, User.full_name, User.email).where(User.id.in_(user_ids))
            )
        ).all():
            users[uid] = full_name or email
    docs: dict[uuid.UUID, str] = {}
    if doc_ids:
        for did, title in (
            await session.execute(
                select(Document.id, Document.title).where(
                    Document.workspace_id == workspace_id,
                    Document.id.in_(doc_ids),
                    readable_documents_filter(user_id),
                )
            )
        ).all():
            docs[did] = title
    counts: dict[uuid.UUID, int] = {}
    if policies:
        rows = (
            await session.execute(
                select(PolicyVersion.policy_id, func.count(PolicyVersion.id))
                .where(
                    PolicyVersion.workspace_id == workspace_id,
                    PolicyVersion.policy_id.in_([p.id for p in policies]),
                )
                .group_by(PolicyVersion.policy_id)
            )
        ).all()
        counts = {pid: int(cnt) for pid, cnt in rows}
    return collections, users, docs, counts


def _serialize_policy(
    policy: BusinessPolicy,
    collections: dict[uuid.UUID, str],
    users: dict[uuid.UUID, str],
    docs: dict[uuid.UUID, str],
    counts: dict[uuid.UUID, int],
) -> dict[str, Any]:
    today = utc_today()
    return {
        "id": str(policy.id),
        "title": policy.title,
        "description": policy.description,
        "status": policy.status,
        "version_label": policy.version_label,
        "effective_date": policy.effective_date.isoformat() if policy.effective_date else None,
        "expiry_date": policy.expiry_date.isoformat() if policy.expiry_date else None,
        "review_note": policy.review_note,
        "collection_id": str(policy.collection_id) if policy.collection_id else None,
        "collection_name": collections.get(policy.collection_id) if policy.collection_id else None,
        "document_id": str(policy.document_id),
        "document_title": docs.get(policy.document_id, "Restricted document"),
        "owner_user_id": str(policy.owner_user_id) if policy.owner_user_id else None,
        "owner_name": users.get(policy.owner_user_id) if policy.owner_user_id else None,
        "approver_user_id": str(policy.approver_user_id) if policy.approver_user_id else None,
        "approver_name": users.get(policy.approver_user_id) if policy.approver_user_id else None,
        "created_by_user_id": str(policy.created_by_user_id) if policy.created_by_user_id else None,
        "created_at": policy.created_at.isoformat(),
        "updated_at": policy.updated_at.isoformat(),
        "published_at": policy.published_at.isoformat() if policy.published_at else None,
        "is_effective": policy_is_effective(policy, today),
        "versions_count": counts.get(policy.id, 0),
    }


def _serialize_version(
    version: PolicyVersion,
    docs: dict[uuid.UUID, str],
    users: dict[uuid.UUID, str],
) -> dict[str, Any]:
    return {
        "id": str(version.id),
        "policy_id": str(version.policy_id),
        "version_label": version.version_label,
        "document_id": str(version.document_id),
        "document_title": docs.get(version.document_id, "Restricted document"),
        "change_summary": version.change_summary,
        "effective_date": version.effective_date.isoformat() if version.effective_date else None,
        "expiry_date": version.expiry_date.isoformat() if version.expiry_date else None,
        "status": version.status,
        "approved_by_user_id": (
            str(version.approved_by_user_id) if version.approved_by_user_id else None
        ),
        "approved_by_name": (
            users.get(version.approved_by_user_id) if version.approved_by_user_id else None
        ),
        "created_by_user_id": (
            str(version.created_by_user_id) if version.created_by_user_id else None
        ),
        "created_at": version.created_at.isoformat(),
        "published_at": version.published_at.isoformat() if version.published_at else None,
    }


async def _user_names(
    session: AsyncSession, user_ids: set[uuid.UUID]
) -> dict[uuid.UUID, str]:
    if not user_ids:
        return {}
    names: dict[uuid.UUID, str] = {}
    for uid, full_name, email in (
        await session.execute(
            select(User.id, User.full_name, User.email).where(User.id.in_(user_ids))
        )
    ).all():
        names[uid] = full_name or email
    return names


async def _readable_doc_titles(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID, doc_ids: set[uuid.UUID]
) -> dict[uuid.UUID, str]:
    if not doc_ids:
        return {}
    return dict(
        (
            await session.execute(
                select(Document.id, Document.title).where(
                    Document.workspace_id == workspace_id,
                    Document.id.in_(doc_ids),
                    readable_documents_filter(user_id),
                )
            )
        ).all()
    )


# -- Policy collections ------------------------------------------------------------------


@router.get("/policy-collections")
async def list_policy_collections(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    collections = (
        await session.execute(
            select(PolicyCollection)
            .where(PolicyCollection.workspace_id == workspace_id)
            .order_by(PolicyCollection.name.asc())
        )
    ).scalars().all()
    count_rows = (
        await session.execute(
            select(BusinessPolicy.collection_id, func.count(BusinessPolicy.id))
            .join(Document, Document.id == BusinessPolicy.document_id)
            .where(
                BusinessPolicy.workspace_id == workspace_id,
                BusinessPolicy.collection_id.is_not(None),
                Document.deleted_at.is_(None),
                readable_documents_filter(membership.user_id),
            )
            .group_by(BusinessPolicy.collection_id)
        )
    ).all()
    counts = {cid: int(cnt) for cid, cnt in count_rows if cid is not None}
    return [
        {
            "id": str(c.id),
            "name": c.name,
            "description": c.description,
            "created_by_user_id": str(c.created_by_user_id) if c.created_by_user_id else None,
            "created_at": c.created_at.isoformat(),
            "policy_count": counts.get(c.id, 0),
        }
        for c in collections
    ]


@router.post("/policy-collections", status_code=201)
async def create_policy_collection(
    workspace_id: uuid.UUID,
    payload: PolicyCollectionCreate,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    name = payload.name.strip()
    existing = (
        await session.execute(
            select(PolicyCollection.id).where(
                PolicyCollection.workspace_id == workspace_id,
                func.lower(PolicyCollection.name) == name.lower(),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="A policy collection with this name exists.")
    collection = PolicyCollection(
        workspace_id=workspace_id,
        name=name,
        description=(payload.description or "").strip() or None,
        created_by_user_id=membership.user_id,
    )
    session.add(collection)
    await session.flush()
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="policy.collection_created",
        resource_type="policy_collection",
        resource_id=str(collection.id),
        metadata={"name": name},
    )
    await session.commit()
    return {
        "id": str(collection.id),
        "name": collection.name,
        "description": collection.description,
        "created_by_user_id": str(membership.user_id),
        "created_at": collection.created_at.isoformat(),
        "policy_count": 0,
    }


@router.delete("/policy-collections/{collection_id}")
async def delete_policy_collection(
    workspace_id: uuid.UUID,
    collection_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    collection = await _require_collection(session, workspace_id, collection_id)
    if membership.role != "owner" and collection.created_by_user_id != membership.user_id:
        raise HTTPException(
            status_code=403,
            detail="Only a workspace administrator or the collection creator can delete it.",
        )
    # Keep policies; they become ungrouped when their collection is removed.
    await session.execute(
        update(BusinessPolicy)
        .where(
            BusinessPolicy.workspace_id == workspace_id,
            BusinessPolicy.collection_id == collection_id,
        )
        .values(collection_id=None)
    )
    await session.delete(collection)
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="policy.collection_deleted",
        resource_type="policy_collection",
        resource_id=str(collection_id),
        metadata={"name": collection.name},
    )
    await session.commit()
    return {"status": "deleted"}


# -- Policy summary ----------------------------------------------------------------------


@router.get("/policies/summary")
async def policy_summary(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    policies = (
        await session.execute(
            policies_readable_query(workspace_id, membership.user_id)
        )
    ).scalars().all()
    by_status: dict[str, int] = {status: 0 for status in POLICY_STATUSES}  # noqa: C420
    for policy in policies:
        by_status[policy.status] = by_status.get(policy.status, 0) + 1
    today = utc_today()
    cutoff = expiring_soon_cutoff(today)
    effective = [p for p in policies if policy_is_effective(p, today)]
    expiring = [
        p
        for p in effective
        if p.expiry_date is not None and p.expiry_date <= cutoff
    ]
    collections_count = (
        await session.execute(
            select(func.count(PolicyCollection.id)).where(
                PolicyCollection.workspace_id == workspace_id
            )
        )
    ).scalar_one()
    return {
        "total": len(policies),
        "by_status": by_status,
        "published_effective": len(effective),
        "expiring_soon": len(expiring),
        "missing_approver": sum(
            1
            for p in policies
            if p.approver_user_id is None
            and p.status
            in {POLICY_STATUS_DRAFT, POLICY_STATUS_UNDER_REVIEW, POLICY_STATUS_APPROVED}
        ),
        "collections": int(collections_count or 0),
    }


# -- Policies ----------------------------------------------------------------------------


@router.get("/policies")
async def list_policies(
    workspace_id: uuid.UUID,
    status_filter: str | None = Query(default=None, alias="status"),
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    stmt = policies_readable_query(workspace_id, membership.user_id)
    if status_filter:
        if status_filter not in POLICY_STATUSES:
            raise HTTPException(status_code=400, detail="Unknown policy status filter.")
        stmt = stmt.where(BusinessPolicy.status == status_filter)
    policies = (
        await session.execute(stmt.order_by(BusinessPolicy.updated_at.desc()))
    ).scalars().all()
    collections, users, docs, counts = await _context_maps(
        session, workspace_id, list(policies), membership.user_id
    )
    return [_serialize_policy(p, collections, users, docs, counts) for p in policies]


@router.post("/policies", status_code=201)
async def create_policy(
    workspace_id: uuid.UUID,
    payload: PolicyCreateRequest,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    document = await get_accessible_document(
        session, workspace_id, payload.document_id, membership.user_id
    )
    if payload.collection_id is not None:
        await _require_collection(session, workspace_id, payload.collection_id)
    owner_id = payload.owner_user_id or membership.user_id
    await require_workspace_member(session, workspace_id, owner_id)
    if payload.approver_user_id is not None:
        await require_workspace_member(session, workspace_id, payload.approver_user_id)
    validate_policy_dates(payload.effective_date, payload.expiry_date)

    policy = BusinessPolicy(
        workspace_id=workspace_id,
        collection_id=payload.collection_id,
        document_id=document.id,
        title=payload.title.strip(),
        description=(payload.description or "").strip() or None,
        owner_user_id=owner_id,
        approver_user_id=payload.approver_user_id,
        status=POLICY_STATUS_DRAFT,
        version_label=payload.version_label.strip(),
        effective_date=payload.effective_date,
        expiry_date=payload.expiry_date,
        created_by_user_id=membership.user_id,
    )
    session.add(policy)
    await session.flush()
    version = PolicyVersion(
        workspace_id=workspace_id,
        policy_id=policy.id,
        version_label=policy.version_label,
        document_id=document.id,
        document_version_id=await latest_document_version_id(
            session, workspace_id, document.id
        ),
        change_summary=(payload.change_summary or "").strip() or None,
        effective_date=policy.effective_date,
        expiry_date=policy.expiry_date,
        status=POLICY_STATUS_DRAFT,
        created_by_user_id=membership.user_id,
    )
    session.add(version)
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="policy.created",
        resource_type="business_policy",
        resource_id=str(policy.id),
        metadata={
            "document_id": str(document.id),
            "title": policy.title,
            "collection_id": str(payload.collection_id) if payload.collection_id else None,
            "owner_user_id": str(owner_id),
            "approver_user_id": (
                str(payload.approver_user_id) if payload.approver_user_id else None
            ),
        },
    )
    await session.commit()
    collections, users, docs, counts = await _context_maps(
        session, workspace_id, [policy], membership.user_id
    )
    return _serialize_policy(policy, collections, users, docs, counts)


@router.get("/policies/{policy_id}")
async def get_policy(
    workspace_id: uuid.UUID,
    policy_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    policy = await get_readable_policy(session, workspace_id, policy_id, membership.user_id)
    collections, users, docs, counts = await _context_maps(
        session, workspace_id, [policy], membership.user_id
    )
    item = _serialize_policy(policy, collections, users, docs, counts)
    versions = (
        await session.execute(
            select(PolicyVersion)
            .where(
                PolicyVersion.workspace_id == workspace_id,
                PolicyVersion.policy_id == policy.id,
            )
            .order_by(PolicyVersion.created_at.desc())
        )
    ).scalars().all()
    user_ids = {
        uid
        for v in versions
        for uid in (v.approved_by_user_id, v.created_by_user_id)
        if uid is not None
    }
    names = await _user_names(session, user_ids)
    version_docs = await _readable_doc_titles(
        session, workspace_id, membership.user_id, {v.document_id for v in versions}
    )
    item["versions"] = [_serialize_version(v, version_docs, names) for v in versions]
    return item


@router.patch("/policies/{policy_id}")
async def update_policy(
    workspace_id: uuid.UUID,
    policy_id: uuid.UUID,
    payload: PolicyUpdateRequest,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    policy = await get_readable_policy(session, workspace_id, policy_id, membership.user_id)
    if not can_edit_policy(policy, membership.user_id, membership):
        raise HTTPException(
            status_code=403,
            detail="Only the policy owner, creator or a workspace administrator can edit it.",
        )
    fields = payload.model_fields_set
    if "title" in fields and payload.title is not None:
        policy.title = payload.title.strip()
    if "description" in fields:
        policy.description = (payload.description or "").strip() or None
    if "collection_id" in fields:
        if payload.collection_id is not None:
            await _require_collection(session, workspace_id, payload.collection_id)
        policy.collection_id = payload.collection_id
    if "owner_user_id" in fields:
        if payload.owner_user_id is not None:
            await require_workspace_member(session, workspace_id, payload.owner_user_id)
        policy.owner_user_id = payload.owner_user_id
    if "approver_user_id" in fields:
        if payload.approver_user_id is not None:
            await require_workspace_member(session, workspace_id, payload.approver_user_id)
        policy.approver_user_id = payload.approver_user_id

    new_effective = (
        payload.effective_date if "effective_date" in fields else policy.effective_date
    )
    new_expiry = payload.expiry_date if "expiry_date" in fields else policy.expiry_date
    validate_policy_dates(new_effective, new_expiry)
    policy.effective_date = new_effective
    policy.expiry_date = new_expiry
    policy.updated_at = datetime.now(UTC)

    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="policy.updated",
        resource_type="business_policy",
        resource_id=str(policy.id),
        metadata={"fields": sorted(fields)},
    )
    await session.commit()
    collections, users, docs, counts = await _context_maps(
        session, workspace_id, [policy], membership.user_id
    )
    return _serialize_policy(policy, collections, users, docs, counts)


@router.post("/policies/{policy_id}/transition")
async def transition_policy(
    workspace_id: uuid.UUID,
    policy_id: uuid.UUID,
    payload: PolicyTransitionRequest,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    policy = await get_readable_policy(session, workspace_id, policy_id, membership.user_id)
    now = datetime.now(UTC)
    version = await current_policy_version(session, workspace_id, policy)
    action = payload.action
    event_type = "policy.updated"

    if action == "submit":
        if policy.status != POLICY_STATUS_DRAFT:
            raise HTTPException(status_code=400, detail="Only draft policies can be submitted.")
        if not can_edit_policy(policy, membership.user_id, membership):
            raise HTTPException(
                status_code=403, detail="Only the policy owner or an administrator can submit it."
            )
        policy.status = POLICY_STATUS_UNDER_REVIEW
        if version is not None:
            version.status = POLICY_STATUS_UNDER_REVIEW
        event_type = "policy.submitted"
    elif action == "return_to_draft":
        if policy.status != POLICY_STATUS_UNDER_REVIEW:
            raise HTTPException(
                status_code=400, detail="Only policies under review can be returned to draft."
            )
        if not can_approve_policy(
            policy, membership.user_id, membership
        ) and not can_edit_policy(policy, membership.user_id, membership):
            raise HTTPException(
                status_code=403,
                detail="Only the approver, owner or an administrator can return it.",
            )
        policy.status = POLICY_STATUS_DRAFT
        if version is not None:
            version.status = POLICY_STATUS_DRAFT
        event_type = "policy.returned_to_draft"
    elif action == "approve":
        if policy.status != POLICY_STATUS_UNDER_REVIEW:
            raise HTTPException(
                status_code=400, detail="Only policies under review can be approved."
            )
        if policy.approver_user_id is None:
            raise HTTPException(
                status_code=400, detail="Assign an approver before approving this policy."
            )
        if not can_approve_policy(policy, membership.user_id, membership):
            raise HTTPException(
                status_code=403,
                detail="Only the designated approver or a workspace administrator can approve it.",
            )
        policy.status = POLICY_STATUS_APPROVED
        if version is not None:
            version.status = POLICY_STATUS_APPROVED
            version.approved_by_user_id = membership.user_id
        event_type = "policy.approved"
    elif action == "publish":
        if policy.status != POLICY_STATUS_APPROVED:
            raise HTTPException(
                status_code=400, detail="Only approved policies can be published."
            )
        if not can_edit_policy(policy, membership.user_id, membership):
            raise HTTPException(
                status_code=403,
                detail="Only the policy owner or an administrator can publish it.",
            )
        policy.status = POLICY_STATUS_PUBLISHED
        policy.published_at = now
        if version is not None:
            await session.execute(
                update(PolicyVersion)
                .where(
                    PolicyVersion.workspace_id == workspace_id,
                    PolicyVersion.policy_id == policy.id,
                    PolicyVersion.id != version.id,
                    PolicyVersion.status == POLICY_STATUS_PUBLISHED,
                )
                .values(status=POLICY_STATUS_SUPERSEDED)
            )
            version.status = POLICY_STATUS_PUBLISHED
            version.published_at = now
            if version.approved_by_user_id is None:
                version.approved_by_user_id = policy.approver_user_id
        event_type = "policy.published"
    elif action == "supersede":
        if policy.status != POLICY_STATUS_PUBLISHED:
            raise HTTPException(
                status_code=400, detail="Only published policies can be marked superseded."
            )
        if not can_edit_policy(policy, membership.user_id, membership):
            raise HTTPException(
                status_code=403,
                detail="Only the policy owner or an administrator can supersede it.",
            )
        policy.status = POLICY_STATUS_SUPERSEDED
        if version is not None:
            version.status = POLICY_STATUS_SUPERSEDED
        event_type = "policy.superseded"
    elif action == "withdraw":
        if policy.status == POLICY_STATUS_WITHDRAWN:
            raise HTTPException(status_code=400, detail="Policy is already withdrawn.")
        if not can_edit_policy(policy, membership.user_id, membership):
            raise HTTPException(
                status_code=403,
                detail="Only the policy owner or an administrator can withdraw it.",
            )
        policy.status = POLICY_STATUS_WITHDRAWN
        if version is not None:
            version.status = POLICY_STATUS_WITHDRAWN
        event_type = "policy.withdrawn"
    else:  # pragma: no cover - Pydantic Literal already validates the value
        raise HTTPException(status_code=400, detail="Unsupported policy action.")

    if payload.note is not None:
        policy.review_note = payload.note.strip() or None
    policy.updated_at = now
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type=event_type,
        resource_type="business_policy",
        resource_id=str(policy.id),
        metadata={
            "action": action,
            "status": policy.status,
            "version_label": policy.version_label,
        },
    )
    await session.commit()
    collections, users, docs, counts = await _context_maps(
        session, workspace_id, [policy], membership.user_id
    )
    return _serialize_policy(policy, collections, users, docs, counts)


# -- Policy versions ---------------------------------------------------------------------


@router.post("/policies/{policy_id}/versions", status_code=201)
async def add_policy_version(
    workspace_id: uuid.UUID,
    policy_id: uuid.UUID,
    payload: PolicyVersionCreateRequest,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    policy = await get_readable_policy(session, workspace_id, policy_id, membership.user_id)
    if not can_edit_policy(policy, membership.user_id, membership):
        raise HTTPException(
            status_code=403,
            detail="Only the policy owner, creator or a workspace administrator can add versions.",
        )
    document = await get_accessible_document(
        session, workspace_id, payload.document_id, membership.user_id
    )
    new_effective = (
        payload.effective_date if payload.effective_date is not None else policy.effective_date
    )
    new_expiry = payload.expiry_date if payload.expiry_date is not None else policy.expiry_date
    validate_policy_dates(new_effective, new_expiry)

    version = PolicyVersion(
        workspace_id=workspace_id,
        policy_id=policy.id,
        version_label=payload.version_label.strip(),
        document_id=document.id,
        document_version_id=await latest_document_version_id(
            session, workspace_id, document.id
        ),
        change_summary=(payload.change_summary or "").strip() or None,
        effective_date=new_effective,
        expiry_date=new_expiry,
        status=POLICY_STATUS_DRAFT,
        created_by_user_id=membership.user_id,
    )
    session.add(version)

    policy.document_id = document.id
    policy.version_label = version.version_label
    policy.effective_date = new_effective
    policy.expiry_date = new_expiry
    policy.status = POLICY_STATUS_DRAFT
    policy.published_at = None
    policy.review_note = None
    policy.updated_at = datetime.now(UTC)

    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="policy.version_added",
        resource_type="business_policy",
        resource_id=str(policy.id),
        metadata={
            "version_label": version.version_label,
            "document_id": str(document.id),
        },
    )
    await session.commit()
    await session.refresh(version)
    names = await _user_names(
        session,
        {uid for uid in (version.approved_by_user_id, version.created_by_user_id) if uid},
    )
    docs = await _readable_doc_titles(
        session, workspace_id, membership.user_id, {version.document_id}
    )
    return _serialize_version(version, docs, names)


@router.get("/policies/{policy_id}/versions")
async def list_policy_versions(
    workspace_id: uuid.UUID,
    policy_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    policy = await get_readable_policy(session, workspace_id, policy_id, membership.user_id)
    versions = (
        await session.execute(
            select(PolicyVersion)
            .where(
                PolicyVersion.workspace_id == workspace_id,
                PolicyVersion.policy_id == policy.id,
            )
            .order_by(PolicyVersion.created_at.desc())
        )
    ).scalars().all()
    names = await _user_names(
        session,
        {
            uid
            for v in versions
            for uid in (v.approved_by_user_id, v.created_by_user_id)
            if uid is not None
        },
    )
    docs = await _readable_doc_titles(
        session, workspace_id, membership.user_id, {v.document_id for v in versions}
    )
    return [_serialize_version(v, docs, names) for v in versions]


@router.get("/policies/{policy_id}/versions/compare")
async def compare_policy_versions(
    workspace_id: uuid.UUID,
    policy_id: uuid.UUID,
    from_version_id: uuid.UUID = Query(...),
    to_version_id: uuid.UUID = Query(...),
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    policy = await get_readable_policy(session, workspace_id, policy_id, membership.user_id)
    if from_version_id == to_version_id:
        raise HTTPException(status_code=400, detail="Choose two different versions to compare.")
    versions = (
        await session.execute(
            select(PolicyVersion).where(
                PolicyVersion.workspace_id == workspace_id,
                PolicyVersion.policy_id == policy.id,
                PolicyVersion.id.in_([from_version_id, to_version_id]),
            )
        )
    ).scalars().all()
    by_id = {v.id: v for v in versions}
    from_version = by_id.get(from_version_id)
    to_version = by_id.get(to_version_id)
    if from_version is None or to_version is None:
        raise HTTPException(status_code=404, detail="Policy version not found.")

    # Re-check access to BOTH source documents; a private earlier draft must not leak.
    from_doc = await get_accessible_document(
        session, workspace_id, from_version.document_id, membership.user_id
    )
    to_doc = await get_accessible_document(
        session, workspace_id, to_version.document_id, membership.user_id
    )

    from_text = await version_text(session, workspace_id, from_version)
    to_text = await version_text(session, workspace_id, to_version)
    diff, added, removed, truncated = build_policy_diff(from_text, to_text)
    return {
        "policy_id": str(policy.id),
        "from_version": {
            "id": str(from_version.id),
            "version_label": from_version.version_label,
            "document_id": str(from_doc.id),
            "document_title": from_doc.title,
            "status": from_version.status,
            "created_at": from_version.created_at.isoformat(),
        },
        "to_version": {
            "id": str(to_version.id),
            "version_label": to_version.version_label,
            "document_id": str(to_doc.id),
            "document_title": to_doc.title,
            "status": to_version.status,
            "created_at": to_version.created_at.isoformat(),
        },
        "added_lines": added,
        "removed_lines": removed,
        "truncated": truncated,
        "diff": [{"kind": line.kind, "text": line.text} for line in diff],
    }


__all__ = ["router"]
