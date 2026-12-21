"""Workspace CRUD, telemetry dashboard, settings & API keys (OD-04, OD-11)."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import generate_api_key, get_current_user, require_workspace
from app.db.session import get_db_session
from app.models.analytics import Analysis, Chart, Dataset
from app.models.chat import Conversation
from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentVersion, ExtractedTable, ProcessingJob
from app.models.organization import Role, RoleAssignment
from app.models.workflow import ExportArtefact
from app.models.workspace import ApiKey, User, Workspace, WorkspaceMembership
from app.services.access_service import (
    accessible_document_ids,
    analysis_visible_to_user,
    export_visible_to_user,
    readable_documents_filter,
)
from app.services.permission_service import assignment_is_active, ensure_default_roles

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


class CreateWorkspaceRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    workspace_type: Literal["education", "business", "research"] = "research"


class UpdateSettingsRequest(BaseModel):
    name: str | None = None
    daily_token_budget: int | None = Field(default=None, ge=1000, le=10_000_000)
    ocr_mode: str | None = None


class CreateApiKeyRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    expires_in_days: int = Field(default=90, ge=1, le=365)


@router.get("")
async def list_workspaces(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(WorkspaceMembership, Workspace)
            .join(Workspace, Workspace.id == WorkspaceMembership.workspace_id)
            .where(WorkspaceMembership.user_id == user.id)
            .order_by(Workspace.created_at.asc())
        )
    ).all()
    assignment_rows = (
        await session.execute(
            select(RoleAssignment, Role)
            .join(Role, Role.id == RoleAssignment.role_id)
            .where(RoleAssignment.user_id == user.id)
        )
    ).all()
    role_names: dict[str, list[str]] = {}
    for assignment, role in assignment_rows:
        if assignment_is_active(assignment):
            role_names.setdefault(str(assignment.workspace_id), []).append(role.name)
    return [
        {
            "id": str(ws.id),
            "name": ws.name,
            "slug": ws.slug,
            "role": m.role,
            "workspace_type": ws.workspace_type,
            "assigned_roles": sorted(set(role_names.get(str(ws.id), []))),
            "daily_token_budget": ws.daily_token_budget,
            "created_at": ws.created_at.isoformat(),
        }
        for m, ws in rows
    ]


@router.post("", status_code=201)
async def create_workspace(
    payload: CreateWorkspaceRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    base_slug = re.sub(r"[^a-z0-9]+", "-", payload.name.lower()).strip("-")[:60] or "workspace"
    slug = f"{base_slug}-{str(uuid.uuid4())[:6]}"
    ws = Workspace(
        name=payload.name.strip(),
        slug=slug,
        workspace_type=payload.workspace_type,
        settings_json={"theme": "dark", "ocr_mode": "auto_fallback"},
    )
    session.add(ws)
    await session.flush()
    session.add(WorkspaceMembership(workspace_id=ws.id, user_id=user.id, role="owner"))
    await session.commit()
    await session.refresh(ws)
    await ensure_default_roles(session, ws)
    return {
        "id": str(ws.id),
        "name": ws.name,
        "slug": ws.slug,
        "role": "owner",
        "workspace_type": ws.workspace_type,
    }


@router.get("/{workspace_id}")
async def get_workspace_overview(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Return real Workspace Dashboard statistics and system provider states."""
    ws = await session.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    accessible = await accessible_document_ids(session, workspace_id, membership.user_id)
    doc_count = (
        await session.execute(
            select(func.count(Document.id)).where(
                Document.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
                readable_documents_filter(membership.user_id),
            )
        )
    ).scalar_one()
    chunk_count = (
        await session.execute(
            select(func.count(DocumentChunk.id))
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
                readable_documents_filter(membership.user_id),
            )
        )
    ).scalar_one()
    table_count = (
        await session.execute(
            select(func.count(ExtractedTable.id))
            .join(Document, Document.id == ExtractedTable.document_id)
            .where(
                ExtractedTable.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
                readable_documents_filter(membership.user_id),
            )
        )
    ).scalar_one()
    conv_count = (
        await session.execute(
            select(func.count(Conversation.id)).where(
                Conversation.workspace_id == workspace_id,
                Conversation.user_id == membership.user_id,
            )
        )
    ).scalar_one()
    dataset_count = (
        await session.execute(
            select(func.count(Dataset.id))
            .join(Document, Document.id == Dataset.source_doc_id)
            .where(
                Dataset.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
                readable_documents_filter(membership.user_id),
            )
        )
    ).scalar_one()
    chart_count = (
        await session.execute(
            select(func.count(Chart.id))
            .join(Dataset, Dataset.id == Chart.dataset_id)
            .join(Document, Document.id == Dataset.source_doc_id)
            .where(
                Chart.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
                readable_documents_filter(membership.user_id),
            )
        )
    ).scalar_one()
    analysis_rows = (
        (
            await session.execute(
                select(Analysis.input_doc_ids).where(Analysis.workspace_id == workspace_id)
            )
        )
        .scalars()
        .all()
    )
    analysis_count = sum(1 for ids in analysis_rows if analysis_visible_to_user(ids, accessible))
    export_owner_rows = (
        (
            await session.execute(
                select(ExportArtefact.created_by_user_id).where(
                    ExportArtefact.workspace_id == workspace_id
                )
            )
        )
        .scalars()
        .all()
    )
    export_count = sum(
        1
        for owner_id in export_owner_rows
        if export_visible_to_user(owner_id, membership.user_id, membership)
    )

    recent_docs_rows = (
        await session.execute(
            select(Document, DocumentVersion)
            .join(DocumentVersion, DocumentVersion.document_id == Document.id)
            .where(
                Document.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
                readable_documents_filter(membership.user_id),
            )
            .order_by(Document.created_at.desc())
            .limit(5)
        )
    ).all()

    recent_jobs = (
        (
            await session.execute(
                select(ProcessingJob)
                .join(Document, Document.id == ProcessingJob.document_id)
                .where(
                    ProcessingJob.workspace_id == workspace_id,
                    Document.deleted_at.is_(None),
                    readable_documents_filter(membership.user_id),
                )
                .order_by(ProcessingJob.created_at.desc())
                .limit(5)
            )
        )
        .scalars()
        .all()
    )

    return {
        "workspace": {
            "id": str(ws.id),
            "name": ws.name,
            "slug": ws.slug,
            "role": membership.role,
            "workspace_type": ws.workspace_type,
            "daily_token_budget": ws.daily_token_budget,
            "settings": ws.settings_json,
        },
        "stats": {
            "documents": int(doc_count),
            "chunks": int(chunk_count),
            "tables": int(table_count),
            "datasets": int(dataset_count),
            "charts": int(chart_count),
            "conversations": int(conv_count),
            "analyses": int(analysis_count),
            "exports": int(export_count),
        },
        "recent_documents": [
            {
                "id": str(d.id),
                "title": d.title,
                "page_count": v.page_count,
                "parse_status": v.parse_status,
                "byte_size": v.byte_size,
                "created_at": d.created_at.isoformat(),
            }
            for d, v in recent_docs_rows
        ],
        "recent_jobs": [
            {
                "id": str(j.id),
                "document_id": str(j.document_id),
                "status": j.status,
                "progress_pct": j.progress_pct,
                "current_stage": j.current_stage,
            }
            for j in recent_jobs
        ],
        "capabilities": {
            "database_backend": "sqlite_local"
            if settings.database_url.startswith("sqlite")
            else "postgresql_pgvector",
            "auth_mode": "auth0_oidc" if settings.has_auth0 else "local_demo_adapter",
            "embedding_mode": "openai_api" if settings.has_openai_key else "local_hash_1536d",
            "llm_mode": (
                "litellm_live"
                if (settings.has_gemini_key or settings.has_openai_key)
                else "local_grounded_extractive"
            ),
            "reranker_mode": "cohere_api" if settings.has_cohere_key else "hybrid_fallback",
            "knowledge_graph_status": "blocked_pending_C5_owner_resolution",
        },
    }


@router.get("/{workspace_id}/settings")
async def get_settings_endpoint(
    workspace_id: uuid.UUID,
    _m: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    ws = await session.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return {
        "id": str(ws.id),
        "name": ws.name,
        "daily_token_budget": ws.daily_token_budget,
        "settings": ws.settings_json,
        "model_selector_enabled": False,  # Locked disabled in MVP per OD-05
    }


@router.patch("/{workspace_id}/settings")
async def update_settings_endpoint(
    workspace_id: uuid.UUID,
    payload: UpdateSettingsRequest,
    _m: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    ws = await session.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    if payload.name:
        ws.name = payload.name.strip()
    if payload.daily_token_budget is not None:
        ws.daily_token_budget = payload.daily_token_budget
    if payload.ocr_mode:
        new_settings = dict(ws.settings_json)
        new_settings["ocr_mode"] = payload.ocr_mode
        ws.settings_json = new_settings
    await session.commit()
    await session.refresh(ws)
    return {
        "id": str(ws.id),
        "name": ws.name,
        "daily_token_budget": ws.daily_token_budget,
        "settings": ws.settings_json,
    }


@router.get("/{workspace_id}/api-keys")
async def list_api_keys(
    workspace_id: uuid.UUID,
    _m: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    keys = (
        (
            await session.execute(
                select(ApiKey)
                .where(ApiKey.workspace_id == workspace_id)
                .order_by(ApiKey.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(k.id),
            "name": k.name,
            "key_prefix": k.key_prefix,
            "expires_at": k.expires_at.isoformat() if k.expires_at else None,
            "revoked_at": k.revoked_at.isoformat() if k.revoked_at else None,
            "created_at": k.created_at.isoformat(),
        }
        for k in keys
    ]


@router.post("/{workspace_id}/api-keys", status_code=201)
async def create_api_key(
    workspace_id: uuid.UUID,
    payload: CreateApiKeyRequest,
    membership: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    raw_key, prefix, key_hash = generate_api_key()
    key = ApiKey(
        workspace_id=workspace_id,
        created_by_user_id=membership.user_id,
        key_prefix=prefix,
        key_hash=key_hash,
        name=payload.name.strip(),
        expires_at=datetime.now(UTC) + timedelta(days=payload.expires_in_days),
    )
    session.add(key)
    await session.commit()
    await session.refresh(key)
    return {
        "id": str(key.id),
        "name": key.name,
        "key_prefix": key.key_prefix,
        "secret_key_once": raw_key,
        "expires_at": key.expires_at.isoformat() if key.expires_at else None,
    }


@router.delete("/{workspace_id}/api-keys/{key_id}")
async def revoke_api_key(
    workspace_id: uuid.UUID,
    key_id: uuid.UUID,
    _m: WorkspaceMembership = Depends(require_workspace("owner")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    key = (
        await session.execute(
            select(ApiKey).where(ApiKey.id == key_id, ApiKey.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if key is None:
        raise HTTPException(status_code=404, detail="API key not found.")
    key.revoked_at = datetime.now(UTC)
    await session.commit()
    return {"status": "revoked"}
