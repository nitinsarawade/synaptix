"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ComponentType, useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  Briefcase,
  GraduationCap,
  LayoutDashboard,
  MessageSquareText,
  Microscope,
  Moon,
  Plus,
  Sun,
  Users,
} from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import {
  type AuthUser,
  type WorkspaceSummary,
  type WorkspaceType,
  apiRequest,
  getStoredToken,
  setStoredSession,
} from "@/lib/api";
import { useAppPreferences } from "@/lib/theme";

type IconType = ComponentType<{ className?: string }>;

interface ExperienceConfig {
  label: string;
  title: string;
  eyebrow: string;
  description: string;
  icon: IconType;
  features: string[];
  exampleRoles: string[];
}

export const EXPERIENCE_CONFIG: Record<WorkspaceType, ExperienceConfig> = {
  education: {
    label: "Education",
    title: "Education Intelligence",
    eyebrow: "Learning, teaching and academic leadership",
    description:
      "Role-aware institution workspaces for administrators, academic leaders, faculty, teachers, teaching assistants and students. Each role sees relevant tools and permitted materials only.",
    icon: GraduationCap,
    features: [
      "Learning materials, summaries and study assistant for students",
      "Lesson resources, question banks and material review for faculty",
      "Department-level resources and reporting for academic leaders",
      "Institution configuration, role management and auditing for administrators",
    ],
    exampleRoles: [
      "Institution Administrator",
      "Principal",
      "Dean",
      "Department Head",
      "Teacher",
      "Student",
      "Academic Coordinator",
      "Custom institutional roles",
    ],
  },
  business: {
    label: "Business",
    title: "Business Intelligence",
    eyebrow: "Organisations, departments, approvals and policies",
    description:
      "One business workspace with specialised contexts for owners, executives, HR, finance, legal, IT, operations, managers and employees — with configurable departments, reporting lines and permissions.",
    icon: Briefcase,
    features: [
      "Executive oversight, reports and policy governance",
      "Department documents, team assistant and approvals",
      "HR policies, onboarding and lifecycle tracking",
      "Finance, legal, compliance, IT/operations and employee contexts",
      "Business-mode AI grounded only in published effective policies",
    ],
    exampleRoles: [
      "Workspace Owner",
      "CEO / COO / CTO / CFO",
      "Director / Department Head",
      "HR Director / HR Specialist",
      "Finance Manager / Legal Officer",
      "Manager / Team Leader",
      "Employee / Auditor",
      "Custom organisational roles",
    ],
  },
  research: {
    label: "Research",
    title: "Research Intelligence",
    eyebrow: "Labs, projects, literature and evidence",
    description:
      "Research workspaces for directors, principal investigators, research leads, scientists, postdocs, PhD scholars, assistants, analysts and librarians — organised by actual project membership, not job title alone.",
    icon: Microscope,
    features: [
      "Project oversight, permissions and progress summaries",
      "Literature analysis, methodology review and multi-paper comparison",
      "Evidence-linked question answering across permitted papers",
      "Project-based collaboration, review and approval handoffs",
      "Research integrity and citation support for scholars",
    ],
    exampleRoles: [
      "Research Director",
      "Principal Investigator",
      "Research Lead",
      "Senior Researcher",
      "Research Scientist",
      "Postdoctoral Researcher",
      "PhD Scholar",
      "Research Assistant",
      "Data Analyst",
      "Custom research roles",
    ],
  },
};

const EXPERIENCE_ORDER: WorkspaceType[] = ["education", "business", "research"];

function workspaceTypeOf(ws: WorkspaceSummary): WorkspaceType {
  return ws.workspace_type ?? "research";
}

function isWorkspaceType(value: string | undefined): value is WorkspaceType {
  return value === "education" || value === "business" || value === "research";
}

export function ExperienceHub({ experience }: { experience: WorkspaceType }) {
  const router = useRouter();
  const { resolvedTheme, setThemeMode } = useAppPreferences();
  const config = EXPERIENCE_CONFIG[experience];
  const Icon = config.icon;

  const [user, setUser] = useState<AuthUser | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [newName, setNewName] = useState(
    experience === "business"
      ? "My Organisation"
      : experience === "education"
        ? "My Institution"
        : "My Research Lab",
  );

  const load = useCallback(async () => {
    try {
      const res = await apiRequest<{
        user: AuthUser;
        workspaces: WorkspaceSummary[];
      }>("/api/v1/auth/me");
      setUser(res.user);
      setWorkspaces(res.workspaces);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load workspaces.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!getStoredToken()) {
      router.replace("/");
      return;
    }
    void load();
  }, [load, router]);

  const createWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (newName.trim().length < 2) return;
    setBusy(true);
    setError(null);
    try {
      const created = await apiRequest<WorkspaceSummary>("/api/v1/workspaces", {
        method: "POST",
        body: JSON.stringify({ name: newName.trim(), workspace_type: experience }),
      });
      const token = getStoredToken();
      if (token) {
        setStoredSession(token, created.id, true);
      }
      router.push(`/w/${created.id}/dashboard`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create workspace.");
    } finally {
      setBusy(false);
    }
  };

  const matching = workspaces.filter((ws) => workspaceTypeOf(ws) === experience);
  const others = workspaces.filter((ws) => workspaceTypeOf(ws) !== experience);
  const countByType = (type: WorkspaceType) =>
    workspaces.filter((ws) => workspaceTypeOf(ws) === type).length;

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <header className="border-b border-border-subtle bg-surface">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-[10px] bg-navy text-xs font-semibold text-navy-ink">
              S
            </span>
            <span className="text-base font-semibold tracking-tight text-ink">Synaptix</span>
          </Link>
          <nav aria-label="Primary experiences" className="flex flex-wrap items-center gap-1.5">
            {EXPERIENCE_ORDER.map((type) => {
              const itemConfig = EXPERIENCE_CONFIG[type];
              const TabIcon = itemConfig.icon;
              const active = type === experience;
              return (
                <Link
                  key={type}
                  href={`/${type}`}
                  aria-current={active ? "page" : undefined}
                  className={`inline-flex items-center gap-1.5 rounded-[10px] border px-3 py-1.5 text-xs font-semibold transition ${
                    active
                      ? "border-accent bg-accent text-accent-ink"
                      : "border-border-subtle bg-canvas text-ink-secondary hover:border-border-strong hover:text-ink"
                  }`}
                >
                  <TabIcon className="h-3.5 w-3.5" />
                  <span>{itemConfig.label}</span>
                </Link>
              );
            })}
          </nav>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setThemeMode(resolvedTheme === "light" ? "dark" : "light")}
              aria-label={`Switch to ${resolvedTheme === "light" ? "dark" : "light"} mode`}
              className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs font-medium text-ink-secondary hover:border-border-strong"
            >
              {resolvedTheme === "light" ? (
                <>
                  <Moon className="h-3.5 w-3.5" />
                  <span>Dark</span>
                </>
              ) : (
                <>
                  <Sun className="h-3.5 w-3.5 text-accent" />
                  <span>Light</span>
                </>
              )}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-8 px-4 py-8 sm:px-6 lg:py-12">
        <section className="rounded-2xl border border-border-subtle bg-surface p-6 shadow-card sm:p-8">
          <div className="flex flex-col gap-6 lg:flex-row lg:items-start lg:justify-between">
            <div className="max-w-3xl">
              <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-border-subtle bg-canvas px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-accent">
                <Icon className="h-3.5 w-3.5" />
                <span>{config.eyebrow}</span>
              </div>
              <h1 className="text-3xl font-semibold tracking-tight text-ink sm:text-4xl">
                {config.title}
              </h1>
              <p className="mt-3 text-sm leading-relaxed text-ink-secondary">
                {config.description}
              </p>
              {user && (
                <p className="mt-3 text-xs text-ink-muted">
                  Signed in as <span className="font-semibold text-ink">{user.full_name}</span> (
                  {user.email}). Your navigation and actions follow your assigned roles and
                  permissions in each workspace.
                </p>
              )}
            </div>
            <div className="rounded-2xl border border-border-subtle bg-canvas/70 p-4 lg:w-80">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                Typical positions
              </h2>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {config.exampleRoles.map((role) => (
                  <span
                    key={role}
                    className="rounded-full border border-border-subtle bg-surface px-2.5 py-0.5 text-[11px] font-medium text-ink-secondary"
                  >
                    {role}
                  </span>
                ))}
              </div>
              <p className="mt-3 text-[11px] leading-relaxed text-ink-muted">
                Titles are examples only. Administrators can add custom roles, departments, teams,
                projects, job titles and reporting relationships.
              </p>
            </div>
          </div>
          <ul className="mt-6 grid gap-2 text-xs text-ink-secondary sm:grid-cols-2">
            {config.features.map((feature) => (
              <li key={feature} className="rounded-xl bg-canvas/60 px-3 py-2">
                • {feature}
              </li>
            ))}
          </ul>
        </section>

        {error && <AlertBanner tone="error" message={error} />}

        <section>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-ink">
              Your {config.label.toLowerCase()} workspaces
            </h2>
            <span className="text-xs text-ink-muted">
              {matching.length} of {workspaces.length} workspace{workspaces.length === 1 ? "" : "s"}
            </span>
          </div>

          {loading ? (
            <p className="text-xs text-ink-muted">Loading your workspaces...</p>
          ) : matching.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border-strong bg-surface p-6 shadow-card">
              <h3 className="text-sm font-semibold text-ink">
                You do not have a {config.label.toLowerCase()} workspace yet
              </h3>
              <p className="mt-1 text-xs text-ink-muted">
                Create one now. Predefined roles for this experience are added automatically, and
                you can create custom roles and organisational units inside it.
              </p>
              <form onSubmit={(e) => void createWorkspace(e)} className="mt-4 flex flex-wrap gap-2">
                <label htmlFor="new-experience-workspace" className="sr-only">
                  New workspace name
                </label>
                <input
                  id="new-experience-workspace"
                  type="text"
                  required
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  className="min-w-[240px] flex-1 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
                />
                <button
                  type="submit"
                  disabled={busy || newName.trim().length < 2}
                  className="inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-4 py-2 text-xs font-semibold text-accent-ink hover:opacity-95 disabled:opacity-50"
                >
                  <Plus className="h-4 w-4" />
                  <span>Create {config.label} workspace</span>
                </button>
              </form>
            </div>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              {matching.map((ws) => (
                <article
                  key={ws.id}
                  className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 className="text-base font-semibold text-ink">{ws.name}</h3>
                      <p className="mt-0.5 text-xs text-ink-muted">
                        {config.title} · Legacy membership: {ws.role}
                      </p>
                    </div>
                    <span className="rounded-full border border-border-subtle bg-canvas px-2.5 py-0.5 text-[11px] font-medium text-ink-secondary">
                      {ws.role}
                    </span>
                  </div>
                  <div className="mt-3">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                      Assigned roles
                    </p>
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {(ws.assigned_roles && ws.assigned_roles.length > 0
                        ? ws.assigned_roles
                        : ["No additional roles assigned"]
                      ).map((role) => (
                        <span
                          key={role}
                          className="rounded-full border border-border-subtle bg-canvas px-2.5 py-0.5 text-[11px] font-medium text-ink-secondary"
                        >
                          {role}
                        </span>
                      ))}
                    </div>
                  </div>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <Link
                      href={`/w/${ws.id}/dashboard`}
                      className="inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-3 py-2 text-xs font-semibold text-accent-ink hover:opacity-95"
                    >
                      <LayoutDashboard className="h-3.5 w-3.5" />
                      <span>Open dashboard</span>
                    </Link>
                    <Link
                      href={`/w/${ws.id}/assistant`}
                      className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs font-semibold text-ink-secondary hover:border-border-strong hover:text-ink"
                    >
                      <MessageSquareText className="h-3.5 w-3.5" />
                      <span>Assistant</span>
                    </Link>
                    <Link
                      href={`/w/${ws.id}/collaboration`}
                      className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs font-semibold text-ink-secondary hover:border-border-strong hover:text-ink"
                    >
                      <Users className="h-3.5 w-3.5" />
                      <span>Collaboration</span>
                    </Link>
                    <Link
                      href={`/w/${ws.id}/governance`}
                      className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs font-semibold text-ink-secondary hover:border-border-strong hover:text-ink"
                    >
                      <BookOpen className="h-3.5 w-3.5" />
                      <span>Roles &amp; organisation</span>
                    </Link>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        {others.length > 0 && (
          <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
            <h2 className="text-sm font-semibold text-ink">Your other workspaces</h2>
            <p className="mt-1 text-xs text-ink-muted">
              Each workspace type has its own dashboard and navigation. Switch at any time without
              signing out.
            </p>
            <ul className="mt-3 divide-y divide-border-subtle">
              {others.map((ws) => {
                const type = workspaceTypeOf(ws);
                return (
                  <li key={ws.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                    <div>
                      <p className="text-sm font-semibold text-ink">{ws.name}</p>
                      <p className="text-xs text-ink-muted">
                        {EXPERIENCE_CONFIG[type].label} · {ws.role}
                        {ws.assigned_roles && ws.assigned_roles.length > 0
                          ? ` · ${ws.assigned_roles.join(", ")}`
                          : ""}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Link
                        href={`/${type}`}
                        className="inline-flex items-center gap-1 rounded-[10px] border border-border-subtle bg-canvas px-3 py-1.5 text-xs font-semibold text-ink-secondary hover:border-border-strong hover:text-ink"
                      >
                        <span>{EXPERIENCE_CONFIG[type].label} hub</span>
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                      <Link
                        href={`/w/${ws.id}/dashboard`}
                        className="inline-flex items-center gap-1 rounded-[10px] bg-accent px-3 py-1.5 text-xs font-semibold text-accent-ink hover:opacity-95"
                      >
                        <span>Open</span>
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    </div>
                  </li>
                );
              })}
            </ul>
          </section>
        )}

        <p className="text-center text-[11px] text-ink-muted">
          Workspace type counts:{" "}
          {EXPERIENCE_ORDER.map((type) => (
            <span key={type} className="mr-3">
              {EXPERIENCE_CONFIG[type].label}: {countByType(type)}
            </span>
          ))}
        </p>
      </main>
    </div>
  );
}

export function ExperiencePage({ experience }: { experience: WorkspaceType }) {
  if (!isWorkspaceType(experience)) return null;
  return <ExperienceHub experience={experience} />;
}
