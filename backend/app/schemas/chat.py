"""Conversation, RAG question answering, and citation schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ConversationCreateRequest(BaseModel):
    title: str = Field(default="New Conversation", min_length=1, max_length=240)
    selected_document_ids: list[str] = Field(default_factory=list)


class ConversationUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    selected_document_ids: list[str] | None = None


class ConversationResponse(BaseModel):
    id: str
    workspace_id: str
    user_id: str
    title: str
    selected_document_ids: list[str]
    created_at: datetime
    updated_at: datetime


class CitationResponse(BaseModel):
    citation_index: int
    document_id: str | None
    document_name: str
    page_number: int
    chunk_id: str | None
    quote: str
    claim_text: str


class MessageResponseModel(BaseModel):
    id: str
    conversation_id: str
    role: Literal["user", "assistant"]
    content: str
    standalone_query: str | None = None
    found: bool | None = None
    redacted: bool = False
    citations: list[CitationResponse] = Field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model_name: str | None = None
    created_at: datetime


class AskQuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    selected_document_ids: list[str] | None = None


class AskQuestionResponse(BaseModel):
    conversation_id: str
    user_message: MessageResponseModel
    assistant_message: MessageResponseModel
