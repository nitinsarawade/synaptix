# Business Policy Centre

## Purpose

The Policy Centre turns selected workspace documents into governed company policies. Employees and workspace members can ask questions in **Business policy mode** and receive answers grounded only in policies that are published, currently effective and readable by them. Draft, under-review, approved-but-unpublished, expired, superseded and withdrawn policies are excluded from Business-mode answers.

## Data Model

Migration `backend/alembic/versions/0004_policy_management.py` (with later collaboration additions in `0005_multi_role_collaboration.py`) adds three tables (with tenant RLS policies on PostgreSQL and additive creation in the local SQLite schema):

- **`policy_collections`** — grouping within a workspace (`name` unique per workspace, optional `description`, `created_by_user_id`).
- **`business_policies`** — `title`, `description`, `status`, `collection_id`, source `document_id`, `owner_user_id`, `approver_user_id`, current `version_label`, `effective_date`, `expiry_date`, `review_note`, `created_by_user_id`, timestamps (`published_at`, `created_at`, `updated_at`).
- **`policy_versions`** — immutable per-policy snapshots: `version_label`, `document_id`, optional `document_version_id`, `change_summary`, `status`, `effective_date`, `expiry_date`, `approved_by_user_id`, `approved_by_name`, `published_at`, `created_by_user_id`, `created_at`.

Statuses: `draft`, `under_review`, `approved`, `published`, `superseded`, `withdrawn`.

## Lifecycle

```
draft --submit--> under_review --approve--> approved --publish--> published
  ^                    |                                            |
  |--return_to_draft---|                                            |
  |                                                                 |
  +--- (new version added: back to draft)                           |
                                                                    +--> superseded
  any non-withdrawn/non-superseded status --withdraw--> withdrawn
```

- **Submit for review** (`submit`): allowed from `draft` by an editor (owner, creator or workspace admin).
- **Approve** (`approve`): allowed from `under_review` by the designated approver or a workspace admin; optional review note is stored. A policy with no designated approver can be approved by a workspace admin (permission check is `is_admin or approver_user_id == current_user_id`).
- **Return to draft** (`return_to_draft`): allowed from `under_review` by an editor or the approver.
- **Publish** (`publish`): allowed only from `approved`; marks the policy and its current version `published`, sets `published_at`, and marks any earlier published versions `superseded`.
- **Supersede** (`supersede`): allowed from `published` by an editor.
- **Withdraw** (`withdraw`): allowed from `draft`, `under_review`, `approved` or `published` by an editor; policy becomes unavailable to Business mode.
- **Add version** (`POST .../versions`): creates a new immutable version row from a readable source document, updates the policy's current document/label/dates, and sets the policy status to `draft`. It is excluded from Business mode until it is approved and published again.

A policy is **effective** when `status == "published"` and `effective_date <= today <= expiry_date` (UTC date). Empty dates mean no lower/upper bound. `is_effective` is returned on every policy response.

## Permissions and Privacy

- Creating a policy requires a source document the caller can read. Listing, detail, versions and comparison filter policies through the same SQL readability predicate used by document access control; version comparison re-checks access to both source documents.
- Editing metadata, adding versions, submitting, publishing, superseding and withdrawing require `is_admin` (workspace owner role), `owner_user_id == caller`, or `created_by_user_id == caller`.
- Approving or returning requires `is_admin` or `approver_user_id == caller`.
- Workspace admins can manage policies but still cannot read source documents that were never shared with them; policy visibility follows source-document readability.

## API Endpoints

Base path: `/api/v1/workspaces/{workspace_id}`

| Method | Path | Description |
|---|---|---|
| GET | `/policy-collections` | List collections with policy counts |
| POST | `/policy-collections` | Create collection (`name`, optional `description`) |
| DELETE | `/policy-collections/{collection_id}` | Delete collection (policies become ungrouped) |
| GET | `/policies/summary` | Counts: total, by_status, published_effective, expiring_soon (30 days), missing_approver, collections |
| GET | `/policies` | List readable policies (optional `status`, `collection_id` query filters) |
| POST | `/policies` | Create draft policy from `document_id`, owner/approver, dates, version label and change summary |
| GET | `/policies/{policy_id}` | Policy detail with version history |
| PATCH | `/policies/{policy_id}` | Update title, description, collection, owner, approver, effective/expiry dates or review note |
| POST | `/policies/{policy_id}/transition` | Body `{action, note?}` with actions listed above |
| GET | `/policies/{policy_id}/versions` | List policy versions |
| POST | `/policies/{policy_id}/versions` | Add new version from another readable document; policy returns to `draft` |
| GET | `/policies/{policy_id}/versions/compare?from_version_id=&to_version_id=` | Re-check access to both source documents and return a line diff (`added_lines`, `removed_lines`, `truncated`, `diff[]`) |

Audit events with prefix `policy.` are written for collection creation/deletion, policy create/update, lifecycle transitions and version creation.

## Business Mode in the Assistant

`POST /workspaces/{workspace_id}/conversations/{conversation_id}/messages/stream` accepts:

```json
{ "query": "How many annual leave days do employees get?", "mode": "business" }
```

- `mode: "auto"` (default) — all documents readable by the user (minus any explicit document scope).
- `mode: "business"` — allowed document ids become `readable_document_ids ∩ business_policy_document_ids`, where `business_policy_document_ids` contains source documents of readable, `published`, currently effective policies. If no evidence supports an answer, the assistant returns the normal safe insufficient-evidence response with no citations and does not leak draft/expired content.
- `mode: "general"` — no workspace documents are searched; general guidance only.
- `mode: "research"` — currently shares the default document scope; dedicated research writing behaviour is planned.

Telemetry in the response includes `answer_mode`.

## Frontend

- Route: `/w/[workspaceId]/policies` — **Policy Centre** in the workspace navigation.
- Features: summary cards, collections create/delete, new-policy form (document, collection, owner, approver, dates, version, summary), status filters, per-policy lifecycle buttons with permission checks and review notes, expandable version history, add-version form, compare-version diff viewer, and an **Ask in Business mode** link to `/w/[workspaceId]/assistant?mode=business`.
- Assistant page has an **Answer Mode** selector (Workspace documents / Business policy mode / General knowledge) and sends `mode` with the question.

## Tests

`backend/tests/security/test_policy_lifecycle.py` (SQLite async test app) verifies:
- policy collections and draft creation with owner/approver names;
- Dave (employee role editor) asking in Business mode before publication gets no citations and no draft content, while Auto mode still finds workspace documents;
- employee cannot submit; owner submits; owner cannot approve own policy (unless admin); publish is rejected before approval; approver approves; publish succeeds;
- Business mode answers from the published version (v1) and not the draft version (v2 document);
- expired policy is excluded from Business mode;
- adding version 2 moves the policy to draft while version 1 remains published; version history and diff show both changed lines;
- access to a source document by another user does not leak policy list/compare data.

Run with:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q tests/security/test_policy_lifecycle.py
```

## Known Limitations / Not Yet Implemented

- PostgreSQL runtime RLS is generated offline only; live database verification is still required.
- No notification workflow for approvers, no multi-step approval chains, no separate policy-compliance report export or trend dashboard (summary counts only).
- Admin audit-log viewer UI is not built; events exist in the audit table.
- Business-mode answers still use the general RAG pipeline with the narrowed document scope; conflict/missing-policy disclosure beyond the existing safe abstention is not a separate composer feature.
- Manual browser review of the Policy Centre page was not completed in the implementation increment; lint, typecheck and production build pass.
