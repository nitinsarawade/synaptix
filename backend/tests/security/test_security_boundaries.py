"""Security boundary verification tests (tenant isolation, RBAC, token revocation, signed URLs)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pymupdf
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.db.session import dispose_engine, ensure_local_sqlite_schema
from app.main import create_app


def _sample_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72), "Confidential Research Findings\nRevenue reached 4.2M INR.", fontsize=12
    )
    return bytes(doc.tobytes())


@pytest.fixture
async def sec_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[AsyncClient, Path]]:
    db_file = tmp_path / "security_test.sqlite3"
    storage_dir = tmp_path / "storage"
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", storage_dir.as_posix())
    get_settings.cache_clear()
    await dispose_engine()
    await ensure_local_sqlite_schema(get_settings())

    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac, storage_dir

    await dispose_engine()
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_workspace_isolation_revoked_tokens_signed_urls_and_purge(
    sec_client: tuple[AsyncClient, Path],
) -> None:
    client, storage_dir = sec_client

    # User A creates workspace + uploads a confidential PDF
    reg_a = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@synaptix.edu",
            "password": "StrongPassword!123",
            "full_name": "Alice Analyst",
            "workspace_name": "Alice Confidential",
        },
    )
    assert reg_a.status_code == 201
    token_a = reg_a.json()["access_token"]
    ws_a = reg_a.json()["default_workspace"]["id"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    up = await client.post(
        f"/api/v1/workspaces/{ws_a}/documents",
        headers=headers_a,
        files={"file": ("secret_report.pdf", _sample_pdf(), "application/pdf")},
    )
    assert up.status_code == 201
    doc_id = up.json()["document"]["id"]
    assert any(storage_dir.rglob("*.pdf"))

    # User B registers and tries cross-workspace document, chat, export, and signed-URL access
    reg_b = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "bob@synaptix.edu",
            "password": "StrongPassword!123",
            "full_name": "Bob Outsider",
            "workspace_name": "Bob Private",
        },
    )
    assert reg_b.status_code == 201
    token_b = reg_b.json()["access_token"]
    headers_b = {"Authorization": f"Bearer {token_b}"}

    r_list_b = await client.get(f"/api/v1/workspaces/{ws_a}/documents", headers=headers_b)
    assert r_list_b.status_code == 403
    r_doc_b = await client.get(f"/api/v1/workspaces/{ws_a}/documents/{doc_id}", headers=headers_b)
    assert r_doc_b.status_code == 403
    r_sign_b = await client.post(
        f"/api/v1/workspaces/{ws_a}/documents/{doc_id}/signed-url", headers=headers_b
    )
    assert r_sign_b.status_code == 403
    r_del_b = await client.delete(
        f"/api/v1/workspaces/{ws_a}/documents/{doc_id}", headers=headers_b
    )
    assert r_del_b.status_code == 403

    # Signed download URL succeeds cleanly without sending Authorization in the query URL,
    # while tampered tokens are strictly rejected (401/403).
    signed_meta = await client.post(
        f"/api/v1/workspaces/{ws_a}/documents/{doc_id}/signed-url",
        headers=headers_a,
    )
    assert signed_meta.status_code == 200
    signed_path = signed_meta.json()["signed_path"]
    dl = await client.get(signed_path)
    assert dl.status_code == 200
    assert dl.headers.get("cache-control", "").startswith("no-store")
    assert b"%PDF-" in dl.content

    tampered = await client.get("/api/v1/files/signed-download?token=tampered.jwt.value")
    assert tampered.status_code == 401

    # Security response headers are present
    assert dl.headers.get("x-content-type-options") == "nosniff"
    assert dl.headers.get("x-frame-options") == "DENY"

    # Server-side token revocation: logging out invalidates the previously valid JWT
    logout_resp = await client.post("/api/v1/auth/logout", headers=headers_a)
    assert logout_resp.status_code == 200
    after_logout = await client.get(f"/api/v1/workspaces/{ws_a}/documents", headers=headers_a)
    assert after_logout.status_code == 401

    # Re-login as Alice and delete the document -> storage file is purged cleanly
    login_a = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@synaptix.edu", "password": "StrongPassword!123"},
    )
    assert login_a.status_code == 200
    fresh_headers = {"Authorization": f"Bearer {login_a.json()['access_token']}"}
    del_resp = await client.delete(
        f"/api/v1/workspaces/{ws_a}/documents/{doc_id}",
        headers=fresh_headers,
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "purged"
    assert not list(storage_dir.rglob("*.pdf"))
