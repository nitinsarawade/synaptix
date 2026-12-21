"""Hybrid dense + lexical retriever enforcing tenant scope and non-deleted documents."""

from __future__ import annotations

import math
import re
import uuid
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chunk import DocumentChunk
from app.models.document import Document, ExtractedSection

_WORD_RE = re.compile(r"[a-z0-9]{2,}")

# Filter English stopwords and generic question boilerplate so lexical scoring measures
# actual topic overlap rather than matching "is", "the", "what", "document", etc.
STOPWORDS: frozenset[str] = frozenset(
    {
        "about",
        "all",
        "also",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "because",
        "been",
        "between",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "document",
        "documents",
        "each",
        "explain",
        "file",
        "files",
        "for",
        "from",
        "get",
        "give",
        "has",
        "have",
        "how",
        "in",
        "into",
        "is",
        "it",
        "its",
        "main",
        "many",
        "may",
        "me",
        "mention",
        "mentioned",
        "more",
        "most",
        "much",
        "not",
        "of",
        "on",
        "or",
        "our",
        "please",
        "provide",
        "said",
        "say",
        "says",
        "should",
        "show",
        "some",
        "such",
        "tell",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "under",
        "up",
        "use",
        "used",
        "using",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "within",
        "would",
        "you",
        "your",
    }
)

# Light concept expansion for matching user intent terms (methods, goals, findings, limits)
# to corresponding wording in academic, corporate, and technical documents.
CONCEPT_SYNONYMS: dict[str, tuple[str, ...]] = {
    "objective": ("goal", "purpose", "aim", "overview", "mission", "designed", "deliver"),
    "objectives": ("goal", "purpose", "aim", "overview", "mission", "designed", "deliver"),
    "purpose": ("goal", "objective", "aim", "overview", "mission", "designed"),
    "goal": ("objective", "purpose", "aim", "target", "mission"),
    "methodology": ("method", "methods", "approach", "architecture", "pipeline", "process", "eval"),
    "method": ("methodology", "approach", "architecture", "pipeline", "technique", "process"),
    "approach": ("method", "methodology", "architecture", "design", "workflow", "framework"),
    "findings": ("result", "results", "outcome", "precision", "accuracy", "metric", "improved"),
    "finding": ("result", "results", "outcome", "precision", "accuracy", "metric", "improved"),
    "result": ("findings", "outcome", "achieved", "metric", "score", "improved"),
    "results": ("findings", "outcome", "achieved", "metric", "score", "improved"),
    "limitation": ("limit", "limits", "caveat", "risk", "risks", "challenge", "constraint", "weak"),
    "limitations": (
        "limit",
        "limits",
        "caveat",
        "risk",
        "risks",
        "challenge",
        "constraint",
        "weak",
    ),
    "risk": ("risks", "limitation", "caveat", "threat", "security", "vulnerability"),
    "security": ("isolat", "rls", "encrypt", "auth", "permission", "read-only", "sandbox"),
}


@dataclass
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    version_id: uuid.UUID
    page_number: int
    section_title: str | None
    char_start: int
    char_end: int
    content_text: str
    dense_cosine: float
    lexical_score: float
    rrf_score: float
    rerank_score: float | None = None


def extract_content_tokens(text: str) -> list[str]:
    """Return meaningful non-stopword lowercase tokens preserving order."""
    return [tok for tok in _WORD_RE.findall(text.lower()) if tok not in STOPWORDS]


def _stem_match(token: str, candidate_tokens: set[str]) -> bool:
    if token in candidate_tokens:
        return True
    stem = token[:6] if len(token) >= 6 else token
    return len(stem) >= 4 and any(
        ct.startswith(stem) or token.startswith(ct[:6]) for ct in candidate_tokens if len(ct) >= 4
    )


def _compute_idf_lexical_score(
    query: str,
    query_terms: list[str],
    content: str,
    section_title: str | None,
    idf_weights: dict[str, float],
) -> float:
    if not query_terms:
        return 0.0
    combined_text = f"{section_title or ''} {content}"
    c_tokens = set(_WORD_RE.findall(combined_text.lower()))
    sec_tokens = set(_WORD_RE.findall((section_title or "").lower()))

    total_weight = sum(idf_weights.get(t, 1.0) for t in query_terms) or 1.0
    matched_weight = 0.0
    direct_hits = 0

    for t in query_terms:
        w = idf_weights.get(t, 1.0)
        if _stem_match(t, c_tokens):
            direct_hits += 1
            sec_bonus = 1.25 if _stem_match(t, sec_tokens) else 1.0
            matched_weight += w * sec_bonus
            continue
        synonyms = CONCEPT_SYNONYMS.get(t, ())
        if any(_stem_match(syn, c_tokens) for syn in synonyms):
            matched_weight += w * 0.55

    base = matched_weight / total_weight
    phrase_bonus = 0.2 if query.strip().lower() in content.lower() else 0.0
    if direct_hits == 0 and matched_weight == 0:
        return 0.0
    return min(1.0, base + phrase_bonus)


async def retrieve_candidates(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    query: str,
    query_vector: list[float],
    document_ids: list[uuid.UUID] | None = None,
    top_k_rrf: int = 20,
    allowed_document_ids: set[uuid.UUID] | None = None,
) -> list[RetrievedChunk]:
    """Run hybrid dense + IDF-lexical search joining documents.deleted_at IS NULL (CON-26).

    `allowed_document_ids` is the pre-resolved access-control scope. When provided, an
    empty set returns no candidates (never falls back to searching all documents).
    """
    if allowed_document_ids is not None and not allowed_document_ids:
        return []
    stmt = (
        select(DocumentChunk, Document.title, ExtractedSection.title)
        .join(Document, Document.id == DocumentChunk.document_id)
        .outerjoin(ExtractedSection, ExtractedSection.id == DocumentChunk.section_id)
        .where(
            DocumentChunk.workspace_id == workspace_id,
            Document.deleted_at.is_(None),
        )
    )
    if allowed_document_ids is not None:
        stmt = stmt.where(DocumentChunk.document_id.in_(allowed_document_ids))
    if document_ids:
        stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))

    rows = (await session.execute(stmt)).all()
    if not rows:
        return []

    query_terms = extract_content_tokens(query)
    if not query_terms:
        query_terms = _WORD_RE.findall(query.lower())

    n_docs = len(rows)
    chunk_token_sets = [
        set(_WORD_RE.findall(f"{sec_title or ''} {chunk.content_text}".lower()))
        for chunk, _doc_title, sec_title in rows
    ]
    idf_weights: dict[str, float] = {}
    for term in set(query_terms):
        df = sum(1 for ts in chunk_token_sets if _stem_match(term, ts))
        idf_weights[term] = math.log((n_docs + 1.0) / (df + 0.5)) + 0.5

    q_arr = np.asarray(query_vector, dtype=np.float32)
    q_norm = float(np.linalg.norm(q_arr)) or 1.0

    scored: list[RetrievedChunk] = []
    for chunk, doc_title, sec_title in rows:
        c_arr = np.asarray(chunk.embedding, dtype=np.float32)
        c_norm = float(np.linalg.norm(c_arr)) or 1.0
        dense = float(np.dot(q_arr, c_arr) / (q_norm * c_norm))
        lex = _compute_idf_lexical_score(
            query=query,
            query_terms=query_terms,
            content=chunk.content_text,
            section_title=sec_title,
            idf_weights=idf_weights,
        )
        scored.append(
            RetrievedChunk(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                document_title=doc_title,
                version_id=chunk.version_id,
                page_number=chunk.page_number,
                section_title=sec_title,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                content_text=chunk.content_text,
                dense_cosine=max(0.0, dense),
                lexical_score=lex,
                rrf_score=0.0,
            )
        )

    dense_rank = {
        c.chunk_id: idx + 1
        for idx, c in enumerate(sorted(scored, key=lambda x: x.dense_cosine, reverse=True)[:30])
    }
    lex_rank = {
        c.chunk_id: idx + 1
        for idx, c in enumerate(sorted(scored, key=lambda x: x.lexical_score, reverse=True)[:30])
    }

    k = 60.0
    for item in scored:
        r_d = dense_rank.get(item.chunk_id)
        r_l = lex_rank.get(item.chunk_id)
        rrf = (1.0 / (k + r_d) if r_d else 0.0) + (1.0 / (k + r_l) if r_l else 0.0)
        item.rrf_score = rrf

    ranked = sorted(
        scored,
        key=lambda x: (x.lexical_score, x.rrf_score, x.dense_cosine),
        reverse=True,
    )
    return ranked[:top_k_rrf]


def apply_fair_share_quota(
    candidates: list[RetrievedChunk],
    limit: int = 8,
    min_per_doc: int = 2,
) -> list[RetrievedChunk]:
    """Guarantee fair-share slots per doc when 2-10 documents are in scope."""
    doc_ids = {c.document_id for c in candidates}
    if len(doc_ids) <= 1 or len(candidates) <= limit:
        return candidates[:limit]

    selected: list[RetrievedChunk] = []
    used_ids: set[uuid.UUID] = set()
    per_doc_counts: dict[uuid.UUID, int] = {}

    for c in candidates:
        count = per_doc_counts.get(c.document_id, 0)
        if count < min_per_doc and len(selected) < limit:
            selected.append(c)
            used_ids.add(c.chunk_id)
            per_doc_counts[c.document_id] = count + 1

    for c in candidates:
        if len(selected) >= limit:
            break
        if c.chunk_id not in used_ids:
            selected.append(c)
            used_ids.add(c.chunk_id)

    return selected
