"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  Briefcase,
  CreditCard,
  FolderCog,
  GraduationCap,
  HelpCircle,
  LogOut,
  Microscope,
  Palette,
  RotateCcw,
  Save,
  Sliders,
  UserCircle2,
} from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import {
  type AuthUser,
  type SubscriptionStateResponse,
  apiRequest,
  clearStoredSession,
} from "@/lib/api";
import {
  type AudienceProfile,
  DEFAULT_THEME_MODE,
  DEFAULT_THEME_NAME,
  THEME_OPTIONS,
  type ThemeMode,
  useAppPreferences,
} from "@/lib/theme";

type SettingsSection =
  | "appearance"
  | "account"
  | "workspace"
  | "subscription"
  | "preferences"
  | "help";

export default function SettingsPage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;
  const router = useRouter();

  const {
    themeName,
    themeMode,
    resolvedTheme,
    setThemeName,
    setThemeMode,
    restoreDefaultTheme,
    audience,
    setAudience,
    onboardingDismissed,
    setOnboardingDismissed,
  } = useAppPreferences();

  const [section, setSection] = useState<SettingsSection>("appearance");
  const [wsName, setWsName] = useState("");
  const [ocrMode, setOcrMode] = useState("auto_fallback");
  const [account, setAccount] = useState<AuthUser | null>(null);
  const [subState, setSubState] = useState<SubscriptionStateResponse | null>(
    null,
  );
  const [authMode, setAuthMode] = useState<string>("local_demo_adapter");
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadSettings = useCallback(async () => {
    try {
      const [wsSettings, me, subRes] = await Promise.all([
        apiRequest<{
          name: string;
          settings: { ocr_mode?: string };
        }>(`/api/v1/workspaces/${workspaceId}/settings`),
        apiRequest<{ user: AuthUser; auth_mode: string }>("/api/v1/auth/me"),
        apiRequest<SubscriptionStateResponse>(
          `/api/v1/workspaces/${workspaceId}/subscription`,
        ).catch(() => null),
      ]);
      setWsName(wsSettings.name);
      setOcrMode(wsSettings.settings?.ocr_mode ?? "auto_fallback");
      setAccount(me.user);
      setAuthMode(me.auth_mode);
      if (subRes) setSubState(subRes);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load settings.",
      );
    }
  }, [workspaceId]);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const handleSaveWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavedMsg(null);
    setError(null);
    try {
      await apiRequest(`/api/v1/workspaces/${workspaceId}/settings`, {
        method: "PATCH",
        body: JSON.stringify({
          name: wsName,
          ocr_mode: ocrMode,
        }),
      });
      setSavedMsg("Workspace settings updated.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save settings.");
    }
  };

  const handleSignOut = async () => {
    try {
      await apiRequest("/api/v1/auth/logout", { method: "POST" });
    } catch {
      // Clear browser session unconditionally
    }
    clearStoredSession();
    router.push("/");
  };

  const navTabs: Array<{
    id: SettingsSection;
    label: string;
    icon: typeof Palette;
  }> = [
    { id: "appearance", label: "Appearance", icon: Palette },
    { id: "account", label: "Account", icon: UserCircle2 },
    { id: "workspace", label: "Workspace", icon: FolderCog },
    { id: "subscription", label: "Subscription", icon: CreditCard },
    { id: "preferences", label: "Preferences", icon: Sliders },
    { id: "help", label: "Help & Support", icon: HelpCircle },
  ];

  const modeOptions: Array<{
    id: ThemeMode;
    title: string;
    desc: string;
  }> = [
    {
      id: "light",
      title: "Light",
      desc: "Bright surfaces for daytime reading.",
    },
    {
      id: "dark",
      title: "Dark",
      desc: "Low-glare surfaces for dim rooms.",
    },
    {
      id: "system",
      title: "Follow System",
      desc: "Matches your device light or dark setting.",
    },
  ];

  const audienceOptions: Array<{
    id: AudienceProfile;
    title: string;
    desc: string;
    icon: typeof GraduationCap;
  }> = [
    {
      id: "student",
      title: "Student & Study Mode",
      desc: "Tailors suggested prompts for lecture notes, revision, and key concepts.",
      icon: GraduationCap,
    },
    {
      id: "corporate",
      title: "Corporate & Business",
      desc: "Highlights executive summaries, financial tables, and proposal comparisons.",
      icon: Briefcase,
    },
    {
      id: "researcher",
      title: "Academic & Research",
      desc: "Focuses prompts on study objectives, methodology, findings, and caveats.",
      icon: Microscope,
    },
  ];

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="Settings"
      subtitle="Personalize appearance, manage your account, and review workspace options"
    >
      {error && <AlertBanner tone="error" message={error} />}
      {savedMsg && <AlertBanner tone="success" message={savedMsg} />}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Settings Section Nav */}
        <aside className="rounded-2xl border border-border-subtle bg-surface p-3 shadow-card lg:col-span-3 lg:self-start">
          <nav aria-label="Settings sections" className="space-y-1">
            {navTabs.map((t) => {
              const Icon = t.icon;
              const active = section === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => {
                    setSection(t.id);
                    setSavedMsg(null);
                  }}
                  className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-sm font-medium transition ${
                    active
                      ? "bg-accent text-accent-ink shadow-card"
                      : "text-ink-secondary hover:bg-surface-elevated hover:text-ink"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{t.label}</span>
                </button>
              );
            })}
          </nav>
        </aside>

        {/* Settings Panel */}
        <section className="rounded-2xl border border-border-subtle bg-surface p-6 shadow-card lg:col-span-9">
          {section === "appearance" && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold text-ink">Appearance</h2>
                  <p className="mt-1 text-xs text-ink-muted">
                    Choose one of the four Synaptix themes and a light or dark
                    mode. Every page, chart and panel updates immediately.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    restoreDefaultTheme();
                    setSavedMsg("Appearance restored to Royal Silver (Light).");
                  }}
                  disabled={
                    themeName === DEFAULT_THEME_NAME &&
                    themeMode === DEFAULT_THEME_MODE
                  }
                  className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-3 py-1.5 text-xs font-semibold text-ink hover:bg-surface-elevated disabled:opacity-50"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  <span>Restore default</span>
                </button>
              </div>

              <div>
                <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Theme palette
                </h3>
                <div className="grid gap-4 sm:grid-cols-2">
                  {THEME_OPTIONS.map((opt) => {
                    const active = themeName === opt.id;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => {
                          setThemeName(opt.id);
                          setSavedMsg(`Theme updated to ${opt.title}.`);
                        }}
                        aria-pressed={active}
                        className={`flex flex-col items-start rounded-2xl border p-4 text-left transition ${
                          active
                            ? "border-accent bg-accent/5 ring-1 ring-accent"
                            : "border-border-subtle bg-canvas/50 hover:border-border-strong"
                        }`}
                      >
                        <div className="mb-3 flex w-full items-center gap-1.5">
                          {opt.swatches.map((hex) => (
                            <span
                              key={hex}
                              className="h-7 flex-1 rounded-lg border border-black/10"
                              style={{ backgroundColor: hex }}
                              aria-hidden="true"
                            />
                          ))}
                        </div>
                        <span className="text-sm font-semibold text-ink">
                          {opt.title}
                        </span>
                        <span className="mt-1 text-xs leading-relaxed text-ink-muted">
                          {opt.desc}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  Mode
                </h3>
                <div className="grid gap-3 sm:grid-cols-3">
                  {modeOptions.map((opt) => {
                    const active = themeMode === opt.id;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => {
                          setThemeMode(opt.id);
                          setSavedMsg(`Mode set to ${opt.title}.`);
                        }}
                        aria-pressed={active}
                        className={`rounded-2xl border p-4 text-left transition ${
                          active
                            ? "border-accent bg-accent/5 ring-1 ring-accent"
                            : "border-border-subtle bg-canvas/50 hover:border-border-strong"
                        }`}
                      >
                        <span className="text-sm font-semibold text-ink">
                          {opt.title}
                        </span>
                        <span className="mt-1 block text-xs leading-relaxed text-ink-muted">
                          {opt.desc}
                        </span>
                      </button>
                    );
                  })}
                </div>
                <p className="mt-2 text-xs text-ink-muted">
                  Active mode: {resolvedTheme === "dark" ? "Dark" : "Light"}.
                  Your choice is saved in this browser for your next session.
                </p>
              </div>
            </div>
          )}

          {section === "account" && (
            <div className="space-y-6">
              <div>
                <h2 className="text-lg font-semibold text-ink">Account</h2>
                <p className="mt-1 text-xs text-ink-muted">
                  Your active profile and session controls.
                </p>
              </div>

              <dl className="grid gap-4 rounded-xl border border-border-subtle bg-canvas/60 p-5 sm:grid-cols-2 text-sm">
                <div>
                  <dt className="text-xs text-ink-muted">Name</dt>
                  <dd className="mt-1 font-medium text-ink">
                    {account?.full_name ?? "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-ink-muted">Email</dt>
                  <dd className="mt-1 font-medium text-ink">
                    {account?.email ?? "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-ink-muted">Sign-in Method</dt>
                  <dd className="mt-1 font-medium text-ink">
                    {authMode === "auth0_oidc"
                      ? "Enterprise SSO (OIDC)"
                      : "Local Workspace Session"}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-ink-muted">Session Status</dt>
                  <dd className="mt-1 font-medium text-accent">Signed in</dd>
                </div>
              </dl>

              <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-border-subtle bg-canvas/40 p-5">
                <div>
                  <h3 className="text-sm font-semibold text-ink">Sign Out</h3>
                  <p className="mt-0.5 text-xs text-ink-muted">
                    Signing out ends your current browser session and returns
                    you to the Sign-In page. Your workspace documents remain
                    intact.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleSignOut}
                  className="inline-flex items-center gap-2 rounded-[10px] border border-border-strong bg-surface px-4 py-2 text-xs font-semibold text-ink hover:bg-surface-elevated"
                >
                  <LogOut className="h-4 w-4 text-accent" />
                  <span>Sign Out</span>
                </button>
              </div>
            </div>
          )}

          {section === "workspace" && (
            <form onSubmit={handleSaveWorkspace} className="space-y-5 max-w-lg">
              <div>
                <h2 className="text-lg font-semibold text-ink">Workspace</h2>
                <p className="mt-1 text-xs text-ink-muted">
                  Update the name and reading behavior for this workspace.
                </p>
              </div>

              <div>
                <label
                  htmlFor="ws-name"
                  className="mb-1.5 block text-xs font-medium text-ink-secondary"
                >
                  Workspace Name
                </label>
                <input
                  id="ws-name"
                  type="text"
                  value={wsName}
                  onChange={(e) => setWsName(e.target.value)}
                  className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3.5 py-2.5 text-sm text-ink"
                />
              </div>

              <div>
                <label
                  htmlFor="ws-ocr"
                  className="mb-1.5 block text-xs font-medium text-ink-secondary"
                >
                  Document Reading Mode
                </label>
                <select
                  id="ws-ocr"
                  value={ocrMode}
                  onChange={(e) => setOcrMode(e.target.value)}
                  className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3.5 py-2.5 text-sm text-ink"
                >
                  <option value="auto_fallback">Automatic (Recommended)</option>
                  <option value="text_first">Fast Digital Text</option>
                </select>
              </div>

              <button
                type="submit"
                className="inline-flex items-center gap-2 rounded-[10px] bg-accent px-4 py-2.5 text-sm font-semibold text-accent-ink shadow-card hover:opacity-95"
              >
                <Save className="h-4 w-4" />
                <span>Save Workspace Settings</span>
              </button>
            </form>
          )}

          {section === "preferences" && (
            <div className="space-y-6">
              <div>
                <h2 className="text-lg font-semibold text-ink">
                  Experience Preferences
                </h2>
                <p className="mt-1 text-xs text-ink-muted">
                  Tailor suggested questions and onboarding tips to your goals.
                </p>
              </div>

              <div className="grid gap-4 sm:grid-cols-3">
                {audienceOptions.map((opt) => {
                  const Icon = opt.icon;
                  const active = audience === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => {
                        setAudience(opt.id);
                        setSavedMsg(`Workflow guidance set to ${opt.title}.`);
                      }}
                      className={`flex flex-col items-start rounded-2xl border p-4 text-left transition ${
                        active
                          ? "border-accent bg-accent/5 ring-1 ring-accent"
                          : "border-border-subtle bg-canvas/50 hover:border-border-strong"
                      }`}
                    >
                      <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-xl bg-surface-elevated text-accent">
                        <Icon className="h-4 w-4" />
                      </div>
                      <span className="text-sm font-semibold text-ink">
                        {opt.title}
                      </span>
                      <span className="mt-1 text-xs leading-relaxed text-ink-muted">
                        {opt.desc}
                      </span>
                    </button>
                  );
                })}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-border-subtle bg-canvas/50 p-4">
                <div>
                  <p className="text-sm font-semibold text-ink">
                    First-Time Welcome Guide on Home
                  </p>
                  <p className="mt-0.5 text-xs text-ink-muted">
                    {onboardingDismissed
                      ? "Currently hidden on your Home screen."
                      : "Visible on your Home screen for quick orientation."}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setOnboardingDismissed(!onboardingDismissed);
                    setSavedMsg(
                      onboardingDismissed
                        ? "Welcome Guide restored on Home."
                        : "Welcome Guide hidden.",
                    );
                  }}
                  className="rounded-[10px] border border-border-strong bg-surface px-3.5 py-2 text-xs font-semibold text-ink hover:bg-surface-elevated"
                >
                  {onboardingDismissed
                    ? "Show Welcome Guide"
                    : "Hide Welcome Guide"}
                </button>
              </div>
            </div>
          )}

          {section === "subscription" && (
            <div className="space-y-5">
              <div>
                <h2 className="text-lg font-semibold text-ink">
                  Subscription &amp; Usage (Demo Prototype)
                </h2>
                <p className="mt-1 text-xs text-ink-muted">
                  Proposed INR workspace plans for evaluation. Switching plans
                  does not process any payment.
                </p>
              </div>

              <div className="rounded-xl border border-border-subtle bg-canvas/60 p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                      Active Demo Plan
                    </p>
                    <p className="mt-0.5 text-base font-semibold text-ink">
                      {subState?.active_plan.name ?? "Student Plus"}
                    </p>
                  </div>
                  <span className="rounded-full bg-surface-elevated px-3 py-1 text-xs font-semibold text-accent">
                    {subState?.subscription.status.replace(/_/g, " ") ??
                      "active demo"}
                  </span>
                </div>

                {subState && (
                  <div className="grid gap-3 pt-2 text-xs text-ink-secondary sm:grid-cols-3">
                    <div>
                      <span className="font-semibold text-ink">Documents:</span>{" "}
                      {subState.usage.documents} /{" "}
                      {subState.active_plan.limits.max_documents}
                    </div>
                    <div>
                      <span className="font-semibold text-ink">Storage:</span>{" "}
                      {subState.usage.storage_mb} /{" "}
                      {subState.active_plan.limits.max_storage_mb} MB
                    </div>
                    <div>
                      <span className="font-semibold text-ink">
                        AI Questions:
                      </span>{" "}
                      {subState.usage.ai_questions_this_month} /{" "}
                      {subState.active_plan.limits.max_monthly_ai_questions}
                    </div>
                  </div>
                )}

                <div className="pt-2">
                  <Link
                    href={`/w/${workspaceId}/pricing`}
                    className="inline-flex items-center gap-2 rounded-[10px] bg-accent px-4 py-2 text-xs font-semibold text-accent-ink shadow-card hover:opacity-95"
                  >
                    <CreditCard className="h-4 w-4" />
                    <span>Open Plans &amp; Usage</span>
                  </Link>
                </div>
              </div>
            </div>
          )}

          {section === "help" && (
            <div className="space-y-5">
              <div>
                <h2 className="text-lg font-semibold text-ink">
                  Help &amp; Support
                </h2>
                <p className="mt-1 text-xs text-ink-muted">
                  Learn how every part of Synaptix works in plain language.
                </p>
              </div>

              <div className="rounded-xl border border-border-subtle bg-canvas/60 p-5 space-y-3">
                <h3 className="text-sm font-semibold text-ink">
                  Interactive User Guide
                </h3>
                <p className="text-xs leading-relaxed text-ink-secondary">
                  Step-by-step instructions covering uploading documents, reading
                  summaries, verifying AI Assistant citations, creating charts in
                  Data Studio, and exporting reports.
                </p>
                <Link
                  href={`/w/${workspaceId}/guide`}
                  className="inline-flex items-center gap-2 rounded-[10px] bg-accent px-4 py-2 text-xs font-semibold text-accent-ink shadow-card hover:opacity-95"
                >
                  <HelpCircle className="h-4 w-4" />
                  <span>Open User Guide</span>
                </Link>
              </div>

              <div className="rounded-xl border border-border-subtle bg-canvas/40 p-5 text-xs leading-relaxed text-ink-secondary space-y-2">
                <h3 className="text-sm font-semibold text-ink">
                  Workspace Environment Note
                </h3>
                <p>
                  Synaptix keeps your uploaded documents isolated inside this
                  workspace. When external AI provider keys are not configured on
                  this server, the AI Assistant transparently falls back to
                  verified direct passage extraction with source page numbers.
                </p>
              </div>
            </div>
          )}
        </section>
      </div>
    </WorkspaceShell>
  );
}
