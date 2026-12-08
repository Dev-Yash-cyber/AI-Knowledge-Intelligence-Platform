"""Document upload, status, permissions, and page viewer schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

DocumentVisibility = Literal["workspace", "restricted"]
DocumentStatus = Literal["queued", "processing", "ready", "failed"]


class DocumentResponse(BaseModel):
    id: str
    workspace_id: str
    uploaded_by: str | None
    filename: str
    file_ext: str
    mime_type: str
    size_bytes: int
    visibility: DocumentVisibility
    status: DocumentStatus
    failure_reason: str | None
    page_count: int
    embedding_model: str | None
    created_at: datetime
    updated_at: datetime


class DocumentPermissionUpdateRequest(BaseModel):
    visibility: DocumentVisibility
    user_ids: list[str] = Field(default_factory=list)


class DocumentPermissionResponse(BaseModel):
    document_id: str
    visibility: DocumentVisibility
    granted_user_ids: list[str]


class DocumentPageChunkResponse(BaseModel):
    chunk_id: str
    chunk_index: int
    line_start: int | None
    line_end: int | None
    content: str


class DocumentPageResponse(BaseModel):
    document_id: str
    filename: str
    page_number: int
    total_pages: int
    chunks: list[DocumentPageChunkResponse]
