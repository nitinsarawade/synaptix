"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";
import {
  BarChart3,
  BookOpen,
  Briefcase,
  Building2,
  ChevronDown,
  ChevronRight,
  CreditCard,
  FileDown,
  GitCompare,
  GraduationCap,
  HelpCircle,
  Home,
  Lightbulb,
  LogOut,
  Menu,
  MessageSquareText,
  Microscope,
  Moon,
  Network,
  Settings,
  ShieldCheck,
  Sun,
  Users,
  Workflow,
  X,
} from "lucide-react";

import {
  type AccessContext,
  type WorkspaceSummary,
  type WorkspaceType,
  apiRequest,
  clearStoredSession,
  getStoredToken,
} from "@/lib/api";
import { useAppPreferences } from "@/lib/theme";

interface WorkspaceShellProps {
  workspaceId: string;
  children: ReactNode;
  title?: string;
  subtitle?: string;
}

export function WorkspaceShell({
  workspaceId,
  children,
  title,
  subtitle,
}: WorkspaceShellProps) {
  const pathname = usePathname();
  const router = useRouter();
  const { resolvedTheme, setThemeMode } = useAppPreferences();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [userEmail, setUserEmail] = useState<string>("");
  const [access, setAccess] = useState<AccessContext | null>(null);
  const [workContextId, setWorkContextId] = useState<string>("");

  useEffect(() => {
    apiRequest<AccessContext>(`/api/v1/workspaces/${workspaceId}/access-context`)
      .then((ctx) => {
        setAccess(ctx);
        const saved = window.localStorage.getItem(`synaptix_work_context_${workspaceId}`);
        if (saved && ctx.my_assignments.some((assignment) => assignment.id === saved)) {
          setWorkContextId(saved);
        }
      })
      .catch(() => setAccess(null));
  }, [workspaceId]);

  useEffect(() => {
    const secondarySuffixes = [
      "/compare",
      "/data-studio",
      "/workflows",
      "/graph",
      "/exports",
      "/pricing",
      "/guide",
      "/settings",
      "/governance",
    ];
    if (secondarySuffixes.some((suffix) => pathname.includes(suffix))) {
      setMoreOpen(true);
    }
  }, [pathname]);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      router.replace("/");
      return;
    }
    apiRequest<{
      user: { email: string };
      workspaces: WorkspaceSummary[];
    }>("/api/v1/auth/me")
      .then((res) => {
        setUserEmail(res.user.email);
        setWorkspaces(res.workspaces);
      })
      .catch(() => {
        router.replace("/");
      });
  }, [router]);

  const toggleTheme = () => {
    setThemeMode(resolvedTheme === "light" ? "dark" : "light");
  };

  const handleLogout = async () => {
    try {
      await apiRequest("/api/v1/auth/logout", { method: "POST" });
    } catch {
      // Clear local session even if server session already expired
    }
    clearStoredSession();
    router.push("/");
  };

  const activeWorkspace = workspaces.find((w) => w.id === workspaceId);
  const workspaceType: WorkspaceType =
    activeWorkspace?.workspace_type ?? access?.workspace.workspace_type ?? "research";
  const can = (permission: string) => access?.permissions.includes(permission) ?? false;
  const activeWorkContext =
    access?.my_assignments.find((assignment) => assignment.id === workContextId) ?? null;

  const experienceLinks = [
    { type: "education" as const, label: "Education", icon: GraduationCap },
    { type: "business" as const, label: "Business", icon: Briefcase },
    { type: "research" as const, label: "Research", icon: Microscope },
  ];

  const primaryItems = [
    {
      label:
        workspaceType === "education"
          ? "Institution Home"
          : workspaceType === "business"
            ? "Organisation Home"
            : "Lab Home",
      href: `/w/${workspaceId}/dashboard`,
      icon: Home,
    },
    {
      label:
        workspaceType === "education"
          ? "Learning Library"
          : workspaceType === "business"
            ? "Company Documents"
            : "Research Library",
      href: `/w/${workspaceId}/library`,
      icon: BookOpen,
    },
    {
      label:
        workspaceType === "education"
          ? "Study Assistant"
          : workspaceType === "business"
            ? "Knowledge Assistant"
            : "Research Assistant",
      href: `/w/${workspaceId}/assistant`,
      icon: MessageSquareText,
    },
    ...(workspaceType === "business"
      ? [
          {
            label: "Policy Centre",
            href: `/w/${workspaceId}/policies`,
            icon: ShieldCheck,
          },
        ]
      : []),
    {
      label: "Collaboration",
      href: `/w/${workspaceId}/collaboration`,
      icon: Users,
    },
  ];

  const secondaryItems = [
    {
      label: "Roles & Organisation",
      href: `/w/${workspaceId}/governance`,
      icon: Building2,
    },
    ...(workspaceType !== "education"
      ? [
          {
            label: workspaceType === "research" ? "Compare Papers" : "Compare Documents",
            href: `/w/${workspaceId}/compare`,
            icon: GitCompare,
          },
        ]
      : []),
    {
      label: workspaceType === "education" ? "Learning Insights" : "Insights",
      href: `/w/${workspaceId}/insights`,
      icon: Lightbulb,
    },
    ...(workspaceType !== "education"
      ? [
          {
            label: "Data Studio",
            href: `/w/${workspaceId}/data-studio`,
            icon: BarChart3,
          },
          {
            label: workspaceType === "business" ? "Approval Workflows" : "Workflows",
            href: `/w/${workspaceId}/workflows`,
            icon: Workflow,
          },
          {
            label: "Knowledge Graph",
            href: `/w/${workspaceId}/graph`,
            icon: Network,
          },
        ]
      : []),
    {
      label: "Exports",
      href: `/w/${workspaceId}/exports`,
      icon: FileDown,
    },
    {
      label: "Plans & Usage",
      href: `/w/${workspaceId}/pricing`,
      icon: CreditCard,
    },
    {
      label: "User Guide",
      href: `/w/${workspaceId}/guide`,
      icon: HelpCircle,
    },
    ...(can("settings.manage")
      ? [
          {
            label: "Settings",
            href: `/w/${workspaceId}/settings`,
            icon: Settings,
          },
        ]
      : []),
  ];

  const isNavActive = (href: string) =>
    pathname === href ||
    (href.endsWith("/library") &&
      pathname.startsWith(`/w/${workspaceId}/library`));

  const renderLinks = (onNavigate?: () => void) => (
    <>
      <div className="mb-5">
        <p className="mb-1.5 px-1 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
          Experience
        </p>
        <div className="grid grid-cols-3 gap-1">
          {experienceLinks.map((item) => {
            const ItemIcon = item.icon;
            const active = workspaceType === item.type;
            return (
              <Link
                key={item.type}
                href={`/${item.type}`}
                onClick={onNavigate}
                aria-current={active ? "page" : undefined}
                className={`flex flex-col items-center gap-1 rounded-[10px] border px-1 py-1.5 text-[10px] font-semibold transition ${
                  active
                    ? "border-accent bg-accent/10 text-accent"
                    : "border-border-subtle bg-canvas text-ink-secondary hover:border-border-strong hover:text-ink"
                }`}
              >
                <ItemIcon className="h-3.5 w-3.5" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </div>
      </div>
      <div className="space-y-1.5">
        {primaryItems.map((item) => {
          const Icon = item.icon;
          const active = isNavActive(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onNavigate}
              className={`flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-colors ${
                active
                  ? "bg-accent text-accent-ink shadow-card"
                  : "text-ink hover:bg-surface-elevated"
              }`}
            >
              <Icon
                className={`h-4 w-4 shrink-0 ${active ? "text-accent-ink" : "text-ink-secondary"}`}
              />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </div>

      <div className="mt-6 border-t border-border-subtle pt-4">
        <button
          type="button"
          onClick={() => setMoreOpen((prev) => !prev)}
          aria-expanded={moreOpen}
          className="flex w-full items-center justify-between rounded-xl px-3.5 py-2 text-xs font-semibold uppercase tracking-wider text-ink-muted hover:bg-surface-elevated hover:text-ink"
        >
          <span>More Tools</span>
          {moreOpen ? (
            <ChevronDown className="h-3.5 w-3.5" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5" />
          )}
        </button>

        {moreOpen && (
          <div className="mt-1.5 space-y-1">
            {secondaryItems.map((item) => {
              const Icon = item.icon;
              const active = isNavActive(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onNavigate}
                  className={`flex items-center gap-3 rounded-xl px-3.5 py-2 text-sm font-medium transition-colors ${
                    active
                      ? "bg-surface-elevated text-accent"
                      : "text-ink-secondary hover:bg-surface-elevated hover:text-ink"
                  }`}
                >
                  <Icon
                    className={`h-4 w-4 shrink-0 ${active ? "text-accent" : "text-ink-muted"}`}
                  />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </div>
        )}
      </div>
    </>
  );

  return (
    <div className="flex min-h-screen bg-canvas text-ink">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-border-subtle bg-surface md:flex">
        <div className="flex h-16 items-center justify-between border-b border-border-subtle bg-navy px-5 text-navy-ink">
          <Link
            href={`/w/${workspaceId}/dashboard`}
            className="flex items-center gap-2.5 text-base font-semibold tracking-tight text-navy-ink"
          >
            <span className="flex h-7 w-7 items-center justify-center rounded-[10px] bg-accent text-xs font-semibold text-accent-ink">
              S
            </span>
            <span>Synaptix</span>
          </Link>
          <Link
            href={`/w/${workspaceId}/guide`}
            title="Open User Guide"
            className="rounded-lg p-1.5 opacity-80 transition hover:opacity-100"
          >
            <HelpCircle className="h-4 w-4" />
          </Link>
        </div>

        <div className="border-b border-border-subtle px-4 py-3">
          <label
            htmlFor="ws-switcher"
            className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-ink-muted"
          >
            Workspace
          </label>
          <select
            id="ws-switcher"
            value={workspaceId}
            onChange={(e) => router.push(`/w/${e.target.value}/dashboard`)}
            className="w-full rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs font-medium text-ink"
          >
            {workspaces.length === 0 ? (
              <option value={workspaceId}>My Workspace</option>
            ) : (
              workspaces.map((ws) => (
                <option key={ws.id} value={ws.id}>
                  {ws.name}
                </option>
              ))
            )}
          </select>
          {access && (
            <div className="mt-3">
              <p className="text-[11px] leading-snug text-ink-muted">
                Roles:{" "}
                <span className="font-medium text-ink-secondary">
                  {access.my_assigned_roles.length > 0
                    ? access.my_assigned_roles.map((role) => role.name).join(", ")
                    : "Default membership only"}
                </span>
              </p>
              {access.my_assignments.length > 0 && (
                <div className="mt-2">
                  <label
                    htmlFor="work-context-switcher"
                    className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-ink-muted"
                  >
                    Work context
                  </label>
                  <select
                    id="work-context-switcher"
                    value={workContextId}
                    onChange={(e) => {
                      setWorkContextId(e.target.value);
                      window.localStorage.setItem(
                        `synaptix_work_context_${workspaceId}`,
                        e.target.value,
                      );
                    }}
                    className="w-full rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs font-medium text-ink"
                  >
                    <option value="">All my assigned roles</option>
                    {access.my_assignments.map((assignment) => (
                      <option key={assignment.id} value={assignment.id}>
                        {assignment.role_name}
                        {assignment.department_name ? ` · ${assignment.department_name}` : ""}
                        {assignment.team_name ? ` · ${assignment.team_name}` : ""}
                        {!assignment.is_active ? " (inactive)" : ""}
                      </option>
                    ))}
                  </select>
                  {activeWorkContext && (
                    <p className="mt-1 text-[11px] leading-snug text-ink-muted">
                      {activeWorkContext.job_title_name
                        ? `Title: ${activeWorkContext.job_title_name}`
                        : "No job title"}
                      {activeWorkContext.manager_name
                        ? ` · Manager: ${activeWorkContext.manager_name}`
                        : ""}
                    </p>
                  )}
                </div>
              )}
            </div>
          )}
        </div>

        <nav
          aria-label="Primary navigation"
          className="flex-1 overflow-y-auto px-3 py-4"
        >
          {renderLinks()}
        </nav>

        <div className="space-y-3 border-t border-border-subtle p-4">
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={`Switch to ${resolvedTheme === "light" ? "dark" : "light"} mode`}
              className="flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs font-medium text-ink-secondary hover:border-border-strong hover:text-ink"
            >
              {resolvedTheme === "light" ? (
                <>
                  <Moon className="h-3.5 w-3.5 text-ink-secondary" />
                  <span>Dark</span>
                </>
              ) : (
                <>
                  <Sun className="h-3.5 w-3.5 text-accent" />
                  <span>Light</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={handleLogout}
              className="flex items-center gap-1.5 rounded-[10px] border border-border-subtle px-2.5 py-1.5 text-xs font-medium text-ink-muted hover:border-border-strong hover:text-ink"
              title="Sign out"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Sign out</span>
            </button>
          </div>
          {userEmail && (
            <p className="truncate text-xs text-ink-muted" title={userEmail}>
              {userEmail}
            </p>
          )}
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/50"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-10 flex w-72 flex-col border-r border-border-subtle bg-surface shadow-panel">
            <div className="flex h-16 items-center justify-between border-b border-border-subtle bg-navy px-5 text-navy-ink">
              <span className="font-semibold text-navy-ink">Synaptix</span>
              <button
                type="button"
                aria-label="Close navigation menu"
                onClick={() => setMobileOpen(false)}
                className="rounded-[10px] p-1.5 opacity-80 hover:opacity-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav className="flex-1 overflow-y-auto px-3 py-4">
              {renderLinks(() => setMobileOpen(false))}
            </nav>
            <div className="flex items-center justify-between border-t border-border-subtle p-4">
              <button
                type="button"
                onClick={toggleTheme}
                className="flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-1.5 text-xs font-medium text-ink-secondary"
              >
                {resolvedTheme === "light" ? (
                  <>
                    <Moon className="h-3.5 w-3.5" />
                    <span>Dark</span>
                  </>
                ) : (
                  <>
                    <Sun className="h-3.5 w-3.5" />
                    <span>Light</span>
                  </>
                )}
              </button>
              <button
                type="button"
                onClick={handleLogout}
                className="flex items-center gap-1.5 rounded-[10px] border border-border-subtle px-3 py-1.5 text-xs font-medium text-ink-muted"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span>Sign out</span>
              </button>
            </div>
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b border-border-subtle bg-surface px-4 sm:px-6 lg:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation menu"
              onClick={() => setMobileOpen(true)}
              className="rounded-[10px] border border-border-subtle p-2 text-ink hover:bg-surface-elevated md:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <p className="truncate text-[11px] font-medium uppercase tracking-wider text-ink-muted">
                {activeWorkspace?.name ?? "Synaptix Workspace"}
                {activeWorkspace
                  ? ` · ${workspaceType === "education" ? "Education" : workspaceType === "business" ? "Business" : "Research"}`
                  : ""}
                {activeWorkContext ? ` · ${activeWorkContext.role_name}` : ""}
              </p>
              {title && (
                <h1 className="truncate text-base font-semibold text-ink sm:text-lg">
                  {title}
                </h1>
              )}
            </div>
          </div>

          <div className="flex items-center gap-3">
            {subtitle && (
              <p className="hidden text-xs text-ink-muted lg:block">
                {subtitle}
              </p>
            )}
            <Link
              href={`/w/${workspaceId}/guide`}
              className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-1.5 text-xs font-medium text-ink-secondary hover:border-border-strong hover:text-ink"
            >
              <HelpCircle className="h-3.5 w-3.5 text-accent" />
              <span className="hidden sm:inline">User Guide</span>
            </Link>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6 lg:p-8">
          {children}
        </main>
      </div>
    </div>
  );
}
