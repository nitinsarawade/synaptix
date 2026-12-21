"""Tests for distinct RAG responses, history handling, LiteLLM fallback, and local auth."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pymupdf
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.db.session import dispose_engine, ensure_local_sqlite_schema
from app.main import create_app


def _make_rich_research_pdf() -> bytes:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_textbox(
        pymupdf.Rect(54, 54, 540, 740),
        "1. Study Objective\n\n"
        "The main objective of this research project is to measure clinical triage accuracy "
        "in rural primary care clinics across northern districts.\n\n"
        "2. Methodology and Experimental Design\n\n"
        "We evaluated a randomized crossover methodology comparing structured checklists against "
        "baseline physician intake across 420 anonymized patient visits.",
        fontsize=11,
    )
    p2 = doc.new_page()
    p2.insert_textbox(
        pymupdf.Rect(54, 54, 540, 740),
        "3. Key Findings and Results\n\n"
        "Diagnostic sensitivity improved by 22.4 percent and median intake time dropped "
        "to 4.1 minutes.\n\n"
        "4. Limitations and Risks\n\n"
        "A primary limitation is the short 6-week observation window and exclusion of "
        "pediatric clinics.",
        fontsize=11,
    )
    return doc.tobytes()


@pytest.fixture
async def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    db_file = tmp_path / "rag_auth_test.sqlite3"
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
async def test_auth_config_register_login_and_logout(client: AsyncClient) -> None:
    cfg = await client.get("/api/v1/auth/config")
    assert cfg.status_code == 200
    assert cfg.json()["auth0_configured"] is False
    assert cfg.json()["password_auth_enabled"] is True

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "student@university.edu",
            "password": "StrongPassword!123",
            "full_name": "Alex Rivera",
            "workspace_name": "Biology Notes",
            "remember_me": True,
        },
    )
    assert reg.status_code == 201
    assert reg.json()["auth_mode"] == "local_password"

    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "student@university.edu", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    good_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "student@university.edu", "password": "StrongPassword!123"},
    )
    assert good_login.status_code == 200
    token = good_login.json()["access_token"]

    logout_resp = await client.post(
        "/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"}
    )
    assert logout_resp.status_code == 200
    assert logout_resp.json()["status"] == "signed_out"


@pytest.mark.asyncio
async def test_distinct_questions_produce_distinct_grounded_answers(
    client: AsyncClient,
) -> None:
    reg = await client.post(
        "/api/v1/auth/demo-login",
        json={"email": "research@synaptix.edu", "workspace_name": "Paper Review"},
    )
    ws_id = reg.json()["default_workspace"]["id"]
    hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    up = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=hdr,
        files={"file": ("clinical_study.pdf", _make_rich_research_pdf(), "application/pdf")},
    )
    assert up.status_code == 201
    doc_id = up.json()["document"]["id"]

    conv = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations",
        headers=hdr,
        json={"title": "Paper Analysis", "document_ids": [doc_id]},
    )
    conv_id = conv.json()["id"]

    questions = [
        "What is the main objective of this document?",
        "What methodology does the document describe?",
        "What are the key findings?",
        "What limitations are mentioned?",
    ]
    answers: list[str] = []
    for q in questions:
        resp = await client.post(
            f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
            headers=hdr,
            json={"query": q},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["assistant_message"]["live_llm_used"] is False
        assert len(body["assistant_message"]["citations"]) >= 1
        answers.append(body["assistant_message"]["content"])

    assert len(set(answers)) == 4
    assert "clinical triage accuracy" in answers[0].lower()
    assert "randomized crossover methodology" in answers[1].lower()
    assert "22.4 percent" in answers[2].lower()
    assert "6-week observation window" in answers[3].lower()


@pytest.mark.asyncio
async def test_litellm_live_provider_history_and_fallback_behavior(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    recorded_calls: list[list[dict[str, str]]] = []

    async def _fake_acompletion(**kwargs: Any) -> Any:
        msgs: list[dict[str, str]] = kwargs["messages"]
        recorded_calls.append(msgs)
        last_user = msgs[-1]["content"]
        user_q = last_user.split("User Question:", 1)[-1].lower()
        import re

        m = re.search(r'chunk_id="([0-9a-fA-F-]{36})"', last_user)
        cid = m.group(1) if m else "00000000-0000-0000-0000-000000000000"
        if "methodology" in user_q:
            text = f"Live AI says the methodology is randomized crossover testing [cite:{cid}]."
        else:
            text = f"Live AI says the objective is clinical triage accuracy [cite:{cid}]."
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
            usage=SimpleNamespace(prompt_tokens=120, completion_tokens=20),
        )

    monkeypatch.setattr("app.rag.generator.litellm.acompletion", _fake_acompletion)

    reg = await client.post(
        "/api/v1/auth/demo-login",
        json={"email": "litellm@synaptix.edu", "workspace_name": "LLM Test"},
    )
    ws_id = reg.json()["default_workspace"]["id"]
    hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    up = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=hdr,
        files={"file": ("study.pdf", _make_rich_research_pdf(), "application/pdf")},
    )
    assert up.status_code == 201
    doc_id = up.json()["document"]["id"]
    conv_id = (
        await client.post(
            f"/api/v1/workspaces/{ws_id}/conversations",
            headers=hdr,
            json={"title": "Live Test", "document_ids": [doc_id]},
        )
    ).json()["id"]

    # Enable simulated Gemini primary LLM key for live LiteLLM generation
    monkeypatch.setenv("GEMINI_API_KEY", "gm-test-fake")
    get_settings.cache_clear()

    r1 = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
        headers=hdr,
        json={"query": "What is the main objective?"},
    )
    assert r1.json()["assistant_message"]["live_llm_used"] is True
    assert "clinical triage accuracy" in r1.json()["assistant_message"]["content"]

    r2 = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
        headers=hdr,
        json={"query": "What methodology was used?"},
    )
    assert r2.json()["assistant_message"]["live_llm_used"] is True
    assert "randomized crossover testing" in r2.json()["assistant_message"]["content"]
    # Second call includes conversation history from turn 1
    assert len(recorded_calls) == 2
    assert len(recorded_calls[1]) > len(recorded_calls[0])

    # Now simulate provider failure -> honest fallback without fabrication
    async def _failing_acompletion(**_kwargs: Any) -> Any:
        raise RuntimeError("Upstream timeout")

    monkeypatch.setattr("app.rag.generator.litellm.acompletion", _failing_acompletion)
    r3 = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
        headers=hdr,
        json={"query": "What are the key findings?"},
    )
    assert r3.status_code == 200
    assert r3.json()["assistant_message"]["live_llm_used"] is False
    assert "RuntimeError" in (r3.json()["assistant_message"]["fallback_reason"] or "")
    assert "22.4 percent" in r3.json()["assistant_message"]["content"]
    get_settings.cache_clear()
