"""Multi-workspace, dynamic role engine, organisation structure and collaboration tests."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import dispose_engine, ensure_local_sqlite_schema, get_session_factory
from app.main import create_app
from app.models.workflow import AuditEvent


@pytest.fixture
async def org_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncClient]:
    db_file = tmp_path / "org_test.sqlite3"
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
    client: AsyncClient,
    email: str,
    workspace_name: str,
    workspace_type: str = "business",
) -> tuple[dict[str, str], str, dict[str, object]]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!123",
            "full_name": email.split("@", 1)[0].title(),
            "workspace_name": workspace_name,
            "workspace_type": workspace_type,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return (
        {"Authorization": f"Bearer {data['access_token']}"},
        str(data["default_workspace"]["id"]),
        data,
    )


async def _add_member(
    client: AsyncClient,
    owner_headers: dict[str, str],
    ws_id: str,
    email: str,
    role: str = "editor",
) -> str:
    resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        headers=owner_headers,
        json={"email": email, "role": role},
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["user_id"])


async def _context(
    client: AsyncClient, headers: dict[str, str], ws_id: str
) -> dict[str, object]:
    resp = await client.get(f"/api/v1/workspaces/{ws_id}/access-context", headers=headers)
    assert resp.status_code == 200, resp.text
    return dict(resp.json())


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
    client: AsyncClient, headers: dict[str, str], ws_id: str, doc_id: str, visibility: str
) -> None:
    resp = await client.patch(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/visibility",
        headers=headers,
        json={"visibility": visibility},
    )
    assert resp.status_code == 200, resp.text


async def _assign_role(
    client: AsyncClient,
    headers: dict[str, str],
    ws_id: str,
    *,
    user_id: str,
    role_id: str,
    department_id: str | None = None,
    team_id: str | None = None,
    job_title_id: str | None = None,
    manager_user_id: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> str:
    resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/role-assignments",
        headers=headers,
        json={
            "user_id": user_id,
            "role_id": role_id,
            "department_id": department_id,
            "team_id": team_id,
            "job_title_id": job_title_id,
            "manager_user_id": manager_user_id,
            "start_date": start_date,
            "end_date": end_date,
        },
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


def _role(context: dict[str, object], name: str) -> dict[str, object]:
    roles = context["roles"]
    assert isinstance(roles, list)
    for role in roles:
        if isinstance(role, dict) and role.get("name") == name:
            return role
    raise AssertionError(f"Role {name} not found")


@pytest.mark.asyncio
async def test_multi_role_workspaces_org_collaboration_and_permissions(
    org_client: AsyncClient,
) -> None:
    client = org_client

    # 1. Three primary workspace types are created and returned distinctly.
    edu_h, edu_ws, edu_data = await _register(
        client, "edu.admin@synaptix.test", "North Valley University", "education"
    )
    biz_h, biz_ws, biz_data = await _register(
        client, "biz.owner@acme.test", "Acme Holdings", "business"
    )
    res_h, res_ws, res_data = await _register(
        client, "res.director@lab.test", "Nova Research Lab", "research"
    )
    assert edu_data["default_workspace"]["workspace_type"] == "education"
    assert biz_data["default_workspace"]["workspace_type"] == "business"
    assert res_data["default_workspace"]["workspace_type"] == "research"

    me = await client.get("/api/v1/auth/me", headers=biz_h)
    assert me.status_code == 200
    workspaces_by_id = {w["id"]: w for w in me.json()["workspaces"]}
    assert workspaces_by_id[biz_ws]["workspace_type"] == "business"
    edu_me = await client.get("/api/v1/auth/me", headers=edu_h)
    res_me = await client.get("/api/v1/auth/me", headers=res_h)
    assert next(
        w for w in edu_me.json()["workspaces"] if w["id"] == edu_ws
    )["workspace_type"] == "education"
    assert next(
        w for w in res_me.json()["workspaces"] if w["id"] == res_ws
    )["workspace_type"] == "research"

    # Predefined role templates differ per workspace type.
    edu_ctx = await _context(client, edu_h, edu_ws)
    biz_ctx = await _context(client, biz_h, biz_ws)
    res_ctx = await _context(client, res_h, res_ws)
    assert edu_ctx["workspace"]["workspace_type"] == "education"  # type: ignore[index]
    assert _role(edu_ctx, "Institution Administrator")["is_system"] is True
    assert _role(biz_ctx, "CEO")["is_system"] is True
    assert _role(res_ctx, "Principal Investigator")["is_system"] is True
    assert "audit.view" in _role(biz_ctx, "Compliance Officer")["permissions"]  # type: ignore[operator]

    # 2. Members join the Business workspace with different legacy roles.
    bob_h, _, _ = await _register(
        client, "bob.dephead@acme.test", "Bob Personal", "research"
    )
    carol_h, _, _ = await _register(
        client, "carol.employee@acme.test", "Carol Personal", "research"
    )
    dave_h, _, _ = await _register(client, "dave.other@acme.test", "Dave Personal", "research")
    bob_id = await _add_member(client, biz_h, biz_ws, "bob.dephead@acme.test", "editor")
    carol_id = await _add_member(client, biz_h, biz_ws, "carol.employee@acme.test", "viewer")
    dave_id = await _add_member(client, biz_h, biz_ws, "dave.other@acme.test", "editor")

    # 3. Organisation configuration: departments, teams/projects, job titles.
    sales = await client.post(
        f"/api/v1/workspaces/{biz_ws}/departments",
        headers=biz_h,
        json={"name": "Sales", "description": "Revenue team"},
    )
    engineering = await client.post(
        f"/api/v1/workspaces/{biz_ws}/departments",
        headers=biz_h,
        json={"name": "Engineering"},
    )
    assert sales.status_code == 201 and engineering.status_code == 201
    sales_id = str(sales.json()["id"])
    eng_id = str(engineering.json()["id"])

    project = await client.post(
        f"/api/v1/workspaces/{biz_ws}/teams",
        headers=biz_h,
        json={"name": "Q1 Expansion", "kind": "project", "department_id": sales_id},
    )
    assert project.status_code == 201, project.text
    project_id = str(project.json()["id"])
    added = await client.post(
        f"/api/v1/workspaces/{biz_ws}/teams/{project_id}/members",
        headers=biz_h,
        json={"user_id": str(carol_id), "role_label": "Contributor"},
    )
    assert added.status_code == 201, added.text

    ceo_title = await client.post(
        f"/api/v1/workspaces/{biz_ws}/job-titles",
        headers=biz_h,
        json={"name": "CEO", "description": "Custom executive title"},
    )
    assert ceo_title.status_code == 201, ceo_title.text
    ceo_title_id = str(ceo_title.json()["id"])

    # 4. Custom role with explicit inheritance: Department Approver inherits Employee.
    employee_role = _role(biz_ctx, "Employee")
    employee_role_id = str(employee_role["id"])
    approver_role = await client.post(
        f"/api/v1/workspaces/{biz_ws}/roles",
        headers=biz_h,
        json={
            "name": "Department Approver",
            "description": "Department-level approval and review role",
            "permissions": ["documents.approve", "tasks.review"],
            "inherits_role_id": employee_role_id,
        },
    )
    assert approver_role.status_code == 201, approver_role.text
    approver_role_id = str(approver_role.json()["id"])
    custom_no_perm = await client.post(
        f"/api/v1/workspaces/{biz_ws}/roles",
        headers=biz_h,
        json={"name": "Guest Coordinator", "permissions": ["reports.view"]},
    )
    assert custom_no_perm.status_code == 201
    custom_no_perm_id = str(custom_no_perm.json()["id"])

    # System roles stay read-only; invalid permissions are refused.
    bad_edit = await client.patch(
        f"/api/v1/workspaces/{biz_ws}/roles/{employee_role_id}",
        headers=biz_h,
        json={"name": "Hacked"},
    )
    assert bad_edit.status_code == 403
    bad_perm = await client.post(
        f"/api/v1/workspaces/{biz_ws}/roles",
        headers=biz_h,
        json={"name": "Bad Role", "permissions": ["superuser.everything"]},
    )
    assert bad_perm.status_code == 400

    # 5. Multiple roles for Bob, with department, project, job title, manager and expiry.
    auditor_role_id = str(_role(biz_ctx, "Auditor")["id"])
    yesterday = (datetime.now(UTC).date() - timedelta(days=1)).isoformat()
    tomorrow = (datetime.now(UTC).date() + timedelta(days=1)).isoformat()
    bob_approver_assignment = await _assign_role(
        client,
        biz_h,
        biz_ws,
        user_id=bob_id,
        role_id=approver_role_id,
        department_id=sales_id,
        team_id=project_id,
        job_title_id=ceo_title_id,
        manager_user_id=str(
            (await client.get("/api/v1/auth/me", headers=biz_h)).json()["user"]["id"]
        ),
    )
    await _assign_role(client, biz_h, biz_ws, user_id=bob_id, role_id=auditor_role_id)
    # Expired temporary assignment for Dave must not grant audit.view.
    await _assign_role(
        client,
        biz_h,
        biz_ws,
        user_id=dave_id,
        role_id=auditor_role_id,
        end_date=yesterday,
    )
    # Active role for Dave in Engineering; no approval permission.
    await _assign_role(
        client,
        biz_h,
        biz_ws,
        user_id=dave_id,
        role_id=employee_role_id,
        department_id=eng_id,
    )
    # Carol is an Employee in Sales with the "CEO" job title: job title alone grants nothing.
    carol_role = await _assign_role(
        client,
        biz_h,
        biz_ws,
        user_id=carol_id,
        role_id=employee_role_id,
        department_id=sales_id,
        team_id=project_id,
        job_title_id=ceo_title_id,
    )

    bob_ctx = await _context(client, bob_h, biz_ws)
    assert len(bob_ctx["my_assigned_roles"]) == 2  # type: ignore[arg-type]
    bob_perms = set(bob_ctx["permissions"])  # type: ignore[arg-type]
    assert {
        "documents.approve",
        "tasks.review",
        "tasks.create",
        "documents.upload",
        "audit.view",
    } <= bob_perms
    assert _role(bob_ctx, "Department Approver")["resolved_permissions"] == sorted(  # type: ignore[arg-type]
        set(_role(biz_ctx, "Employee")["permissions"]) | {"documents.approve", "tasks.review"}  # type: ignore[arg-type]
    )
    bob_assignment = next(
        a for a in bob_ctx["my_assignments"] if a["id"] == bob_approver_assignment  # type: ignore[union-attr]
    )
    assert bob_assignment["department_name"] == "Sales"
    assert bob_assignment["team_name"] == "Q1 Expansion"
    assert bob_assignment["job_title_name"] == "CEO"
    assert bob_assignment["manager_name"] == "Biz.Owner"

    carol_ctx = await _context(client, carol_h, biz_ws)
    carol_perms = set(carol_ctx["permissions"])  # type: ignore[arg-type]
    assert "documents.approve" not in carol_perms
    assert "roles.manage" not in carol_perms
    assert "org.manage" not in carol_perms
    carol_assignment = next(
        a for a in carol_ctx["my_assignments"] if a["id"] == carol_role  # type: ignore[union-attr]
    )
    assert carol_assignment["job_title_name"] == "CEO"

    dave_ctx = await _context(client, dave_h, biz_ws)
    dave_perms = set(dave_ctx["permissions"])  # type: ignore[arg-type]
    assert "audit.view" not in dave_perms  # expired temporary assignment ignored
    dave_roles = [a["role_name"] for a in dave_ctx["my_assignments"]]  # type: ignore[union-attr]
    assert "Auditor" in dave_roles
    expired = next(a for a in dave_ctx["my_assignments"] if a["role_name"] == "Auditor")  # type: ignore[union-attr]
    assert expired["is_active"] is False

    # 6. Backend permission enforcement (not just UI hiding).
    carol_create_dept = await client.post(
        f"/api/v1/workspaces/{biz_ws}/departments",
        headers=carol_h,
        json={"name": "Shadow IT"},
    )
    assert carol_create_dept.status_code == 403
    carol_create_role = await client.post(
        f"/api/v1/workspaces/{biz_ws}/roles",
        headers=carol_h,
        json={"name": "Self Promoted", "permissions": ["roles.manage"]},
    )
    assert carol_create_role.status_code == 403
    dave_assign = await client.post(
        f"/api/v1/workspaces/{biz_ws}/role-assignments",
        headers=dave_h,
        json={"user_id": dave_id, "role_id": custom_no_perm_id},
    )
    assert dave_assign.status_code == 403
    # A user holding "Guest Coordinator" (no roles.manage) still cannot create roles.
    await _assign_role(client, biz_h, biz_ws, user_id=carol_id, role_id=custom_no_perm_id)
    still_denied = await client.post(
        f"/api/v1/workspaces/{biz_ws}/roles",
        headers=carol_h,
        json={"name": "Another Role", "permissions": ["reports.view"]},
    )
    assert still_denied.status_code == 403
    # A non-member cannot even read the role context.
    outsider_ctx = await client.get(
        f"/api/v1/workspaces/{biz_ws}/access-context", headers=res_h
    )
    assert outsider_ctx.status_code == 403

    # 7. Documents remain private unless explicitly shared; titles are not invented by roles.
    private_doc = await _upload_txt(
        client, biz_h, biz_ws, "board_salaries.txt", "Confidential board salary schedule."
    )
    shared_doc = await _upload_txt(
        client, biz_h, biz_ws, "travel_policy.txt",
        "Employees receive 24 days of annual leave. Travel expenses need manager approval.",
    )
    await _publish_document(client, biz_h, biz_ws, shared_doc, "workspace")
    bob_private = await client.get(
        f"/api/v1/workspaces/{biz_ws}/documents/{private_doc}", headers=bob_h
    )
    assert bob_private.status_code == 404
    dave_private = await client.get(
        f"/api/v1/workspaces/{biz_ws}/documents/{private_doc}", headers=dave_h
    )
    assert dave_private.status_code == 404

    # 8. Collaboration handoff: Bob (approver in Sales) creates an approval task for Carol.
    task_resp = await client.post(
        f"/api/v1/workspaces/{biz_ws}/tasks",
        headers=bob_h,
        json={
            "title": "Approve travel summary",
            "description": "Review the leave summary before sharing with the executive team.",
            "task_type": "approval",
            "assignee_user_id": carol_id,
            "department_id": sales_id,
            "team_id": project_id,
            "document_id": shared_doc,
        },
    )
    assert task_resp.status_code == 201, task_resp.text
    task = task_resp.json()
    task_id = str(task["id"])
    assert task["status"] == "open"
    assert task["document_title"] == "travel_policy.txt"

    # Carol sees her assigned task; Dave (Engineering) cannot see or modify Sales tasks.
    carol_tasks = await client.get(f"/api/v1/workspaces/{biz_ws}/tasks", headers=carol_h)
    assert carol_tasks.status_code == 200
    assert any(t["id"] == task_id for t in carol_tasks.json())
    dave_tasks = await client.get(f"/api/v1/workspaces/{biz_ws}/tasks", headers=dave_h)
    assert dave_tasks.status_code == 200
    assert all(t["id"] != task_id for t in dave_tasks.json())
    dave_approve = await client.patch(
        f"/api/v1/workspaces/{biz_ws}/tasks/{task_id}",
        headers=dave_h,
        json={"status": "approved"},
    )
    assert dave_approve.status_code == 404

    # Carol cannot approve her own task without approval permission (backend enforced).
    carol_approve = await client.patch(
        f"/api/v1/workspaces/{biz_ws}/tasks/{task_id}",
        headers=carol_h,
        json={"status": "approved"},
    )
    assert carol_approve.status_code == 403
    carol_start = await client.patch(
        f"/api/v1/workspaces/{biz_ws}/tasks/{task_id}",
        headers=carol_h,
        json={"status": "in_review"},
    )
    assert carol_start.status_code == 200, carol_start.text
    assert carol_start.json()["status"] == "in_review"

    comment = await client.post(
        f"/api/v1/workspaces/{biz_ws}/tasks/{task_id}/comments",
        headers=carol_h,
        json={"body": "Summary checked; ready for approval."},
    )
    assert comment.status_code == 201, comment.text

    approved = await client.patch(
        f"/api/v1/workspaces/{biz_ws}/tasks/{task_id}",
        headers=bob_h,
        json={"status": "approved", "decision_note": "Approved for executive pack."},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["decision_note"] == "Approved for executive pack."

    # Notifications are delivered to the assignee and creator, and can be marked read.
    carol_notes = await client.get(f"/api/v1/workspaces/{biz_ws}/notifications", headers=carol_h)
    assert carol_notes.status_code == 200
    notes_body = carol_notes.json()
    assert notes_body["unread"] >= 1
    assert any("approved" in n["title"].lower() for n in notes_body["notifications"])
    first_note_id = notes_body["notifications"][0]["id"]
    read_resp = await client.post(
        f"/api/v1/workspaces/{biz_ws}/notifications/{first_note_id}/read", headers=carol_h
    )
    assert read_resp.status_code == 200
    read_all = await client.post(
        f"/api/v1/workspaces/{biz_ws}/notifications/read-all", headers=carol_h
    )
    assert read_all.status_code == 200
    carol_notes_after = await client.get(
        f"/api/v1/workspaces/{biz_ws}/notifications", headers=carol_h
    )
    assert carol_notes_after.json()["unread"] == 0
    bob_notes = await client.get(f"/api/v1/workspaces/{biz_ws}/notifications", headers=bob_h)
    assert any("comment" in n["title"].lower() for n in bob_notes.json()["notifications"])
    # Another user cannot mark Carol's notification read.
    carol_note_id = read_resp.json().get("id") or first_note_id
    cross_read = await client.post(
        f"/api/v1/workspaces/{biz_ws}/notifications/{carol_note_id}/read", headers=dave_h
    )
    assert cross_read.status_code == 404

    # Revoking the source document hides its title from task listings for non-owners.
    await _publish_document(client, biz_h, biz_ws, shared_doc, "private")
    carol_tasks_after = await client.get(f"/api/v1/workspaces/{biz_ws}/tasks", headers=carol_h)
    refreshed = next(t for t in carol_tasks_after.json() if t["id"] == task_id)
    assert refreshed["document_title"] is None
    assert refreshed["document_restricted"] is True

    # Role assignment removal and temporary expiry take effect immediately.
    delete_assignment = await client.delete(
        f"/api/v1/workspaces/{biz_ws}/role-assignments/{carol_role}", headers=biz_h
    )
    assert delete_assignment.status_code == 200
    carol_ctx_after = await _context(client, carol_h, biz_ws)
    assert "documents.approve" not in set(carol_ctx_after["permissions"])  # type: ignore[arg-type]
    # Remove Bob's approver role: he can no longer approve another task.
    approver_delete = await client.delete(
        f"/api/v1/workspaces/{biz_ws}/role-assignments/{bob_approver_assignment}", headers=biz_h
    )
    assert approver_delete.status_code == 200
    bob_ctx_after = await _context(client, bob_h, biz_ws)
    assert "documents.approve" not in set(bob_ctx_after["permissions"])  # type: ignore[arg-type]

    # Audit events exist for organisation, role and task actions.
    async with get_session_factory()() as session:
        events = (
            await session.execute(
                select(AuditEvent.event_type).where(AuditEvent.workspace_id == biz_ws)
            )
        ).scalars().all()
    for expected in (
        "org.department_created",
        "org.team_created",
        "org.team_member_added",
        "role.created",
        "role.assignment_changed",
        "role.assignment_removed",
        "task.created",
        "task.status_changed",
    ):
        assert expected in events, f"Missing audit event {expected}"

    # Education and Research workspaces have their own role catalogues and no shared data.
    edu_roles = await client.get(f"/api/v1/workspaces/{edu_ws}/roles", headers=edu_h)
    assert any(r["name"] == "Teacher" for r in edu_roles.json())
    res_roles = await client.get(f"/api/v1/workspaces/{res_ws}/roles", headers=res_h)
    assert any(r["name"] == "PhD Scholar" for r in res_roles.json())
    cross_tenant = await client.get(f"/api/v1/workspaces/{biz_ws}/roles", headers=edu_h)
    assert cross_tenant.status_code == 403
    assert date.fromisoformat(tomorrow) > date.fromisoformat(yesterday)
