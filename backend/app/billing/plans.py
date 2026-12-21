"""Editable prototype plan catalog and entitlements for Synaptix (INR prototype pricing)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

AudienceCategory = Literal["student", "researcher", "corporate"]


@dataclass(frozen=True)
class PlanDefinition:
    plan_id: str
    name: str
    audience: AudienceCategory
    monthly_price_inr: int | None
    yearly_price_inr: int | None
    tagline: str
    recommended: bool
    max_documents: int
    max_storage_bytes: int
    max_monthly_ai_questions: int
    max_seats: int
    allow_compare: bool
    allow_workflows: bool
    allow_exports: bool
    features: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "name": self.name,
            "audience": self.audience,
            "monthly_price_inr": self.monthly_price_inr,
            "yearly_price_inr": self.yearly_price_inr,
            "tagline": self.tagline,
            "recommended": self.recommended,
            "limits": {
                "max_documents": self.max_documents,
                "max_storage_bytes": self.max_storage_bytes,
                "max_storage_mb": round(self.max_storage_bytes / (1024 * 1024), 1),
                "max_monthly_ai_questions": self.max_monthly_ai_questions,
                "max_seats": self.max_seats,
            },
            "capabilities": {
                "compare": self.allow_compare,
                "workflows": self.allow_workflows,
                "exports": self.allow_exports,
            },
            "features": list(self.features),
            "pricing_status": "proposed_prototype",
        }


PLAN_CATALOG: dict[str, PlanDefinition] = {
    "student_free": PlanDefinition(
        plan_id="student_free",
        name="Student Free",
        audience="student",
        monthly_price_inr=0,
        yearly_price_inr=0,
        tagline="Essential personal study summaries and citations.",
        recommended=False,
        max_documents=10,
        max_storage_bytes=60 * 1024 * 1024,  # 60 MB so single <=50 MB test upload fits
        max_monthly_ai_questions=30,
        max_seats=1,
        allow_compare=False,
        allow_workflows=False,
        allow_exports=True,
        features=(
            "Up to 10 active documents (60 MB storage)",
            "Document summaries & structural outline",
            "30 source-verified AI questions per month",
            "Basic insights & page citations",
            "Personal workspace (1 seat)",
        ),
    ),
    "student_plus": PlanDefinition(
        plan_id="student_plus",
        name="Student Plus",
        audience="student",
        monthly_price_inr=199,
        yearly_price_inr=1990,
        tagline="Higher study limits, comparison matrix, and exportable notes.",
        recommended=True,
        max_documents=100,
        max_storage_bytes=512 * 1024 * 1024,
        max_monthly_ai_questions=500,
        max_seats=1,
        allow_compare=True,
        allow_workflows=True,
        allow_exports=True,
        features=(
            "Up to 100 active documents (512 MB storage)",
            "500 AI questions per month with citations",
            "Multi-document comparison & advanced insights",
            "Study workflows & PDF/Markdown exports",
            "Extended conversation history",
        ),
    ),
    "researcher": PlanDefinition(
        plan_id="researcher",
        name="Researcher",
        audience="researcher",
        monthly_price_inr=799,
        yearly_price_inr=7990,
        tagline="Built for papers, deep methodology Q&A, and interactive charts.",
        recommended=True,
        max_documents=300,
        max_storage_bytes=2 * 1024 * 1024 * 1024,
        max_monthly_ai_questions=2000,
        max_seats=1,
        allow_compare=True,
        allow_workflows=True,
        allow_exports=True,
        features=(
            "Up to 300 active documents (2 GB storage)",
            "2,000 evidence-linked AI questions per month",
            "Cross-paper methodology & finding comparison",
            "Interactive Data Studio & CSV/PNG chart exports",
            "Reusable multi-step research workflows",
        ),
    ),
    "business_starter": PlanDefinition(
        plan_id="business_starter",
        name="Business Starter",
        audience="corporate",
        monthly_price_inr=25000,
        yearly_price_inr=250000,
        tagline="Collaborative workspace with role-based access for small teams.",
        recommended=True,
        max_documents=1500,
        max_storage_bytes=10 * 1024 * 1024 * 1024,
        max_monthly_ai_questions=10000,
        max_seats=10,
        allow_compare=True,
        allow_workflows=True,
        allow_exports=True,
        features=(
            "Up to 10 team seats & shared workspace library",
            "Owner / Editor / Viewer role permissions",
            "Up to 1,500 documents (10 GB storage)",
            "10,000 team AI questions per month",
            "Workspace usage metering & priority support label",
        ),
    ),
    "business_growth": PlanDefinition(
        plan_id="business_growth",
        name="Business Growth",
        audience="corporate",
        monthly_price_inr=30000,
        yearly_price_inr=300000,
        tagline="Higher capacity and administrative controls for growing departments.",
        recommended=False,
        max_documents=5000,
        max_storage_bytes=25 * 1024 * 1024 * 1024,
        max_monthly_ai_questions=30000,
        max_seats=25,
        allow_compare=True,
        allow_workflows=True,
        allow_exports=True,
        features=(
            "Everything in Business Starter up to 25 seats",
            "Up to 5,000 documents (25 GB storage)",
            "30,000 team AI questions per month",
            "Expanded workflow capacity & administrative controls",
            "Priority support label",
        ),
    ),
    "enterprise": PlanDefinition(
        plan_id="enterprise",
        name="Enterprise",
        audience="corporate",
        monthly_price_inr=None,
        yearly_price_inr=None,
        tagline="Custom deployment, SSO/SCIM, retention policies, and dedicated support.",
        recommended=False,
        max_documents=100000,
        max_storage_bytes=500 * 1024 * 1024 * 1024,
        max_monthly_ai_questions=500000,
        max_seats=500,
        allow_compare=True,
        allow_workflows=True,
        allow_exports=True,
        features=(
            "Custom seats, document limits, and private storage buckets",
            "Enterprise SSO / SCIM identity options",
            "Custom retention & purge schedules",
            "Dedicated security architecture review",
        ),
    ),
}

DEFAULT_PROTOTYPE_PLAN_ID = "student_plus"
