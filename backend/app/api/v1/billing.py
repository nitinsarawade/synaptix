"""Prototype subscription & pricing API endpoints (no real payment collection)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing.adapter import PrototypeBillingAdapter
from app.billing.entitlements import (
    compute_workspace_usage,
    get_effective_plan,
    get_or_create_subscription,
)
from app.billing.plans import PLAN_CATALOG
from app.core.security import require_workspace
from app.db.session import get_db_session
from app.models.billing import BillingEvent
from app.models.workspace import WorkspaceMembership

router = APIRouter(tags=["billing"])


class ChangePlanRequest(BaseModel):
    plan_id: str
    billing_cycle: Literal["monthly", "yearly"] = "monthly"


@router.get("/billing/plans")
async def list_public_plans() -> dict[str, Any]:
    """Return editable prototype plan catalog without requiring workspace auth."""
    return {
        "prototype_mode": True,
        "currency": "INR",
        "notice": (
            "Prototype pricing shown for demonstration only. "
            "No real payment processing or paid activation is enabled."
        ),
        "plans": [p.to_dict() for p in PLAN_CATALOG.values()],
    }


@router.get("/workspaces/{workspace_id}/subscription")
async def get_workspace_subscription(
    workspace_id: uuid.UUID,
    _m: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    sub = await get_or_create_subscription(session, workspace_id)
    await session.commit()
    plan = get_effective_plan(sub)
    usage = await compute_workspace_usage(session, workspace_id)

    events = (
        (
            await session.execute(
                select(BillingEvent)
                .where(BillingEvent.workspace_id == workspace_id)
                .order_by(BillingEvent.created_at.desc())
                .limit(15)
            )
        )
        .scalars()
        .all()
    )
    return {
        "prototype_mode": True,
        "notice": "Demonstration subscription state. No real payment method is stored or charged.",
        "subscription": {
            "id": str(sub.id),
            "workspace_id": str(workspace_id),
            "plan_id": sub.plan_id,
            "billing_cycle": sub.billing_cycle,
            "status": sub.status,
            "provider": sub.billing_provider,
            "is_prototype": sub.is_prototype,
            "current_period_start": sub.current_period_start.isoformat(),
            "current_period_end": (
                sub.current_period_end.isoformat() if sub.current_period_end else None
            ),
            "canceled_at": sub.canceled_at.isoformat() if sub.canceled_at else None,
        },
        "active_plan": plan.to_dict(),
        "usage": {
            **usage,
            "storage_mb": round(usage["storage_bytes"] / (1024 * 1024), 2),
        },
        "billing_history": [
            {
                "id": str(ev.id),
                "event_type": ev.event_type,
                "plan_id": ev.plan_id,
                "billing_cycle": ev.billing_cycle,
                "amount_inr": ev.amount_inr,
                "note": ev.note,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in events
        ],
    }


@router.post("/workspaces/{workspace_id}/subscription/select")
async def select_prototype_plan(
    workspace_id: uuid.UUID,
    payload: ChangePlanRequest,
    membership: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Switch the workspace's active demonstration plan without collecting payment."""
    target = PLAN_CATALOG.get(payload.plan_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Selected plan does not exist.")

    sub = await get_or_create_subscription(session, workspace_id)
    outcome = PrototypeBillingAdapter().switch_plan(
        plan_id=target.plan_id,
        billing_cycle=payload.billing_cycle,
        monthly_price_inr=target.monthly_price_inr,
        yearly_price_inr=target.yearly_price_inr,
    )

    now = datetime.now(UTC)
    period_days = 365 if payload.billing_cycle == "yearly" else 30
    sub.plan_id = outcome.plan_id
    sub.billing_cycle = outcome.billing_cycle
    sub.status = outcome.status
    sub.billing_provider = outcome.provider
    sub.is_prototype = True
    sub.current_period_start = now
    sub.current_period_end = now + timedelta(days=period_days)
    sub.canceled_at = None

    session.add(
        BillingEvent(
            workspace_id=workspace_id,
            actor_user_id=membership.user_id,
            event_type="plan_switched_demo",
            plan_id=outcome.plan_id,
            billing_cycle=outcome.billing_cycle,
            amount_inr=outcome.amount_inr,
            provider=outcome.provider,
            note=outcome.confirmation_message,
            metadata_json={"prototype": True, "payment_collected": False},
        )
    )
    await session.commit()
    return {
        "prototype_mode": True,
        "payment_collected": False,
        "confirmation_message": outcome.confirmation_message,
        "plan": target.to_dict(),
        "subscription_status": sub.status,
    }


@router.post("/workspaces/{workspace_id}/subscription/cancel")
async def cancel_prototype_subscription(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Place the demonstration subscription in canceled state cleanly."""
    sub = await get_or_create_subscription(session, workspace_id)
    outcome = PrototypeBillingAdapter().cancel_plan(sub.plan_id)
    sub.status = outcome.status
    sub.canceled_at = datetime.now(UTC)

    session.add(
        BillingEvent(
            workspace_id=workspace_id,
            actor_user_id=membership.user_id,
            event_type="subscription_canceled_demo",
            plan_id=sub.plan_id,
            billing_cycle=sub.billing_cycle,
            amount_inr=0,
            provider=outcome.provider,
            note=outcome.confirmation_message,
            metadata_json={"prototype": True, "payment_collected": False},
        )
    )
    await session.commit()
    return {
        "prototype_mode": True,
        "confirmation_message": outcome.confirmation_message,
        "subscription_status": sub.status,
    }
