"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  Check,
  Copy,
  Download,
  Info,
  MessageSquarePlus,
  Pencil,
  RefreshCw,
  Send,
  Sparkles,
  Square,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  X,
} from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { InfoTooltip } from "@/components/InfoTooltip";
import { MarkdownAnswer } from "@/components/MarkdownAnswer";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import {
  type AnswerMode,
  type ChatMessage,
  type CitationItem,
  type ConversationDetail,
  type ConversationSummary,
  type DocumentItem,
  apiRequest,
  streamChatMessage,
} from "@/lib/api";
import { type AudienceProfile, useAppPreferences } from "@/lib/theme";

const QUESTIONS_BY_AUDIENCE: Record<AudienceProfile, string[]> = {
  student: [
    "What is the main objective of this material?",
    "Summarize the core concepts and key takeaways.",
    "What examples or results are presented?",
  ],
  corporate: [
    "What is the main objective of this document?",
    "What key performance metrics or figures are reported?",
    "What risks, limitations, or recommendations are mentioned?",
  ],
  researcher: [
    "What is the main objective of this document?",
    "What methodology does the document describe?",
    "What are the key findings?",
    "What limitations are mentioned?",
  ],
};

function AssistantContent() {
  const params = useParams<{ workspaceId: string }>();
  const searchParams = useSearchParams();
  const initialDocId = searchParams.get("docId");
  const initialModeParam = searchParams.get("mode");
  const initialMode: AnswerMode =
    initialModeParam === "business" ||
    initialModeParam === "research" ||
    initialModeParam === "general"
      ? initialModeParam
      : "auto";
  const workspaceId = params.workspaceId;
  const { audience } = useAppPreferences();

  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConv, setActiveConv] = useState<ConversationDetail | null>(null);
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>(
    initialDocId ? [initialDocId] : [],
  );
  const [answerMode, setAnswerMode] = useState<AnswerMode>(initialMode);
  const [query, setQuery] = useState("");
  const [sending, setSending] = useState(false);
  const [streamingText, setStreamingText] = useState<string | null>(null);
  const [lastFailedQuery, setLastFailedQuery] = useState<string | null>(null);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");
  const [inspectedCitation, setInspectedCitation] =
    useState<CitationItem | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const loadSidebar = useCallback(async () => {
    try {
      const [convList, docList] = await Promise.all([
        apiRequest<ConversationSummary[]>(
          `/api/v1/workspaces/${workspaceId}/conversations`,
        ),
        apiRequest<DocumentItem[]>(
          `/api/v1/workspaces/${workspaceId}/documents`,
        ),
      ]);
      setConversations(convList);
      setDocs(docList);
      if (convList.length > 0 && !activeConv) {
        const detail = await apiRequest<ConversationDetail>(
          `/api/v1/workspaces/${workspaceId}/conversations/${convList[0].id}`,
        );
        setActiveConv(detail);
        const firstCit = detail.messages
          .flatMap((m) => m.citations)
          .find(Boolean);
        if (firstCit) setInspectedCitation(firstCit);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load AI Assistant.",
      );
    }
  }, [workspaceId, activeConv]);

  useEffect(() => {
    loadSidebar();
  }, [loadSidebar]);

  const selectConversation = async (convId: string) => {
    try {
      const detail = await apiRequest<ConversationDetail>(
        `/api/v1/workspaces/${workspaceId}/conversations/${convId}`,
      );
      setActiveConv(detail);
      const firstCit = detail.messages
        .flatMap((m) => m.citations)
        .find(Boolean);
      setInspectedCitation(firstCit ?? null);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not open conversation.",
      );
    }
  };

  const createNewSession = async (): Promise<ConversationDetail | null> => {
    const conv = await apiRequest<ConversationDetail>(
      `/api/v1/workspaces/${workspaceId}/conversations`,
      {
        method: "POST",
        body: JSON.stringify({
          title: `Document Q&A (${conversations.length + 1})`,
          document_ids: selectedDocIds,
        }),
      },
    );
    const created: ConversationDetail = { ...conv, messages: [] };
    setConversations((prev) => [created, ...prev]);
    setActiveConv(created);
    setInspectedCitation(null);
    return created;
  };

  const handleRenameSubmit = async (convId: string) => {
    const clean = renameDraft.trim();
    if (!clean) {
      setRenamingId(null);
      return;
    }
    try {
      await apiRequest(`/api/v1/workspaces/${workspaceId}/conversations/${convId}`, {
        method: "PATCH",
        body: JSON.stringify({ title: clean }),
      });
      setConversations((prev) =>
        prev.map((c) => (c.id === convId ? { ...c, title: clean } : c)),
      );
      if (activeConv?.id === convId) {
        setActiveConv({ ...activeConv, title: clean });
      }
      setRenamingId(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rename failed.");
    }
  };

  const handleDeleteConversation = async (convId: string, title: string) => {
    if (!window.confirm(`Delete conversation "${title}"?`)) return;
    try {
      await apiRequest(
        `/api/v1/workspaces/${workspaceId}/conversations/${convId}`,
        { method: "DELETE" },
      );
      const remaining = conversations.filter((c) => c.id !== convId);
      setConversations(remaining);
      if (activeConv?.id === convId) {
        if (remaining.length > 0) {
          await selectConversation(remaining[0].id);
        } else {
          setActiveConv(null);
          setInspectedCitation(null);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed.");
    }
  };

  const handleStopStreaming = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setSending(false);
    setStreamingText(null);
  };

  const sendQuestion = async (textToAsk: string) => {
    const trimmed = textToAsk.trim();
    if (!trimmed || sending) return;
    setSending(true);
    setError(null);
    setLastFailedQuery(null);
    setStreamingText("");

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      let target = activeConv;
      if (!target) {
        target = await createNewSession();
      }
      if (!target) return;

      const optimisticUser: ChatMessage = {
        id: `pending-${Date.now()}`,
        role: "user",
        content: trimmed,
        model_used: null,
        created_at: new Date().toISOString(),
        citations: [],
      };
      setActiveConv((prev) =>
        prev ? { ...prev, messages: [...prev.messages, optimisticUser] } : null,
      );
      setQuery("");

      let completed = false;
      await streamChatMessage(
        workspaceId,
        target.id,
        {
          query: trimmed,
          document_ids: selectedDocIds.length > 0 ? selectedDocIds : undefined,
          mode: answerMode,
        },
        {
          signal: controller.signal,
          onDelta: (partial) => setStreamingText(partial),
          onComplete: (res) => {
            completed = true;
            setStreamingText(null);
            setActiveConv((prev) =>
              prev
                ? {
                    ...prev,
                    messages: [
                      ...prev.messages.filter((m) => m.id !== optimisticUser.id),
                      res.user_message,
                      res.assistant_message,
                    ],
                  }
                : null,
            );
            if (res.assistant_message.citations.length > 0) {
              setInspectedCitation(res.assistant_message.citations[0]);
            } else {
              setInspectedCitation(null);
            }
          },
        },
      );

      if (!completed && !controller.signal.aborted) {
        // Reload conversation to stay consistent if stream closed right after saving
        await selectConversation(target.id);
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setError("Generation stopped by user.");
      } else {
        setError(err instanceof Error ? err.message : "Could not get an answer.");
        setLastFailedQuery(trimmed);
      }
      setStreamingText(null);
    } finally {
      abortRef.current = null;
      setSending(false);
    }
  };

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    await sendQuestion(query);
  };

  const handleFeedback = async (messageId: string, rating: 1 | -1) => {
    await apiRequest(`/api/v1/workspaces/${workspaceId}/feedback`, {
      method: "POST",
      body: JSON.stringify({ message_id: messageId, rating }),
    });
  };

  const toggleDocScope = (id: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  };

  const buildMessageMarkdown = (msg: ChatMessage): string => {
    const lines: string[] = [msg.content];
    if (msg.citations.length > 0) {
      lines.push("", "Sources:");
      for (const cit of msg.citations) {
        const section = cit.section_title ? `, ${cit.section_title}` : "";
        lines.push(
          `[${cit.chip_number}] ${cit.document_title} — Page ${cit.page_number}${section}`,
        );
      }
    }
    return lines.join("\n");
  };

  const handleCopyMessage = async (msg: ChatMessage) => {
    try {
      await navigator.clipboard.writeText(buildMessageMarkdown(msg));
      setCopiedId(msg.id);
      window.setTimeout(() => {
        setCopiedId((prev) => (prev === msg.id ? null : prev));
      }, 1800);
    } catch {
      setError("Could not copy the answer to the clipboard.");
    }
  };

  const handleExportConversation = () => {
    if (!activeConv) return;
    const parts: string[] = [`# ${activeConv.title}`, ""];
    for (const msg of activeConv.messages) {
      parts.push(msg.role === "user" ? "## You" : "## Synaptix", "", msg.content, "");
      if (msg.citations.length > 0) {
        parts.push("### Sources");
        for (const cit of msg.citations) {
          const section = cit.section_title ? `, ${cit.section_title}` : "";
          parts.push(
            `- [${cit.chip_number}] ${cit.document_title} — Page ${cit.page_number}${section}`,
          );
        }
        parts.push("");
      }
    }
    const blob = new Blob([parts.join("\n")], {
      type: "text/markdown;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${
      activeConv.title.replace(/[^\w\- ]+/g, "").trim() || "synaptix-conversation"
    }.md`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  const suggested = QUESTIONS_BY_AUDIENCE[audience];

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="AI Assistant"
      subtitle="Conversational Q&A grounded strictly in your uploaded documents"
    >
      {error && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0 flex-1">
            <AlertBanner tone="error" message={error} />
          </div>
          {lastFailedQuery && !sending && (
            <button
              type="button"
              onClick={() => void sendQuestion(lastFailedQuery)}
              className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-3 py-2 text-xs font-semibold text-ink hover:bg-surface-elevated"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Retry</span>
            </button>
          )}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-12">
        {/* Left: History & Document Scope */}
        <section className="flex min-w-0 flex-col rounded-2xl border border-border-subtle bg-surface p-4 shadow-card lg:col-span-3">
          <button
            type="button"
            onClick={() => void createNewSession()}
            className="mb-4 flex w-full items-center justify-center gap-2 rounded-[10px] bg-accent px-3 py-2.5 text-xs font-semibold text-accent-ink shadow-card hover:opacity-95"
          >
            <MessageSquarePlus className="h-4 w-4" />
            <span>New Conversation</span>
          </button>

          <h2 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            History
          </h2>
          <div className="mb-5 max-h-48 space-y-1 overflow-y-auto">
            {conversations.length === 0 ? (
              <p className="text-xs text-ink-muted">No conversations yet.</p>
            ) : (
              conversations.map((c) => (
                <div
                  key={c.id}
                  className={`group flex items-center justify-between gap-1 rounded-[10px] px-2 py-1.5 text-xs transition ${
                    activeConv?.id === c.id
                      ? "bg-surface-elevated font-semibold text-ink"
                      : "text-ink-secondary hover:bg-surface-elevated/60"
                  }`}
                >
                  {renamingId === c.id ? (
                    <div className="flex flex-1 items-center gap-1">
                      <input
                        type="text"
                        value={renameDraft}
                        onChange={(e) => setRenameDraft(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") void handleRenameSubmit(c.id);
                          if (e.key === "Escape") setRenamingId(null);
                        }}
                        className="w-full rounded border border-border-strong bg-canvas px-1.5 py-0.5 text-xs text-ink"
                        autoFocus
                      />
                      <button
                        type="button"
                        aria-label="Save conversation name"
                        onClick={() => void handleRenameSubmit(c.id)}
                        className="p-0.5 text-accent"
                      >
                        <Check className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        aria-label="Cancel rename"
                        onClick={() => setRenamingId(null)}
                        className="p-0.5 text-ink-muted"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ) : (
                    <>
                      <button
                        type="button"
                        onClick={() => void selectConversation(c.id)}
                        className="min-w-0 flex-1 truncate text-left"
                      >
                        {c.title}
                      </button>
                      <div className="flex shrink-0 items-center gap-0.5 opacity-80 group-hover:opacity-100">
                        <button
                          type="button"
                          aria-label={`Rename ${c.title}`}
                          onClick={() => {
                            setRenamingId(c.id);
                            setRenameDraft(c.title);
                          }}
                          className="rounded p-1 text-ink-muted hover:text-ink"
                        >
                          <Pencil className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          aria-label={`Delete ${c.title}`}
                          onClick={() => void handleDeleteConversation(c.id, c.title)}
                          className="rounded p-1 text-ink-muted hover:text-red-600"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    </>
                  )}
                </div>
              ))
            )}
          </div>

          <div className="mb-2 mt-4">
            <h2 className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
              Answer Mode
            </h2>
            <div className="space-y-1">
              {(
                [
                  {
                    id: "auto",
                    label: "Workspace documents",
                    desc: "All documents you can access.",
                  },
                  {
                    id: "business",
                    label: "Business policy mode",
                    desc: "Only published, effective company policies you can read.",
                  },
                  {
                    id: "general",
                    label: "General knowledge",
                    desc: "Ignores company files; uses general guidance only.",
                  },
                ] as Array<{ id: AnswerMode; label: string; desc: string }>
              ).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setAnswerMode(opt.id)}
                  aria-pressed={answerMode === opt.id}
                  title={opt.desc}
                  className={`w-full rounded-[10px] border px-2.5 py-1.5 text-left text-xs font-medium transition ${
                    answerMode === opt.id
                      ? "border-accent bg-accent/10 text-accent"
                      : "border-border-subtle bg-canvas/70 text-ink-secondary hover:border-border-strong hover:text-ink"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-ink-muted">
              {answerMode === "business"
                ? "Answers use only published, effective policies you are allowed to read. Draft, expired or withdrawn policies are excluded."
                : answerMode === "general"
                  ? "Company documents are not searched in this mode. Ask a general concept or orientation question."
                  : "Answers use your selected scope across all accessible workspace documents."}
            </p>
          </div>

          <div className="mb-2 flex items-center justify-between gap-1">
            <div className="flex items-center gap-1">
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                Document Scope (
                {selectedDocIds.length === 0 ? "All" : selectedDocIds.length})
              </h2>
              <InfoTooltip
                label="Document Scope"
                explanation="Select specific documents to focus answers on only those files, or leave all unchecked to search your entire workspace."
              />
            </div>
            {selectedDocIds.length > 0 && (
              <button
                type="button"
                onClick={() => setSelectedDocIds([])}
                className="text-[11px] font-medium text-accent hover:underline"
              >
                Clear
              </button>
            )}
          </div>
          <div className="max-h-56 space-y-1.5 overflow-y-auto">
            {docs.length === 0 ? (
              <p className="text-xs text-ink-muted">
                Upload a file in My Documents first.
              </p>
            ) : (
              docs.map((d) => (
                <label
                  key={d.id}
                  className="flex cursor-pointer items-center gap-2 rounded-[10px] bg-canvas/70 px-2.5 py-2 text-xs text-ink-secondary hover:bg-surface-elevated"
                >
                  <input
                    type="checkbox"
                    checked={selectedDocIds.includes(d.id)}
                    onChange={() => toggleDocScope(d.id)}
                    className="rounded border-border-strong accent-accent"
                  />
                  <span className="min-w-0 truncate">{d.title}</span>
                </label>
              ))
            )}
          </div>
        </section>

        {/* Center: Conversation Stream */}
        <section className="flex h-[74vh] min-w-0 flex-col rounded-2xl border border-border-subtle bg-surface shadow-card lg:col-span-6">
          <div className="flex items-center justify-between border-b border-border-subtle px-5 py-3.5">
            <div className="flex min-w-0 items-center gap-2">
              <Sparkles className="h-4 w-4 shrink-0 text-accent" />
              <h2 className="truncate text-sm font-semibold text-ink">
                {activeConv?.title ?? "Ask Your Documents"}
              </h2>
            </div>
            <div className="flex shrink-0 items-center gap-2 text-xs text-ink-muted">
              {activeConv && activeConv.messages.length > 0 && (
                <button
                  type="button"
                  onClick={handleExportConversation}
                  className="inline-flex items-center gap-1 rounded-[10px] border border-border-subtle bg-surface px-2.5 py-1 text-[11px] font-semibold text-ink-secondary hover:bg-surface-elevated hover:text-ink"
                >
                  <Download className="h-3.5 w-3.5" />
                  <span>Export .md</span>
                </button>
              )}
              <span className="hidden sm:inline">
                {answerMode === "business"
                  ? "Business policy mode"
                  : answerMode === "general"
                    ? "General knowledge"
                    : "Verified citations"}
              </span>
              <InfoTooltip
                label="How Citations Work"
                explanation="Numbered badges such as [1] link directly to the source page and quote used to answer your question."
              />
            </div>
          </div>

          <div className="flex-1 space-y-4 overflow-y-auto p-5">
            {!activeConv || activeConv.messages.length === 0 ? (
              <div className="space-y-4 rounded-2xl bg-canvas/70 p-6">
                <div>
                  <h3 className="text-sm font-semibold text-ink">
                    Ask a specific question
                  </h3>
                  <p className="mt-1 text-xs leading-relaxed text-ink-muted">
                    Ask about objectives, methodology, metrics, comparisons, or
                    limitations. Synaptix cites matching document pages and
                    tells you honestly when information is missing.
                  </p>
                </div>

                <div className="space-y-2">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                    Suggested questions
                  </p>
                  <div className="flex flex-col gap-2">
                    {suggested.map((q) => (
                      <button
                        key={q}
                        type="button"
                        disabled={docs.length === 0 || sending}
                        onClick={() => void sendQuestion(q)}
                        className="rounded-xl border border-border-subtle bg-surface px-3.5 py-2.5 text-left text-xs font-medium text-ink shadow-card transition hover:border-accent hover:text-accent disabled:opacity-50"
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              activeConv.messages.map((msg) => {
                const notFound =
                  msg.confidence_label === "insufficient_evidence" ||
                  msg.content.includes("ERR_EVIDENCE_INSUFFICIENT");
                const isGeneral = msg.confidence_label === "general_guidance";
                const displayContent = msg.content.replace(
                  /\s*\(`ERR_EVIDENCE_INSUFFICIENT`\)/g,
                  "",
                );

                return (
                  <article
                    key={msg.id}
                    className={`rounded-2xl p-4 ${
                      msg.role === "user"
                        ? "ml-8 bg-surface-elevated"
                        : notFound
                          ? "mr-4 border border-border-strong bg-canvas"
                          : "mr-4 border border-border-subtle bg-canvas/50"
                    }`}
                  >
                    <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                        {msg.role === "user" ? "You" : "Synaptix"}
                      </span>
                      {msg.role === "assistant" && !notFound && (
                        <span className="rounded-full bg-surface-elevated px-2 py-0.5 text-[10px] font-medium text-ink-muted">
                          {msg.live_llm_used === true
                            ? `Live AI (${msg.model_used})`
                            : isGeneral
                              ? "General Guidance (Offline Mode)"
                              : "Passage Extraction (Local Fallback)"}
                        </span>
                      )}
                    </div>

                    {notFound && (
                      <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-ink">
                        <Info className="h-4 w-4 text-accent" />
                        <span>Not Found in Selected Documents</span>
                      </div>
                    )}

                    {msg.role === "user" ? (
                      <p className="whitespace-pre-wrap text-sm leading-relaxed text-ink">
                        {displayContent}
                      </p>
                    ) : (
                      <MarkdownAnswer
                        content={displayContent}
                        citations={msg.citations}
                        onCitationClick={setInspectedCitation}
                      />
                    )}

                    {msg.role === "assistant" && (
                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border-subtle pt-3">
                        <div className="flex flex-wrap gap-1.5">
                          {msg.citations.map((cit) => (
                            <button
                              key={cit.id}
                              type="button"
                              onClick={() => setInspectedCitation(cit)}
                              title={`${cit.document_title} (Page ${cit.page_number})`}
                              className={`rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
                                inspectedCitation?.id === cit.id
                                  ? "border-accent bg-accent text-accent-ink"
                                  : "border-border-subtle bg-surface text-ink hover:border-accent"
                              }`}
                            >
                              [{cit.chip_number}] Page {cit.page_number}
                            </button>
                          ))}
                        </div>
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            aria-label="Copy answer"
                            title="Copy answer as Markdown with sources"
                            onClick={() => void handleCopyMessage(msg)}
                            className="rounded-lg p-1.5 text-ink-muted hover:bg-surface-elevated hover:text-accent"
                          >
                            {copiedId === msg.id ? (
                              <Check className="h-3.5 w-3.5 text-accent" />
                            ) : (
                              <Copy className="h-3.5 w-3.5" />
                            )}
                          </button>
                          <button
                            type="button"
                            aria-label="Helpful response"
                            onClick={() => void handleFeedback(msg.id, 1)}
                            className="rounded-lg p-1.5 text-ink-muted hover:bg-surface-elevated hover:text-accent"
                          >
                            <ThumbsUp className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            aria-label="Needs improvement"
                            onClick={() => void handleFeedback(msg.id, -1)}
                            className="rounded-lg p-1.5 text-ink-muted hover:bg-surface-elevated hover:text-ink"
                          >
                            <ThumbsDown className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    )}
                  </article>
                );
              })
            )}

            {streamingText !== null && (
              <article className="mr-4 rounded-2xl border border-accent/40 bg-canvas/70 p-4">
                <div className="mb-1.5 flex items-center justify-between">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-accent">
                    Synaptix · Answering...
                  </span>
                </div>
                <MarkdownAnswer
                  content={streamingText || "Searching verified passages..."}
                />
              </article>
            )}
          </div>

          <form
            onSubmit={handleSend}
            className="flex gap-2 border-t border-border-subtle p-4"
          >
            <input
              type="text"
              placeholder="Ask a specific question or follow-up about your documents..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              disabled={sending}
              className="flex-1 rounded-[10px] border border-border-subtle bg-canvas px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-muted"
            />
            {sending ? (
              <button
                type="button"
                onClick={handleStopStreaming}
                className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface-elevated px-4 py-2.5 text-sm font-semibold text-ink hover:bg-canvas"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
                <span>Stop</span>
              </button>
            ) : (
              <button
                type="submit"
                disabled={!query.trim()}
                className="inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-4 py-2.5 text-sm font-semibold text-accent-ink shadow-card hover:opacity-95 disabled:opacity-50"
              >
                <Send className="h-4 w-4" />
                <span>Ask</span>
              </button>
            )}
          </form>
        </section>

        {/* Right: Sources Inspector */}
        <aside className="flex min-w-0 flex-col rounded-2xl border border-border-subtle bg-surface p-5 shadow-card lg:col-span-3">
          <div className="mb-4 flex items-center gap-2 border-b border-border-subtle pb-3">
            <BookOpen className="h-4 w-4 text-accent" />
            <h2 className="text-sm font-semibold text-ink">Sources</h2>
          </div>

          {!inspectedCitation ? (
            <p className="text-xs leading-relaxed text-ink-muted">
              Click any numbered citation pill next to an answer to inspect the
              original quote and document page.
            </p>
          ) : (
            <div className="space-y-4">
              <div>
                <span className="inline-block rounded-lg bg-surface-elevated px-2.5 py-1 text-xs font-semibold text-accent">
                  Source [{inspectedCitation.chip_number}] · Page{" "}
                  {inspectedCitation.page_number}
                </span>
                <h3 className="mt-2 break-all text-sm font-semibold text-ink">
                  {inspectedCitation.document_title}
                </h3>
                {inspectedCitation.section_title && (
                  <p className="mt-0.5 text-xs text-ink-muted">
                    Section: {inspectedCitation.section_title}
                  </p>
                )}
              </div>

              <blockquote className="rounded-xl bg-canvas p-3.5 text-xs leading-relaxed text-ink-secondary">
                “{inspectedCitation.quoted_snippet}”
              </blockquote>

              <Link
                href={`/w/${workspaceId}/library/${inspectedCitation.document_id}?page=${inspectedCitation.page_number}`}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-[10px] border border-border-subtle bg-surface-elevated px-3 py-2 text-xs font-semibold text-ink hover:border-border-strong"
              >
                <span>Open Page {inspectedCitation.page_number}</span>
                <ArrowRight className="h-3.5 w-3.5 text-accent" />
              </Link>
            </div>
          )}
        </aside>
      </div>
    </WorkspaceShell>
  );
}

export default function AssistantPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-canvas p-8 text-sm text-ink-muted">
          Loading AI Assistant...
        </div>
      }
    >
      <AssistantContent />
    </Suspense>
  );
}
