"""Test doubles and security spy wrappers."""

from app.providers.vector.base import AccessScope, VectorRecord, VectorSearchHit, VectorStore


class SpyVectorStore:
    """Wraps a real VectorStore (FAISS or Qdrant) to record every AccessScope passed."""

    def __init__(self, inner: VectorStore) -> None:
        self.inner = inner
        self.recorded_scopes: list[AccessScope] = []
        self.search_calls: int = 0

    async def ensure_collection(self, dimension: int) -> None:
        await self.inner.ensure_collection(dimension)

    async def upsert_chunks(self, records: list[VectorRecord]) -> None:
        await self.inner.upsert_chunks(records)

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
        self.search_calls += 1
        self.recorded_scopes.append(scope)
        return await self.inner.search(
            scope=scope,
            query_vector=query_vector,
            query_sparse_indices=query_sparse_indices,
            query_sparse_values=query_sparse_values,
            query_tokens=query_tokens,
            top_k=top_k,
            hybrid=hybrid,
        )

    async def delete_document(self, *, workspace_id: str, document_id: str) -> None:
        await self.inner.delete_document(workspace_id=workspace_id, document_id=document_id)

    async def healthcheck(self) -> bool:
        return await self.inner.healthcheck()
