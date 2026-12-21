"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  Download,
  ListTree,
  MessageSquareText,
  Table as TableIcon,
} from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { DocumentSharingPanel } from "@/components/DocumentSharingPanel";
import { InfoTooltip } from "@/components/InfoTooltip";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import {
  type DocumentDetail,
  apiRequest,
  downloadViaSignedUrl,
} from "@/lib/api";

function DocumentDetailContent() {
  const params = useParams<{ workspaceId: string; docId: string }>();
  const searchParams = useSearchParams();
  const { workspaceId, docId } = params;

  const initialPageParam = Number(searchParams.get("page") || "");
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [activeTab, setActiveTab] = useState<"summary" | "outline" | "tables">(
    "summary",
  );
  const [selectedPage, setSelectedPage] = useState<number | "all">(
    Number.isFinite(initialPageParam) && initialPageParam > 0
      ? initialPageParam
      : "all",
  );
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<DocumentDetail>(
      `/api/v1/workspaces/${workspaceId}/documents/${docId}`,
    )
      .then(setDetail)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Could not load document."),
      );
  }, [workspaceId, docId]);

  const pages = useMemo(
    () =>
      detail
        ? Array.from(new Set(detail.chunks.map((c) => c.page_number))).sort(
            (a, b) => a - b,
          )
        : [],
    [detail],
  );

  const visiblePassages = useMemo(
    () =>
      detail
        ? detail.chunks.filter(
            (c) => selectedPage === "all" || c.page_number === selectedPage,
          )
        : [],
    [detail, selectedPage],
  );

  const keyFindings = useMemo(() => {
    if (!detail) return [];
    const seen = new Set<string>();
    const items: Array<{ page: number; text: string }> = [];
    for (const chunk of detail.chunks) {
      for (const sentence of chunk.content_text.split(/(?<=[.!?])\s+|\n+/)) {
        const clean = sentence.trim();
        if (clean.length < 36 || clean.length > 260) continue;
        const norm = clean.toLowerCase();
        if (seen.has(norm)) continue;
        seen.add(norm);
        items.push({ page: chunk.page_number, text: clean });
        if (items.length >= 4) return items;
      }
    }
    return items;
  }, [detail]);

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title={detail?.title ?? "Document Intelligence"}
      subtitle="Summary, key findings, outline, tables, and readable source text"
    >
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <Link
          href={`/w/${workspaceId}/library`}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink-secondary hover:text-ink"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to My Documents</span>
        </Link>

        {detail && (
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="rounded-full bg-surface px-3 py-1 text-xs font-medium text-ink-secondary shadow-card">
              {detail.version?.page_count ?? 1} page
              {(detail.version?.page_count ?? 1) === 1 ? "" : "s"} ·{" "}
              {((detail.version?.byte_size ?? 0) / 1024).toFixed(1)} KB
            </span>

            <button
              type="button"
              onClick={() =>
                downloadViaSignedUrl(workspaceId, detail.id, detail.title)
              }
              className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-subtle bg-surface px-3.5 py-2 text-xs font-semibold text-ink shadow-card hover:bg-surface-elevated"
            >
              <Download className="h-3.5 w-3.5" />
              <span>Download Original</span>
            </button>

            <Link
              href={`/w/${workspaceId}/assistant?docId=${detail.id}`}
              className="inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-4 py-2 text-xs font-semibold text-accent-ink shadow-card hover:opacity-95"
            >
              <MessageSquareText className="h-3.5 w-3.5" />
              <span>Ask About This Document</span>
            </Link>
          </div>
        )}
      </div>

      {error && <AlertBanner tone="error" message={error} />}

      {detail && (
        <div className="mb-6">
          <DocumentSharingPanel
            workspaceId={workspaceId}
            docId={detail.id}
            access={detail.access ?? null}
            onChanged={() => {
              apiRequest<DocumentDetail>(
                `/api/v1/workspaces/${workspaceId}/documents/${docId}`,
              )
                .then(setDetail)
                .catch(() => undefined);
            }}
          />
        </div>
      )}

      {!detail ? (
        <p className="text-sm text-ink-muted">Preparing document view...</p>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left (~55%): Document Viewer */}
          <section className="flex min-w-0 flex-col rounded-2xl border border-border-subtle bg-surface shadow-card lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border-subtle px-5 py-3.5">
              <div className="flex items-center gap-2">
                <BookOpen className="h-4 w-4 text-accent" />
                <h2 className="text-sm font-semibold text-ink">Document Text</h2>
              </div>

              <div className="flex items-center gap-2">
                <label htmlFor="page-filter" className="text-xs text-ink-muted">
                  Show:
                </label>
                <select
                  id="page-filter"
                  value={selectedPage}
                  onChange={(e) =>
                    setSelectedPage(
                      e.target.value === "all" ? "all" : Number(e.target.value),
                    )
                  }
                  className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1 text-xs font-medium text-ink"
                >
                  <option value="all">
                    All pages ({detail.version?.page_count ?? pages.length})
                  </option>
                  {pages.map((p) => (
                    <option key={p} value={p}>
                      Page {p}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="max-h-[68vh] space-y-4 overflow-y-auto p-5">
              {visiblePassages.length === 0 ? (
                <p className="text-sm text-ink-muted">
                  No readable text was found on the selected page.
                </p>
              ) : (
                visiblePassages.map((passage) => (
                  <article
                    key={passage.id}
                    className="rounded-xl bg-canvas/60 p-4"
                  >
                    <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-accent">
                      Page {passage.page_number}
                    </p>
                    <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">
                      {passage.content_text}
                    </p>
                  </article>
                ))
              )}
            </div>
          </section>

          {/* Right (~45%): Summary, Key Findings, Outline, Tables */}
          <aside className="flex min-w-0 flex-col rounded-2xl border border-border-subtle bg-surface shadow-card lg:col-span-5">
            <div className="flex border-b border-border-subtle px-3 pt-2">
              {[
                { id: "summary", label: "Summary & Findings", icon: BookOpen },
                {
                  id: "outline",
                  label: `Outline (${detail.sections.length})`,
                  icon: ListTree,
                },
                {
                  id: "tables",
                  label: `Tables (${detail.tables.length})`,
                  icon: TableIcon,
                },
              ].map((tab) => {
                const Icon = tab.icon;
                const active = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() =>
                      setActiveTab(tab.id as "summary" | "outline" | "tables")
                    }
                    className={`flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-xs font-semibold transition ${
                      active
                        ? "border-accent text-accent"
                        : "border-transparent text-ink-muted hover:text-ink"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    <span>{tab.label}</span>
                  </button>
                );
              })}
            </div>

            <div className="max-h-[68vh] overflow-y-auto p-5">
              {activeTab === "summary" && (
                <div className="space-y-6">
                  <div>
                    <div className="flex items-center gap-1.5">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                        Executive Summary
                      </h3>
                      <InfoTooltip
                        label="Summary vs Key Findings"
                        explanation="Executive Summary gives a quick overview of what the document covers; Key Findings spotlight specific factual statements."
                      />
                    </div>
                    <p className="mt-2 text-sm leading-relaxed text-ink-secondary">
                      {detail.version?.overview?.summary ||
                        "Summary extracted from this document."}
                    </p>
                  </div>

                  {keyFindings.length > 0 && (
                    <div>
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
                        Key Findings
                      </h3>
                      <ul className="mt-2.5 space-y-2.5">
                        {keyFindings.map((item, idx) => (
                          <li
                            key={idx}
                            className="flex items-start gap-2.5 rounded-xl bg-canvas/70 p-3 text-xs leading-relaxed text-ink"
                          >
                            <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                            <div className="flex-1">
                              <span>{item.text}</span>
                              <button
                                type="button"
                                onClick={() => setSelectedPage(item.page)}
                                className="ml-2 font-semibold text-accent hover:underline"
                              >
                                Page {item.page}
                              </button>
                            </div>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  <dl className="grid grid-cols-3 gap-3 rounded-xl bg-canvas/60 p-4 text-xs">
                    <div>
                      <dt className="text-ink-muted">Pages</dt>
                      <dd className="mt-0.5 text-sm font-semibold text-ink">
                        {detail.version?.page_count ?? 1}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-ink-muted">Sections</dt>
                      <dd className="mt-0.5 text-sm font-semibold text-ink">
                        {detail.sections.length}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-ink-muted">Tables</dt>
                      <dd className="mt-0.5 text-sm font-semibold text-ink">
                        {detail.tables.length}
                      </dd>
                    </div>
                  </dl>
                </div>
              )}

              {activeTab === "outline" && (
                <div className="space-y-2">
                  {detail.sections.length === 0 ? (
                    <p className="text-xs text-ink-muted">
                      No section headings were detected in this document.
                    </p>
                  ) : (
                    detail.sections.map((sec) => (
                      <button
                        key={sec.id}
                        type="button"
                        onClick={() => setSelectedPage(sec.page_start)}
                        className="flex w-full items-center justify-between rounded-xl bg-canvas/70 px-3 py-2.5 text-left text-xs hover:bg-surface-elevated"
                      >
                        <span
                          className="font-medium text-ink"
                          style={{
                            paddingLeft: `${(sec.heading_level - 1) * 12}px`,
                          }}
                        >
                          {sec.title}
                        </span>
                        <span className="shrink-0 font-medium text-accent">
                          Page {sec.page_start}
                        </span>
                      </button>
                    ))
                  )}
                </div>
              )}

              {activeTab === "tables" && (
                <div className="space-y-4">
                  {detail.tables.length === 0 ? (
                    <p className="text-xs text-ink-muted">
                      No structured tables were extracted from this document.
                    </p>
                  ) : (
                    detail.tables.map((t) => (
                      <div
                        key={t.id}
                        className="overflow-hidden rounded-xl border border-border-subtle bg-canvas"
                      >
                        <div className="flex items-center justify-between border-b border-border-subtle bg-surface-elevated px-3 py-2 text-xs">
                          <span className="font-semibold text-ink">
                            {t.caption || `Table ${t.table_index}`}
                          </span>
                          <span className="text-ink-muted">
                            Page {t.page_number} · {t.row_count} rows
                          </span>
                        </div>
                        <div className="overflow-x-auto">
                          <table className="w-full text-left text-xs">
                            <thead className="bg-surface text-ink-secondary">
                              <tr>
                                {t.headers.map((h, i) => (
                                  <th
                                    key={i}
                                    className="border-b border-border-subtle px-2.5 py-1.5 font-semibold"
                                  >
                                    {h}
                                  </th>
                                ))}
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-border-subtle bg-surface">
                              {t.preview_rows.slice(0, 8).map((row, rIdx) => (
                                <tr key={rIdx}>
                                  {row.map((cell, cIdx) => (
                                    <td
                                      key={cIdx}
                                      className="px-2.5 py-1.5 text-ink"
                                    >
                                      {String(cell ?? "")}
                                    </td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>
          </aside>
        </div>
      )}
    </WorkspaceShell>
  );
}

export default function DocumentDetailPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-canvas text-sm text-ink-muted">
          Preparing document view...
        </div>
      }
    >
      <DocumentDetailContent />
    </Suspense>
  );
}
