"""Permission-filtered hybrid retrieval and backend reranking service."""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.providers.embeddings.base import Embedder
from app.providers.reranker.base import RerankCandidate, Reranker
from app.providers.vector.base import VectorStore
from app.providers.vector.bm25_sparse import text_to_sparse_vector
from app.repositories.chunk_repo import ChunkRepository
from app.services.access_service import AccessService


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    """Authorized chunk returned by retrieval + PostgreSQL verification + reranking."""

    chunk_id: str
    document_id: str
    document_name: str
    page_number: int
    chunk_index: int
    content: str
    retrieval_score: float
    rerank_score: float


class RetrievalService:
    """Executes retrieval strictly inside AccessScope with PostgreSQL re-verification."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        embedder: Embedder,
        vector_store: VectorStore,
        reranker: Reranker,
    ) -> None:
        self.session = session
        self.embedder = embedder
        self.vector_store = vector_store
        self.reranker = reranker
        self.settings = get_settings()
        self.access = AccessService(session)
        self.chunk_repo = ChunkRepository(session)

    async def retrieve(
        self,
        *,
        workspace_id: str,
        user_id: str,
        query: str,
        selected_document_ids: list[str] | None = None,
        candidate_top_k: int | None = None,
        rerank_top_n: int | None = None,
        use_reranker: bool = True,
        apply_threshold: bool = True,
    ) -> list[RetrievedChunk]:
        scope = await self.access.build_access_scope(
            workspace_id=workspace_id,
            user_id=user_id,
            selected_document_ids=selected_document_ids,
        )
        # Invariant: empty allowed list short-circuits without calling vector DB or embedder
        if not scope.allowed_document_ids:
            return []

        top_k = candidate_top_k or self.settings.retrieval_top_k
        final_n = rerank_top_n or self.settings.rerank_top_n

        query_vec = await self.embedder.embed_query(query)
        sparse_idx, sparse_vals, q_tokens = text_to_sparse_vector(query)
        hits = await self.vector_store.search(
            scope=scope,
            query_vector=query_vec,
            query_sparse_indices=sparse_idx,
            query_sparse_values=sparse_vals,
            query_tokens=list(q_tokens),
            top_k=top_k,
            hybrid=self.settings.enable_hybrid_search,
        )
        if not hits:
            return []

        hit_score_map = {h.chunk_id: h.score for h in hits}
        ordered_chunk_ids = [h.chunk_id for h in hits]

        # Re-enforce permissions inside PostgreSQL before reranking or prompting
        db_rows = await self.chunk_repo.fetch_authorized_chunks_by_ids(
            workspace_id=workspace_id,
            user_id=user_id,
            allowed_document_ids=list(scope.allowed_document_ids),
            chunk_ids=ordered_chunk_ids,
        )
        if not db_rows:
            return []

        row_map = {chunk.id: (chunk, doc) for chunk, doc in db_rows}
        candidates: list[RerankCandidate] = []
        for cid in ordered_chunk_ids:
            pair = row_map.get(cid)
            if pair is None:
                continue
            chunk, doc = pair
            candidates.append(
                RerankCandidate(
                    chunk_id=chunk.id,
                    document_id=doc.id,
                    document_name=doc.filename,
                    page_number=chunk.page_number,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    retrieval_score=hit_score_map[cid],
                )
            )

        if not candidates:
            return []

        if not use_reranker:
            return [
                RetrievedChunk(
                    chunk_id=c.chunk_id,
                    document_id=c.document_id,
                    document_name=c.document_name,
                    page_number=c.page_number,
                    chunk_index=c.chunk_index,
                    content=c.content,
                    retrieval_score=c.retrieval_score,
                    rerank_score=c.retrieval_score,
                )
                for c in candidates[:final_n]
            ]

        reranked = await self.reranker.rerank(query, candidates, final_n)
        threshold = self.settings.rerank_score_threshold if apply_threshold else -1.0
        filtered = [r for r in reranked if r.rerank_score >= threshold]
        return [
            RetrievedChunk(
                chunk_id=r.candidate.chunk_id,
                document_id=r.candidate.document_id,
                document_name=r.candidate.document_name,
                page_number=r.candidate.page_number,
                chunk_index=r.candidate.chunk_index,
                content=r.candidate.content,
                retrieval_score=r.candidate.retrieval_score,
                rerank_score=r.rerank_score,
            )
            for r in filtered
        ]
