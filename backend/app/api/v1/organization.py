"""Dynamic role & organisation engine and cross-role collaboration routes.

All management endpoints enforce explicit backend permissions from `permission_service`.
Document visibility is never expanded by roles or job titles: `access_service` remains the
sole authority for reading files, citations, downloads and AI retrieval.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_workspace
from app.db.session import get_db_session
from app.models.document import Document
from app.models.organization import (
    TASK_STATUSES,
    TASK_TYPES,
    TEAM_KINDS,
    CollaborationTask,
    Department,
    JobTitle,
    Notification,
    Role,
    RoleAssignment,
    TaskComment,
    Team,
    TeamMember,
)
from app.models.workspace import User, Workspace, WorkspaceMembership
from app.services.access_service import (
    get_accessible_document,
    readable_documents_filter,
    record_audit_event,
)
from app.services.permission_service import (
    PERMISSION_CATALOGUE,
    assignment_is_active,
    effective_permissions_for_user,
    ensure_default_roles,
    require_permission,
    role_permissions_with_inheritance,
    utc_today,
    validate_permissions,
)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["organization"])


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    parent_department_id: uuid.UUID | None = None


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    parent_department_id: uuid.UUID | None = None


class TeamCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    kind: Literal["team", "project", "lab", "department"] = "team"
    description: str | None = Field(default=None, max_length=2000)
    department_id: uuid.UUID | None = None


class TeamUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    kind: Literal["team", "project", "lab", "department"] | None = None
    description: str | None = Field(default=None, max_length=2000)
    department_id: uuid.UUID | None = None


class TeamMemberAdd(BaseModel):
    user_id: uuid.UUID | None = None
    email: str | None = Field(default=None, max_length=320)
    role_label: str | None = Field(default=None, max_length=120)


class JobTitleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)


class RoleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    permissions: list[str] = Field(default_factory=list)
    inherits_role_id: uuid.UUID | None = None


class RoleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    permissions: list[str] | None = None
    inherits_role_id: uuid.UUID | None = None


class RoleAssignmentCreate(BaseModel):
    user_id: uuid.UUID
    role_id: uuid.UUID
    department_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None
    job_title_id: uuid.UUID | None = None
    manager_user_id: uuid.UUID | None = None
    start_date: date | None = None
    end_date: date | None = None


class RoleAssignmentUpdate(BaseModel):
    role_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None
    job_title_id: uuid.UUID | None = None
    manager_user_id: uuid.UUID | None = None
    start_date: date | None = None
    end_date: date | None = None
    clear_department: bool = False
    clear_team: bool = False
    clear_job_title: bool = False
    clear_manager: bool = False


class TaskCreate(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    task_type: Literal["task", "review", "approval"] = "task"
    assignee_user_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    due_date: date | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    task_type: Literal["task", "review", "approval"] | None = None
    status: Literal["open", "in_review", "approved", "changes_requested", "completed"] | None = None
    assignee_user_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None
    due_date: date | None = None
    decision_note: str | None = Field(default=None, max_length=2000)


class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")[:80] or "role"


async def _get_workspace(session: AsyncSession, workspace_id: uuid.UUID) -> Workspace:
    workspace = await session.get(Workspace, workspace_id)
    if workspace is None:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return workspace


async def _member_directory(session: AsyncSession, workspace_id: uuid.UUID) -> list[dict[str, Any]]:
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
        }
        for mem, usr in rows
    ]


async def _membership_for(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> WorkspaceMembership | None:
    return (
        await session.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user_id,
            )
        )
    ).scalar_one_or_none()


async def _require_member(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID, label: str = "User"
) -> WorkspaceMembership:
    membership = await _membership_for(session, workspace_id, user_id)
    if membership is None:
        raise HTTPException(status_code=400, detail=f"{label} is not a member of this workspace.")
    return membership


async def _has_any(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership,
    permissions: set[str],
    required: set[str],
) -> bool:
    if permissions & required:
        return True
    perms, _, _ = await effective_permissions_for_user(
        session, workspace_id, membership.user_id, membership
    )
    return bool(perms & required)


async def _active_department_team_ids(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[set[uuid.UUID], set[uuid.UUID]]:
    dept_ids: set[uuid.UUID] = set()
    team_ids: set[uuid.UUID] = set()
    assignments = (
        (
            await session.execute(
                select(RoleAssignment).where(
                    RoleAssignment.workspace_id == workspace_id,
                    RoleAssignment.user_id == user_id,
                )
            )
        )
        .scalars()
        .all()
    )
    today = utc_today()
    for assignment in assignments:
        if not assignment_is_active(assignment, today):
            continue
        if assignment.department_id:
            dept_ids.add(assignment.department_id)
        if assignment.team_id:
            team_ids.add(assignment.team_id)
    member_teams = (
        (
            await session.execute(
                select(TeamMember.team_id).where(
                    TeamMember.workspace_id == workspace_id,
                    TeamMember.user_id == user_id,
                )
            )
        )
        .scalars()
        .all()
    )
    team_ids.update(member_teams)
    return dept_ids, team_ids


async def _notify(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID | None,
    title: str,
    body: str | None,
    link_path: str,
) -> None:
    if user_id is None:
        return
    session.add(
        Notification(
            workspace_id=workspace_id,
            user_id=user_id,
            title=title[:255],
            body=body,
            link_path=link_path,
        )
    )


# ---------------------------------------------------------------------------
# Access context
# ---------------------------------------------------------------------------


@router.get("/access-context")
async def get_access_context(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Return workspace type, effective permissions, org structure, roles and assignments."""
    workspace = await _get_workspace(session, workspace_id)
    await ensure_default_roles(session, workspace)
    permissions, _active_assignments, assigned_roles = await effective_permissions_for_user(
        session, workspace_id, membership.user_id, membership
    )

    members = await _member_directory(session, workspace_id)
    users_by_id = {m["user_id"]: m for m in members}

    departments = (
        (
            await session.execute(
                select(Department)
                .where(Department.workspace_id == workspace_id)
                .order_by(Department.name.asc())
            )
        )
        .scalars()
        .all()
    )
    dept_by_id = {d.id: d for d in departments}

    teams = (
        (
            await session.execute(
                select(Team).where(Team.workspace_id == workspace_id).order_by(Team.name.asc())
            )
        )
        .scalars()
        .all()
    )
    team_by_id = {t.id: t for t in teams}
    team_members = (
        (
            await session.execute(
                select(TeamMember)
                .where(TeamMember.workspace_id == workspace_id)
                .order_by(TeamMember.created_at.asc())
            )
        )
        .scalars()
        .all()
    )

    job_titles = (
        (
            await session.execute(
                select(JobTitle)
                .where(JobTitle.workspace_id == workspace_id)
                .order_by(JobTitle.name.asc())
            )
        )
        .scalars()
        .all()
    )
    title_by_id = {j.id: j for j in job_titles}

    roles = (
        (
            await session.execute(
                select(Role)
                .where(Role.workspace_id == workspace_id)
                .order_by(Role.is_system.desc(), Role.name.asc())
            )
        )
        .scalars()
        .all()
    )
    role_by_id = {r.id: r for r in roles}

    all_assignments = (
        (
            await session.execute(
                select(RoleAssignment)
                .where(RoleAssignment.workspace_id == workspace_id)
                .order_by(RoleAssignment.created_at.asc())
            )
        )
        .scalars()
        .all()
    )

    serialized_assignments: list[dict[str, Any]] = []
    for assignment in all_assignments:
        role = role_by_id.get(assignment.role_id)
        dept = dept_by_id.get(assignment.department_id) if assignment.department_id else None
        team = team_by_id.get(assignment.team_id) if assignment.team_id else None
        title = title_by_id.get(assignment.job_title_id) if assignment.job_title_id else None
        manager = (
            users_by_id.get(str(assignment.manager_user_id)) if assignment.manager_user_id else None
        )
        user_info = users_by_id.get(str(assignment.user_id), {})
        serialized_assignments.append(
            {
                "id": str(assignment.id),
                "user_id": str(assignment.user_id),
                "user_name": user_info.get("full_name", ""),
                "user_email": user_info.get("email", ""),
                "role_id": str(assignment.role_id),
                "role_name": role.name if role else "",
                "department_id": str(assignment.department_id)
                if assignment.department_id
                else None,
                "department_name": dept.name if dept else None,
                "team_id": str(assignment.team_id) if assignment.team_id else None,
                "team_name": team.name if team else None,
                "job_title_id": str(assignment.job_title_id) if assignment.job_title_id else None,
                "job_title_name": title.name if title else None,
                "manager_user_id": str(assignment.manager_user_id)
                if assignment.manager_user_id
                else None,
                "manager_name": manager.get("full_name") if manager else None,
                "start_date": assignment.start_date.isoformat() if assignment.start_date else None,
                "end_date": assignment.end_date.isoformat() if assignment.end_date else None,
                "is_active": assignment_is_active(assignment),
                "is_self": assignment.user_id == membership.user_id,
            }
        )

    roles_payload: list[dict[str, Any]] = []
    for role in roles:
        resolved = await role_permissions_with_inheritance(session, role)
        parent = role_by_id.get(role.inherits_role_id) if role.inherits_role_id else None
        roles_payload.append(
            {
                "id": str(role.id),
                "key": role.key,
                "name": role.name,
                "description": role.description,
                "is_system": role.is_system,
                "permissions": sorted(role.permissions_json or []),
                "resolved_permissions": sorted(resolved),
                "inherits_role_id": str(role.inherits_role_id) if role.inherits_role_id else None,
                "inherits_role_name": parent.name if parent else None,
            }
        )

    unread = (
        await session.execute(
            select(func.count(Notification.id)).where(
                Notification.workspace_id == workspace_id,
                Notification.user_id == membership.user_id,
                Notification.read_at.is_(None),
            )
        )
    ).scalar_one()

    return {
        "workspace": {
            "id": str(workspace.id),
            "name": workspace.name,
            "slug": workspace.slug,
            "workspace_type": workspace.workspace_type,
        },
        "membership_role": membership.role,
        "permissions": sorted(permissions),
        "permission_catalogue": PERMISSION_CATALOGUE,
        "roles": roles_payload,
        "departments": [
            {
                "id": str(d.id),
                "name": d.name,
                "description": d.description,
                "parent_department_id": str(d.parent_department_id)
                if d.parent_department_id
                else None,
                "parent_department_name": dept_by_id[d.parent_department_id].name
                if d.parent_department_id and d.parent_department_id in dept_by_id
                else None,
                "created_at": d.created_at.isoformat(),
            }
            for d in departments
        ],
        "teams": [
            {
                "id": str(t.id),
                "name": t.name,
                "kind": t.kind,
                "description": t.description,
                "department_id": str(t.department_id) if t.department_id else None,
                "department_name": dept_by_id[t.department_id].name
                if t.department_id and t.department_id in dept_by_id
                else None,
                "members": [
                    {
                        "user_id": str(tm.user_id),
                        "full_name": users_by_id.get(str(tm.user_id), {}).get("full_name", ""),
                        "email": users_by_id.get(str(tm.user_id), {}).get("email", ""),
                        "role_label": tm.role_label,
                    }
                    for tm in team_members
                    if tm.team_id == t.id
                ],
                "created_at": t.created_at.isoformat(),
            }
            for t in teams
        ],
        "job_titles": [
            {
                "id": str(j.id),
                "name": j.name,
                "description": j.description,
                "is_custom": j.is_custom,
            }
            for j in job_titles
        ],
        "assignments": serialized_assignments,
        "my_assignments": [
            a for a in serialized_assignments if a["user_id"] == str(membership.user_id)
        ],
        "my_assigned_roles": [
            {"id": str(r.id), "name": r.name, "permissions": sorted(r.permissions_json or [])}
            for r in assigned_roles
        ],
        "members": members,
        "unread_notifications": int(unread),
    }


@router.get("/permissions")
async def list_permissions(
    _membership: WorkspaceMembership = Depends(require_workspace("viewer")),
) -> list[dict[str, str]]:
    return PERMISSION_CATALOGUE


# ---------------------------------------------------------------------------
# Departments
# ---------------------------------------------------------------------------


@router.get("/departments")
async def list_departments(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = (
        (
            await session.execute(
                select(Department)
                .where(Department.workspace_id == workspace_id)
                .order_by(Department.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(d.id),
            "name": d.name,
            "description": d.description,
            "parent_department_id": str(d.parent_department_id) if d.parent_department_id else None,
            "created_at": d.created_at.isoformat(),
        }
        for d in rows
    ]


@router.post("/departments", status_code=201)
async def create_department(
    workspace_id: uuid.UUID,
    payload: DepartmentCreate,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await require_permission(session, workspace_id, membership, "org.manage")
    duplicate = (
        await session.execute(
            select(Department.id).where(
                Department.workspace_id == workspace_id, Department.name == payload.name.strip()
            )
        )
    ).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="A department with this name already exists.")
    if payload.parent_department_id:
        parent = await session.get(Department, payload.parent_department_id)
        if parent is None or parent.workspace_id != workspace_id:
            raise HTTPException(status_code=400, detail="Parent department not found in workspace.")
    dept = Department(
        workspace_id=workspace_id,
        name=payload.name.strip(),
        description=payload.description,
        parent_department_id=payload.parent_department_id,
        created_by_user_id=membership.user_id,
    )
    session.add(dept)
    await session.flush()
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="org.department_created",
        resource_type="department",
        resource_id=str(dept.id),
        metadata={"name": dept.name},
    )
    await session.commit()
    return {
        "id": str(dept.id),
        "name": dept.name,
        "description": dept.description,
        "parent_department_id": str(dept.parent_department_id)
        if dept.parent_department_id
        else None,
    }


@router.patch("/departments/{department_id}")
async def update_department(
    workspace_id: uuid.UUID,
    department_id: uuid.UUID,
    payload: DepartmentUpdate,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await require_permission(session, workspace_id, membership, "org.manage")
    dept = await session.get(Department, department_id)
    if dept is None or dept.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Department not found.")
    if payload.name is not None:
        dept.name = payload.name.strip()
    if payload.description is not None:
        dept.description = payload.description
    if payload.parent_department_id is not None:
        if payload.parent_department_id == department_id:
            raise HTTPException(status_code=400, detail="A department cannot be its own parent.")
        parent = await session.get(Department, payload.parent_department_id)
        if parent is None or parent.workspace_id != workspace_id:
            raise HTTPException(status_code=400, detail="Parent department not found in workspace.")
        dept.parent_department_id = payload.parent_department_id
    await session.commit()
    return {"id": str(dept.id), "name": dept.name, "description": dept.description}


@router.delete("/departments/{department_id}")
async def delete_department(
    workspace_id: uuid.UUID,
    department_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    await require_permission(session, workspace_id, membership, "org.manage")
    dept = await session.get(Department, department_id)
    if dept is None or dept.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Department not found.")
    await session.delete(dept)
    await session.commit()
    return {"status": "deleted"}


# ---------------------------------------------------------------------------
# Teams / projects / labs
# ---------------------------------------------------------------------------


@router.get("/teams")
async def list_teams(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = (
        (
            await session.execute(
                select(Team).where(Team.workspace_id == workspace_id).order_by(Team.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(t.id),
            "name": t.name,
            "kind": t.kind,
            "description": t.description,
            "department_id": str(t.department_id) if t.department_id else None,
            "created_at": t.created_at.isoformat(),
        }
        for t in rows
    ]


@router.post("/teams", status_code=201)
async def create_team(
    workspace_id: uuid.UUID,
    payload: TeamCreate,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await require_permission(session, workspace_id, membership, "org.manage")
    if payload.kind not in TEAM_KINDS:
        raise HTTPException(status_code=400, detail="Invalid team kind.")
    duplicate = (
        await session.execute(
            select(Team.id).where(
                Team.workspace_id == workspace_id, Team.name == payload.name.strip()
            )
        )
    ).first()
    if duplicate:
        raise HTTPException(
            status_code=409, detail="A team or project with this name already exists."
        )
    if payload.department_id:
        dept = await session.get(Department, payload.department_id)
        if dept is None or dept.workspace_id != workspace_id:
            raise HTTPException(status_code=400, detail="Department not found in workspace.")
    team = Team(
        workspace_id=workspace_id,
        department_id=payload.department_id,
        name=payload.name.strip(),
        kind=payload.kind,
        description=payload.description,
        created_by_user_id=membership.user_id,
    )
    session.add(team)
    await session.flush()
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="org.team_created",
        resource_type="team",
        resource_id=str(team.id),
        metadata={"name": team.name, "kind": team.kind},
    )
    await session.commit()
    return {
        "id": str(team.id),
        "name": team.name,
        "kind": team.kind,
        "description": team.description,
    }


@router.patch("/teams/{team_id}")
async def update_team(
    workspace_id: uuid.UUID,
    team_id: uuid.UUID,
    payload: TeamUpdate,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await require_permission(session, workspace_id, membership, "org.manage")
    team = await session.get(Team, team_id)
    if team is None or team.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Team not found.")
    if payload.name is not None:
        team.name = payload.name.strip()
    if payload.kind is not None:
        team.kind = payload.kind
    if payload.description is not None:
        team.description = payload.description
    if payload.department_id is not None:
        dept = await session.get(Department, payload.department_id)
        if dept is None or dept.workspace_id != workspace_id:
            raise HTTPException(status_code=400, detail="Department not found in workspace.")
        team.department_id = payload.department_id
    await session.commit()
    return {
        "id": str(team.id),
        "name": team.name,
        "kind": team.kind,
        "description": team.description,
    }


@router.delete("/teams/{team_id}")
async def delete_team(
    workspace_id: uuid.UUID,
    team_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    await require_permission(session, workspace_id, membership, "org.manage")
    team = await session.get(Team, team_id)
    if team is None or team.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Team not found.")
    await session.delete(team)
    await session.commit()
    return {"status": "deleted"}


@router.post("/teams/{team_id}/members", status_code=201)
async def add_team_member(
    workspace_id: uuid.UUID,
    team_id: uuid.UUID,
    payload: TeamMemberAdd,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await require_permission(session, workspace_id, membership, "org.manage")
    team = await session.get(Team, team_id)
    if team is None or team.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Team not found.")
    target_user: User | None = None
    if payload.user_id:
        target_user = await session.get(User, payload.user_id)
    elif payload.email:
        target_user = (
            await session.execute(select(User).where(User.email == payload.email.strip().lower()))
        ).scalar_one_or_none()
    if target_user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    await _require_member(session, workspace_id, target_user.id, "User")
    existing = (
        await session.execute(
            select(TeamMember).where(
                TeamMember.workspace_id == workspace_id,
                TeamMember.team_id == team_id,
                TeamMember.user_id == target_user.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="User is already in this team or project.")
    row = TeamMember(
        workspace_id=workspace_id,
        team_id=team_id,
        user_id=target_user.id,
        role_label=payload.role_label,
        added_by_user_id=membership.user_id,
    )
    session.add(row)
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="org.team_member_added",
        resource_type="team",
        resource_id=str(team_id),
        metadata={"user_id": str(target_user.id)},
    )
    await session.commit()
    return {
        "id": str(row.id),
        "team_id": str(team_id),
        "user_id": str(target_user.id),
        "full_name": target_user.full_name,
        "role_label": row.role_label,
    }


@router.delete("/teams/{team_id}/members/{user_id}")
async def remove_team_member(
    workspace_id: uuid.UUID,
    team_id: uuid.UUID,
    user_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    await require_permission(session, workspace_id, membership, "org.manage")
    await session.execute(
        delete(TeamMember).where(
            TeamMember.workspace_id == workspace_id,
            TeamMember.team_id == team_id,
            TeamMember.user_id == user_id,
        )
    )
    await session.commit()
    return {"status": "removed"}


# ---------------------------------------------------------------------------
# Job titles
# ---------------------------------------------------------------------------


@router.get("/job-titles")
async def list_job_titles(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = (
        (
            await session.execute(
                select(JobTitle)
                .where(JobTitle.workspace_id == workspace_id)
                .order_by(JobTitle.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [
        {"id": str(j.id), "name": j.name, "description": j.description, "is_custom": j.is_custom}
        for j in rows
    ]


@router.post("/job-titles", status_code=201)
async def create_job_title(
    workspace_id: uuid.UUID,
    payload: JobTitleCreate,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await require_permission(session, workspace_id, membership, "org.manage")
    existing = (
        await session.execute(
            select(JobTitle.id).where(
                JobTitle.workspace_id == workspace_id, JobTitle.name == payload.name.strip()
            )
        )
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="This job title already exists.")
    title = JobTitle(
        workspace_id=workspace_id,
        name=payload.name.strip(),
        description=payload.description,
        is_custom=True,
    )
    session.add(title)
    await session.commit()
    return {
        "id": str(title.id),
        "name": title.name,
        "description": title.description,
        "is_custom": True,
    }


@router.delete("/job-titles/{job_title_id}")
async def delete_job_title(
    workspace_id: uuid.UUID,
    job_title_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    await require_permission(session, workspace_id, membership, "org.manage")
    title = await session.get(JobTitle, job_title_id)
    if title is None or title.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Job title not found.")
    await session.delete(title)
    await session.commit()
    return {"status": "deleted"}


# ---------------------------------------------------------------------------
# Dynamic roles
# ---------------------------------------------------------------------------


@router.get("/roles")
async def list_roles(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    workspace = await _get_workspace(session, workspace_id)
    await ensure_default_roles(session, workspace)
    roles = (
        (
            await session.execute(
                select(Role).where(Role.workspace_id == workspace_id).order_by(Role.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(r.id),
            "key": r.key,
            "name": r.name,
            "description": r.description,
            "is_system": r.is_system,
            "permissions": sorted(r.permissions_json or []),
            "inherits_role_id": str(r.inherits_role_id) if r.inherits_role_id else None,
        }
        for r in roles
    ]


async def _validate_inheritance(
    session: AsyncSession, workspace_id: uuid.UUID, role: Role | None, parent_id: uuid.UUID | None
) -> Role | None:
    if parent_id is None:
        return None
    parent = await session.get(Role, parent_id)
    if parent is None or parent.workspace_id != workspace_id:
        raise HTTPException(status_code=400, detail="Inherited role not found in workspace.")
    if role is not None and parent.id == role.id:
        raise HTTPException(status_code=400, detail="A role cannot inherit from itself.")
    # Walk up to prevent cycles.
    cursor: Role | None = parent
    seen: set[uuid.UUID] = set()
    for _ in range(10):
        if cursor is None:
            break
        if role is not None and cursor.id == role.id:
            raise HTTPException(status_code=400, detail="Role inheritance would create a cycle.")
        if cursor.id in seen:
            break
        seen.add(cursor.id)
        cursor = (
            await session.get(Role, cursor.inherits_role_id) if cursor.inherits_role_id else None
        )
    return parent


@router.post("/roles", status_code=201)
async def create_role(
    workspace_id: uuid.UUID,
    payload: RoleCreate,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await require_permission(session, workspace_id, membership, "roles.manage")
    workspace = await _get_workspace(session, workspace_id)
    await ensure_default_roles(session, workspace)
    name = payload.name.strip()
    duplicate = (
        await session.execute(
            select(Role.id).where(
                Role.workspace_id == workspace_id, func.lower(Role.name) == name.lower()
            )
        )
    ).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="A role with this name already exists.")
    permissions = validate_permissions(payload.permissions)
    parent = await _validate_inheritance(session, workspace_id, None, payload.inherits_role_id)
    base_key = _slug(name)
    key = base_key
    suffix = 1
    while (
        await session.execute(
            select(Role.id).where(Role.workspace_id == workspace_id, Role.key == key)
        )
    ).first():
        suffix += 1
        key = f"{base_key}_{suffix}"
    role = Role(
        workspace_id=workspace_id,
        key=key,
        name=name,
        description=payload.description,
        workspace_type=workspace.workspace_type
        if workspace.workspace_type in ("education", "business", "research")
        else "research",
        permissions_json=permissions,
        is_system=False,
        inherits_role_id=parent.id if parent else None,
    )
    session.add(role)
    await session.flush()
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="role.created",
        resource_type="role",
        resource_id=str(role.id),
        metadata={"name": role.name, "permissions": permissions},
    )
    await session.commit()
    return {
        "id": str(role.id),
        "key": role.key,
        "name": role.name,
        "description": role.description,
        "is_system": role.is_system,
        "permissions": permissions,
        "inherits_role_id": str(role.inherits_role_id) if role.inherits_role_id else None,
    }


@router.patch("/roles/{role_id}")
async def update_role(
    workspace_id: uuid.UUID,
    role_id: uuid.UUID,
    payload: RoleUpdate,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await require_permission(session, workspace_id, membership, "roles.manage")
    role = await session.get(Role, role_id)
    if role is None or role.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Role not found.")
    if role.is_system:
        raise HTTPException(
            status_code=403, detail="Predefined roles are read-only. Create a custom role instead."
        )
    if payload.name is not None:
        role.name = payload.name.strip()
    if payload.description is not None:
        role.description = payload.description
    if payload.permissions is not None:
        role.permissions_json = validate_permissions(payload.permissions)
    if "inherits_role_id" in payload.model_fields_set:
        parent = await _validate_inheritance(session, workspace_id, role, payload.inherits_role_id)
        role.inherits_role_id = parent.id if parent else None
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="role.updated",
        resource_type="role",
        resource_id=str(role.id),
        metadata={"name": role.name},
    )
    await session.commit()
    return {
        "id": str(role.id),
        "name": role.name,
        "description": role.description,
        "permissions": sorted(role.permissions_json or []),
        "inherits_role_id": str(role.inherits_role_id) if role.inherits_role_id else None,
    }


@router.delete("/roles/{role_id}")
async def delete_role(
    workspace_id: uuid.UUID,
    role_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    await require_permission(session, workspace_id, membership, "roles.manage")
    role = await session.get(Role, role_id)
    if role is None or role.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Role not found.")
    if role.is_system:
        raise HTTPException(status_code=403, detail="Predefined roles cannot be deleted.")
    await session.execute(delete(RoleAssignment).where(RoleAssignment.role_id == role_id))
    await session.execute(
        update(Role).where(Role.inherits_role_id == role_id).values(inherits_role_id=None)
    )
    await session.delete(role)
    await session.commit()
    return {"status": "deleted"}


# ---------------------------------------------------------------------------
# Role assignments
# ---------------------------------------------------------------------------


async def _serialize_assignment(
    session: AsyncSession, workspace_id: uuid.UUID, assignment: RoleAssignment
) -> dict[str, Any]:
    role = await session.get(Role, assignment.role_id)
    dept = (
        await session.get(Department, assignment.department_id)
        if assignment.department_id
        else None
    )
    team = await session.get(Team, assignment.team_id) if assignment.team_id else None
    title = (
        await session.get(JobTitle, assignment.job_title_id) if assignment.job_title_id else None
    )
    user = await session.get(User, assignment.user_id)
    manager = (
        await session.get(User, assignment.manager_user_id) if assignment.manager_user_id else None
    )
    return {
        "id": str(assignment.id),
        "user_id": str(assignment.user_id),
        "user_name": user.full_name if user else "",
        "user_email": user.email if user else "",
        "role_id": str(assignment.role_id),
        "role_name": role.name if role else "",
        "department_id": str(assignment.department_id) if assignment.department_id else None,
        "department_name": dept.name if dept else None,
        "team_id": str(assignment.team_id) if assignment.team_id else None,
        "team_name": team.name if team else None,
        "job_title_id": str(assignment.job_title_id) if assignment.job_title_id else None,
        "job_title_name": title.name if title else None,
        "manager_user_id": str(assignment.manager_user_id) if assignment.manager_user_id else None,
        "manager_name": manager.full_name if manager else None,
        "start_date": assignment.start_date.isoformat() if assignment.start_date else None,
        "end_date": assignment.end_date.isoformat() if assignment.end_date else None,
        "is_active": assignment_is_active(assignment),
    }


async def _validate_assignment_refs(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    *,
    user_id: uuid.UUID | None = None,
    role_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
    job_title_id: uuid.UUID | None = None,
    manager_user_id: uuid.UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> None:
    if user_id is not None:
        await _require_member(session, workspace_id, user_id, "User")
    if role_id is not None:
        role = await session.get(Role, role_id)
        if role is None or role.workspace_id != workspace_id:
            raise HTTPException(status_code=400, detail="Role not found in workspace.")
    if department_id is not None:
        dept = await session.get(Department, department_id)
        if dept is None or dept.workspace_id != workspace_id:
            raise HTTPException(status_code=400, detail="Department not found in workspace.")
    if team_id is not None:
        team = await session.get(Team, team_id)
        if team is None or team.workspace_id != workspace_id:
            raise HTTPException(status_code=400, detail="Team or project not found in workspace.")
    if job_title_id is not None:
        title = await session.get(JobTitle, job_title_id)
        if title is None or title.workspace_id != workspace_id:
            raise HTTPException(status_code=400, detail="Job title not found in workspace.")
    if manager_user_id is not None:
        await _require_member(session, workspace_id, manager_user_id, "Manager")
        if user_id is not None and manager_user_id == user_id:
            raise HTTPException(status_code=400, detail="A user cannot be their own manager.")
    if start_date and end_date and end_date < start_date:
        raise HTTPException(status_code=400, detail="End date must be on or after start date.")


@router.get("/role-assignments")
async def list_role_assignments(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = (
        (
            await session.execute(
                select(RoleAssignment)
                .where(RoleAssignment.workspace_id == workspace_id)
                .order_by(RoleAssignment.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return [await _serialize_assignment(session, workspace_id, row) for row in rows]


@router.post("/role-assignments", status_code=201)
async def create_role_assignment(
    workspace_id: uuid.UUID,
    payload: RoleAssignmentCreate,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await require_permission(session, workspace_id, membership, "roles.manage")
    await _validate_assignment_refs(
        session,
        workspace_id,
        user_id=payload.user_id,
        role_id=payload.role_id,
        department_id=payload.department_id,
        team_id=payload.team_id,
        job_title_id=payload.job_title_id,
        manager_user_id=payload.manager_user_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
    )
    assignment = RoleAssignment(
        workspace_id=workspace_id,
        user_id=payload.user_id,
        role_id=payload.role_id,
        department_id=payload.department_id,
        team_id=payload.team_id,
        job_title_id=payload.job_title_id,
        manager_user_id=payload.manager_user_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        created_by_user_id=membership.user_id,
    )
    session.add(assignment)
    await session.flush()
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="role.assignment_changed",
        resource_type="user",
        resource_id=str(payload.user_id),
        metadata={"assignment_id": str(assignment.id), "role_id": str(payload.role_id)},
    )
    await session.commit()
    return await _serialize_assignment(session, workspace_id, assignment)


@router.patch("/role-assignments/{assignment_id}")
async def update_role_assignment(
    workspace_id: uuid.UUID,
    assignment_id: uuid.UUID,
    payload: RoleAssignmentUpdate,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await require_permission(session, workspace_id, membership, "roles.manage")
    assignment = await session.get(RoleAssignment, assignment_id)
    if assignment is None or assignment.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Role assignment not found.")
    new_role_id = payload.role_id or assignment.role_id
    new_dept = (
        None if payload.clear_department else (payload.department_id or assignment.department_id)
    )
    new_team = None if payload.clear_team else (payload.team_id or assignment.team_id)
    new_title = (
        None if payload.clear_job_title else (payload.job_title_id or assignment.job_title_id)
    )
    new_manager = (
        None if payload.clear_manager else (payload.manager_user_id or assignment.manager_user_id)
    )
    new_start = payload.start_date if payload.start_date is not None else assignment.start_date
    new_end = payload.end_date if payload.end_date is not None else assignment.end_date
    await _validate_assignment_refs(
        session,
        workspace_id,
        user_id=assignment.user_id,
        role_id=new_role_id,
        department_id=new_dept,
        team_id=new_team,
        job_title_id=new_title,
        manager_user_id=new_manager,
        start_date=new_start,
        end_date=new_end,
    )
    assignment.role_id = new_role_id
    assignment.department_id = new_dept
    assignment.team_id = new_team
    assignment.job_title_id = new_title
    assignment.manager_user_id = new_manager
    assignment.start_date = new_start
    assignment.end_date = new_end
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="role.assignment_changed",
        resource_type="user",
        resource_id=str(assignment.user_id),
        metadata={"assignment_id": str(assignment.id), "role_id": str(assignment.role_id)},
    )
    await session.commit()
    return await _serialize_assignment(session, workspace_id, assignment)


@router.delete("/role-assignments/{assignment_id}")
async def delete_role_assignment(
    workspace_id: uuid.UUID,
    assignment_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    await require_permission(session, workspace_id, membership, "roles.manage")
    assignment = await session.get(RoleAssignment, assignment_id)
    if assignment is None or assignment.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Role assignment not found.")
    user_id = assignment.user_id
    await session.delete(assignment)
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="role.assignment_removed",
        resource_type="user",
        resource_id=str(user_id),
        metadata={"assignment_id": str(assignment_id)},
    )
    await session.commit()
    return {"status": "removed"}


# ---------------------------------------------------------------------------
# Collaboration: tasks, comments, notifications
# ---------------------------------------------------------------------------


async def _visible_task(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership,
    permissions: set[str],
    task_id: uuid.UUID,
) -> CollaborationTask:
    task = await session.get(CollaborationTask, task_id)
    if task is None or task.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="Task not found.")
    if task.created_by_user_id == membership.user_id or task.assignee_user_id == membership.user_id:
        return task
    if "org.manage" in permissions:
        return task
    dept_ids, team_ids = await _active_department_team_ids(
        session, workspace_id, membership.user_id
    )
    if task.department_id and task.department_id in dept_ids:
        return task
    if task.team_id and task.team_id in team_ids:
        return task
    if (
        not task.department_id
        and not task.team_id
        and permissions & {"tasks.review", "documents.approve"}
    ):
        return task
    raise HTTPException(status_code=404, detail="Task not found.")


async def _serialize_tasks(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    tasks: list[CollaborationTask],
) -> list[dict[str, Any]]:
    if not tasks:
        return []
    member_rows = (
        await session.execute(
            select(WorkspaceMembership.user_id, User.full_name, User.email)
            .join(User, User.id == WorkspaceMembership.user_id)
            .where(WorkspaceMembership.workspace_id == workspace_id)
        )
    ).all()
    names = {str(uid): (full_name, email) for uid, full_name, email in member_rows}
    dept_names = {
        str(d.id): d.name
        for d in (
            await session.execute(select(Department).where(Department.workspace_id == workspace_id))
        )
        .scalars()
        .all()
    }
    team_names = {
        str(t.id): t.name
        for t in (await session.execute(select(Team).where(Team.workspace_id == workspace_id)))
        .scalars()
        .all()
    }
    doc_ids = {t.document_id for t in tasks if t.document_id}
    readable_docs: dict[str, str] = {}
    if doc_ids:
        rows = (
            await session.execute(
                select(Document.id, Document.title).where(
                    Document.workspace_id == workspace_id,
                    Document.deleted_at.is_(None),
                    Document.id.in_(doc_ids),
                    readable_documents_filter(user_id),
                )
            )
        ).all()
        readable_docs = {str(doc_id): title for doc_id, title in rows}
    task_ids = [t.id for t in tasks]
    comments = (
        (
            await session.execute(
                select(TaskComment)
                .where(TaskComment.workspace_id == workspace_id, TaskComment.task_id.in_(task_ids))
                .order_by(TaskComment.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    comments_by_task: dict[str, list[dict[str, Any]]] = {}
    for comment in comments:
        comments_by_task.setdefault(str(comment.task_id), []).append(
            {
                "id": str(comment.id),
                "author_user_id": str(comment.author_user_id),
                "author_name": names.get(str(comment.author_user_id), ("", ""))[0],
                "body": comment.body,
                "created_at": comment.created_at.isoformat(),
            }
        )
    result: list[dict[str, Any]] = []
    for task in tasks:
        doc_title = readable_docs.get(str(task.document_id)) if task.document_id else None
        result.append(
            {
                "id": str(task.id),
                "title": task.title,
                "description": task.description,
                "task_type": task.task_type,
                "status": task.status,
                "created_by_user_id": str(task.created_by_user_id),
                "created_by_name": names.get(str(task.created_by_user_id), ("", ""))[0],
                "assignee_user_id": str(task.assignee_user_id) if task.assignee_user_id else None,
                "assignee_name": names.get(str(task.assignee_user_id), ("", ""))[0]
                if task.assignee_user_id
                else None,
                "department_id": str(task.department_id) if task.department_id else None,
                "department_name": dept_names.get(str(task.department_id))
                if task.department_id
                else None,
                "team_id": str(task.team_id) if task.team_id else None,
                "team_name": team_names.get(str(task.team_id)) if task.team_id else None,
                "document_id": str(task.document_id) if task.document_id else None,
                "document_title": doc_title,
                "document_restricted": bool(task.document_id) and doc_title is None,
                "due_date": task.due_date.isoformat() if task.due_date else None,
                "decision_note": task.decision_note,
                "created_at": task.created_at.isoformat(),
                "updated_at": task.updated_at.isoformat(),
                "comments": comments_by_task.get(str(task.id), []),
            }
        )
    return result


@router.get("/tasks")
async def list_tasks(
    workspace_id: uuid.UUID,
    status_filter: str | None = Query(default=None, alias="status"),
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    permissions, _, _ = await effective_permissions_for_user(
        session, workspace_id, membership.user_id, membership
    )
    rows = (
        (
            await session.execute(
                select(CollaborationTask)
                .where(CollaborationTask.workspace_id == workspace_id)
                .order_by(CollaborationTask.updated_at.desc())
            )
        )
        .scalars()
        .all()
    )
    visible: list[CollaborationTask] = []
    for task in rows:
        try:
            await _visible_task(session, workspace_id, membership, permissions, task.id)
            visible.append(task)
        except HTTPException:
            continue
    if status_filter:
        visible = [t for t in visible if t.status == status_filter]
    return await _serialize_tasks(session, workspace_id, membership.user_id, visible)


@router.post("/tasks", status_code=201)
async def create_task(
    workspace_id: uuid.UUID,
    payload: TaskCreate,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await require_permission(session, workspace_id, membership, "tasks.create")
    if payload.task_type not in TASK_TYPES:
        raise HTTPException(status_code=400, detail="Invalid task type.")
    if payload.assignee_user_id is not None:
        await _require_member(session, workspace_id, payload.assignee_user_id, "Assignee")
    if payload.department_id is not None:
        dept = await session.get(Department, payload.department_id)
        if dept is None or dept.workspace_id != workspace_id:
            raise HTTPException(status_code=400, detail="Department not found in workspace.")
    if payload.team_id is not None:
        team = await session.get(Team, payload.team_id)
        if team is None or team.workspace_id != workspace_id:
            raise HTTPException(status_code=400, detail="Team or project not found in workspace.")
    if payload.document_id is not None:
        await get_accessible_document(
            session, workspace_id, payload.document_id, membership.user_id
        )
    task = CollaborationTask(
        workspace_id=workspace_id,
        title=payload.title.strip(),
        description=payload.description,
        task_type=payload.task_type,
        status="open",
        created_by_user_id=membership.user_id,
        assignee_user_id=payload.assignee_user_id,
        department_id=payload.department_id,
        team_id=payload.team_id,
        document_id=payload.document_id,
        due_date=payload.due_date,
    )
    session.add(task)
    await session.flush()
    link = f"/w/{workspace_id}/collaboration?task={task.id}"
    if payload.assignee_user_id and payload.assignee_user_id != membership.user_id:
        await _notify(
            session,
            workspace_id,
            payload.assignee_user_id,
            f"New {payload.task_type}: {task.title}",
            "A task was assigned to you for review or action.",
            link,
        )
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="task.created",
        resource_type="task",
        resource_id=str(task.id),
        metadata={
            "task_type": task.task_type,
            "assignee_user_id": str(payload.assignee_user_id) if payload.assignee_user_id else None,
        },
    )
    await session.commit()
    serialized = await _serialize_tasks(session, workspace_id, membership.user_id, [task])
    return serialized[0]


@router.patch("/tasks/{task_id}")
async def update_task(
    workspace_id: uuid.UUID,
    task_id: uuid.UUID,
    payload: TaskUpdate,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    permissions, _, _ = await effective_permissions_for_user(
        session, workspace_id, membership.user_id, membership
    )
    task = await _visible_task(session, workspace_id, membership, permissions, task_id)
    is_creator = task.created_by_user_id == membership.user_id
    is_assignee = task.assignee_user_id == membership.user_id
    can_review = bool(permissions & {"documents.approve", "tasks.review"})
    is_admin = "org.manage" in permissions
    link = f"/w/{workspace_id}/collaboration?task={task.id}"

    status_changed = False
    if payload.status is not None:
        if payload.status not in TASK_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid task status.")
        if payload.status in ("approved", "changes_requested") and not can_review:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Requires permission 'documents.approve' or 'tasks.review' "
                    "to approve or return this task."
                ),
            )
        if not (is_creator or is_assignee or can_review or is_admin):
            raise HTTPException(status_code=403, detail="You cannot update this task.")
        if payload.status != task.status:
            task.status = payload.status
            status_changed = True
            if payload.decision_note is not None:
                task.decision_note = payload.decision_note
            recipients = {task.created_by_user_id, task.assignee_user_id}
            for recipient in recipients:
                if recipient and recipient != membership.user_id:
                    await _notify(
                        session,
                        workspace_id,
                        recipient,
                        f"Task {payload.status.replace('_', ' ')}: {task.title}",
                        payload.decision_note
                        or f"Status changed to {payload.status.replace('_', ' ')}.",
                        link,
                    )
    if any(
        value is not None
        for value in (
            payload.title,
            payload.description,
            payload.task_type,
            payload.due_date,
            payload.assignee_user_id,
            payload.department_id,
            payload.team_id,
        )
    ):
        if not (is_creator or is_admin):
            raise HTTPException(
                status_code=403,
                detail=(
                    "Only the creator or a role with organisation management "
                    "can edit task details."
                ),
            )
        if payload.title is not None:
            task.title = payload.title.strip()
        if payload.description is not None:
            task.description = payload.description
        if payload.task_type is not None:
            if payload.task_type not in TASK_TYPES:
                raise HTTPException(status_code=400, detail="Invalid task type.")
            task.task_type = payload.task_type
        if payload.due_date is not None:
            task.due_date = payload.due_date
        if payload.assignee_user_id is not None:
            await _require_member(session, workspace_id, payload.assignee_user_id, "Assignee")
            if payload.assignee_user_id != task.assignee_user_id:
                task.assignee_user_id = payload.assignee_user_id
                if payload.assignee_user_id != membership.user_id:
                    await _notify(
                        session,
                        workspace_id,
                        payload.assignee_user_id,
                        f"Task assigned: {task.title}",
                        "You have been assigned a collaboration task.",
                        link,
                    )
        if payload.department_id is not None:
            dept = await session.get(Department, payload.department_id)
            if dept is None or dept.workspace_id != workspace_id:
                raise HTTPException(status_code=400, detail="Department not found in workspace.")
            task.department_id = payload.department_id
        if payload.team_id is not None:
            team = await session.get(Team, payload.team_id)
            if team is None or team.workspace_id != workspace_id:
                raise HTTPException(
                    status_code=400, detail="Team or project not found in workspace."
                )
            task.team_id = payload.team_id
    if payload.decision_note is not None and not status_changed:
        if not (is_creator or is_assignee or can_review or is_admin):
            raise HTTPException(status_code=403, detail="You cannot update this task.")
        task.decision_note = payload.decision_note
    if status_changed:
        record_audit_event(
            session,
            workspace_id=workspace_id,
            actor_user_id=membership.user_id,
            event_type="task.status_changed",
            resource_type="task",
            resource_id=str(task.id),
            metadata={"status": task.status},
        )
    await session.commit()
    serialized = await _serialize_tasks(session, workspace_id, membership.user_id, [task])
    return serialized[0]


@router.post("/tasks/{task_id}/comments", status_code=201)
async def add_task_comment(
    workspace_id: uuid.UUID,
    task_id: uuid.UUID,
    payload: CommentCreate,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    permissions, _, _ = await effective_permissions_for_user(
        session, workspace_id, membership.user_id, membership
    )
    task = await _visible_task(session, workspace_id, membership, permissions, task_id)
    comment = TaskComment(
        workspace_id=workspace_id,
        task_id=task.id,
        author_user_id=membership.user_id,
        body=payload.body.strip(),
    )
    session.add(comment)
    await session.flush()
    link = f"/w/{workspace_id}/collaboration?task={task.id}"
    for recipient in {task.created_by_user_id, task.assignee_user_id}:
        if recipient and recipient != membership.user_id:
            await _notify(
                session,
                workspace_id,
                recipient,
                f"New comment on: {task.title}",
                payload.body.strip()[:300],
                link,
            )
    await session.commit()
    author = await session.get(User, membership.user_id)
    return {
        "id": str(comment.id),
        "task_id": str(task.id),
        "author_user_id": str(membership.user_id),
        "author_name": author.full_name if author else "",
        "body": comment.body,
        "created_at": comment.created_at.isoformat(),
    }


@router.get("/notifications")
async def list_notifications(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    rows = (
        (
            await session.execute(
                select(Notification)
                .where(
                    Notification.workspace_id == workspace_id,
                    Notification.user_id == membership.user_id,
                )
                .order_by(Notification.created_at.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    unread = sum(1 for row in rows if row.read_at is None)
    return {
        "unread": unread,
        "notifications": [
            {
                "id": str(n.id),
                "title": n.title,
                "body": n.body,
                "link_path": n.link_path,
                "read_at": n.read_at.isoformat() if n.read_at else None,
                "created_at": n.created_at.isoformat(),
            }
            for n in rows
        ],
    }


@router.post("/notifications/{notification_id}/read")
async def mark_notification_read(
    workspace_id: uuid.UUID,
    notification_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    notification = await session.get(Notification, notification_id)
    if (
        notification is None
        or notification.workspace_id != workspace_id
        or notification.user_id != membership.user_id
    ):
        raise HTTPException(status_code=404, detail="Notification not found.")
    notification.read_at = datetime.now(UTC)
    await session.commit()
    return {"status": "read"}


@router.post("/notifications/read-all")
async def mark_all_notifications_read(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    rows = (
        (
            await session.execute(
                select(Notification).where(
                    Notification.workspace_id == workspace_id,
                    Notification.user_id == membership.user_id,
                    Notification.read_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    now = datetime.now(UTC)
    for row in rows:
        row.read_at = now
    await session.commit()
    return {"status": "read_all"}
