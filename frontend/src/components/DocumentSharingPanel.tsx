"use client";

import { useCallback, useEffect, useState } from "react";
import { Lock, Plus, Trash2, UserPlus, Users, X } from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import {
  type DocumentAccessInfo,
  type DocumentSharesResponse,
  type WorkspaceGroupItem,
  type WorkspaceMemberItem,
  type WorkspaceSummary,
  apiRequest,
} from "@/lib/api";

const ROLE_LABEL: Record<string, string> = {
  owner: "Admin",
  editor: "Member",
  viewer: "Viewer",
};

interface DocumentSharingPanelProps {
  workspaceId: string;
  docId: string;
  access?: DocumentAccessInfo | null;
  onChanged?: () => void;
}

export function DocumentSharingPanel({
  workspaceId,
  docId,
  access,
  onChanged,
}: DocumentSharingPanelProps) {
  const canManage = access?.can_manage ?? false;
  const visibility = access?.visibility ?? "private";
  const ownerUserId = access?.owner_user_id ?? null;

  const [shareInfo, setShareInfo] = useState<DocumentSharesResponse | null>(null);
  const [members, setMembers] = useState<WorkspaceMemberItem[]>([]);
  const [groups, setGroups] = useState<WorkspaceGroupItem[]>([]);
  const [isAdmin, setIsAdmin] = useState(false);
  const [selectedMemberId, setSelectedMemberId] = useState("");
  const [selectedGroupId, setSelectedGroupId] = useState("");
  const [groupName, setGroupName] = useState("");
  const [groupMemberDraft, setGroupMemberDraft] = useState<Record<string, string>>({});
  const [newMemberEmail, setNewMemberEmail] = useState("");
  const [newMemberRole, setNewMemberRole] = useState<"editor" | "viewer" | "owner">(
    "editor",
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [memberList, groupList, me] = await Promise.all([
        apiRequest<WorkspaceMemberItem[]>(
          `/api/v1/workspaces/${workspaceId}/members`,
        ),
        apiRequest<WorkspaceGroupItem[]>(
          `/api/v1/workspaces/${workspaceId}/groups`,
        ),
        apiRequest<{ workspaces: WorkspaceSummary[] }>("/api/v1/auth/me").catch(
          () => null,
        ),
      ]);
      setMembers(memberList);
      setGroups(groupList);
      if (me) {
        setIsAdmin(
          me.workspaces.find((w) => w.id === workspaceId)?.role === "owner",
        );
      }
      if (canManage) {
        const info = await apiRequest<DocumentSharesResponse>(
          `/api/v1/workspaces/${workspaceId}/documents/${docId}/shares`,
        );
        setShareInfo(info);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load sharing settings.",
      );
    }
  }, [workspaceId, docId, canManage]);

  useEffect(() => {
    void load();
  }, [load]);

  const runAction = async (
    action: () => Promise<unknown>,
    successNotice: string,
  ) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await action();
      await load();
      onChanged?.();
      setNotice(successNotice);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  };

  const shares = shareInfo?.shares ?? [];
  const sharedUserIds = new Set(
    shares
      .filter((s) => s.grantee_type === "user")
      .map((s) => s.user_id ?? ""),
  );
  const sharedGroupIds = new Set(
    shares
      .filter((s) => s.grantee_type === "group")
      .map((s) => s.group_id ?? ""),
  );
  const shareableMembers = members.filter(
    (m) => m.user_id !== ownerUserId && !sharedUserIds.has(m.user_id),
  );
  const sharableGroups = groups.filter((g) => !sharedGroupIds.has(g.id));

  const buttonClass =
    "inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-surface px-3 py-1.5 text-xs font-semibold text-ink hover:bg-surface-elevated disabled:opacity-50";

  return (
    <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-border-subtle pb-3">
        <div className="flex items-center gap-2">
          <Lock className="h-4 w-4 text-accent" />
          <h2 className="text-sm font-semibold text-ink">
            Access &amp; Sharing
          </h2>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full bg-surface-elevated px-2.5 py-0.5 text-[11px] font-medium text-ink-secondary">
          {visibility === "workspace"
            ? "Shared with workspace"
            : access?.is_owner
              ? "Private to you"
              : "Private (shared with you)"}
        </span>
      </div>

      {error && (
        <div className="mb-3">
          <AlertBanner tone="error" message={error} />
        </div>
      )}
      {notice && (
        <p className="mb-3 rounded-lg bg-surface-elevated px-3 py-2 text-xs text-ink-secondary">
          {notice}
        </p>
      )}

      {!canManage && (
        <p className="text-xs leading-relaxed text-ink-muted">
          This document is private to its owner
          {access?.owner_name ? ` (${access.owner_name})` : ""}. You can read it
          because the owner shared it with you, your group, or the workspace.
          Only the owner can change sharing.
        </p>
      )}

      {canManage && (
        <div className="space-y-5">
          {/* Visibility */}
          <div>
            <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
              Visibility
            </h3>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy || visibility === "private"}
                onClick={() =>
                  void runAction(
                    () =>
                      apiRequest(
                        `/api/v1/workspaces/${workspaceId}/documents/${docId}/visibility`,
                        {
                          method: "PATCH",
                          body: JSON.stringify({ visibility: "private" }),
                        },
                      ),
                    "Document set to private (only you and explicit grantees can access it).",
                  )
                }
                className={`${buttonClass} ${
                  visibility === "private"
                    ? "border-accent text-accent"
                    : ""
                }`}
              >
                <Lock className="h-3.5 w-3.5" />
                <span>Private (default)</span>
              </button>
              <button
                type="button"
                disabled={busy || visibility === "workspace"}
                onClick={() =>
                  void runAction(
                    () =>
                      apiRequest(
                        `/api/v1/workspaces/${workspaceId}/documents/${docId}/visibility`,
                        {
                          method: "PATCH",
                          body: JSON.stringify({ visibility: "workspace" }),
                        },
                      ),
                    "Published to all members of this workspace.",
                  )
                }
                className={`${buttonClass} ${
                  visibility === "workspace"
                    ? "border-accent text-accent"
                    : ""
                }`}
              >
                <Users className="h-3.5 w-3.5" />
                <span>Share with workspace</span>
              </button>
            </div>
          </div>

          {/* Current shares */}
          <div>
            <h3 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
              Explicit shares ({shares.length})
            </h3>
            {shares.length === 0 ? (
              <p className="text-xs text-ink-muted">
                No explicit shares yet. Add a member or a group below.
              </p>
            ) : (
              <ul className="space-y-1.5">
                {shares.map((share) => (
                  <li
                    key={share.id}
                    className="flex items-center justify-between gap-2 rounded-xl bg-canvas/70 px-3 py-2 text-xs"
                  >
                    <span className="min-w-0 truncate text-ink">
                      {share.grantee_type === "user"
                        ? (share.full_name || share.email || "Member")
                        : `Group: ${share.group_name ?? "Group"}`}
                      {share.grantee_type === "user" && share.email && (
                        <span className="ml-1.5 text-ink-muted">
                          ({share.email})
                        </span>
                      )}
                    </span>
                    <button
                      type="button"
                      disabled={busy}
                      aria-label="Revoke share"
                      onClick={() =>
                        void runAction(
                          () =>
                            apiRequest(
                              `/api/v1/workspaces/${workspaceId}/documents/${docId}/shares/${share.id}`,
                              { method: "DELETE" },
                            ),
                          "Share revoked. Access was removed immediately.",
                        )
                      }
                      className="rounded-lg p-1 text-ink-muted hover:bg-surface-elevated hover:text-red-600 disabled:opacity-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Add shares */}
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="share-member-select"
                className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-ink-muted"
              >
                Share with a member
              </label>
              <div className="flex gap-2">
                <select
                  id="share-member-select"
                  value={selectedMemberId}
                  onChange={(e) => setSelectedMemberId(e.target.value)}
                  className="min-w-0 flex-1 rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs text-ink"
                >
                  <option value="">Select member...</option>
                  {shareableMembers.map((m) => (
                    <option key={m.user_id} value={m.user_id}>
                      {m.full_name} ({m.email})
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={busy || !selectedMemberId}
                  onClick={() =>
                    void runAction(async () => {
                      await apiRequest(
                        `/api/v1/workspaces/${workspaceId}/documents/${docId}/shares`,
                        {
                          method: "POST",
                          body: JSON.stringify({ user_id: selectedMemberId }),
                        },
                      );
                      setSelectedMemberId("");
                    }, "Document shared with member.")
                  }
                  className={buttonClass}
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>Share</span>
                </button>
              </div>
            </div>

            <div>
              <label
                htmlFor="share-group-select"
                className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-ink-muted"
              >
                Share with a group
              </label>
              <div className="flex gap-2">
                <select
                  id="share-group-select"
                  value={selectedGroupId}
                  onChange={(e) => setSelectedGroupId(e.target.value)}
                  className="min-w-0 flex-1 rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs text-ink"
                >
                  <option value="">Select group...</option>
                  {sharableGroups.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.name} ({g.members.length} members)
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={busy || !selectedGroupId}
                  onClick={() =>
                    void runAction(async () => {
                      await apiRequest(
                        `/api/v1/workspaces/${workspaceId}/documents/${docId}/shares`,
                        {
                          method: "POST",
                          body: JSON.stringify({ group_id: selectedGroupId }),
                        },
                      );
                      setSelectedGroupId("");
                    }, "Document shared with group.")
                  }
                  className={buttonClass}
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>Share</span>
                </button>
              </div>
            </div>
          </div>

          {/* Workspace administration: members & groups */}
          {isAdmin && (
            <div className="space-y-5 border-t border-border-subtle pt-4">
              <div>
                <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Workspace members ({members.length})
                </h3>
                <ul className="mb-3 space-y-1.5">
                  {members.map((m) => (
                    <li
                      key={m.user_id}
                      className="flex items-center justify-between gap-2 rounded-xl bg-canvas/70 px-3 py-2 text-xs"
                    >
                      <span className="min-w-0 truncate text-ink">
                        {m.full_name}
                        <span className="ml-1.5 text-ink-muted">
                          ({m.email})
                        </span>
                      </span>
                      <span className="flex shrink-0 items-center gap-2">
                        <span className="rounded-full bg-surface-elevated px-2 py-0.5 text-[10px] font-medium text-ink-secondary">
                          {ROLE_LABEL[m.role] ?? m.role}
                        </span>
                        {!m.is_self && (
                          <button
                            type="button"
                            disabled={busy}
                            aria-label={`Remove ${m.email}`}
                            onClick={() => {
                              if (
                                !window.confirm(
                                  `Remove ${m.email} from this workspace? Their shares and group memberships will be revoked.`,
                                )
                              ) {
                                return;
                              }
                              void runAction(
                                () =>
                                  apiRequest(
                                    `/api/v1/workspaces/${workspaceId}/members/${m.user_id}`,
                                    { method: "DELETE" },
                                  ),
                                "Member removed and access revoked.",
                              );
                            }}
                            className="rounded-lg p-1 text-ink-muted hover:bg-surface-elevated hover:text-red-600 disabled:opacity-50"
                          >
                            <X className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </span>
                    </li>
                  ))}
                </ul>
                <div className="flex flex-wrap gap-2">
                  <input
                    type="email"
                    placeholder="Existing account email"
                    value={newMemberEmail}
                    onChange={(e) => setNewMemberEmail(e.target.value)}
                    className="min-w-0 flex-1 rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs text-ink placeholder:text-ink-muted"
                  />
                  <select
                    value={newMemberRole}
                    onChange={(e) =>
                      setNewMemberRole(
                        e.target.value as "editor" | "viewer" | "owner",
                      )
                    }
                    className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs text-ink"
                  >
                    <option value="editor">Member</option>
                    <option value="viewer">Viewer</option>
                    <option value="owner">Admin</option>
                  </select>
                  <button
                    type="button"
                    disabled={busy || !newMemberEmail.trim()}
                    onClick={() =>
                      void runAction(async () => {
                        await apiRequest(
                          `/api/v1/workspaces/${workspaceId}/members`,
                          {
                            method: "POST",
                            body: JSON.stringify({
                              email: newMemberEmail.trim(),
                              role: newMemberRole,
                            }),
                          },
                        );
                        setNewMemberEmail("");
                      }, "Member added to workspace.")
                    }
                    className={buttonClass}
                  >
                    <UserPlus className="h-3.5 w-3.5" />
                    <span>Add member</span>
                  </button>
                </div>
              </div>

              <div>
                <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Sharing groups ({groups.length})
                </h3>
                <div className="mb-3 space-y-2">
                  {groups.map((group) => {
                    const memberIds = new Set(
                      group.members.map((gm) => gm.user_id),
                    );
                    const candidates = members.filter(
                      (m) => !memberIds.has(m.user_id),
                    );
                    return (
                      <div
                        key={group.id}
                        className="rounded-xl bg-canvas/70 p-3 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="flex items-center gap-1.5 font-semibold text-ink">
                            <Users className="h-3.5 w-3.5 text-accent" />
                            {group.name}
                          </span>
                          <button
                            type="button"
                            disabled={busy}
                            aria-label={`Delete group ${group.name}`}
                            onClick={() => {
                              if (
                                !window.confirm(
                                  `Delete group "${group.name}"? Shares to this group will be revoked.`,
                                )
                              ) {
                                return;
                              }
                              void runAction(
                                () =>
                                  apiRequest(
                                    `/api/v1/workspaces/${workspaceId}/groups/${group.id}`,
                                    { method: "DELETE" },
                                  ),
                                "Group deleted.",
                              );
                            }}
                            className="rounded-lg p-1 text-ink-muted hover:bg-surface-elevated hover:text-red-600 disabled:opacity-50"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {group.members.length === 0 ? (
                            <span className="text-ink-muted">No members.</span>
                          ) : (
                            group.members.map((gm) => (
                              <span
                                key={gm.user_id}
                                className="inline-flex items-center gap-1 rounded-full bg-surface-elevated px-2 py-0.5 text-[11px] text-ink-secondary"
                              >
                                {gm.full_name}
                                <button
                                  type="button"
                                  disabled={busy}
                                  aria-label={`Remove ${gm.email} from ${group.name}`}
                                  onClick={() =>
                                    void runAction(
                                      () =>
                                        apiRequest(
                                          `/api/v1/workspaces/${workspaceId}/groups/${group.id}/members/${gm.user_id}`,
                                          { method: "DELETE" },
                                        ),
                                      "Removed member from group.",
                                    )
                                  }
                                  className="text-ink-muted hover:text-red-600"
                                >
                                  <X className="h-3 w-3" />
                                </button>
                              </span>
                            ))
                          )}
                        </div>
                        <div className="mt-2 flex gap-2">
                          <select
                            value={groupMemberDraft[group.id] ?? ""}
                            onChange={(e) =>
                              setGroupMemberDraft((prev) => ({
                                ...prev,
                                [group.id]: e.target.value,
                              }))
                            }
                            className="min-w-0 flex-1 rounded-[10px] border border-border-subtle bg-surface px-2.5 py-1.5 text-xs text-ink"
                          >
                            <option value="">Add member...</option>
                            {candidates.map((m) => (
                              <option key={m.user_id} value={m.user_id}>
                                {m.full_name} ({m.email})
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            disabled={busy || !groupMemberDraft[group.id]}
                            onClick={() =>
                              void runAction(async () => {
                                await apiRequest(
                                  `/api/v1/workspaces/${workspaceId}/groups/${group.id}/members`,
                                  {
                                    method: "POST",
                                    body: JSON.stringify({
                                      user_id: groupMemberDraft[group.id],
                                    }),
                                  },
                                );
                                setGroupMemberDraft((prev) => ({
                                  ...prev,
                                  [group.id]: "",
                                }));
                              }, "Added member to group.")
                            }
                            className={buttonClass}
                          >
                            <Plus className="h-3.5 w-3.5" />
                            <span>Add</span>
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
                <div className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    placeholder="New group name (e.g. Finance Review)"
                    value={groupName}
                    onChange={(e) => setGroupName(e.target.value)}
                    className="min-w-0 flex-1 rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs text-ink placeholder:text-ink-muted"
                  />
                  <button
                    type="button"
                    disabled={busy || groupName.trim().length < 2}
                    onClick={() =>
                      void runAction(async () => {
                        await apiRequest(
                          `/api/v1/workspaces/${workspaceId}/groups`,
                          {
                            method: "POST",
                            body: JSON.stringify({ name: groupName.trim() }),
                          },
                        );
                        setGroupName("");
                      }, "Group created.")
                    }
                    className={buttonClass}
                  >
                    <Plus className="h-3.5 w-3.5" />
                    <span>Create group</span>
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
