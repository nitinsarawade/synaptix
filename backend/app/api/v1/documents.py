"""Document upload (OD-07), intelligence detail, download and purge routes (OD-03).

Every route enforces document-level access control (private by default, explicit sharing).
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import AuthAdapter, require_workspace
from app.db.session import get_db_session
from app.models.chunk import DocumentChunk
from app.models.document import (
    Document,
    DocumentVersion,
    ExtractedSection,
    ExtractedTable,
    ProcessingJob,
)
from app.models.workspace import User, WorkspaceMembership
from app.services.access_service import (
    accessible_document_ids,
    can_manage_document,
    get_accessible_document,
    readable_documents_filter,
    record_audit_event,
)
from app.services.document_service import revoke_and_purge_document, stream_and_ingest_upload
from app.services.storage_service import StorageService, sanitize_filename

router = APIRouter(tags=["documents"])


@router.post("/workspaces/{workspace_id}/documents", status_code=201)
async def upload_document(
    workspace_id: uuid.UUID,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """One-step multipart upload (OD-07, <=50 MB) with idempotency & entitlement enforcement."""
    doc, version, job, deduplicated = await stream_and_ingest_upload(
        session=session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        upload=file,
        settings=settings,
        title_override=title,
        idempotency_key=idempotency_key,
    )
    return {
        "deduplicated": deduplicated,
        "document": {
            "id": str(doc.id),
            "title": doc.title,
            "description": doc.description,
            "tags": doc.tags_json,
            "owner_user_id": str(doc.owner_user_id) if doc.owner_user_id else None,
            "visibility": doc.visibility,
            "created_at": doc.created_at.isoformat(),
        },
        "version": {
            "id": str(version.id),
            "version_number": version.version_number,
            "mime_type": version.mime_type,
            "byte_size": version.byte_size,
            "page_count": version.page_count,
            "parse_status": version.parse_status,
            "overview": version.overview_json,
        },
        "job": {
            "id": str(job.id),
            "status": job.status,
            "progress_pct": job.progress_pct,
            "current_stage": job.current_stage,
            "partial_errors": job.partial_errors_json or [],
        },
    }


@router.get("/workspaces/{workspace_id}/documents")
async def list_documents(
    workspace_id: uuid.UUID,
    search: str | None = None,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    """List only documents the current user is allowed to read (ACL stored in SQL)."""
    stmt = (
        select(Document, DocumentVersion, User.full_name)
        .join(DocumentVersion, DocumentVersion.document_id == Document.id)
        .outerjoin(User, User.id == Document.owner_user_id)
        .where(
            Document.workspace_id == workspace_id,
            Document.deleted_at.is_(None),
            readable_documents_filter(membership.user_id),
        )
        .order_by(Document.created_at.desc())
    )
    if search:
        stmt = stmt.where(Document.title.ilike(f"%{search.strip()}%"))
    rows = (await session.execute(stmt)).all()
    return [
        {
            "id": str(d.id),
            "title": d.title,
            "description": d.description,
            "tags": d.tags_json,
            "page_count": v.page_count,
            "byte_size": v.byte_size,
            "mime_type": v.mime_type,
            "parse_status": v.parse_status,
            "overview": v.overview_json,
            "owner_user_id": str(d.owner_user_id) if d.owner_user_id else None,
            "owner_name": owner_name,
            "visibility": d.visibility,
            "is_owner": d.owner_user_id == membership.user_id,
            "can_manage": can_manage_document(d, membership.user_id, membership),
            "shared_with_me": d.owner_user_id is not None and d.owner_user_id != membership.user_id,
            "created_at": d.created_at.isoformat(),
        }
        for d, v, owner_name in rows
    ]


@router.get("/workspaces/{workspace_id}/documents/{document_id}")
async def get_document_detail(
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    doc = await get_accessible_document(
        session, workspace_id, document_id, membership.user_id
    )

    version = (
        (
            await session.execute(
                select(DocumentVersion)
                .where(DocumentVersion.document_id == document_id)
                .order_by(DocumentVersion.version_number.desc())
            )
        )
        .scalars()
        .first()
    )

    sections = (
        (
            await session.execute(
                select(ExtractedSection)
                .where(ExtractedSection.document_id == document_id)
                .order_by(ExtractedSection.section_order)
            )
        )
        .scalars()
        .all()
    )
    tables = (
        (
            await session.execute(
                select(ExtractedTable)
                .where(ExtractedTable.document_id == document_id)
                .order_by(ExtractedTable.page_number, ExtractedTable.table_index)
            )
        )
        .scalars()
        .all()
    )
    chunks = (
        (
            await session.execute(
                select(DocumentChunk)
                .where(DocumentChunk.document_id == document_id)
                .order_by(DocumentChunk.chunk_index)
            )
        )
        .scalars()
        .all()
    )
    owner = await session.get(User, doc.owner_user_id) if doc.owner_user_id is not None else None
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="document.viewed",
        resource_type="document",
        resource_id=str(doc.id),
    )
    await session.commit()

    return {
        "id": str(doc.id),
        "title": doc.title,
        "description": doc.description,
        "tags": doc.tags_json,
        "created_at": doc.created_at.isoformat(),
        "owner_user_id": str(doc.owner_user_id) if doc.owner_user_id else None,
        "owner_name": owner.full_name if owner else None,
        "visibility": doc.visibility,
        "access": {
            "owner_user_id": str(doc.owner_user_id) if doc.owner_user_id else None,
            "owner_name": owner.full_name if owner else None,
            "owner_email": owner.email if owner else None,
            "visibility": doc.visibility,
            "is_owner": doc.owner_user_id == membership.user_id,
            "can_manage": can_manage_document(doc, membership.user_id, membership),
            "shared_with_me": doc.owner_user_id is not None
            and doc.owner_user_id != membership.user_id,
        },
        "version": (
            {
                "id": str(version.id),
                "mime_type": version.mime_type,
                "byte_size": version.byte_size,
                "page_count": version.page_count,
                "parse_status": version.parse_status,
                "ocr_used": version.ocr_used,
                "overview": version.overview_json,
            }
            if version
            else None
        ),
        "sections": [
            {
                "id": str(s.id),
                "heading_level": s.heading_level,
                "title": s.title,
                "page_start": s.page_start,
                "page_end": s.page_end,
            }
            for s in sections
        ],
        "tables": [
            {
                "id": str(t.id),
                "page_number": t.page_number,
                "table_index": t.table_index,
                "caption": t.caption,
                "headers": t.headers_json,
                "preview_rows": t.preview_rows_json,
                "row_count": t.row_count,
                "col_count": t.col_count,
                "bbox": t.bbox_json,
            }
            for t in tables
        ],
        "chunks": [
            {
                "id": str(c.id),
                "chunk_index": c.chunk_index,
                "page_number": c.page_number,
                "chunk_type": c.chunk_type,
                "token_count": c.token_count,
                "content_text": c.content_text,
                "embedding_model": c.embedding_model,
            }
            for c in chunks
        ],
    }


@router.post("/workspaces/{workspace_id}/documents/{document_id}/signed-url")
async def issue_signed_download_url(
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Issue a short-lived signed download URL scoped strictly to user + workspace + document."""
    await get_accessible_document(session, workspace_id, document_id, membership.user_id)
    token = AuthAdapter(settings).create_signed_download_token(
        user_id=membership.user_id, workspace_id=workspace_id, document_id=document_id
    )
    return {
        "signed_path": f"/api/v1/files/signed-download?token={token}",
        "expires_in_seconds": settings.signed_url_ttl_seconds,
    }


@router.get("/files/signed-download")
async def download_with_signed_token(
    token: str = Query(...),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Validate signed token, re-check membership + document ACL, then stream bytes."""
    user_id, workspace_id, document_id = AuthAdapter(settings).verify_signed_download_token(token)
    member = (
        await session.execute(
            select(WorkspaceMembership)
            .join(User, User.id == WorkspaceMembership.user_id)
            .where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user_id,
                User.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if member is None:
        raise HTTPException(status_code=403, detail="Signed URL authorization failed.")
    try:
        doc = await get_accessible_document(session, workspace_id, document_id, user_id)
    except HTTPException as exc:
        raise HTTPException(status_code=403, detail="Signed URL authorization failed.") from exc
    version = (
        (
            await session.execute(
                select(DocumentVersion)
                .where(DocumentVersion.document_id == document_id)
                .order_by(DocumentVersion.version_number.desc())
            )
        )
        .scalars()
        .first()
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Document binary not found.")
    raw = await StorageService(settings).get_bytes(version.storage_key)
    safe_name = sanitize_filename(doc.title)
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=user_id,
        event_type="document.downloaded",
        resource_type="document",
        resource_id=str(document_id),
        metadata={"channel": "signed_url"},
    )
    await session.commit()
    return Response(
        content=raw,
        media_type=version.mime_type,
        headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
    )


@router.get("/workspaces/{workspace_id}/documents/{document_id}/download")
async def download_document_file(
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    doc = await get_accessible_document(session, workspace_id, document_id, membership.user_id)
    version = (
        (
            await session.execute(
                select(DocumentVersion)
                .where(DocumentVersion.document_id == document_id)
                .order_by(DocumentVersion.version_number.desc())
            )
        )
        .scalars()
        .first()
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Document binary not found.")

    raw = await StorageService(settings).get_bytes(version.storage_key)
    safe_name = sanitize_filename(doc.title)
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="document.downloaded",
        resource_type="document",
        resource_id=str(document_id),
        metadata={"channel": "direct"},
    )
    await session.commit()
    return Response(
        content=raw,
        media_type=version.mime_type,
        headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
    )


@router.delete("/workspaces/{workspace_id}/documents/{document_id}")
async def delete_document(
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    doc = await get_accessible_document(session, workspace_id, document_id, membership.user_id)
    if not can_manage_document(doc, membership.user_id, membership):
        raise HTTPException(
            status_code=403, detail="Only the document owner can delete this document."
        )
    await revoke_and_purge_document(
        session=session,
        workspace_id=workspace_id,
        document_id=document_id,
        actor_user_id=membership.user_id,
        settings=settings,
    )
    return {"status": "purged"}


@router.get("/workspaces/{workspace_id}/jobs")
async def list_jobs(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    allowed_ids = await accessible_document_ids(session, workspace_id, membership.user_id)
    if not allowed_ids:
        return []
    jobs = (
        (
            await session.execute(
                select(ProcessingJob)
                .where(
                    ProcessingJob.workspace_id == workspace_id,
                    ProcessingJob.document_id.in_(allowed_ids),
                )
                .order_by(ProcessingJob.created_at.desc())
                .limit(30)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(j.id),
            "document_id": str(j.document_id),
            "job_type": j.job_type,
            "status": j.status,
            "progress_pct": j.progress_pct,
            "current_stage": j.current_stage,
            "partial_errors": j.partial_errors_json or [],
            "created_at": j.created_at.isoformat(),
        }
        for j in jobs
    ]
