"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Lightbulb, Sparkles } from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { EChartView } from "@/components/EChartView";
import { InfoTooltip } from "@/components/InfoTooltip";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import { apiRequest } from "@/lib/api";

interface InsightItem {
  id: string;
  analysis_type: string;
  status: string;
  created_at: string;
  result: {
    documents_analyzed: number;
    total_pages: number;
    total_sections: number;
    total_tables: number;
    total_chunks: number;
    key_findings: Array<{
      document_id: string;
      document_title: string;
      page_number: number;
      finding: string;
    }>;
    metric_highlights: Array<{
      document_id: string;
      document_title: string;
      page_number: number;
      metric: string;
      context: string;
    }>;
    structural_topics: string[];
  };
}

export default function InsightsPage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;

  const [insights, setInsights] = useState<InsightItem[]>([]);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadInsights = useCallback(async () => {
    try {
      const data = await apiRequest<InsightItem[]>(
        `/api/v1/workspaces/${workspaceId}/insights`,
      );
      setInsights(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load insights.");
    }
  }, [workspaceId]);

  useEffect(() => {
    loadInsights();
  }, [loadInsights]);

  const handleGenerate = async () => {
    setGenerating(true);
    setError(null);
    try {
      await apiRequest(`/api/v1/workspaces/${workspaceId}/insights/generate`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      await loadInsights();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not generate insights.",
      );
    } finally {
      setGenerating(false);
    }
  };

  const latest = insights[0];

  const coverageChartOption = useMemo(() => {
    if (!latest) return null;
    return {
      title: { text: "Workspace Content Overview", left: "center", top: 4 },
      tooltip: { trigger: "axis" },
      legend: { top: 32, left: "center" },
      grid: { left: "6%", right: "4%", bottom: "12%", top: 72, containLabel: true },
      xAxis: {
        type: "category",
        data: ["Documents", "Pages", "Sections", "Tables", "Key Findings"],
      },
      yAxis: { type: "value" },
      series: [
        {
          name: "Extracted Count",
          type: "bar",
          data: [
            latest.result.documents_analyzed,
            latest.result.total_pages,
            latest.result.total_sections,
            latest.result.total_tables,
            latest.result.key_findings.length,
          ],
        },
      ],
    };
  }, [latest]);

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="Insights"
      subtitle="Key findings and important metrics gathered across your workspace"
    >
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <p className="max-w-2xl text-sm text-ink-secondary">
          Review important findings, notable metrics, and content coverage
          across all documents in your workspace.
        </p>
        <button
          type="button"
          onClick={handleGenerate}
          disabled={generating}
          className="inline-flex items-center gap-2 rounded-[10px] bg-accent px-4 py-2.5 text-sm font-semibold text-accent-ink shadow-card hover:opacity-95 disabled:opacity-50"
        >
          <Sparkles className="h-4 w-4" />
          <span>{generating ? "Summarizing..." : "Refresh Key Findings"}</span>
        </button>
      </div>

      {error && <AlertBanner tone="error" message={error} />}

      {!latest ? (
        <div className="rounded-2xl border border-dashed border-border-strong bg-surface p-12 text-center shadow-card">
          <Lightbulb className="mx-auto mb-3 h-8 w-8 text-accent" />
          <h2 className="text-base font-semibold text-ink">
            No key findings generated yet
          </h2>
          <p className="mt-1 text-xs text-ink-muted">
            Upload a document in My Documents, then click “Refresh Key Findings”.
          </p>
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            {[
              [
                "Documents Reviewed",
                latest.result.documents_analyzed,
                "Number of active documents included in this summary.",
              ],
              [
                "Total Pages",
                latest.result.total_pages,
                "Total pages analyzed across your reviewed documents.",
              ],
              [
                "Key Findings Extracted",
                latest.result.key_findings.length,
                "Important factual statements linked to document pages.",
              ],
            ].map(([label, val, help]) => (
              <div
                key={String(label)}
                className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card"
              >
                <div className="flex items-center gap-1.5">
                  <p className="text-xs font-medium text-ink-muted">{label}</p>
                  <InfoTooltip label={String(label)} explanation={String(help)} />
                </div>
                <p className="mt-1.5 text-2xl font-semibold text-ink">{val}</p>
              </div>
            ))}
          </div>

          {coverageChartOption && (
            <section className="rounded-2xl border border-border-subtle bg-surface p-6 shadow-card">
              <EChartView
                option={coverageChartOption}
                height={280}
                caption="Summary of documents, pages, sections, tables, and extracted findings in this workspace."
              />
            </section>
          )}

          <section className="rounded-2xl border border-border-subtle bg-surface p-6 shadow-card">
            <div className="mb-4 flex items-center gap-1.5">
              <h2 className="text-base font-semibold text-ink">Key Findings</h2>
              <InfoTooltip
                label="Summary vs Key Findings"
                explanation="Key Findings are standout factual highlights from across your documents, each linked to its exact source page."
              />
            </div>
            <ul className="divide-y divide-border-subtle">
              {latest.result.key_findings.map((f, i) => (
                <li key={i} className="py-4 first:pt-0 last:pb-0">
                  <div className="mb-1 flex items-center justify-between gap-2 text-xs">
                    <Link
                      href={`/w/${workspaceId}/library/${f.document_id}`}
                      className="min-w-0 truncate font-semibold text-accent hover:underline"
                    >
                      {f.document_title}
                    </Link>
                    <span className="shrink-0 font-medium text-ink-muted">
                      Page {f.page_number}
                    </span>
                  </div>
                  <p className="text-sm leading-relaxed text-ink">{f.finding}</p>
                </li>
              ))}
            </ul>
          </section>

          {latest.result.metric_highlights.length > 0 && (
            <section className="rounded-2xl border border-border-subtle bg-surface p-6 shadow-card">
              <h2 className="mb-4 text-base font-semibold text-ink">
                Notable Figures
              </h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {latest.result.metric_highlights.map((m, idx) => (
                  <div
                    key={idx}
                    className="rounded-xl bg-canvas/70 p-4"
                  >
                    <p className="text-lg font-semibold text-accent">
                      {m.metric}
                    </p>
                    <p className="mt-1 text-xs leading-relaxed text-ink-secondary">
                      {m.context}
                    </p>
                    <p className="mt-2 truncate text-[11px] font-medium text-ink-muted">
                      {m.document_title} · Page {m.page_number}
                    </p>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </WorkspaceShell>
  );
}
