"""Business policy lifecycle, permission separation and Business-mode grounding tests."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import dispose_engine, ensure_local_sqlite_schema, get_session_factory
from app.main import create_app
from app.models.workflow import AuditEvent


@pytest.fixture
async def policy_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncClient]:
    db_file = tmp_path / "policy_test.sqlite3"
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


async def _register(
    client: AsyncClient, email: str, workspace_name: str
) -> tuple[dict[str, str], str]:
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
    )


async def _add_member(
    client: AsyncClient, owner_headers: dict[str, str], ws_id: str, email: str, role: str
) -> str:
    resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        headers=owner_headers,
        json={"email": email, "role": role},
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["user_id"])


async def _upload_txt(
    client: AsyncClient, headers: dict[str, str], ws_id: str, name: str, content: str
) -> str:
    resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": (name, content.encode("utf-8"), "text/plain")},
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["document"]["id"])


async def _publish_document(
    client: AsyncClient, headers: dict[str, str], ws_id: str, doc_id: str
) -> None:
    resp = await client.patch(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/visibility",
        headers=headers,
        json={"visibility": "workspace"},
    )
    assert resp.status_code == 200, resp.text


async def _ask(
    client: AsyncClient,
    headers: dict[str, str],
    ws_id: str,
    conv_id: str,
    query: str,
    mode: str = "auto",
) -> dict[str, object]:
    resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
        headers=headers,
        json={"query": query, "mode": mode},
    )
    assert resp.status_code == 200, resp.text
    return dict(resp.json()["assistant_message"])


async def _transition(
    client: AsyncClient,
    headers: dict[str, str],
    ws_id: str,
    policy_id: str,
    action: str,
    note: str | None = None,
) -> object:
    body: dict[str, object] = {"action": action}
    if note is not None:
        body["note"] = note
    return await client.post(
        f"/api/v1/workspaces/{ws_id}/policies/{policy_id}/transition",
        headers=headers,
        json=body,
    )


@pytest.mark.asyncio
async def test_policy_lifecycle_permissions_versions_and_business_mode(
    policy_client: AsyncClient,
) -> None:
    client = policy_client
    today = datetime.now(UTC).date()

    alice_h, ws_id = await _register(client, "alice.policy@acme.test", "Acme Policy Workspace")
    bob_h, _ = await _register(client, "bob.owner@acme.test", "Bob Personal")
    carol_h, _ = await _register(client, "carol.approver@acme.test", "Carol Personal")
    dave_h, _ = await _register(client, "dave.employee@acme.test", "Dave Personal")
    await _add_member(client, alice_h, ws_id, "bob.owner@acme.test", "editor")
    await _add_member(client, alice_h, ws_id, "carol.approver@acme.test", "editor")
    await _add_member(client, alice_h, ws_id, "dave.employee@acme.test", "editor")

    bob_id = str((await client.get("/api/v1/auth/me", headers=bob_h)).json()["user"]["id"])
    carol_id = str((await client.get("/api/v1/auth/me", headers=carol_h)).json()["user"]["id"])

    policy_v1_text = (
        "1. Leave Policy\n\n"
        "Employees receive 24 days of annual leave each calendar year. "
        "Sick leave requires a manager note. Team leads approve leave requests in advance."
    )
    policy_v2_text = (
        "1. Leave Policy\n\n"
        "Employees receive 28 days of annual leave each calendar year. "
        "Sick leave requires a medical certificate. Team leads approve leave requests in advance."
    )
    doc_v1 = await _upload_txt(client, alice_h, ws_id, "leave_policy_v1.txt", policy_v1_text)
    doc_v2 = await _upload_txt(client, alice_h, ws_id, "leave_policy_v2.txt", policy_v2_text)
    await _publish_document(client, alice_h, ws_id, doc_v1)
    await _publish_document(client, alice_h, ws_id, doc_v2)

    # Collections: Bob creates a policy collection.
    collection_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/policy-collections",
        headers=bob_h,
        json={"name": "HR Policies", "description": "Human resources rules"},
    )
    assert collection_resp.status_code == 201, collection_resp.text
    collection_id = str(collection_resp.json()["id"])

    # Bob creates a draft policy: owner Bob, approver Carol.
    create_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/policies",
        headers=bob_h,
        json={
            "title": "Annual Leave Policy",
            "document_id": doc_v1,
            "collection_id": collection_id,
            "description": "Annual and sick leave entitlement",
            "owner_user_id": bob_id,
            "approver_user_id": carol_id,
            "version_label": "1.0",
            "effective_date": today.isoformat(),
            "expiry_date": (today + timedelta(days=365)).isoformat(),
            "change_summary": "Initial published version",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    policy = create_resp.json()
    policy_id = str(policy["id"])
    assert policy["status"] == "draft"
    assert policy["is_effective"] is False
    assert policy["owner_name"] == "Bob.Owner"
    assert policy["approver_name"] == "Carol.Approver"

    # Dave asks in Business mode while the policy is still a draft -> safe abstention.
    dave_conv = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations",
        headers=dave_h,
        json={"title": "Employee policy questions"},
    )
    assert dave_conv.status_code == 201
    dave_conv_id = str(dave_conv.json()["id"])
    question = "How many days of annual leave do employees receive?"
    draft_answer = await _ask(client, dave_h, ws_id, dave_conv_id, question, mode="business")
    assert draft_answer["citations"] == []
    assert "24 days" not in str(draft_answer["content"]).lower()
    assert "err_evidence_insufficient" in str(draft_answer["content"]).lower()

    # Auto mode can still search accessible workspace documents.
    auto_answer = await _ask(client, dave_h, ws_id, dave_conv_id, question, mode="auto")
    assert "24" in str(auto_answer["content"])
    assert len(list(auto_answer["citations"])) >= 1  # type: ignore[arg-type]

    # Permission separation: Dave cannot submit; Bob submits; Bob cannot approve.
    assert (await _transition(client, dave_h, ws_id, policy_id, "submit")).status_code == 403  # type: ignore[union-attr]
    submit = await _transition(client, bob_h, ws_id, policy_id, "submit")
    assert submit.status_code == 200, submit.text  # type: ignore[union-attr]
    assert submit.json()["status"] == "under_review"  # type: ignore[union-attr]
    bob_approve = await _transition(client, bob_h, ws_id, policy_id, "approve")
    assert bob_approve.status_code == 403  # type: ignore[union-attr]
    # Carol (designated approver) approves; only after approval can Bob publish.
    assert (await _transition(client, bob_h, ws_id, policy_id, "publish")).status_code == 400  # type: ignore[union-attr]
    approved = await _transition(client, carol_h, ws_id, policy_id, "approve", note="Looks correct")
    assert approved.status_code == 200, approved.text  # type: ignore[union-attr]
    assert approved.json()["status"] == "approved"  # type: ignore[union-attr]
    assert (await _transition(client, dave_h, ws_id, policy_id, "publish")).status_code == 403  # type: ignore[union-attr]
    published = await _transition(client, bob_h, ws_id, policy_id, "publish")
    assert published.status_code == 200, published.text  # type: ignore[union-attr]
    assert published.json()["status"] == "published"  # type: ignore[union-attr]
    assert published.json()["is_effective"] is True  # type: ignore[union-attr]

    # Business mode now answers strictly from the published effective policy.
    live_answer = await _ask(client, dave_h, ws_id, dave_conv_id, question, mode="business")
    content = str(live_answer["content"])
    assert "24" in content
    assert "28" not in content
    assert len(list(live_answer["citations"])) >= 1  # type: ignore[arg-type]

    # Expired policy must not ground Business-mode answers.
    expired = await client.patch(
        f"/api/v1/workspaces/{ws_id}/policies/{policy_id}",
        headers=bob_h,
        json={
            "effective_date": (today - timedelta(days=10)).isoformat(),
            "expiry_date": (today - timedelta(days=1)).isoformat(),
        },
    )
    assert expired.status_code == 200, expired.text
    assert expired.json()["is_effective"] is False
    expired_answer = await _ask(client, dave_h, ws_id, dave_conv_id, question, mode="business")
    assert expired_answer["citations"] == []
    assert "24" not in str(expired_answer["content"])
    # Restore a current effective window for the next checks.
    restored = await client.patch(
        f"/api/v1/workspaces/{ws_id}/policies/{policy_id}",
        headers=bob_h,
        json={
            "effective_date": today.isoformat(),
            "expiry_date": (today + timedelta(days=365)).isoformat(),
        },
    )
    assert restored.status_code == 200, restored.text

    # Version 2: adding a version sends the policy back to draft until re-approved and
    # published; version history and comparison show the changed entitlement.
    add_version = await client.post(
        f"/api/v1/workspaces/{ws_id}/policies/{policy_id}/versions",
        headers=bob_h,
        json={
            "document_id": doc_v2,
            "version_label": "2.0",
            "change_summary": "Increase annual leave from 24 to 28 days",
        },
    )
    assert add_version.status_code == 201, add_version.text
    assert add_version.json()["version_label"] == "2.0"
    detail = await client.get(
        f"/api/v1/workspaces/{ws_id}/policies/{policy_id}", headers=bob_h
    )
    assert detail.status_code == 200
    detail_body = detail.json()
    assert detail_body["status"] == "draft"
    versions = detail_body["versions"]
    assert len(versions) == 2
    v1 = next(v for v in versions if v["version_label"] == "1.0")
    v2 = next(v for v in versions if v["version_label"] == "2.0")
    assert v1["status"] == "published"
    assert v2["status"] == "draft"

    compare = await client.get(
        f"/api/v1/workspaces/{ws_id}/policies/{policy_id}/versions/compare",
        headers=bob_h,
        params={"from_version_id": v1["id"], "to_version_id": v2["id"]},
    )
    assert compare.status_code == 200, compare.text
    compare_body = compare.json()
    assert compare_body["added_lines"] >= 1
    assert compare_body["removed_lines"] >= 1
    diff_text = "\n".join(line["text"] for line in compare_body["diff"])
    assert "28 days" in diff_text
    assert "24 days" in diff_text
    assert compare_body["from_version"]["document_title"] == "leave_policy_v1.txt"

    # While v2 is still draft, Business mode must not use either version.
    draft_v2_answer = await _ask(client, dave_h, ws_id, dave_conv_id, question, mode="business")
    assert draft_v2_answer["citations"] == []
    assert "28" not in str(draft_v2_answer["content"])

    # Re-approve and publish v2; prior published version becomes superseded.
    assert (await _transition(client, bob_h, ws_id, policy_id, "submit")).status_code == 200  # type: ignore[union-attr]
    assert (await _transition(client, carol_h, ws_id, policy_id, "approve")).status_code == 200  # type: ignore[union-attr]
    published_v2 = await _transition(client, bob_h, ws_id, policy_id, "publish")
    assert published_v2.status_code == 200  # type: ignore[union-attr]
    versions_after = (
        await client.get(
            f"/api/v1/workspaces/{ws_id}/policies/{policy_id}/versions", headers=bob_h
        )
    ).json()
    status_by_label = {v["version_label"]: v["status"] for v in versions_after}
    assert status_by_label == {"1.0": "superseded", "2.0": "published"}
    v2_answer = await _ask(client, dave_h, ws_id, dave_conv_id, question, mode="business")
    assert "28" in str(v2_answer["content"])
    assert "24" not in str(v2_answer["content"])
    assert len(list(v2_answer["citations"])) >= 1  # type: ignore[arg-type]

    # Withdrawal removes the policy from Business-mode grounding.
    withdrawn = await _transition(client, bob_h, ws_id, policy_id, "withdraw", note="Replaced")
    assert withdrawn.status_code == 200  # type: ignore[union-attr]
    assert withdrawn.json()["status"] == "withdrawn"  # type: ignore[union-attr]
    after_withdraw = await _ask(client, dave_h, ws_id, dave_conv_id, question, mode="business")
    assert after_withdraw["citations"] == []
    assert "28" not in str(after_withdraw["content"])

    # A policy built on Bob's private document is hidden from Dave everywhere.
    secret_doc = await _upload_txt(
        client,
        bob_h,
        ws_id,
        "executive_bonus_private.txt",
        "Executive Bonus Policy\n\nBonus pool equals 777 gold coins for selected staff.",
    )
    secret_policy_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/policies",
        headers=bob_h,
        json={
            "title": "Executive Bonus Policy",
            "document_id": secret_doc,
            "owner_user_id": bob_id,
            "approver_user_id": bob_id,
            "version_label": "1.0",
        },
    )
    assert secret_policy_resp.status_code == 201, secret_policy_resp.text
    secret_policy_id = str(secret_policy_resp.json()["id"])
    for action in ("submit", "approve", "publish"):
        resp = await _transition(client, bob_h, ws_id, secret_policy_id, action)
        assert resp.status_code == 200, resp.text  # type: ignore[union-attr]
    dave_policies = await client.get(f"/api/v1/workspaces/{ws_id}/policies", headers=dave_h)
    assert all(p["id"] != secret_policy_id for p in dave_policies.json())
    assert (
        await client.get(
            f"/api/v1/workspaces/{ws_id}/policies/{secret_policy_id}", headers=dave_h
        )
    ).status_code == 404
    secret_question = "What is the executive bonus pool?"
    secret_answer = await _ask(
        client, dave_h, ws_id, dave_conv_id, secret_question, mode="business"
    )
    assert secret_answer["citations"] == []
    assert "777" not in str(secret_answer["content"])
    assert "gold coins" not in str(secret_answer["content"]).lower()

    # Summary + audit trail.
    summary = await client.get(f"/api/v1/workspaces/{ws_id}/policies/summary", headers=bob_h)
    assert summary.status_code == 200, summary.text
    summary_body = summary.json()
    assert summary_body["total"] >= 2
    assert summary_body["collections"] >= 1
    async with get_session_factory()() as session:
        events = (
            await session.execute(
                select(AuditEvent.event_type).where(AuditEvent.workspace_id == uuid.UUID(ws_id))
            )
        ).scalars().all()
    event_set = set(events)
    for required in (
        "policy.collection_created",
        "policy.created",
        "policy.updated",
        "policy.submitted",
        "policy.approved",
        "policy.published",
        "policy.version_added",
        "policy.withdrawn",
    ):
        assert required in event_set, f"Missing audit event {required!r} in {sorted(event_set)}"
