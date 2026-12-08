"""PostgreSQL-backed vector store enforcing AccessScope inside the SQL WHERE clause."""

import math
from collections import Counter

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import ChunkVector
from app.providers.vector.base import AccessScope, VectorRecord, VectorSearchHit
from app.providers.vector.bm25_sparse import reciprocal_rank_fusion


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class PostgresVectorStore:
    """Serverless-safe vector store using PostgreSQL with SQL-level permission filtering."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def ensure_collection(self, dimension: int) -> None:
        del dimension

    async def upsert_chunks(self, records: list[VectorRecord]) -> None:
        if not records:
            return
        doc_ids = list({r.document_id for r in records})
        async with self.session_factory() as session:
            await session.execute(
                delete(ChunkVector).where(ChunkVector.document_id.in_(doc_ids))
            )
            for rec in records:
                session.add(
                    ChunkVector(
                        chunk_id=rec.chunk_id,
                        workspace_id=rec.workspace_id,
                        document_id=rec.document_id,
                        page_number=rec.page_number,
                        chunk_index=rec.chunk_index,
                        dense_vector=rec.dense_vector,
                        tokens=list(rec.tokens),
                    )
                )
            await session.commit()

    @staticmethod
    def _bm25_rank(
        query_tokens: list[str],
        rows: list[ChunkVector],
        *,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> list[str]:
        if not query_tokens or not rows:
            return []
        n_docs = len(rows)
        avg_dl = sum(len(r.tokens) for r in rows) / max(n_docs, 1)
        q_terms = set(query_tokens)

        df: dict[str, int] = {t: 0 for t in q_terms}
        tfs: list[Counter[str]] = []
        for row in rows:
            counts = Counter(row.tokens)
            tfs.append(counts)
            for term in q_terms:
                if counts.get(term, 0) > 0:
                    df[term] += 1

        scored: list[tuple[str, float]] = []
        for row, tf_map in zip(rows, tfs, strict=True):
            dl = len(row.tokens) or 1
            score = 0.0
            for term in q_terms:
                freq = tf_map.get(term, 0)
                if freq == 0:
                    continue
                idf = math.log(1.0 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
                denom = freq + k1 * (1.0 - b + b * (dl / max(avg_dl, 1.0)))
                score += idf * (freq * (k1 + 1.0)) / denom
            if score > 0.0:
                scored.append((row.chunk_id, score))

        scored.sort(key=lambda item: item[1], reverse=True)
        return [cid for cid, _ in scored]

    async def search(
        self,
        *,
        scope: AccessScope,
        query_vector: list[float],
        query_sparse_indices: list[int],
        query_sparse_values: list[float],
        query_tokens: list[str],
        top_k: int,
        hybrid: bool = True,
    ) -> list[VectorSearchHit]:
        del query_sparse_indices, query_sparse_values
        if not scope.allowed_document_ids:
            return []

        async with self.session_factory() as session:
            stmt = select(ChunkVector).where(
                ChunkVector.workspace_id == scope.workspace_id,
                ChunkVector.document_id.in_(list(scope.allowed_document_ids)),
            )
            rows = list((await session.execute(stmt)).scalars().all())

        if not rows:
            return []

        row_map = {r.chunk_id: r for r in rows}
        dense_scored = [
            (r.chunk_id, _cosine_similarity(query_vector, list(r.dense_vector)))
            for r in rows
        ]
        dense_scored.sort(key=lambda pair: pair[1], reverse=True)
        dense_ranked = [cid for cid, _ in dense_scored[: max(top_k, 30)]]
        dense_score_map = dict(dense_scored)

        if hybrid and query_tokens:
            sparse_ranked = self._bm25_rank(query_tokens, rows)[: max(top_k, 30)]
            fused = reciprocal_rank_fusion([dense_ranked, sparse_ranked], top_n=top_k)
            return [
                VectorSearchHit(
                    chunk_id=cid,
                    document_id=row_map[cid].document_id,
                    page_number=row_map[cid].page_number,
                    chunk_index=row_map[cid].chunk_index,
                    score=float(score),
                )
                for cid, score in fused
                if cid in row_map
            ]

        return [
            VectorSearchHit(
                chunk_id=cid,
                document_id=row_map[cid].document_id,
                page_number=row_map[cid].page_number,
                chunk_index=row_map[cid].chunk_index,
                score=float(dense_score_map[cid]),
            )
            for cid in dense_ranked[:top_k]
            if cid in row_map
        ]

    async def delete_document(self, *, workspace_id: str, document_id: str) -> None:
        async with self.session_factory() as session:
            await session.execute(
                delete(ChunkVector).where(
                    ChunkVector.workspace_id == workspace_id,
                    ChunkVector.document_id == document_id,
                )
            )
            await session.commit()

    async def healthcheck(self) -> bool:
        try:
            async with self.session_factory() as session:
                await session.execute(select(1))
            return True
        except Exception:
            return False
