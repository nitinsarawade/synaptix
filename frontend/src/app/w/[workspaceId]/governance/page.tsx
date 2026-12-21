"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  Building2,
  Check,
  Plus,
  Save,
  ShieldCheck,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import {
  type AccessContext,
  type TeamItem,
  apiRequest,
} from "@/lib/api";

const TEAM_KINDS = [
  { value: "team", label: "Team" },
  { value: "project", label: "Project" },
  { value: "lab", label: "Lab" },
  { value: "department", label: "Department unit" },
];

function TeamCard({
  workspaceId,
  team,
  context,
  canManageOrg,
  onChanged,
}: {
  workspaceId: string;
  team: TeamItem;
  context: AccessContext;
  canManageOrg: boolean;
  onChanged: () => Promise<void>;
}) {
  const [userId, setUserId] = useState("");
  const [roleLabel, setRoleLabel] = useState("");
  const [busy, setBusy] = useState(false);

  const addMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!userId) return;
    setBusy(true);
    try {
      await apiRequest(`/api/v1/workspaces/${workspaceId}/teams/${team.id}/members`, {
        method: "POST",
        body: JSON.stringify({ user_id: userId, role_label: roleLabel.trim() || null }),
      });
      setUserId("");
      setRoleLabel("");
      await onChanged();
    } finally {
      setBusy(false);
    }
  };

  const removeMember = async (memberId: string) => {
    setBusy(true);
    try {
      await apiRequest(`/api/v1/workspaces/${workspaceId}/teams/${team.id}/members/${memberId}`, {
        method: "DELETE",
      });
      await onChanged();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-xl border border-border-subtle bg-canvas/50 p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-ink">
            {team.name}{" "}
            <span className="rounded-full border border-border-subtle bg-surface px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-ink-muted">
              {team.kind}
            </span>
          </p>
          <p className="text-xs text-ink-muted">
            {team.department_name ? `Department: ${team.department_name}` : "No department"}
            {team.description ? ` · ${team.description}` : ""}
          </p>
        </div>
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {(team.members ?? []).length === 0 ? (
          <span className="text-[11px] text-ink-muted">No members yet.</span>
        ) : (
          (team.members ?? []).map((member) => (
            <span
              key={member.user_id}
              className="inline-flex items-center gap-1 rounded-full border border-border-subtle bg-surface px-2 py-0.5 text-[11px] text-ink-secondary"
            >
              {member.full_name}
              {member.role_label ? ` (${member.role_label})` : ""}
              {canManageOrg && (
                <button
                  type="button"
                  aria-label={`Remove ${member.full_name} from ${team.name}`}
                  disabled={busy}
                  onClick={() => void removeMember(member.user_id)}
                  className="text-ink-muted hover:text-red-600"
                >
                  ×
                </button>
              )}
            </span>
          ))
        )}
      </div>
      {canManageOrg && (
        <form onSubmit={(e) => void addMember(e)} className="mt-2 flex flex-wrap gap-2">
          <select
            aria-label={`Member to add to ${team.name}`}
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
            className="rounded-[10px] border border-border-subtle bg-surface px-2.5 py-1.5 text-xs text-ink"
          >
            <option value="">Add member...</option>
            {context.members.map((member) => (
              <option key={member.user_id} value={member.user_id}>
                {member.full_name} ({member.email})
              </option>
            ))}
          </select>
          <input
            type="text"
            aria-label={`Role label in ${team.name}`}
            placeholder="Role in team (optional)"
            value={roleLabel}
            onChange={(e) => setRoleLabel(e.target.value)}
            className="w-40 rounded-[10px] border border-border-subtle bg-surface px-2.5 py-1.5 text-xs text-ink"
          />
          <button
            type="submit"
            disabled={busy || !userId}
            className="inline-flex items-center gap-1 rounded-[10px] border border-border-strong bg-surface px-2.5 py-1.5 text-xs font-semibold text-ink hover:bg-surface-elevated disabled:opacity-50"
          >
            <UserPlus className="h-3.5 w-3.5" />
            <span>Add</span>
          </button>
        </form>
      )}
    </div>
  );
}

export default function GovernancePage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;

  const [context, setContext] = useState<AccessContext | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [deptName, setDeptName] = useState("");
  const [deptDesc, setDeptDesc] = useState("");
  const [teamName, setTeamName] = useState("");
  const [teamKind, setTeamKind] = useState("team");
  const [teamDeptId, setTeamDeptId] = useState("");
  const [teamDesc, setTeamDesc] = useState("");
  const [titleName, setTitleName] = useState("");

  const [editingRoleId, setEditingRoleId] = useState<string | null>(null);
  const [roleName, setRoleName] = useState("");
  const [roleDesc, setRoleDesc] = useState("");
  const [roleInherits, setRoleInherits] = useState("");
  const [rolePerms, setRolePerms] = useState<string[]>([]);

  const [assignUserId, setAssignUserId] = useState("");
  const [assignRoleId, setAssignRoleId] = useState("");
  const [assignDeptId, setAssignDeptId] = useState("");
  const [assignTeamId, setAssignTeamId] = useState("");
  const [assignTitleId, setAssignTitleId] = useState("");
  const [assignManagerId, setAssignManagerId] = useState("");
  const [assignStart, setAssignStart] = useState("");
  const [assignEnd, setAssignEnd] = useState("");

  const refresh = useCallback(async () => {
    try {
      const res = await apiRequest<AccessContext>(
        `/api/v1/workspaces/${workspaceId}/access-context`,
      );
      setContext(res);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load roles and organisation.");
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const canOrg = context?.permissions.includes("org.manage") ?? false;
  const canRoles = context?.permissions.includes("roles.manage") ?? false;

  const run = async (key: string, fn: () => Promise<void>, successNotice: string) => {
    setBusy(key);
    setError(null);
    setNotice(null);
    try {
      await fn();
      await refresh();
      setNotice(successNotice);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setBusy(null);
    }
  };

  const addDepartment = (e: React.FormEvent) => {
    e.preventDefault();
    if (deptName.trim().length < 2) return;
    void run(
      "dept",
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/departments`, {
          method: "POST",
          body: JSON.stringify({
            name: deptName.trim(),
            description: deptDesc.trim() || null,
          }),
        });
        setDeptName("");
        setDeptDesc("");
      },
      "Department added.",
    );
  };

  const deleteDepartment = (id: string) => {
    void run(
      `dept-${id}`,
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/departments/${id}`, {
          method: "DELETE",
        });
      },
      "Department deleted.",
    );
  };

  const addTeam = (e: React.FormEvent) => {
    e.preventDefault();
    if (teamName.trim().length < 2) return;
    void run(
      "team",
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/teams`, {
          method: "POST",
          body: JSON.stringify({
            name: teamName.trim(),
            kind: teamKind,
            department_id: teamDeptId || null,
            description: teamDesc.trim() || null,
          }),
        });
        setTeamName("");
        setTeamDesc("");
      },
      "Team / project created.",
    );
  };

  const deleteTeam = (id: string) => {
    void run(
      `team-${id}`,
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/teams/${id}`, {
          method: "DELETE",
        });
      },
      "Team / project deleted.",
    );
  };

  const addJobTitle = (e: React.FormEvent) => {
    e.preventDefault();
    if (titleName.trim().length < 2) return;
    void run(
      "title",
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/job-titles`, {
          method: "POST",
          body: JSON.stringify({ name: titleName.trim() }),
        });
        setTitleName("");
      },
      "Job title added.",
    );
  };

  const deleteJobTitle = (id: string) => {
    void run(
      `title-${id}`,
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/job-titles/${id}`, {
          method: "DELETE",
        });
      },
      "Job title deleted.",
    );
  };

  const startEditRole = (roleId: string) => {
    const role = context?.roles.find((item) => item.id === roleId);
    if (!role) return;
    setEditingRoleId(role.id);
    setRoleName(role.name);
    setRoleDesc(role.description ?? "");
    setRoleInherits(role.inherits_role_id ?? "");
    setRolePerms(role.permissions);
  };

  const resetRoleForm = () => {
    setEditingRoleId(null);
    setRoleName("");
    setRoleDesc("");
    setRoleInherits("");
    setRolePerms([]);
  };

  const togglePermission = (key: string) => {
    setRolePerms((prev) =>
      prev.includes(key) ? prev.filter((item) => item !== key) : [...prev, key],
    );
  };

  const saveRole = (e: React.FormEvent) => {
    e.preventDefault();
    if (roleName.trim().length < 2) return;
    const payload = {
      name: roleName.trim(),
      description: roleDesc.trim() || null,
      permissions: rolePerms,
      inherits_role_id: roleInherits || null,
    };
    void run(
      "role",
      async () => {
        if (editingRoleId) {
          await apiRequest(`/api/v1/workspaces/${workspaceId}/roles/${editingRoleId}`, {
            method: "PATCH",
            body: JSON.stringify(payload),
          });
        } else {
          await apiRequest(`/api/v1/workspaces/${workspaceId}/roles`, {
            method: "POST",
            body: JSON.stringify(payload),
          });
        }
        resetRoleForm();
      },
      editingRoleId ? "Custom role updated." : "Custom role created.",
    );
  };

  const deleteRole = (id: string) => {
    void run(
      `role-${id}`,
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/roles/${id}`, {
          method: "DELETE",
        });
      },
      "Custom role deleted.",
    );
  };

  const assignRole = (e: React.FormEvent) => {
    e.preventDefault();
    if (!assignUserId || !assignRoleId) return;
    void run(
      "assign",
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/role-assignments`, {
          method: "POST",
          body: JSON.stringify({
            user_id: assignUserId,
            role_id: assignRoleId,
            department_id: assignDeptId || null,
            team_id: assignTeamId || null,
            job_title_id: assignTitleId || null,
            manager_user_id: assignManagerId || null,
            start_date: assignStart || null,
            end_date: assignEnd || null,
          }),
        });
        setAssignRoleId("");
        setAssignDeptId("");
        setAssignTeamId("");
        setAssignTitleId("");
        setAssignManagerId("");
        setAssignStart("");
        setAssignEnd("");
      },
      "Role assigned. The member receives its permissions immediately.",
    );
  };

  const removeAssignment = (id: string) => {
    void run(
      `assign-${id}`,
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/role-assignments/${id}`, {
          method: "DELETE",
        });
      },
      "Role assignment removed. Permissions were revoked immediately.",
    );
  };

  const groupedPermissions = (context?.permission_catalogue ?? []).reduce<
    Record<string, { key: string; label: string; description: string }[]>
  >((acc, item) => {
    acc[item.group] = acc[item.group] ?? [];
    acc[item.group].push({ key: item.key, label: item.label, description: item.description });
    return acc;
  }, {});

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="Roles & Organisation"
      subtitle="Departments, teams, job titles, custom roles, permissions and reporting lines"
    >
      {error && (
        <div className="mb-4">
          <AlertBanner tone="error" message={error} />
        </div>
      )}
      {notice && (
        <div className="mb-4">
          <AlertBanner tone="success" message={notice} />
        </div>
      )}

      {loading ? (
        <p className="text-xs text-ink-muted">Loading organisation structure...</p>
      ) : !context ? (
        <p className="text-xs text-ink-muted">Organisation data is not available.</p>
      ) : (
        <div className="space-y-6">
          <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base font-semibold text-ink">{context.workspace.name}</h2>
                  <span className="rounded-full border border-border-subtle bg-canvas px-2.5 py-0.5 text-[11px] font-semibold capitalize text-accent">
                    {context.workspace.workspace_type} workspace
                  </span>
                </div>
                <p className="mt-1 text-xs text-ink-muted">
                  Your roles:{" "}
                  {context.my_assigned_roles.length > 0
                    ? context.my_assigned_roles.map((role) => role.name).join(", ")
                    : "Default membership only"}
                  {" · "}
                  {context.permissions.length} effective permissions
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Link
                  href={`/w/${workspaceId}/collaboration`}
                  className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-3 py-2 text-xs font-semibold text-ink hover:bg-surface-elevated"
                >
                  <Users className="h-3.5 w-3.5" />
                  <span>Open collaboration</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>
            {!canRoles && !canOrg && (
              <p className="mt-3 rounded-xl bg-canvas/70 px-3 py-2 text-xs text-ink-secondary">
                You can view the organisation directory and roles. Editing requires the{" "}
                <span className="font-semibold">roles.manage</span> or{" "}
                <span className="font-semibold">org.manage</span> permission.
              </p>
            )}
            <div className="mt-3">
              <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                Your effective permissions
              </p>
              <div className="flex flex-wrap gap-1.5">
                {context.permissions.map((permission) => (
                  <span
                    key={permission}
                    className="inline-flex items-center gap-1 rounded-full border border-border-subtle bg-canvas px-2.5 py-0.5 text-[11px] font-medium text-ink-secondary"
                  >
                    <Check className="h-3 w-3 text-accent" />
                    {permission}
                  </span>
                ))}
              </div>
            </div>
          </section>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
              <div className="mb-3 flex items-center gap-2">
                <Building2 className="h-4 w-4 text-accent" />
                <h2 className="text-sm font-semibold text-ink">Departments</h2>
              </div>
              <ul className="mb-3 space-y-2">
                {context.departments.length === 0 ? (
                  <li className="text-xs text-ink-muted">
                    No departments configured yet. Organisations can define any structure.
                  </li>
                ) : (
                  context.departments.map((dept) => (
                    <li
                      key={dept.id}
                      className="flex items-start justify-between gap-2 rounded-xl bg-canvas/70 px-3 py-2 text-xs"
                    >
                      <div>
                        <p className="font-semibold text-ink">{dept.name}</p>
                        {dept.description && <p className="text-ink-muted">{dept.description}</p>}
                        {dept.parent_department_name && (
                          <p className="text-[11px] text-ink-muted">
                            Under {dept.parent_department_name}
                          </p>
                        )}
                      </div>
                      {canOrg && (
                        <button
                          type="button"
                          aria-label={`Delete department ${dept.name}`}
                          disabled={busy === `dept-${dept.id}`}
                          onClick={() => deleteDepartment(dept.id)}
                          className="rounded-lg p-1 text-ink-muted hover:bg-surface-elevated hover:text-red-600 disabled:opacity-50"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </li>
                  ))
                )}
              </ul>
              {canOrg && (
                <form onSubmit={addDepartment} className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    aria-label="Department name"
                    placeholder="e.g. HR, Finance, Sales"
                    value={deptName}
                    onChange={(e) => setDeptName(e.target.value)}
                    className="min-w-[160px] flex-1 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs text-ink"
                  />
                  <input
                    type="text"
                    aria-label="Department description"
                    placeholder="Description (optional)"
                    value={deptDesc}
                    onChange={(e) => setDeptDesc(e.target.value)}
                    className="min-w-[160px] flex-1 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs text-ink"
                  />
                  <button
                    type="submit"
                    disabled={busy === "dept" || deptName.trim().length < 2}
                    className="inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-3 py-2 text-xs font-semibold text-accent-ink hover:opacity-95 disabled:opacity-50"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    <span>Add department</span>
                  </button>
                </form>
              )}
            </section>

            <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
              <div className="mb-3 flex items-center gap-2">
                <Building2 className="h-4 w-4 text-accent" />
                <h2 className="text-sm font-semibold text-ink">Job titles</h2>
              </div>
              <p className="mb-2 text-xs text-ink-muted">
                Job titles are labels for reporting and context. They never grant permissions;
                assigned roles do.
              </p>
              <div className="mb-3 flex flex-wrap gap-1.5">
                {context.job_titles.length === 0 ? (
                  <span className="text-xs text-ink-muted">No job titles configured yet.</span>
                ) : (
                  context.job_titles.map((title) => (
                    <span
                      key={title.id}
                      className="inline-flex items-center gap-1 rounded-full border border-border-subtle bg-canvas px-2.5 py-0.5 text-[11px] text-ink-secondary"
                    >
                      {title.name}
                      {canOrg && (
                        <button
                          type="button"
                          aria-label={`Delete job title ${title.name}`}
                          disabled={busy === `title-${title.id}`}
                          onClick={() => deleteJobTitle(title.id)}
                          className="text-ink-muted hover:text-red-600"
                        >
                          ×
                        </button>
                      )}
                    </span>
                  ))
                )}
              </div>
              {canOrg && (
                <form onSubmit={addJobTitle} className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    aria-label="New job title"
                    placeholder="e.g. CEO, Principal, PhD Scholar"
                    value={titleName}
                    onChange={(e) => setTitleName(e.target.value)}
                    className="min-w-[180px] flex-1 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs text-ink"
                  />
                  <button
                    type="submit"
                    disabled={busy === "title" || titleName.trim().length < 2}
                    className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-3 py-2 text-xs font-semibold text-ink hover:bg-surface-elevated disabled:opacity-50"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    <span>Add title</span>
                  </button>
                </form>
              )}
            </section>
          </div>

          <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
            <div className="mb-3 flex items-center gap-2">
              <Users className="h-4 w-4 text-accent" />
              <h2 className="text-sm font-semibold text-ink">Teams, projects and labs</h2>
            </div>
            {canOrg && (
              <form onSubmit={addTeam} className="mb-4 flex flex-wrap gap-2">
                <input
                  type="text"
                  aria-label="Team or project name"
                  placeholder="Name"
                  value={teamName}
                  onChange={(e) => setTeamName(e.target.value)}
                  className="min-w-[160px] flex-1 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs text-ink"
                />
                <select
                  aria-label="Team kind"
                  value={teamKind}
                  onChange={(e) => setTeamKind(e.target.value)}
                  className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-2 text-xs text-ink"
                >
                  {TEAM_KINDS.map((kind) => (
                    <option key={kind.value} value={kind.value}>
                      {kind.label}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Team department"
                  value={teamDeptId}
                  onChange={(e) => setTeamDeptId(e.target.value)}
                  className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-2 text-xs text-ink"
                >
                  <option value="">No department</option>
                  {context.departments.map((dept) => (
                    <option key={dept.id} value={dept.id}>
                      {dept.name}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  aria-label="Team description"
                  placeholder="Description (optional)"
                  value={teamDesc}
                  onChange={(e) => setTeamDesc(e.target.value)}
                  className="min-w-[140px] flex-1 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs text-ink"
                />
                <button
                  type="submit"
                  disabled={busy === "team" || teamName.trim().length < 2}
                  className="inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-3 py-2 text-xs font-semibold text-accent-ink hover:opacity-95 disabled:opacity-50"
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>Create</span>
                </button>
              </form>
            )}
            {context.teams.length === 0 ? (
              <p className="text-xs text-ink-muted">
                No teams or projects configured yet. Create one to coordinate work and scope
                role assignments.
              </p>
            ) : (
              <div className="grid gap-3 lg:grid-cols-2">
                {context.teams.map((team) => (
                  <div key={team.id}>
                    <TeamCard
                      workspaceId={workspaceId}
                      team={team}
                      context={context}
                      canManageOrg={canOrg}
                      onChanged={refresh}
                    />
                    {canOrg && (
                      <button
                        type="button"
                        disabled={busy === `team-${team.id}`}
                        onClick={() => deleteTeam(team.id)}
                        className="mt-1 inline-flex items-center gap-1 text-[11px] font-medium text-ink-muted hover:text-red-600 disabled:opacity-50"
                      >
                        <Trash2 className="h-3 w-3" />
                        <span>Delete {team.name}</span>
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
            <div className="mb-3 flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-accent" />
              <h2 className="text-sm font-semibold text-ink">Roles and permissions</h2>
            </div>
            <p className="mb-3 text-xs text-ink-muted">
              Predefined {context.workspace.workspace_type} roles are read-only examples. Create
              custom roles with any permission subset and optional explicit inheritance from one
              other. Inheritance is only active when you configure it here.
            </p>
            <div className="mb-4 grid gap-2 md:grid-cols-2">
              {context.roles.map((role) => (
                <div
                  key={role.id}
                  className="rounded-xl border border-border-subtle bg-canvas/50 p-3 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold text-ink">
                        {role.name}{" "}
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                            role.is_system
                              ? "border-border-subtle bg-surface text-ink-muted"
                              : "border-accent/40 bg-accent/10 text-accent"
                          }`}
                        >
                          {role.is_system ? "Predefined" : "Custom"}
                        </span>
                      </p>
                      {role.description && (
                        <p className="mt-0.5 text-ink-muted">{role.description}</p>
                      )}
                      {role.inherits_role_name && (
                        <p className="mt-0.5 text-[11px] text-ink-muted">
                          Inherits: {role.inherits_role_name}
                        </p>
                      )}
                    </div>
                    {canRoles && !role.is_system && (
                      <div className="flex shrink-0 gap-1">
                        <button
                          type="button"
                          onClick={() => startEditRole(role.id)}
                          className="rounded-lg border border-border-subtle bg-surface px-2 py-1 text-[11px] font-semibold text-ink-secondary hover:border-border-strong"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          aria-label={`Delete role ${role.name}`}
                          disabled={busy === `role-${role.id}`}
                          onClick={() => deleteRole(role.id)}
                          className="rounded-lg p-1 text-ink-muted hover:bg-surface-elevated hover:text-red-600"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    )}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {(role.resolved_permissions ?? role.permissions).map((permission) => (
                      <span
                        key={permission}
                        className="rounded-md bg-surface px-1.5 py-0.5 font-mono text-[10px] text-ink-secondary"
                      >
                        {permission}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>

            {canRoles && (
              <form
                onSubmit={saveRole}
                className="rounded-xl border border-border-subtle bg-canvas/50 p-4"
              >
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold text-ink">
                    {editingRoleId ? "Edit custom role" : "Create custom role"}
                  </h3>
                  {editingRoleId && (
                    <button
                      type="button"
                      onClick={resetRoleForm}
                      className="text-[11px] font-semibold text-ink-muted hover:text-ink"
                    >
                      Cancel edit
                    </button>
                  )}
                </div>
                <div className="grid gap-2 sm:grid-cols-3">
                  <input
                    type="text"
                    aria-label="Role name"
                    placeholder="Role name"
                    value={roleName}
                    onChange={(e) => setRoleName(e.target.value)}
                    className="rounded-[10px] border border-border-subtle bg-surface px-3 py-2 text-xs text-ink"
                  />
                  <input
                    type="text"
                    aria-label="Role description"
                    placeholder="Description (optional)"
                    value={roleDesc}
                    onChange={(e) => setRoleDesc(e.target.value)}
                    className="rounded-[10px] border border-border-subtle bg-surface px-3 py-2 text-xs text-ink"
                  />
                  <select
                    aria-label="Inherit permissions from"
                    value={roleInherits}
                    onChange={(e) => setRoleInherits(e.target.value)}
                    className="rounded-[10px] border border-border-subtle bg-surface px-3 py-2 text-xs text-ink"
                  >
                    <option value="">No inheritance</option>
                    {context.roles
                      .filter((role) => role.id !== editingRoleId)
                      .map((role) => (
                        <option key={role.id} value={role.id}>
                          Inherit from: {role.name}
                        </option>
                      ))}
                  </select>
                </div>
                <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {Object.entries(groupedPermissions).map(([group, permissions]) => (
                    <fieldset key={group} className="rounded-xl border border-border-subtle bg-surface p-3">
                      <legend className="px-1 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                        {group}
                      </legend>
                      <div className="space-y-1.5">
                        {permissions.map((permission) => (
                          <label
                            key={permission.key}
                            className="flex cursor-pointer items-start gap-2 text-xs text-ink-secondary"
                            title={permission.description}
                          >
                            <input
                              type="checkbox"
                              checked={rolePerms.includes(permission.key)}
                              onChange={() => togglePermission(permission.key)}
                              className="mt-0.5 rounded border-border-strong accent-accent"
                            />
                            <span>
                              {permission.label}{" "}
                              <span className="font-mono text-[10px] text-ink-muted">
                                {permission.key}
                              </span>
                            </span>
                          </label>
                        ))}
                      </div>
                    </fieldset>
                  ))}
                </div>
                <button
                  type="submit"
                  disabled={busy === "role" || roleName.trim().length < 2}
                  className="mt-3 inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-3 py-2 text-xs font-semibold text-accent-ink hover:opacity-95 disabled:opacity-50"
                >
                  <Save className="h-3.5 w-3.5" />
                  <span>{editingRoleId ? "Save role changes" : "Create custom role"}</span>
                </button>
              </form>
            )}
          </section>

          <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
            <div className="mb-3 flex items-center gap-2">
              <UserPlus className="h-4 w-4 text-accent" />
              <h2 className="text-sm font-semibold text-ink">People and role assignments</h2>
            </div>
            <p className="mb-3 text-xs text-ink-muted">
              A member can hold several roles across different departments, teams and projects. Set
              optional start and end dates for temporary assignments, and a reporting manager for
              each assignment. Document privacy remains unchanged: roles never reveal private files.
            </p>

            {canRoles && (
              <form
                onSubmit={assignRole}
                className="mb-5 rounded-xl border border-border-subtle bg-canvas/50 p-4"
              >
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
                  <select
                    aria-label="Member"
                    value={assignUserId}
                    onChange={(e) => setAssignUserId(e.target.value)}
                    className="rounded-[10px] border border-border-subtle bg-surface px-2.5 py-2 text-xs text-ink"
                  >
                    <option value="">Select member...</option>
                    {context.members.map((member) => (
                      <option key={member.user_id} value={member.user_id}>
                        {member.full_name} ({member.email})
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Role to assign"
                    value={assignRoleId}
                    onChange={(e) => setAssignRoleId(e.target.value)}
                    className="rounded-[10px] border border-border-subtle bg-surface px-2.5 py-2 text-xs text-ink"
                  >
                    <option value="">Select role...</option>
                    {context.roles.map((role) => (
                      <option key={role.id} value={role.id}>
                        {role.name}
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Assignment department"
                    value={assignDeptId}
                    onChange={(e) => setAssignDeptId(e.target.value)}
                    className="rounded-[10px] border border-border-subtle bg-surface px-2.5 py-2 text-xs text-ink"
                  >
                    <option value="">No department</option>
                    {context.departments.map((dept) => (
                      <option key={dept.id} value={dept.id}>
                        {dept.name}
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Assignment team or project"
                    value={assignTeamId}
                    onChange={(e) => setAssignTeamId(e.target.value)}
                    className="rounded-[10px] border border-border-subtle bg-surface px-2.5 py-2 text-xs text-ink"
                  >
                    <option value="">No team/project</option>
                    {context.teams.map((team) => (
                      <option key={team.id} value={team.id}>
                        {team.name} ({team.kind})
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Assignment job title"
                    value={assignTitleId}
                    onChange={(e) => setAssignTitleId(e.target.value)}
                    className="rounded-[10px] border border-border-subtle bg-surface px-2.5 py-2 text-xs text-ink"
                  >
                    <option value="">No job title</option>
                    {context.job_titles.map((title) => (
                      <option key={title.id} value={title.id}>
                        {title.name}
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Reporting manager"
                    value={assignManagerId}
                    onChange={(e) => setAssignManagerId(e.target.value)}
                    className="rounded-[10px] border border-border-subtle bg-surface px-2.5 py-2 text-xs text-ink"
                  >
                    <option value="">No reporting manager</option>
                    {context.members.map((member) => (
                      <option key={member.user_id} value={member.user_id}>
                        {member.full_name}
                      </option>
                    ))}
                  </select>
                  <label className="text-[11px] text-ink-muted">
                    Start date (temporary)
                    <input
                      type="date"
                      value={assignStart}
                      onChange={(e) => setAssignStart(e.target.value)}
                      className="mt-0.5 w-full rounded-[10px] border border-border-subtle bg-surface px-2.5 py-1.5 text-xs text-ink"
                    />
                  </label>
                  <label className="text-[11px] text-ink-muted">
                    End date (optional)
                    <input
                      type="date"
                      value={assignEnd}
                      onChange={(e) => setAssignEnd(e.target.value)}
                      className="mt-0.5 w-full rounded-[10px] border border-border-subtle bg-surface px-2.5 py-1.5 text-xs text-ink"
                    />
                  </label>
                </div>
                <button
                  type="submit"
                  disabled={busy === "assign" || !assignUserId || !assignRoleId}
                  className="mt-3 inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-3 py-2 text-xs font-semibold text-accent-ink hover:opacity-95 disabled:opacity-50"
                >
                  <UserPlus className="h-3.5 w-3.5" />
                  <span>Assign role</span>
                </button>
              </form>
            )}

            <div className="space-y-4">
              {context.members.map((member) => {
                const memberAssignments = context.assignments.filter(
                  (assignment) => assignment.user_id === member.user_id,
                );
                return (
                  <div key={member.user_id} className="rounded-xl border border-border-subtle bg-canvas/40 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-sm font-semibold text-ink">
                          {member.full_name}{" "}
                          <span className="text-xs font-normal text-ink-muted">
                            ({member.email})
                          </span>
                        </p>
                        <p className="text-[11px] text-ink-muted">
                          Legacy membership role: {member.role} ·{" "}
                          {memberAssignments.length === 0
                            ? "No additional role assignments"
                            : `${memberAssignments.length} assignment${memberAssignments.length === 1 ? "" : "s"}`}
                        </p>
                      </div>
                    </div>
                    {memberAssignments.length > 0 && (
                      <ul className="mt-2 space-y-1.5">
                        {memberAssignments.map((assignment) => (
                          <li
                            key={assignment.id}
                            className="flex flex-wrap items-start justify-between gap-2 rounded-lg bg-surface px-3 py-2 text-xs"
                          >
                            <div>
                              <p className="font-semibold text-ink">
                                {assignment.role_name}{" "}
                                {!assignment.is_active && (
                                  <span className="rounded-full border border-border-subtle bg-canvas px-2 py-0.5 text-[10px] font-medium text-ink-muted">
                                    Inactive / expired
                                  </span>
                                )}
                              </p>
                              <p className="text-[11px] text-ink-muted">
                                {[
                                  assignment.department_name
                                    ? `Department: ${assignment.department_name}`
                                    : null,
                                  assignment.team_name ? `Team/Project: ${assignment.team_name}` : null,
                                  assignment.job_title_name
                                    ? `Job title: ${assignment.job_title_name}`
                                    : null,
                                  assignment.manager_name
                                    ? `Reports to: ${assignment.manager_name}`
                                    : null,
                                  assignment.start_date || assignment.end_date
                                    ? `Dates: ${assignment.start_date ?? "open"} → ${assignment.end_date ?? "open"}`
                                    : null,
                                ]
                                  .filter(Boolean)
                                  .join(" · ") || "No extra scope"}
                              </p>
                            </div>
                            {canRoles && (
                              <button
                                type="button"
                                aria-label={`Remove ${assignment.role_name} from ${member.full_name}`}
                                disabled={busy === `assign-${assignment.id}`}
                                onClick={() => removeAssignment(assignment.id)}
                                className="rounded-lg p-1 text-ink-muted hover:bg-canvas hover:text-red-600 disabled:opacity-50"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                );
              })}
            </div>
          </section>
        </div>
      )}
    </WorkspaceShell>
  );
}
