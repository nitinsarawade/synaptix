"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { GitCompare } from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import { type DocumentItem, apiRequest } from "@/lib/api";

interface ComparisonResult {
  id: string;
  result: {
    documents: Array<{ id: string; title: string }>;
    topics: Array<{
      topic: string;
      status: string;
      evidence_by_document: Record<
        string,
        Array<{ page_number: number; excerpt: string }>
      >;
    }>;
  };
}

export default function ComparePage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;

  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [topicsInput, setTopicsInput] = useState(
    "Key findings, Performance metrics, Recommendations",
  );
  const [latest, setLatest] = useState<ComparisonResult | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [docList, history] = await Promise.all([
        apiRequest<DocumentItem[]>(
          `/api/v1/workspaces/${workspaceId}/documents`,
        ),
        apiRequest<ComparisonResult[]>(
          `/api/v1/workspaces/${workspaceId}/compare`,
        ),
      ]);
      setDocs(docList);
      if (docList.length >= 2 && selectedIds.length === 0) {
        setSelectedIds(docList.slice(0, 2).map((d) => d.id));
      }
      if (history.length > 0 && !latest) {
        setLatest(history[0]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load documents.");
    }
  }, [workspaceId, selectedIds.length, latest]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCompare = async (e: React.FormEvent) => {
    e.preventDefault();
    if (selectedIds.length < 2) {
      setError("Select at least 2 documents to compare.");
      return;
    }
    setRunning(true);
    setError(null);
    try {
      const topics = topicsInput
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean);
      const res = await apiRequest<ComparisonResult>(
        `/api/v1/workspaces/${workspaceId}/compare`,
        {
          method: "POST",
          body: JSON.stringify({ document_ids: selectedIds, topics }),
        },
      );
      setLatest(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comparison failed.");
    } finally {
      setRunning(false);
    }
  };

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="Compare Documents"
      subtitle="See how two or more files address the same topics side by side"
    >
      {error && <AlertBanner tone="error" message={error} />}

      <form
        onSubmit={handleCompare}
        className="mb-8 space-y-4 rounded-xl border border-border-subtle bg-surface p-5 shadow-card"
      >
        <div className="grid gap-4 lg:grid-cols-2">
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-ink-muted">
              Select 2 or More Documents
            </p>
            <div className="max-h-40 space-y-1.5 overflow-y-auto">
              {docs.map((d) => (
                <label
                  key={d.id}
                  className="flex cursor-pointer items-center gap-2 rounded-lg border border-border-subtle bg-canvas px-3 py-2 text-xs text-ink hover:border-border-strong"
                >
                  <input
                    type="checkbox"
                    checked={selectedIds.includes(d.id)}
                    onChange={() =>
                      setSelectedIds((prev) =>
                        prev.includes(d.id)
                          ? prev.filter((x) => x !== d.id)
                          : [...prev, d.id],
                      )
                    }
                    className="accent-accent"
                  />
                  <span className="truncate">{d.title}</span>
                </label>
              ))}
            </div>
          </div>

          <div className="flex flex-col justify-between gap-3">
            <div>
              <label
                htmlFor="compare-topics"
                className="mb-2 block text-xs font-semibold uppercase tracking-wider text-ink-muted"
              >
                Topics to Compare (comma-separated)
              </label>
              <textarea
                id="compare-topics"
                rows={3}
                value={topicsInput}
                onChange={(e) => setTopicsInput(e.target.value)}
                className="w-full rounded-lg border border-border-subtle bg-canvas p-3 text-xs text-ink"
              />
            </div>

            <button
              type="submit"
              disabled={running || selectedIds.length < 2}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-accent-ink shadow-card hover:opacity-95 disabled:opacity-50"
            >
              <GitCompare className="h-4 w-4" />
              <span>{running ? "Comparing..." : "Compare Selected Documents"}</span>
            </button>
          </div>
        </div>
      </form>

      {latest && (
        <div className="overflow-x-auto rounded-2xl border border-border-subtle bg-surface shadow-card">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border-subtle bg-surface-elevated text-ink">
              <tr>
                <th className="px-4 py-3 font-semibold">Topic</th>
                {latest.result.documents.map((doc) => (
                  <th key={doc.id} className="px-4 py-3 font-semibold">
                    {doc.title}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {latest.result.topics.map((row) => (
                <tr key={row.topic} className="align-top">
                  <td className="px-4 py-4 font-semibold text-ink">
                    {row.topic}
                  </td>
                  {latest.result.documents.map((doc) => {
                    const items = row.evidence_by_document[doc.id] ?? [];
                    return (
                      <td key={doc.id} className="px-4 py-4 text-ink-secondary">
                        {items.length === 0 ? (
                          <span className="italic text-ink-muted">
                            No direct mention found
                          </span>
                        ) : (
                          <div className="space-y-2">
                            {items.map((ev, i) => (
                              <div
                                key={i}
                                className="rounded-lg border border-border-subtle bg-canvas/70 p-2.5"
                              >
                                <span className="font-semibold text-accent">
                                  Page {ev.page_number}
                                </span>
                                <p className="mt-1">{ev.excerpt}</p>
                              </div>
                            ))}
                          </div>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </WorkspaceShell>
  );
}
