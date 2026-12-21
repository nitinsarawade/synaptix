"""Insights, Data Studio (AnalyticsQuerySpec), Compare, Graph Status (C5), Workflows & Exports."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.analytics_service import (
    AnalyticsQuerySpec,
    build_default_spec_from_schema,
    drilldown_dataset_rows,
    execute_analytics_query,
    load_dataset_profile,
)
from app.billing.entitlements import enforce_feature_entitlement
from app.core.config import Settings, get_settings
from app.core.security import require_workspace
from app.db.session import get_db_session
from app.models.analytics import Analysis, Chart, Dataset
from app.models.document import Document
from app.models.workflow import ExportArtefact, Feedback, Workflow, WorkflowRun, WorkflowStepRun
from app.models.workspace import WorkspaceMembership
from app.services.access_service import (
    accessible_document_ids,
    analysis_visible_to_user,
    export_visible_to_user,
    get_accessible_dataset,
    readable_documents_filter,
    record_audit_event,
)
from app.services.intelligence_service import (
    build_export_artefact,
    execute_workflow_dag,
    generate_workspace_insights,
    run_cross_doc_comparison,
)
from app.services.storage_service import StorageService

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["intelligence"])


class InsightsRequest(BaseModel):
    document_ids: list[uuid.UUID] | None = None


class AnalyticsRequest(BaseModel):
    dataset_id: uuid.UUID
    query_spec: AnalyticsQuerySpec | None = None
    natural_language_hint: str | None = None


class CompareRequest(BaseModel):
    document_ids: list[uuid.UUID]
    topics: list[str] = Field(default_factory=lambda: ["Key findings", "Metrics", "Methodology"])


class CreateWorkflowRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    steps: list[dict[str, Any]] = Field(min_length=1, max_length=15)


class RunWorkflowRequest(BaseModel):
    document_ids: list[uuid.UUID] = Field(default_factory=list)


class CreateExportRequest(BaseModel):
    title: str = Field(default="Synaptix Intelligence Report", min_length=2, max_length=200)
    export_format: str = Field(default="pdf")


class FeedbackRequest(BaseModel):
    message_id: uuid.UUID | None = None
    analysis_id: uuid.UUID | None = None
    rating: int
    comment: str | None = None


@router.get("/insights")
async def list_insights(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    accessible = await accessible_document_ids(session, workspace_id, membership.user_id)
    rows = (
        (
            await session.execute(
                select(Analysis)
                .where(
                    Analysis.workspace_id == workspace_id,
                    Analysis.analysis_type.in_(["extraction", "summary"]),
                )
                .order_by(Analysis.created_at.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(r.id),
            "analysis_type": r.analysis_type,
            "status": r.status,
            "input_doc_ids": r.input_doc_ids,
            "result": r.result_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
        if analysis_visible_to_user(r.input_doc_ids, accessible)
    ][:20]


@router.post("/insights/generate")
async def generate_insights(
    workspace_id: uuid.UUID,
    payload: InsightsRequest,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    accessible = await accessible_document_ids(session, workspace_id, membership.user_id)
    requested_ids = payload.document_ids
    if requested_ids is not None:
        requested_ids = [did for did in requested_ids if did in accessible]
        if not requested_ids:
            raise HTTPException(status_code=404, detail="No active documents found.")
    analysis = await generate_workspace_insights(
        session,
        workspace_id,
        requested_ids,
        settings,
        allowed_document_ids=accessible,
    )
    return {
        "id": str(analysis.id),
        "analysis_type": analysis.analysis_type,
        "status": analysis.status,
        "result": analysis.result_json,
        "created_at": analysis.created_at.isoformat(),
    }


@router.get("/datasets")
async def list_datasets(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = (
        (
            await session.execute(
                select(Dataset)
                .join(Document, Document.id == Dataset.source_doc_id)
                .where(
                    Dataset.workspace_id == workspace_id,
                    Document.deleted_at.is_(None),
                    readable_documents_filter(membership.user_id),
                )
                .order_by(Dataset.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(d.id),
            "source_doc_id": str(d.source_doc_id),
            "name": d.name,
            "row_count": d.row_count,
            "schema": d.schema_json,
            "created_at": d.created_at.isoformat(),
        }
        for d in rows
    ]


@router.get("/datasets/{dataset_id}/profile")
async def get_dataset_profile(
    workspace_id: uuid.UUID,
    dataset_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    ds = await get_accessible_dataset(session, workspace_id, dataset_id, membership.user_id)
    return await load_dataset_profile(ds, settings)


@router.get("/datasets/{dataset_id}/rows")
async def get_dataset_drilldown_rows(
    workspace_id: uuid.UUID,
    dataset_id: uuid.UUID,
    filter_column: str | None = Query(default=None),
    filter_value: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Return authorized underlying rows filtered safely by allowlisted column."""
    ds = await get_accessible_dataset(session, workspace_id, dataset_id, membership.user_id)
    return await drilldown_dataset_rows(ds, filter_column, filter_value, limit, settings)


@router.post("/analytics/query")
async def run_analytics(
    workspace_id: uuid.UUID,
    payload: AnalyticsRequest,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    ds = await get_accessible_dataset(
        session, workspace_id, payload.dataset_id, membership.user_id
    )

    spec = payload.query_spec or build_default_spec_from_schema(
        ds.id, ds.schema_json, payload.natural_language_hint
    )
    res = await execute_analytics_query(ds, spec, settings)
    chart = Chart(
        workspace_id=workspace_id,
        dataset_id=ds.id,
        chart_type=spec.chart_type,
        query_spec_json=res["query_spec"],
        echarts_config_json=res["echarts_config"],
        lineage_json={"sql": res["sql_lineage"]},
    )
    session.add(chart)
    await session.commit()
    res["chart_id"] = str(chart.id)
    return res


@router.get("/compare")
async def list_comparisons(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    accessible = await accessible_document_ids(session, workspace_id, membership.user_id)
    rows = (
        (
            await session.execute(
                select(Analysis)
                .where(
                    Analysis.workspace_id == workspace_id, Analysis.analysis_type == "comparison"
                )
                .order_by(Analysis.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(r.id),
            "status": r.status,
            "result": r.result_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
        if analysis_visible_to_user(r.input_doc_ids, accessible)
    ]


@router.post("/compare")
async def compare_documents(
    workspace_id: uuid.UUID,
    payload: CompareRequest,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    await enforce_feature_entitlement(session, workspace_id, "compare")
    accessible = await accessible_document_ids(session, workspace_id, membership.user_id)
    analysis = await run_cross_doc_comparison(
        session,
        workspace_id,
        payload.document_ids,
        payload.topics,
        settings,
        allowed_document_ids=accessible,
    )
    return {
        "id": str(analysis.id),
        "status": analysis.status,
        "result": analysis.result_json,
        "created_at": analysis.created_at.isoformat(),
    }


@router.get("/graph/subgraph")
async def get_graph_status(
    workspace_id: uuid.UUID,
    _m: WorkspaceMembership = Depends(require_workspace("viewer")),
) -> dict[str, Any]:
    """Isolated Knowledge Graph boundary pending C5 owner schema resolution."""
    return {
        "status": "pending_c5_resolution",
        "detail": (
            "Conflict C5 (graph_nodes / graph_edges schema variants across DOC-03, DOC-04, DOC-06) "
            "remains unresolved. Persistence and extraction stay isolated until owner decision."
        ),
        "nodes": [],
        "edges": [],
    }


@router.get("/workflows")
async def list_workflows(
    workspace_id: uuid.UUID,
    _m: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    wfs = (
        (
            await session.execute(
                select(Workflow)
                .where(Workflow.workspace_id == workspace_id)
                .order_by(Workflow.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    runs = (
        (
            await session.execute(
                select(WorkflowRun)
                .where(WorkflowRun.workspace_id == workspace_id)
                .order_by(WorkflowRun.started_at.desc())
                .limit(20)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(w.id),
            "name": w.name,
            "version": w.version,
            "definition": w.definition_json,
            "created_at": w.created_at.isoformat(),
            "recent_runs": [
                {
                    "id": str(r.id),
                    "status": r.status,
                    "outputs": r.outputs_json,
                    "started_at": r.started_at.isoformat(),
                }
                for r in runs
                if r.workflow_id == w.id
            ],
        }
        for w in wfs
    ]


@router.post("/workflows", status_code=201)
async def create_workflow(
    workspace_id: uuid.UUID,
    payload: CreateWorkflowRequest,
    _m: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await enforce_feature_entitlement(session, workspace_id, "workflows")
    wf = Workflow(
        workspace_id=workspace_id,
        name=payload.name.strip(),
        version=1,
        definition_json={"steps": payload.steps},
        input_schema_json={"document_ids": "uuid[]"},
    )
    session.add(wf)
    await session.commit()
    await session.refresh(wf)
    return {"id": str(wf.id), "name": wf.name, "definition": wf.definition_json}


@router.post("/workflows/{workflow_id}/runs")
async def run_workflow(
    workspace_id: uuid.UUID,
    workflow_id: uuid.UUID,
    payload: RunWorkflowRequest,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    wf = (
        await session.execute(
            select(Workflow).where(
                Workflow.id == workflow_id, Workflow.workspace_id == workspace_id
            )
        )
    ).scalar_one_or_none()
    if wf is None:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    accessible = await accessible_document_ids(session, workspace_id, membership.user_id)

    run = await execute_workflow_dag(
        session,
        workspace_id,
        wf,
        {"document_ids": [str(d) for d in payload.document_ids]},
        settings,
        allowed_document_ids=accessible,
    )
    step_runs = (
        (
            await session.execute(
                select(WorkflowStepRun)
                .where(WorkflowStepRun.run_id == run.id)
                .order_by(WorkflowStepRun.step_order)
            )
        )
        .scalars()
        .all()
    )
    return {
        "id": str(run.id),
        "status": run.status,
        "outputs": run.outputs_json,
        "steps": [
            {"step_id": s.step_id, "status": s.status, "output": s.output_json} for s in step_runs
        ],
    }


@router.get("/exports")
async def list_exports(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = (
        (
            await session.execute(
                select(ExportArtefact)
                .where(ExportArtefact.workspace_id == workspace_id)
                .order_by(ExportArtefact.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(e.id),
            "title": e.title,
            "export_format": e.export_format,
            "byte_size": e.byte_size,
            "status": e.status,
            "created_at": e.created_at.isoformat(),
        }
        for e in rows
        if export_visible_to_user(e.created_by_user_id, membership.user_id, membership)
    ]


@router.post("/exports", status_code=201)
async def create_export(
    workspace_id: uuid.UUID,
    payload: CreateExportRequest,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    accessible = await accessible_document_ids(session, workspace_id, membership.user_id)
    art = await build_export_artefact(
        session,
        workspace_id,
        payload.title.strip(),
        payload.export_format,
        settings,
        allowed_document_ids=accessible,
        created_by_user_id=membership.user_id,
    )
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="export.created",
        resource_type="export",
        resource_id=str(art.id),
        metadata={"format": art.export_format},
    )
    await session.commit()
    return {
        "id": str(art.id),
        "title": art.title,
        "export_format": art.export_format,
        "byte_size": art.byte_size,
        "status": art.status,
        "created_at": art.created_at.isoformat(),
    }


@router.get("/exports/{export_id}/download")
async def download_export(
    workspace_id: uuid.UUID,
    export_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    art = (
        await session.execute(
            select(ExportArtefact).where(
                ExportArtefact.id == export_id, ExportArtefact.workspace_id == workspace_id
            )
        )
    ).scalar_one_or_none()
    if art is None or not export_visible_to_user(
        art.created_by_user_id, membership.user_id, membership
    ):
        raise HTTPException(status_code=404, detail="Export artefact not found.")
    data = await StorageService(settings).get_bytes(art.storage_key)
    record_audit_event(
        session,
        workspace_id=workspace_id,
        actor_user_id=membership.user_id,
        event_type="export.downloaded",
        resource_type="export",
        resource_id=str(export_id),
    )
    await session.commit()
    mime_map = {
        "pdf": "application/pdf",
        "json": "application/json",
        "csv": "text/csv",
        "md": "text/markdown",
    }
    fname = f"synaptix-export-{art.id}.{art.export_format}"
    return Response(
        content=data,
        media_type=mime_map.get(art.export_format, "application/octet-stream"),
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.post("/feedback", status_code=201)
async def submit_feedback(
    workspace_id: uuid.UUID,
    payload: FeedbackRequest,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    if payload.rating not in (-1, 1):
        raise HTTPException(status_code=400, detail="Rating must be -1 or 1.")
    fb = Feedback(
        workspace_id=workspace_id,
        user_id=membership.user_id,
        message_id=payload.message_id,
        analysis_id=payload.analysis_id,
        rating=payload.rating,
        comment=payload.comment,
    )
    session.add(fb)
    await session.commit()
    return {"status": "recorded"}
