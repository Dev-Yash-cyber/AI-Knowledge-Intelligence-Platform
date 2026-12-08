import type {
  AdminAnalyticsResponse,
  AskQuestionResponse,
  ConversationResponse,
  DocumentPageResponse,
  DocumentPermissionResponse,
  DocumentResponse,
  DocumentVisibility,
  ErrorEnvelope,
  MessageResponseModel,
  PaginatedResponse,
  TokenPairResponse,
  UserResponse,
  WorkspaceMemberResponse,
  WorkspaceResponse,
  WorkspaceRole,
} from "../types/api";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "/api/v1";

const ACCESS_KEY = "akip_access_token";
const REFRESH_KEY = "akip_refresh_token";

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string;

  constructor(status: number, code: string, message: string, requestId = "") {
    super(message);
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

export function getStoredTokens(): { accessToken: string | null; refreshToken: string | null } {
  return {
    accessToken: localStorage.getItem(ACCESS_KEY),
    refreshToken: localStorage.getItem(REFRESH_KEY),
  };
}

export function storeTokens(accessToken: string, refreshToken: string): void {
  localStorage.setItem(ACCESS_KEY, accessToken);
  localStorage.setItem(REFRESH_KEY, refreshToken);
}

export function clearTokens(): void {
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

let refreshInFlight: Promise<string | null> | null = null;
let onSessionExpiredCallback: (() => void) | null = null;

export function setOnSessionExpired(cb: () => void): void {
  onSessionExpiredCallback = cb;
}

async function rotateRefreshToken(): Promise<string | null> {
  if (refreshInFlight) {
    return refreshInFlight;
  }
  refreshInFlight = (async () => {
    const { refreshToken } = getStoredTokens();
    if (!refreshToken) {
      return null;
    }
    const resp = await fetch(`${API_BASE_URL}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!resp.ok) {
      clearTokens();
      onSessionExpiredCallback?.();
      return null;
    }
    const data = (await resp.json()) as TokenPairResponse;
    storeTokens(data.access_token, data.refresh_token);
    return data.access_token;
  })();

  try {
    return await refreshInFlight;
  } finally {
    refreshInFlight = null;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true
): Promise<T> {
  const { accessToken } = getStoredTokens();
  const headers = new Headers(options.headers);
  if (accessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });

  if (resp.status === 401 && retryOn401 && !path.startsWith("/auth/")) {
    const freshToken = await rotateRefreshToken();
    if (freshToken) {
      headers.set("Authorization", `Bearer ${freshToken}`);
      return request<T>(path, { ...options, headers }, false);
    }
  }

  if (!resp.ok) {
    let code = "http_error";
    let message = `Request failed (${resp.status})`;
    let requestId = "";
    try {
      const errBody = (await resp.json()) as Partial<ErrorEnvelope>;
      if (errBody.error) {
        code = errBody.error.code;
        message = errBody.error.message;
        requestId = errBody.error.request_id;
      }
    } catch {
      // non-JSON response
    }
    throw new ApiClientError(resp.status, code, message, requestId);
  }

  if (resp.status === 204) {
    return undefined as T;
  }
  return (await resp.json()) as T;
}

export const api = {
  register(email: string, fullName: string, password: string): Promise<TokenPairResponse> {
    return request<TokenPairResponse>(
      "/auth/register",
      {
        method: "POST",
        body: JSON.stringify({ email, full_name: fullName, password }),
      },
      false
    );
  },

  login(email: string, password: string): Promise<TokenPairResponse> {
    return request<TokenPairResponse>(
      "/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ email, password }),
      },
      false
    );
  },

  logout(refreshToken: string): Promise<{ message: string }> {
    return request<{ message: string }>(
      "/auth/logout",
      {
        method: "POST",
        body: JSON.stringify({ refresh_token: refreshToken }),
      },
      false
    );
  },

  me(): Promise<UserResponse> {
    return request<UserResponse>("/auth/me");
  },

  listWorkspaces(): Promise<PaginatedResponse<WorkspaceResponse>> {
    return request<PaginatedResponse<WorkspaceResponse>>("/workspaces?limit=100");
  },

  createWorkspace(name: string): Promise<WorkspaceResponse> {
    return request<WorkspaceResponse>("/workspaces", {
      method: "POST",
      body: JSON.stringify({ name }),
    });
  },

  listMembers(workspaceId: string): Promise<PaginatedResponse<WorkspaceMemberResponse>> {
    return request<PaginatedResponse<WorkspaceMemberResponse>>(
      `/workspaces/${workspaceId}/members?limit=100`
    );
  },

  addMember(
    workspaceId: string,
    email: string,
    role: WorkspaceRole
  ): Promise<WorkspaceMemberResponse> {
    return request<WorkspaceMemberResponse>(`/workspaces/${workspaceId}/members`, {
      method: "POST",
      body: JSON.stringify({ email, role }),
    });
  },

  updateMemberRole(
    workspaceId: string,
    memberUserId: string,
    role: WorkspaceRole
  ): Promise<WorkspaceMemberResponse> {
    return request<WorkspaceMemberResponse>(
      `/workspaces/${workspaceId}/members/${memberUserId}`,
      {
        method: "PATCH",
        body: JSON.stringify({ role }),
      }
    );
  },

  removeMember(workspaceId: string, memberUserId: string): Promise<void> {
    return request<void>(`/workspaces/${workspaceId}/members/${memberUserId}`, {
      method: "DELETE",
    });
  },

  listDocuments(workspaceId: string): Promise<PaginatedResponse<DocumentResponse>> {
    return request<PaginatedResponse<DocumentResponse>>(
      `/workspaces/${workspaceId}/documents?limit=200`
    );
  },

  uploadDocument(
    workspaceId: string,
    file: File,
    visibility: DocumentVisibility
  ): Promise<DocumentResponse> {
    const form = new FormData();
    form.append("file", file);
    form.append("visibility", visibility);
    return request<DocumentResponse>(`/workspaces/${workspaceId}/documents`, {
      method: "POST",
      body: form,
    });
  },

  deleteDocument(workspaceId: string, documentId: string): Promise<void> {
    return request<void>(`/workspaces/${workspaceId}/documents/${documentId}`, {
      method: "DELETE",
    });
  },

  reprocessDocument(workspaceId: string, documentId: string): Promise<DocumentResponse> {
    return request<DocumentResponse>(
      `/workspaces/${workspaceId}/documents/${documentId}/reprocess`,
      { method: "POST" }
    );
  },

  getDocumentPage(
    workspaceId: string,
    documentId: string,
    pageNumber: number
  ): Promise<DocumentPageResponse> {
    return request<DocumentPageResponse>(
      `/workspaces/${workspaceId}/documents/${documentId}/pages/${pageNumber}`
    );
  },

  getDocumentPermissions(
    workspaceId: string,
    documentId: string
  ): Promise<DocumentPermissionResponse> {
    return request<DocumentPermissionResponse>(
      `/workspaces/${workspaceId}/documents/${documentId}/permissions`
    );
  },

  updateDocumentPermissions(
    workspaceId: string,
    documentId: string,
    visibility: DocumentVisibility,
    userIds: string[]
  ): Promise<DocumentPermissionResponse> {
    return request<DocumentPermissionResponse>(
      `/workspaces/${workspaceId}/documents/${documentId}/permissions`,
      {
        method: "PUT",
        body: JSON.stringify({ visibility, user_ids: userIds }),
      }
    );
  },

  listConversations(workspaceId: string): Promise<PaginatedResponse<ConversationResponse>> {
    return request<PaginatedResponse<ConversationResponse>>(
      `/workspaces/${workspaceId}/conversations?limit=100`
    );
  },

  createConversation(
    workspaceId: string,
    title: string,
    selectedDocumentIds: string[]
  ): Promise<ConversationResponse> {
    return request<ConversationResponse>(`/workspaces/${workspaceId}/conversations`, {
      method: "POST",
      body: JSON.stringify({ title, selected_document_ids: selectedDocumentIds }),
    });
  },

  deleteConversation(workspaceId: string, conversationId: string): Promise<void> {
    return request<void>(`/workspaces/${workspaceId}/conversations/${conversationId}`, {
      method: "DELETE",
    });
  },

  listMessages(workspaceId: string, conversationId: string): Promise<MessageResponseModel[]> {
    return request<MessageResponseModel[]>(
      `/workspaces/${workspaceId}/conversations/${conversationId}/messages`
    );
  },

  askQuestion(
    workspaceId: string,
    conversationId: string,
    question: string,
    selectedDocumentIds: string[] | null
  ): Promise<AskQuestionResponse> {
    return request<AskQuestionResponse>(
      `/workspaces/${workspaceId}/conversations/${conversationId}/messages`,
      {
        method: "POST",
        body: JSON.stringify({ question, selected_document_ids: selectedDocumentIds }),
      }
    );
  },

  async askQuestionWithProgress(
    workspaceId: string,
    conversationId: string,
    question: string,
    selectedDocumentIds: string[] | null,
    onProgress: (stage: string) => void
  ): Promise<AskQuestionResponse> {
    const { accessToken } = getStoredTokens();
    const resp = await fetch(
      `${API_BASE_URL}/workspaces/${workspaceId}/conversations/${conversationId}/messages/stream`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        },
        body: JSON.stringify({ question, selected_document_ids: selectedDocumentIds }),
      }
    );

    if (resp.status === 401) {
      const fresh = await rotateRefreshToken();
      if (fresh) {
        return this.askQuestion(workspaceId, conversationId, question, selectedDocumentIds);
      }
      throw new ApiClientError(401, "unauthorized", "Session expired.");
    }

    if (!resp.ok || !resp.body) {
      return this.askQuestion(workspaceId, conversationId, question, selectedDocumentIds);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalResult: AskQuestionResponse | null = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() ?? "";
      for (const block of blocks) {
        const lines = block.split("\n");
        const eventLine = lines.find((l) => l.startsWith("event: "));
        const dataLine = lines.find((l) => l.startsWith("data: "));
        if (!eventLine || !dataLine) continue;
        const ev = eventLine.slice(7).trim();
        const payload = JSON.parse(dataLine.slice(6)) as Record<string, unknown>;
        if (ev === "progress" && typeof payload.stage === "string") {
          onProgress(payload.stage);
        } else if (ev === "result") {
          finalResult = payload as unknown as AskQuestionResponse;
        } else if (ev === "error") {
          throw new ApiClientError(500, "stream_error", String(payload.message ?? "Query failed"));
        }
      }
    }

    if (!finalResult) {
      throw new ApiClientError(500, "stream_incomplete", "No verified answer returned.");
    }
    return finalResult;
  },

  getAnalytics(
    workspaceId: string,
    startDate?: string,
    endDate?: string
  ): Promise<AdminAnalyticsResponse> {
    const params = new URLSearchParams();
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    const qs = params.toString() ? `?${params.toString()}` : "";
    return request<AdminAnalyticsResponse>(`/workspaces/${workspaceId}/admin/analytics${qs}`);
  },
};
