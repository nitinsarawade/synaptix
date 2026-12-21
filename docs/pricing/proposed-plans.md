# Proposed Subscription Plans & Billing Prototype (INR)

> **Prototype Disclaimer:** All subscription plans, rupee prices, and plan switching actions in M2 operate strictly in **Demo / Prototype Mode** (`billing_provider="prototype"`, `payment_collected=False`). No real credit card collection, Razorpay checkout, Stripe charge, or paid account activation occurs.

## 1. Editable INR Catalog (`backend/app/billing/plans.py`)

| Tier | Plan ID | Monthly (INR) | Yearly (INR) | Docs Cap | Storage | AI Questions/Mo | Seats |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Student Free | `student_free` | ₹0 | ₹0 | 10 | 60 MB | 30 | 1 |
| Student Plus | `student_plus` | ₹199 | ₹1,990 | 100 | 512 MB | 500 | 1 |
| Researcher | `researcher` | ₹799 | ₹7,990 | 300 | 2 GB | 2,000 | 3 |
| Business Starter | `business_starter` | ₹25,000 | ₹2,50,000 | 2,500 | 10 GB | 10,000 | 25 |
| Business Growth | `business_growth` | ₹30,000 | ₹3,00,000 | 10,000 | 50 GB | 30,000 | 50 |
| Enterprise | `enterprise` | Contact Sales | Custom | 50,000 | 250 GB | 100,000 | 250 |

*Note: New demo workspaces initialize on `student_plus` (`DEFAULT_PROTOTYPE_PLAN_ID`) so multi-document comparison and workflow evaluation work immediately without artificial friction.*

## 2. Server-Side Entitlement Enforcement (`backend/app/billing/entitlements.py`)

Entitlements are enforced strictly in FastAPI routes (not merely hidden in UI):
- `enforce_upload_entitlement`: checks workspace document count and active storage bytes against the active plan before accepting uploads (`403` when exceeded).
- `enforce_ai_question_entitlement`: counts monthly user AI prompts against `max_monthly_ai_questions`.
- `enforce_feature_entitlement`: gates `compare` / `workflows` when switched down to `student_free`.

## 3. Future Payment Integration Boundary (`backend/app/billing/adapter.py`)

`BillingProviderAdapter` defines clean `.switch_plan(...)` and `.cancel_plan(...)` contracts so Razorpay (`RAZORPAY_KEY_ID`, `RAZORPAY_WEBHOOK_SECRET`) or Stripe (`STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`) checkout + verified webhooks can replace `PrototypeBillingAdapter` cleanly later without altering UI or entitlement queries.
