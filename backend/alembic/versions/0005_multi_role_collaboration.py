"""Add workspace types, organisation hierarchy, dynamic roles and collaboration.

Revision ID: 0005_multi_role_collaboration
Revises: 0004_policy_management
Create Date: 2026-12-20
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_multi_role_collaboration"
down_revision = "0004_policy_management"
branch_labels = None
depends_on = None

_TENANT_TABLES = (
    "departments",
    "teams",
    "team_members",
    "job_titles",
    "roles",
    "role_assignments",
    "collaboration_tasks",
    "task_comments",
    "notifications",
)


def _uuid_fk(
    table: str, column: str, target: str, ondelete: str, nullable: bool = True
) -> sa.Column:
    return sa.Column(
        column,
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey(target, ondelete=ondelete),
        nullable=nullable,
    )


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    ]


def upgrade() -> None:
    op.add_column(
        "workspaces",
        sa.Column(
            "workspace_type", sa.String(length=20), nullable=False, server_default="research"
        ),
    )

    op.create_table(
        "departments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _uuid_fk("departments", "workspace_id", "workspaces.id", "CASCADE", nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        _uuid_fk("departments", "parent_department_id", "departments.id", "SET NULL"),
        _uuid_fk("departments", "created_by_user_id", "users.id", "SET NULL"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("workspace_id", "name", name="uq_departments_ws_name"),
    )
    op.create_index("ix_departments_workspace_id", "departments", ["workspace_id"])

    op.create_table(
        "teams",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _uuid_fk("teams", "workspace_id", "workspaces.id", "CASCADE", nullable=False),
        _uuid_fk("teams", "department_id", "departments.id", "SET NULL"),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False, server_default="team"),
        sa.Column("description", sa.Text(), nullable=True),
        _uuid_fk("teams", "created_by_user_id", "users.id", "SET NULL"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("workspace_id", "name", name="uq_teams_ws_name"),
        sa.CheckConstraint(
            "kind IN ('team', 'project', 'lab', 'department')", name="team_kind_enum"
        ),
    )
    op.create_index("ix_teams_workspace_id", "teams", ["workspace_id"])
    op.create_index("ix_teams_department_id", "teams", ["department_id"])

    op.create_table(
        "team_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _uuid_fk("team_members", "workspace_id", "workspaces.id", "CASCADE", nullable=False),
        _uuid_fk("team_members", "team_id", "teams.id", "CASCADE", nullable=False),
        _uuid_fk("team_members", "user_id", "users.id", "CASCADE", nullable=False),
        sa.Column("role_label", sa.String(length=120), nullable=True),
        _uuid_fk("team_members", "added_by_user_id", "users.id", "SET NULL"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("team_id", "user_id", name="uq_team_members_team_user"),
    )
    op.create_index("ix_team_members_workspace_id", "team_members", ["workspace_id"])
    op.create_index("ix_team_members_team_id", "team_members", ["team_id"])
    op.create_index("ix_team_members_user_id", "team_members", ["user_id"])
    op.create_index("idx_team_members_ws_user", "team_members", ["workspace_id", "user_id"])

    op.create_table(
        "job_titles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _uuid_fk("job_titles", "workspace_id", "workspaces.id", "CASCADE", nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_custom", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("workspace_id", "name", name="uq_job_titles_ws_name"),
    )
    op.create_index("ix_job_titles_workspace_id", "job_titles", ["workspace_id"])

    op.create_table(
        "roles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _uuid_fk("roles", "workspace_id", "workspaces.id", "CASCADE", nullable=False),
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "workspace_type", sa.String(length=20), nullable=False, server_default="research"
        ),
        sa.Column(
            "permissions_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        _uuid_fk("roles", "inherits_role_id", "roles.id", "SET NULL"),
        *_timestamps(),
        sa.UniqueConstraint("workspace_id", "key", name="uq_roles_ws_key"),
        sa.UniqueConstraint("workspace_id", "name", name="uq_roles_ws_name"),
        sa.CheckConstraint(
            "workspace_type IN ('education', 'business', 'research')",
            name="role_workspace_type_enum",
        ),
    )
    op.create_index("ix_roles_workspace_id", "roles", ["workspace_id"])

    op.create_table(
        "role_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _uuid_fk("role_assignments", "workspace_id", "workspaces.id", "CASCADE", nullable=False),
        _uuid_fk("role_assignments", "user_id", "users.id", "CASCADE", nullable=False),
        _uuid_fk("role_assignments", "role_id", "roles.id", "CASCADE", nullable=False),
        _uuid_fk("role_assignments", "department_id", "departments.id", "SET NULL"),
        _uuid_fk("role_assignments", "team_id", "teams.id", "SET NULL"),
        _uuid_fk("role_assignments", "job_title_id", "job_titles.id", "SET NULL"),
        _uuid_fk("role_assignments", "manager_user_id", "users.id", "SET NULL"),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        _uuid_fk("role_assignments", "created_by_user_id", "users.id", "SET NULL"),
        *_timestamps(),
        sa.CheckConstraint(
            "manager_user_id IS NULL OR manager_user_id != user_id",
            name="assignment_manager_not_self",
        ),
        sa.CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="assignment_date_order",
        ),
    )
    op.create_index("ix_role_assignments_workspace_id", "role_assignments", ["workspace_id"])
    op.create_index("ix_role_assignments_user_id", "role_assignments", ["user_id"])
    op.create_index("ix_role_assignments_role_id", "role_assignments", ["role_id"])
    op.create_index("idx_role_assignments_ws_user", "role_assignments", ["workspace_id", "user_id"])
    op.create_index("idx_role_assignments_ws_role", "role_assignments", ["workspace_id", "role_id"])

    op.create_table(
        "collaboration_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _uuid_fk("collaboration_tasks", "workspace_id", "workspaces.id", "CASCADE", nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("task_type", sa.String(length=24), nullable=False, server_default="task"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="open"),
        _uuid_fk(
            "collaboration_tasks", "created_by_user_id", "users.id", "CASCADE", nullable=False
        ),
        _uuid_fk("collaboration_tasks", "assignee_user_id", "users.id", "SET NULL"),
        _uuid_fk("collaboration_tasks", "department_id", "departments.id", "SET NULL"),
        _uuid_fk("collaboration_tasks", "team_id", "teams.id", "SET NULL"),
        _uuid_fk("collaboration_tasks", "document_id", "documents.id", "SET NULL"),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("task_type IN ('task', 'review', 'approval')", name="task_type_enum"),
        sa.CheckConstraint(
            "status IN ('open', 'in_review', 'approved', 'changes_requested', 'completed')",
            name="task_status_enum",
        ),
    )
    op.create_index("ix_collaboration_tasks_workspace_id", "collaboration_tasks", ["workspace_id"])
    op.create_index(
        "index_collaboration_tasks_ws_status", "collaboration_tasks", ["workspace_id", "status"]
    )
    op.create_index(
        "idx_collaboration_tasks_assignee",
        "collaboration_tasks",
        ["workspace_id", "assignee_user_id"],
    )

    op.create_table(
        "task_comments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _uuid_fk("task_comments", "workspace_id", "workspaces.id", "CASCADE", nullable=False),
        _uuid_fk("task_comments", "task_id", "collaboration_tasks.id", "CASCADE", nullable=False),
        _uuid_fk("task_comments", "author_user_id", "users.id", "CASCADE", nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_task_comments_workspace_id", "task_comments", ["workspace_id"])
    op.create_index("ix_task_comments_task_id", "task_comments", ["task_id"])
    op.create_index("idx_task_comments_task", "task_comments", ["task_id", "created_at"])

    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _uuid_fk("notifications", "workspace_id", "workspaces.id", "CASCADE", nullable=False),
        _uuid_fk("notifications", "user_id", "users.id", "CASCADE", nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("link_path", sa.String(length=500), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_notifications_workspace_id", "notifications", ["workspace_id"])
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("idx_notifications_user_unread", "notifications", ["user_id", "read_at"])

    for tbl in _TENANT_TABLES:
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {tbl}_tenant_isolation ON {tbl}
            USING (workspace_id = NULLIF(current_setting('app.current_workspace_id', true), '')::uuid)
            WITH CHECK (workspace_id = NULLIF(current_setting('app.current_workspace_id', true), '')::uuid)
            """
        )


def downgrade() -> None:
    for tbl in reversed(_TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON {tbl}")
    op.drop_table("notifications")
    op.drop_table("task_comments")
    op.drop_table("collaboration_tasks")
    op.drop_table("role_assignments")
    op.drop_table("roles")
    op.drop_table("job_titles")
    op.drop_table("team_members")
    op.drop_table("teams")
    op.drop_table("departments")
    op.drop_column("workspaces", "workspace_type")
