"""Isolated processing job status definitions (Conflict C6).

C6 remains unresolved between:
  - DOC-06 §5.2: queued | running | succeeded | failed | retrying
  - DOC-04 §9:   queued | validating | parsing | chunking | embedding |
                 ready | partial_success | failed | cancelled

This module isolates runtime status string constants behind a single boundary
without adding a hard PostgreSQL CHECK constraint to `processing_jobs.status` in
Migration 001, so the database schema stays non-blocking until the owner
resolves C6.
"""

from __future__ import annotations

from typing import Final

# Baseline lifecycle values used internally while C6 remains unresolved.
JOB_STATUS_QUEUED: Final[str] = "queued"
JOB_STATUS_RUNNING: Final[str] = "running"
JOB_STATUS_SUCCEEDED: Final[str] = "succeeded"
JOB_STATUS_PARTIAL_SUCCESS: Final[str] = "partial_success"
JOB_STATUS_FAILED: Final[str] = "failed"

# Reconciled document_versions.parse_status values (not affected by C6).
PARSE_STATUS_QUEUED: Final[str] = "queued"
PARSE_STATUS_PROCESSING: Final[str] = "processing"
PARSE_STATUS_COMPLETED: Final[str] = "completed"
PARSE_STATUS_COMPLETED_WITH_WARNINGS: Final[str] = "completed_with_warnings"
PARSE_STATUS_FAILED: Final[str] = "failed"
PARSE_STATUS_QUARANTINED: Final[str] = "quarantined"
