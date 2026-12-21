"""Document upload, streamed ingestion, idempotency, entitlement & <=300s purge (OD-03, OD-07)."""

from __future__ import annotations

import hashlib
import shutil
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog
from fastapi import HTTPException, UploadFile
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing.entitlements import enforce_upload_entitlement
from app.core.config import Settings
from app.core.job_status import (
    JOB_STATUS_PARTIAL_SUCCESS,
    JOB_STATUS_RUNNING,
    JOB_STATUS_SUCCEEDED,
    PARSE_STATUS_COMPLETED,
    PARSE_STATUS_COMPLETED_WITH_WARNINGS,
    PARSE_STATUS_PROCESSING,
)
from app.models.analytics import Chart, Dataset
from app.models.chat import Citation
from app.models.chunk import DocumentChunk
from app.models.document import (
    Document,
    DocumentVersion,
    ExtractedSection,
    ExtractedTable,
    ProcessingJob,
)
from app.models.workflow import AuditEvent
from app.parsers.document_parser import ParsedDocument, parse_document_file, table_to_parquet_bytes
from app.rag.chunker import build_chunks
from app.rag.embedder import Embedder
from app.services.storage_service import StorageService, validate_upload_file

_logger = structlog.get_logger(__name__)


def _build_grounding_overview(
    title: str, parsed: ParsedDocument, chunk_count: int
) -> dict[str, Any]:
    """Generate factual overview metadata cleanly without forcing an LLM call."""
    lead_paragraphs = [b.text.strip() for b in parsed.blocks if len(b.text.strip()) >= 35][:4]
    raw_summary = " ".join(lead_paragraphs)
    words = raw_summary.split()
    summary = " ".join(words[:145]) + ("..." if len(words) > 145 else "")
    if not summary:
        summary = (
            f"Document '{title}' contains {parsed.page_count} page(s) and "
            f"{len(parsed.tables)} extracted table(s)."
        )

    outline = [
        {
            "level": s.heading_level,
            "title": s.title,
            "page_start": s.page_start,
            "page_end": s.page_end,
        }
        for s in parsed.sections[:25]
    ]
    return {
        "summary": summary,
        "page_count": parsed.page_count,
        "section_count": len(parsed.sections),
        "table_count": len(parsed.tables),
        "chunk_count": chunk_count,
        "word_count": len(parsed.full_text.split()),
        "outline": outline,
    }


async def stream_and_ingest_upload(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    upload: UploadFile,
    settings: Settings,
    title_override: str | None = None,
    idempotency_key: str | None = None,
) -> tuple[Document, DocumentVersion, ProcessingJob, bool]:
    """Stream upload to temp disk (1 MiB chunks), validate bytes, persist storage & ingest."""
    clean_idem = idempotency_key.strip()[:128] if idempotency_key else None
    if clean_idem:
        existing_job = (
            (
                await session.execute(
                    select(ProcessingJob).where(
                        ProcessingJob.workspace_id == workspace_id,
                        ProcessingJob.idempotency_key == clean_idem,
                    )
                )
            )
            .scalars()
            .first()
        )
        if existing_job is not None:
            existing_doc = (
                await session.execute(
                    select(Document).where(
                        Document.id == existing_job.document_id,
                        Document.workspace_id == workspace_id,
                        Document.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            existing_ver = await session.get(DocumentVersion, existing_job.version_id)
            if existing_doc is not None and existing_ver is not None:
                return existing_doc, existing_ver, existing_job, True

    tmp_dir = Path(tempfile.mkdtemp(prefix="synaptix_upload_"))
    tmp_file = tmp_dir / "payload.bin"
    total_written = 0
    sha256_acc = hashlib.sha256()
    storage_key: str | None = None
    storage = StorageService(settings)

    try:
        try:
            with tmp_file.open("wb") as handle:
                while True:
                    chunk = await upload.read(1024 * 1024)
                    if not chunk:
                        break
                    total_written += len(chunk)
                    if total_written > settings.max_upload_bytes:
                        max_mb = settings.max_upload_bytes // (1024 * 1024)
                        raise HTTPException(
                            status_code=413,
                            detail=(
                                f"File exceeds the maximum allowed size of {max_mb} MB "
                                f"({settings.max_upload_bytes:,} bytes)."
                            ),
                        )
                    sha256_acc.update(chunk)
                    handle.write(chunk)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail="Upload stream was interrupted before completion. Please retry.",
            ) from exc

        validated = validate_upload_file(
            tmp_file,
            upload.filename or "document.pdf",
            settings.max_upload_bytes,
            declared_content_type=upload.content_type,
            precomputed_sha256=sha256_acc.hexdigest(),
        )

        # Enforce plan entitlements BEFORE allocating storage or DB records.
        await enforce_upload_entitlement(session, workspace_id, validated.byte_size)

        doc_id = uuid.uuid4()
        version_id = uuid.uuid4()
        job_id = uuid.uuid4()
        # Use compact UUID-based keys (keep original filename strictly as metadata)
        # so deep nested workspace/version paths cannot overflow Windows MAX_PATH.
        storage_key = (
            f"workspaces/{workspace_id.hex[:12]}/docs/"
            f"{doc_id.hex}/{version_id.hex[:12]}{validated.extension}"
        )

        try:
            await storage.put_file(storage_key, tmp_file, validated.mime_type)
        except Exception as exc:
            _logger.exception(
                "document.upload.storage_failed",
                workspace_id=str(workspace_id),
                document_id=str(doc_id),
                storage_backend=storage.backend_name,
                error_type=type(exc).__name__,
            )
            detail_msg = (
                f"Object storage error ({type(exc).__name__}): {exc}"
                if settings.is_local
                else "Object storage unavailable; upload aborted safely without partial records."
            )
            raise HTTPException(
                status_code=503,
                detail=detail_msg,
            ) from exc

        doc_title = (title_override or validated.safe_filename).strip()[:512]
        ext_label = validated.extension.upper().lstrip(".")
        document = Document(
            id=doc_id,
            workspace_id=workspace_id,
            owner_user_id=actor_user_id,
            visibility="private",
            title=doc_title,
            description=f"{ext_label} document ({validated.byte_size:,} bytes)",
            tags_json=[validated.extension.lstrip(".")],
        )
        version = DocumentVersion(
            id=version_id,
            document_id=doc_id,
            workspace_id=workspace_id,
            version_number=1,
            sha256_hash=validated.sha256_hash,
            storage_key=storage_key,
            mime_type=validated.mime_type,
            byte_size=validated.byte_size,
            page_count=0,
            parse_status=PARSE_STATUS_PROCESSING,
            ocr_used=False,
        )
        job = ProcessingJob(
            id=job_id,
            workspace_id=workspace_id,
            document_id=doc_id,
            version_id=version_id,
            job_type="document_ingest",
            status=JOB_STATUS_RUNNING,
            progress_pct=15,
            idempotency_key=clean_idem,
            current_stage="parsing",
        )
        session.add(document)
        await session.flush()
        session.add(version)
        await session.flush()
        session.add(job)
        await session.flush()

        try:
            parsed = parse_document_file(tmp_file, validated.extension, validated.safe_filename)
            job.progress_pct = 50
            job.current_stage = "chunking"

            section_models: dict[int, ExtractedSection] = {}
            for sec in parsed.sections:
                sec_model = ExtractedSection(
                    workspace_id=workspace_id,
                    document_id=doc_id,
                    version_id=version_id,
                    parent_section_id=None,
                    heading_level=sec.heading_level,
                    title=sec.title,
                    page_start=sec.page_start,
                    page_end=sec.page_end,
                    section_order=sec.section_order,
                )
                session.add(sec_model)
                section_models[sec.section_order] = sec_model
            await session.flush()

            table_models: list[ExtractedTable] = []
            for t_idx, tbl in enumerate(parsed.tables):
                pq_bytes, pq_schema = table_to_parquet_bytes(tbl.headers, tbl.rows)
                pq_key = (
                    f"workspaces/{workspace_id.hex[:12]}/datasets/"
                    f"{doc_id.hex}/t{t_idx + 1}.parquet"
                )
                await storage.put_bytes(pq_key, pq_bytes, "application/octet-stream")

                tbl_model = ExtractedTable(
                    workspace_id=workspace_id,
                    document_id=doc_id,
                    version_id=version_id,
                    page_number=tbl.page_number,
                    table_index=tbl.table_index,
                    caption=tbl.caption,
                    headers_json=tbl.headers,
                    preview_rows_json=tbl.rows[:10],
                    parquet_storage_key=pq_key,
                    row_count=len(tbl.rows),
                    col_count=len(tbl.headers),
                    bbox_json=tbl.bbox_json,
                )
                session.add(tbl_model)
                await session.flush()
                table_models.append(tbl_model)

                ds_model = Dataset(
                    workspace_id=workspace_id,
                    source_doc_id=doc_id,
                    source_table_id=tbl_model.id,
                    name=tbl.caption or f"{doc_title} — Table {tbl.table_index}",
                    schema_json=pq_schema,
                    unit_metadata_json={},
                    cleaning_audit_json={
                        "normalized_columns": len(pq_schema),
                        "rows": len(tbl.rows),
                    },
                    parquet_storage_key=pq_key,
                    row_count=len(tbl.rows),
                )
                session.add(ds_model)

            chunk_candidates = build_chunks(parsed)
            job.progress_pct = 75
            job.current_stage = "embedding"

            embedder = Embedder(settings)
            embed_res = await embedder.embed_texts([c.content_text for c in chunk_candidates])

            for cand, vec in zip(chunk_candidates, embed_res.vectors, strict=True):
                sec_id = (
                    section_models[cand.section_order].id
                    if cand.section_order and cand.section_order in section_models
                    else None
                )
                tbl_id = (
                    table_models[cand.table_index_ref].id
                    if cand.table_index_ref is not None and cand.table_index_ref < len(table_models)
                    else None
                )
                session.add(
                    DocumentChunk(
                        workspace_id=workspace_id,
                        document_id=doc_id,
                        version_id=version_id,
                        section_id=sec_id,
                        table_id=tbl_id,
                        chunk_index=cand.chunk_index,
                        content_text=cand.content_text,
                        token_count=cand.token_count,
                        page_number=cand.page_number,
                        char_start=cand.char_start,
                        char_end=cand.char_end,
                        bbox_json=cand.bbox_json,
                        embedding=vec,
                        search_tsv=None,
                        embedding_model=embed_res.model_used[:64],
                        chunking_strategy_version="v1.0",
                        chunk_type=cand.chunk_type,
                        ocr_confidence=cand.ocr_confidence,
                    )
                )

            version.page_count = parsed.page_count
            version.ocr_used = parsed.ocr_used
            version.overview_json = _build_grounding_overview(
                doc_title, parsed, len(chunk_candidates)
            )
            if parsed.warnings:
                version.parse_status = PARSE_STATUS_COMPLETED_WITH_WARNINGS
                job.status = JOB_STATUS_PARTIAL_SUCCESS
                job.partial_errors_json = parsed.warnings
            else:
                version.parse_status = PARSE_STATUS_COMPLETED
                job.status = JOB_STATUS_SUCCEEDED
            job.progress_pct = 100
            job.current_stage = "completed"

            session.add(
                AuditEvent(
                    workspace_id=workspace_id,
                    actor_user_id=actor_user_id,
                    event_type="document.ingested",
                    resource_type="document",
                    resource_id=str(doc_id),
                    metadata_json={
                        "filename": validated.safe_filename,
                        "byte_size": validated.byte_size,
                        "chunk_count": len(chunk_candidates),
                        "table_count": len(parsed.tables),
                    },
                )
            )
            await session.commit()
        except Exception as exc:
            await session.rollback()
            if storage_key:
                await storage.delete_key(storage_key)
            raise HTTPException(
                status_code=422,
                detail=f"Document could not be parsed cleanly: {exc}",
            ) from exc

        await session.refresh(document)
        await session.refresh(version)
        await session.refresh(job)
        return document, version, job, False
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def revoke_and_purge_document(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    settings: Settings,
) -> None:
    """Immediate access revocation + hard purge across DB & storage (OD-03)."""
    doc = (
        await session.execute(
            select(Document).where(
                Document.id == document_id,
                Document.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    # Step 1: Immediate revocation
    doc.deleted_at = datetime.now(UTC)
    await session.commit()

    # Step 2: Gather storage keys then hard-delete derived records & files
    versions = (
        (
            await session.execute(
                select(DocumentVersion).where(DocumentVersion.document_id == document_id)
            )
        )
        .scalars()
        .all()
    )
    datasets = (
        (await session.execute(select(Dataset).where(Dataset.source_doc_id == document_id)))
        .scalars()
        .all()
    )
    storage_keys = [v.storage_key for v in versions] + [d.parquet_storage_key for d in datasets]

    ds_ids = [d.id for d in datasets]
    if ds_ids:
        await session.execute(delete(Chart).where(Chart.dataset_id.in_(ds_ids)))
        await session.execute(delete(Dataset).where(Dataset.id.in_(ds_ids)))

    await session.execute(delete(Citation).where(Citation.document_id == document_id))
    await session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    await session.execute(delete(ExtractedTable).where(ExtractedTable.document_id == document_id))
    await session.execute(
        delete(ExtractedSection).where(ExtractedSection.document_id == document_id)
    )
    await session.execute(delete(ProcessingJob).where(ProcessingJob.document_id == document_id))
    await session.execute(delete(DocumentVersion).where(DocumentVersion.document_id == document_id))
    await session.execute(delete(Document).where(Document.id == document_id))

    storage = StorageService(settings)
    for key in storage_keys:
        await storage.delete_key(key)

    session.add(
        AuditEvent(
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            event_type="document.purged",
            resource_type="document",
            resource_id=str(document_id),
            metadata_json={"purged_objects": len(storage_keys)},
        )
    )
    await session.commit()
