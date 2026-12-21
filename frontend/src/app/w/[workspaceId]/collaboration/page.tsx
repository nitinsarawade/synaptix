"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Bell,
  Check,
  FileText,
  MessageSquareText,
    Plus, RefreshCw, Send,
} from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import {
  type AccessContext,
  type CollaborationTaskItem,
  type NotificationItem,
  type TaskCommentItem,
  apiRequest,
} from "@/lib/api";

const STATUS_LABEL: Record<CollaborationTaskItem["status"], string> = {
  open: "Open",
  in_review: "In review",
  approved: "Approved",
  changes_requested: "Changes requested",
  completed: "Completed",
};

const TASK_TYPE_LABEL: Record<CollaborationTaskItem["task_type"], string> = {
  task: "Task",
  review: "Review",
  approval: "Approval",
};

interface QuickAction {
  label: string;
  value: string;
  href: string;
  permission: string;
}

const QUICK_ACTIONS: QuickAction[] = [
  {
    label: "Manager review requested",
    value: "Review a document for a manager",
    href: "/library",
    permission: "tasks.review",
  },
  {
    label: "Executive report",
    value: "Share a final report with authorised executives",
    href: "/library",
    permission: "reports.export",
  },
  {
    label: "Personal task",
    value: "Work on an assigned task",
    href: "/library",
    permission: "tasks.create",
  },
];

export default function CollaborationPage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;

  const [context, setContext] = useState<AccessContext | null>(null);
  const [tasks, setTasks] = useState<CollaborationTaskItem[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [form, setForm] = useState({
    title: "",
    description: "",
    task_type: "task" as "task" | "review" | "approval",
    assignee_user_id: "",
    department_id: "",
    team_id: "",
    document_id: "",
    due_date: "",
  });
  const [comments, setComments] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    try {
      const [ctx, taskRes, notificationRes] = await Promise.all([
        apiRequest<AccessContext>(`/api/v1/workspaces/${workspaceId}/access-context`),
        apiRequest<{ tasks: CollaborationTaskItem[] }>(
          `/api/v1/workspaces/${workspaceId}/tasks`,
        ),
        apiRequest<{ unread: number; notifications: NotificationItem[] }>(
          `/api/v1/workspaces/${workspaceId}/notifications`,
        ),
      ]);
      setContext(ctx);
      setTasks(taskRes.tasks);
      setNotifications(notificationRes.notifications);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load collaboration data.");
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    void load();
  }, [load]);

  const can = (permission: string) => context?.permissions.includes(permission) ?? false;

  const run = async (key: string, fn: () => Promise<void>, successNotice: string) => {
    setBusy(key);
    setError(null);
    setNotice(null);
    try {
      await fn();
      await load();
      setNotice(successNotice);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setBusy(null);
    }
  };

  const createTask = (e: React.FormEvent) => {
    e.preventDefault();
    if (form.title.trim().length < 3) return;
    void run(
      "create",
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/tasks`, {
          method: "POST",
          body: JSON.stringify({
            title: form.title.trim(),
            description: form.description.trim() || null,
            task_type: form.task_type,
            assignee_user_id: form.assignee_user_id || null,
            department_id: form.department_id || null,
            team_id: form.team_id || null,
            document_id: form.document_id || null,
            due_date: form.due_date || null,
          }),
        });
        setForm({
          title: "",
          description: "",
          task_type: "task",
          assignee_user_id: "",
          department_id: "",
          team_id: "",
          document_id: "",
          due_date: "",
        });
      },
      "Task created. The assignee and relevant reviewers were notified.",
    );
  };

  const setStatus = (taskId: string, status: CollaborationTaskItem["status"], key: string) => {
    void run(
      key,
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/tasks/${taskId}/status`, {
          method: "PATCH",
          body: JSON.stringify({ status }),
        });
      },
      "Task status updated.",
    );
  };

  const decide = (
    taskId: string,
    status: "approved" | "changes_requested",
    key: string,
    note: string,
  ) => {
    void run(
      key,
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/tasks/${taskId}/decision`, {
          method: "POST",
          body: JSON.stringify({ status, note: note.trim() || null }),
        });
      },
      "Decision recorded.",
    );
  };

  const addComment = (taskId: string) => {
    const body = comments[taskId]?.trim() ?? "";
    if (!body) return;
    void run(
      `comment-${taskId}`,
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/tasks/${taskId}/comments`, {
          method: "POST",
          body: JSON.stringify({ body }),
        });
        setComments((prev) => ({ ...prev, [taskId]: "" }));
      },
      "Comment added.",
    );
  };

  const readNotification = (notification: NotificationItem) => {
    void run(
      `notification-${notification.id}`,
      async () => {
        await apiRequest(
          `/api/v1/workspaces/${workspaceId}/notifications/${notification.id}/read`,
          { method: "POST" },
        );
      },
      "Notification marked as read.",
    );
  };

  const readAll = () => {
    void run(
      "notifications-read-all",
      async () => {
        await apiRequest(`/api/v1/workspaces/${workspaceId}/notifications/read-all`, {
          method: "POST",
        });
      },
      "All notifications marked as read.",
    );
  };

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="Collaboration"
      subtitle="Tasks, reviews, approvals, comments and notifications across roles"
    >
      {error && <div className="mb-4"><AlertBanner tone="error" message={error} /></div>}
      {notice && <div className="mb-4"><AlertBanner tone="success" message={notice} /></div>}

      {loading ? (
        <p className="text-xs text-ink-muted">Loading collaboration data...</p>
      ) : !context ? (
        <p className="text-xs text-ink-muted">Collaboration data is not available.</p>
      ) : (
        <div className="space-y-6">
          <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold text-ink">
                  {context.workspace.name}
                </h2>
                <p className="mt-1 text-xs text-ink-muted">
                  {context.permissions.includes("tasks.create")
                    ? "You can create tasks for the workspace or for your department and team."
                    : "You can see tasks that involve you, your department, your team or an authorised review."}
                  {" "}
                  Tasks never expose document titles you cannot open.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-canvas px-2.5 py-0.5 text-[11px] font-medium text-ink-secondary">
                  <Bell className="h-3.5 w-3.5" />
                  {notifications.filter((item) => !item.read_at).length} unread
                </span>
                <button
                  type="button"
                  onClick={readAll}
                  disabled={busy === "notifications-read-all" || notifications.every((item) => item.read_at)}
                  className="rounded-[10px] border border-border-strong bg-surface px-3 py-2 text-xs font-semibold text-ink hover:bg-surface-elevated disabled:opacity-50"
                >
                  {busy === "notifications-read-all" ? "Working..." : "Mark all read"}
                </button>
                <button
                  type="button"
                  onClick={() => void load()}
                  className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs font-semibold text-ink-secondary hover:border-border-strong"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${busy ? "animate-spin" : ""}`} />
                  <span>Refresh</span>
                </button>
              </div>
            </div>

            <div className="mt-4 grid gap-4 lg:grid-cols-3">
              {QUICK_ACTIONS.map((action) => (
                <div
                  key={action.label}
                  className="rounded-xl border border-border-subtle bg-canvas/40 p-3"
                >
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                    {action.permission}
                  </p>
                  <p className="mt-1 text-xs font-semibold text-ink">{action.label}</p>
                  <p className="mt-1 text-[11px] text-ink-muted">{action.value}</p>
                  <Link
                    href={`/w/${workspaceId}/${action.href}`}
                    className="mt-2 inline-flex items-center gap-1 text-[11px] font-semibold text-accent"
                  >
                    <span>Continue</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
            <div className="mb-3 flex items-center gap-2">
              <Plus className="h-4 w-4 text-accent" />
              <h2 className="text-sm font-semibold text-ink">Create a task or request</h2>
            </div>
            {can("tasks.create") ? (
              <form onSubmit={createTask} className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
                <input
                  type="text"
                  aria-label="Task title"
                  placeholder="Task or request title"
                  value={form.title}
                  onChange={(e) => setForm((prev) => ({ ...prev, title: e.target.value }))}
                  className="min-w-[200px] rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs text-ink sm:col-span-2"
                />
                <textarea
                  aria-label="Task description"
                  placeholder="Description (optional)"
                  value={form.description}
                  onChange={(e) => setForm((prev) => ({ ...prev, description: e.target.value }))}
                  className="min-w-[200px] rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs text-ink sm:col-span-2"
                  rows={1}
                />
                <select
                  aria-label="Task type"
                  value={form.task_type}
                  onChange={(e) =>
                    setForm((prev) => ({ ...prev, task_type: e.target.value as typeof form.task_type }))
                  }
                  className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-2 text-xs text-ink"
                >
                  <option value="task">Task</option>
                  <option value="review">Review</option>
                  <option value="approval">Approval</option>
                </select>
                <select
                  aria-label="Assignee"
                  value={form.assignee_user_id}
                  onChange={(e) => setForm((prev) => ({ ...prev, assignee_user_id: e.target.value }))}
                  className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-2 text-xs text-ink"
                >
                  <option value="">Unassigned</option>
                  {context.members.map((member) => (
                    <option key={member.user_id} value={member.user_id}>
                      {member.full_name}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Department scope"
                  value={form.department_id}
                  onChange={(e) => setForm((prev) => ({ ...prev, department_id: e.target.value }))}
                  className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-2 text-xs text-ink"
                >
                  <option value="">Whole workspace</option>
                  {context.departments.map((dept) => (
                    <option key={dept.id} value={dept.id}>
                      {dept.name}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Team or project scope"
                  value={form.team_id}
                  onChange={(e) => setForm((prev) => ({ ...prev, team_id: e.target.value }))}
                  className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-2 text-xs text-ink"
                >
                  <option value="">No team/project</option>
                  {context.teams.map((team) => (
                    <option key={team.id} value={team.id}>
                      {team.name} ({team.kind})
                    </option>
                  ))}
                </select>
                <input
                  type="date"
                  aria-label="Due date"
                  value={form.due_date}
                  onChange={(e) => setForm((prev) => ({ ...prev, due_date: e.target.value }))}
                  className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-2 text-xs text-ink"
                />
                <button
                  type="submit"
                  disabled={busy === "create" || form.title.trim().length < 3}
                  className="inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-3 py-2 text-xs font-semibold text-accent-ink hover:opacity-95 disabled:opacity-50"
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>{busy === "create" ? "Creating..." : "Create task"}</span>
                </button>
              </form>
            ) : (
              <p className="text-xs text-ink-secondary">
                You need the <span className="font-semibold">tasks.create</span> permission to
                create tasks. You can still reply to reviews, request changes or comment on your
                own assigned work.
              </p>
            )}
          </section>

          <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
            <div className="mb-3 flex items-center gap-2">
              <FileText className="h-4 w-4 text-accent" />
              <h2 className="text-sm font-semibold text-ink">Tasks, reviews and approvals</h2>
            </div>
            {tasks.length === 0 ? (
              <div className="rounded-xl bg-canvas/60 p-4 text-xs text-ink-muted">
                No tasks here yet. Create one above, or a reviewer or manager can create a review
                for your work.
              </div>
            ) : (
              <ul className="space-y-3">
                {tasks.map((task) => {
                  const isAssignee =
                    task.assignee_user_id !== null &&
                    context.my_assignments.some(
                      (assignment) => assignment.user_id === task.assignee_user_id,
                    );
                  const canReview =
                    can("tasks.review") && ["open", "in_review"].includes(task.status);
                  return (
                    <li
                      key={task.id}
                      className="rounded-xl border border-border-subtle bg-canvas/40 p-3"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="rounded-full border border-border-subtle bg-surface px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-ink-muted">
                              {TASK_TYPE_LABEL[task.task_type]}
                            </span>
                            <span className="rounded-full border border-border-subtle bg-surface px-2 py-0.5 text-[10px] font-semibold text-ink-secondary">
                              {STATUS_LABEL[task.status]}
                            </span>
                          </div>
                          <p className="mt-1 text-sm font-semibold text-ink">{task.title}</p>
                          {task.description && (
                            <p className="mt-0.5 text-xs text-ink-secondary">{task.description}</p>
                          )}
                          <p className="mt-1 text-[11px] text-ink-muted">
                            {task.created_by_name} created
                            {task.assignee_name ? ` · assigned to ${task.assignee_name}` : " · unassigned"}
                            {task.department_name ? ` · ${task.department_name}` : ""}
                            {task.team_name ? ` · ${task.team_name}` : ""}
                            {task.due_date ? ` · due ${task.due_date}` : ""}
                          </p>
                          {task.document_title ? (
                            <p className="mt-1 inline-flex items-center gap-1 rounded-md bg-surface px-2 py-1 text-[11px] text-ink-secondary">
                              <FileText className="h-3 w-3" />
                              {task.document_title}
                            </p>
                          ) : task.document_restricted ? (
                            <p className="mt-1 inline-flex items-center gap-1 rounded-md bg-surface px-2 py-1 text-[11px] text-ink-muted">
                              <AlertCircle className="h-3 w-3" />
                              Document title hidden: you cannot open this document.
                            </p>
                          ) : task.document_id ? (
                            <p className="mt-1 inline-flex items-center gap-1 rounded-md bg-surface px-2 py-1 text-[11px] text-ink-secondary">
                              <FileText className="h-3 w-3" />
                              Document attached
                            </p>
                          ) : null}
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          {isAssignee && (
                            <button
                              type="button"
                              disabled={busy === `status-${task.id}`}
                              onClick={() =>
                                setStatus(
                                  task.id,
                                  task.status === "open" || task.status === "changes_requested"
                                    ? "in_review"
                                    : "open",
                                  `status-${task.id}`,
                                )
                              }
                              className="rounded-lg border border-border-subtle bg-surface px-2.5 py-1.5 text-[11px] font-semibold text-ink-secondary hover:border-border-strong disabled:opacity-50"
                            >
                              {task.status === "open" || task.status === "changes_requested"
                                ? "Start review"
                                : "Reopen"}
                            </button>
                          )}
                          {canReview && (
                            <button
                              type="button"
                              disabled={busy === `approve-${task.id}`}
                              onClick={() =>
                                decide(task.id, "approved", `approve-${task.id}`, "")
                              }
                              className="inline-flex items-center gap-1 rounded-lg bg-accent px-2.5 py-1.5 text-[11px] font-semibold text-accent-ink hover:opacity-95 disabled:opacity-50"
                            >
                              <Check className="h-3 w-3" />
                              <span>Approve</span>
                            </button>
                          )}
                          {canReview && task.status !== "approved" && (
                            <button
                              type="button"
                              disabled={busy === `request-${task.id}`}
                              onClick={() => {
                                const note = window.prompt("What changes are needed?");
                                if (note === null) return;
                                decide(
                                  task.id,
                                  "changes_requested",
                                  `request-${task.id}`,
                                  note,
                                );
                              }}
                              className="inline-flex items-center gap-1 rounded-lg border border-border-strong bg-surface px-2.5 py-1.5 text-[11px] font-semibold text-ink-secondary hover:bg-surface-elevated disabled:opacity-50"
                            >
                              <AlertCircle className="h-3 w-3" />
                              <span>Request changes</span>
                            </button>
                          )}
                          {task.status === "approved" && (
                            <button
                              type="button"
                              disabled={busy === `complete-${task.id}`}
                              onClick={() => setStatus(task.id, "completed", `complete-${task.id}`)}
                              className="rounded-lg border border-border-subtle bg-surface px-2.5 py-1.5 text-[11px] font-semibold text-ink-secondary hover:border-border-strong disabled:opacity-50"
                            >
                              Mark completed
                            </button>
                          )}
                        </div>
                      </div>
                      {task.decision_note && (
                        <p className="mt-2 rounded-lg bg-surface px-3 py-2 text-xs text-ink-secondary">
                          <span className="font-semibold text-ink">Decision: </span>
                          {task.decision_note}
                        </p>
                      )}
                      <div className="mt-2 flex flex-wrap items-center gap-2">
                        <input
                          type="text"
                          aria-label={`Comment on ${task.title}`}
                          placeholder="Add a comment or mention..."
                          value={comments[task.id] ?? ""}
                          onChange={(e) =>
                            setComments((prev) => ({ ...prev, [task.id]: e.target.value }))
                          }
                          className="min-w-[240px] flex-1 rounded-[10px] border border-border-subtle bg-surface px-3 py-1.5 text-xs text-ink"
                        />
                        <button
                          type="button"
                          disabled={busy === `comment-${task.id}` || !(comments[task.id] ?? "").trim()}
                          onClick={() => addComment(task.id)}
                          className="inline-flex items-center gap-1 rounded-lg bg-surface-elevated px-2.5 py-1.5 text-[11px] font-semibold text-ink hover:bg-surface disabled:opacity-50"
                        >
                          <Send className="h-3 w-3" />
                          <span>Comment</span>
                        </button>
                      </div>
                      <ul className="mt-2 space-y-1.5">
                        {task.comments.length === 0 ? (
                          <li className="text-[11px] text-ink-muted">
                            No comments yet. A comment is visible to the task participants and
                            people who need to review the outcome.
                          </li>
                        ) : (
                          task.comments.map((comment: TaskCommentItem) => (
                            <li
                              key={comment.id}
                              className="rounded-lg bg-surface px-3 py-2 text-xs text-ink-secondary"
                            >
                              <p className="font-semibold text-ink">{comment.author_name}</p>
                              <p>{comment.body}</p>
                              <p className="text-[10px] text-ink-muted">{comment.created_at}</p>
                            </li>
                          ))
                        )}
                      </ul>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <MessageSquareText className="h-4 w-4 text-accent" />
                <h2 className="text-sm font-semibold text-ink">Notifications</h2>
              </div>
              {!notifications.every((item) => item.read_at) && (
                <button
                  type="button"
                  onClick={readAll}
                  disabled={busy === "notifications-read-all"}
                  className="rounded-lg border border-border-subtle bg-canvas px-2.5 py-1.5 text-[11px] font-semibold text-ink-secondary hover:border-border-strong disabled:opacity-50"
                >
                  {busy === "notifications-read-all" ? "Working..." : "Mark all read"}
                </button>
              )}
            </div>
            {notifications.length === 0 ? (
              <p className="mt-2 text-xs text-ink-muted">No notifications yet.</p>
            ) : (
              <ul className="mt-2 divide-y divide-border-subtle">
                {notifications.map((notification) => (
                  <li key={notification.id} className="flex flex-wrap items-start justify-between gap-2 py-2.5">
                    <div>
                      <p className={`text-xs font-semibold ${notification.read_at ? "text-ink-secondary" : "text-ink"}`}>
                        {notification.title}
                        {!notification.read_at && (
                          <span className="ml-1 rounded-full bg-accent/15 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider text-accent">
                            New
                          </span>
                        )}
                      </p>
                      {notification.body && (
                        <p className="mt-0.5 text-[11px] text-ink-muted">{notification.body}</p>
                      )}
                      <p className="text-[10px] text-ink-muted">{notification.created_at}</p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      {notification.link_path && (
                        <Link
                          href={`/w/${workspaceId}${notification.link_path.replace(/^\/w\/[^/]+/, "")}`}
                          className="inline-flex items-center gap-1 rounded-lg border border-border-subtle bg-canvas px-2 py-1 text-[11px] font-semibold text-ink-secondary hover:border-border-strong"
                        >
                          <span>Open</span>
                          <ArrowRight className="h-3 w-3" />
                        </Link>
                      )}
                      {!notification.read_at && (
                        <button
                          type="button"
                          disabled={busy === `notification-${notification.id}`}
                          onClick={() => readNotification(notification)}
                          className="rounded-lg px-2 py-1 text-[11px] font-semibold text-ink-muted hover:text-ink disabled:opacity-50"
                        >
                          Mark read
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </WorkspaceShell>
  );
}
