"""End-to-end vertical workflow tests across auth, ingestion, RAG, analytics, and exports."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pymupdf
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.db.session import dispose_engine, ensure_local_sqlite_schema
from app.main import create_app


def _make_sample_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text(
        (72, 72),
        "1. Executive Summary\n\n"
        "Synaptix delivers verifiable document intelligence for academic researchers "
        "and analysts.\n"
        "In FY2026 Q3, telemetry latency improved by 38 percent using hybrid dense and lexical "
        "retrieval with Cohere rerank-v5.0-fast.\n",
        fontsize=12,
    )
    p2 = doc.new_page()
    p2.insert_text(
        (72, 72),
        "2. Security Architecture\n\n"
        "PostgreSQL 16 Row-Level Security isolates every workspace record and derived chunk.\n"
        "Analytics queries execute strictly via validated AnalyticsQuerySpec against read-only "
        "DuckDB without arbitrary LLM Python code execution.\n",
        fontsize=12,
    )
    return doc.tobytes()


@pytest.fixture
async def local_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncClient]:
    db_file = tmp_path / "synaptix_test.sqlite3"
    storage_dir = tmp_path / "storage"
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", storage_dir.as_posix())
    get_settings.cache_clear()
    await dispose_engine()
    await ensure_local_sqlite_schema(get_settings())

    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    await dispose_engine()
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_full_vertical_exhibition_workflow(local_client: AsyncClient) -> None:
    # 1. Login and automatic workspace provisioning
    login_resp = await local_client.post(
        "/api/v1/auth/demo-login",
        json={
            "email": "exhibition@synaptix.edu",
            "full_name": "Exhibition Presenter",
            "workspace_name": "AI Lab Demo",
        },
    )
    assert login_resp.status_code == 200
    auth_data = login_resp.json()
    token = auth_data["access_token"]
    ws_id = auth_data["default_workspace"]["id"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Upload real 2-page PDF
    pdf_bytes = _make_sample_pdf_bytes()
    up_resp = await local_client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("synaptix_architecture.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Synaptix Architecture Brief"},
    )
    assert up_resp.status_code == 201
    doc_id = up_resp.json()["document"]["id"]

    # 3. Inspect parsed document intelligence detail
    detail_resp = await local_client.get(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=headers
    )
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["version"]["page_count"] == 2
    assert detail["version"]["overview"]["chunk_count"] >= 1
    assert detail["chunks"][0]["embedding_model"].startswith("text-embedding-3-small")

    # 4. Ask grounded RAG question -> receives [1] verified citation with page number
    conv_resp = await local_client.post(
        f"/api/v1/workspaces/{ws_id}/conversations",
        headers=headers,
        json={"title": "Architecture Q&A", "document_ids": [doc_id]},
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["id"]

    msg_resp = await local_client.post(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
        headers=headers,
        json={"query": "How much did telemetry latency improve and how is analytics secured?"},
    )
    assert msg_resp.status_code == 200
    msg_data = msg_resp.json()["assistant_message"]
    assert "[1]" in msg_data["content"]
    assert len(msg_data["citations"]) >= 1
    assert msg_data["citations"][0]["page_number"] in (1, 2)

    # 5. Insufficient evidence check
    refusal_resp = await local_client.post(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
        headers=headers,
        json={"query": "What is the Martian rover Z99X lithium serial code?"},
    )
    assert refusal_resp.status_code == 200
    assert "ERR_EVIDENCE_INSUFFICIENT" in refusal_resp.json()["assistant_message"]["content"]

    # 6. Upload CSV dataset & query AnalyticsQuerySpec -> ECharts option + SQL lineage
    csv_bytes = b"quarter,accuracy_pct,latency_ms\nQ1,84.2,410\nQ2,89.5,320\nQ3,93.8,254\n"
    csv_resp = await local_client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("benchmark_metrics.csv", csv_bytes, "text/csv")},
    )
    assert csv_resp.status_code == 201
    csv_doc_id = csv_resp.json()["document"]["id"]

    ds_list = await local_client.get(f"/api/v1/workspaces/{ws_id}/datasets", headers=headers)
    assert ds_list.status_code == 200
    dataset_id = ds_list.json()[0]["id"]

    aq_resp = await local_client.post(
        f"/api/v1/workspaces/{ws_id}/analytics/query",
        headers=headers,
        json={
            "dataset_id": dataset_id,
            "query_spec": {
                "dataset_id": dataset_id,
                "group_by": ["quarter"],
                "metrics": [{"column": "accuracy_pct", "agg": "avg", "alias": "avg_acc"}],
                "chart_type": "bar",
            },
        },
    )
    assert aq_resp.status_code == 200
    aq = aq_resp.json()
    assert len(aq["rows"]) == 3
    assert "echarts_config" in aq
    assert "SELECT" in aq["sql_lineage"]

    # Block SQL injection in column name
    bad_aq = await local_client.post(
        f"/api/v1/workspaces/{ws_id}/analytics/query",
        headers=headers,
        json={
            "dataset_id": dataset_id,
            "query_spec": {
                "dataset_id": dataset_id,
                "group_by": ["quarter; DROP TABLE users; --"],
                "metrics": [{"column": "accuracy_pct", "agg": "avg"}],
                "chart_type": "bar",
            },
        },
    )
    assert bad_aq.status_code == 400

    # 7. Insights, Compare, Graph status (C5 isolated), Workflows & PDF Export
    ins_resp = await local_client.post(
        f"/api/v1/workspaces/{ws_id}/insights/generate", headers=headers, json={}
    )
    assert ins_resp.status_code == 200
    assert ins_resp.json()["result"]["documents_analyzed"] == 2

    cmp_resp = await local_client.post(
        f"/api/v1/workspaces/{ws_id}/compare",
        headers=headers,
        json={"document_ids": [doc_id, csv_doc_id], "topics": ["telemetry latency"]},
    )
    assert cmp_resp.status_code == 200

    graph_resp = await local_client.get(
        f"/api/v1/workspaces/{ws_id}/graph/subgraph", headers=headers
    )
    assert graph_resp.status_code == 200
    assert graph_resp.json()["status"] == "pending_c5_resolution"

    wf_resp = await local_client.post(
        f"/api/v1/workspaces/{ws_id}/workflows",
        headers=headers,
        json={
            "name": "Executive Brief Pipeline",
            "steps": [{"step_id": "step_1", "name": "Extract telemetry", "action": "extract"}],
        },
    )
    assert wf_resp.status_code == 201
    wf_id = wf_resp.json()["id"]
    wf_run = await local_client.post(
        f"/api/v1/workspaces/{ws_id}/workflows/{wf_id}/runs",
        headers=headers,
        json={"document_ids": [doc_id]},
    )
    assert wf_run.status_code == 200
    assert wf_run.json()["status"] == "completed"

    exp_resp = await local_client.post(
        f"/api/v1/workspaces/{ws_id}/exports",
        headers=headers,
        json={"title": "Demo Intelligence Report", "export_format": "pdf"},
    )
    assert exp_resp.status_code == 201
    exp_id = exp_resp.json()["id"]
    dl_resp = await local_client.get(
        f"/api/v1/workspaces/{ws_id}/exports/{exp_id}/download", headers=headers
    )
    assert dl_resp.status_code == 200
    assert dl_resp.content.startswith(b"%PDF-")

    # 8. Cross-workspace isolation verification
    user2_login = await local_client.post(
        "/api/v1/auth/demo-login",
        json={"email": "outsider@synaptix.edu", "full_name": "Outsider"},
    )
    outsider_headers = {"Authorization": f"Bearer {user2_login.json()['access_token']}"}
    forbidden = await local_client.get(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=outsider_headers
    )
    assert forbidden.status_code == 403

    # 9. Document active purge & cascade verification
    del_resp = await local_client.delete(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=headers
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "purged"
    after_del = await local_client.get(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=headers
    )
    assert after_del.status_code == 404
