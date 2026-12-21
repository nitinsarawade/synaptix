"""Provider-independent billing adapter interface & M2 non-transactional prototype adapter.

TODO (M3 Live Billing):
  - Implement RazorpayBillingAdapter (India UPI/Cards/NetBanking via Razorpay Orders +
    HMAC-SHA256 webhook verification using `RAZORPAY_WEBHOOK_SECRET`).
  - Implement StripeBillingAdapter (International SaaS checkout + Stripe signature verification
    using `STRIPE_WEBHOOK_SECRET`).
  - Never collect, log, or store raw PAN/card details inside Synaptix.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SubscriptionChangeOutcome:
    plan_id: str
    billing_cycle: str
    status: str
    provider: str
    amount_inr: int
    is_prototype: bool
    confirmation_message: str


class PrototypeBillingAdapter:
    """Demonstration subscription adapter that records plan selection without charging money."""

    provider_name = "prototype"

    def switch_plan(
        self,
        plan_id: str,
        billing_cycle: str,
        monthly_price_inr: int | None,
        yearly_price_inr: int | None,
    ) -> SubscriptionChangeOutcome:
        amount = 0
        if billing_cycle == "yearly" and yearly_price_inr is not None:
            amount = yearly_price_inr
        elif monthly_price_inr is not None:
            amount = monthly_price_inr

        status = "contact_requested_demo" if plan_id == "enterprise" else "active_demo"
        msg = (
            "Enterprise inquiry recorded in demo mode. No payment was collected."
            if plan_id == "enterprise"
            else "Demo subscription updated. No payment was collected."
        )
        return SubscriptionChangeOutcome(
            plan_id=plan_id,
            billing_cycle=billing_cycle,
            status=status,
            provider=self.provider_name,
            amount_inr=amount,
            is_prototype=True,
            confirmation_message=msg,
        )

    def cancel_plan(self, plan_id: str) -> SubscriptionChangeOutcome:
        return SubscriptionChangeOutcome(
            plan_id=plan_id,
            billing_cycle="monthly",
            status="canceled_demo",
            provider=self.provider_name,
            amount_inr=0,
            is_prototype=True,
            confirmation_message=(
                "Demo subscription canceled. Workspace moved to demonstration cancellation state; "
                "no refund or payment action was executed."
            ),
        )
