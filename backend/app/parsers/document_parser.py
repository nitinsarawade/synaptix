"""Pure deterministic document parsers (zero LLM calls — DOC-04 §3, MDR-08)."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl
import pdfplumber
import polars as pl
import pymupdf
from docx import Document as DocxDocument

fitz: Any = pymupdf

_NUMBERED_HEADING_RE = re.compile(r"^(\d+(?:\.\d+)*)\s+[A-Z0-9][^\n]{2,110}$")


@dataclass(frozen=True)
class ParsedSection:
    heading_level: int
    title: str
    page_start: int
    page_end: int
    section_order: int


@dataclass(frozen=True)
class ParsedTable:
    page_number: int
    table_index: int
    caption: str | None
    headers: list[str]
    rows: list[list[Any]]
    bbox_json: dict[str, float] | None


@dataclass(frozen=True)
class ParsedBlock:
    page_number: int
    section_order: int | None
    section_title: str | None
    text: str
    char_start: int
    char_end: int
    bbox_json: dict[str, float] | None
    ocr_confidence: float | None = None


@dataclass
class ParsedDocument:
    page_count: int
    full_text: str
    ocr_used: bool = False
    warnings: list[dict[str, Any]] = field(default_factory=list)
    sections: list[ParsedSection] = field(default_factory=list)
    blocks: list[ParsedBlock] = field(default_factory=list)
    tables: list[ParsedTable] = field(default_factory=list)


def _clean_text(text: str) -> str:
    return re.sub(r"[ \t]+", " ", text).strip()


def parse_document_file(file_path: Path, extension: str, filename: str) -> ParsedDocument:
    """Parse uploaded file directly from disk to minimize RAM amplification on large files."""
    ext = extension.lower()
    if ext == ".pdf":
        return _parse_pdf_path(file_path, filename)
    return parse_document_bytes(file_path.read_bytes(), ext, filename)


def parse_document_bytes(data: bytes, extension: str, filename: str) -> ParsedDocument:
    """Dispatch deterministic parser strictly by validated extension."""
    ext = extension.lower()
    if ext == ".pdf":
        return _parse_pdf_source(data, None, filename)
    if ext == ".docx":
        return _parse_docx(data, filename)
    if ext in {".txt", ".md"}:
        return _parse_text_or_markdown(data, filename)
    if ext == ".csv":
        return _parse_csv(data, filename)
    if ext == ".xlsx":
        return _parse_xlsx(data, filename)
    raise ValueError(f"Unsupported parser extension: {ext}")


def _parse_pdf_path(file_path: Path, filename: str) -> ParsedDocument:
    return _parse_pdf_source(None, file_path, filename)


def _parse_pdf_source(data: bytes | None, file_path: Path | None, filename: str) -> ParsedDocument:
    try:
        doc: Any = (
            pymupdf.open(str(file_path))  # type: ignore[no-untyped-call]
            if file_path is not None
            else pymupdf.open(stream=data, filetype="pdf")  # type: ignore[no-untyped-call]
        )
    except Exception as exc:
        raise ValueError(f"Unable to read PDF structure: {exc}") from exc

    if doc.needs_pass:
        doc.close()
        raise ValueError("Password-protected PDF cannot be parsed.")
    sections: list[ParsedSection] = []
    blocks: list[ParsedBlock] = []
    tables: list[ParsedTable] = []
    warnings: list[dict[str, Any]] = []
    full_parts: list[str] = []
    cursor = 0
    current_section_order: int | None = None
    current_section_title: str | None = None

    for page_idx in range(len(doc)):
        page_num = page_idx + 1
        page = doc[page_idx]
        rect = page.rect
        width = max(float(rect.width), 1.0)
        height = max(float(rect.height), 1.0)
        page_dict = page.get_text("dict")
        page_chars = 0

        for blk in page_dict.get("blocks", []):
            if blk.get("type") != 0:
                continue
            lines_text: list[str] = []
            max_font_size = 0.0
            is_bold = False
            for line in blk.get("lines", []):
                spans_text: list[str] = []
                for span in line.get("spans", []):
                    st = span.get("text", "")
                    if st:
                        spans_text.append(st)
                    size = float(span.get("size", 0.0))
                    if size > max_font_size:
                        max_font_size = size
                    flags = int(span.get("flags", 0))
                    if flags & 16:
                        is_bold = True
                joined_line = _clean_text("".join(spans_text))
                if joined_line:
                    lines_text.append(joined_line)
            block_text = "\n".join(lines_text).strip()
            if not block_text:
                continue

            page_chars += len(block_text)
            x0, y0, x1, y1 = blk.get("bbox", (0.0, 0.0, width, height))
            norm_bbox = {
                "page": float(page_num),
                "x0": round(max(0.0, min(1.0, float(x0) / width)), 4),
                "y0": round(max(0.0, min(1.0, float(y0) / height)), 4),
                "x1": round(max(0.0, min(1.0, float(x1) / width)), 4),
                "y1": round(max(0.0, min(1.0, float(y1) / height)), 4),
            }

            looks_like_heading = (
                len(block_text) <= 120
                and "\n" not in block_text
                and (
                    max_font_size >= 13.5
                    or (is_bold and max_font_size >= 11.5)
                    or bool(_NUMBERED_HEADING_RE.match(block_text))
                )
            )
            if looks_like_heading:
                level = 1 if max_font_size >= 16.0 else 2
                current_section_order = len(sections) + 1
                current_section_title = block_text
                sections.append(
                    ParsedSection(
                        heading_level=level,
                        title=block_text,
                        page_start=page_num,
                        page_end=page_num,
                        section_order=current_section_order,
                    )
                )

            start = cursor
            end = start + len(block_text)
            blocks.append(
                ParsedBlock(
                    page_number=page_num,
                    section_order=current_section_order,
                    section_title=current_section_title,
                    text=block_text,
                    char_start=start,
                    char_end=end,
                    bbox_json=norm_bbox,
                    ocr_confidence=None,
                )
            )
            full_parts.append(block_text)
            cursor = end + 1

        if page_chars < 50:
            warnings.append(
                {
                    "page": page_num,
                    "code": "LOW_EXTRACTABLE_TEXT",
                    "detail": (
                        f"Page {page_num} has {page_chars} chars (<50); "
                        "OCR fallback recommended when Tesseract binary is installed."
                    ),
                }
            )

    # Extract tables geometrically with pdfplumber, bounded to prevent memory spikes on large PDFs.
    file_size_bytes = file_path.stat().st_size if file_path is not None else len(data or b"")
    if file_size_bytes <= 15 * 1024 * 1024 and len(doc) <= 50:
        try:
            plumb_src: Any = file_path if file_path is not None else io.BytesIO(data or b"")
            with pdfplumber.open(plumb_src) as plumb_doc:
                for page_idx, plumb_page in enumerate(plumb_doc.pages):
                    page_num = page_idx + 1
                    pw = max(float(plumb_page.width or 1.0), 1.0)
                    ph = max(float(plumb_page.height or 1.0), 1.0)
                    found_tables = plumb_page.find_tables()
                    for t_idx, tbl_obj in enumerate(found_tables):
                        raw_rows = tbl_obj.extract() or []
                        if len(raw_rows) < 2:
                            continue
                        headers = [
                            _clean_text(str(cell or f"col_{i + 1}")) or f"col_{i + 1}"
                            for i, cell in enumerate(raw_rows[0])
                        ]
                        data_rows = [
                            [_clean_text(str(cell or "")) for cell in row]
                            for row in raw_rows[1:]
                            if any(str(c or "").strip() for c in row)
                        ]
                        if not data_rows:
                            continue
                        bx0, by0, bx1, by1 = tbl_obj.bbox
                        tables.append(
                            ParsedTable(
                                page_number=page_num,
                                table_index=t_idx + 1,
                                caption=f"{filename} — Page {page_num} Table {t_idx + 1}",
                                headers=headers,
                                rows=data_rows,
                                bbox_json={
                                    "page": float(page_num),
                                    "x0": round(max(0.0, min(1.0, float(bx0) / pw)), 4),
                                    "y0": round(max(0.0, min(1.0, float(by0) / ph)), 4),
                                    "x1": round(max(0.0, min(1.0, float(bx1) / pw)), 4),
                                    "y1": round(max(0.0, min(1.0, float(by1) / ph)), 4),
                                },
                            )
                        )
        except Exception as exc:
            warnings.append({"page": None, "code": "TABLE_PARSE_WARNING", "detail": str(exc)})
    else:
        warnings.append(
            {
                "page": None,
                "code": "LARGE_PDF_TABLE_SCAN_DEFERRED",
                "detail": (
                    "Full geometric table extraction skipped on large PDF (>15 MB or >50 pages) "
                    "to preserve responsive upload times; text & structure extracted completely."
                ),
            }
        )

    page_count = max(len(doc), 1)
    doc.close()
    return ParsedDocument(
        page_count=page_count,
        full_text="\n".join(full_parts),
        ocr_used=False,
        warnings=warnings,
        sections=sections,
        blocks=blocks,
        tables=tables,
    )


def _parse_docx(data: bytes, filename: str) -> ParsedDocument:
    document = DocxDocument(io.BytesIO(data))
    sections: list[ParsedSection] = []
    blocks: list[ParsedBlock] = []
    tables: list[ParsedTable] = []
    full_parts: list[str] = []
    cursor = 0
    sec_order = 0
    sec_title: str | None = None

    for para in document.paragraphs:
        text = _clean_text(para.text)
        if not text:
            continue
        style_name = (para.style.name if para.style else "") or ""
        if style_name.lower().startswith("heading"):
            sec_order += 1
            sec_title = text
            try:
                level = int(style_name.split()[-1])
            except ValueError:
                level = 1
            sections.append(
                ParsedSection(
                    heading_level=max(1, min(6, level)),
                    title=text,
                    page_start=1,
                    page_end=1,
                    section_order=sec_order,
                )
            )
        start = cursor
        end = start + len(text)
        blocks.append(
            ParsedBlock(
                page_number=1,
                section_order=sec_order or None,
                section_title=sec_title,
                text=text,
                char_start=start,
                char_end=end,
                bbox_json=None,
            )
        )
        full_parts.append(text)
        cursor = end + 1

    for idx, tbl in enumerate(document.tables):
        rows_raw = [[_clean_text(c.text) for c in row.cells] for row in tbl.rows]
        if len(rows_raw) < 2:
            continue
        headers = [h or f"col_{i + 1}" for i, h in enumerate(rows_raw[0])]
        tables.append(
            ParsedTable(
                page_number=1,
                table_index=idx + 1,
                caption=f"{filename} — Table {idx + 1}",
                headers=headers,
                rows=rows_raw[1:],
                bbox_json=None,
            )
        )

    return ParsedDocument(
        page_count=1,
        full_text="\n".join(full_parts),
        sections=sections,
        blocks=blocks,
        tables=tables,
    )


def _parse_text_or_markdown(data: bytes, _filename: str) -> ParsedDocument:
    text = data.decode("utf-8", errors="replace")
    sections: list[ParsedSection] = []
    blocks: list[ParsedBlock] = []
    full_parts: list[str] = []
    cursor = 0
    sec_order = 0
    sec_title: str | None = None

    for para in re.split(r"\r?\n\s*\r?\n", text):
        cleaned = para.strip()
        if not cleaned:
            continue
        first_line = cleaned.splitlines()[0].strip()
        if first_line.startswith("#"):
            hashes = len(first_line) - len(first_line.lstrip("#"))
            title = first_line.lstrip("#").strip()
            if title:
                sec_order += 1
                sec_title = title
                sections.append(
                    ParsedSection(
                        heading_level=max(1, min(6, hashes)),
                        title=title,
                        page_start=1,
                        page_end=1,
                        section_order=sec_order,
                    )
                )
        start = cursor
        end = start + len(cleaned)
        blocks.append(
            ParsedBlock(
                page_number=1,
                section_order=sec_order or None,
                section_title=sec_title,
                text=cleaned,
                char_start=start,
                char_end=end,
                bbox_json=None,
            )
        )
        full_parts.append(cleaned)
        cursor = end + 1

    return ParsedDocument(
        page_count=1,
        full_text="\n".join(full_parts),
        sections=sections,
        blocks=blocks,
    )


def _parse_csv(data: bytes, filename: str) -> ParsedDocument:
    text = data.decode("utf-8", errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return ParsedDocument(page_count=1, full_text="")
    headers = [str(h).strip() or f"col_{i + 1}" for i, h in enumerate(rows[0])]
    body = rows[1:]
    summary = (
        f"CSV Dataset '{filename}': {len(body)} rows x {len(headers)} columns "
        f"({', '.join(headers)})."
    )
    return ParsedDocument(
        page_count=1,
        full_text=summary,
        sections=[
            ParsedSection(
                heading_level=1, title=filename, page_start=1, page_end=1, section_order=1
            )
        ],
        blocks=[
            ParsedBlock(
                page_number=1,
                section_order=1,
                section_title=filename,
                text=summary,
                char_start=0,
                char_end=len(summary),
                bbox_json=None,
            )
        ],
        tables=[
            ParsedTable(
                page_number=1,
                table_index=1,
                caption=filename,
                headers=headers,
                rows=body,
                bbox_json=None,
            )
        ],
    )


def _parse_xlsx(data: bytes, filename: str) -> ParsedDocument:
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    sections: list[ParsedSection] = []
    blocks: list[ParsedBlock] = []
    tables: list[ParsedTable] = []
    parts: list[str] = []
    cursor = 0

    for idx, sheet_name in enumerate(wb.sheetnames):
        ws = wb[sheet_name]
        rows_raw = [list(row) for row in ws.iter_rows(values_only=True)]
        non_empty = [r for r in rows_raw if any(v is not None and str(v).strip() != "" for v in r)]
        if len(non_empty) < 2:
            continue
        headers = [
            str(v).strip() if v is not None and str(v).strip() else f"col_{i + 1}"
            for i, v in enumerate(non_empty[0])
        ]
        body = [[("" if v is None else v) for v in r[: len(headers)]] for r in non_empty[1:]]
        sec_order = len(sections) + 1
        sections.append(
            ParsedSection(
                heading_level=1,
                title=sheet_name,
                page_start=idx + 1,
                page_end=idx + 1,
                section_order=sec_order,
            )
        )
        tables.append(
            ParsedTable(
                page_number=idx + 1,
                table_index=1,
                caption=f"{filename} — {sheet_name}",
                headers=headers,
                rows=body,
                bbox_json=None,
            )
        )
        summary = (
            f"Sheet '{sheet_name}': {len(body)} rows x {len(headers)} columns "
            f"({', '.join(headers)})."
        )
        start = cursor
        end = start + len(summary)
        blocks.append(
            ParsedBlock(
                page_number=idx + 1,
                section_order=sec_order,
                section_title=sheet_name,
                text=summary,
                char_start=start,
                char_end=end,
                bbox_json=None,
            )
        )
        parts.append(summary)
        cursor = end + 1

    wb.close()
    return ParsedDocument(
        page_count=max(len(sections), 1),
        full_text="\n".join(parts),
        sections=sections,
        blocks=blocks,
        tables=tables,
    )


def table_to_parquet_bytes(
    headers: list[str], rows: list[list[Any]]
) -> tuple[bytes, dict[str, str]]:
    """Normalize extracted table into cleaned Parquet bytes via Polars (MDR-08)."""
    safe_headers: list[str] = []
    seen: set[str] = set()
    for idx, raw_h in enumerate(headers):
        clean = re.sub(r"[^A-Za-z0-9_]+", "_", raw_h.strip().lower()).strip("_") or f"col_{idx + 1}"
        if clean in seen:
            clean = f"{clean}_{idx + 1}"
        seen.add(clean)
        safe_headers.append(clean)

    col_data: dict[str, list[Any]] = {h: [] for h in safe_headers}
    for row in rows:
        for i, h in enumerate(safe_headers):
            val = row[i] if i < len(row) else None
            if isinstance(val, str):
                stripped = val.strip()
                numeric_candidate = stripped.replace(",", "").replace("$", "").replace("%", "")
                try:
                    val = (
                        float(numeric_candidate)
                        if "." in numeric_candidate
                        else int(numeric_candidate)
                    )
                except ValueError:
                    val = stripped
            col_data[h].append(val)

    df = pl.DataFrame(col_data, strict=False)
    schema = {name: str(dtype) for name, dtype in df.schema.items()}
    buf = io.BytesIO()
    df.write_parquet(buf)
    return buf.getvalue(), schema
