export interface ErrorDetail {
  code: string;
  message: string;
  request_id: string;
}

export interface ErrorEnvelope {
  error: ErrorDetail;
}

export interface PageMeta {
  total: number;
  limit: number;
  offset: number;
}

export interface PaginatedResponse<T> {
  items: T[];
  meta: PageMeta;
}

export interface UserResponse {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_superuser: boolean;
  created_at: string;
}

export interface TokenPairResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: UserResponse;
}

export type WorkspaceRole = "owner" | "admin" | "member";

export interface WorkspaceResponse {
  id: string;
  name: string;
  slug: string;
  role: WorkspaceRole;
  created_at: string;
}

export interface WorkspaceMemberResponse {
  user_id: string;
  email: string;
  full_name: string;
  role: WorkspaceRole;
  created_at: string;
}

export type DocumentVisibility = "workspace" | "restricted";
export type DocumentStatus = "queued" | "processing" | "ready" | "failed";

export interface DocumentResponse {
  id: string;
  workspace_id: string;
  uploaded_by: string | null;
  filename: string;
  file_ext: string;
  mime_type: string;
  size_bytes: number;
  visibility: DocumentVisibility;
  status: DocumentStatus;
  failure_reason: string | null;
  page_count: number;
  embedding_model: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentPermissionResponse {
  document_id: string;
  visibility: DocumentVisibility;
  granted_user_ids: string[];
}

export interface DocumentPageChunkResponse {
  chunk_id: string;
  chunk_index: number;
  line_start: number | null;
  line_end: number | null;
  content: string;
}

export interface DocumentPageResponse {
  document_id: string;
  filename: string;
  page_number: number;
  total_pages: number;
  chunks: DocumentPageChunkResponse[];
}

export interface ConversationResponse {
  id: string;
  workspace_id: string;
  user_id: string;
  title: string;
  selected_document_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface CitationResponse {
  citation_index: number;
  document_id: string | null;
  document_name: string;
  page_number: number;
  chunk_id: string | null;
  quote: string;
  claim_text: string;
}

export interface MessageResponseModel {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  standalone_query: string | null;
  found: boolean | null;
  redacted: boolean;
  citations: CitationResponse[];
  prompt_tokens: number;
  completion_tokens: number;
  model_name: string | null;
  created_at: string;
}

export interface AskQuestionResponse {
  conversation_id: string;
  user_message: MessageResponseModel;
  assistant_message: MessageResponseModel;
}

export interface DailyUsagePoint {
  day: string;
  queries: number;
  uploads: number;
  tokens: number;
}

export interface TopUserUsage {
  user_id: string;
  email: string;
  full_name: string;
  query_count: number;
  upload_count: number;
  total_tokens: number;
}

export interface AdminAnalyticsResponse {
  workspace_id: string;
  start_date: string | null;
  end_date: string | null;
  total_queries: number;
  total_uploads: number;
  total_searches: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_tokens: number;
  active_users: number;
  documents_ready: number;
  documents_failed: number;
  avg_query_latency_ms: number;
  daily_series: DailyUsagePoint[];
  top_users: TopUserUsage[];
  generated_at: string;
}
