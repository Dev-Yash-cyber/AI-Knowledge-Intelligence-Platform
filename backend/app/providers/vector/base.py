"""Vector store interfaces, AccessScope security contract, and RRF fusion."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class AccessScope:
    """Mandatory server-computed permission boundary for every vector search."""

    user_id: str
    workspace_id: str
    allowed_document_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class VectorRecord:
    """Chunk payload stored in the vector index (metadata IDs only, never raw secrets)."""

    point_id: str
    chunk_id: str
    workspace_id: str
    document_id: str
    page_number: int
    chunk_index: int
    embedding_model: str
    dense_vector: list[float]
    sparse_indices: list[int]
    sparse_values: list[float]
    tokens: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class VectorSearchHit:
    """Scored candidate returned by vector retrieval."""

    chunk_id: str
    document_id: str
    page_number: int
    chunk_index: int
    score: float


class VectorStore(Protocol):
    """Protocol requiring AccessScope on every search call."""

    async def ensure_collection(self, dimension: int) -> None:
        """Create collection or index if absent."""
        ...

    async def upsert_chunks(self, records: list[VectorRecord]) -> None:
        """Upsert dense and sparse chunk vectors."""
        ...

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
        """Execute permission-filtered dense or hybrid search."""
        ...

    async def delete_document(self, *, workspace_id: str, document_id: str) -> None:
        """Delete all vectors belonging to a document."""
        ...

    async def healthcheck(self) -> bool:
        """Check vector store availability."""
        ...
