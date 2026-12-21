"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  Download,
  FileText,
  MessageSquareText,
  Search,
  Trash2,
} from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { InfoTooltip } from "@/components/InfoTooltip";
import { UploadDropzone } from "@/components/UploadDropzone";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import {
  type AuthConfigResponse,
  type DocumentItem,
  apiRequest,
  downloadViaSignedUrl,
} from "@/lib/api";

function getFriendlyStatus(status: string): string {
  if (status === "completed") return "Ready";
  if (status === "completed_with_warnings") return "Ready (notes)";
  if (status === "processing" || status === "queued") return "Reading...";
  return "Needs review";
}

export default function LibraryPage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;

  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [authConfig, setAuthConfig] = useState<AuthConfigResponse | null>(null);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDocs = useCallback(
    async (query: string) => {
      setLoading(true);
      try {
        const qs = query.trim()
          ? `?search=${encodeURIComponent(query.trim())}`
          : "";
        const [data, cfg] = await Promise.all([
          apiRequest<DocumentItem[]>(
            `/api/v1/workspaces/${workspaceId}/documents${qs}`,
          ),
          apiRequest<AuthConfigResponse>("/api/v1/auth/config").catch(() => null),
        ]);
        setDocs(data);
        if (cfg) setAuthConfig(cfg);
        setError(null);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Could not load your documents.",
        );
      } finally {
        setLoading(false);
      }
    },
    [workspaceId],
  );

  useEffect(() => {
    loadDocs("");
  }, [loadDocs]);

  const handleDelete = async (docId: string, title: string) => {
    if (
      !window.confirm(
        `Remove "${title}" from this workspace? This permanently deletes the document and its extracted summary.`,
      )
    ) {
      return;
    }
    try {
      await apiRequest(`/api/v1/workspaces/${workspaceId}/documents/${docId}`, {
        method: "DELETE",
      });
      await loadDocs(search);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete document.");
    }
  };

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="My Documents"
      subtitle="Upload, search, and open summaries for your workspace files"
    >
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            loadDocs(search);
          }}
          className="flex flex-1 max-w-md items-center gap-2"
        >
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-muted" />
            <input
              type="search"
              placeholder="Search documents by title..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded-[10px] border border-border-subtle bg-surface py-2 pl-9 pr-3 text-sm text-ink placeholder:text-ink-muted shadow-card"
            />
          </div>
          <button
            type="submit"
            className="rounded-[10px] border border-border-subtle bg-surface px-4 py-2 text-xs font-semibold text-ink shadow-card hover:bg-surface-elevated"
          >
            Search
          </button>
        </form>

        <div className="flex items-center gap-2 text-xs text-ink-muted">
          <InfoTooltip
            label="Supported File Formats"
            explanation="Upload PDF, Word (.docx), Text (.txt), Markdown (.md), CSV, or Excel (.xlsx) files up to 50 MB each."
          />
          <span>Up to 50 MB per file</span>
        </div>
      </div>

      <div className="mb-6">
        <UploadDropzone
          workspaceId={workspaceId}
          maxUploadBytes={authConfig?.max_upload_bytes}
          compact
          onSuccess={() => loadDocs(search)}
        />
      </div>

      {error && <AlertBanner tone="error" message={error} />}

      {loading ? (
        <p className="text-sm text-ink-muted">Loading your documents...</p>
      ) : docs.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border-strong bg-surface p-12 text-center shadow-card">
          <FileText className="mx-auto mb-3 h-8 w-8 text-accent" />
          <h2 className="text-base font-semibold text-ink">
            Your library is empty
          </h2>
          <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-ink-muted">
            Upload a PDF, Word document, Markdown file, or spreadsheet. Synaptix
            prepares its summary, outline, and tables automatically.
          </p>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {docs.map((doc) => (
            <article
              key={doc.id}
              className="flex min-w-0 flex-col justify-between rounded-2xl border border-border-subtle bg-surface p-5 shadow-card transition hover:border-border-strong"
            >
              <div className="min-w-0">
                <div className="flex items-start justify-between gap-3">
                  <Link
                    href={`/w/${workspaceId}/library/${doc.id}`}
                    className="flex min-w-0 flex-1 items-start gap-2 font-semibold text-ink hover:text-accent"
                  >
                    <FileText className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                    <span className="min-w-0 break-all line-clamp-2">
                      {doc.title}
                    </span>
                  </Link>
                  <div className="flex shrink-0 flex-col items-end gap-1">
                    <span className="rounded-full bg-surface-elevated px-2.5 py-0.5 text-[11px] font-medium text-ink-secondary">
                      {getFriendlyStatus(doc.parse_status)}
                    </span>
                    <span className="rounded-full bg-surface-elevated px-2.5 py-0.5 text-[10px] font-medium text-ink-muted">
                      {doc.shared_with_me
                        ? "Shared with you"
                        : doc.visibility === "workspace"
                          ? "Workspace"
                          : "Private"}
                    </span>
                  </div>
                </div>

                {doc.overview?.summary && (
                  <p className="mt-3 line-clamp-3 text-xs leading-relaxed text-ink-secondary">
                    {doc.overview.summary}
                  </p>
                )}

                <div className="mt-4 flex flex-wrap gap-2 text-xs text-ink-muted">
                  <span>
                    {doc.page_count ?? 1} page
                    {(doc.page_count ?? 1) === 1 ? "" : "s"}
                  </span>
                  <span>·</span>
                  <span>{doc.overview?.section_count ?? 0} sections</span>
                  <span>·</span>
                  <span>{doc.overview?.table_count ?? 0} tables</span>
                </div>
              </div>

              <div className="mt-5 flex items-center justify-between border-t border-border-subtle pt-3">
                <div className="flex items-center gap-3">
                  <Link
                    href={`/w/${workspaceId}/library/${doc.id}`}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-accent hover:underline"
                  >
                    <span>Open Summary</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                  <Link
                    href={`/w/${workspaceId}/assistant?docId=${doc.id}`}
                    className="inline-flex items-center gap-1 text-xs font-medium text-ink-secondary hover:text-accent"
                  >
                    <MessageSquareText className="h-3.5 w-3.5" />
                    <span>Ask</span>
                  </Link>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    aria-label={`Download ${doc.title}`}
                    onClick={() =>
                      downloadViaSignedUrl(workspaceId, doc.id, doc.title)
                    }
                    className="rounded-lg p-1.5 text-ink-muted hover:bg-surface-elevated hover:text-ink"
                  >
                    <Download className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete ${doc.title}`}
                    onClick={() => handleDelete(doc.id, doc.title)}
                    className="rounded-lg p-1.5 text-ink-muted hover:bg-surface-elevated hover:text-red-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </WorkspaceShell>
  );
}
