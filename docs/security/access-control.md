# Synaptix Document Access Control & Privacy Model

Status: **Implemented and verified** (Milestone 3 — P0 Access Control and Privacy Model).

This guide describes how Synaptix keeps uploaded documents private by default while allowing
owners to share them explicitly, and how every layer enforces the same rules.

## 1. Default security rule

A document uploaded by a user belongs to that uploader (`documents.owner_user_id`) and is
created with `visibility = 'private'`. Only the owner can list, open, search, cite, download,
export or obtain answers derived from it until the owner explicitly grants access.

Access can be granted only through explicit, auditable and revocable records:

| Grant | Stored as | Who can create it |
| --- | --- | --- |
| Share with one workspace member | `document_shares.grantee_user_id` | Document owner |
| Share with a workspace group | `document_shares.grantee_group_id` | Document owner |
| Publish to the whole workspace | `documents.visibility = 'workspace'` | Document owner |

If the document does not support an answer, Synaptix returns a neutral response:

> I couldn't verify this from the documents available to your account
> (`ERR_EVIDENCE_INSUFFICIENT`). Please contact the document owner or relevant department,
> or ask again once the relevant document is shared with you.

Restricted documents are not revealed by title, id, existence or "contains relevant
information" hints. Missing and restricted documents both return HTTP `404`.

## 2. Roles and responsibilities

Synaptix keeps **administrative control separate from content-reading permission**:

| Workspace role | Configuration powers | Default content access |
| --- | --- | --- |
| Workspace owner (administrator) | Manage members, roles, groups, settings, API keys | **No** access to other users' private uploads; only own uploads, explicit shares, or workspace-published documents |
| Editor (member) | Upload documents, ask questions, run analytics | Own uploads, documents shared with them or their groups, workspace-published documents |
| Viewer | Read and ask questions | Same read scope as Editor, without upload/create rights |
| Document owner (uploader) | Manage sharing, visibility and deletion of that document | That document |

A workspace administrator must hold an explicit share or the document must be published to
the workspace before they can read content they did not upload. Every such access is
auditable.

## 3. Enforcement layers

The same SQL predicate (`app.services.access_service.readable_documents_filter`) is applied
before any data is read:

- **Document listing / detail / download / signed URLs** — filtered at query time; signed
  download URLs re-check workspace membership *and* document ACL on every request, so a
  previously issued link stops working after a share is revoked.
- **Retrieval (RAG)** — eligible document IDs are resolved first and passed to
  `retrieve_candidates(allowed_document_ids=...)`; an empty allowed set returns zero
  candidates and never searches all documents. Restricted chunks are never scored, sent to a
  model, cited or stored.
- **Citations and chunk provenance** — citation chips only exist for accessible chunks;
  `/chunks/{id}` returns `404` for restricted documents.
- **Conversation history** — conversations are private to their creator. When a conversation
  is opened, citations are re-checked against current permissions. If any cited document is
  no longer accessible, the stored answer is redacted and its citations are hidden.
- **Analytics / Data Studio / Insights / Compare / Workflows** — datasets are readable only
  when their source document is readable; analyses are visible only when every input document
  is readable; requested document scopes are intersected with the accessible set.
- **Exports** — generated only from the current user's accessible documents and recorded with
  `created_by_user_id`; exports are private to their creator (legacy ownerless exports belong
  to workspace administrators).
- **Workspace dashboard** — counts, recent documents and recent jobs are computed only over
  accessible documents and the user's own conversations/exports.
- **Membership removal** — removing a member deletes their direct shares and group
  memberships for that workspace immediately.

Prompt instructions are never used as the security boundary.

## 4. API endpoints added

All routes are under `/api/v1/workspaces/{workspace_id}`:

- `GET /members`, `POST /members`, `PATCH /members/{user_id}`, `DELETE /members/{user_id}`
  (listing: any member; changes: workspace owner)
- `GET /groups`, `POST /groups`, `DELETE /groups/{group_id}` (listing: any member; changes:
  workspace owner)
- `POST /groups/{group_id}/members`, `DELETE /groups/{group_id}/members/{user_id}` (workspace
  owner)
- `GET /documents/{document_id}/shares`, `POST /documents/{document_id}/shares`,
  `DELETE /documents/{document_id}/shares/{share_id}`,
  `PATCH /documents/{document_id}/visibility` (document owner only)

Frontend: **Access & Sharing** panel on the document detail page (`DocumentSharingPanel`)
and visibility badges in the library list.

## 5. Audit events

Recorded in `audit_events`: `document.ingested`, `document.viewed`, `document.downloaded`,
`document.shared`, `document.share_revoked`, `document.visibility_changed`,
`document.purged`, `workspace.member_added`, `workspace.member_role_changed`,
`workspace.member_removed`, `workspace.group_created`, `workspace.group_deleted`,
`workspace.group_member_added`, `workspace.group_member_removed`, `export.created`,
`export.downloaded`, `auth.logout`, `conversation.deleted`.

## 6. Data compatibility and migration

- Alembic migration `0003_document_access_control.py` adds `documents.owner_user_id`,
  `documents.visibility`, `export_artefacts.created_by_user_id`, plus `workspace_groups`,
  `workspace_group_members`, `document_shares` with PostgreSQL RLS tenant policies.
- **Legacy rows:** documents that existed before migration keep `owner_user_id = NULL`. The
  application treats NULL ownership as legacy workspace-visible so existing workspace data
  remains accessible. New uploads always record the uploader and default to private.
- Local SQLite databases are upgraded additively at startup (`ensure_local_sqlite_schema`)
  without resetting or deleting existing development data.
- Removing access is immediate for API reads; SQLite has no server-side query cache to
  invalidate. When deploying Redis caching for retrieval, include document permission
  versions in cache keys (planned with the caching workstream).

## 7. Verified tests

`backend/tests/security/test_document_acl.py` demonstrates:

1. Workspace administrator and employees cannot list, open, download, get signed URLs for,
   inspect chunks of, derive insights/datasets from, or ask questions about another user's
   private document; answers return the neutral no-verifiable-information response.
2. Explicit user share grants read/download/citation access; revocation blocks all of them,
   invalidates previously issued signed URLs, redacts the prior answer's history, and blocks
   further answers.
3. Group sharing grants access; removing the member from the group revokes it.
4. Workspace publication and reverting to private both take effect immediately.
5. Removing a member revokes their shares and group memberships.
6. Audit events for share, revoke, visibility change, view, download, group and member changes
   and export creation are recorded.

Existing tenant-isolation tests (`test_security_boundaries.py`, upload/vertical workflow
suites) continue to pass unchanged.

## 8. Not yet implemented (planned)

- Department-scoped roles and policy owner / authorised approver workflows (P1 Business
  Intelligence: official policy collections, versioning, publish/retire states).
- Per-document "can edit" shares and share expiry dates.
- Researcher writing modes and preferences (P1 Research Intelligence).
- Configurable retention/deletion/audit policies for business customers (P2).
- Distributed cache invalidation tokens for future Redis-backed retrieval caching.
