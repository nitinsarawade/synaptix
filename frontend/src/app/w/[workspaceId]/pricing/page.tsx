"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  Briefcase,
  Check,
  CreditCard,
  GraduationCap,
  Info,
  Microscope,
  ShieldCheck,
  Sparkles,
} from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import {
  type BillingPlansResponse,
  type PrototypePlan,
  type SubscriptionStateResponse,
  apiRequest,
} from "@/lib/api";

function formatInr(amount: number | null): string {
  if (amount === null) return "Contact Sales";
  if (amount === 0) return "₹0";
  return `₹${amount.toLocaleString("en-IN")}`;
}

function MeterBar({
  label,
  used,
  max,
  suffix = "",
}: {
  label: string;
  used: number;
  max: number;
  suffix?: string;
}) {
  const pct = max > 0 ? Math.min(100, Math.round((used / max) * 100)) : 0;
  return (
    <div className="rounded-xl border border-border-subtle bg-canvas/60 p-3.5">
      <div className="flex items-center justify-between text-xs">
        <span className="font-medium text-ink-secondary">{label}</span>
        <span className="font-semibold text-ink">
          {used}
          {suffix} / {max}
          {suffix}
        </span>
      </div>
      <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-surface-elevated">
        <div
          className="h-full rounded-full bg-accent transition-all"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

export default function PricingPage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;

  const [catalog, setCatalog] = useState<BillingPlansResponse | null>(null);
  const [subState, setSubState] = useState<SubscriptionStateResponse | null>(
    null,
  );
  const [billingCycle, setBillingCycle] = useState<"monthly" | "yearly">(
    "monthly",
  );
  const [audienceFilter, setAudienceFilter] = useState<
    "all" | "student" | "researcher" | "corporate"
  >("all");
  const [busyPlanId, setBusyPlanId] = useState<string | null>(null);
  const [bannerMsg, setBannerMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [plansRes, subRes] = await Promise.all([
        apiRequest<BillingPlansResponse>("/api/v1/billing/plans"),
        apiRequest<SubscriptionStateResponse>(
          `/api/v1/workspaces/${workspaceId}/subscription`,
        ),
      ]);
      setCatalog(plansRes);
      setSubState(subRes);
      setBillingCycle(subRes.subscription.billing_cycle);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load plans.");
    }
  }, [workspaceId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleSelectPlan = async (plan: PrototypePlan) => {
    if (plan.plan_id === "enterprise") {
      setBannerMsg(
        "Enterprise deployments require custom provisioning. Demo plan switching is available for Student and Business tiers.",
      );
      return;
    }
    setBusyPlanId(plan.plan_id);
    setError(null);
    try {
      const res = await apiRequest<{ confirmation_message: string }>(
        `/api/v1/workspaces/${workspaceId}/subscription/select`,
        {
          method: "POST",
          body: JSON.stringify({
            plan_id: plan.plan_id,
            billing_cycle: billingCycle,
          }),
        },
      );
      setBannerMsg(res.confirmation_message);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not switch plan.");
    } finally {
      setBusyPlanId(null);
    }
  };

  const handleCancelDemo = async () => {
    setBusyPlanId("cancel");
    setError(null);
    try {
      const res = await apiRequest<{ confirmation_message: string }>(
        `/api/v1/workspaces/${workspaceId}/subscription/cancel`,
        { method: "POST" },
      );
      setBannerMsg(res.confirmation_message);
      await loadData();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not update cancellation state.",
      );
    } finally {
      setBusyPlanId(null);
    }
  };

  const visiblePlans = (catalog?.plans ?? []).filter(
    (p) => audienceFilter === "all" || p.audience === audienceFilter,
  );

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="Plans & Usage"
      subtitle="Proposed INR plans, active quota usage, and interactive demo subscription controls"
    >
      {/* Honest Prototype Notice */}
      <div className="mb-5 flex items-start gap-3 rounded-2xl border border-border-strong bg-surface p-4 shadow-card">
        <Info className="mt-0.5 h-5 w-5 shrink-0 text-accent" />
        <div className="text-xs leading-relaxed text-ink-secondary">
          <p className="font-semibold text-ink">
            Prototype Billing Mode — Demonstration Only
          </p>
          <p className="mt-0.5">
            {catalog?.notice ??
              "Proposed pricing shown for evaluation. Selecting or switching plans updates workspace entitlements in demo mode; no real payment is collected."}
          </p>
        </div>
      </div>

      {error && <AlertBanner tone="error" message={error} />}
      {bannerMsg && <AlertBanner tone="success" message={bannerMsg} />}

      {/* Active Subscription & Live Usage Meters */}
      {subState && (
        <section className="mb-6 rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-base font-semibold text-ink">
                  Active Workspace Plan: {subState.active_plan.name}
                </h2>
                <span className="rounded-full bg-surface-elevated px-2.5 py-0.5 text-[11px] font-semibold text-accent">
                  {subState.subscription.status.replace(/_/g, " ")} ·{" "}
                  {subState.subscription.billing_cycle}
                </span>
              </div>
              <p className="mt-0.5 text-xs text-ink-muted">
                {subState.active_plan.tagline}
              </p>
            </div>

            {subState.subscription.plan_id !== "student_free" &&
              subState.subscription.status !== "canceled_demo" && (
                <button
                  type="button"
                  disabled={busyPlanId !== null}
                  onClick={() => void handleCancelDemo()}
                  className="rounded-[10px] border border-border-strong bg-canvas px-3.5 py-2 text-xs font-semibold text-ink hover:bg-surface-elevated disabled:opacity-50"
                >
                  Cancel Demo Plan
                </button>
              )}
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <MeterBar
              label="Documents"
              used={subState.usage.documents}
              max={subState.active_plan.limits.max_documents}
            />
            <MeterBar
              label="Storage"
              used={subState.usage.storage_mb}
              max={subState.active_plan.limits.max_storage_mb}
              suffix=" MB"
            />
            <MeterBar
              label="AI Questions (Month)"
              used={subState.usage.ai_questions_this_month}
              max={subState.active_plan.limits.max_monthly_ai_questions}
            />
            <MeterBar
              label="Workspace Seats"
              used={subState.usage.seats}
              max={subState.active_plan.limits.max_seats}
            />
          </div>
        </section>
      )}

      {/* Filter & Billing Cycle Toolbar */}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              { id: "all", label: "All Tiers", icon: CreditCard },
              { id: "student", label: "Students", icon: GraduationCap },
              { id: "researcher", label: "Researchers", icon: Microscope },
              { id: "corporate", label: "Corporate", icon: Briefcase },
            ] as const
          ).map((tab) => {
            const Icon = tab.icon;
            const active = audienceFilter === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setAudienceFilter(tab.id)}
                className={`inline-flex items-center gap-1.5 rounded-[10px] px-3 py-1.5 text-xs font-semibold transition ${
                  active
                    ? "bg-accent text-accent-ink shadow-card"
                    : "border border-border-subtle bg-surface text-ink-secondary hover:text-ink"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        <div className="inline-flex rounded-xl border border-border-subtle bg-surface p-1 text-xs font-semibold">
          <button
            type="button"
            onClick={() => setBillingCycle("monthly")}
            className={`rounded-lg px-3 py-1.5 transition ${
              billingCycle === "monthly"
                ? "bg-accent text-accent-ink"
                : "text-ink-muted hover:text-ink"
            }`}
          >
            Monthly
          </button>
          <button
            type="button"
            onClick={() => setBillingCycle("yearly")}
            className={`rounded-lg px-3 py-1.5 transition ${
              billingCycle === "yearly"
                ? "bg-accent text-accent-ink"
                : "text-ink-muted hover:text-ink"
            }`}
          >
            Yearly (Save 2 Months)
          </button>
        </div>
      </div>

      {/* Pricing Cards Grid */}
      <div className="mb-8 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {visiblePlans.map((plan) => {
          const isActive =
            subState?.active_plan.plan_id === plan.plan_id &&
            subState?.subscription.status !== "canceled_demo";
          const displayPrice =
            billingCycle === "yearly"
              ? plan.yearly_price_inr
              : plan.monthly_price_inr;

          return (
            <article
              key={plan.plan_id}
              className={`flex flex-col justify-between rounded-2xl border p-5 shadow-card ${
                plan.recommended || isActive
                  ? "border-accent bg-surface"
                  : "border-border-subtle bg-surface"
              }`}
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                      {plan.audience}
                    </span>
                    <h3 className="mt-0.5 text-base font-semibold text-ink">
                      {plan.name}
                    </h3>
                  </div>
                  {isActive ? (
                    <span className="rounded-full bg-accent px-2.5 py-0.5 text-[11px] font-semibold text-accent-ink">
                      Active Demo
                    </span>
                  ) : plan.recommended ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-surface-elevated px-2.5 py-0.5 text-[11px] font-semibold text-accent">
                      <Sparkles className="h-3 w-3" />
                      <span>Popular</span>
                    </span>
                  ) : null}
                </div>

                <div className="mt-4 flex items-baseline gap-1.5">
                  <span className="text-2xl font-semibold text-ink">
                    {formatInr(displayPrice)}
                  </span>
                  {displayPrice !== null && (
                    <span className="text-xs text-ink-muted">
                      /{billingCycle === "yearly" ? "year" : "month"}
                    </span>
                  )}
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-ink-muted">
                  {plan.tagline}
                </p>

                <ul className="mt-4 space-y-2 border-t border-border-subtle pt-4 text-xs text-ink-secondary">
                  {plan.features.map((feat) => (
                    <li key={feat} className="flex items-start gap-2">
                      <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                      <span>{feat}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="mt-5 pt-2">
                <button
                  type="button"
                  disabled={isActive || busyPlanId !== null}
                  onClick={() => void handleSelectPlan(plan)}
                  className={`w-full rounded-[10px] px-4 py-2.5 text-xs font-semibold transition ${
                    isActive
                      ? "border border-border-subtle bg-canvas text-ink-muted"
                      : "bg-accent text-accent-ink shadow-card hover:opacity-95 disabled:opacity-50"
                  }`}
                >
                  {isActive
                    ? "Current Active Plan"
                    : busyPlanId === plan.plan_id
                      ? "Updating Demo Plan..."
                      : plan.plan_id === "enterprise"
                        ? "Request Custom Quote"
                        : "Select Plan (Demo Mode)"}
                </button>
              </div>
            </article>
          );
        })}
      </div>

      {/* Billing History */}
      {subState && subState.billing_history.length > 0 && (
        <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
          <div className="mb-3 flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-accent" />
            <h2 className="text-sm font-semibold text-ink">
              Demo Plan Activity History
            </h2>
          </div>
          <div className="overflow-x-auto rounded-xl border border-border-subtle">
            <table className="w-full text-left text-xs">
              <thead className="bg-surface-elevated text-ink-secondary">
                <tr>
                  <th className="px-3.5 py-2 font-semibold">Action</th>
                  <th className="px-3.5 py-2 font-semibold">Plan</th>
                  <th className="px-3.5 py-2 font-semibold">Cycle</th>
                  <th className="px-3.5 py-2 font-semibold">Reference Amount</th>
                  <th className="px-3.5 py-2 font-semibold">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle bg-surface">
                {subState.billing_history.map((ev) => (
                  <tr key={ev.id}>
                    <td className="px-3.5 py-2 font-medium text-ink">
                      {ev.event_type.replace(/_/g, " ")}
                    </td>
                    <td className="px-3.5 py-2 text-ink-secondary">
                      {ev.plan_id}
                    </td>
                    <td className="px-3.5 py-2 text-ink-secondary">
                      {ev.billing_cycle}
                    </td>
                    <td className="px-3.5 py-2 text-ink">
                      {formatInr(ev.amount_inr)} (Demo)
                    </td>
                    <td className="px-3.5 py-2 text-ink-muted">{ev.note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </WorkspaceShell>
  );
}
