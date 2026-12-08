"""Conversations, messages, and RAG question-answering routes."""

import asyncio
import json
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_user,
    provide_embedder,
    provide_llm_client,
    provide_reranker,
    provide_vector_store,
)
from app.db.models import User
from app.db.session import get_db_session
from app.providers.embeddings.base import Embedder
from app.providers.llm.base import LLMClient
from app.providers.reranker.base import Reranker
from app.providers.vector.base import VectorStore
from app.schemas.chat import (
    AskQuestionRequest,
    AskQuestionResponse,
    ConversationCreateRequest,
    ConversationResponse,
    ConversationUpdateRequest,
    MessageResponseModel,
)
from app.schemas.common import PageMeta, PaginatedResponse
from app.services.rag_service import RAGService
from app.services.retrieval_service import RetrievalService

router = APIRouter(prefix="/workspaces/{workspace_id}/conversations", tags=["Conversations"])


def _build_rag_service(
    session: AsyncSession,
    embedder: Embedder,
    vector_store: VectorStore,
    reranker: Reranker,
    llm_client: LLMClient,
) -> RAGService:
    retrieval = RetrievalService(
        session,
        embedder=embedder,
        vector_store=vector_store,
        reranker=reranker,
    )
    return RAGService(session, retrieval_service=retrieval, llm_client=llm_client)


@router.post("", response_model=ConversationResponse, status_code=201)
async def create_conversation(
    workspace_id: str,
    body: ConversationCreateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    embedder: Embedder = Depends(provide_embedder),
    vector_store: VectorStore = Depends(provide_vector_store),
    reranker: Reranker = Depends(provide_reranker),
    llm_client: LLMClient = Depends(provide_llm_client),
) -> ConversationResponse:
    service = _build_rag_service(session, embedder, vector_store, reranker, llm_client)
    return await service.create_conversation(
        workspace_id=workspace_id,
        user_id=current_user.id,
        title=body.title,
        selected_document_ids=body.selected_document_ids,
    )


@router.get("", response_model=PaginatedResponse[ConversationResponse])
async def list_conversations(
    workspace_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    embedder: Embedder = Depends(provide_embedder),
    vector_store: VectorStore = Depends(provide_vector_store),
    reranker: Reranker = Depends(provide_reranker),
    llm_client: LLMClient = Depends(provide_llm_client),
) -> PaginatedResponse[ConversationResponse]:
    service = _build_rag_service(session, embedder, vector_store, reranker, llm_client)
    items, total = await service.list_conversations(
        workspace_id=workspace_id, user_id=current_user.id, limit=limit, offset=offset
    )
    return PaginatedResponse(items=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.get("/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    workspace_id: str,
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    embedder: Embedder = Depends(provide_embedder),
    vector_store: VectorStore = Depends(provide_vector_store),
    reranker: Reranker = Depends(provide_reranker),
    llm_client: LLMClient = Depends(provide_llm_client),
) -> ConversationResponse:
    service = _build_rag_service(session, embedder, vector_store, reranker, llm_client)
    return await service.get_conversation(
        workspace_id=workspace_id, conversation_id=conversation_id, user_id=current_user.id
    )


@router.patch("/{conversation_id}", response_model=ConversationResponse)
async def update_conversation(
    workspace_id: str,
    conversation_id: str,
    body: ConversationUpdateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    embedder: Embedder = Depends(provide_embedder),
    vector_store: VectorStore = Depends(provide_vector_store),
    reranker: Reranker = Depends(provide_reranker),
    llm_client: LLMClient = Depends(provide_llm_client),
) -> ConversationResponse:
    service = _build_rag_service(session, embedder, vector_store, reranker, llm_client)
    return await service.update_conversation(
        workspace_id=workspace_id,
        conversation_id=conversation_id,
        user_id=current_user.id,
        title=body.title,
        selected_document_ids=body.selected_document_ids,
    )


@router.delete("/{conversation_id}", status_code=204)
async def delete_conversation(
    workspace_id: str,
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    embedder: Embedder = Depends(provide_embedder),
    vector_store: VectorStore = Depends(provide_vector_store),
    reranker: Reranker = Depends(provide_reranker),
    llm_client: LLMClient = Depends(provide_llm_client),
) -> None:
    service = _build_rag_service(session, embedder, vector_store, reranker, llm_client)
    await service.delete_conversation(
        workspace_id=workspace_id, conversation_id=conversation_id, user_id=current_user.id
    )


@router.get("/{conversation_id}/messages", response_model=list[MessageResponseModel])
async def list_messages(
    workspace_id: str,
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    embedder: Embedder = Depends(provide_embedder),
    vector_store: VectorStore = Depends(provide_vector_store),
    reranker: Reranker = Depends(provide_reranker),
    llm_client: LLMClient = Depends(provide_llm_client),
) -> list[MessageResponseModel]:
    service = _build_rag_service(session, embedder, vector_store, reranker, llm_client)
    return await service.list_messages(
        workspace_id=workspace_id, conversation_id=conversation_id, user_id=current_user.id
    )


@router.post("/{conversation_id}/messages", response_model=AskQuestionResponse, status_code=201)
async def ask_question(
    workspace_id: str,
    conversation_id: str,
    body: AskQuestionRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    embedder: Embedder = Depends(provide_embedder),
    vector_store: VectorStore = Depends(provide_vector_store),
    reranker: Reranker = Depends(provide_reranker),
    llm_client: LLMClient = Depends(provide_llm_client),
) -> AskQuestionResponse:
    service = _build_rag_service(session, embedder, vector_store, reranker, llm_client)
    return await service.ask_question(
        workspace_id=workspace_id,
        conversation_id=conversation_id,
        user_id=current_user.id,
        question=body.question,
        selected_document_ids=body.selected_document_ids,
    )


@router.post("/{conversation_id}/messages/stream")
async def ask_question_stream_progress(
    workspace_id: str,
    conversation_id: str,
    body: AskQuestionRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    embedder: Embedder = Depends(provide_embedder),
    vector_store: VectorStore = Depends(provide_vector_store),
    reranker: Reranker = Depends(provide_reranker),
    llm_client: LLMClient = Depends(provide_llm_client),
) -> StreamingResponse:
    """Stream ONLY pipeline progress states; emit answer only after citation verification."""
    service = _build_rag_service(session, embedder, vector_store, reranker, llm_client)
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    async def on_progress(stage: str) -> None:
        await queue.put(f"event: progress\ndata: {json.dumps({'stage': stage})}\n\n")

    async def runner() -> None:
        try:
            result = await service.ask_question(
                workspace_id=workspace_id,
                conversation_id=conversation_id,
                user_id=current_user.id,
                question=body.question,
                selected_document_ids=body.selected_document_ids,
                on_progress=on_progress,
            )
            payload = result.model_dump(mode="json")
            await queue.put(f"event: result\ndata: {json.dumps(payload)}\n\n")
        except Exception as exc:
            await queue.put(
                f"event: error\ndata: {json.dumps({'message': str(exc)})}\n\n"
            )
        finally:
            await queue.put(None)

    async def event_stream() -> AsyncGenerator[str, None]:
        task = asyncio.create_task(runner())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield item
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(event_stream(), media_type="text/event-stream")
