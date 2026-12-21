export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

const TOKEN_KEY = "synaptix_access_token";
const WORKSPACE_KEY = "synaptix_active_workspace_id";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return (
    window.sessionStorage.getItem(TOKEN_KEY) ??
    window.localStorage.getItem(TOKEN_KEY)
  );
}

export function setStoredSession(
  token: string,
  workspaceId?: string,
  rememberMe = true,
): void {
  if (typeof window === "undefined") return;
  const target = rememberMe ? window.localStorage : window.sessionStorage;
  const other = rememberMe ? window.sessionStorage : window.localStorage;
  other.removeItem(TOKEN_KEY);
  other.removeItem(WORKSPACE_KEY);
  target.setItem(TOKEN_KEY, token);
  if (workspaceId) {
    target.setItem(WORKSPACE_KEY, workspaceId);
  }
}

export function clearStoredSession(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(TOKEN_KEY);
  window.localStorage.removeItem(WORKSPACE_KEY);
  window.sessionStorage.removeItem(TOKEN_KEY);
  window.sessionStorage.removeItem(WORKSPACE_KEY);
}

export interface AuthConfigResponse {
  auth_mode: "auth0_oidc" | "local_workspace";
  auth0_configured: boolean;
  auth0_domain: string | null;
  password_auth_enabled: boolean;
  demo_access_enabled: boolean;
  environment: string;
  max_upload_bytes?: number;
  max_upload_mb?: number;
  allowed_extensions?: string[];
}

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  auth_provider?: string | null;
  has_external_identity?: boolean;
}

export type WorkspaceType = "education" | "business" | "research";

export interface WorkspaceSummary {
  id: string;
  name: string;
  slug: string;
  role: string;
  workspace_type?: WorkspaceType;
  assigned_roles?: string[];
  daily_token_budget?: number;
  created_at?: string;
}

export interface AuthSessionResponse {
  access_token: string;
  token_type: string;
  auth_mode: string;
  user: AuthUser;
  default_workspace: WorkspaceSummary | null;
}

export interface WorkspaceOverview {
  workspace: {
    id: string;
    name: string;
    slug: string;
    role: string;
    workspace_type?: WorkspaceType;
    daily_token_budget: number;
    settings: Record<string, unknown>;
  };
  stats: {
    documents: number;
    chunks: number;
    tables: number;
    datasets: number;
    charts: number;
    conversations: number;
    analyses: number;
    exports: number;
  };
  recent_documents: Array<{
    id: string;
    title: string;
    page_count: number | null;
    parse_status: string;
    byte_size: number;
    created_at: string;
  }>;
  recent_jobs: Array<{
    id: string;
    document_id: string;
    status: string;
    progress_pct: number;
    current_stage: string | null;
  }>;
  capabilities: {
    database_backend: string;
    auth_mode: string;
    embedding_mode: string;
    llm_mode: string;
    reranker_mode: string;
    knowledge_graph_status: string;
  };
}

export interface DocumentItem {
  id: string;
  title: string;
  description: string | null;
  tags: string[];
  mime_type: string | null;
  byte_size: number;
  page_count: number | null;
  parse_status: string;
  owner_user_id?: string | null;
  owner_name?: string | null;
  visibility?: "private" | "workspace";
  is_owner?: boolean;
  can_manage?: boolean;
  shared_with_me?: boolean;
  overview: {
    summary?: string;
    page_count?: number;
    section_count?: number;
    table_count?: number;
    chunk_count?: number;
    word_count?: number;
    outline?: Array<{ title: string; level: number; page_start: number; page_end: number }>;
  };
  created_at: string;
}

export interface DocumentAccessInfo {
  owner_user_id: string | null;
  owner_name: string | null;
  owner_email: string | null;
  visibility: "private" | "workspace";
  is_owner: boolean;
  can_manage: boolean;
  shared_with_me: boolean;
}

export interface WorkspaceMemberItem {
  user_id: string;
  email: string;
  full_name: string;
  role: "owner" | "editor" | "viewer";
  joined_at?: string;
  is_self: boolean;
}

export interface WorkspaceGroupMemberItem {
  user_id: string;
  email: string;
  full_name: string;
}

export interface WorkspaceGroupItem {
  id: string;
  name: string;
  created_at: string;
  members: WorkspaceGroupMemberItem[];
}

export interface DocumentShareItem {
  id: string;
  grantee_type: "user" | "group";
  grantee_id: string;
  user_id: string | null;
  email: string | null;
  full_name: string | null;
  group_id: string | null;
  group_name: string | null;
  created_at: string;
}

export interface DocumentSharesResponse {
  document_id: string;
  owner_user_id: string | null;
  owner_name: string | null;
  owner_email: string | null;
  visibility: "private" | "workspace";
  can_manage: boolean;
  current_user_id: string;
  shares: DocumentShareItem[];
}

export interface DocumentDetail {
  id: string;
  title: string;
  description: string | null;
  tags: string[];
  created_at: string;
  owner_user_id?: string | null;
  owner_name?: string | null;
  visibility?: "private" | "workspace";
  access?: DocumentAccessInfo;
  version: {
    id: string;
    mime_type: string;
    byte_size: number;
    page_count: number | null;
    parse_status: string;
    ocr_used: boolean;
    overview: DocumentItem["overview"];
  } | null;
  sections: Array<{
    id: string;
    heading_level: number;
    title: string;
    page_start: number;
    page_end: number;
  }>;
  tables: Array<{
    id: string;
    page_number: number;
    table_index: number;
    caption: string | null;
    headers: string[];
    preview_rows: unknown[][];
    row_count: number;
    col_count: number;
    bbox: Record<string, unknown> | null;
  }>;
  chunks: Array<{
    id: string;
    chunk_index: number;
    page_number: number;
    chunk_type: string;
    token_count: number;
    content_text: string;
    embedding_model: string;
  }>;
}

export interface CitationItem {
  id: string;
  chip_number: number;
  document_id: string;
  document_title: string;
  chunk_id: string;
  page_number: number;
  section_title?: string | null;
  quoted_snippet: string;
  claim_type: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  model_used: string | null;
  confidence_label?: string;
  live_llm_used?: boolean;
  fallback_reason?: string | null;
  created_at: string;
  citations: CitationItem[];
}

export interface ConversationSummary {
  id: string;
  title: string;
  scope_document_ids: string[];
  created_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: ChatMessage[];
}

export interface DatasetItem {
  id: string;
  source_doc_id: string;
  name: string;
  row_count: number;
  schema: Record<string, string>;
  created_at: string;
}

export interface AnalyticsQueryResponse {
  dataset_id: string;
  dataset_name: string;
  query_spec: Record<string, unknown>;
  sql_lineage: string;
  columns: string[];
  rows: Record<string, unknown>[];
  echarts_config: Record<string, unknown>;
  chart_id: string;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers);
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (
    options.body &&
    !(options.body instanceof FormData) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = (await res.json()) as { detail?: string };
      if (errBody.detail) detail = errBody.detail;
    } catch {
      // keep default detail
    }
    if (res.status === 401 && typeof window !== "undefined") {
      clearStoredSession();
    }
    throw new Error(detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export async function downloadAuthorizedBlob(
  path: string,
  filename: string,
): Promise<void> {
  const token = getStoredToken();
  const res = await fetch(`${API_BASE_URL}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    throw new Error(`Download failed (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function downloadViaSignedUrl(
  workspaceId: string,
  docId: string,
  filename: string,
): Promise<void> {
  const meta = await apiRequest<{ signed_path: string }>(
    `/api/v1/workspaces/${workspaceId}/documents/${docId}/signed-url`,
    { method: "POST" },
  );
  const res = await fetch(`${API_BASE_URL}${meta.signed_path}`);
  if (!res.ok) {
    throw new Error(`Download failed (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export interface UploadDocumentResult {
  deduplicated: boolean;
  document: { id: string; title: string; created_at: string };
  version: { id: string; byte_size: number; page_count: number; parse_status: string };
  job: { id: string; status: string; progress_pct: number; current_stage: string | null };
}

export function uploadDocumentWithProgress(
  workspaceId: string,
  file: File,
  options: {
    idempotencyKey?: string;
    title?: string;
    onProgress?: (percent: number) => void;
  } = {},
): Promise<UploadDocumentResult> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/documents`);
    const token = getStoredToken();
    if (token) {
      xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    }
    if (options.idempotencyKey) {
      xhr.setRequestHeader("Idempotency-Key", options.idempotencyKey);
    }

    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable && options.onProgress) {
        options.onProgress(Math.min(95, Math.round((evt.loaded / evt.total) * 100)));
      }
    };

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        options.onProgress?.(100);
        try {
          resolve(JSON.parse(xhr.responseText) as UploadDocumentResult);
        } catch {
          reject(new Error("Upload completed, but server response was invalid JSON."));
        }
        return;
      }
      if (xhr.status === 401 && typeof window !== "undefined") {
        clearStoredSession();
      }
      let detail = `Upload failed (${xhr.status})`;
      try {
        const parsed = JSON.parse(xhr.responseText) as { detail?: string };
        if (parsed.detail) detail = parsed.detail;
      } catch {
        // ignore JSON parse errors
      }
      reject(new Error(detail));
    };

    xhr.onerror = () => {
      reject(
        new Error("Network interruption while uploading. Click Retry to resume safely."),
      );
    };
    xhr.ontimeout = () => {
      reject(new Error("Upload timed out. Click Retry using the same file."));
    };

    const formData = new FormData();
    formData.append("file", file);
    if (options.title) {
      formData.append("title", options.title);
    }
    xhr.send(formData);
  });
}

export interface StreamCompletePayload {
  user_message: ChatMessage;
  assistant_message: ChatMessage;
  telemetry: {
    retrieval_mode: string;
    max_cosine_score: number;
    latency_ms: number;
    live_llm_used: boolean;
    fallback_reason: string | null;
    evidence_sufficient: boolean;
  };
}

export async function streamChatMessage(
  workspaceId: string,
  convId: string,
  payload: { query: string; document_ids?: string[]; mode?: AnswerMode },
  handlers: {
    onDelta: (partialText: string) => void;
    onComplete: (result: StreamCompletePayload) => void;
    signal?: AbortSignal;
  },
): Promise<void> {
  const token = getStoredToken();
  const res = await fetch(
    `${API_BASE_URL}/api/v1/workspaces/${workspaceId}/conversations/${convId}/messages/stream`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
      signal: handlers.signal,
    },
  );
  if (!res.ok || !res.body) {
    let detail = `Assistant request failed (${res.status})`;
    try {
      const parsed = (await res.json()) as { detail?: string };
      if (parsed.detail) detail = parsed.detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let accumulated = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      const lines = frame.split("\n");
      const eventLine = lines.find((l) => l.startsWith("event: "));
      const dataLine = lines.find((l) => l.startsWith("data: "));
      if (!eventLine || !dataLine) continue;
      const eventType = eventLine.slice(7).trim();
      const rawJson = dataLine.slice(6).trim();
      if (eventType === "delta") {
        const chunk = JSON.parse(rawJson) as { text: string };
        accumulated += chunk.text;
        handlers.onDelta(accumulated);
      } else if (eventType === "complete") {
        handlers.onComplete(JSON.parse(rawJson) as StreamCompletePayload);
      }
    }
  }
}

export interface DatasetProfile {
  id: string;
  name: string;
  row_count: number;
  schema: Record<string, string>;
  columns: string[];
  date_columns: string[];
  preview_rows: Record<string, unknown>[];
}

export interface DatasetDrilldownResponse {
  dataset_id: string;
  filter_column: string | null;
  filter_value: string | null;
  columns: string[];
  rows: Record<string, unknown>[];
  total_returned: number;
}

export interface PrototypePlan {
  plan_id: string;
  name: string;
  audience: "student" | "researcher" | "corporate";
  monthly_price_inr: number | null;
  yearly_price_inr: number | null;
  tagline: string;
  recommended: boolean;
  limits: {
    max_documents: number;
    max_storage_bytes: number;
    max_storage_mb: number;
    max_monthly_ai_questions: number;
    max_seats: number;
  };
  capabilities: {
    compare: boolean;
    workflows: boolean;
    exports: boolean;
  };
  features: string[];
  pricing_status: string;
}

export interface BillingPlansResponse {
  prototype_mode: boolean;
  currency: string;
  notice: string;
  plans: PrototypePlan[];
}

export interface SubscriptionStateResponse {
  prototype_mode: boolean;
  notice: string;
  subscription: {
    id: string;
    workspace_id: string;
    plan_id: string;
    billing_cycle: "monthly" | "yearly";
    status: string;
    provider: string;
    is_prototype: boolean;
    current_period_start: string;
    current_period_end: string | null;
    canceled_at: string | null;
  };
  active_plan: PrototypePlan;
  usage: {
    documents: number;
    storage_bytes: number;
    storage_mb: number;
    ai_questions_this_month: number;
    seats: number;
  };
  billing_history: Array<{
    id: string;
    event_type: string;
    plan_id: string;
    billing_cycle: string;
    amount_inr: number | null;
    note: string;
    created_at: string;
  }>;
}

export type AnswerMode = "auto" | "business" | "research" | "general";

export type PolicyStatus =
  | "draft"
  | "under_review"
  | "approved"
  | "published"
  | "superseded"
  | "withdrawn";

export interface PolicyCollectionItem {
  id: string;
  name: string;
  description: string | null;
  created_by_user_id: string | null;
  created_at: string;
  policy_count: number;
}

export interface PolicyVersionItem {
  id: string;
  policy_id: string;
  version_label: string;
  document_id: string;
  document_title: string;
  change_summary: string | null;
  effective_date: string | null;
  expiry_date: string | null;
  status: PolicyStatus;
  approved_by_user_id: string | null;
  approved_by_name: string | null;
  created_by_user_id: string | null;
  created_at: string;
  published_at: string | null;
}

export interface PolicyItem {
  id: string;
  title: string;
  description: string | null;
  status: PolicyStatus;
  version_label: string;
  effective_date: string | null;
  expiry_date: string | null;
  review_note: string | null;
  collection_id: string | null;
  collection_name: string | null;
  document_id: string;
  document_title: string;
  owner_user_id: string | null;
  owner_name: string | null;
  approver_user_id: string | null;
  approver_name: string | null;
  created_by_user_id: string | null;
  created_at: string;
  updated_at: string;
  published_at: string | null;
  is_effective: boolean;
  versions_count: number;
  versions?: PolicyVersionItem[];
}

export interface PolicySummary {
  total: number;
  by_status: Record<PolicyStatus, number>;
  published_effective: number;
  expiring_soon: number;
  missing_approver: number;
  collections: number;
}

export interface PolicyDiffLine {
  kind: "add" | "remove" | "equal" | "header";
  text: string;
}

export interface PolicyCompareResponse {
  policy_id: string;
  from_version: {
    id: string;
    version_label: string;
    document_id: string;
    document_title: string;
    status: PolicyStatus;
    created_at: string;
  };
  to_version: {
    id: string;
    version_label: string;
    document_id: string;
    document_title: string;
    status: PolicyStatus;
    created_at: string;
  };
  added_lines: number;
  removed_lines: number;
  truncated: boolean;
  diff: PolicyDiffLine[];
}


// ---------------------------------------------------------------------------
// Multi-workspace, dynamic roles, organisation and collaboration
// ---------------------------------------------------------------------------

export interface PermissionItem {
  key: string;
  label: string;
  group: string;
  description: string;
}

export interface RoleItem {
  id: string;
  key: string;
  name: string;
  description: string | null;
  is_system: boolean;
  permissions: string[];
  resolved_permissions?: string[];
  inherits_role_id: string | null;
  inherits_role_name?: string | null;
}

export interface DepartmentItem {
  id: string;
  name: string;
  description: string | null;
  parent_department_id: string | null;
  parent_department_name?: string | null;
  created_at?: string;
}

export interface TeamMemberInfo {
  user_id: string;
  full_name: string;
  email: string;
  role_label: string | null;
}

export interface TeamItem {
  id: string;
  name: string;
  kind: string;
  description: string | null;
  department_id: string | null;
  department_name?: string | null;
  members?: TeamMemberInfo[];
  created_at?: string;
}

export interface JobTitleItem {
  id: string;
  name: string;
  description: string | null;
  is_custom: boolean;
}

export interface RoleAssignmentItem {
  id: string;
  user_id: string;
  user_name: string;
  user_email: string;
  role_id: string;
  role_name: string;
  department_id: string | null;
  department_name: string | null;
  team_id: string | null;
  team_name: string | null;
  job_title_id: string | null;
  job_title_name: string | null;
  manager_user_id: string | null;
  manager_name: string | null;
  start_date: string | null;
  end_date: string | null;
  is_active: boolean;
  is_self?: boolean;
}

export interface DirectoryMember {
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  joined_at?: string;
}

export interface AccessContext {
  workspace: {
    id: string;
    name: string;
    slug: string;
    workspace_type: WorkspaceType;
  };
  membership_role: string;
  permissions: string[];
  permission_catalogue: PermissionItem[];
  roles: RoleItem[];
  departments: DepartmentItem[];
  teams: TeamItem[];
  job_titles: JobTitleItem[];
  assignments: RoleAssignmentItem[];
  my_assignments: RoleAssignmentItem[];
  my_assigned_roles: Array<{ id: string; name: string; permissions: string[] }>;
  members: DirectoryMember[];
  unread_notifications: number;
}

export interface TaskCommentItem {
  id: string;
  task_id?: string;
  author_user_id: string;
  author_name: string;
  body: string;
  created_at: string;
}

export interface CollaborationTaskItem {
  id: string;
  title: string;
  description: string | null;
  task_type: "task" | "review" | "approval";
  status: "open" | "in_review" | "approved" | "changes_requested" | "completed";
  created_by_user_id: string;
  created_by_name: string;
  assignee_user_id: string | null;
  assignee_name: string | null;
  department_id: string | null;
  department_name: string | null;
  team_id: string | null;
  team_name: string | null;
  document_id: string | null;
  document_title: string | null;
  document_restricted: boolean;
  due_date: string | null;
  decision_note: string | null;
  created_at: string;
  updated_at: string;
  comments: TaskCommentItem[];
}

export interface NotificationItem {
  id: string;
  title: string;
  body: string | null;
  link_path: string | null;
  read_at: string | null;
  created_at: string;
}

export interface NotificationsResponse {
  unread: number;
  notifications: NotificationItem[];
}
