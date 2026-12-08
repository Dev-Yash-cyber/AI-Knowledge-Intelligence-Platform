"""Local Sentence Transformers embedder and deterministic offline fallback embedder."""

import asyncio
import hashlib
import math
import re
from typing import Any

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class SentenceTransformerEmbedder:
    """Lazy-loaded SentenceTransformers embedding provider."""

    def __init__(
        self,
        *,
        model: str = "all-MiniLM-L6-v2",
        dimension: int = 384,
        max_tokens: int = 512,
    ) -> None:
        self._model = model
        self._dimension = dimension
        self._max_tokens = max_tokens
        self._encoder: Any = None

    @property
    def model_name(self) -> str:
        return f"st:{self._model}"

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def max_tokens(self) -> int:
        return self._max_tokens

    def _get_encoder(self) -> Any:
        if self._encoder is None:
            from sentence_transformers import SentenceTransformer

            self._encoder = SentenceTransformer(self._model)
        return self._encoder

    def _encode_sync(self, texts: list[str]) -> list[list[float]]:
        encoder = self._get_encoder()
        arr = encoder.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        return [[float(x) for x in row] for row in arr]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return await asyncio.to_thread(self._encode_sync, texts)

    async def embed_query(self, text: str) -> list[float]:
        vectors = await self.embed_documents([text])
        return vectors[0]


class DeterministicEmbedder:
    """Deterministic feature-hashed unit-norm embedder for tests and offline evaluation."""

    def __init__(self, *, dimension: int = 384, max_tokens: int = 512) -> None:
        self._dimension = dimension
        self._max_tokens = max_tokens

    @property
    def model_name(self) -> str:
        return "fake:deterministic-v1"

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def max_tokens(self) -> int:
        return self._max_tokens

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self._dimension
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            vec[0] = 1.0
            return vec

        features = list(tokens) + [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
        for feat in features:
            digest = hashlib.sha256(feat.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self._dimension
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            weight = 1.5 if "_" in feat else 1.0
            vec[idx] += sign * weight

        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)
