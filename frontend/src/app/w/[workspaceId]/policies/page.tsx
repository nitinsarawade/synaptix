"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  BookOpenCheck,
  CheckCircle2,
  FileDiff,
  FolderPlus,
  Plus,
  Send,
  ShieldCheck,
  Trash2,
  XCircle,
} from "lucide-react";

import { AlertBanner } from "@/components/AlertBanner";
import { WorkspaceShell } from "@/components/WorkspaceShell";
import {
  type AuthUser,
  type DocumentItem,
  type PolicyCollectionItem,
  type PolicyCompareResponse,
  type PolicyItem,
  type PolicyStatus,
  type PolicySummary,
  type PolicyVersionItem,
  type WorkspaceMemberItem,
  type WorkspaceSummary,
  apiRequest,
} from "@/lib/api";

const STATUS_META: Record<PolicyStatus, { label: string; className: string }> = {
  draft: {
    label: "Private Draft",
    className: "border-border-subtle bg-surface-elevated text-ink-secondary",
  },
  under_review: {
    label: "Under Review",
    className: "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-500/40 dark:bg-amber-950/40 dark:text-amber-200",
  },
  approved: {
    label: "Approved",
    className: "border-sky-300 bg-sky-50 text-sky-900 dark:border-sky-500/40 dark:bg-sky-950/40 dark:text-sky-200",
  },
  published: {
    label: "Published / Effective",
    className: "border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-950/40 dark:text-emerald-200",
  },
  superseded: {
    label: "Superseded",
    className: "border-border-strong bg-canvas text-ink-muted",
  },
  withdrawn: {
    label: "Withdrawn",
    className: "border-red-300 bg-red-50 text-red-900 dark:border-red-500/40 dark:bg-red-950/40 dark:text-red-200",
  },
};

const STATUS_FILTERS: Array<{ id: PolicyStatus | "all"; label: string }> = [
  { id: "all", label: "All" },
  { id: "draft", label: "Draft" },
  { id: "under_review", label: "Under review" },
  { id: "approved", label: "Approved" },
  { id: "published", label: "Published" },
  { id: "superseded", label: "Superseded" },
  { id: "withdrawn", label: "Withdrawn" },
];

function formatDate(value: string | null): string {
  if (!value) return "—";
  const parsed = new Date(`${value}T00:00:00`);
  return Number.isNaN(parsed.getTime())
    ? value
    : parsed.toLocaleDateString(undefined, {
        year: "numeric",
        month: "short",
        day: "numeric",
      });
}

interface PolicyFormState {
  title: string;
  document_id: string;
  collection_id: string;
  description: string;
  owner_user_id: string;
  approver_user_id: string;
  version_label: string;
  effective_date: string;
  expiry_date: string;
  change_summary: string;
}

const EMPTY_POLICY_FORM: PolicyFormState = {
  title: "",
  document_id: "",
  collection_id: "",
  description: "",
  owner_user_id: "",
  approver_user_id: "",
  version_label: "1.0",
  effective_date: "",
  expiry_date: "",
  change_summary: "",
};

export default function PoliciesPage() {
  const params = useParams<{ workspaceId: string }>();
  const workspaceId = params.workspaceId;

  const [summary, setSummary] = useState<PolicySummary | null>(null);
  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [collections, setCollections] = useState<PolicyCollectionItem[]>([]);
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [members, setMembers] = useState<WorkspaceMemberItem[]>([]);
  const [currentUserId, setCurrentUserId] = useState<string>("");
  const [isAdmin, setIsAdmin] = useState(false);
  const [statusFilter, setStatusFilter] = useState<PolicyStatus | "all">("all");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [policyForm, setPolicyForm] = useState<PolicyFormState>(EMPTY_POLICY_FORM);
  const [collectionName, setCollectionName] = useState("");
  const [collectionDesc, setCollectionDesc] = useState("");

  const [detail, setDetail] = useState<PolicyItem | null>(null);
  const [note, setNote] = useState("");
  const [versionDocId, setVersionDocId] = useState("");
  const [versionLabel, setVersionLabel] = useState("");
  const [versionSummary, setVersionSummary] = useState("");
  const [compareFrom, setCompareFrom] = useState("");
  const [compareTo, setCompareTo] = useState("");
  const [compareResult, setCompareResult] = useState<PolicyCompareResponse | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [summaryRes, policyRes, collectionRes, docRes, memberRes, meRes] =
        await Promise.all([
          apiRequest<PolicySummary>(`/api/v1/workspaces/${workspaceId}/policies/summary`),
          apiRequest<PolicyItem[]>(`/api/v1/workspaces/${workspaceId}/policies`),
          apiRequest<PolicyCollectionItem[]>(
            `/api/v1/workspaces/${workspaceId}/policy-collections`,
          ),
          apiRequest<DocumentItem[]>(`/api/v1/workspaces/${workspaceId}/documents`),
          apiRequest<WorkspaceMemberItem[]>(`/api/v1/workspaces/${workspaceId}/members`),
          apiRequest<{ user: AuthUser; workspaces: WorkspaceSummary[] }>("/api/v1/auth/me"),
        ]);
      setSummary(summaryRes);
      setPolicies(policyRes);
      setCollections(collectionRes);
      setDocs(docRes);
      setMembers(memberRes);
      setCurrentUserId(meRes.user.id);
      setIsAdmin(
        meRes.workspaces.find((w) => w.id === workspaceId)?.role === "owner",
      );
      setPolicyForm((prev) =>
        prev.owner_user_id
          ? prev
          : { ...prev, owner_user_id: meRes.user.id },
      );
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the Policy Centre.");
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const loadDetail = useCallback(
    async (policyId: string) => {
      try {
        const res = await apiRequest<PolicyItem>(
          `/api/v1/workspaces/${workspaceId}/policies/${policyId}`,
        );
        setDetail(res);
        setCompareResult(null);
        const versions = res.versions ?? [];
        if (versions.length >= 2) {
          setCompareFrom(versions[1].id);
          setCompareTo(versions[0].id);
        } else {
          setCompareFrom("");
          setCompareTo("");
        }
        setError(null);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not load policy details.");
      }
    },
    [workspaceId],
  );

  const toggleDetail = async (policyId: string) => {
    if (detail?.id === policyId) {
      setDetail(null);
      return;
    }
    setNote("");
    setVersionDocId("");
    setVersionLabel("");
    setVersionSummary("");
    await loadDetail(policyId);
  };

  const handleCreateCollection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (collectionName.trim().length < 2) return;
    setBusy("collection");
    setError(null);
    setNotice(null);
    try {
      await apiRequest(`/api/v1/workspaces/${workspaceId}/policy-collections`, {
        method: "POST",
        body: JSON.stringify({
          name: collectionName.trim(),
          description: collectionDesc.trim() || null,
        }),
      });
      setCollectionName("");
      setCollectionDesc("");
      setNotice("Policy collection created.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the collection.");
    } finally {
      setBusy(null);
    }
  };

  const handleDeleteCollection = async (collection: PolicyCollectionItem) => {
    if (!window.confirm(`Delete policy collection "${collection.name}"? Policies stay, but become ungrouped.`)) {
      return;
    }
    setBusy(`delete-collection-${collection.id}`);
    setError(null);
    setNotice(null);
    try {
      await apiRequest(
        `/api/v1/workspaces/${workspaceId}/policy-collections/${collection.id}`,
        { method: "DELETE" },
      );
      setNotice("Policy collection deleted.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete the collection.");
    } finally {
      setBusy(null);
    }
  };

  const handleCreatePolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!policyForm.title.trim() || !policyForm.document_id) {
      setError("Enter a policy title and choose a source document.");
      return;
    }
    setBusy("create-policy");
    setError(null);
    setNotice(null);
    try {
      const created = await apiRequest<PolicyItem>(
        `/api/v1/workspaces/${workspaceId}/policies`,
        {
          method: "POST",
          body: JSON.stringify({
            title: policyForm.title.trim(),
            document_id: policyForm.document_id,
            collection_id: policyForm.collection_id || null,
            description: policyForm.description.trim() || null,
            owner_user_id: policyForm.owner_user_id || null,
            approver_user_id: policyForm.approver_user_id || null,
            version_label: policyForm.version_label.trim() || "1.0",
            effective_date: policyForm.effective_date || null,
            expiry_date: policyForm.expiry_date || null,
            change_summary: policyForm.change_summary.trim() || null,
          }),
        },
      );
      setNotice(`Draft policy "${created.title}" created.`);
      setPolicyForm({
        ...EMPTY_POLICY_FORM,
        owner_user_id: currentUserId,
      });
      setShowCreate(false);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the policy.");
    } finally {
      setBusy(null);
    }
  };

  const runTransition = async (policyId: string, action: string) => {
    setBusy(`transition-${policyId}-${action}`);
    setError(null);
    setNotice(null);
    try {
      const updated = await apiRequest<PolicyItem>(
        `/api/v1/workspaces/${workspaceId}/policies/${policyId}/transition`,
        {
          method: "POST",
          body: JSON.stringify({ action, note: note.trim() || null }),
        },
      );
      setNotice(`Policy "${updated.title}" is now ${STATUS_META[updated.status].label}.`);
      setNote("");
      await refresh();
      if (detail?.id === policyId) {
        await loadDetail(policyId);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Policy action failed.");
    } finally {
      setBusy(null);
    }
  };

  const handleAddVersion = async (policyId: string) => {
    if (!versionDocId || !versionLabel.trim()) {
      setError("Choose a revised document and enter a version label.");
      return;
    }
    setBusy(`version-${policyId}`);
    setError(null);
    setNotice(null);
    try {
      await apiRequest(`/api/v1/workspaces/${workspaceId}/policies/${policyId}/versions`, {
        method: "POST",
        body: JSON.stringify({
          document_id: versionDocId,
          version_label: versionLabel.trim(),
          change_summary: versionSummary.trim() || null,
        }),
      });
      setNotice("New policy version added. Approve and publish it to make it effective.");
      setVersionDocId("");
      setVersionLabel("");
      setVersionSummary("");
      await refresh();
      await loadDetail(policyId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add the policy version.");
    } finally {
      setBusy(null);
    }
  };

  const handleCompare = async (policyId: string) => {
    if (!compareFrom || !compareTo) {
      setError("Choose two versions to compare.");
      return;
    }
    setBusy(`compare-${policyId}`);
    setError(null);
    try {
      const res = await apiRequest<PolicyCompareResponse>(
        `/api/v1/workspaces/${workspaceId}/policies/${policyId}/versions/compare?from_version_id=${compareFrom}&to_version_id=${compareTo}`,
      );
      setCompareResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not compare versions.");
    } finally {
      setBusy(null);
    }
  };

  const canEdit = (policy: PolicyItem) =>
    isAdmin ||
    policy.owner_user_id === currentUserId ||
    policy.created_by_user_id === currentUserId;
  const canApprove = (policy: PolicyItem) =>
    isAdmin || policy.approver_user_id === currentUserId;

  const filteredPolicies =
    statusFilter === "all"
      ? policies
      : policies.filter((policy) => policy.status === statusFilter);

  const renderVersionForm = (policy: PolicyItem) => (
    <div className="mt-3 rounded-xl border border-border-subtle bg-surface p-3">
      <h4 className="mb-2 text-xs font-semibold text-ink">
        Add a new version from a revised document
      </h4>
      <div className="grid gap-2 sm:grid-cols-3">
        <select
          aria-label="Revised document"
          value={versionDocId}
          onChange={(e) => setVersionDocId(e.target.value)}
          className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs text-ink"
        >
          <option value="">Select revised document...</option>
          {docs.map((doc) => (
            <option key={doc.id} value={doc.id}>
              {doc.title}
            </option>
          ))}
        </select>
        <input
          type="text"
          aria-label="New version label"
          placeholder="Version label (e.g. 2.0)"
          value={versionLabel}
          onChange={(e) => setVersionLabel(e.target.value)}
          className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs text-ink"
        />
        <input
          type="text"
          aria-label="Change summary"
          placeholder="Change summary (optional)"
          value={versionSummary}
          onChange={(e) => setVersionSummary(e.target.value)}
          className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs text-ink"
        />
      </div>
      <button
        type="button"
        disabled={busy === `version-${policy.id}`}
        onClick={() => void handleAddVersion(policy.id)}
        className="mt-2 inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-3 py-1.5 text-xs font-semibold text-ink hover:bg-surface-elevated disabled:opacity-50"
      >
        <Plus className="h-3.5 w-3.5" />
        <span>Add version</span>
      </button>
    </div>
  );

  const renderTransitionControls = (policy: PolicyItem) => {
    const editable = canEdit(policy);
    const approver = canApprove(policy);
    const busyKey = (action: string) => busy === `transition-${policy.id}-${action}`;
    return (
      <div className="mt-3 space-y-2 border-t border-border-subtle pt-3">
        {editable && (
          <div className="flex flex-wrap gap-2">
            {policy.status === "draft" && (
              <button
                type="button"
                disabled={busyKey("submit")}
                onClick={() => void runTransition(policy.id, "submit")}
                className="inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-3 py-1.5 text-xs font-semibold text-accent-ink hover:opacity-95 disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
                <span>Submit for review</span>
              </button>
            )}
            {policy.status === "approved" && (
              <button
                type="button"
                disabled={busyKey("publish")}
                onClick={() => void runTransition(policy.id, "publish")}
                className="inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-3 py-1.5 text-xs font-semibold text-accent-ink hover:opacity-95 disabled:opacity-50"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>Publish</span>
              </button>
            )}
            {policy.status !== "withdrawn" && policy.status !== "superseded" && (
              <button
                type="button"
                disabled={busyKey("withdraw")}
                onClick={() => void runTransition(policy.id, "withdraw")}
                className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-3 py-1.5 text-xs font-semibold text-ink hover:bg-surface-elevated disabled:opacity-50"
              >
                <XCircle className="h-3.5 w-3.5" />
                <span>Withdraw</span>
              </button>
            )}
            {policy.status === "published" && (
              <button
                type="button"
                disabled={busyKey("supersede")}
                onClick={() => void runTransition(policy.id, "supersede")}
                className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-3 py-1.5 text-xs font-semibold text-ink hover:bg-surface-elevated disabled:opacity-50"
              >
                <span>Mark superseded</span>
              </button>
            )}
          </div>
        )}
        {(approver || editable) && policy.status === "under_review" && (
          <div className="flex flex-wrap gap-2">
            {approver && (
              <button
                type="button"
                disabled={busyKey("approve") || !policy.approver_user_id}
                title={
                  policy.approver_user_id
                    ? "Approve this policy"
                    : "Assign an approver before approval"
                }
                onClick={() => void runTransition(policy.id, "approve")}
                className="inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-3 py-1.5 text-xs font-semibold text-accent-ink hover:opacity-95 disabled:opacity-50"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>Approve</span>
              </button>
            )}
            <button
              type="button"
              disabled={busyKey("return_to_draft")}
              onClick={() => void runTransition(policy.id, "return_to_draft")}
              className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-3 py-1.5 text-xs font-semibold text-ink hover:bg-surface-elevated disabled:opacity-50"
            >
              <span>Return to draft</span>
            </button>
          </div>
        )}
        {(editable || approver) && policy.status !== "published" && policy.status !== "withdrawn" && (
          <input
            type="text"
            aria-label={`Review note for ${policy.title}`}
            placeholder="Review note for the next approval or return (optional)"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            className="w-full rounded-[10px] border border-border-subtle bg-surface px-2.5 py-1.5 text-xs text-ink"
          />
        )}
      </div>
    );
  };

  return (
    <WorkspaceShell
      workspaceId={workspaceId}
      title="Policy Centre"
      subtitle="Official policy collections, approvals, effective dates, versions and audit"
    >
      {error && (
        <div className="mb-4">
          <AlertBanner tone="error" message={error} />
        </div>
      )}
      {notice && (
        <div className="mb-4">
          <AlertBanner tone="success" message={notice} />
        </div>
      )}

      <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Total policies", value: summary?.total ?? 0 },
          { label: "Published & effective", value: summary?.published_effective ?? 0 },
          { label: "Under review", value: summary?.by_status?.under_review ?? 0 },
          { label: "Awaiting publish", value: summary?.by_status?.approved ?? 0 },
          { label: "Expiring in 30 days", value: summary?.expiring_soon ?? 0 },
          { label: "Missing approver", value: summary?.missing_approver ?? 0 },
          { label: "Collections", value: summary?.collections ?? 0 },
          { label: "Drafts", value: summary?.by_status?.draft ?? 0 },
        ].map((card) => (
            <div
              key={card.label}
              className="rounded-2xl border border-border-subtle bg-surface p-4 shadow-card"
            >
              <p className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                {card.label}
              </p>
              <p className="mt-1 text-2xl font-semibold text-ink">{card.value}</p>
            </div>
          ))}
      </div>

      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-ink">Official policies</h2>
          <p className="mt-0.5 text-xs text-ink-muted">
            Lifecycle: Private Draft → Under Review → Approved → Published / Effective →
            Superseded or Withdrawn. Only published, effective policies that you can read
            ground Business-mode answers.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href={`/w/${workspaceId}/assistant?mode=business`}
            className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-3 py-2 text-xs font-semibold text-ink hover:bg-surface-elevated"
          >
            <ShieldCheck className="h-4 w-4 text-accent" />
            <span>Ask in Business mode</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
          <button
            type="button"
            onClick={() => setShowCreate((prev) => !prev)}
            className="inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-3 py-2 text-xs font-semibold text-accent-ink shadow-card hover:opacity-95"
          >
            <Plus className="h-4 w-4" />
            <span>{showCreate ? "Close policy form" : "New policy"}</span>
          </button>
        </div>
      </div>

      {showCreate && (
        <form
          onSubmit={(e) => void handleCreatePolicy(e)}
          className="mb-6 space-y-4 rounded-2xl border border-border-subtle bg-surface p-5 shadow-card"
        >
          <h3 className="text-sm font-semibold text-ink">Create a draft policy</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="policy-title" className="mb-1 block text-xs font-medium text-ink-secondary">
                Policy title
              </label>
              <input
                id="policy-title"
                type="text"
                required
                value={policyForm.title}
                onChange={(e) => setPolicyForm({ ...policyForm, title: e.target.value })}
                placeholder="e.g. Annual Leave Policy"
                className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
              />
            </div>
            <div>
              <label htmlFor="policy-doc" className="mb-1 block text-xs font-medium text-ink-secondary">
                Source document (you must have read access)
              </label>
              <select
                id="policy-doc"
                required
                value={policyForm.document_id}
                onChange={(e) => setPolicyForm({ ...policyForm, document_id: e.target.value })}
                className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
              >
                <option value="">Select document...</option>
                {docs.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.title}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="policy-collection" className="mb-1 block text-xs font-medium text-ink-secondary">
                Collection
              </label>
              <select
                id="policy-collection"
                value={policyForm.collection_id}
                onChange={(e) => setPolicyForm({ ...policyForm, collection_id: e.target.value })}
                className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
              >
                <option value="">No collection</option>
                {collections.map((collection) => (
                  <option key={collection.id} value={collection.id}>
                    {collection.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="policy-version" className="mb-1 block text-xs font-medium text-ink-secondary">
                Version label
              </label>
              <input
                id="policy-version"
                type="text"
                value={policyForm.version_label}
                onChange={(e) => setPolicyForm({ ...policyForm, version_label: e.target.value })}
                className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
              />
            </div>
            <div>
              <label htmlFor="policy-owner" className="mb-1 block text-xs font-medium text-ink-secondary">
                Policy owner
              </label>
              <select
                id="policy-owner"
                value={policyForm.owner_user_id}
                onChange={(e) => setPolicyForm({ ...policyForm, owner_user_id: e.target.value })}
                className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
              >
                {members.map((member) => (
                  <option key={member.user_id} value={member.user_id}>
                    {member.full_name} ({member.email})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="policy-approver" className="mb-1 block text-xs font-medium text-ink-secondary">
                Designated approver
              </label>
              <select
                id="policy-approver"
                value={policyForm.approver_user_id}
                onChange={(e) => setPolicyForm({ ...policyForm, approver_user_id: e.target.value })}
                className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
              >
                <option value="">Assign an approver later</option>
                {members.map((member) => (
                  <option key={member.user_id} value={member.user_id}>
                    {member.full_name} ({member.email})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="policy-effective" className="mb-1 block text-xs font-medium text-ink-secondary">
                Effective date
              </label>
              <input
                id="policy-effective"
                type="date"
                value={policyForm.effective_date}
                onChange={(e) => setPolicyForm({ ...policyForm, effective_date: e.target.value })}
                className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
              />
            </div>
            <div>
              <label htmlFor="policy-expiry" className="mb-1 block text-xs font-medium text-ink-secondary">
                Expiry date
              </label>
              <input
                id="policy-expiry"
                type="date"
                value={policyForm.expiry_date}
                onChange={(e) => setPolicyForm({ ...policyForm, expiry_date: e.target.value })}
                className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
              />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="policy-desc" className="mb-1 block text-xs font-medium text-ink-secondary">
                Description
              </label>
              <input
                id="policy-desc"
                type="text"
                value={policyForm.description}
                onChange={(e) => setPolicyForm({ ...policyForm, description: e.target.value })}
                placeholder="Scope and purpose of this policy"
                className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
              />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="policy-summary" className="mb-1 block text-xs font-medium text-ink-secondary">
                Change summary for version 1
              </label>
              <input
                id="policy-summary"
                type="text"
                value={policyForm.change_summary}
                onChange={(e) => setPolicyForm({ ...policyForm, change_summary: e.target.value })}
                placeholder="What this version introduces"
                className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-sm text-ink"
              />
            </div>
          </div>
          {docs.length === 0 && (
            <p className="text-xs text-ink-muted">
              No readable documents yet. Upload the policy file in My Documents first.
            </p>
          )}
          <button
            type="submit"
            disabled={busy === "create-policy"}
            className="inline-flex items-center gap-1.5 rounded-[10px] bg-accent px-4 py-2 text-xs font-semibold text-accent-ink hover:opacity-95 disabled:opacity-50"
          >
            <Plus className="h-4 w-4" />
            <span>Create draft policy</span>
          </button>
        </form>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <section className="rounded-2xl border border-border-subtle bg-surface p-5 shadow-card lg:col-span-4 lg:self-start">
          <div className="mb-3 flex items-center gap-2">
            <FolderPlus className="h-4 w-4 text-accent" />
            <h2 className="text-sm font-semibold text-ink">Policy collections</h2>
          </div>
          <ul className="mb-4 space-y-2">
            {collections.length === 0 ? (
              <li className="text-xs text-ink-muted">
                No collections yet. Group policies by department or topic.
              </li>
            ) : (
              collections.map((collection) => (
                <li
                  key={collection.id}
                  className="flex items-start justify-between gap-2 rounded-xl bg-canvas/70 px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-semibold text-ink">{collection.name}</p>
                    {collection.description && (
                      <p className="text-ink-muted">{collection.description}</p>
                    )}
                    <p className="mt-0.5 text-ink-muted">
                      {collection.policy_count}{" "}
                      {collection.policy_count === 1 ? "policy" : "policies"}
                    </p>
                  </div>
                  {(isAdmin || collection.created_by_user_id === currentUserId) && (
                    <button
                      type="button"
                      aria-label={`Delete collection ${collection.name}`}
                      disabled={busy === `delete-collection-${collection.id}`}
                      onClick={() => void handleDeleteCollection(collection)}
                      className="rounded-lg p-1 text-ink-muted hover:bg-surface-elevated hover:text-red-600 disabled:opacity-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </li>
              ))
            )}
          </ul>
          <form onSubmit={(e) => void handleCreateCollection(e)} className="space-y-2">
            <label htmlFor="collection-name" className="block text-xs font-medium text-ink-secondary">
              New collection
            </label>
            <input
              id="collection-name"
              type="text"
              value={collectionName}
              onChange={(e) => setCollectionName(e.target.value)}
              placeholder="e.g. HR Policies"
              className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs text-ink"
            />
            <input
              type="text"
              value={collectionDesc}
              onChange={(e) => setCollectionDesc(e.target.value)}
              placeholder="Description (optional)"
              aria-label="Collection description"
              className="w-full rounded-[10px] border border-border-subtle bg-canvas px-3 py-2 text-xs text-ink"
            />
            <button
              type="submit"
              disabled={busy === "collection" || collectionName.trim().length < 2}
              className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-3 py-1.5 text-xs font-semibold text-ink hover:bg-surface-elevated disabled:opacity-50"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>Create collection</span>
            </button>
          </form>
        </section>

        <section className="space-y-4 lg:col-span-8">
          <div className="flex flex-wrap items-center gap-1.5">
            {STATUS_FILTERS.map((filter) => (
              <button
                key={filter.id}
                type="button"
                onClick={() => setStatusFilter(filter.id)}
                aria-pressed={statusFilter === filter.id}
                className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                  statusFilter === filter.id
                    ? "border-accent bg-accent text-accent-ink"
                    : "border-border-subtle bg-surface text-ink-secondary hover:border-border-strong"
                }`}
              >
                {filter.label}
              </button>
            ))}
          </div>

          {loading ? (
            <p className="text-xs text-ink-muted">Loading policies...</p>
          ) : filteredPolicies.length === 0 ? (
            <div className="rounded-2xl border border-border-subtle bg-surface p-8 text-center shadow-card">
              <BookOpenCheck className="mx-auto mb-3 h-8 w-8 text-accent" />
              <h3 className="text-sm font-semibold text-ink">No policies here yet</h3>
              <p className="mt-1 text-xs text-ink-muted">
                Create a draft policy from a readable document, assign an approver, then
                publish it to make it available in Business mode.
              </p>
            </div>
          ) : (
            filteredPolicies.map((policy) => {
              const meta = STATUS_META[policy.status];
              const expanded = detail?.id === policy.id;
              return (
                <article
                  key={policy.id}
                  className="rounded-2xl border border-border-subtle bg-surface p-4 shadow-card"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-sm font-semibold text-ink">{policy.title}</h3>
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${meta.className}`}
                        >
                          {meta.label}
                        </span>
                        {policy.is_effective && (
                          <span className="rounded-full bg-accent/10 px-2.5 py-0.5 text-[11px] font-medium text-accent">
                            Business mode active
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs text-ink-secondary">
                        {policy.collection_name ?? "Ungrouped"} · Version{" "}
                        {policy.version_label} · {policy.document_title}
                      </p>
                      {policy.description && (
                        <p className="mt-1 text-xs text-ink-muted">{policy.description}</p>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => void toggleDetail(policy.id)}
                      aria-expanded={expanded}
                      className="inline-flex shrink-0 items-center gap-1 rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs font-semibold text-ink-secondary hover:border-border-strong hover:text-ink"
                    >
                      <FileDiff className="h-3.5 w-3.5" />
                      <span>{expanded ? "Hide details" : "Details & versions"}</span>
                    </button>
                  </div>

                  <dl className="mt-3 grid gap-2 text-xs text-ink-secondary sm:grid-cols-3">
                    <div>
                      <dt className="text-[11px] uppercase tracking-wider text-ink-muted">
                        Owner
                      </dt>
                      <dd className="mt-0.5 text-ink">{policy.owner_name ?? "Unassigned"}</dd>
                    </div>
                    <div>
                      <dt className="text-[11px] uppercase tracking-wider text-ink-muted">
                        Approver
                      </dt>
                      <dd className="mt-0.5 text-ink">
                        {policy.approver_name ?? "Not assigned"}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-[11px] uppercase tracking-wider text-ink-muted">
                        Effective / expiry
                      </dt>
                      <dd className="mt-0.5 text-ink">
                        {formatDate(policy.effective_date)} → {formatDate(policy.expiry_date)}
                      </dd>
                    </div>
                  </dl>

                  {policy.review_note && (
                    <p className="mt-2 rounded-lg bg-canvas/70 px-3 py-2 text-xs text-ink-secondary">
                      Review note: {policy.review_note}
                    </p>
                  )}

                  {renderTransitionControls(policy)}

                  {expanded && detail && (
                    <div className="mt-4 space-y-4 rounded-xl border border-border-subtle bg-canvas/40 p-4">
                      <div>
                        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                          <h4 className="text-xs font-semibold text-ink">
                            Version history ({detail.versions?.length ?? 0})
                          </h4>
                          <span className="text-[11px] text-ink-muted">
                            Approved versions become effective only after publishing.
                          </span>
                        </div>
                        <ul className="space-y-2">
                          {(detail.versions ?? []).map((version: PolicyVersionItem) => (
                            <li
                              key={version.id}
                              className="flex flex-wrap items-start justify-between gap-2 rounded-xl bg-surface px-3 py-2 text-xs"
                            >
                              <div className="min-w-0">
                                <p className="font-semibold text-ink">
                                  v{version.version_label} · {version.document_title}
                                </p>
                                {version.change_summary && (
                                  <p className="text-ink-secondary">{version.change_summary}</p>
                                )}
                                <p className="mt-0.5 text-[11px] text-ink-muted">
                                  {STATUS_META[version.status].label}
                                  {version.approved_by_name
                                    ? ` · Approved by ${version.approved_by_name}`
                                    : ""}
                                  {version.published_at
                                    ? ` · Published ${new Date(version.published_at).toLocaleDateString()}`
                                    : ""}
                                </p>
                              </div>
                            </li>
                          ))}
                        </ul>
                      </div>

                      {(detail.versions?.length ?? 0) >= 2 && (
                        <div className="rounded-xl border border-border-subtle bg-surface p-3">
                          <h4 className="mb-2 text-xs font-semibold text-ink">
                            Compare versions
                          </h4>
                          <div className="flex flex-wrap items-center gap-2">
                            <select
                              aria-label="Compare from version"
                              value={compareFrom}
                              onChange={(e) => setCompareFrom(e.target.value)}
                              className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs text-ink"
                            >
                              <option value="">From version...</option>
                              {(detail.versions ?? []).map((version) => (
                                <option key={version.id} value={version.id}>
                                  v{version.version_label} ({version.document_title})
                                </option>
                              ))}
                            </select>
                            <span className="text-xs text-ink-muted">to</span>
                            <select
                              aria-label="Compare to version"
                              value={compareTo}
                              onChange={(e) => setCompareTo(e.target.value)}
                              className="rounded-[10px] border border-border-subtle bg-canvas px-2.5 py-1.5 text-xs text-ink"
                            >
                              <option value="">To version...</option>
                              {(detail.versions ?? []).map((version) => (
                                <option key={version.id} value={version.id}>
                                  v{version.version_label} ({version.document_title})
                                </option>
                              ))}
                            </select>
                            <button
                              type="button"
                              disabled={
                                busy === `compare-${detail.id}` || !compareFrom || !compareTo
                              }
                              onClick={() => void handleCompare(detail.id)}
                              className="inline-flex items-center gap-1.5 rounded-[10px] border border-border-strong bg-surface px-3 py-1.5 text-xs font-semibold text-ink hover:bg-surface-elevated disabled:opacity-50"
                            >
                              <FileDiff className="h-3.5 w-3.5" />
                              <span>Compare</span>
                            </button>
                          </div>
                          {compareResult && (
                            <div className="mt-3">
                              <p className="text-[11px] text-ink-muted">
                                +{compareResult.added_lines} added · −{compareResult.removed_lines}{" "}
                                removed
                                {compareResult.truncated ? " (diff truncated)" : ""}
                              </p>
                              <pre className="mt-2 max-h-72 overflow-auto rounded-xl border border-border-subtle bg-canvas p-3 font-mono text-[11px] leading-relaxed">
                                {compareResult.diff.map((line, idx) => (
                                  <span
                                    key={`${idx}-${line.kind}`}
                                    className={`block whitespace-pre-wrap ${
                                      line.kind === "add"
                                        ? "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-200"
                                        : line.kind === "remove"
                                          ? "bg-red-100 text-red-900 dark:bg-red-950/50 dark:text-red-200"
                                          : line.kind === "header"
                                            ? "font-semibold text-ink-muted"
                                            : "text-ink-secondary"
                                    }`}
                                  >
                                    {line.kind === "add"
                                      ? "+ "
                                      : line.kind === "remove"
                                        ? "− "
                                        : "  "}
                                    {line.text}
                                  </span>
                                ))}
                              </pre>
                            </div>
                          )}
                        </div>
                      )}

                      {canEdit(detail) && renderVersionForm(detail)}
                    </div>
                  )}
                </article>
              );
            })
          )}
        </section>
      </div>
    </WorkspaceShell>
  );
}
