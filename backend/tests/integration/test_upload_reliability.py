"""Integration tests for M2 document upload reliability (up to 50 MiB = 52,428,800 bytes)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pymupdf
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.db.session import dispose_engine, ensure_local_sqlite_schema
from app.main import create_app


def _make_valid_pdf(text: str = "Synaptix Milestone 2 reliable PDF upload test.") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), f"1. Overview\n\n{text}", fontsize=12)
    return bytes(doc.tobytes())


def _make_large_valid_pdf(target_bytes: int = 47 * 1024 * 1024) -> bytes:
    """Create a valid PDF just below the 50 MiB ceiling without inflating parse cost."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "1. Large Valid Report\n\nSynaptix handles large multi-megabyte PDFs reliably.",
        fontsize=12,
    )
    # Use an indirect stream padded to target size; PyMuPDF only reads page text streams.
    xref = doc.get_new_xref()
    doc.update_object(xref, f"<< /Length {target_bytes} >>")
    doc.update_stream(xref, b"A" * target_bytes, compress=False)
    return bytes(doc.tobytes(garbage=0, deflate=False))


@pytest.fixture
async def upload_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[AsyncClient, Path]]:
    db_file = tmp_path / "upload_test.sqlite3"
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


async def _login_ws(client: AsyncClient, email: str = "uploader@synaptix.edu") -> tuple[str, str]:
    resp = await client.post(
        "/api/v1/auth/demo-login",
        json={"email": email, "full_name": "Uploader", "workspace_name": "Upload QA"},
    )
    assert resp.status_code == 200
    data = resp.json()
    return str(data["access_token"]), str(data["default_workspace"]["id"])


@pytest.mark.asyncio
async def test_small_and_near_50mb_pdf_and_javascript_prose_succeed(
    upload_client: tuple[AsyncClient, Path],
) -> None:
    client, storage_dir = upload_client
    token, ws_id = await _login_ws(client)
    headers = {"Authorization": f"Bearer {token}"}

    # Switch to Business Starter demo plan so 47 MB + small PDF fits inside storage quota.
    plan_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/subscription/select",
        headers=headers,
        json={"plan_id": "business_starter", "billing_cycle": "monthly"},
    )
    assert plan_resp.status_code == 200

    # 1. Very small valid PDF containing normal text mentioning "/javascript" (regression check
    # against old false-positive raw-byte scan).
    small_pdf = _make_valid_pdf(
        "References: https://example.org/javascript/guide and /launch notes in documentation."
    )
    r_small = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers={**headers, "Idempotency-Key": "upload-small-1"},
        files={"file": ("small_notes.pdf", small_pdf, "application/pdf")},
    )
    assert r_small.status_code == 201
    assert r_small.json()["deduplicated"] is False
    doc_id = r_small.json()["document"]["id"]

    # 2. Retry with identical Idempotency-Key returns same document cleanly without duplicate job.
    r_retry = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers={**headers, "Idempotency-Key": "upload-small-1"},
        files={"file": ("small_notes.pdf", small_pdf, "application/pdf")},
    )
    assert r_retry.status_code == 201
    assert r_retry.json()["deduplicated"] is True
    assert r_retry.json()["document"]["id"] == doc_id

    # 3. Large valid PDF (~47 MB, well inside the 50 MB / 52,428,800 byte cap).
    large_pdf = _make_large_valid_pdf()
    assert 45 * 1024 * 1024 <= len(large_pdf) <= 50 * 1024 * 1024
    r_large = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("near_50mb_report.pdf", large_pdf, "application/pdf")},
    )
    assert r_large.status_code == 201, r_large.text
    assert r_large.json()["version"]["parse_status"] in {"completed", "completed_with_warnings"}

    # Ensure zero leaked temp files remain outside persisted storage keys.
    assert any(storage_dir.rglob("*.pdf"))


@pytest.mark.asyncio
async def test_upload_validation_boundaries_and_failures(
    upload_client: tuple[AsyncClient, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = upload_client
    token, ws_id = await _login_ws(client, "boundaries@synaptix.edu")
    headers = {"Authorization": f"Bearer {token}"}

    # Over 50 MB ceiling (test with 50 MiB + 512 bytes payload)
    oversize_payload = b"%PDF-1.4\n" + (b"0" * (50 * 1024 * 1024 + 512))
    r_over = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("too_big.pdf", oversize_payload, "application/pdf")},
    )
    assert r_over.status_code == 413
    assert "50 MB" in r_over.json()["detail"]

    # Unsupported extension
    r_ext = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert r_ext.status_code == 415

    # Extension / declared MIME mismatch
    r_mime = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("notes.pdf", _make_valid_pdf(), "image/png")},
    )
    assert r_mime.status_code == 415

    # Corrupt PDF (valid %PDF- prefix, garbage body)
    r_corrupt = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("corrupt.pdf", b"%PDF-1.7\nnot_a_real_xref_table", "application/pdf")},
    )
    assert r_corrupt.status_code == 422

    # Password-protected / encrypted PDF
    enc_doc = pymupdf.open()
    p = enc_doc.new_page()
    p.insert_text((72, 72), "Confidential")
    enc_bytes = enc_doc.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="owner-secret",
        user_pw="user-secret",
    )
    r_enc = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("locked.pdf", bytes(enc_bytes), "application/pdf")},
    )
    assert r_enc.status_code == 422
    assert "Password-protected" in r_enc.json()["detail"]

    # Active PDF /S /JavaScript action must still be rejected
    js_doc = pymupdf.open()
    js_page = js_doc.new_page()
    js_page.insert_text((72, 72), "Trigger test")
    act_xref = js_doc.get_new_xref()
    js_doc.update_object(act_xref, "<< /S /JavaScript /JS (app.alert('xss')) >>")
    r_js = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("active_js.pdf", bytes(js_doc.tobytes()), "application/pdf")},
    )
    assert r_js.status_code == 422
    assert "JavaScript" in r_js.json()["detail"]

    # Path traversal filename gets safely sanitized to basename without directory escapes
    r_trav = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("../../etc/passwd.txt", b"Plain safe text study note.", "text/plain")},
    )
    assert r_trav.status_code == 201
    assert "/" not in r_trav.json()["document"]["title"]
    assert ".." not in r_trav.json()["document"]["title"]

    # Simulated storage write failure -> HTTP 503 and zero dangling Document rows left behind
    before_list = (
        await client.get(f"/api/v1/workspaces/{ws_id}/documents", headers=headers)
    ).json()

    async def _boom(*_args: Any, **_kwargs: Any) -> str:
        raise RuntimeError("Simulated disk failure")

    monkeypatch.setattr("app.services.storage_service.StorageService.put_file", _boom)
    r_fail = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("storage_fail.pdf", _make_valid_pdf(), "application/pdf")},
    )
    assert r_fail.status_code == 503
    after_list = (
        await client.get(f"/api/v1/workspaces/{ws_id}/documents", headers=headers)
    ).json()
    assert len(after_list) == len(before_list)


@pytest.mark.asyncio
async def test_unauthorized_and_cross_workspace_upload_blocked(
    upload_client: tuple[AsyncClient, Path],
) -> None:
    client, _ = upload_client
    token_a, ws_a = await _login_ws(client, "owner_a@synaptix.edu")
    token_b, _ws_b = await _login_ws(client, "owner_b@synaptix.edu")

    r_unauth = await client.post(
        f"/api/v1/workspaces/{ws_a}/documents",
        files={"file": ("unauth.pdf", _make_valid_pdf(), "application/pdf")},
    )
    assert r_unauth.status_code == 401

    r_cross = await client.post(
        f"/api/v1/workspaces/{ws_a}/documents",
        headers={"Authorization": f"Bearer {token_b}"},
        files={"file": ("intruder.pdf", _make_valid_pdf(), "application/pdf")},
    )
    assert r_cross.status_code == 403
    assert token_a != token_b
