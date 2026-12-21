"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  Briefcase,
  CheckCircle2,
  Users,
  ShieldCheck,
  Clock,
  FileText,
  GraduationCap,
  HelpCircle,
  Lightbulb,
  MessageSquareText,
  Microscope,
  X,
} from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { InfoTooltip } from "@/components/InfoTooltip";
import { UploadDropzone } from "@/components/UploadDropzone";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import {
  type AuthConfigResponse,
  type AccessContext,
  type CollaborationTaskItem,
  type WorkspaceOverview,
  apiRequest,
} from "@/lib/api";
import { type AudienceProfile, useAppPreferences } from "@/lib/theme";

const ONBOARDING_STEPS = [
  "Upload your documents",
  "Synaptix reads their structure",
  "Explore summaries & key findings",
  "Ask questions via AI Assistant",
  "Verify answers with page citations",
  "Compare & explore deeper insights",
];

const AUDIENCE_TIPS: Record<
  AudienceProfile,
  { label: string; tip: string; ctaHref: string; ctaLabel: string }
> = {
  student: {
    label: "Student Study Mode",
    tip: "Upload lecture notes or chapters, review the Document Outline, and quiz the AI Assistant for exam prep.",
    ctaHref: "library",
    ctaLabel: "Open Study Library",
  },
  corporate: {
    label: "Corporate Analyst Mode",
    tip: "Upload reports or Excel sheets, generate charts in Data Studio, and export brief PDFs for your team.",
    ctaHref: "data-studio",
    ctaLabel: "Explore Data Studio",
  },
  researcher: {
    label: "Researcher Mode",
    tip: "Ask about study objectives, methodologies, findings, and limitations, or compare papers side by side.",
    ctaHref: "compare",
    ctaLabel: "Compare Documents",
  },
};

function humanizeStatus(status: string): string {
  switch (status) {
    case "completed":
    case "succeeded":
      return "Ready";
    case "completed_with_warnings":
    case "partial_success":
      return "Ready (with notes)";
    case "processing":
    case "running":
    case "queued":
      return "Reading document...";
    case "failed":
      return "Needs attention";
    default:
      return "Updated";
  }
}

export default function DashboardPage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;
  const router = useRouter();
  const {
    audience,
    setAudience,
    onboardingDismissed,
    setOnboardingDismissed,
  } = useAppPreferences();

  const [overview, setOverview] = useState<WorkspaceOverview | null>(null);
  const [authConfig, setAuthConfig] = useState<AuthConfigResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [access, setAccess] = useState<AccessContext | null>(null);
  const [tasks, setTasks] = useState<CollaborationTaskItem[]>([]);

  const loadOverview = useCallback(async () => {
    try {
      const [data, cfg, ctxData, taskData] = await Promise.all([
        apiRequest<WorkspaceOverview>(`/api/v1/workspaces/${workspaceId}`),
        apiRequest<AuthConfigResponse>("/api/v1/auth/config").catch(() => null),
        apiRequest<AccessContext>(`/api/v1/workspaces/${workspaceId}/access-context`),
        apiRequest<CollaborationTaskItem[]>(
          `/api/v1/workspaces/${workspaceId}/tasks`,
        ),
      ]);
      setOverview(data);
      if (cfg) setAuthConfig(cfg);
      if (ctxData) setAccess(ctxData);
      if (taskData) setTasks(Array.isArray(taskData) ? taskData : []);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load home view.");
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  const handleUploadComplete = async (res: {
    document: { id: string; title: string };
    version: { page_count: number };
  }) => {
    setUploadSuccess(
      `"${res.document.title}" is ready (${res.version.page_count} page${res.version.page_count === 1 ? "" : "s"}).`,
    );
    await loadOverview();
    router.push(`/w/${workspaceId}/library/${res.document.id}`);
  };

  const docCount = overview?.stats.documents ?? 0;
  const latestDoc = overview?.recent_documents[0];
  const audienceGuide = AUDIENCE_TIPS[audience];

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="Home"
      subtitle="Upload files, review summaries, and verify answers"
    >
      {error && <AlertBanner tone="error" message={error} />}
      {uploadSuccess && <AlertBanner tone="success" message={uploadSuccess} />}

      {/* Welcome & Primary Actions */}
      <section className="mb-6 rounded-2xl border border-border-subtle bg-surface p-6 shadow-card sm:p-7">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
          <div className="max-w-2xl space-y-2">
            <h2 className="text-2xl font-semibold tracking-tight text-ink">
              Welcome to {overview?.workspace.name ?? "Synaptix"}
            </h2>
            <p className="text-sm leading-relaxed text-ink-secondary">
              {docCount === 0
                ? "Start by uploading a document. Synaptix reads the structure, builds a summary, and answers questions with verified page citations."
                : latestDoc
                  ? `You have ${docCount} document${docCount === 1 ? "" : "s"} ready. Open "${latestDoc.title}" to inspect its summary or ask your AI Assistant.`
                  : "Upload a document or ask your AI Assistant across your library."}
            </p>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-3">
            <Link
              href={`/w/${workspaceId}/library`}
              className="inline-flex items-center gap-2 rounded-[10px] border border-border-strong bg-surface px-4 py-2.5 text-sm font-semibold text-ink hover:bg-surface-elevated"
            >
              <BookOpen className="h-4 w-4 text-accent" />
              <span>My Documents</span>
            </Link>

            <Link
              href={`/w/${workspaceId}/assistant`}
              className="inline-flex items-center gap-2 rounded-[10px] bg-accent px-5 py-2.5 text-sm font-semibold text-accent-ink shadow-card transition hover:opacity-95"
            >
              <MessageSquareText className="h-4 w-4" />
              <span>Ask Your Documents</span>
            </Link>
          </div>
        </div>

      {/* Role-aware overview: roles, permissions and active work */}
      {access && (
        <section className="mb-6 rounded-2xl border border-border-subtle bg-surface p-6 shadow-card">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="mb-1 flex flex-wrap items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-accent" />
                <h2 className="text-sm font-semibold text-ink">Your role-aware workspace</h2>
                <span className="rounded-full border border-border-subtle bg-canvas px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-accent">
                  {overview?.workspace.workspace_type ?? "research"}
                </span>
              </div>
              <p className="text-xs text-ink-secondary">
                You have {access.my_assigned_roles.length} assigned role
                {access.my_assigned_roles.length === 1 ? "" : "s"}. Titles and seniority never
                grant document access on their own; roles and permissions do.
              </p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {access.my_assigned_roles.length === 0 ? (
                  <span className="text-[11px] text-ink-muted">Default membership only.</span>
                ) : (
                  access.my_assigned_roles.map((role) => (
                    <span
                      key={role.id}
                      className="rounded-full border border-border-subtle bg-canvas px-2.5 py-0.5 text-[11px] font-medium text-ink-secondary"
                    >
                      {role.name}
                      {role.permissions.length > 0 && (
                        <span className="ml-1 font-mono text-[10px] text-ink-muted">
                          ({role.permissions.length} perms)
                        </span>
                      )}
                    </span>
                  ))
                )}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link
                href={`/w/${workspaceId}/governance`}
                className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-3 py-2 text-xs font-semibold text-ink hover:bg-surface-elevated"
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                <span>Manage organisation and roles</span>
              </Link>
              <Link
                href={`/w/${workspaceId}/collaboration`}
                className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs font-semibold text-ink-secondary hover:border-border-strong"
              >
                <Users className="h-3.5 w-3.5" />
                <span>Collaboration</span>
              </Link>
            </div>
          </div>
          <div className="mt-4 grid gap-3 lg:grid-cols-3">
            <div className="rounded-xl border border-border-subtle bg-canvas/60 p-3">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                Effective permissions
              </p>
              <p className="mt-1 text-xs font-semibold text-ink">{access.permissions.length}</p>
              <div className="mt-2 flex max-h-28 flex-wrap gap-1 overflow-y-auto">
                {access.permissions.map((permission) => (
                  <span
                    key={permission}
                    className="rounded-md bg-surface px-1.5 py-0.5 font-mono text-[10px] text-ink-secondary"
                  >
                    {permission}
                  </span>
                ))}
              </div>
            </div>
            <div className="rounded-xl border border-border-subtle bg-canvas/60 p-3">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                Your assignments
              </p>
              <ul className="mt-1 space-y-1 text-[11px] text-ink-secondary">
                {access.my_assignments.slice(0, 4).map((assignment) => (
                  <li key={assignment.id}>
                    <span className="font-medium text-ink">{assignment.role_name}</span>
                    {assignment.department_name ? " - " + assignment.department_name : ""}
                    {assignment.team_name ? " - " + assignment.team_name : ""}
                    {!assignment.is_active && " - inactive"}
                  </li>
                ))}
                {access.my_assignments.length === 0 && (
                  <li className="text-ink-muted">None.</li>
                )}
              </ul>
            </div>
            <div className="rounded-xl border border-border-subtle bg-canvas/60 p-3">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                In-progress work
              </p>
              <ul className="mt-1 space-y-1 text-[11px] text-ink-secondary">
                {tasks
                  .filter((task) => task.status !== "approved" && task.status !== "completed")
                  .slice(0, 4)
                  .map((task) => (
                    <li key={task.id}>
                      <span className="font-medium text-ink">{task.title}</span>
                      <span className="text-[10px] uppercase tracking-wider">
                        {" "}
                        {task.status.replace(/_/g, " ")}
                      </span>
                    </li>
                  ))}
                {tasks.filter((task) => task.status !== "approved" && task.status !== "completed")
                  .length === 0 && (
                  <li className="text-ink-muted">Nothing in flight.</li>
                )}
              </ul>
            </div>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {[
              ["documents.view", "View documents"],
              ["documents.approve", "Approve documents"],
              ["reports.export", "Export reports"],
              ["tasks.review", "Review tasks"],
              ["roles.manage", "Manage roles"],
              ["settings.manage", "Manage settings"],
            ]
              .filter(([permission]) => access.permissions.includes(permission))
              .slice(0, 3)
              .map(([permission, label]) => {
                let href = `/w/${workspaceId}/library`;
                if (permission === "roles.manage") {
                  href = `/w/${workspaceId}/governance`;
                } else if (permission === "settings.manage") {
                  href = `/w/${workspaceId}/settings`;
                } else if (permission === "documents.approve") {
                  href = `/w/${workspaceId}/collaboration`;
                }
                return (
                  <Link
                    key={permission}
                    href={href}
                    className="rounded-lg bg-canvas px-2.5 py-1.5 text-[11px] font-semibold text-ink-secondary hover:bg-canvas/70"
                  >
                    {label}
                  </Link>
                );
              })}
          </div>
        </section>
      )}

      <div className="mt-5">
          <UploadDropzone
            workspaceId={workspaceId}
            maxUploadBytes={authConfig?.max_upload_bytes}
            compact
            onSuccess={handleUploadComplete}
          />
        </div>
      </section>

      {/* Non-intrusive Dismissible First-Time Onboarding + Audience Tips */}
      {!onboardingDismissed ? (
        <section className="mb-6 rounded-2xl border border-border-subtle bg-surface p-6 shadow-card">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-ink">
                How Synaptix Works
              </h2>
              <p className="text-xs text-ink-muted">
                Six simple steps from upload to verified insights. You can
                revisit this anytime in Settings or User Guide.
              </p>
            </div>

            <div className="flex items-center gap-2">
              <Link
                href={`/w/${workspaceId}/guide`}
                className="inline-flex items-center gap-1 rounded-[10px] border border-border-subtle bg-canvas px-3 py-1.5 text-xs font-medium text-accent hover:border-border-strong"
              >
                <HelpCircle className="h-3.5 w-3.5" />
                <span>Full Guide</span>
              </Link>
              <button
                type="button"
                onClick={() => setOnboardingDismissed(true)}
                aria-label="Dismiss welcome guide"
                className="inline-flex items-center gap-1 rounded-[10px] border border-border-subtle px-2.5 py-1.5 text-xs text-ink-muted hover:text-ink"
              >
                <X className="h-3.5 w-3.5" />
                <span>Skip</span>
              </button>
            </div>
          </div>

          <ol className="mb-5 grid gap-2 sm:grid-cols-2 lg:grid-cols-6">
            {ONBOARDING_STEPS.map((label, i) => (
              <li
                key={label}
                className="flex items-start gap-2 rounded-xl bg-canvas/70 px-3 py-2.5 text-xs"
              >
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-surface-elevated font-semibold text-accent">
                  {i + 1}
                </span>
                <span className="leading-snug text-ink-secondary">{label}</span>
              </li>
            ))}
          </ol>

          {/* Audience Preset Selector */}
          <div className="flex flex-col justify-between gap-3 rounded-xl bg-canvas/60 px-4 py-3 sm:flex-row sm:items-center">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-semibold text-ink-muted">
                Tailor tips for:
              </span>
              {(
                [
                  { id: "student", label: "Student", icon: GraduationCap },
                  { id: "corporate", label: "Corporate", icon: Briefcase },
                  { id: "researcher", label: "Researcher", icon: Microscope },
                ] as const
              ).map((item) => {
                const Icon = item.icon;
                const active = audience === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setAudience(item.id)}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium transition ${
                      active
                        ? "bg-accent text-accent-ink"
                        : "bg-surface text-ink-secondary hover:text-ink"
                    }`}
                  >
                    <Icon className="h-3 w-3" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
            <p className="text-xs text-ink-secondary">
              {audienceGuide.tip}{" "}
              <Link
                href={`/w/${workspaceId}/${audienceGuide.ctaHref}`}
                className="font-semibold text-accent hover:underline"
              >
                {audienceGuide.ctaLabel} →
              </Link>
            </p>
          </div>
        </section>
      ) : null}

      {/* Useful Statistics with Helpful Info Tooltips */}
      <section className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          {
            label: "Documents",
            value: overview?.stats.documents ?? 0,
            icon: FileText,
            href: `/w/${workspaceId}/library`,
            help: "Total active files uploaded to this workspace (PDF, Word, Markdown, Text, CSV, or Excel).",
          },
          {
            label: "Extracted Tables",
            value:
              (overview?.stats.tables ?? 0) + (overview?.stats.datasets ?? 0),
            icon: BarChart3,
            href: `/w/${workspaceId}/data-studio`,
            help: "Structured tables and spreadsheets available to chart and analyze in Data Studio.",
          },
          {
            label: "Conversations",
            value: overview?.stats.conversations ?? 0,
            icon: MessageSquareText,
            href: `/w/${workspaceId}/assistant`,
            help: "Saved research Q&A threads with clickable source citations in the AI Assistant.",
          },
          {
            label: "Insights & Reports",
            value:
              (overview?.stats.analyses ?? 0) + (overview?.stats.exports ?? 0),
            icon: Lightbulb,
            href: `/w/${workspaceId}/insights`,
            help: "Generated workspace summaries, comparisons, and downloadable PDF or Markdown reports.",
          },
        ].map((stat) => {
          const Icon = stat.icon;
          return (
            <div
              key={stat.label}
              className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card transition hover:border-border-strong"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1">
                  <span className="text-xs font-medium text-ink-muted">
                    {stat.label}
                  </span>
                  <InfoTooltip label={stat.label} explanation={stat.help} />
                </div>
                <Icon className="h-4 w-4 text-accent" />
              </div>
              <Link
                href={stat.href}
                className="mt-2 block text-2xl font-semibold text-ink hover:text-accent"
              >
                {loading ? "—" : stat.value}
              </Link>
            </div>
          );
        })}
      </section>

      {/* Recent Documents & Activity */}
      <section className="grid gap-6 lg:grid-cols-12">
        <div className="min-w-0 rounded-2xl border border-border-subtle bg-surface p-6 shadow-card lg:col-span-7">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-1.5">
              <h2 className="text-base font-semibold text-ink">
                Recent Documents
              </h2>
              <InfoTooltip
                label="Document Status"
                explanation="'Ready' means Synaptix has finished reading the document and extracted its summary, outline, and tables."
              />
            </div>
            <Link
              href={`/w/${workspaceId}/library`}
              className="inline-flex items-center gap-1 text-xs font-semibold text-accent hover:underline"
            >
              <span>View all</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          {overview && overview.recent_documents.length > 0 ? (
            <ul className="divide-y divide-border-subtle">
              {overview.recent_documents.map((doc) => (
                <li
                  key={doc.id}
                  className="flex items-center justify-between gap-3 py-3.5"
                >
                  <div className="min-w-0 flex-1">
                    <Link
                      href={`/w/${workspaceId}/library/${doc.id}`}
                      className="flex min-w-0 items-center gap-2 text-sm font-semibold text-ink hover:text-accent"
                    >
                      <BookOpen className="h-4 w-4 shrink-0 text-accent" />
                      <span className="truncate">{doc.title}</span>
                    </Link>
                    <p className="mt-0.5 text-xs text-ink-muted">
                      {doc.page_count ?? 1} page
                      {(doc.page_count ?? 1) === 1 ? "" : "s"} ·{" "}
                      {(doc.byte_size / 1024).toFixed(1)} KB
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <span className="inline-flex items-center gap-1 rounded-full bg-surface-elevated px-2.5 py-0.5 text-[11px] font-medium text-ink-secondary">
                      <CheckCircle2 className="h-3 w-3 text-accent" />
                      <span>{humanizeStatus(doc.parse_status)}</span>
                    </span>
                    <Link
                      href={`/w/${workspaceId}/library/${doc.id}`}
                      className="text-xs font-semibold text-accent hover:underline"
                    >
                      Open
                    </Link>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <div className="rounded-xl bg-canvas/70 p-8 text-center">
              <FileText className="mx-auto mb-2 h-6 w-6 text-accent" />
              <p className="text-sm font-medium text-ink">
                No documents uploaded yet
              </p>
              <p className="mt-1 text-xs text-ink-muted">
                Click “Upload Document” above to generate your first summary and
                start asking questions.
              </p>
            </div>
          )}
        </div>

        <div className="min-w-0 rounded-2xl border border-border-subtle bg-surface p-6 shadow-card lg:col-span-5">
          <h2 className="mb-4 text-base font-semibold text-ink">
            Recent Activity
          </h2>
          {overview && overview.recent_documents.length > 0 ? (
            <ul className="divide-y divide-border-subtle">
              {overview.recent_documents.map((doc) => (
                <li key={doc.id} className="flex items-start gap-3 py-3">
                  <Clock className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-xs font-semibold text-ink">
                      {doc.title}
                    </p>
                    <p className="mt-0.5 text-xs text-ink-muted">
                      {humanizeStatus(doc.parse_status)} ·{" "}
                      {new Date(doc.created_at).toLocaleDateString()}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="py-4 text-xs text-ink-muted">
              Recent document activity will appear here automatically.
            </p>
          )}
        </div>
      </section>
    </WorkspaceShell>
  );
}
