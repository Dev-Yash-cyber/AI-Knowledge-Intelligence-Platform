"""Reranker factory."""

from functools import lru_cache

from app.core.config import get_settings
from app.providers.reranker.base import (
    CrossEncoderReranker,
    LexicalOverlapReranker,
    NoOpReranker,
    Reranker,
)


@lru_cache(maxsize=1)
def get_reranker() -> Reranker:
    settings = get_settings()
    if settings.reranker_provider == "cross_encoder":
        return CrossEncoderReranker(model_name=settings.cross_encoder_model)
    if settings.reranker_provider == "lexical":
        return LexicalOverlapReranker()
    return NoOpReranker()
