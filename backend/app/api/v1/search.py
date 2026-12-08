"""Permission-filtered semantic and hybrid search route."""

import time

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_user,
    provide_embedder,
    provide_reranker,
    provide_vector_store,
)
from app.db.models import User
from app.db.session import get_db_session
from app.providers.embeddings.base import Embedder
from app.providers.reranker.base import Reranker
from app.providers.vector.base import VectorStore
from app.repositories.usage_repo import UsageRepository
from app.schemas.search import SearchHitResponse, SearchRequest, SearchResponse
from app.services.retrieval_service import RetrievalService

router = APIRouter(prefix="/workspaces/{workspace_id}/search", tags=["Search"])


@router.post("", response_model=SearchResponse)
async def search_documents(
    workspace_id: str,
    body: SearchRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    embedder: Embedder = Depends(provide_embedder),
    vector_store: VectorStore = Depends(provide_vector_store),
    reranker: Reranker = Depends(provide_reranker),
) -> SearchResponse:
    started = time.monotonic()
    retrieval = RetrievalService(
        session,
        embedder=embedder,
        vector_store=vector_store,
        reranker=reranker,
    )
    chunks = await retrieval.retrieve(
        workspace_id=workspace_id,
        user_id=current_user.id,
        query=body.query,
        selected_document_ids=body.document_ids,
        rerank_top_n=body.top_k,
        use_reranker=body.use_reranker,
        apply_threshold=False,
    )
    latency_ms = int((time.monotonic() - started) * 1000)
    await UsageRepository(session).record_event(
        workspace_id=workspace_id,
        user_id=current_user.id,
        event_type="search",
        latency_ms=latency_ms,
        metadata={"hit_count": len(chunks)},
    )
    await session.commit()

    return SearchResponse(
        query=body.query,
        hits=[
            SearchHitResponse(
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                document_name=c.document_name,
                page_number=c.page_number,
                chunk_index=c.chunk_index,
                score=c.rerank_score,
                content=c.content,
            )
            for c in chunks
        ],
    )
