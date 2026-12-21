# Data Privacy & Deletion Lifecycle

## 1. Document Lifecycle & Hard Purge (`OD-03`)

Deleting a document via `DELETE /api/v1/workspaces/{workspace_id}/documents/{document_id}` executes `revoke_and_purge_document`:

1. Marks `Document.deleted_at` so retrieval (`retriever.py`) and API reads immediately exclude the document.
2. Deletes associated objects from S3/MinIO or `.synaptix_local_storage` (original file + extracted Parquet dataset artifacts).
3. Removes `DocumentChunk`, `ExtractedSection`, `ExtractedTable`, `DocumentVersion`, `Dataset`, `Chart`, `ProcessingJob`, and `Document` records from active operational tables inside a transaction.
4. Records an anonymized audit event (`document_purged`) containing metadata IDs only without retaining file text or contents.

## 2. Hosting & Backup Caveats

- Active application data and object storage artifacts are purged immediately by the delete handler (`300s` ceiling target in OD-03 async workers).
- Underlying database snapshots and backup archives follow the hosting provider's snapshot retention schedule and expire on that lifecycle; instant purge of cold backups is never promised.
- When `GEMINI_API_KEY`, `OPENAI_API_KEY`, or `COHERE_API_KEY` are provisioned before production launch, operators must verify provider data-processing terms and zero-data-retention (ZDR) policies (`TU-04`, `TU-05`).
