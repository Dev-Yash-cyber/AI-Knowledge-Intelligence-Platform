"""Reranker interface and implementations (Cross-Encoder, Lexical, No-Op)."""

import asyncio
import math
import re
from dataclasses import dataclass
from typing import Any, Protocol

_WORD_RE = re.compile(r"[a-z0-9]{2,}")


@dataclass(frozen=True, slots=True)
class RerankCandidate:
    chunk_id: str
    document_id: str
    document_name: str
    page_number: int
    chunk_index: int
    content: str
    retrieval_score: float


@dataclass(frozen=True, slots=True)
class RerankedResult:
    candidate: RerankCandidate
    rerank_score: float


class Reranker(Protocol):
    """Protocol for backend reranking after PostgreSQL authorization re-check."""

    async def rerank(
        self, query: str, candidates: list[RerankCandidate], top_n: int
    ) -> list[RerankedResult]:
        ...


class CrossEncoderReranker:
    """SentenceTransformers CrossEncoder reranker running in worker thread pool."""

    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2") -> None:
        self.model_name = model_name
        self._model: Any = None

    def _get_model(self) -> Any:
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name)
        return self._model

    def _predict_sync(self, query: str, contents: list[str]) -> list[float]:
        model = self._get_model()
        pairs = [(query, text) for text in contents]
        raw_scores = model.predict(pairs)
        return [1.0 / (1.0 + math.exp(-float(s))) for s in raw_scores]

    async def rerank(
        self, query: str, candidates: list[RerankCandidate], top_n: int
    ) -> list[RerankedResult]:
        if not candidates:
            return []
        scores = await asyncio.to_thread(
            self._predict_sync, query, [c.content for c in candidates]
        )
        paired = [
            RerankedResult(candidate=cand, rerank_score=score)
            for cand, score in zip(candidates, scores, strict=True)
        ]
        paired.sort(key=lambda item: item.rerank_score, reverse=True)
        return paired[:top_n]


class LexicalOverlapReranker:
    """Fast deterministic unigram+bigram + retrieval-prior reranker with zero heavy ML deps."""

    async def rerank(
        self, query: str, candidates: list[RerankCandidate], top_n: int
    ) -> list[RerankedResult]:
        if not candidates:
            return []

        q_tokens = _WORD_RE.findall(query.lower())
        if not q_tokens:
            return [
                RerankedResult(candidate=c, rerank_score=c.retrieval_score)
                for c in candidates[:top_n]
            ]

        q_set = set(q_tokens)
        q_bigrams = {f"{q_tokens[i]}_{q_tokens[i + 1]}" for i in range(len(q_tokens) - 1)}

        max_ret = max((c.retrieval_score for c in candidates), default=1.0) or 1.0
        results: list[RerankedResult] = []
        for cand in candidates:
            d_tokens = _WORD_RE.findall(cand.content.lower())
            d_set = set(d_tokens)
            d_bigrams = {f"{d_tokens[i]}_{d_tokens[i + 1]}" for i in range(len(d_tokens) - 1)}

            unigram_cov = len(q_set & d_set) / len(q_set)
            bigram_cov = (len(q_bigrams & d_bigrams) / len(q_bigrams)) if q_bigrams else unigram_cov
            ret_norm = cand.retrieval_score / max_ret
            if unigram_cov == 0.0:
                score = round(0.05 * ret_norm, 6)
            else:
                score = round(0.65 * unigram_cov + 0.25 * bigram_cov + 0.10 * ret_norm, 6)
            results.append(RerankedResult(candidate=cand, rerank_score=score))

        results.sort(key=lambda item: item.rerank_score, reverse=True)
        return results[:top_n]


class NoOpReranker:
    """Preserves retriever ranking."""

    async def rerank(
        self, query: str, candidates: list[RerankCandidate], top_n: int
    ) -> list[RerankedResult]:
        del query
        return [
            RerankedResult(candidate=c, rerank_score=c.retrieval_score)
            for c in candidates[:top_n]
        ]
