"""Structure-aware chunker respecting headings, paragraphs, pages & atomic tables (OD-13)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.parsers.document_parser import ParsedDocument, ParsedTable


@dataclass(frozen=True)
class ChunkCandidate:
    chunk_index: int
    content_text: str
    token_count: int
    page_number: int
    char_start: int
    char_end: int
    section_order: int | None
    section_title: str | None
    table_index_ref: int | None
    bbox_json: dict[str, Any] | None
    chunk_type: str  # 'text' | 'table'
    ocr_confidence: float | None


def estimate_tokens(text: str) -> int:
    """Fast token count approximation aligned with ~4 chars/token English prose."""
    words = len(text.split())
    return max(1, int(words * 1.3))


def build_chunks(
    parsed: ParsedDocument,
    target_tokens: int = 500,
    overlap_tokens: int = 65,
) -> list[ChunkCandidate]:
    """Produce structure-aware 450-600 token chunks with 60-80 token same-section overlap."""
    chunks: list[ChunkCandidate] = []
    cur_texts: list[str] = []
    cur_tokens = 0
    cur_page = 1
    cur_section_order: int | None = None
    cur_section_title: str | None = None
    cur_start = 0
    cur_end = 0
    cur_bbox: dict[str, Any] | None = None

    def flush() -> None:
        nonlocal cur_texts, cur_tokens, cur_start, cur_end, cur_bbox
        if not cur_texts:
            return
        combined = "\n".join(cur_texts).strip()
        if combined:
            chunks.append(
                ChunkCandidate(
                    chunk_index=len(chunks),
                    content_text=combined,
                    token_count=estimate_tokens(combined),
                    page_number=cur_page,
                    char_start=cur_start,
                    char_end=cur_end,
                    section_order=cur_section_order,
                    section_title=cur_section_title,
                    table_index_ref=None,
                    bbox_json=cur_bbox,
                    chunk_type="text",
                    ocr_confidence=None,
                )
            )
        cur_texts = []
        cur_tokens = 0
        cur_bbox = None

    for blk in parsed.blocks:
        blk_tokens = estimate_tokens(blk.text)
        section_changed = blk.section_order != cur_section_order and cur_texts
        if section_changed:
            flush()
        elif cur_tokens + blk_tokens > target_tokens and cur_texts:
            prev_text = "\n".join(cur_texts)
            flush()
            # Carry intra-section overlap (60-80 tokens) across chunks in same section.
            overlap_words = prev_text.split()[-(max(10, overlap_tokens // 2)) :]
            if overlap_words:
                overlap_str = " ".join(overlap_words)
                cur_texts = [overlap_str]
                cur_tokens = estimate_tokens(overlap_str)

        if not cur_texts:
            cur_page = blk.page_number
            cur_section_order = blk.section_order
            cur_section_title = blk.section_title
            cur_start = blk.char_start
            cur_bbox = blk.bbox_json
        cur_texts.append(blk.text)
        cur_tokens += blk_tokens
        cur_end = blk.char_end

    flush()

    # Dual table representation: atomic or row-batched Markdown chunks with prepended headers.
    for idx, tbl in enumerate(parsed.tables):
        for t_chunk in _chunk_table(tbl, idx, start_chunk_index=len(chunks)):
            chunks.append(t_chunk)

    return chunks


def _chunk_table(
    tbl: ParsedTable, table_idx_ref: int, start_chunk_index: int
) -> list[ChunkCandidate]:
    header_line = "| " + " | ".join(tbl.headers) + " |"
    sep_line = "| " + " | ".join("---" for _ in tbl.headers) + " |"
    prefix = f"Table ({tbl.caption or f'Table {tbl.table_index}'}):\n{header_line}\n{sep_line}"
    all_rows = ["| " + " | ".join(str(c) for c in row) + " |" for row in tbl.rows]
    full_md = prefix + "\n" + "\n".join(all_rows)
    if estimate_tokens(full_md) <= 600:
        return [
            ChunkCandidate(
                chunk_index=start_chunk_index,
                content_text=full_md,
                token_count=estimate_tokens(full_md),
                page_number=tbl.page_number,
                char_start=0,
                char_end=len(full_md),
                section_order=None,
                section_title=tbl.caption,
                table_index_ref=table_idx_ref,
                bbox_json=tbl.bbox_json,
                chunk_type="table",
                ocr_confidence=None,
            )
        ]

    # Split large tables by 20-row batches with prepended headers (OD-13).
    out: list[ChunkCandidate] = []
    batch_size = 20
    for offset in range(0, len(all_rows), batch_size):
        batch = all_rows[offset : offset + batch_size]
        md = prefix + "\n" + "\n".join(batch)
        out.append(
            ChunkCandidate(
                chunk_index=start_chunk_index + len(out),
                content_text=md,
                token_count=estimate_tokens(md),
                page_number=tbl.page_number,
                char_start=0,
                char_end=len(md),
                section_order=None,
                section_title=tbl.caption,
                table_index_ref=table_idx_ref,
                bbox_json=tbl.bbox_json,
                chunk_type="table",
                ocr_confidence=None,
            )
        )
    return out
