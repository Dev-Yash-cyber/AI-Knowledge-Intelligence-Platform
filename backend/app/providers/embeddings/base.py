"""Swappable embedding provider interface."""

from typing import Protocol


class Embedder(Protocol):
    """Protocol implemented by all embedding providers."""

    @property
    def model_name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    @property
    def max_tokens(self) -> int: ...

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Generate L2-normalized embedding vectors for document chunks."""
        ...

    async def embed_query(self, text: str) -> list[float]:
        """Generate L2-normalized embedding vector for a search query."""
        ...
