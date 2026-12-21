"""RAG Assistant routes: conversations, grounded messaging, citations & chunks."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing.entitlements import enforce_ai_question_entitlement
from app.core.config import Settings, get_settings
from app.core.security import require_workspace
from app.db.session import get_db_session
from app.models.chat import Citation, Conversation, Message
from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.models.workflow import AuditEvent, RagEvalRun
from app.models.workspace import WorkspaceMembership
from app.rag.citation_verifier import verify_and_format_citations
from app.rag.embedder import Embedder
from app.rag.generator import generate_grounded_answer
from app.rag.reranker import Reranker
from app.rag.retriever import apply_fair_share_quota, extract_content_tokens, retrieve_candidates
from app.services.access_service import accessible_document_ids, readable_documents_filter
from app.services.policy_service import business_policy_document_ids

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["rag"])


class CreateConversationRequest(BaseModel):
    title: str = Field(default="Research Session", min_length=1, max_length=200)
    document_ids: list[uuid.UUID] = Field(default_factory=list)


class RenameConversationRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class SendMessageRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    document_ids: list[uuid.UUID] | None = None
    # Answer mode: business restricts evidence to published, effective company policies;
    # general skips workspace documents; auto/research use all accessible documents.
    mode: Literal["auto", "business", "research", "general"] = "auto"


@router.get("/conversations")
async def list_conversations(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    # Conversations are private to their creator.
    convs = (
        (
            await session.execute(
                select(Conversation)
                .where(
                    Conversation.workspace_id == workspace_id,
                    Conversation.user_id == membership.user_id,
                )
                .order_by(Conversation.updated_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(c.id),
            "title": c.title,
            "scope_document_ids": c.scope_doc_ids_json,
            "created_at": c.created_at.isoformat(),
        }
        for c in convs
    ]


@router.post("/conversations", status_code=201)
async def create_conversation(
    workspace_id: uuid.UUID,
    payload: CreateConversationRequest,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    conv = Conversation(
        workspace_id=workspace_id,
        user_id=membership.user_id,
        title=payload.title.strip(),
        scope_doc_ids_json=[str(d) for d in payload.document_ids],
    )
    session.add(conv)
    await session.commit()
    await session.refresh(conv)
    return {
        "id": str(conv.id),
        "title": conv.title,
        "scope_document_ids": conv.scope_doc_ids_json,
        "created_at": conv.created_at.isoformat(),
    }


@router.get("/conversations/{conv_id}")
async def get_conversation(
    workspace_id: uuid.UUID,
    conv_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    conv = (
        await session.execute(
            select(Conversation).where(
                Conversation.id == conv_id,
                Conversation.workspace_id == workspace_id,
                Conversation.user_id == membership.user_id,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    # Re-check permissions when reading history: citations to revoked/restricted docs are hidden
    # and answers derived from them are redacted instead of leaking content or titles.
    accessible_ids = await accessible_document_ids(session, workspace_id, membership.user_id)

    msgs = (
        (
            await session.execute(
                select(Message)
                .where(Message.conversation_id == conv_id)
                .order_by(Message.created_at.asc())
            )
        )
        .scalars()
        .all()
    )

    doc_titles = dict(
        (
            await session.execute(
                select(Document.id, Document.title).where(
                    Document.workspace_id == workspace_id,
                    Document.deleted_at.is_(None),
                    readable_documents_filter(membership.user_id),
                )
            )
        ).all()
    )

    redaction_notice = (
        "This earlier answer used a document that is no longer available to your account. "
        "Ask the question again to get a fresh answer from the documents you can access."
    )
    serialized_msgs: list[dict[str, Any]] = []
    for m in msgs:
        raw_cits = (
            (await session.execute(select(Citation).where(Citation.message_id == m.id)))
            .scalars()
            .all()
        )
        visible_cits = [ct for ct in raw_cits if ct.document_id in accessible_ids]
        redacted = bool(raw_cits) and len(visible_cits) < len(raw_cits)
        serialized_msgs.append(
            {
                "id": str(m.id),
                "role": m.role,
                "content": redaction_notice if redacted else m.content,
                "model_used": m.model_used,
                "confidence_label": m.confidence_label,
                "created_at": m.created_at.isoformat(),
                "citations": [
                    {
                        "id": str(ct.id),
                        "chip_number": idx + 1,
                        "document_id": str(ct.document_id),
                        "document_title": doc_titles.get(ct.document_id, "Document"),
                        "chunk_id": str(ct.chunk_id) if ct.chunk_id else None,
                        "page_number": ct.page_number,
                        "section_title": ct.section_title,
                        "quoted_snippet": ct.quoted_snippet,
                        "claim_type": ct.claim_type,
                    }
                    for idx, ct in enumerate(visible_cits)
                ],
            }
        )

    return {
        "id": str(conv.id),
        "title": conv.title,
        "scope_document_ids": conv.scope_doc_ids_json,
        "messages": serialized_msgs,
    }


@router.patch("/conversations/{conv_id}")
async def rename_conversation(
    workspace_id: uuid.UUID,
    conv_id: uuid.UUID,
    payload: RenameConversationRequest,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    conv = (
        await session.execute(
            select(Conversation).where(
                Conversation.id == conv_id,
                Conversation.workspace_id == workspace_id,
                Conversation.user_id == membership.user_id,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    conv.title = payload.title.strip()
    await session.commit()
    return {"id": str(conv.id), "title": conv.title}


@router.delete("/conversations/{conv_id}")
async def delete_conversation(
    workspace_id: uuid.UUID,
    conv_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    conv = (
        await session.execute(
            select(Conversation).where(
                Conversation.id == conv_id,
                Conversation.workspace_id == workspace_id,
                Conversation.user_id == membership.user_id,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    msg_ids = (
        (
            await session.execute(
                select(Message.id).where(
                    Message.conversation_id == conv_id, Message.workspace_id == workspace_id
                )
            )
        )
        .scalars()
        .all()
    )
    if msg_ids:
        await session.execute(delete(Citation).where(Citation.message_id.in_(msg_ids)))
        await session.execute(delete(RagEvalRun).where(RagEvalRun.message_id.in_(msg_ids)))
        await session.execute(delete(Message).where(Message.id.in_(msg_ids)))
    await session.execute(delete(Conversation).where(Conversation.id == conv_id))
    session.add(
        AuditEvent(
            workspace_id=workspace_id,
            actor_user_id=membership.user_id,
            event_type="conversation.deleted",
            resource_type="conversation",
            resource_id=str(conv_id),
            metadata_json={"messages_removed": len(msg_ids)},
        )
    )
    await session.commit()
    return {"status": "deleted"}


async def _execute_rag_turn(
    workspace_id: uuid.UUID,
    conv: Conversation,
    payload: SendMessageRequest,
    session: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
) -> dict[str, Any]:
    await enforce_ai_question_entitlement(session, workspace_id)

    prior_msgs = (
        (
            await session.execute(
                select(Message)
                .where(Message.conversation_id == conv.id)
                .order_by(Message.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    history_payload = [{"role": m.role, "content": m.content} for m in prior_msgs[-6:]]

    clean_query = payload.query.strip()
    retrieval_query = clean_query
    if prior_msgs and len(extract_content_tokens(clean_query)) <= 2:
        prev_user = next((m.content for m in reversed(prior_msgs) if m.role == "user"), "")
        if prev_user:
            retrieval_query = f"{clean_query} {prev_user}"

    user_msg = Message(
        workspace_id=workspace_id,
        conversation_id=conv.id,
        role="user",
        content=clean_query,
    )
    session.add(user_msg)
    await session.flush()

    scope_ids = (
        payload.document_ids
        if payload.document_ids is not None
        else ([uuid.UUID(d) for d in conv.scope_doc_ids_json] if conv.scope_doc_ids_json else None)
    )

    # Filter eligible documents BEFORE retrieval (SQuAD-style ACL is never a prompt instruction).
    accessible_ids = await accessible_document_ids(session, workspace_id, user_id)
    if scope_ids is None:
        allowed_scope: set[uuid.UUID] = accessible_ids
    else:
        allowed_scope = {doc_id for doc_id in scope_ids if doc_id in accessible_ids}
    if payload.mode == "business":
        business_ids = await business_policy_document_ids(
            session, workspace_id, user_id, accessible_ids
        )
        allowed_scope = allowed_scope & business_ids
    elif payload.mode == "general":
        allowed_scope = set()

    embedder = Embedder(settings)
    q_embed = await embedder.embed_texts([retrieval_query])
    candidates = await retrieve_candidates(
        session=session,
        workspace_id=workspace_id,
        query=retrieval_query,
        query_vector=q_embed.vectors[0],
        top_k_rrf=20,
        allowed_document_ids=allowed_scope,
    )
    rerank_res = await Reranker(settings).rerank(
        query=retrieval_query,
        candidates=candidates,
        used_openai_embeddings=(q_embed.mode == "openai_api"),
    )
    top_chunks = apply_fair_share_quota(rerank_res.chunks, limit=8, min_per_doc=2)

    gen = await generate_grounded_answer(
        query=clean_query,
        chunks=top_chunks,
        evidence_sufficient=rerank_res.evidence_sufficient,
        settings=settings,
        history=history_payload,
    )
    formatted_answer, verified_citations = verify_and_format_citations(gen.answer_text, top_chunks)

    assistant_msg = Message(
        workspace_id=workspace_id,
        conversation_id=conv.id,
        role="assistant",
        content=formatted_answer,
        model_used=gen.model_used,
        token_usage_json={
            "prompt_tokens": gen.prompt_tokens,
            "completion_tokens": gen.completion_tokens,
        },
        confidence_label=gen.confidence_label,
    )
    session.add(assistant_msg)
    await session.flush()

    stored_citations: list[dict[str, Any]] = []
    for vc in verified_citations:
        cit = Citation(
            workspace_id=workspace_id,
            message_id=assistant_msg.id,
            document_id=vc.document_id,
            version_id=vc.version_id,
            chunk_id=vc.chunk_id,
            table_id=None,
            page_number=vc.page_number,
            section_title=vc.section_title,
            char_start=vc.char_start,
            char_end=vc.char_end,
            quoted_snippet=vc.quoted_snippet,
            claim_type=vc.claim_type,
            verification_status="verified",
        )
        session.add(cit)
        await session.flush()
        stored_citations.append(
            {
                "id": str(cit.id),
                "chip_number": vc.chip_number,
                "document_id": str(vc.document_id),
                "document_title": vc.document_title,
                "chunk_id": str(vc.chunk_id),
                "page_number": vc.page_number,
                "section_title": vc.section_title,
                "quoted_snippet": vc.quoted_snippet,
                "claim_type": vc.claim_type,
            }
        )

    session.add(
        RagEvalRun(
            workspace_id=workspace_id,
            message_id=assistant_msg.id,
            retrieval_mode=rerank_res.retrieval_mode,
            max_rerank_score=rerank_res.max_rerank_score,
            max_cosine_score=rerank_res.max_cosine_score,
            latency_ms=rerank_res.latency_ms,
            fallback_triggered=rerank_res.fallback_triggered,
            metadata_json={
                "candidate_count": len(candidates),
                "top_k_used": len(top_chunks),
                "evidence_sufficient": rerank_res.evidence_sufficient,
            },
        )
    )
    if conv.title in {"Research Session", "New Research Thread"} or conv.title.startswith(
        "Document Q&A ("
    ):
        conv.title = clean_query[:80]
    await session.commit()

    return {
        "user_message": {
            "id": str(user_msg.id),
            "role": "user",
            "content": user_msg.content,
            "created_at": user_msg.created_at.isoformat(),
        },
        "assistant_message": {
            "id": str(assistant_msg.id),
            "role": "assistant",
            "content": assistant_msg.content,
            "model_used": assistant_msg.model_used,
            "confidence_label": assistant_msg.confidence_label,
            "live_llm_used": gen.live_llm_used,
            "fallback_reason": gen.fallback_reason,
            "created_at": assistant_msg.created_at.isoformat(),
            "citations": stored_citations,
        },
        "telemetry": {
            "answer_mode": payload.mode,
            "retrieval_mode": rerank_res.retrieval_mode,
            "max_rerank_score": rerank_res.max_rerank_score,
            "max_cosine_score": round(rerank_res.max_cosine_score, 4),
            "latency_ms": rerank_res.latency_ms,
            "fallback_triggered": rerank_res.fallback_triggered,
            "live_llm_used": gen.live_llm_used,
            "fallback_reason": gen.fallback_reason,
            "evidence_sufficient": rerank_res.evidence_sufficient,
        },
    }


@router.post("/conversations/{conv_id}/messages")
async def send_message(
    workspace_id: uuid.UUID,
    conv_id: uuid.UUID,
    payload: SendMessageRequest,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Execute 5-stage hybrid RAG pipeline + rerank + grounded answer + CitationVerifier."""
    conv = (
        await session.execute(
            select(Conversation).where(
                Conversation.id == conv_id,
                Conversation.workspace_id == workspace_id,
                Conversation.user_id == membership.user_id,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return await _execute_rag_turn(
        workspace_id, conv, payload, session, settings, membership.user_id
    )


@router.post("/conversations/{conv_id}/messages/stream")
async def send_message_stream(
    workspace_id: uuid.UUID,
    conv_id: uuid.UUID,
    payload: SendMessageRequest,
    membership: WorkspaceMembership = Depends(require_workspace("editor")),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """SSE endpoint streaming verified assistant tokens progressively after citation checks."""
    conv = (
        await session.execute(
            select(Conversation).where(
                Conversation.id == conv_id,
                Conversation.workspace_id == workspace_id,
                Conversation.user_id == membership.user_id,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    result = await _execute_rag_turn(
        workspace_id, conv, payload, session, settings, membership.user_id
    )
    content = str(result["assistant_message"]["content"])

    async def _event_gen() -> AsyncIterator[str]:
        words = content.split(" ")
        step = max(2, len(words) // 12)
        for i in range(0, len(words), step):
            chunk = (" " if i > 0 else "") + " ".join(words[i : i + step])
            yield f"event: delta\ndata: {json.dumps({'text': chunk})}\n\n"
            await asyncio.sleep(0.02)
        yield f"event: complete\ndata: {json.dumps(result)}\n\n"

    return StreamingResponse(_event_gen(), media_type="text/event-stream")


@router.get("/chunks/{chunk_id}")
async def get_chunk_provenance(
    workspace_id: uuid.UUID,
    chunk_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_workspace("viewer")),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    row = (
        await session.execute(
            select(DocumentChunk, Document.title)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.id == chunk_id,
                DocumentChunk.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
                readable_documents_filter(membership.user_id),
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Chunk not found.")
    chunk, doc_title = row
    return {
        "id": str(chunk.id),
        "document_id": str(chunk.document_id),
        "document_title": doc_title,
        "page_number": chunk.page_number,
        "char_start": chunk.char_start,
        "char_end": chunk.char_end,
        "chunk_type": chunk.chunk_type,
        "bbox": chunk.bbox_json,
        "content_text": chunk.content_text,
    }
