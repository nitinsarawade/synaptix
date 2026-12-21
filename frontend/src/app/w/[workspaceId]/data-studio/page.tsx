"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import type * as echarts from "echarts";
import {
  BarChart3,
  ChevronDown,
  ChevronRight,
  Download,
  Play,
  RotateCcw,
  Table as TableIcon,
  X,
} from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { EChartView } from "@/components/EChartView";
import { InfoTooltip } from "@/components/InfoTooltip";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import {
  type AnalyticsQueryResponse,
  type DatasetDrilldownResponse,
  type DatasetItem,
  type DatasetProfile,
  apiRequest,
} from "@/lib/api";

function downloadTextOrUri(href: string, filename: string) {
  const link = document.createElement("a");
  link.href = href;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
}

function escapeCsvCell(val: unknown): string {
  const raw = val === null || val === undefined ? "" : String(val);
  if (raw.includes(",") || raw.includes('"') || raw.includes("\n")) {
    return `"${raw.replace(/"/g, '""')}"`;
  }
  return raw;
}

export default function DataStudioPage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;

  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>("");
  const [profile, setProfile] = useState<DatasetProfile | null>(null);
  const [chartType, setChartType] = useState<"bar" | "line" | "scatter" | "pie">(
    "bar",
  );
  const [dimension, setDimension] = useState<string>("");
  const [metricCol, setMetricCol] = useState<string>("");
  const [aggregation, setAggregation] = useState<
    "count" | "sum" | "avg" | "min" | "max"
  >("avg");
  const [filterText, setFilterText] = useState<string>("");
  const [dateColumn, setDateColumn] = useState<string>("");
  const [dateFrom, setDateFrom] = useState<string>("");
  const [dateTo, setDateTo] = useState<string>("");
  const [viewMode, setViewMode] = useState<"both" | "chart" | "table">("both");

  const [result, setResult] = useState<AnalyticsQueryResponse | null>(null);
  const [drilldown, setDrilldown] = useState<DatasetDrilldownResponse | null>(
    null,
  );
  const [drillLoading, setDrillLoading] = useState(false);
  const [showTechnicalDetails, setShowTechnicalDetails] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const chartInstanceRef = useRef<echarts.ECharts | null>(null);

  const loadDatasets = useCallback(async () => {
    try {
      const list = await apiRequest<DatasetItem[]>(
        `/api/v1/workspaces/${workspaceId}/datasets`,
      );
      setDatasets(list);
      if (list.length > 0 && !selectedDatasetId) {
        const first = list[0];
        setSelectedDatasetId(first.id);
        const cols = Object.keys(first.schema);
        if (cols[0]) setDimension(cols[0]);
        if (cols[1]) setMetricCol(cols[1]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load datasets.");
    }
  }, [workspaceId, selectedDatasetId]);

  useEffect(() => {
    loadDatasets();
  }, [loadDatasets]);

  useEffect(() => {
    if (!selectedDatasetId) return;
    apiRequest<DatasetProfile>(
      `/api/v1/workspaces/${workspaceId}/datasets/${selectedDatasetId}/profile`,
    )
      .then((prof) => {
        setProfile(prof);
        setDateColumn(prof.date_columns?.[0] ?? "");
      })
      .catch(() => undefined);
  }, [workspaceId, selectedDatasetId]);

  const activeDataset = datasets.find((d) => d.id === selectedDatasetId);
  const columns = activeDataset ? Object.keys(activeDataset.schema) : [];

  const runAnalyticsQuery = async () => {
    if (!selectedDatasetId) return;
    setLoading(true);
    setError(null);
    setDrilldown(null);
    try {
      const filters = filterText.trim()
        ? [
            {
              column: dimension || columns[0],
              operator: "like",
              value: `%${filterText.trim()}%`,
            },
          ]
        : [];
      const payload =
        dimension && metricCol
          ? {
              dataset_id: selectedDatasetId,
              query_spec: {
                dataset_id: selectedDatasetId,
                filters,
                group_by: [dimension],
                metrics: [
                  {
                    column: metricCol,
                    agg: aggregation,
                    alias: `${aggregation}_${metricCol}`,
                  },
                ],
                chart_type: chartType,
                date_column: dateColumn && (dateFrom || dateTo) ? dateColumn : null,
                date_from: dateFrom || null,
                date_to: dateTo || null,
              },
            }
          : { dataset_id: selectedDatasetId };

      const res = await apiRequest<AnalyticsQueryResponse>(
        `/api/v1/workspaces/${workspaceId}/analytics/query`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      );
      setResult(res);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not generate chart.",
      );
    } finally {
      setLoading(false);
    }
  };

  const handleRunQuery = async (e: React.FormEvent) => {
    e.preventDefault();
    await runAnalyticsQuery();
  };

  const handleResetFilters = () => {
    setFilterText("");
    setDateFrom("");
    setDateTo("");
    setDrilldown(null);
  };

  const handlePointClick = useCallback(
    async (categoryValue: string) => {
      if (!selectedDatasetId || !dimension) return;
      setDrillLoading(true);
      try {
        const qs = new URLSearchParams({
          filter_column: dimension,
          filter_value: categoryValue,
          limit: "100",
        });
        const res = await apiRequest<DatasetDrilldownResponse>(
          `/api/v1/workspaces/${workspaceId}/datasets/${selectedDatasetId}/rows?${qs.toString()}`,
        );
        setDrilldown(res);
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Could not load matching underlying rows.",
        );
      } finally {
        setDrillLoading(false);
      }
    },
    [workspaceId, selectedDatasetId, dimension],
  );

  const handleExportChartPng = () => {
    if (!chartInstanceRef.current) return;
    const url = chartInstanceRef.current.getDataURL({
      type: "png",
      pixelRatio: 2,
      backgroundColor: "#ffffff",
    });
    downloadTextOrUri(url, `${result?.dataset_name || "chart"}.png`);
  };

  const handleExportCsv = () => {
    const cols = drilldown ? drilldown.columns : result?.columns ?? [];
    const rows = drilldown ? drilldown.rows : result?.rows ?? [];
    if (cols.length === 0) return;
    const lines = [
      cols.map(escapeCsvCell).join(","),
      ...rows.map((r) => cols.map((c) => escapeCsvCell(r[c])).join(",")),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    downloadTextOrUri(
      url,
      `${result?.dataset_name || "analytics"}_filtered.csv`,
    );
    URL.revokeObjectURL(url);
  };

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="Data Studio"
      subtitle="Interactive charts, filters, row drill-down, and CSV/PNG exports"
    >
      {error && <AlertBanner tone="error" message={error} />}

      {datasets.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border-strong bg-surface p-12 text-center shadow-card">
          <BarChart3 className="mx-auto mb-3 h-8 w-8 text-accent" />
          <h2 className="text-base font-semibold text-ink">
            No tables available yet
          </h2>
          <p className="mt-1 text-xs text-ink-muted">
            Upload a CSV, Excel file, or PDF with tables in My Documents to
            explore charts here.
          </p>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <form
            onSubmit={handleRunQuery}
            className="space-y-4 rounded-2xl border border-border-subtle bg-surface p-5 shadow-card lg:col-span-4 lg:self-start"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5">
                <h2 className="text-sm font-semibold text-ink">
                  Chart & Filter Controls
                </h2>
                <InfoTooltip
                  label="How Charts Work"
                  explanation="Pick a column to group by, choose a metric calculation, and click any chart bar or slice to drill down into underlying rows."
                />
              </div>
              {(filterText || dateFrom || dateTo) && (
                <button
                  type="button"
                  onClick={handleResetFilters}
                  className="inline-flex items-center gap-1 text-[11px] font-semibold text-accent hover:underline"
                >
                  <RotateCcw className="h-3 w-3" />
                  <span>Reset</span>
                </button>
              )}
            </div>

            <div>
              <label
                htmlFor="ds-select"
                className="mb-1 block text-xs font-medium text-ink-muted"
              >
                Table or Spreadsheet
              </label>
              <select
                id="ds-select"
                value={selectedDatasetId}
                onChange={(e) => {
                  const id = e.target.value;
                  setSelectedDatasetId(id);
                  const found = datasets.find((d) => d.id === id);
                  const cols = found ? Object.keys(found.schema) : [];
                  setDimension(cols[0] ?? "");
                  setMetricCol(cols[1] ?? cols[0] ?? "");
                  setDrilldown(null);
                }}
                className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs font-medium text-ink"
              >
                {datasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} ({d.row_count} rows)
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="dim-select"
                className="mb-1 block text-xs font-medium text-ink-muted"
              >
                Category / Group By
              </label>
              <select
                id="dim-select"
                value={dimension}
                onChange={(e) => setDimension(e.target.value)}
                className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs font-medium text-ink"
              >
                {columns.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="metric-select"
                  className="mb-1 block text-xs font-medium text-ink-muted"
                >
                  Value Column
                </label>
                <select
                  id="metric-select"
                  value={metricCol}
                  onChange={(e) => setMetricCol(e.target.value)}
                  className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs font-medium text-ink"
                >
                  {columns.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label
                  htmlFor="agg-select"
                  className="mb-1 block text-xs font-medium text-ink-muted"
                >
                  Calculation
                </label>
                <select
                  id="agg-select"
                  value={aggregation}
                  onChange={(e) =>
                    setAggregation(
                      e.target.value as "count" | "sum" | "avg" | "min" | "max",
                    )
                  }
                  className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs font-medium text-ink"
                >
                  <option value="avg">Average</option>
                  <option value="sum">Total (Sum)</option>
                  <option value="count">Row Count</option>
                  <option value="min">Minimum</option>
                  <option value="max">Maximum</option>
                </select>
              </div>
            </div>

            <div>
              <label
                htmlFor="chart-select"
                className="mb-1 block text-xs font-medium text-ink-muted"
              >
                Chart Style
              </label>
              <select
                id="chart-select"
                value={chartType}
                onChange={(e) =>
                  setChartType(
                    e.target.value as "bar" | "line" | "scatter" | "pie",
                  )
                }
                className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs font-medium text-ink"
              >
                <option value="bar">Bar Chart</option>
                <option value="line">Line Chart</option>
                <option value="scatter">Scatter Plot</option>
                <option value="pie">Pie Breakdown</option>
              </select>
            </div>

            <div className="space-y-3 border-t border-border-subtle pt-3">
              <div>
                <label
                  htmlFor="filter-text"
                  className="mb-1 block text-xs font-medium text-ink-muted"
                >
                  Filter Category Contains (Optional)
                </label>
                <input
                  id="filter-text"
                  type="text"
                  placeholder="e.g. North or Cardiology"
                  value={filterText}
                  onChange={(e) => setFilterText(e.target.value)}
                  className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs text-ink placeholder:text-ink-muted"
                />
              </div>

              {(profile?.date_columns?.length ?? 0) > 0 && (
                <div className="space-y-2">
                  <label
                    htmlFor="date-col-select"
                    className="block text-xs font-medium text-ink-muted"
                  >
                    Date / Period Range ({dateColumn})
                  </label>
                  <select
                    id="date-col-select"
                    value={dateColumn}
                    onChange={(e) => setDateColumn(e.target.value)}
                    className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-1.5 text-xs text-ink"
                  >
                    {profile?.date_columns.map((dc) => (
                      <option key={dc} value={dc}>
                        {dc}
                      </option>
                    ))}
                  </select>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      aria-label="Date range start"
                      placeholder="From (e.g. 2026-Q1)"
                      value={dateFrom}
                      onChange={(e) => setDateFrom(e.target.value)}
                      className="w-full rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs text-ink"
                    />
                    <input
                      type="text"
                      aria-label="Date range end"
                      placeholder="To (e.g. 2026-Q4)"
                      value={dateTo}
                      onChange={(e) => setDateTo(e.target.value)}
                      className="w-full rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs text-ink"
                    />
                  </div>
                </div>
              )}
            </div>

            <button
              type="submit"
              disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-[10px] bg-accent px-4 py-2.5 text-sm font-semibold text-accent-ink shadow-card hover:opacity-95 disabled:opacity-50"
            >
              <Play className="h-4 w-4" />
              <span>{loading ? "Preparing chart..." : "Generate Chart"}</span>
            </button>
          </form>

          <section className="min-w-0 space-y-5 lg:col-span-8">
            {result ? (
              <>
                {/* Toolbar: View Switch & Exports */}
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border-subtle bg-surface px-4 py-3 shadow-card">
                  <div className="flex items-center gap-1 rounded-xl bg-canvas p-1">
                    {(["both", "chart", "table"] as const).map((mode) => (
                      <button
                        key={mode}
                        type="button"
                        onClick={() => setViewMode(mode)}
                        className={`rounded-lg px-3 py-1.5 text-xs font-semibold capitalize transition ${
                          viewMode === mode
                            ? "bg-accent text-accent-ink"
                            : "text-ink-secondary hover:text-ink"
                        }`}
                      >
                        {mode === "both" ? "Chart + Table" : `${mode} Only`}
                      </button>
                    ))}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={handleExportChartPng}
                      disabled={viewMode === "table"}
                      className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-1.5 text-xs font-semibold text-ink hover:bg-surface-elevated disabled:opacity-40"
                    >
                      <Download className="h-3.5 w-3.5 text-accent" />
                      <span>Export PNG</span>
                    </button>
                    <button
                      type="button"
                      onClick={handleExportCsv}
                      className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-canvas px-3 py-1.5 text-xs font-semibold text-ink hover:bg-surface-elevated"
                    >
                      <Download className="h-3.5 w-3.5 text-accent" />
                      <span>Export CSV</span>
                    </button>
                  </div>
                </div>

                {viewMode !== "table" && (
                  <div className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <h2 className="text-sm font-semibold text-ink">
                        {result.dataset_name}
                      </h2>
                      <span className="text-xs text-ink-muted">
                        Click any bar or slice to inspect matching rows
                      </span>
                    </div>
                    <EChartView
                      option={result.echarts_config}
                      height={360}
                      enableZoom
                      onPointClick={handlePointClick}
                      onChartReady={(inst) => {
                        chartInstanceRef.current = inst;
                      }}
                      caption={`Showing ${aggregation.toUpperCase()} of ${metricCol || "values"} grouped by ${dimension || "category"}.`}
                    />
                  </div>
                )}

                {drillLoading && (
                  <p className="text-xs text-ink-muted">
                    Loading underlying rows for selected point...
                  </p>
                )}

                {drilldown && (
                  <div className="rounded-2xl border border-accent/40 bg-surface p-5 shadow-card">
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold text-ink">
                          Drill-Down Rows · {drilldown.filter_column} = “
                          {drilldown.filter_value}”
                        </h3>
                        <p className="text-xs text-ink-muted">
                          Showing {drilldown.total_returned} matching row
                          {drilldown.total_returned === 1 ? "" : "s"}.
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => setDrilldown(null)}
                        aria-label="Close drill-down"
                        className="rounded-lg p-1.5 text-ink-muted hover:bg-surface-elevated hover:text-ink"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                    <div className="overflow-x-auto rounded-xl border border-border-subtle">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-surface-elevated text-ink-secondary">
                          <tr>
                            {drilldown.columns.map((c) => (
                              <th key={c} className="px-3 py-2 font-semibold">
                                {c}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border-subtle bg-surface">
                          {drilldown.rows.map((r, idx) => (
                            <tr key={idx}>
                              {drilldown.columns.map((c) => (
                                <td key={c} className="px-3 py-2 text-ink">
                                  {String(r[c] ?? "")}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {viewMode !== "chart" && (
                  <div className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card">
                    <div className="mb-3 flex items-center gap-1.5">
                      <h3 className="text-sm font-semibold text-ink">
                        Summary Table
                      </h3>
                      <InfoTooltip
                        label="Summary Table"
                        explanation="Exact numeric values computed directly from your uploaded spreadsheet without estimates."
                      />
                    </div>
                    <div className="overflow-x-auto rounded-xl border border-border-subtle">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-surface-elevated text-ink-secondary">
                          <tr>
                            {result.columns.map((c) => (
                              <th
                                key={c}
                                className="px-3.5 py-2.5 font-semibold"
                              >
                                {c.replace(/_/g, " ")}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border-subtle bg-surface">
                          {result.rows.slice(0, 50).map((row, idx) => (
                            <tr key={idx}>
                              {result.columns.map((c) => (
                                <td key={c} className="px-3.5 py-2.5 text-ink">
                                  {String(row[c] ?? "")}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    <div className="mt-4 border-t border-border-subtle pt-3">
                      <button
                        type="button"
                        onClick={() => setShowTechnicalDetails((v) => !v)}
                        className="inline-flex items-center gap-1.5 text-xs font-medium text-ink-muted hover:text-ink"
                      >
                        {showTechnicalDetails ? (
                          <ChevronDown className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronRight className="h-3.5 w-3.5" />
                        )}
                        <span>Technical query details</span>
                      </button>
                      {showTechnicalDetails && (
                        <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-all rounded-xl border border-border-subtle bg-canvas p-3 font-mono text-xs text-ink-secondary">
                          {result.sql_lineage}
                        </pre>
                      )}
                    </div>
                  </div>
                )}
              </>
            ) : (
              <div className="flex h-full min-h-[300px] flex-col items-center justify-center rounded-2xl border border-dashed border-border-strong bg-surface p-10 text-center shadow-card">
                <TableIcon className="mb-3 h-8 w-8 text-accent" />
                <p className="text-sm font-semibold text-ink">
                  Select columns and click “Generate Chart”
                </p>
                <p className="mt-1 text-xs text-ink-muted">
                  All calculations run on your private workspace data.
                </p>
              </div>
            )}
          </section>
        </div>
      )}
    </WorkspaceShell>
  );
}
