"""Post-generation CitationVerifier enforcing zero fabricated citations."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from app.rag.retriever import RetrievedChunk

_CITE_TAG_RE = re.compile(r"\[cite:([0-9a-fA-F-]{36})\]")


@dataclass(frozen=True)
class VerifiedCitationItem:
    chip_number: int
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    version_id: uuid.UUID
    page_number: int
    section_title: str | None
    char_start: int
    char_end: int
    quoted_snippet: str
    claim_type: str


def verify_and_format_citations(
    raw_answer: str,
    retrieved_chunks: list[RetrievedChunk],
) -> tuple[str, list[VerifiedCitationItem]]:
    """Validate `[cite:{chunk_id}]` anchors against allowed chunks and emit [1], [2] chips."""
    by_id: dict[str, RetrievedChunk] = {str(c.chunk_id): c for c in retrieved_chunks}
    ordered_citations: list[VerifiedCitationItem] = []
    chip_by_chunk: dict[str, int] = {}

    def _replace(match: re.Match[str]) -> str:
        cid = match.group(1)
        chunk = by_id.get(cid)
        if chunk is None:
            return ""  # Strip fabricated / out-of-scope citation tags silently.
        if cid not in chip_by_chunk:
            chip_num = len(ordered_citations) + 1
            chip_by_chunk[cid] = chip_num
            snippet = chunk.content_text.strip()
            if len(snippet) > 320:
                snippet = snippet[:317].rstrip() + "..."
            ordered_citations.append(
                VerifiedCitationItem(
                    chip_number=chip_num,
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    document_title=chunk.document_title,
                    version_id=chunk.version_id,
                    page_number=chunk.page_number,
                    section_title=chunk.section_title,
                    char_start=chunk.char_start,
                    char_end=chunk.char_end,
                    quoted_snippet=snippet,
                    claim_type="sourced_fact",
                )
            )
        return f"[{chip_by_chunk[cid]}]"

    cleaned = _CITE_TAG_RE.sub(_replace, raw_answer).strip()
    return cleaned, ordered_citations
