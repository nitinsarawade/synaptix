"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Download, FileDown } from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { InfoTooltip } from "@/components/InfoTooltip";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import { apiRequest, downloadAuthorizedBlob } from "@/lib/api";

interface ExportItem {
  id: string;
  title: string;
  export_format: string;
  byte_size: number;
  status: string;
  created_at: string;
}

export default function ExportsPage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;

  const [exportsList, setExportsList] = useState<ExportItem[]>([]);
  const [title, setTitle] = useState("Synaptix Research Brief");
  const [format, setFormat] = useState<"pdf" | "md" | "json" | "csv">("pdf");
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadExports = useCallback(async () => {
    try {
      const data = await apiRequest<ExportItem[]>(
        `/api/v1/workspaces/${workspaceId}/exports`,
      );
      setExportsList(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load exports.");
    }
  }, [workspaceId]);

  useEffect(() => {
    loadExports();
  }, [loadExports]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setGenerating(true);
    setError(null);
    try {
      await apiRequest(`/api/v1/workspaces/${workspaceId}/exports`, {
        method: "POST",
        body: JSON.stringify({ title, export_format: format }),
      });
      await loadExports();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create export.");
    } finally {
      setGenerating(false);
    }
  };

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="Exports"
      subtitle="Download clean reports of your document findings"
    >
      {error && <AlertBanner tone="error" message={error} />}

      <form
        onSubmit={handleGenerate}
        className="mb-8 grid gap-4 rounded-2xl border border-border-subtle bg-surface p-5 shadow-card sm:grid-cols-12 sm:items-end"
      >
        <div className="sm:col-span-6">
          <div className="mb-1.5 flex items-center gap-1">
            <label
              htmlFor="exp-title"
              className="text-xs font-medium text-ink-secondary"
            >
              Report Title
            </label>
            <InfoTooltip
              label="What Gets Exported"
              explanation="Exports bundle your workspace document list and extracted key findings with page numbers into a portable file."
            />
          </div>
          <input
            id="exp-title"
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
          />
        </div>

        <div className="sm:col-span-3">
          <label
            htmlFor="exp-format"
            className="mb-1.5 block text-xs font-medium text-ink-secondary"
          >
            File Format
          </label>
          <select
            id="exp-format"
            value={format}
            onChange={(e) =>
              setFormat(e.target.value as "pdf" | "md" | "json" | "csv")
            }
            className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
          >
            <option value="pdf">PDF Report (.pdf)</option>
            <option value="md">Markdown (.md)</option>
            <option value="json">Structured JSON (.json)</option>
            <option value="csv">Metrics CSV (.csv)</option>
          </select>
        </div>

        <div className="sm:col-span-3">
          <button
            type="submit"
            disabled={generating}
            className="flex w-full items-center justify-center gap-2 rounded-[10px] bg-accent px-4 py-2 text-sm font-semibold text-accent-ink shadow-card hover:opacity-95 disabled:opacity-50"
          >
            <FileDown className="h-4 w-4" />
            <span>{generating ? "Creating..." : "Create Report"}</span>
          </button>
        </div>
      </form>

      {exportsList.length === 0 ? (
        <p className="text-sm text-ink-muted">No reports exported yet.</p>
      ) : (
        <div className="space-y-3">
          {exportsList.map((exp) => (
            <div
              key={exp.id}
              className="flex items-center justify-between rounded-2xl border border-border-subtle bg-surface px-5 py-4 shadow-card"
            >
              <div>
                <h2 className="text-sm font-semibold text-ink">{exp.title}</h2>
                <p className="mt-0.5 text-xs text-ink-muted">
                  .{exp.export_format.toUpperCase()} ·{" "}
                  {(exp.byte_size / 1024).toFixed(1)} KB ·{" "}
                  {new Date(exp.created_at).toLocaleString()}
                </p>
              </div>
              <button
                type="button"
                onClick={() =>
                  downloadAuthorizedBlob(
                    `/api/v1/workspaces/${workspaceId}/exports/${exp.id}/download`,
                    `synaptix-${exp.id}.${exp.export_format}`,
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-surface-elevated px-3.5 py-2 text-xs font-semibold text-ink hover:border-border-strong"
              >
                <Download className="h-3.5 w-3.5 text-accent" />
                <span>Download</span>
              </button>
            </div>
          ))}
        </div>
      )}
    </WorkspaceShell>
  );
}
