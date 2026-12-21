"""Backend entitlement & workspace usage metering (never rely on frontend hiding alone)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing.plans import DEFAULT_PROTOTYPE_PLAN_ID, PLAN_CATALOG, PlanDefinition
from app.models.billing import WorkspaceSubscription
from app.models.chat import Message
from app.models.document import Document, DocumentVersion
from app.models.workspace import WorkspaceMembership


async def get_or_create_subscription(
    session: AsyncSession, workspace_id: uuid.UUID
) -> WorkspaceSubscription:
    sub = (
        await session.execute(
            select(WorkspaceSubscription).where(WorkspaceSubscription.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if sub is None:
        sub = WorkspaceSubscription(
            workspace_id=workspace_id,
            plan_id=DEFAULT_PROTOTYPE_PLAN_ID,
            billing_cycle="monthly",
            status="active_demo",
            billing_provider="prototype",
            is_prototype=True,
        )
        session.add(sub)
        await session.flush()
    return sub


def get_effective_plan(sub: WorkspaceSubscription) -> PlanDefinition:
    if sub.status == "canceled_demo":
        return PLAN_CATALOG["student_free"]
    return PLAN_CATALOG.get(sub.plan_id, PLAN_CATALOG[DEFAULT_PROTOTYPE_PLAN_ID])


async def compute_workspace_usage(
    session: AsyncSession, workspace_id: uuid.UUID
) -> dict[str, int]:
    """Measure live documents, storage bytes, monthly AI questions, and seat count."""
    doc_count = (
        await session.execute(
            select(func.count(Document.id)).where(
                Document.workspace_id == workspace_id, Document.deleted_at.is_(None)
            )
        )
    ).scalar_one()

    storage_bytes = (
        await session.execute(
            select(func.coalesce(func.sum(DocumentVersion.byte_size), 0))
            .join(Document, Document.id == DocumentVersion.document_id)
            .where(Document.workspace_id == workspace_id, Document.deleted_at.is_(None))
        )
    ).scalar_one()

    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    ai_questions = (
        await session.execute(
            select(func.count(Message.id)).where(
                Message.workspace_id == workspace_id,
                Message.role == "user",
                Message.created_at >= month_start,
            )
        )
    ).scalar_one()

    seats = (
        await session.execute(
            select(func.count(WorkspaceMembership.id)).where(
                WorkspaceMembership.workspace_id == workspace_id
            )
        )
    ).scalar_one()

    return {
        "documents": int(doc_count),
        "storage_bytes": int(storage_bytes),
        "ai_questions_this_month": int(ai_questions),
        "seats": int(seats),
    }


async def enforce_upload_entitlement(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    incoming_bytes: int,
) -> PlanDefinition:
    sub = await get_or_create_subscription(session, workspace_id)
    plan = get_effective_plan(sub)
    usage = await compute_workspace_usage(session, workspace_id)

    if usage["documents"] >= plan.max_documents:
        raise HTTPException(
            status_code=403,
            detail=(
                f"Document limit reached for the {plan.name} plan "
                f"({plan.max_documents} documents). "
                "Delete older files or switch plans in Pricing (demo mode)."
            ),
        )
    if usage["storage_bytes"] + incoming_bytes > plan.max_storage_bytes:
        cap_mb = plan.max_storage_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=403,
            detail=(
                f"Workspace storage limit exceeded for {plan.name} ({cap_mb} MB total). "
                "Upgrade in Pricing (demo mode) or remove unused documents."
            ),
        )
    return plan


async def enforce_ai_question_entitlement(
    session: AsyncSession, workspace_id: uuid.UUID
) -> PlanDefinition:
    sub = await get_or_create_subscription(session, workspace_id)
    plan = get_effective_plan(sub)
    usage = await compute_workspace_usage(session, workspace_id)
    if usage["ai_questions_this_month"] >= plan.max_monthly_ai_questions:
        raise HTTPException(
            status_code=403,
            detail=(
                f"Monthly AI question limit reached for {plan.name} "
                f"({plan.max_monthly_ai_questions}/month). Switch demo plans in Pricing."
            ),
        )
    return plan


async def enforce_feature_entitlement(
    session: AsyncSession, workspace_id: uuid.UUID, feature: str
) -> dict[str, Any]:
    sub = await get_or_create_subscription(session, workspace_id)
    plan = get_effective_plan(sub)
    allowed = {
        "compare": plan.allow_compare,
        "workflows": plan.allow_workflows,
        "exports": plan.allow_exports,
    }.get(feature, True)
    if not allowed:
        raise HTTPException(
            status_code=403,
            detail=(
                f"The '{feature}' capability requires Student Plus or higher "
                "(switchable in demo Pricing)."
            ),
        )
    return plan.to_dict()
