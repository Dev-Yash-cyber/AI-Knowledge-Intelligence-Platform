"""Qdrant vector store with mandatory retrieval-time permission filtering and hybrid RRF."""

from typing import Any

from qdrant_client import AsyncQdrantClient, models

from app.core.errors import ExternalServiceError
from app.providers.vector.base import AccessScope, VectorRecord, VectorSearchHit


class QdrantVectorStore:
    """Qdrant hybrid dense+sparse vector store enforcing AccessScope inside every query."""

    def __init__(
        self,
        *,
        url: str,
        api_key: str | None,
        collection_name: str,
        timeout_seconds: float = 15.0,
    ) -> None:
        self.collection_name = collection_name
        self.client = AsyncQdrantClient(
            url=url,
            api_key=api_key or None,
            timeout=int(timeout_seconds),
        )

    @staticmethod
    def build_scope_filter(scope: AccessScope) -> models.Filter:
        """Build Qdrant Filter restricting search to workspace and allowed_document_ids."""
        return models.Filter(
            must=[
                models.FieldCondition(
                    key="workspace_id",
                    match=models.MatchValue(value=scope.workspace_id),
                ),
                models.FieldCondition(
                    key="document_id",
                    match=models.MatchAny(any=list(scope.allowed_document_ids)),
                ),
            ]
        )

    async def ensure_collection(self, dimension: int) -> None:
        try:
            exists = await self.client.collection_exists(self.collection_name)
            if not exists:
                await self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config={
                        "dense": models.VectorParams(
                            size=dimension, distance=models.Distance.COSINE
                        )
                    },
                    sparse_vectors_config={"sparse": models.SparseVectorParams()},
                )
                await self.client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name="workspace_id",
                    field_schema=models.PayloadSchemaType.KEYWORD,
                )
                await self.client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name="document_id",
                    field_schema=models.PayloadSchemaType.KEYWORD,
                )
        except Exception as exc:
            raise ExternalServiceError("Failed to initialize Qdrant collection.") from exc

    async def upsert_chunks(self, records: list[VectorRecord]) -> None:
        if not records:
            return
        points = [
            models.PointStruct(
                id=rec.point_id,
                vector={
                    "dense": rec.dense_vector,
                    "sparse": models.SparseVector(
                        indices=rec.sparse_indices,
                        values=rec.sparse_values,
                    ),
                },
                payload={
                    "chunk_id": rec.chunk_id,
                    "workspace_id": rec.workspace_id,
                    "document_id": rec.document_id,
                    "page_number": rec.page_number,
                    "chunk_index": rec.chunk_index,
                    "embedding_model": rec.embedding_model,
                },
            )
            for rec in records
        ]
        try:
            await self.client.upsert(collection_name=self.collection_name, points=points)
        except Exception as exc:
            raise ExternalServiceError("Failed to upsert chunk vectors into Qdrant.") from exc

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
        del query_tokens
        if not scope.allowed_document_ids:
            return []

        perm_filter = self.build_scope_filter(scope)
        candidate_limit = max(top_k, 30)

        try:
            if hybrid and query_sparse_indices:
                response = await self.client.query_points(
                    collection_name=self.collection_name,
                    prefetch=[
                        models.Prefetch(
                            query=query_vector,
                            using="dense",
                            filter=perm_filter,
                            limit=candidate_limit,
                        ),
                        models.Prefetch(
                            query=models.SparseVector(
                                indices=query_sparse_indices,
                                values=query_sparse_values,
                            ),
                            using="sparse",
                            filter=perm_filter,
                            limit=candidate_limit,
                        ),
                    ],
                    query=models.FusionQuery(fusion=models.Fusion.RRF),
                    query_filter=perm_filter,
                    limit=top_k,
                    with_payload=True,
                )
            else:
                response = await self.client.query_points(
                    collection_name=self.collection_name,
                    query=query_vector,
                    using="dense",
                    query_filter=perm_filter,
                    limit=top_k,
                    with_payload=True,
                )
        except Exception as exc:
            raise ExternalServiceError("Qdrant vector search failed.") from exc

        hits: list[VectorSearchHit] = []
        for point in response.points:
            payload: dict[str, Any] = point.payload or {}
            doc_id = str(payload.get("document_id", ""))
            ws_id = str(payload.get("workspace_id", ""))
            if ws_id != scope.workspace_id or doc_id not in scope.allowed_document_ids:
                continue
            hits.append(
                VectorSearchHit(
                    chunk_id=str(payload["chunk_id"]),
                    document_id=doc_id,
                    page_number=int(payload["page_number"]),
                    chunk_index=int(payload["chunk_index"]),
                    score=float(point.score or 0.0),
                )
            )
        return hits

    async def delete_document(self, *, workspace_id: str, document_id: str) -> None:
        try:
            exists = await self.client.collection_exists(self.collection_name)
            if not exists:
                return
            await self.client.delete(
                collection_name=self.collection_name,
                points_selector=models.FilterSelector(
                    filter=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="workspace_id",
                                match=models.MatchValue(value=workspace_id),
                            ),
                            models.FieldCondition(
                                key="document_id",
                                match=models.MatchValue(value=document_id),
                            ),
                        ]
                    )
                ),
            )
        except Exception as exc:
            raise ExternalServiceError("Failed to delete document vectors from Qdrant.") from exc

    async def healthcheck(self) -> bool:
        try:
            await self.client.get_collections()
            return True
        except Exception:
            return False
