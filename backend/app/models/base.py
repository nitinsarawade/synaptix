"""Declarative metadata aggregator for Alembic and ORM callers."""

from __future__ import annotations

from app.db.base import Base
from app.models.access import DocumentShare, WorkspaceGroup, WorkspaceGroupMember
from app.models.analytics import Analysis, Chart, Dataset
from app.models.billing import BillingEvent, RevokedToken, WorkspaceSubscription
from app.models.chat import Citation, Conversation, Message
from app.models.chunk import DocumentChunk
from app.models.document import (
    Document,
    DocumentVersion,
    ExtractedSection,
    ExtractedTable,
    ProcessingJob,
)
from app.models.organization import (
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
from app.models.policy import BusinessPolicy, PolicyCollection, PolicyVersion
from app.models.workflow import (
    AuditEvent,
    ExportArtefact,
    Feedback,
    RagEvalRun,
    Workflow,
    WorkflowRun,
    WorkflowStepRun,
)
from app.models.workspace import ApiKey, User, Workspace, WorkspaceMembership

__all__ = [
    "Analysis",
    "ApiKey",
    "AuditEvent",
    "Base",
    "BillingEvent",
    "BusinessPolicy",
    "Chart",
    "Citation",
    "CollaborationTask",
    "Conversation",
    "Dataset",
    "Department",
    "Document",
    "DocumentChunk",
    "DocumentShare",
    "DocumentVersion",
    "ExportArtefact",
    "ExtractedSection",
    "ExtractedTable",
    "Feedback",
    "JobTitle",
    "Message",
    "Notification",
    "PolicyCollection",
    "PolicyVersion",
    "ProcessingJob",
    "RagEvalRun",
    "RevokedToken",
    "Role",
    "RoleAssignment",
    "TaskComment",
    "Team",
    "TeamMember",
    "User",
    "Workflow",
    "WorkflowRun",
    "WorkflowStepRun",
    "Workspace",
    "WorkspaceGroup",
    "WorkspaceGroupMember",
    "WorkspaceMembership",
    "WorkspaceSubscription",
]
