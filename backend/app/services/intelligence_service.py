"""Insights, Cross-Document Comparison, Workflows & Export generators (Milestones 4-5)."""

from __future__ import annotations

import csv
import io
import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any

import pymupdf
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.analytics import Analysis
from app.models.chunk import DocumentChunk
from app.models.document import Document, DocumentVersion, ExtractedSection, ExtractedTable
from app.models.workflow import ExportArtefact, Workflow, WorkflowRun, WorkflowStepRun
from app.rag.embedder import Embedder
from app.rag.retriever import apply_fair_share_quota, retrieve_candidates
from app.services.storage_service import StorageService

fitz: Any = pymupdf

_METRIC_RE = re.compile(
    r"(?:\$|€|£|USD|INR)?\s?\d[\d,]*(?:\.\d+)?\s?(?:%|million|billion|M|B|K|ms|s|pages|users)?"
)


async def generate_workspace_insights(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    document_ids: list[uuid.UUID] | None,
    settings: Settings,
    allowed_document_ids: set[uuid.UUID] | None = None,
) -> Analysis:
    """Produce structured, evidence-linked workspace insights from parsed workspace content."""
    doc_stmt = select(Document).where(
        Document.workspace_id == workspace_id, Document.deleted_at.is_(None)
    )
    if allowed_document_ids is not None:
        if not allowed_document_ids:
            raise HTTPException(status_code=404, detail="No active documents found in workspace.")
        doc_stmt = doc_stmt.where(Document.id.in_(allowed_document_ids))
    if document_ids:
        doc_stmt = doc_stmt.where(Document.id.in_(document_ids))
    docs = (await session.execute(doc_stmt)).scalars().all()
    if not docs:
        raise HTTPException(status_code=404, detail="No active documents found in workspace.")

    target_ids = [d.id for d in docs]
    sections = (
        (
            await session.execute(
                select(ExtractedSection).where(
                    ExtractedSection.workspace_id == workspace_id,
                    ExtractedSection.document_id.in_(target_ids),
                )
            )
        )
        .scalars()
        .all()
    )
    tables = (
        (
            await session.execute(
                select(ExtractedTable).where(
                    ExtractedTable.workspace_id == workspace_id,
                    ExtractedTable.document_id.in_(target_ids),
                )
            )
        )
        .scalars()
        .all()
    )
    chunks = (
        (
            await session.execute(
                select(DocumentChunk)
                .where(
                    DocumentChunk.workspace_id == workspace_id,
                    DocumentChunk.document_id.in_(target_ids),
                )
                .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
            )
        )
        .scalars()
        .all()
    )
    versions = (
        (
            await session.execute(
                select(DocumentVersion).where(
                    DocumentVersion.workspace_id == workspace_id,
                    DocumentVersion.document_id.in_(target_ids),
                )
            )
        )
        .scalars()
        .all()
    )

    doc_title_map = {d.id: d.title for d in docs}
    key_findings: list[dict[str, Any]] = []
    metric_highlights: list[dict[str, Any]] = []

    for ch in chunks[:24]:
        for line in ch.content_text.splitlines():
            clean = line.strip()
            if len(clean) < 30:
                continue
            nums = [
                m.group(0).strip()
                for m in _METRIC_RE.finditer(clean)
                if any(c.isdigit() for c in m.group(0))
            ]
            if nums and len(metric_highlights) < 8:
                metric_highlights.append(
                    {
                        "document_id": str(ch.document_id),
                        "document_title": doc_title_map.get(ch.document_id, "Document"),
                        "page_number": ch.page_number,
                        "metric_tokens": nums[:3],
                        "context": clean[:240],
                    }
                )
            elif len(key_findings) < 10 and not clean.startswith("|"):
                key_findings.append(
                    {
                        "document_id": str(ch.document_id),
                        "document_title": doc_title_map.get(ch.document_id, "Document"),
                        "page_number": ch.page_number,
                        "finding": clean[:280],
                        "claim_type": "sourced_fact",
                    }
                )

    result = {
        "generated_at": datetime.now(UTC).isoformat(),
        "documents_analyzed": len(docs),
        "total_pages": sum(v.page_count for v in versions),
        "total_sections": len(sections),
        "total_tables": len(tables),
        "total_chunks": len(chunks),
        "key_findings": key_findings,
        "metric_highlights": metric_highlights,
        "structural_topics": [
            {
                "document_title": doc_title_map.get(s.document_id, "Document"),
                "title": s.title,
                "page_start": s.page_start,
                "level": s.heading_level,
            }
            for s in sections[:20]
        ],
    }

    analysis = Analysis(
        workspace_id=workspace_id,
        analysis_type="extraction",
        input_doc_ids=[str(did) for did in target_ids],
        result_json=result,
        status="completed",
    )
    session.add(analysis)
    await session.commit()
    await session.refresh(analysis)
    return analysis


async def run_cross_doc_comparison(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    document_ids: list[uuid.UUID],
    topics: list[str],
    settings: Settings,
    allowed_document_ids: set[uuid.UUID] | None = None,
) -> Analysis:
    """Compare 2-10 documents across requested topics with grounded page citations."""
    if allowed_document_ids is not None:
        document_ids = [did for did in document_ids if did in allowed_document_ids]
    if len(document_ids) < 2 or len(document_ids) > 10:
        raise HTTPException(status_code=400, detail="Select between 2 and 10 documents to compare.")

    docs = (
        (
            await session.execute(
                select(Document).where(
                    Document.workspace_id == workspace_id,
                    Document.id.in_(document_ids),
                    Document.deleted_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    if len(docs) < 2:
        raise HTTPException(status_code=404, detail="At least 2 active documents are required.")

    embedder = Embedder(settings)
    query_topics = [t.strip() for t in topics if t.strip()] or ["key objectives, findings, metrics"]
    rows: list[dict[str, Any]] = []

    for topic in query_topics[:6]:
        q_vec = (await embedder.embed_texts([topic])).vectors[0]
        candidates = await retrieve_candidates(
            session, workspace_id, topic, q_vec, document_ids=document_ids, top_k_rrf=20
        )
        balanced = apply_fair_share_quota(candidates, limit=8, min_per_doc=2)
        per_doc: dict[str, list[dict[str, Any]]] = {d.title: [] for d in docs}
        for c in balanced:
            per_doc.setdefault(c.document_title, []).append(
                {
                    "chunk_id": str(c.chunk_id),
                    "document_id": str(c.document_id),
                    "page_number": c.page_number,
                    "excerpt": c.content_text[:280].strip(),
                }
            )
        covered_docs = sum(1 for v in per_doc.values() if v)
        rows.append(
            {
                "topic": topic,
                "status": "aligned" if covered_docs == len(docs) else "partial_coverage",
                "evidence_by_document": per_doc,
            }
        )

    analysis = Analysis(
        workspace_id=workspace_id,
        analysis_type="comparison",
        input_doc_ids=[str(d.id) for d in docs],
        result_json={
            "documents": [{"id": str(d.id), "title": d.title} for d in docs],
            "topics": rows,
        },
        status="completed",
    )
    session.add(analysis)
    await session.commit()
    await session.refresh(analysis)
    return analysis


async def execute_workflow_dag(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    workflow: Workflow,
    inputs: dict[str, Any],
    settings: Settings,
    allowed_document_ids: set[uuid.UUID] | None = None,
) -> WorkflowRun:
    """Execute validated DAG workflow steps (<=15 total steps, <=5 parallel — OD-09)."""
    steps = workflow.definition_json.get("steps", [])
    if len(steps) > 15:
        raise HTTPException(
            status_code=400, detail="Workflow exceeds maximum 15 total steps (OD-13)."
        )

    run = WorkflowRun(
        workspace_id=workspace_id,
        workflow_id=workflow.id,
        workflow_version=workflow.version,
        status="running",
        inputs_json=inputs,
    )
    session.add(run)
    await session.flush()

    doc_ids = [uuid.UUID(d) for d in inputs.get("document_ids", []) if d]
    if allowed_document_ids is not None:
        doc_ids = [did for did in doc_ids if did in allowed_document_ids]
    outputs: dict[str, Any] = {}

    for idx, step in enumerate(steps):
        step_id = str(step.get("id") or f"step_{idx + 1}")
        step_type = str(step.get("type") or "insights")
        step_run = WorkflowStepRun(
            workspace_id=workspace_id,
            run_id=run.id,
            step_id=step_id,
            step_order=idx + 1,
            status="running",
        )
        session.add(step_run)
        await session.flush()

        try:
            if step_type == "compare" and len(doc_ids) >= 2:
                comp = await run_cross_doc_comparison(
                    session,
                    workspace_id,
                    doc_ids,
                    step.get("topics", ["summary"]),
                    settings,
                    allowed_document_ids=allowed_document_ids,
                )
                step_out: dict[str, Any] = {"analysis_id": str(comp.id), "type": "comparison"}
            else:
                ins = await generate_workspace_insights(
                    session,
                    workspace_id,
                    doc_ids or None,
                    settings,
                    allowed_document_ids=allowed_document_ids,
                )
                step_out = {
                    "analysis_id": str(ins.id),
                    "type": "insights",
                    "findings": len(ins.result_json.get("key_findings", [])),
                }
            step_run.status = "completed"
            step_run.output_json = step_out
            outputs[step_id] = step_out
        except Exception as exc:
            step_run.status = "failed"
            step_run.error_detail = str(exc)
            run.status = "failed"
            run.outputs_json = outputs
            await session.commit()
            raise HTTPException(
                status_code=500, detail=f"Workflow failed at {step_id}: {exc}"
            ) from exc

    run.status = "completed"
    run.outputs_json = outputs
    run.completed_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(run)
    return run


async def build_export_artefact(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    title: str,
    export_format: str,
    settings: Settings,
    allowed_document_ids: set[uuid.UUID] | None = None,
    created_by_user_id: uuid.UUID | None = None,
) -> ExportArtefact:
    """Compile an access-filtered intelligence bundle into Markdown, JSON, CSV, or PDF."""
    fmt = export_format.lower()
    if fmt not in {"md", "json", "csv", "pdf"}:
        raise HTTPException(
            status_code=400, detail="Unsupported export format. Use md, json, csv, or pdf."
        )

    docs: list[Document]
    if allowed_document_ids is not None and not allowed_document_ids:
        docs = []
    else:
        doc_stmt = select(Document).where(
            Document.workspace_id == workspace_id, Document.deleted_at.is_(None)
        )
        if allowed_document_ids is not None:
            doc_stmt = doc_stmt.where(Document.id.in_(allowed_document_ids))
        docs = list((await session.execute(doc_stmt)).scalars().all())

    all_analyses = (
        (
            await session.execute(
                select(Analysis)
                .where(Analysis.workspace_id == workspace_id)
                .order_by(Analysis.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    if allowed_document_ids is not None:
        analyses = [
            a
            for a in all_analyses
            if all(str(did) in {str(x) for x in allowed_document_ids} for did in a.input_doc_ids)
        ]
    else:
        analyses = list(all_analyses)

    if fmt == "json":
        payload = json.dumps(
            {
                "title": title,
                "generated_at": datetime.now(UTC).isoformat(),
                "documents": [{"id": str(d.id), "title": d.title} for d in docs],
                "analyses": [a.result_json for a in analyses[:10]],
            },
            indent=2,
        ).encode("utf-8")
    elif fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["document_id", "title", "tags", "created_at"])
        for d in docs:
            writer.writerow([str(d.id), d.title, ",".join(d.tags_json), d.created_at.isoformat()])
        payload = buf.getvalue().encode("utf-8")
    else:
        lines = [
            f"# {title}",
            f"Generated: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}",
            "",
            f"## Workspace Documents ({len(docs)})",
        ]
        for d in docs:
            lines.append(f"- **{d.title}** (`{d.id}`)")
        if analyses:
            lines.append("")
            lines.append("## Latest Intelligence Findings")
            for finding in analyses[0].result_json.get("key_findings", [])[:12]:
                lines.append(
                    f"- [{finding.get('document_title')} p.{finding.get('page_number')}] "
                    f"{finding.get('finding')}"
                )
        md_text = "\n".join(lines)
        if fmt == "md":
            payload = md_text.encode("utf-8")
        else:
            html_items = "".join(
                f"<li><strong>{f.get('document_title')} (p.{f.get('page_number')})</strong>: "
                f"{f.get('finding')}</li>"
                for a in analyses[:3]
                for f in a.result_json.get("key_findings", [])[:12]
            )
            doc_items = "".join(f"<li>{d.title}</li>" for d in docs)
            ts = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
            empty_li = "<li>No extracted findings yet.</li>"
            html = f"""<!DOCTYPE html><html><body style="font-family:sans-serif;padding:24px;">
            <h1>{title}</h1>
            <p>Generated by Synaptix Document Intelligence Workspace ({ts})</p>
            <h2>Documents ({len(docs)})</h2><ul>{doc_items}</ul>
            <h2>Evidence-Linked Intelligence</h2><ul>{html_items or empty_li}</ul>
            </body></html>"""
            out_buf = io.BytesIO()
            story = fitz.Story(html=html)
            writer_pdf = fitz.DocumentWriter(out_buf)
            mediabox = fitz.paper_rect("letter")
            where = mediabox + (36, 36, -36, -36)  # noqa: RUF005
            more = True
            while more:
                dev = writer_pdf.begin_page(mediabox)
                more, _ = story.place(where)
                story.draw(dev, None)
                writer_pdf.end_page()
            writer_pdf.close()
            payload = out_buf.getvalue()

    art_id = uuid.uuid4()
    storage_key = f"workspaces/{workspace_id}/exports/{art_id}.{fmt}"
    storage = StorageService(settings)
    await storage.put_bytes(storage_key, payload, "application/octet-stream")

    art = ExportArtefact(
        id=art_id,
        workspace_id=workspace_id,
        created_by_user_id=created_by_user_id,
        title=title,
        export_format=fmt,
        storage_key=storage_key,
        byte_size=len(payload),
        status="completed",
    )
    session.add(art)
    await session.commit()
    await session.refresh(art)
    return art
