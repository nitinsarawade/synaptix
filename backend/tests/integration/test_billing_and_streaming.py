"""Integration tests for prototype subscriptions, streaming chat, rename/delete, and drilldown."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.db.session import dispose_engine, ensure_local_sqlite_schema
from app.main import create_app


@pytest.fixture
async def m2_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    db_file = tmp_path / "m2_features.sqlite3"
    storage_dir = tmp_path / "storage"
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", storage_dir.as_posix())
    get_settings.cache_clear()
    await dispose_engine()
    await ensure_local_sqlite_schema(get_settings())

    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    await dispose_engine()
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_prototype_plans_quota_streaming_and_drilldown(m2_client: AsyncClient) -> None:
    plans = await m2_client.get("/api/v1/billing/plans")
    assert plans.status_code == 200
    pdata = plans.json()
    assert pdata["prototype_mode"] is True
    assert pdata["currency"] == "INR"
    plan_ids = [p["plan_id"] for p in pdata["plans"]]
    assert plan_ids == [
        "student_free",
        "student_plus",
        "researcher",
        "business_starter",
        "business_growth",
        "enterprise",
    ]

    login = await m2_client.post(
        "/api/v1/auth/demo-login",
        json={"email": "m2user@synaptix.edu", "full_name": "M2 Tester", "workspace_name": "QA Lab"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    ws_id = login.json()["default_workspace"]["id"]
    headers = {"Authorization": f"Bearer {token}"}

    # Default prototype plan starts at student_plus so full comparison/workflows work out of the box
    sub = (await m2_client.get(f"/api/v1/workspaces/{ws_id}/subscription", headers=headers)).json()
    assert sub["active_plan"]["plan_id"] == "student_plus"

    # Switch to Student Free -> gated comparison feature returns 403 from backend enforcement
    sel_free = await m2_client.post(
        f"/api/v1/workspaces/{ws_id}/subscription/select",
        headers=headers,
        json={"plan_id": "student_free", "billing_cycle": "monthly"},
    )
    assert sel_free.status_code == 200
    assert (
        sel_free.json()["confirmation_message"]
        == "Demo subscription updated. No payment was collected."
    )

    # While on Student Free, cross-document comparison is gated by backend entitlement check
    blocked_cmp = await m2_client.post(
        f"/api/v1/workspaces/{ws_id}/compare",
        headers=headers,
        json={"document_ids": []},
    )
    assert blocked_cmp.status_code == 403

    # Switch back to Student Plus and cancel -> canceled_demo reverts to Student Free
    sel = await m2_client.post(
        f"/api/v1/workspaces/{ws_id}/subscription/select",
        headers=headers,
        json={"plan_id": "student_plus", "billing_cycle": "monthly"},
    )
    assert sel.status_code == 200
    assert sel.json()["payment_collected"] is False

    cancel = await m2_client.post(
        f"/api/v1/workspaces/{ws_id}/subscription/cancel", headers=headers
    )
    assert cancel.status_code == 200
    assert "no refund or payment action was executed" in cancel.json()["confirmation_message"]

    # Upload a CSV dataset and verify AnalyticsQuerySpec filtering + drill-down + pie negative check
    csv_bytes = (
        b"region,quarter,revenue,growth_delta\n"
        b"North,2026-Q1,120,10\n"
        b"South,2026-Q1,90,-5\n"
        b"North,2026-Q2,155,15\n"
    )
    up_csv = await m2_client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("quarterly_sales.csv", csv_bytes, "text/csv")},
    )
    assert up_csv.status_code == 201

    ds_list = (await m2_client.get(f"/api/v1/workspaces/{ws_id}/datasets", headers=headers)).json()
    assert len(ds_list) >= 1
    ds_id = ds_list[0]["id"]

    prof = (
        await m2_client.get(f"/api/v1/workspaces/{ws_id}/datasets/{ds_id}/profile", headers=headers)
    ).json()
    assert "quarter" in prof["columns"]

    # Pie chart with negative values returns honest 400 error instead of broken slice
    bad_pie = await m2_client.post(
        f"/api/v1/workspaces/{ws_id}/analytics/query",
        headers=headers,
        json={
            "dataset_id": ds_id,
            "query_spec": {
                "dataset_id": ds_id,
                "group_by": ["region"],
                "metrics": [{"column": "growth_delta", "agg": "sum"}],
                "chart_type": "pie",
            },
        },
    )
    assert bad_pie.status_code == 400

    # Valid filtered bar chart + drill-down underlying rows
    bar = await m2_client.post(
        f"/api/v1/workspaces/{ws_id}/analytics/query",
        headers=headers,
        json={
            "dataset_id": ds_id,
            "query_spec": {
                "dataset_id": ds_id,
                "group_by": ["region"],
                "metrics": [{"column": "revenue", "agg": "sum"}],
                "chart_type": "bar",
                "date_column": "quarter",
                "date_from": "2026-Q1",
                "date_to": "2026-Q2",
            },
        },
    )
    assert bar.status_code == 200
    assert bar.json()["rows"]

    drill = await m2_client.get(
        f"/api/v1/workspaces/{ws_id}/datasets/{ds_id}/rows?filter_column=region&filter_value=North",
        headers=headers,
    )
    assert drill.status_code == 200
    assert drill.json()["total_returned"] == 2

    # Conversation SSE streaming + rename + delete
    conv = (
        await m2_client.post(
            f"/api/v1/workspaces/{ws_id}/conversations",
            headers=headers,
            json={"title": "Initial Chat"},
        )
    ).json()
    conv_id = conv["id"]

    stream_resp = await m2_client.post(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"query": "Hi, what can you do?"},
    )
    assert stream_resp.status_code == 200
    body_text = stream_resp.text
    assert "event: delta" in body_text
    assert "event: complete" in body_text
    # Ensure complete event carries valid JSON with live_llm_used=False transparently
    for block in body_text.split("\n\n"):
        if block.startswith("event: complete"):
            data_line = block.split("data: ", 1)[1]
            payload = json.loads(data_line)
            assert payload["telemetry"]["live_llm_used"] is False

    ren = await m2_client.patch(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}",
        headers=headers,
        json={"title": "Renamed Research Thread"},
    )
    assert ren.status_code == 200
    assert ren.json()["title"] == "Renamed Research Thread"

    del_conv = await m2_client.delete(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}",
        headers=headers,
    )
    assert del_conv.status_code == 200
