"""Organisation structure, dynamic roles and cross-role collaboration models.

The legacy workspace membership role (`owner`/`editor`/`viewer`) stays intact for
backward compatibility. These tables add a scalable, configurable layer:

  - Workspace type lives on `workspaces.workspace_type` (`education`|`business`|`research`).
  - `departments`, `teams` (teams/projects/labs), `team_members` and `job_titles`.
  - `roles` (predefined per workspace plus custom roles with explicit permissions and optional
    explicit inheritance via `inherits_role_id`).
  - `role_assignments`: a user can hold multiple roles, each scoped to a department, team/project
    and job title, with optional temporary start/end dates and a reporting manager.
  - `collaboration_tasks`, `task_comments`, `notifications`: workflow handoffs, review and approval.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    Boolean,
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
from app.db.types import PortableJSON, PortableUUID


def _utcnow() -> datetime:
    return datetime.now(UTC)


WORKSPACE_TYPES = ("education", "business", "research")

TASK_TYPES = ("task", "review", "approval")
TASK_STATUSES = ("open", "in_review", "approved", "changes_requested", "completed")
TEAM_KINDS = ("team", "project", "lab", "department")


class Department(Base):
    """Department or organisational unit inside one workspace."""

    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_departments_ws_name"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text(), nullable=True)
    parent_department_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class Team(Base):
    """Team, project or lab. Optionally belongs to a department."""

    __tablename__ = "teams"
    __table_args__ = (
        UniqueConstraint("workspace_id", "name", name="uq_teams_ws_name"),
        CheckConstraint("kind IN ('team', 'project', 'lab', 'department')", name="team_kind_enum"),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False, default="team")
    description: Mapped[str | None] = mapped_column(Text(), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class TeamMember(Base):
    """Membership mapping users to a team/project/lab."""

    __tablename__ = "team_members"
    __table_args__ = (
        UniqueConstraint("team_id", "user_id", name="uq_team_members_team_user"),
        Index("idx_team_members_ws_user", "workspace_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    added_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class JobTitle(Base):
    """Configurable job title (defined by workspace administrators)."""

    __tablename__ = "job_titles"
    __table_args__ = (UniqueConstraint("workspace_id", "name", name="uq_job_titles_ws_name"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text(), nullable=True)
    is_custom: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class Role(Base):
    """Dynamic role with explicit permissions. System roles are seeded per workspace type."""

    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("workspace_id", "key", name="uq_roles_ws_key"),
        UniqueConstraint("workspace_id", "name", name="uq_roles_ws_name"),
        CheckConstraint(
            "workspace_type IN ('education', 'business', 'research')",
            name="role_workspace_type_enum",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text(), nullable=True)
    workspace_type: Mapped[str] = mapped_column(String(20), nullable=False, default="research")
    permissions_json: Mapped[list[str]] = mapped_column(
        PortableJSON(), nullable=False, default=list
    )
    is_system: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=False)
    inherits_role_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("roles.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class RoleAssignment(Base):
    """Assigns a role (or several roles) to a user with optional org context and expiry."""

    __tablename__ = "role_assignments"
    __table_args__ = (
        CheckConstraint(
            "manager_user_id IS NULL OR manager_user_id != user_id",
            name="assignment_manager_not_self",
        ),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="assignment_date_order",
        ),
        Index("idx_role_assignments_ws_user", "workspace_id", "user_id"),
        Index("idx_role_assignments_ws_role", "workspace_id", "role_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("teams.id", ondelete="SET NULL"), nullable=True
    )
    job_title_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("job_titles.id", ondelete="SET NULL"), nullable=True
    )
    manager_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    start_date: Mapped[date | None] = mapped_column(Date(), nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date(), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class CollaborationTask(Base):
    """Review/approval/task handoff between roles."""

    __tablename__ = "collaboration_tasks"
    __table_args__ = (
        CheckConstraint("task_type IN ('task', 'review', 'approval')", name="task_type_enum"),
        CheckConstraint(
            "status IN ('open', 'in_review', 'approved', 'changes_requested', 'completed')",
            name="task_status_enum",
        ),
        Index("idx_collaboration_tasks_ws_status", "workspace_id", "status"),
        Index("idx_collaboration_tasks_assignee", "workspace_id", "assignee_user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text(), nullable=True)
    task_type: Mapped[str] = mapped_column(String(24), nullable=False, default="task")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    assignee_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("teams.id", ondelete="SET NULL"), nullable=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        PortableUUID(), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    due_date: Mapped[date | None] = mapped_column(Date(), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class TaskComment(Base):
    """Comment on a collaboration task."""

    __tablename__ = "task_comments"
    __table_args__ = (Index("idx_task_comments_task", "task_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(),
        ForeignKey("collaboration_tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    author_user_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    body: Mapped[str] = mapped_column(Text(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class Notification(Base):
    """In-app notification created on task assignment, status change or comment."""

    __tablename__ = "notifications"
    __table_args__ = (Index("idx_notifications_user_unread", "user_id", "read_at"),)

    id: Mapped[uuid.UUID] = mapped_column(PortableUUID(), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str | None] = mapped_column(Text(), nullable=True)
    link_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
