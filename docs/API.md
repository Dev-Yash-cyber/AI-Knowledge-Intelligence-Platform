# API Reference (`/api/v1`)

All errors follow one uniform JSON envelope:
```json
{
  "error": {
    "code": "not_found",
    "message": "Document not found.",
    "request_id": "uuid"
  }
}
```
List endpoints accept `?limit=50&offset=0` and return `{"items": [...], "meta": {"total": N, "limit": 50, "offset": 0}}`.

## Endpoints

| Method | Path | Auth / Role | Request / Query | Response |
|---|---|---|---|---|
| `GET` | `/api/v1/health` | Public | — | `HealthResponse` (200) |
| `GET` | `/api/v1/ready` | Public | — | `ReadinessResponse` (200/503) |
| `POST` | `/api/v1/auth/register` | Public | `RegisterRequest` | `TokenPairResponse` (201) |
| `POST` | `/api/v1/auth/login` | Public | `LoginRequest` | `TokenPairResponse` (200) |
| `POST` | `/api/v1/auth/refresh` | Public | `RefreshRequest` | `TokenPairResponse` (200) |
| `POST` | `/api/v1/auth/logout` | Public | `LogoutRequest` | `MessageResponse` (200) |
| `GET` | `/api/v1/auth/me` | Bearer JWT | — | `UserResponse` (200) |
| `POST` | `/api/v1/workspaces` | Bearer JWT | `WorkspaceCreateRequest` | `WorkspaceResponse` (201) |
| `GET` | `/api/v1/workspaces` | Bearer JWT | `limit`, `offset` | `PaginatedResponse[WorkspaceResponse]` |
| `GET` | `/api/v1/workspaces/{ws_id}` | Member | — | `WorkspaceResponse` (200 / 404) |
| `GET` | `/api/v1/workspaces/{ws_id}/members` | Member | `limit`, `offset` | `PaginatedResponse[WorkspaceMemberResponse]` |
| `POST` | `/api/v1/workspaces/{ws_id}/members` | Admin/Owner | `WorkspaceMemberAddRequest` | `WorkspaceMemberResponse` (201) |
| `PATCH` | `/api/v1/workspaces/{ws_id}/members/{uid}` | Owner | `WorkspaceMemberUpdateRequest` | `WorkspaceMemberResponse` |
| `DELETE` | `/api/v1/workspaces/{ws_id}/members/{uid}` | Admin/Owner | — | 204 No Content |
| `POST` | `/api/v1/workspaces/{ws_id}/documents` | Member | Multipart `file`, `visibility`, `granted_user_ids` | `DocumentResponse` (202) |
| `GET` | `/api/v1/workspaces/{ws_id}/documents` | Member | `status`, `limit`, `offset` | `PaginatedResponse[DocumentResponse]` |
| `GET` | `/api/v1/workspaces/{ws_id}/documents/{doc_id}` | Permitted | — | `DocumentResponse` (200 / 404) |
| `GET` | `/api/v1/workspaces/{ws_id}/documents/{doc_id}/pages/{page}` | Permitted | — | `DocumentPageResponse` |
| `GET` | `/api/v1/workspaces/{ws_id}/documents/{doc_id}/permissions` | Doc Owner / Admin | — | `DocumentPermissionResponse` |
| `PUT` | `/api/v1/workspaces/{ws_id}/documents/{doc_id}/permissions` | Doc Owner / Admin | `DocumentPermissionUpdateRequest` | `DocumentPermissionResponse` |
| `DELETE` | `/api/v1/workspaces/{ws_id}/documents/{doc_id}` | Doc Owner / Admin | — | 204 No Content |
| `POST` | `/api/v1/workspaces/{ws_id}/search` | Member | `SearchRequest` | `SearchResponse` |
| `POST` | `/api/v1/workspaces/{ws_id}/conversations` | Member | `ConversationCreateRequest` | `ConversationResponse` (201) |
| `GET` | `/api/v1/workspaces/{ws_id}/conversations` | Owner of conv | `limit`, `offset` | `PaginatedResponse[ConversationResponse]` |
| `GET` | `/api/v1/workspaces/{ws_id}/conversations/{conv_id}` | Owner of conv | — | `ConversationResponse` |
| `PATCH` | `/api/v1/workspaces/{ws_id}/conversations/{conv_id}` | Owner of conv | `ConversationUpdateRequest` | `ConversationResponse` |
| `DELETE` | `/api/v1/workspaces/{ws_id}/conversations/{conv_id}` | Owner of conv | — | 204 No Content |
| `GET` | `/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages` | Owner of conv | — | `list[MessageResponseModel]` |
| `POST` | `/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages` | Owner of conv | `AskQuestionRequest` | `AskQuestionResponse` (201) |
| `POST` | `/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages/stream` | Owner of conv | `AskQuestionRequest` | `text/event-stream` (`progress`, `result`) |
| `GET` | `/api/v1/workspaces/{ws_id}/admin/analytics` | Admin/Owner | `start_date`, `end_date` | `AdminAnalyticsResponse` |

Run `python backend/scripts/export_openapi.py` to generate the full machine-readable `backend/openapi.json` contract.
