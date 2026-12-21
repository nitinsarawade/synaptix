"""Adversarial negative tests for private-by-default document access control (P0).

Covers the acceptance criteria from the Synaptix product direction document:
  - Uploader A uploads a private document; employee B cannot find, open, cite, download or
    derive answers from it, and gets a neutral no-verifiable-information response.
  - Explicit share grants access; revoking it blocks access again immediately (including
    conversation history citations and exports).
  - Group shares and explicit workspace publishing work; group removal revokes access.
  - Workspace administrators do NOT get content access to private uploads.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import pymupdf
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import dispose_engine, ensure_local_sqlite_schema, get_session_factory
from app.main import create_app
from app.models.workflow import AuditEvent

SECRET_TERMS = ("bluefin", "9.7")


def _bluefin_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(
        pymupdf.Rect(54, 54, 540, 740),
        "1. Confidential Acquisition Plan\n\n"
        "Project Bluefin budget is 9.7 million dollars and must remain strictly confidential.\n\n"
        "2. Timeline\n\n"
        "Project Bluefin closes in the fourth quarter after regulatory approval.\n",
        fontsize=11,
    )
    return bytes(doc.tobytes())


@pytest.fixture
async def acl_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[AsyncClient, Path]]:
    db_file = tmp_path / "acl_test.sqlite3"
    storage_dir = tmp_path / "storage"
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", storage_dir.as_posix())
    get_settings.cache_clear()
    await dispose_engine()
    await ensure_local_sqlite_schema(get_settings())

    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac, db_file

    await dispose_engine()
    get_settings.cache_clear()


async def _register(
    client: AsyncClient, email: str, workspace_name: str
) -> tuple[dict[str, str], str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!123",
            "full_name": email.split("@", 1)[0].title(),
            "workspace_name": workspace_name,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return (
        {"Authorization": f"Bearer {data['access_token']}"},
        str(data["default_workspace"]["id"]),
        str(data["user"]["id"]),
    )


async def _upload_pdf(client: AsyncClient, headers: dict[str, str], ws_id: str) -> str:
    resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("bluefin_acquisition_plan.pdf", _bluefin_pdf(), "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["document"]["visibility"] == "private"
    assert body["document"]["owner_user_id"] is not None
    return str(body["document"]["id"])


async def _ask(client: AsyncClient, headers: dict[str, str], ws_id: str, conv_id: str,
               payload: dict[str, object]) -> dict[str, object]:
    resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
        headers=headers,
        json=payload,
    )
    assert resp.status_code == 200, resp.text
    return dict(resp.json()["assistant_message"])


def _assert_no_secret_leak(text: str) -> None:
    low = text.lower()
    for term in SECRET_TERMS:
        assert term not in low, f"Restricted content leaked: {term!r} in {text!r}"


@pytest.mark.asyncio
async def test_private_document_hidden_from_workspace_admin_and_employees(
    acl_client: tuple[AsyncClient, Path],
) -> None:
    client, _ = acl_client

    alice_h, ws_id, alice_id = await _register(client, "alice@acme.test", "Acme Workspace")
    # Bob becomes a workspace administrator (role owner) in Alice's workspace.
    bob_h, _bob_ws, bob_id = await _register(client, "bob@acme.test", "Bob Personal")
    add_member = await client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        headers=alice_h,
        json={"email": "bob@acme.test", "role": "owner"},
    )
    assert add_member.status_code == 201, add_member.text
    assert add_member.json()["user_id"] == bob_id

    doc_id = await _upload_pdf(client, alice_h, ws_id)

    # Alice can read her own document and gets chunk ids.
    alice_detail = await client.get(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=alice_h
    )
    assert alice_detail.status_code == 200
    assert alice_detail.json()["access"]["is_owner"] is True
    assert alice_detail.json()["access"]["can_manage"] is True
    chunk_id = alice_detail.json()["chunks"][0]["id"]

    # Bob (workspace admin) must NOT see Alice's private upload anywhere.
    bob_list = await client.get(f"/api/v1/workspaces/{ws_id}/documents", headers=bob_h)
    assert bob_list.status_code == 200
    assert all(item["id"] != doc_id for item in bob_list.json())

    assert (
        await client.get(f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=bob_h)
    ).status_code == 404
    assert (
        await client.get(
            f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/download", headers=bob_h
        )
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/signed-url", headers=bob_h
        )
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/workspaces/{ws_id}/chunks/{chunk_id}", headers=bob_h)
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/workspaces/{ws_id}/datasets", headers=bob_h)
    ).json() == []
    assert (
        await client.post(
            f"/api/v1/workspaces/{ws_id}/insights/generate",
            headers=bob_h,
            json={"document_ids": [doc_id]},
        )
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/workspaces/{ws_id}/insights/generate", headers=bob_h, json={}
        )
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/workspaces/{ws_id}/insights", headers=bob_h)
    ).json() == []

    # Alice creates a private conversation; Bob must not be able to list or open it.
    alice_conv = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations",
        headers=alice_h,
        json={"title": "Alice Internal Thread", "document_ids": [doc_id]},
    )
    assert alice_conv.status_code == 201
    alice_conv_id = alice_conv.json()["id"]
    alice_ans = await _ask(
        client, alice_h, ws_id, alice_conv_id, {"query": "What is the Project Bluefin budget?"}
    )
    assert "9.7" in str(alice_ans["content"])
    assert len(alice_ans["citations"]) >= 1

    bob_convs = await client.get(f"/api/v1/workspaces/{ws_id}/conversations", headers=bob_h)
    assert all(c["id"] != alice_conv_id for c in bob_convs.json())
    assert (
        await client.get(
            f"/api/v1/workspaces/{ws_id}/conversations/{alice_conv_id}", headers=bob_h
        )
    ).status_code == 404

    # Bob asks a question whose answer exists only in Alice's private document, both with
    # explicit scope and workspace-wide scope -> neutral no-verifiable-information response.
    bob_conv = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations",
        headers=bob_h,
        json={"title": "Bob Question"},
    )
    assert bob_conv.status_code == 201
    bob_conv_id = bob_conv.json()["id"]
    for payload in (
        {"query": "What is the Project Bluefin budget?"},
        {"query": "What is the Project Bluefin budget?", "document_ids": [doc_id]},
    ):
        answer = await _ask(client, bob_h, ws_id, bob_conv_id, payload)
        content = str(answer["content"])
        assert answer["citations"] == []
        _assert_no_secret_leak(content)
        low = content.lower()
        assert "couldn't verify" in low or "err_evidence_insufficient" in low

    assert alice_id != bob_id


@pytest.mark.asyncio
async def test_explicit_share_revoke_group_publish_and_audit(
    acl_client: tuple[AsyncClient, Path],
) -> None:
    client, _ = acl_client

    alice_h, ws_id, _alice_id = await _register(client, "alice2@acme.test", "Acme Two")
    carol_h, _carol_ws, carol_id = await _register(client, "carol@acme.test", "Carol Personal")
    add_carol = await client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        headers=alice_h,
        json={"email": "carol@acme.test", "role": "editor"},
    )
    assert add_carol.status_code == 201, add_carol.text

    doc_id = await _upload_pdf(client, alice_h, ws_id)

    # 1. Explicit user share grants Carol access to read, download and cite.
    share_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/shares",
        headers=alice_h,
        json={"user_id": carol_id},
    )
    assert share_resp.status_code == 201, share_resp.text
    share_id = share_resp.json()["id"]
    assert share_resp.json()["grantee_type"] == "user"

    carol_list = await client.get(f"/api/v1/workspaces/{ws_id}/documents", headers=carol_h)
    assert any(d["id"] == doc_id for d in carol_list.json())
    carol_detail = await client.get(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=carol_h
    )
    assert carol_detail.status_code == 200
    assert carol_detail.json()["access"]["can_manage"] is False
    signed_meta = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/signed-url", headers=carol_h
    )
    assert signed_meta.status_code == 200
    signed_dl = await client.get(signed_meta.json()["signed_path"])
    assert signed_dl.status_code == 200

    carol_conv = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations",
        headers=carol_h,
        json={"title": "Carol Shared Q&A", "document_ids": [doc_id]},
    )
    carol_conv_id = carol_conv.json()["id"]
    shared_answer = await _ask(
        client, carol_h, ws_id, carol_conv_id, {"query": "What is the Project Bluefin budget?"}
    )
    assert "9.7" in str(shared_answer["content"])
    assert len(shared_answer["citations"]) >= 1

    # Carol cannot manage shares or change visibility (owner-only).
    assert (
        await client.delete(
            f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/shares/{share_id}", headers=carol_h
        )
    ).status_code == 403

    # 2. Alice creates an export; other members cannot list or download it.
    alice_export = await client.post(
        f"/api/v1/workspaces/{ws_id}/exports",
        headers=alice_h,
        json={"title": "Board Acquisition Pack", "export_format": "md"},
    )
    assert alice_export.status_code == 201
    alice_export_id = alice_export.json()["id"]
    assert (
        await client.get(f"/api/v1/workspaces/{ws_id}/exports", headers=carol_h)
    ).json() == []
    assert (
        await client.get(
            f"/api/v1/workspaces/{ws_id}/exports/{alice_export_id}/download", headers=carol_h
        )
    ).status_code == 404

    # 3. Revoking the share blocks all access again, including history citations.
    revoke = await client.delete(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/shares/{share_id}", headers=alice_h
    )
    assert revoke.status_code == 200
    assert (
        await client.get(f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=carol_h)
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/signed-url", headers=carol_h
        )
    ).status_code == 404
    # A previously issued signed URL must now fail re-authorization too.
    assert (await client.get(signed_meta.json()["signed_path"])).status_code == 403

    history = await client.get(
        f"/api/v1/workspaces/{ws_id}/conversations/{carol_conv_id}", headers=carol_h
    )
    assert history.status_code == 200
    assistant_msgs = [m for m in history.json()["messages"] if m["role"] == "assistant"]
    assert assistant_msgs
    for msg in assistant_msgs:
        assert msg["citations"] == []
        _assert_no_secret_leak(str(msg["content"]))

    revoked_answer = await _ask(
        client, carol_h, ws_id, carol_conv_id, {"query": "What is the Project Bluefin budget?"}
    )
    assert revoked_answer["citations"] == []
    _assert_no_secret_leak(str(revoked_answer["content"]))

    # 4. Group sharing: create group, add Carol, share with group, then remove Carol.
    group_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/groups", headers=alice_h, json={"name": "Finance Review"}
    )
    assert group_resp.status_code == 201, group_resp.text
    group_id = group_resp.json()["id"]
    add_group_member = await client.post(
        f"/api/v1/workspaces/{ws_id}/groups/{group_id}/members",
        headers=alice_h,
        json={"user_id": carol_id},
    )
    assert add_group_member.status_code == 201, add_group_member.text

    group_share = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/shares",
        headers=alice_h,
        json={"group_id": group_id},
    )
    assert group_share.status_code == 201, group_share.text
    assert group_share.json()["grantee_type"] == "group"
    assert (
        await client.get(f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=carol_h)
    ).status_code == 200

    remove_group_member = await client.delete(
        f"/api/v1/workspaces/{ws_id}/groups/{group_id}/members/{carol_id}", headers=alice_h
    )
    assert remove_group_member.status_code == 200
    assert (
        await client.get(f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=carol_h)
    ).status_code == 404

    # 5. Explicit workspace publication makes the document readable; reverting blocks it.
    publish = await client.patch(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/visibility",
        headers=alice_h,
        json={"visibility": "workspace"},
    )
    assert publish.status_code == 200
    assert publish.json()["visibility"] == "workspace"
    assert (
        await client.get(f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=carol_h)
    ).status_code == 200
    unpublish = await client.patch(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/visibility",
        headers=alice_h,
        json={"visibility": "private"},
    )
    assert unpublish.status_code == 200
    assert (
        await client.get(f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=carol_h)
    ).status_code == 404

    # 6. Removing a member withdraws their shares and group memberships immediately.
    direct_share = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/shares",
        headers=alice_h,
        json={"user_id": carol_id},
    )
    assert direct_share.status_code == 201
    remove_member = await client.delete(
        f"/api/v1/workspaces/{ws_id}/members/{carol_id}", headers=alice_h
    )
    assert remove_member.status_code == 200
    assert (
        await client.get(f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=carol_h)
    ).status_code == 403
    re_add = await client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        headers=alice_h,
        json={"email": "carol@acme.test", "role": "editor"},
    )
    assert re_add.status_code == 201
    # Old share was withdrawn when Carol was removed.
    assert (
        await client.get(f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=carol_h)
    ).status_code == 404

    # 7. Audit trail recorded access-control events.
    async with get_session_factory()() as session:
        events = (
            await session.execute(
                select(AuditEvent.event_type).where(
                    AuditEvent.workspace_id == uuid.UUID(ws_id)
                )
            )
        ).scalars().all()
    event_set = set(events)
    for required in (
        "document.shared",
        "document.share_revoked",
        "document.visibility_changed",
        "document.viewed",
        "document.downloaded",
        "workspace.group_created",
        "workspace.group_member_added",
        "workspace.group_member_removed",
        "workspace.member_added",
        "workspace.member_removed",
        "export.created",
    ):
        assert required in event_set, f"Missing audit event {required!r} in {sorted(event_set)}"
