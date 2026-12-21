"""Dynamic permission catalogue, predefined role templates and explicit authorisation checks.

Permissions are additive: effective permissions = legacy membership baseline union the
permissions of all active role assignments (including explicitly configured inherited roles).
A job title alone never grants permissions. Document privacy remains enforced separately by
`access_service.readable_documents_filter`, so governance permissions never reveal private files.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Role, RoleAssignment
from app.models.workspace import Workspace, WorkspaceMembership

PERMISSION_CATALOGUE: list[dict[str, str]] = [
    {
        "key": "documents.view",
        "label": "View documents",
        "group": "Documents",
        "description": "See and search documents shared with or readable by the user.",
    },
    {
        "key": "documents.upload",
        "label": "Upload documents",
        "group": "Documents",
        "description": "Upload new documents into the workspace.",
    },
    {
        "key": "documents.edit",
        "label": "Edit documents",
        "group": "Documents",
        "description": "Edit document metadata and create revisions where supported.",
    },
    {
        "key": "documents.delete",
        "label": "Delete documents",
        "group": "Documents",
        "description": "Delete documents owned by the user or the workspace.",
    },
    {
        "key": "documents.share",
        "label": "Share documents",
        "group": "Documents",
        "description": "Grant and revoke explicit document sharing.",
    },
    {
        "key": "documents.approve",
        "label": "Approve documents",
        "group": "Workflow",
        "description": "Approve review/approval tasks and document submissions.",
    },
    {
        "key": "policies.manage",
        "label": "Manage policies",
        "group": "Policy",
        "description": "Create and edit draft policies.",
    },
    {
        "key": "policies.approve",
        "label": "Approve policies",
        "group": "Policy",
        "description": "Approve or return policies under review.",
    },
    {
        "key": "policies.publish",
        "label": "Publish policies",
        "group": "Policy",
        "description": "Publish approved policies.",
    },
    {
        "key": "members.manage",
        "label": "Manage members",
        "group": "Administration",
        "description": "Add, remove or change workspace members.",
    },
    {
        "key": "roles.manage",
        "label": "Manage roles and assignments",
        "group": "Administration",
        "description": "Create custom roles and assign roles to members.",
    },
    {
        "key": "org.manage",
        "label": "Configure organisation",
        "group": "Administration",
        "description": "Configure departments, teams, projects and job titles.",
    },
    {
        "key": "projects.manage",
        "label": "Manage teams and projects",
        "group": "Administration",
        "description": "Manage team/project membership and coordination.",
    },
    {
        "key": "settings.manage",
        "label": "Manage workspace settings",
        "group": "Administration",
        "description": "Change workspace configuration.",
    },
    {
        "key": "reports.view",
        "label": "View reports",
        "group": "Reporting",
        "description": "View summaries and permitted workspace reports.",
    },
    {
        "key": "reports.export",
        "label": "Export reports",
        "group": "Reporting",
        "description": "Export permitted reports.",
    },
    {
        "key": "audit.view",
        "label": "Review audit logs",
        "group": "Governance",
        "description": "Review audit events and compliance evidence.",
    },
    {
        "key": "tasks.create",
        "label": "Create tasks and reviews",
        "group": "Collaboration",
        "description": "Create tasks, review requests and approval handoffs.",
    },
    {
        "key": "tasks.review",
        "label": "Review and approve handoffs",
        "group": "Collaboration",
        "description": "Approve, return or request changes on collaboration tasks.",
    },
    {
        "key": "knowledge.ask",
        "label": "Ask AI assistant",
        "group": "Intelligence",
        "description": "Ask questions grounded in readable permitted documents.",
    },
]

ALL_PERMISSIONS: frozenset[str] = frozenset(item["key"] for item in PERMISSION_CATALOGUE)

DOC_BASIC = [
    "documents.view",
    "documents.upload",
    "documents.edit",
    "documents.share",
    "knowledge.ask",
    "reports.view",
]
DOC_READ = ["documents.view", "knowledge.ask", "reports.view"]

# Explicit legacy membership baselines (documents still obey document-level ACL).
BASELINE_BY_MEMBERSHIP: dict[str, frozenset[str]] = {
    "owner": ALL_PERMISSIONS,
    "editor": frozenset([*DOC_BASIC, "tasks.create"]),
    "viewer": frozenset(DOC_READ),
}

# Predefined roles seeded lazily for each workspace, based on workspace type. These are
# examples only — administrators can create unlimited custom roles with any permission subset.
ROLE_TEMPLATES: dict[str, list[dict[str, Any]]] = {
    "education": [
        {
            "key": "institution_administrator",
            "name": "Institution Administrator",
            "permissions": sorted(ALL_PERMISSIONS),
            "description": (
                "Institution configuration, user and role management, "
                "access policies and auditing."
            ),
        },
        {
            "key": "principal",
            "name": "Principal",
            "permissions": [
                "documents.view",
                "documents.approve",
                "reports.view",
                "reports.export",
                "tasks.create",
                "tasks.review",
                "audit.view",
                "knowledge.ask",
            ],
            "description": "Institution oversight and report review.",
        },
        {
            "key": "dean",
            "name": "Dean",
            "permissions": [
                "documents.view",
                "documents.approve",
                "reports.view",
                "reports.export",
                "tasks.create",
                "tasks.review",
                "policies.approve",
                "knowledge.ask",
            ],
            "description": "Academic leadership and approvals.",
        },
        {
            "key": "department_head",
            "name": "Department Head",
            "permissions": [
                "documents.view",
                "documents.upload",
                "documents.share",
                "documents.approve",
                "reports.view",
                "reports.export",
                "tasks.create",
                "tasks.review",
                "policies.manage",
                "projects.manage",
                "knowledge.ask",
            ],
            "description": "Department resources, review and coordination.",
        },
        {
            "key": "teacher",
            "name": "Teacher",
            "permissions": [*DOC_BASIC, "tasks.create"],
            "description": "Teaching resources, lesson materials and document analysis.",
        },
        {
            "key": "senior_teacher",
            "name": "Senior Teacher",
            "permissions": [*DOC_BASIC, "tasks.create", "tasks.review", "documents.approve"],
            "description": "Teaching plus peer review responsibilities.",
        },
        {
            "key": "faculty_member",
            "name": "Faculty Member",
            "permissions": [*DOC_BASIC, "tasks.create"],
            "description": "Faculty teaching and learning resources.",
        },
        {
            "key": "teaching_assistant",
            "name": "Teaching Assistant",
            "permissions": [*DOC_BASIC, "tasks.create"],
            "description": "Assigned teaching support.",
        },
        {
            "key": "academic_coordinator",
            "name": "Academic Coordinator",
            "permissions": [
                *DOC_BASIC,
                "tasks.create",
                "tasks.review",
                "documents.approve",
                "reports.export",
            ],
            "description": "Coordination and material review.",
        },
        {
            "key": "student",
            "name": "Student",
            "permissions": [*DOC_READ, "tasks.create"],
            "description": "Learning materials, study assistant, revision and notes.",
        },
    ],
    "business": [
        {
            "key": "workspace_owner",
            "name": "Workspace Owner",
            "permissions": sorted(ALL_PERMISSIONS),
            "description": "Full workspace administration and governance.",
        },
        {
            "key": "ceo",
            "name": "CEO",
            "permissions": [
                "documents.view",
                "documents.approve",
                "reports.view",
                "reports.export",
                "tasks.create",
                "tasks.review",
                "policies.approve",
                "audit.view",
                "knowledge.ask",
            ],
            "description": "Executive oversight and strategic reports.",
        },
        {
            "key": "coo",
            "name": "COO",
            "permissions": [
                "documents.view",
                "documents.approve",
                "reports.view",
                "reports.export",
                "tasks.create",
                "tasks.review",
                "policies.manage",
                "org.manage",
                "projects.manage",
                "knowledge.ask",
            ],
            "description": "Operations oversight and process coordination.",
        },
        {
            "key": "cto",
            "name": "CTO",
            "permissions": [
                *DOC_BASIC,
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "policies.manage",
                "reports.export",
                "projects.manage",
            ],
            "description": "Technical documentation, SOPs and systems.",
        },
        {
            "key": "cfo",
            "name": "CFO",
            "permissions": [
                *DOC_BASIC,
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "reports.export",
                "policies.manage",
                "audit.view",
            ],
            "description": "Financial oversight and controlled reports.",
        },
        {
            "key": "director",
            "name": "Director",
            "permissions": [
                *DOC_BASIC,
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "reports.export",
                "policies.manage",
                "org.manage",
                "projects.manage",
            ],
            "description": "Departmental leadership and approvals.",
        },
        {
            "key": "department_head",
            "name": "Department Head",
            "permissions": [
                *DOC_BASIC,
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "reports.export",
                "policies.manage",
                "projects.manage",
            ],
            "description": "Department documents, review and reporting.",
        },
        {
            "key": "manager",
            "name": "Manager",
            "permissions": [
                *DOC_BASIC,
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "projects.manage",
            ],
            "description": "Team coordination, review and approvals granted to the role.",
        },
        {
            "key": "team_leader",
            "name": "Team Leader",
            "permissions": [*DOC_BASIC, "tasks.create", "tasks.review", "projects.manage"],
            "description": "Team collaboration and workflow handoffs.",
        },
        {
            "key": "hr_director",
            "name": "HR Director",
            "permissions": [
                *DOC_BASIC,
                "policies.manage",
                "policies.approve",
                "policies.publish",
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "reports.export",
            ],
            "description": "HR policies, lifecycle and approvals.",
        },
        {
            "key": "hr_specialist",
            "name": "HR Specialist",
            "permissions": [*DOC_BASIC, "policies.manage", "tasks.create", "reports.view"],
            "description": "HR document library, onboarding and policy drafts.",
        },
        {
            "key": "finance_manager",
            "name": "Finance Manager",
            "permissions": [
                *DOC_BASIC,
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "reports.export",
                "policies.manage",
            ],
            "description": "Authorised financial documents and reports.",
        },
        {
            "key": "accountant",
            "name": "Accountant",
            "permissions": [*DOC_BASIC, "reports.export", "tasks.create"],
            "description": "Financial documents, invoices and extracts.",
        },
        {
            "key": "legal_officer",
            "name": "Legal Officer",
            "permissions": [
                *DOC_BASIC,
                "policies.manage",
                "policies.approve",
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "audit.view",
            ],
            "description": "Legal and compliance review.",
        },
        {
            "key": "compliance_officer",
            "name": "Compliance Officer",
            "permissions": [
                *DOC_BASIC,
                "policies.manage",
                "policies.approve",
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "reports.export",
                "audit.view",
            ],
            "description": "Compliance evidence, policy review and audit preparation.",
        },
        {
            "key": "it_administrator",
            "name": "IT Administrator",
            "permissions": [
                *DOC_BASIC,
                "members.manage",
                "org.manage",
                "projects.manage",
                "settings.manage",
                "audit.view",
                "tasks.create",
                "tasks.review",
                "documents.approve",
            ],
            "description": "Workspace IT administration, technical docs and SOPs.",
        },
        {
            "key": "operations_manager",
            "name": "Operations Manager",
            "permissions": [
                *DOC_BASIC,
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "reports.export",
                "projects.manage",
            ],
            "description": "Operations reporting and SOP coordination.",
        },
        {
            "key": "sales_marketing",
            "name": "Sales and Marketing",
            "permissions": [*DOC_BASIC, "tasks.create"],
            "description": "Authorised sales and marketing materials.",
        },
        {
            "key": "employee",
            "name": "Employee",
            "permissions": [*DOC_BASIC, "tasks.create"],
            "description": "Personal documents, authorised knowledge and assigned work.",
        },
        {
            "key": "auditor",
            "name": "Auditor",
            "permissions": [*DOC_READ, "audit.view", "reports.export", "tasks.review"],
            "description": "Read-only audit and compliance evidence.",
        },
    ],
    "research": [
        {
            "key": "research_director",
            "name": "Research Director",
            "permissions": sorted(ALL_PERMISSIONS),
            "description": "Research governance, project oversight and permissions.",
        },
        {
            "key": "principal_investigator",
            "name": "Principal Investigator",
            "permissions": [
                *DOC_BASIC,
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "reports.export",
                "projects.manage",
                "policies.manage",
                "policies.approve",
                "org.manage",
            ],
            "description": "Project oversight, direction approval and reporting.",
        },
        {
            "key": "research_lead",
            "name": "Research Lead",
            "permissions": [
                *DOC_BASIC,
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "reports.export",
                "projects.manage",
                "policies.manage",
            ],
            "description": "Methodology review, comparison and team coordination.",
        },
        {
            "key": "senior_researcher",
            "name": "Senior Researcher",
            "permissions": [
                *DOC_BASIC,
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "reports.export",
                "projects.manage",
            ],
            "description": "Literature analysis, review and collaboration.",
        },
        {
            "key": "research_scientist",
            "name": "Research Scientist",
            "permissions": [*DOC_BASIC, "tasks.create", "reports.export"],
            "description": "Research library, datasets, experiments and evidence Q&A.",
        },
        {
            "key": "research_associate",
            "name": "Research Associate",
            "permissions": [*DOC_BASIC, "tasks.create", "reports.export"],
            "description": "Research library and evidence-linked analysis.",
        },
        {
            "key": "postdoctoral_researcher",
            "name": "Postdoctoral Researcher",
            "permissions": [*DOC_BASIC, "tasks.create", "tasks.review", "reports.export"],
            "description": "Independent research with review duties.",
        },
        {
            "key": "phd_scholar",
            "name": "PhD Scholar",
            "permissions": [*DOC_BASIC, "tasks.create"],
            "description": "Papers, literature review, notes and methodology exploration.",
        },
        {
            "key": "masters_researcher",
            "name": "Master's Researcher",
            "permissions": [*DOC_BASIC, "tasks.create"],
            "description": "Thesis research, literature and writing support.",
        },
        {
            "key": "research_assistant",
            "name": "Research Assistant",
            "permissions": [*DOC_BASIC, "tasks.create"],
            "description": "Document organisation, references and assigned research tasks.",
        },
        {
            "key": "data_analyst",
            "name": "Data Analyst",
            "permissions": [*DOC_BASIC, "reports.export", "tasks.create"],
            "description": "Dataset exploration and analysis.",
        },
        {
            "key": "laboratory_coordinator",
            "name": "Laboratory Coordinator",
            "permissions": [
                *DOC_BASIC,
                "documents.approve",
                "tasks.create",
                "tasks.review",
                "projects.manage",
            ],
            "description": "Lab resources and coordination.",
        },
        {
            "key": "research_librarian",
            "name": "Research Librarian",
            "permissions": [*DOC_BASIC, "tasks.create"],
            "description": "Research repository and reference support.",
        },
        {
            "key": "academic_reviewer",
            "name": "Academic Reviewer",
            "permissions": [*DOC_READ, "documents.approve", "tasks.create", "tasks.review"],
            "description": "Review and approval of research outputs.",
        },
    ],
}


def validate_permissions(values: list[str]) -> list[str]:
    cleaned = sorted({str(v).strip() for v in values if str(v).strip()})
    unknown = [v for v in cleaned if v not in ALL_PERMISSIONS]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown permissions: {', '.join(unknown)}")
    return cleaned


def utc_today() -> date:
    return datetime.now(UTC).date()


def assignment_is_active(assignment: RoleAssignment, today: date | None = None) -> bool:
    day = today or utc_today()
    if assignment.start_date is not None and assignment.start_date > day:
        return False
    return not (assignment.end_date is not None and assignment.end_date < day)


async def ensure_default_roles(session: AsyncSession, workspace: Workspace) -> None:
    """Seed predefined system roles for the workspace type when none exist yet."""
    existing = (
        await session.execute(select(Role.id).where(Role.workspace_id == workspace.id).limit(1))
    ).first()
    if existing is not None:
        return
    workspace_type = (
        workspace.workspace_type if workspace.workspace_type in ROLE_TEMPLATES else "research"
    )
    templates = ROLE_TEMPLATES.get(workspace_type, ROLE_TEMPLATES["research"])
    for template in templates:
        session.add(
            Role(
                workspace_id=workspace.id,
                key=f"{workspace_type}_{template['key']}",
                name=str(template["name"]),
                description=str(template.get("description") or ""),
                workspace_type=workspace_type,
                permissions_json=validate_permissions(list(template["permissions"])),
                is_system=True,
            )
        )
    await session.commit()


async def role_permissions_with_inheritance(session: AsyncSession, role: Role) -> set[str]:
    """Resolve role permissions, including explicitly configured inheritance (cycle-safe)."""
    permissions: set[str] = set()
    seen: set[uuid.UUID] = set()
    current: Role | None = role
    for _ in range(6):
        if current is None or current.id in seen:
            break
        seen.add(current.id)
        permissions.update(str(p) for p in (current.permissions_json or []))
        if current.inherits_role_id is None:
            break
        current = (
            await session.execute(
                select(Role).where(
                    Role.id == current.inherits_role_id,
                    Role.workspace_id == current.workspace_id,
                )
            )
        ).scalar_one_or_none()
    return permissions & ALL_PERMISSIONS


async def effective_permissions_for_user(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    membership: WorkspaceMembership,
) -> tuple[set[str], list[RoleAssignment], list[Role]]:
    """Return effective permissions, active assignments and assigned roles for a member."""
    permissions: set[str] = set(BASELINE_BY_MEMBERSHIP.get(membership.role, frozenset()))
    assignment_rows = (
        await session.execute(
            select(RoleAssignment, Role)
            .join(Role, Role.id == RoleAssignment.role_id)
            .where(
                RoleAssignment.workspace_id == workspace_id,
                RoleAssignment.user_id == user_id,
            )
            .order_by(RoleAssignment.created_at.asc())
        )
    ).all()
    today = utc_today()
    active: list[RoleAssignment] = []
    roles: list[Role] = []
    seen_roles: set[uuid.UUID] = set()
    for assignment, role in assignment_rows:
        if role.workspace_id != workspace_id:
            continue
        if not assignment_is_active(assignment, today):
            continue
        active.append(assignment)
        if role.id not in seen_roles:
            seen_roles.add(role.id)
            roles.append(role)
            permissions.update(await role_permissions_with_inheritance(session, role))
    return permissions, active, roles


async def has_permission(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    membership: WorkspaceMembership,
    permission: str,
) -> bool:
    permissions, _, _ = await effective_permissions_for_user(
        session, workspace_id, user_id, membership
    )
    return permission in permissions


async def require_permission(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership,
    permission: str,
) -> None:
    """Backend-enforced permission check raising 403 when the caller lacks the permission."""
    if permission not in ALL_PERMISSIONS:
        raise HTTPException(status_code=400, detail=f"Unknown permission '{permission}'.")
    if not await has_permission(session, workspace_id, membership.user_id, membership, permission):
        raise HTTPException(
            status_code=403,
            detail=(
                f"Requires permission '{permission}'. Ask a workspace administrator "
                "to assign a role that grants it."
            ),
        )
