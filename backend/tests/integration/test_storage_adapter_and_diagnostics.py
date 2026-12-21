"""Regression tests for storage selection, Windows long filenames, health probe, and restarts."""

from __future__ import annotations

import io
from pathlib import Path

import docx as python_docx
import pymupdf
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.db.session import dispose_engine, ensure_local_sqlite_schema
from app.main import _validate_startup_config, create_app
from app.services.storage_service import StorageService


def _make_docx_bytes(paragraph: str) -> bytes:
    doc = python_docx.Document()
    doc.add_heading("Project Methodology", level=1)
    doc.add_paragraph(paragraph)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    p = doc.new_page()
    p.insert_text((72, 72), text, fontsize=12)
    return bytes(doc.tobytes())


def test_storage_backend_selection_and_production_startup_guards() -> None:
    # Development defaults cleanly to local_filesystem without requiring MinIO or S3.
    local_cfg = Settings(_env_file=None, app_env="local")
    assert local_cfg.resolved_storage_backend == "local_filesystem"

    # Production with fallback still enabled or missing S3 fails startup explicitly.
    bad_prod_fallback = Settings(
        _env_file=None,
        app_env="production",
        database_url="postgresql+asyncpg://u:s3cr3t@db.example.com:5432/synaptix",
        local_auth_secret="prod-only-long-secret-key-value",
        enable_local_storage_fallback=True,
    )
    with pytest.raises(RuntimeError, match="local filesystem storage"):
        _validate_startup_config(bad_prod_fallback)

    bad_prod_missing_s3 = Settings(
        _env_file=None,
        app_env="production",
        database_url="postgresql+asyncpg://u:s3cr3t@db.example.com:5432/synaptix",
        local_auth_secret="prod-only-long-secret-key-value",
        enable_local_storage_fallback=False,
        storage_backend="s3",
        s3_endpoint_url="http://localhost:9000",
        s3_secret_access_key="change-me-local-only",
    )
    with pytest.raises(RuntimeError, match="Persistent private S3"):
        _validate_startup_config(bad_prod_missing_s3)

    valid_prod = Settings(
        _env_file=None,
        app_env="production",
        database_url="postgresql+asyncpg://u:s3cr3t@db.example.com:5432/synaptix",
        local_auth_secret="prod-only-long-secret-key-value",
        enable_local_storage_fallback=False,
        storage_backend="s3",
        s3_endpoint_url="https://s3.eu-west-1.amazonaws.com",
        s3_bucket_name="synaptix-prod-private",
        s3_access_key_id="AKIAEXAMPLEKEYID",
        s3_secret_access_key="super-secret-prod-bucket-key",
    )
    _validate_startup_config(valid_prod)
    assert valid_prod.resolved_storage_backend == "s3_minio"


@pytest.mark.asyncio
async def test_long_filename_docx_csv_health_and_survival_across_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "restart_persist.sqlite3"
    storage_dir = tmp_path / "very_nested" / "local_object_store"
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", storage_dir.as_posix())
    get_settings.cache_clear()
    await dispose_engine()
    await ensure_local_sqlite_schema(get_settings())
    await StorageService(get_settings()).ensure_initialized()

    # 1. Start app instance #1, check /health/storage, upload long-filename DOCX + CSV + PDF.
    app1 = create_app()
    long_docx_name = (
        "SYNAPTIX_Enterprise_Architecture_Comprehensive_Specification_And_"
        "Academic_Evaluation_Methodology_Report_Final_Version_2026.docx"
    )
    docx_bytes = _make_docx_bytes(
        "The experimental telemetry study confirmed 96.2 percent recall using hybrid indexing."
    )

    try:
        async with AsyncClient(transport=ASGITransport(app=app1), base_url="http://app1") as c1:
            sh = await c1.get("/health/storage")
            assert sh.status_code == 200
            sh_json = sh.json()
            assert sh_json["status"] == "healthy"
            assert sh_json["backend"] == "local_filesystem"
            assert sh_json["initialized"] is True
            assert sh_json["accessible"] is True
            assert sh_json["rw_check"] is True
            # Never expose host directory paths or credentials in public health response.
            assert str(tmp_path) not in sh.text

            login = await c1.post(
                "/api/v1/auth/demo-login",
                json={
                    "email": "persist@synaptix.edu",
                    "full_name": "Persistence Check",
                    "workspace_name": "Persist WS",
                },
            )
            assert login.status_code == 200
            token = login.json()["access_token"]
            ws_id = login.json()["default_workspace"]["id"]
            headers = {"Authorization": f"Bearer {token}"}

            r_docx = await c1.post(
                f"/api/v1/workspaces/{ws_id}/documents",
                headers=headers,
                files={
                    "file": (
                        long_docx_name,
                        docx_bytes,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    )
                },
            )
            assert r_docx.status_code == 201, r_docx.text
            docx_id = r_docx.json()["document"]["id"]

            r_csv = await c1.post(
                f"/api/v1/workspaces/{ws_id}/documents",
                headers=headers,
                files={"file": ("metrics.csv", b"region,val\nNorth,42\nSouth,18\n", "text/csv")},
            )
            assert r_csv.status_code == 201
            r_pdf = await c1.post(
                f"/api/v1/workspaces/{ws_id}/documents",
                headers=headers,
                files={
                    "file": ("brief.pdf", _make_pdf_bytes("PDF summary note."), "application/pdf")
                },
            )
            assert r_pdf.status_code == 201

        # 2. Simulate full backend restart (dispose engine & cache, create new app2).
        await dispose_engine()
        get_settings.cache_clear()
        app2 = create_app()
        async with AsyncClient(transport=ASGITransport(app=app2), base_url="http://app2") as c2:
            # Verify downloaded DOCX bytes match identically after backend restart.
            dl = await c2.get(
                f"/api/v1/workspaces/{ws_id}/documents/{docx_id}/download",
                headers=headers,
            )
            assert dl.status_code == 200
            assert dl.content == docx_bytes

            # Verify AI Assistant retrieves the persisted DOCX seamlessly after restart.
            conv = (
                await c2.post(
                    f"/api/v1/workspaces/{ws_id}/conversations",
                    headers=headers,
                    json={"title": "After Restart", "document_ids": [docx_id]},
                )
            ).json()
            ask = await c2.post(
                f"/api/v1/workspaces/{ws_id}/conversations/{conv['id']}/messages",
                headers=headers,
                json={
                    "query": "What recall did the telemetry study confirm?",
                    "document_ids": [docx_id],
                },
            )
            assert ask.status_code == 200
            assert "96.2" in ask.json()["assistant_message"]["content"]
    finally:
        await dispose_engine()
        get_settings.cache_clear()
