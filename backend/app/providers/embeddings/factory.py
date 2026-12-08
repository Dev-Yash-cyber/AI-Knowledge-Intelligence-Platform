"""Factory for selecting the configured embedding provider."""

from functools import lru_cache

from app.core.config import get_settings
from app.core.errors import ValidationAppError
from app.providers.embeddings.base import Embedder
from app.providers.embeddings.openai_embedder import OpenAIEmbedder
from app.providers.embeddings.sentence_transformer_embedder import (
    DeterministicEmbedder,
    SentenceTransformerEmbedder,
)


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    """Return configured Embedder instance."""
    settings = get_settings()
    if settings.embedder_provider == "openai":
        if not settings.openai_api_key:
            raise ValidationAppError("OPENAI_API_KEY is required when EMBEDDER_PROVIDER=openai.")
        return OpenAIEmbedder(
            api_key=settings.openai_api_key,
            model=settings.openai_embedding_model,
            dimension=settings.embedding_dimension,
            max_tokens=settings.embedding_max_tokens,
            timeout_seconds=settings.embedding_timeout_seconds,
        )
    if settings.embedder_provider == "sentence_transformers":
        return SentenceTransformerEmbedder(
            model=settings.sentence_transformer_model,
            dimension=settings.embedding_dimension,
            max_tokens=settings.embedding_max_tokens,
        )
    return DeterministicEmbedder(
        dimension=settings.embedding_dimension,
        max_tokens=settings.embedding_max_tokens,
    )
