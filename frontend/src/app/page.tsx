"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  CheckCircle2,
  Eye,
  EyeOff,
  FileSearch,
  Lock,
  MessageSquareText,
  Moon,
  Sparkles,
  Sun,
} from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import {
  API_BASE_URL,
  type AuthConfigResponse,
  type AuthSessionResponse,
  type WorkspaceType,
  apiRequest,
  getStoredToken,
  setStoredSession,
} from "@/lib/api";
import { useAppPreferences } from "@/lib/theme";

export default function HomePage() {
  const router = useRouter();
  const { resolvedTheme, setThemeMode } = useAppPreferences();

  const [authModeTab, setAuthModeTab] = useState<"signin" | "register">("signin");
  const [authConfig, setAuthConfig] = useState<AuthConfigResponse | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [fullName, setFullName] = useState("");
  const [workspaceName, setWorkspaceName] = useState("My Research Workspace");
  const [workspaceType, setWorkspaceType] = useState<WorkspaceType>("research");
  const [rememberMe, setRememberMe] = useState(true);
  const [loading, setLoading] = useState(false);
  const [demoLoading, setDemoLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [readyStatus, setReadyStatus] = useState<"checking" | "ready" | "offline">(
    "checking",
  );

  useEffect(() => {
    fetch(`${API_BASE_URL}/health/live`)
      .then((r) => setReadyStatus(r.ok ? "ready" : "offline"))
      .catch(() => setReadyStatus("offline"));

    fetch(`${API_BASE_URL}/api/v1/auth/config`)
      .then((r) => (r.ok ? r.json() : null))
      .then((cfg: AuthConfigResponse | null) => {
        if (cfg) setAuthConfig(cfg);
      })
      .catch(() => undefined);

    const existing = getStoredToken();
    if (existing) {
      apiRequest<{ workspaces: Array<{ id: string }> }>("/api/v1/auth/me")
        .then((me) => {
          if (me.workspaces.length > 0) {
            router.replace(`/w/${me.workspaces[0].id}/dashboard`);
          }
        })
        .catch(() => undefined);
    }
  }, [router]);

  const completeSession = (res: AuthSessionResponse) => {
    const wsId = res.default_workspace?.id;
    setStoredSession(res.access_token, wsId, rememberMe);
    if (wsId) {
      router.push(`/w/${wsId}/dashboard`);
    } else {
      setError("Workspace initialization could not complete.");
    }
  };

  const handlePasswordAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!email.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }
    if (authModeTab === "register" && password.length < 8) {
      setError("Password must be at least 8 characters long.");
      return;
    }

    setLoading(true);
    try {
      if (authModeTab === "register") {
        const res = await apiRequest<AuthSessionResponse>(
          "/api/v1/auth/register",
          {
            method: "POST",
            body: JSON.stringify({
              email,
              password,
              full_name: fullName.trim() || email.split("@")[0],
              workspace_name: workspaceName.trim() || "My Workspace",
              workspace_type: workspaceType,
              remember_me: rememberMe,
            }),
          },
        );
        completeSession(res);
      } else {
        const res = await apiRequest<AuthSessionResponse>(
          "/api/v1/auth/login",
          {
            method: "POST",
            body: JSON.stringify({
              email,
              password,
              remember_me: rememberMe,
            }),
          },
        );
        completeSession(res);
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Authentication failed. Please check your credentials.",
      );
    } finally {
      setLoading(false);
    }
  };

  const handleDemoAccess = async () => {
    setError(null);
    setDemoLoading(true);
    try {
      const targetEmail = email.trim() || "exhibition@synaptix.edu";
      const res = await apiRequest<AuthSessionResponse>(
        "/api/v1/auth/demo-login",
        {
          method: "POST",
          body: JSON.stringify({
            email: targetEmail,
            full_name: fullName.trim() || "Synaptix Researcher",
            workspace_name: "Synaptix Research Workspace",
            workspace_type: workspaceType,
            remember_me: rememberMe,
          }),
        },
      );
      completeSession(res);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Demo evaluation access is unavailable.",
      );
    } finally {
      setDemoLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-canvas text-ink">
      {/* Header */}
      <header className="border-b border-border-subtle bg-surface">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-[10px] bg-navy text-xs font-semibold text-navy-ink">
              S
            </span>
            <span className="text-base font-semibold tracking-tight text-ink">
              Synaptix
            </span>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() =>
                setThemeMode(resolvedTheme === "light" ? "dark" : "light")
              }
              aria-label={`Switch to ${resolvedTheme === "light" ? "dark" : "light"} mode`}
              className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-1.5 text-xs font-medium text-ink-secondary hover:border-border-strong"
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

            <span
              className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium ${
                readyStatus === "ready"
                  ? "border-border-subtle bg-surface-elevated text-ink"
                  : "border-red-300 bg-red-50 text-red-900 dark:border-red-500/40 dark:bg-red-950/50 dark:text-red-200"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  readyStatus === "ready" ? "bg-accent" : "bg-red-600"
                }`}
              />
              <span>
                {readyStatus === "ready"
                  ? "Service Online"
                  : readyStatus === "checking"
                    ? "Connecting..."
                    : "Service Offline"}
              </span>
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-16 px-6 py-12 lg:py-16">
        <div className="grid gap-12 lg:grid-cols-12 lg:items-center">
        {/* Product Overview */}
        <section className="space-y-6 lg:col-span-7">
          <p className="text-xs font-semibold uppercase tracking-widest text-accent">
            Document Intelligence Workspace
          </p>

          <h1 className="text-4xl font-semibold tracking-tight text-ink sm:text-5xl">
            Read Faster. Understand Deeper. Verify Every Claim.
          </h1>

          <p className="max-w-xl text-base leading-relaxed text-ink-secondary">
            AI-powered document intelligence workspace for students,
            researchers, and businesses — turning reports, papers, and
            spreadsheets into verifiable summaries, cited answers, and
            interactive analytics.
          </p>

          <div className="grid gap-4 pt-2 sm:grid-cols-2">
            <div className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
              <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-ink">
                <FileSearch className="h-4 w-4 text-accent" />
                <span>Clear Document Summaries</span>
              </div>
              <p className="text-xs leading-relaxed text-ink-muted">
                Review structured outlines, key findings, and tables across PDF,
                Word, Markdown, CSV, and Excel files.
              </p>
            </div>

            <div className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
              <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-ink">
                <MessageSquareText className="h-4 w-4 text-accent" />
                <span>Source-Linked Q&amp;A</span>
              </div>
              <p className="text-xs leading-relaxed text-ink-muted">
                Every answer cites exact document pages and passages so you can
                inspect and trust every statement.
              </p>
            </div>

            <div className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
              <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-ink">
                <BookOpen className="h-4 w-4 text-accent" />
                <span>Multi-Document Comparison</span>
              </div>
              <p className="text-xs leading-relaxed text-ink-muted">
                Compare themes, methodologies, and numbers across multiple
                documents side by side.
              </p>
            </div>

            <div className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
              <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-ink">
                <BarChart3 className="h-4 w-4 text-accent" />
                <span>Charts &amp; Portable Reports</span>
              </div>
              <p className="text-xs leading-relaxed text-ink-muted">
                Explore extracted spreadsheet data interactively and download
                clean PDF or Markdown reports.
              </p>
            </div>
          </div>
        </section>

        {/* Authentication Card */}
        <section className="lg:col-span-5">
          <div className="rounded-2xl border border-border-subtle bg-surface p-7 shadow-panel">
            <div className="mb-5 flex items-center justify-between gap-2">
              <h2 className="text-xl font-semibold text-ink">
                {authModeTab === "signin"
                  ? "Sign in to Synaptix"
                  : "Create Workspace Account"}
              </h2>
              <Lock className="h-4 w-4 text-accent" />
            </div>

            {/* Honest Auth Mode Notice */}
            <div className="mb-5 rounded-xl border border-border-subtle bg-canvas px-3.5 py-2.5 text-xs text-ink-secondary">
              {authConfig?.auth0_configured ? (
                <span>
                  Enterprise OIDC authentication is active ({authConfig.auth0_domain}).
                </span>
              ) : (
                <span>
                  Running in <strong>Local Workspace Mode</strong> (enterprise
                  SSO / Auth0 tenant is not provisioned in this environment).
                </span>
              )}
            </div>

            {/* Mode Switch */}
            <div className="mb-5 grid grid-cols-2 rounded-xl bg-surface-elevated p-1 text-xs font-semibold">
              <button
                type="button"
                onClick={() => {
                  setAuthModeTab("signin");
                  setError(null);
                }}
                className={`rounded-lg py-2 transition ${
                  authModeTab === "signin"
                    ? "bg-surface text-ink shadow-card"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setAuthModeTab("register");
                  setError(null);
                }}
                className={`rounded-lg py-2 transition ${
                  authModeTab === "register"
                    ? "bg-surface text-ink shadow-card"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                Create Account
              </button>
            </div>

            {error && <AlertBanner tone="error" message={error} />}

            <form onSubmit={handlePasswordAuth} className="space-y-4">
              {authModeTab === "register" && (
                <>
                  <div>
                    <label
                      htmlFor="auth-name"
                      className="mb-1.5 block text-xs font-medium text-ink"
                    >
                      Full Name
                    </label>
                    <input
                      id="auth-name"
                      type="text"
                      required
                      placeholder="Alex Rivera"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-muted"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="auth-workspace"
                      className="mb-1.5 block text-xs font-medium text-ink"
                    >
                      Initial Workspace Name
                    </label>
                    <input
                      id="auth-workspace"
                      type="text"
                      required
                      value={workspaceName}
                      onChange={(e) => setWorkspaceName(e.target.value)}
                      className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3.5 py-2.5 text-sm text-ink"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="auth-workspace-type"
                      className="mb-1.5 block text-xs font-medium text-ink"
                    >
                      Workspace Type
                    </label>
                    <select
                      id="auth-workspace-type"
                      value={workspaceType}
                      onChange={(e) =>
                        setWorkspaceType(e.target.value as WorkspaceType)
                      }
                      className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3.5 py-2.5 text-sm text-ink"
                    >
                      <option value="education">
                        Education Intelligence — institution, faculty and students
                      </option>
                      <option value="business">
                        Business Intelligence — organisations, departments and policies
                      </option>
                      <option value="research">
                        Research Intelligence — labs, projects and researchers
                      </option>
                    </select>
                  </div>
                </>
              )}

              <div>
                <label
                  htmlFor="auth-email"
                  className="mb-1.5 block text-xs font-medium text-ink"
                >
                  Email Address
                </label>
                <input
                  id="auth-email"
                  type="email"
                  required
                  placeholder="you@organization.edu"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-muted"
                />
              </div>

              {(authConfig?.password_auth_enabled ?? true) && (
                <div>
                  <label
                    htmlFor="auth-password"
                    className="mb-1.5 block text-xs font-medium text-ink"
                  >
                    Password{" "}
                    {authModeTab === "register" && (
                      <span className="font-normal text-ink-muted">
                        (minimum 8 characters)
                      </span>
                    )}
                  </label>
                  <div className="relative">
                    <input
                      id="auth-password"
                      type={showPassword ? "text" : "password"}
                      required
                      placeholder="Enter your password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="w-full rounded-[10px] border border-border-subtle bg-canvas py-2.5 pl-3.5 pr-10 text-sm text-ink placeholder:text-ink-muted"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      aria-label={
                        showPassword ? "Hide password" : "Show password"
                      }
                      className="absolute right-2.5 top-2.5 rounded-md p-1 text-ink-muted hover:text-ink"
                    >
                      {showPassword ? (
                        <EyeOff className="h-4 w-4" />
                      ) : (
                        <Eye className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                </div>
              )}

              <label className="flex cursor-pointer items-center gap-2 text-xs text-ink-secondary">
                <input
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  className="rounded border-border-strong accent-accent"
                />
                <span>Keep me signed in on this browser</span>
              </label>

              <button
                type="submit"
                disabled={loading || demoLoading}
                className="flex w-full items-center justify-center gap-2 rounded-[10px] bg-accent px-4 py-2.5 text-sm font-semibold text-accent-ink shadow-card transition hover:opacity-95 disabled:opacity-50"
              >
                <span>
                  {loading
                    ? authModeTab === "signin"
                      ? "Signing in..."
                      : "Creating account..."
                    : authModeTab === "signin"
                      ? "Sign In"
                      : "Create Account & Enter"}
                </span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </form>

            {(authConfig?.demo_access_enabled ?? true) && (
              <div className="mt-5 border-t border-border-subtle pt-5">
                <p className="mb-2.5 text-xs text-ink-muted">
                  Evaluating locally? Enter the sample exhibition workspace with
                  pre-loaded documents without creating a password.
                </p>
                <button
                  type="button"
                  disabled={loading || demoLoading}
                  onClick={handleDemoAccess}
                  className="flex w-full items-center justify-center gap-2 rounded-[10px] border border-border-subtle bg-surface-elevated px-4 py-2.5 text-xs font-semibold text-ink transition hover:border-border-strong disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5 text-accent" />
                  <span>
                    {demoLoading
                      ? "Opening Demo Workspace..."
                      : "Continue with Local Demo Access"}
                  </span>
                </button>
              </div>
            )}

            <div className="mt-5 flex items-center gap-2 text-[11px] text-ink-muted">
              <CheckCircle2 className="h-3.5 w-3.5 text-accent" />
              <span>Workspace-isolated data · WCAG 2.2 AA</span>
            </div>
          </div>
        </section>
        </div>

        {/* Audience Value & Architecture Overview */}
        <section className="grid gap-4 border-t border-border-subtle pt-12 md:grid-cols-3">
          {[
            {
              title: "For University & College Students",
              body: "Turn dense lecture PDFs and textbooks into structured outlines, clear study takeaways, and page-referenced Q&A without losing track of sources.",
            },
            {
              title: "For Researchers & Academics",
              body: "Extract methodologies, datasets, and limitations cleanly across multiple papers with strict evidence refusal when passages are missing.",
            },
            {
              title: "For Corporate & Analyst Teams",
              body: "Convert spreadsheets and business reports into allowlisted DuckDB aggregations, interactive ECharts visuals, and portable exports inside isolated workspaces.",
            },
          ].map((card) => (
            <div
              key={card.title}
              className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card"
            >
              <h3 className="text-sm font-semibold text-ink">{card.title}</h3>
              <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">
                {card.body}
              </p>
            </div>
          ))}
        </section>

        {/* Privacy & Pricing Preview */}
        <section className="grid gap-6 border-t border-border-subtle pt-12 lg:grid-cols-12">
          <div className="rounded-2xl border border-border-subtle bg-surface p-6 shadow-card lg:col-span-5">
            <p className="text-xs font-semibold uppercase tracking-wider text-accent">
              Security &amp; Data Isolation
            </p>
            <h2 className="mt-1 text-lg font-semibold text-ink">
              Workspace-Scoped &amp; Private by Design
            </h2>
            <ul className="mt-3 space-y-2 text-xs leading-relaxed text-ink-secondary">
              <li>
                • Workspace-level authorization and PostgreSQL Row-Level
                Security patterns isolate every tenant.
              </li>
              <li>
                • Analytics run strictly through schema-allowlisted queries — no
                arbitrary AI Python or raw SQL execution.
              </li>
              <li>
                • Short-lived signed file URLs and server-side JWT revocation on
                sign-out.
              </li>
              <li>
                • Up to 50 MB streamed uploads across PDF, DOCX, TXT, MD, CSV,
                and XLSX.
              </li>
            </ul>
          </div>

          <div className="rounded-2xl border border-border-subtle bg-surface p-6 shadow-card lg:col-span-7">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-accent">
                  Proposed Pricing (INR Prototype)
                </p>
                <h2 className="mt-0.5 text-lg font-semibold text-ink">
                  Plans for Individual Study &amp; Team Workspaces
                </h2>
              </div>
              <span className="rounded-full bg-surface-elevated px-3 py-1 text-[11px] font-semibold text-ink-muted">
                Prototype Only · No Real Billing
              </span>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              {[
                { name: "Student Free", price: "₹0", note: "10 docs · 30 AI Q/mo" },
                { name: "Student Plus", price: "₹199/mo", note: "100 docs · Compare" },
                { name: "Researcher", price: "₹799/mo", note: "300 docs · Workflows" },
                { name: "Business Starter", price: "₹25,000/mo", note: "25 seats · 10 GB" },
                { name: "Business Growth", price: "₹30,000/mo", note: "50 seats · 50 GB" },
                { name: "Enterprise", price: "Contact Sales", note: "Custom limits & SSO" },
              ].map((tier) => (
                <div
                  key={tier.name}
                  className="rounded-xl border border-border-subtle bg-canvas/60 p-3"
                >
                  <p className="text-xs font-semibold text-ink">{tier.name}</p>
                  <p className="mt-1 text-base font-semibold text-accent">
                    {tier.price}
                  </p>
                  <p className="mt-0.5 text-[11px] text-ink-muted">
                    {tier.note}
                  </p>
                </div>
              ))}
            </div>
            <p className="mt-3 text-[11px] text-ink-muted">
              Sign in or click Continue with Local Demo Access to preview usage
              meters and interactive demo plan switching in Plans &amp; Usage.
            </p>
          </div>
        </section>
      </main>
    </div>
  );
}
