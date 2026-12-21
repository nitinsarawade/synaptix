"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Play, Plus, Workflow as WorkflowIcon } from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import { type DocumentItem, apiRequest } from "@/lib/api";

interface WorkflowItem {
  id: string;
  name: string;
  version: number;
  definition: {
    steps: Array<{ step_id: string; name: string; action: string }>;
  };
  recent_runs: Array<{
    id: string;
    status: string;
    started_at: string;
    outputs?: Record<string, unknown>;
  }>;
}

export default function WorkflowsPage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;

  const [workflows, setWorkflows] = useState<WorkflowItem[]>([]);
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [name, setName] = useState("Research Summary Workflow");
  const [creating, setCreating] = useState(false);
  const [runningId, setRunningId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [wfs, docList] = await Promise.all([
        apiRequest<WorkflowItem[]>(
          `/api/v1/workspaces/${workspaceId}/workflows`,
        ),
        apiRequest<DocumentItem[]>(
          `/api/v1/workspaces/${workspaceId}/documents`,
        ),
      ]);
      setWorkflows(wfs);
      setDocs(docList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load workflows.");
    }
  }, [workspaceId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setError(null);
    try {
      await apiRequest(`/api/v1/workspaces/${workspaceId}/workflows`, {
        method: "POST",
        body: JSON.stringify({
          name,
          steps: [
            { step_id: "step_1", name: "Gather key excerpts", action: "extract" },
            { step_id: "step_2", name: "Summarize findings", action: "analyze" },
          ],
        }),
      });
      await loadAll();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not create workflow.",
      );
    } finally {
      setCreating(false);
    }
  };

  const handleRun = async (workflowId: string) => {
    setRunningId(workflowId);
    setError(null);
    try {
      await apiRequest(
        `/api/v1/workspaces/${workspaceId}/workflows/${workflowId}/runs`,
        {
          method: "POST",
          body: JSON.stringify({ document_ids: docs.map((d) => d.id) }),
        },
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Workflow run failed.");
    } finally {
      setRunningId(null);
    }
  };

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="Workflows"
      subtitle="Save and re-run repeatable document analysis steps"
    >
      {error && <AlertBanner tone="error" message={error} />}

      <form
        onSubmit={handleCreate}
        className="mb-8 flex flex-col gap-3 rounded-xl border border-border-subtle bg-surface p-5 shadow-card sm:flex-row sm:items-end"
      >
        <div className="flex-1">
          <label
            htmlFor="wf-name"
            className="mb-1.5 block text-xs font-medium text-ink-secondary"
          >
            Workflow Name
          </label>
          <input
            id="wf-name"
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="w-full rounded-lg border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
          />
        </div>
        <button
          type="submit"
          disabled={creating}
          className="inline-flex items-center gap-2 rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-accent-ink shadow-card hover:opacity-95 disabled:opacity-50"
        >
          <Plus className="h-4 w-4" />
          <span>{creating ? "Saving..." : "Create Workflow"}</span>
        </button>
      </form>

      {workflows.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border-strong bg-surface p-12 text-center shadow-card">
          <WorkflowIcon className="mx-auto mb-3 h-8 w-8 text-accent" />
          <p className="text-sm font-medium text-ink">
            Create your first reusable workflow above.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {workflows.map((wf) => (
            <article
              key={wf.id}
              className="rounded-xl border border-border-subtle bg-surface p-5 shadow-card"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-semibold text-navy dark:text-ink">
                    {wf.name}
                  </h2>
                  <p className="text-xs text-ink-muted">
                    {wf.definition.steps.length} analysis steps
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => handleRun(wf.id)}
                  disabled={runningId === wf.id}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-accent px-3.5 py-2 text-xs font-semibold text-accent-ink shadow-card hover:opacity-95 disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" />
                  <span>
                    {runningId === wf.id ? "Running..." : "Run on Documents"}
                  </span>
                </button>
              </div>

              {wf.recent_runs.length > 0 && (
                <div className="mt-4 space-y-2 border-t border-border-subtle pt-4">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                    Recent Runs
                  </p>
                  {wf.recent_runs.slice(0, 3).map((r) => (
                    <div
                      key={r.id}
                      className="rounded-lg border border-border-subtle bg-canvas/70 p-3 text-xs"
                    >
                      <div className="flex justify-between">
                        <span className="font-semibold capitalize text-accent">
                          {r.status}
                        </span>
                        <span className="text-ink-muted">
                          {new Date(r.started_at).toLocaleString()}
                        </span>
                      </div>
                      {r.outputs && (
                        <pre className="mt-2 max-h-32 overflow-auto text-[11px] text-ink-secondary">
                          {JSON.stringify(r.outputs, null, 2)}
                        </pre>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </WorkspaceShell>
  );
}
