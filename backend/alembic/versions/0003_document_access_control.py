"""Add document ownership, visibility, explicit sharing grants and workspace groups.

Default privacy rule: every new document is private to its uploader. Existing rows get
`owner_user_id = NULL` (legacy workspace-readable) and `visibility = 'private'`; the
application treats NULL ownership as legacy workspace-visible for data compatibility.

Revision ID: 0003_document_access_control
Revises: 0002_billing_and_security
Create Date: 2026-12-20
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_document_access_control"
down_revision = "0002_billing_and_security"
branch_labels = None
depends_on = None

_TENANT_TABLES = ("workspace_groups", "workspace_group_members", "document_shares")


def upgrade() -> None:
    # -- documents: uploader ownership + explicit visibility -------------------------------
    op.add_column(
        "documents",
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "documents",
        sa.Column(
            "visibility",
            sa.String(length=16),
            nullable=False,
            server_default="private",
        ),
    )
    op.create_index("ix_documents_owner_user_id", "documents", ["owner_user_id"])
    op.create_check_constraint(
        "doc_visibility_enum", "documents", "visibility IN ('private', 'workspace')"
    )

    # -- exports: creator ownership ------------------------------------------------------
    op.add_column(
        "export_artefacts",
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_export_artefacts_created_by_user_id", "export_artefacts", ["created_by_user_id"]
    )

    # -- workspace groups -----------------------------------------------------------------
    op.create_table(
        "workspace_groups",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("workspace_id", "name", name="uq_workspace_groups_ws_name"),
    )
    op.create_index("ix_workspace_groups_workspace_id", "workspace_groups", ["workspace_id"])

    op.create_table(
        "workspace_group_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "group_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspace_groups.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "added_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("group_id", "user_id", name="uq_group_members_group_user"),
    )
    op.create_index(
        "ix_workspace_group_members_workspace_id", "workspace_group_members", ["workspace_id"]
    )
    op.create_index("ix_workspace_group_members_group_id", "workspace_group_members", ["group_id"])
    op.create_index("ix_workspace_group_members_user_id", "workspace_group_members", ["user_id"])

    # -- explicit, revocable document shares ----------------------------------------------
    op.create_table(
        "document_shares",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "grantee_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "grantee_group_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspace_groups.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "granted_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "(grantee_user_id IS NOT NULL AND grantee_group_id IS NULL) OR "
            "(grantee_user_id IS NULL AND grantee_group_id IS NOT NULL)",
            name="document_share_single_grantee",
        ),
    )
    op.create_index("ix_document_shares_workspace_id", "document_shares", ["workspace_id"])
    op.create_index("ix_document_shares_document_id", "document_shares", ["document_id"])
    op.create_index("ix_document_shares_grantee_user_id", "document_shares", ["grantee_user_id"])
    op.create_index("ix_document_shares_grantee_group_id", "document_shares", ["grantee_group_id"])
    op.create_index(
        "uq_document_shares_doc_user",
        "document_shares",
        ["document_id", "grantee_user_id"],
        unique=True,
    )
    op.create_index(
        "uq_document_shares_doc_group",
        "document_shares",
        ["document_id", "grantee_group_id"],
        unique=True,
    )

    # -- PostgreSQL RLS tenant isolation for the new tables --------------------------------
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
        op.drop_table(tbl)

    op.drop_index("ix_export_artefacts_created_by_user_id", table_name="export_artefacts")
    op.drop_column("export_artefacts", "created_by_user_id")

    op.drop_constraint("doc_visibility_enum", "documents", type_="check")
    op.drop_index("ix_documents_owner_user_id", table_name="documents")
    op.drop_column("documents", "visibility")
    op.drop_column("documents", "owner_user_id")
