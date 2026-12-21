"""Workspace membership, groups, document sharing and visibility routes (access control)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_workspace
from app.db.session import get_db_session
from app.models.access import DocumentShare, WorkspaceGroup, WorkspaceGroupMember
from app.models.workspace import User, WorkspaceMembership
from app.services.access_service import (
    VISIBILITY_WORKSPACE,
    record_audit_event,
    require_document_owner,
)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["access"])


class AddMemberRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: Literal["owner", "editor", "viewer"] = "editor"


class UpdateMemberRoleRequest(BaseModel):
    role: Literal["owner", "editor", "viewer"]


class CreateGroupRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class AddGroupMemberRequest(BaseModel):
    user_id: uuid.UUID | None = None
    email: str | None = Field(default=None, max_length=320)


class ShareDocumentRequest(BaseModel):
    user_id: uuid.UUID | None = None
    group_id: uuid.UUID | None = None


class UpdateVisibilityRequest(BaseModel):
    visibility: Literal["private", "workspace"]


def _normalize_email(value: str) -> str:
    return value.strip().lower()


# ---------------------------------------------------------------------------
# Workspace members
# ---------------------------------------------------------------------------


@router.get("/members")
async def list_workspace_members(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(WorkspaceMembership, User)
            .join(User, User.id == WorkspaceMembership.user_id)
            .where(WorkspaceMembership.workspace_id == workspace_id)
            .order_by(User.full_name.asc())
        )
    ).all()
    return [
        {
            "user_id": str(usr.id),
            "email": usr.email,
            "full_name": usr.full_name,
            "role": mem.role,
            "joined_at": mem.created_at.isoformat(),
            "is_self": usr.id == membership.user_id,
        }
        for mem, usr in rows
    ]


@router.post("/members", status_code=201)
async def add_workspace_member(
    workspace_id: uuid.UUID,
    payload: AddMemberRequest,
    membership: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    email = _normalize_email(payload.email)
    user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=404, detail="No active Synaptix account matches that email."
        )
    existing = (
        await session.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="User is already a member of this workspace.")
    new_member = WorkspaceMembership(
        workspace_id=workspace_id, user_id=user.id, role=payload.role
    )
    session.add(new_member)
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="workspace.member_added",
        resource_type="user",
        resource_id=str(user.id),
        metadata={"email": user.email, "role": payload.role},
    )
    await session.commit()
    return {
        "user_id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "role": new_member.role,
        "is_self": user.id == membership.user_id,
    }


@router.patch("/members/{user_id}")
async def update_workspace_member_role(
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: UpdateMemberRoleRequest,
    membership: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    target = (
        await session.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=404, detail="Workspace member not found.")
    if target.role == "owner" and payload.role != "owner":
        owner_count = (
            await session.execute(
                select(func.count(WorkspaceMembership.id)).where(
                    WorkspaceMembership.workspace_id == workspace_id,
                    WorkspaceMembership.role == "owner",
                )
            )
        ).scalar_one()
        if int(owner_count) <= 1:
            raise HTTPException(
                status_code=409, detail="Workspace must keep at least one owner (administrator)."
            )
    target.role = payload.role
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="workspace.member_role_changed",
        resource_type="user",
        resource_id=str(user_id),
        metadata={"role": payload.role},
    )
    await session.commit()
    return {"user_id": str(user_id), "role": target.role}


@router.delete("/members/{user_id}")
async def remove_workspace_member(
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    target = (
        await session.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=404, detail="Workspace member not found.")
    if target.role == "owner":
        owner_count = (
            await session.execute(
                select(func.count(WorkspaceMembership.id)).where(
                    WorkspaceMembership.workspace_id == workspace_id,
                    WorkspaceMembership.role == "owner",
                )
            )
        ).scalar_one()
        if int(owner_count) <= 1:
            raise HTTPException(
                status_code=409, detail="Workspace must keep at least one owner (administrator)."
            )

    # Immediate revocation: withdraw direct shares and group memberships for this workspace.
    await session.execute(
        delete(DocumentShare).where(
            DocumentShare.workspace_id == workspace_id,
            DocumentShare.grantee_user_id == user_id,
        )
    )
    await session.execute(
        delete(WorkspaceGroupMember).where(
            WorkspaceGroupMember.workspace_id == workspace_id,
            WorkspaceGroupMember.user_id == user_id,
        )
    )
    await session.delete(target)
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="workspace.member_removed",
        resource_type="user",
        resource_id=str(user_id),
        metadata={"revoked_shares": True},
    )
    await session.commit()
    return {"status": "removed"}


# ---------------------------------------------------------------------------
# Workspace sharing groups
# ---------------------------------------------------------------------------


def _serialize_group(
    group: WorkspaceGroup, members: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "id": str(group.id),
        "name": group.name,
        "created_at": group.created_at.isoformat(),
        "members": members,
    }


@router.get("/groups")
async def list_groups(
    workspace_id: uuid.UUID,
    _m: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    groups = (
        (
            await session.execute(
                select(WorkspaceGroup)
                .where(WorkspaceGroup.workspace_id == workspace_id)
                .order_by(WorkspaceGroup.name.asc())
            )
        )
        .scalars()
        .all()
    )
    if not groups:
        return []
    member_rows = (
        await session.execute(
            select(WorkspaceGroupMember, User)
            .join(User, User.id == WorkspaceGroupMember.user_id)
            .where(WorkspaceGroupMember.workspace_id == workspace_id)
            .order_by(User.full_name.asc())
        )
    ).all()
    by_group: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for gm, usr in member_rows:
        by_group.setdefault(gm.group_id, []).append(
            {"user_id": str(usr.id), "email": usr.email, "full_name": usr.full_name}
        )
    return [_serialize_group(g, by_group.get(g.id, [])) for g in groups]


@router.post("/groups", status_code=201)
async def create_group(
    workspace_id: uuid.UUID,
    payload: CreateGroupRequest,
    membership: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    name = payload.name.strip()
    existing = (
        await session.execute(
            select(WorkspaceGroup).where(
                WorkspaceGroup.workspace_id == workspace_id,
                func.lower(WorkspaceGroup.name) == name.lower(),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="A group with this name already exists.")
    group = WorkspaceGroup(
        workspace_id=workspace_id, name=name, created_by_user_id=membership.user_id
    )
    session.add(group)
    await session.flush()
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="workspace.group_created",
        resource_type="group",
        resource_id=str(group.id),
        metadata={"name": name},
    )
    await session.commit()
    await session.refresh(group)
    return _serialize_group(group, [])


@router.delete("/groups/{group_id}")
async def delete_group(
    workspace_id: uuid.UUID,
    group_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    group = (
        await session.execute(
            select(WorkspaceGroup).where(
                WorkspaceGroup.id == group_id, WorkspaceGroup.workspace_id == workspace_id
            )
        )
    ).scalar_one_or_none()
    if group is None:
        raise HTTPException(status_code=404, detail="Group not found.")
    await session.execute(
        delete(DocumentShare).where(
            DocumentShare.workspace_id == workspace_id,
            DocumentShare.grantee_group_id == group_id,
        )
    )
    await session.execute(
        delete(WorkspaceGroupMember).where(
            WorkspaceGroupMember.workspace_id == workspace_id,
            WorkspaceGroupMember.group_id == group_id,
        )
    )
    await session.delete(group)
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="workspace.group_deleted",
        resource_type="group",
        resource_id=str(group_id),
    )
    await session.commit()
    return {"status": "deleted"}


@router.post("/groups/{group_id}/members", status_code=201)
async def add_group_member(
    workspace_id: uuid.UUID,
    group_id: uuid.UUID,
    payload: AddGroupMemberRequest,
    membership: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    group = (
        await session.execute(
            select(WorkspaceGroup).where(
                WorkspaceGroup.id == group_id, WorkspaceGroup.workspace_id == workspace_id
            )
        )
    ).scalar_one_or_none()
    if group is None:
        raise HTTPException(status_code=404, detail="Group not found.")

    user: User | None = None
    if payload.user_id is not None:
        user = (
            await session.execute(
                select(User)
                .join(WorkspaceMembership, WorkspaceMembership.user_id == User.id)
                .where(
                    User.id == payload.user_id,
                    WorkspaceMembership.workspace_id == workspace_id,
                    User.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
    elif payload.email:
        email = _normalize_email(payload.email)
        user = (
            await session.execute(
                select(User)
                .join(WorkspaceMembership, WorkspaceMembership.user_id == User.id)
                .where(
                    User.email == email,
                    WorkspaceMembership.workspace_id == workspace_id,
                    User.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
    else:
        raise HTTPException(status_code=400, detail="Provide user_id or email.")
    if user is None:
        raise HTTPException(status_code=404, detail="Workspace member not found.")

    existing = (
        await session.execute(
            select(WorkspaceGroupMember).where(
                WorkspaceGroupMember.group_id == group_id,
                WorkspaceGroupMember.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="User is already in this group.")

    session.add(
        WorkspaceGroupMember(
            workspace_id=workspace_id,
            group_id=group_id,
            user_id=user.id,
            added_by_user_id=membership.user_id,
        )
    )
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="workspace.group_member_added",
        resource_type="group",
        resource_id=str(group_id),
        metadata={"user_id": str(user.id), "email": user.email},
    )
    await session.commit()
    return {
        "group_id": str(group_id),
        "user_id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
    }


@router.delete("/groups/{group_id}/members/{user_id}")
async def remove_group_member(
    workspace_id: uuid.UUID,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    result = await session.execute(
        delete(WorkspaceGroupMember).where(
            WorkspaceGroupMember.workspace_id == workspace_id,
            WorkspaceGroupMember.group_id == group_id,
            WorkspaceGroupMember.user_id == user_id,
        )
    )
    if not int(getattr(result, "rowcount", 0) or 0):
        raise HTTPException(status_code=404, detail="Group member not found.")
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="workspace.group_member_removed",
        resource_type="group",
        resource_id=str(group_id),
        metadata={"user_id": str(user_id)},
    )
    await session.commit()
    return {"status": "removed"}


# ---------------------------------------------------------------------------
# Document sharing and visibility (owner only)
# ---------------------------------------------------------------------------


async def _serialize_shares(
    session: AsyncSession, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> list[dict[str, Any]]:
    shares = (
        (
            await session.execute(
                select(DocumentShare)
                .where(
                    DocumentShare.workspace_id == workspace_id,
                    DocumentShare.document_id == document_id,
                )
                .order_by(DocumentShare.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    if not shares:
        return []
    user_ids = {s.grantee_user_id for s in shares if s.grantee_user_id is not None}
    group_ids = {s.grantee_group_id for s in shares if s.grantee_group_id is not None}
    users: dict[uuid.UUID, User] = {}
    if user_ids:
        user_rows = (
            (await session.execute(select(User).where(User.id.in_(user_ids)))).scalars().all()
        )
        users = {u.id: u for u in user_rows}
    groups: dict[uuid.UUID, WorkspaceGroup] = {}
    if group_ids:
        group_rows = (
            (await session.execute(select(WorkspaceGroup).where(WorkspaceGroup.id.in_(group_ids))))
            .scalars()
            .all()
        )
        groups = {g.id: g for g in group_rows}

    out: list[dict[str, Any]] = []
    for share in shares:
        if share.grantee_user_id is not None:
            usr = users.get(share.grantee_user_id)
            out.append(
                {
                    "id": str(share.id),
                    "grantee_type": "user",
                    "grantee_id": str(share.grantee_user_id),
                    "user_id": str(share.grantee_user_id),
                    "email": usr.email if usr else None,
                    "full_name": usr.full_name if usr else None,
                    "group_id": None,
                    "group_name": None,
                    "created_at": share.created_at.isoformat(),
                }
            )
        else:
            grp = groups.get(share.grantee_group_id) if share.grantee_group_id else None
            out.append(
                {
                    "id": str(share.id),
                    "grantee_type": "group",
                    "grantee_id": str(share.grantee_group_id),
                    "user_id": None,
                    "email": None,
                    "full_name": None,
                    "group_id": str(share.grantee_group_id),
                    "group_name": grp.name if grp else None,
                    "created_at": share.created_at.isoformat(),
                }
            )
    return out


@router.get("/documents/{document_id}/shares")
async def list_document_shares(
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    doc = await require_document_owner(session, workspace_id, document_id, membership)
    owner = (
        await session.get(User, doc.owner_user_id) if doc.owner_user_id is not None else None
    )
    return {
        "document_id": str(doc.id),
        "owner_user_id": str(doc.owner_user_id) if doc.owner_user_id else None,
        "owner_name": owner.full_name if owner else None,
        "owner_email": owner.email if owner else None,
        "visibility": doc.visibility,
        "can_manage": True,
        "current_user_id": str(membership.user_id),
        "shares": await _serialize_shares(session, workspace_id, document_id),
    }


@router.post("/documents/{document_id}/shares", status_code=201)
async def create_document_share(
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    payload: ShareDocumentRequest,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    if (payload.user_id is None) == (payload.group_id is None):
        raise HTTPException(status_code=400, detail="Provide exactly one of user_id or group_id.")
    await require_document_owner(session, workspace_id, document_id, membership)

    if payload.user_id is not None:
        grantee_member = (
            await session.execute(
                select(WorkspaceMembership).where(
                    WorkspaceMembership.workspace_id == workspace_id,
                    WorkspaceMembership.user_id == payload.user_id,
                )
            )
        ).scalar_one_or_none()
        if grantee_member is None:
            raise HTTPException(status_code=404, detail="Workspace member not found.")
        existing = (
            await session.execute(
                select(DocumentShare).where(
                    DocumentShare.document_id == document_id,
                    DocumentShare.grantee_user_id == payload.user_id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            shares = await _serialize_shares(session, workspace_id, document_id)
            return next(s for s in shares if s["id"] == str(existing.id))
    else:
        group = (
            await session.execute(
                select(WorkspaceGroup).where(
                    WorkspaceGroup.id == payload.group_id,
                    WorkspaceGroup.workspace_id == workspace_id,
                )
            )
        ).scalar_one_or_none()
        if group is None:
            raise HTTPException(status_code=404, detail="Group not found.")
        existing = (
            await session.execute(
                select(DocumentShare).where(
                    DocumentShare.document_id == document_id,
                    DocumentShare.grantee_group_id == payload.group_id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            shares = await _serialize_shares(session, workspace_id, document_id)
            return next(s for s in shares if s["id"] == str(existing.id))

    share = DocumentShare(
        workspace_id=workspace_id,
        document_id=document_id,
        grantee_user_id=payload.user_id,
        grantee_group_id=payload.group_id,
        granted_by_user_id=membership.user_id,
    )
    session.add(share)
    await session.flush()
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="document.shared",
        resource_type="document",
        resource_id=str(document_id),
        metadata={
            "grantee_type": "user" if payload.user_id else "group",
            "grantee_id": str(payload.user_id or payload.group_id),
            "share_id": str(share.id),
        },
    )
    await session.commit()
    shares = await _serialize_shares(session, workspace_id, document_id)
    return next(s for s in shares if s["id"] == str(share.id))


@router.delete("/documents/{document_id}/shares/{share_id}")
async def revoke_document_share(
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    share_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    await require_document_owner(session, workspace_id, document_id, membership)
    share = (
        await session.execute(
            select(DocumentShare).where(
                DocumentShare.id == share_id,
                DocumentShare.document_id == document_id,
                DocumentShare.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if share is None:
        raise HTTPException(status_code=404, detail="Share not found.")
    grantee_type = "user" if share.grantee_user_id else "group"
    grantee_id = str(share.grantee_user_id or share.grantee_group_id)
    await session.delete(share)
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="document.share_revoked",
        resource_type="document",
        resource_id=str(document_id),
        metadata={
            "grantee_type": grantee_type,
            "grantee_id": grantee_id,
            "share_id": str(share_id),
        },
    )
    await session.commit()
    return {"status": "revoked"}


@router.patch("/documents/{document_id}/visibility")
async def update_document_visibility(
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    payload: UpdateVisibilityRequest,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    doc = await require_document_owner(session, workspace_id, document_id, membership)
    previous = doc.visibility
    doc.visibility = payload.visibility
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="document.visibility_changed",
        resource_type="document",
        resource_id=str(document_id),
        metadata={
            "from": previous,
            "to": payload.visibility,
            "published_to_workspace": payload.visibility == VISIBILITY_WORKSPACE,
        },
    )
    await session.commit()
    return {"document_id": str(document_id), "visibility": doc.visibility}
