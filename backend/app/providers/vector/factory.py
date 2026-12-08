"""Vector store factory."""

from functools import lru_cache

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.providers.vector.base import VectorStore
from app.providers.vector.faiss_store import FAISSVectorStore
from app.providers.vector.postgres_store import PostgresVectorStore
from app.providers.vector.qdrant_store import QdrantVectorStore


@lru_cache(maxsize=1)
def get_vector_store() -> VectorStore:
    settings = get_settings()
    if settings.vector_store_backend == "postgres":
        return PostgresVectorStore(get_session_factory())
    if settings.vector_store_backend == "faiss":
        return FAISSVectorStore(settings.faiss_index_dir)
    return QdrantVectorStore(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key,
        collection_name=settings.qdrant_collection,
        timeout_seconds=settings.qdrant_timeout_seconds,
    )
