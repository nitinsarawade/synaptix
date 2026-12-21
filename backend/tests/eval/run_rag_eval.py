"""Repeatable AI evaluation suite for Synaptix RAG assistant behavior.

Run directly from `backend/`:
    .venv\\Scripts\\python.exe tests/eval/run_rag_eval.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path

import pymupdf
from httpx import ASGITransport, AsyncClient

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.db.session import dispose_engine, ensure_local_sqlite_schema  # noqa: E402
from app.main import create_app  # noqa: E402


def _make_study_a_pdf() -> bytes:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_textbox(
        pymupdf.Rect(54, 54, 540, 740),
        "1. Study Objective\n\n"
        "The objective of Study A is to measure automated chest radiograph screening recall "
        "in rural primary clinics.\n\n"
        "2. Methodology\n\n"
        "We applied a prospective crossover trial across 320 patients using blinded radiologist "
        "consensus as the reference standard.\n",
        fontsize=11,
    )
    p2 = doc.new_page()
    p2.insert_textbox(
        pymupdf.Rect(54, 54, 540, 740),
        "3. Key Findings\n\n"
        "Sensitivity reached 91.5 percent while median triage turnaround fell from 14 minutes "
        "to 3.8 minutes.\n\n"
        "4. Limitations\n\n"
        "Limitations include single-season sampling and exclusion of pediatric admissions.\n",
        fontsize=11,
    )
    return bytes(doc.tobytes())


def _make_study_b_pdf() -> bytes:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_textbox(
        pymupdf.Rect(54, 54, 540, 740),
        "1. Objective & Comparison\n\n"
        "Study B benchmarks tele-radiology staffing models in urban hospitals.\n\n"
        "2. Findings & Differences\n\n"
        "Urban screening achieved 94.2 percent sensitivity but incurred higher median turnaround "
        "at 9.5 minutes due to specialist queue contention.\n",
        fontsize=11,
    )
    return bytes(doc.tobytes())


async def run_evaluation() -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        db_file = tmp_path / "eval.sqlite3"
        storage_dir = tmp_path / "storage"
        import os

        os.environ["APP_ENV"] = "local"
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
        os.environ["LOCAL_STORAGE_DIR"] = storage_dir.as_posix()
        get_settings.cache_clear()
        await dispose_engine()
        await ensure_local_sqlite_schema(get_settings())

        app = create_app()
        results: list[dict[str, object]] = []
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://eval") as client:
                login = await client.post(
                    "/api/v1/auth/demo-login",
                    json={
                        "email": "eval@synaptix.edu",
                        "full_name": "Evaluator",
                        "workspace_name": "Eval",
                    },
                )
                token = login.json()["access_token"]
                ws_id = login.json()["default_workspace"]["id"]
                headers = {"Authorization": f"Bearer {token}"}

                up_a = await client.post(
                    f"/api/v1/workspaces/{ws_id}/documents",
                    headers=headers,
                    files={"file": ("study_a.pdf", _make_study_a_pdf(), "application/pdf")},
                )
                doc_a = up_a.json()["document"]["id"]
                up_b = await client.post(
                    f"/api/v1/workspaces/{ws_id}/documents",
                    headers=headers,
                    files={"file": ("study_b.pdf", _make_study_b_pdf(), "application/pdf")},
                )
                doc_b = up_b.json()["document"]["id"]

                conv_id = (
                    await client.post(
                        f"/api/v1/workspaces/{ws_id}/conversations",
                        headers=headers,
                        json={"title": "RAG Eval Run"},
                    )
                ).json()["id"]

                cases = [
                    (
                        "objective",
                        "What is the main objective of Study A?",
                        [doc_a],
                        ["recall", "radiograph"],
                        True,
                    ),
                    (
                        "methodology",
                        "Explain the methodology used in Study A.",
                        [doc_a],
                        ["crossover", "320"],
                        True,
                    ),
                    (
                        "findings",
                        "What are the key findings on sensitivity?",
                        [doc_a],
                        ["91.5"],
                        True,
                    ),
                    (
                        "limitations",
                        "What limitations are mentioned?",
                        [doc_a],
                        ["pediatric", "single-season"],
                        True,
                    ),
                    (
                        "comparison",
                        "Compare findings across these two studies.",
                        [doc_a, doc_b],
                        ["91.5", "94.2"],
                        True,
                    ),
                    (
                        "followup",
                        "And what about turnaround time there?",
                        [doc_a],
                        ["3.8", "minutes"],
                        True,
                    ),
                    (
                        "insufficient",
                        "What was the stock price of Boeing in 1998?",
                        [doc_a, doc_b],
                        ["insufficient"],
                        False,
                    ),
                    (
                        "general",
                        "Hi, what can you do?",
                        [doc_a],
                        ["upload", "citations"],
                        False,
                    ),
                ]

                for category, question, scope_ids, expected_terms, expect_citations in cases:
                    resp = await client.post(
                        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
                        headers=headers,
                        json={"query": question, "document_ids": scope_ids},
                    )
                    data = resp.json()
                    answer_low = data["assistant_message"]["content"].lower()
                    cites = data["assistant_message"]["citations"]
                    has_term = any(t.lower() in answer_low for t in expected_terms)
                    cite_ok = (len(cites) > 0) if expect_citations else True
                    passed = resp.status_code == 200 and has_term and cite_ok
                    results.append(
                        {
                            "category": category,
                            "passed": passed,
                            "citations": len(cites),
                            "model_used": data["assistant_message"]["model_used"],
                            "live_llm_used": data["telemetry"]["live_llm_used"],
                        }
                    )
        finally:
            await dispose_engine()
            get_settings.cache_clear()

    passed_count = sum(1 for r in results if r["passed"])
    return {"total": len(results), "passed": passed_count, "cases": results}


if __name__ == "__main__":
    summary = asyncio.run(run_evaluation())
    print(json.dumps(summary, indent=2))
    if summary["passed"] != summary["total"]:
        raise SystemExit(1)
