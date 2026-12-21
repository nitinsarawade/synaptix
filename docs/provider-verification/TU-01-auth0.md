# TU-01 — Auth0 plan, entitlements, pricing, privacy and region

**Status: OPEN — owner decision required.**
Snapshot date: **2026-12-03**. No Auth0 account exists; nothing was provisioned.

Approved architecture (assignment §3, OD baseline): **Auth0 with OIDC and
server-side authorisation**. Note that DOC-01 DR-11 and DOC-03 §11 still describe
Auth0 as an *open* option and favour self-hosted JWT; the assignment's approved
baseline supersedes them. See `PHASE0_HANDOFF_REPORT.md` §4.

---

## 1. Plan tiers and headline pricing — VERIFIED

Source: <https://auth0.com/pricing> and <https://auth0.com/llms-full.txt> (read 2026-12-03).

| Plan | B2C starting price | B2B starting price | MAUs at starting price |
| --- | --- | --- | --- |
| Free | $0 / month | $0 / month | Up to 25,000 |
| Essentials | $35 / month | $150 / month | 500 |
| Professional | $240 / month | $800 / month | 500 |
| Enterprise | Contact sales | Contact sales | Custom |

## 2. Entitlements that affect Synaptix — VERIFIED

**Free plan includes:** up to 25,000 MAU; **1 custom domain** (credit-card
verification required); passwordless authentication; unlimited social connections
(subject to system limits); **5 Organizations**; brand customisation; basic attack
protection; **community support**; 1 enterprise connection; self-service SSO; SCIM.

**Essentials adds:** higher auth/API/feature limits; **Pro MFA**; RBAC per
organisation; 10 organisations; audit-log streaming to Datadog/Splunk/AWS/Azure;
**separate production and development environments**; standard support.

**Professional adds:** enhanced attack protection; ability to use an existing user
database for logins; enterprise MFA.

## 3. Region and data residency — VERIFIED

Source: <https://auth0.com/docs/get-started/auth0-overview/create-tenants>.

Public-cloud localities a tenant can be pinned to: **AU, CA, EU (EU, EU-2), JP, UK,
US (US, US-3, US-4, US-5)**. The chosen region determines the tenant domain and
where tenant data is hosted; sub-localities are assigned by Auth0. Private Cloud
(Azure) is a separately contracted deployment with its own region list.

## 4. Privacy, subprocessors and DPA — PARTIALLY VERIFIED

- **VERIFIED:** Okta publishes an authorised subprocessor list covering Auth0
  (formerly Customer Identity Cloud), including hosting region choices:
  <https://www.okta.com/legal/trustandcompliance/subprocessors>.
- **VERIFIED:** the Okta Data Processing Addendum applies to both Okta Workforce
  Identity Cloud and Auth0 Customer Identity Cloud; it is obtained through Okta's
  Trust & Compliance documentation (Auth0 Support article, updated 2026-09-02).
- **VERIFIED:** EU is an available public-cloud data region (see §3).
- **UNVERIFIED:** the specific retention period Auth0 applies to tenant logs and
  user profile data on each plan; whether the Free plan's DPA terms match the paid
  plans; whether any subprocessor used by the Free plan differs.

## 5. What Synaptix actually needs from Auth0 (assessment, not verified)

| Requirement | Assessment |
| --- | --- |
| OIDC web application with server-side token handling | Standard Auth0 capability |
| Separate callback URLs for local, preview and production origins | Localhost and the deployed origins are separate applications/URLs. **The Free plan does not include separate production and development *environments*** (Essentials does), so the plan choice depends on how preview deployments are handled. **Needs owner confirmation.** |
| Per-workspace roles (owner/editor/viewer) | Synaptix stores membership and roles in its own `workspace_memberships` table (DOC-06 §5.1), so Auth0 roles are **not** required; authorisation stays server-side per the approved baseline. |
| Organisations feature | **Not required**: workspace isolation is implemented in PostgreSQL with RLS, not with Auth0 Organizations. This avoids modelling tenancy twice. |
| Machine-to-machine tokens | Only if a service-to-service call is introduced; none is defined in Phase 0. |
| Commercial/production use on the Free plan | **UNVERIFIED.** The pricing page does not state whether the Free tier may serve commercial production traffic. Owner/legal must confirm before relying on it. |

## 6. Cost exposure (unverified modelling)

MAU-based billing means the cost driver is monthly active *authenticated users*,
not documents or workspaces. At the expected exhibition scale (tens of users) the
Free tier's 25,000 MAU limit is not the binding constraint; the binding
constraints are environment separation, MFA and support. No cost forecast is
recorded here because it would be an assumption.

## 7. Decision needed from the owner

1. **Plan:** Free (lowest cost, community support, single environment) vs
   Essentials (separate dev/prod environments, Pro MFA, log streaming, $35/month
   B2C). Recommendation for review: **Essentials B2C** once a hosted preview
   exists; Free for local-only work.
2. **Region:** EU is available and is the default recommendation when the user base
   or data-protection posture is EU-oriented; otherwise US. This is an owner/legal
   decision.
3. **Privacy:** confirm the DPA is acceptable and record the retention position.
4. **Callback origins:** decide how Vercel preview deployments authenticate
   (single fixed preview origin vs. per-deployment application entries).

## 8. What Phase 0 did and did not do

- **Did:** reserve `AUTH0_*` placeholder keys in `.env.example` (values are
  placeholders, not credentials).
- **Did not:** create a tenant, install an Auth0 SDK, implement login, or store any
  secret. Auth flows remain explicitly out of scope for Phase 0.
