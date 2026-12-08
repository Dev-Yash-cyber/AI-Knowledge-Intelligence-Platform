"""Sparse BM25-style tokenization, hashed sparse vectors, and Reciprocal Rank Fusion."""

import hashlib
import math
import re
from collections import Counter

_WORD_RE = re.compile(r"[a-z0-9]{2,}")
SPARSE_VOCAB_BUCKETS = 65536


def tokenize_for_bm25(text: str) -> list[str]:
    """Lowercase alphanumeric tokenization for sparse retrieval."""
    return _WORD_RE.findall(text.lower())


def _hash_token(token: str) -> int:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=4).digest()
    return int.from_bytes(digest, "big") % SPARSE_VOCAB_BUCKETS


def text_to_sparse_vector(text: str) -> tuple[list[int], list[float], tuple[str, ...]]:
    """Build hashed sublinear-TF sparse vector suitable for Qdrant sparse indices."""
    tokens = tokenize_for_bm25(text)
    if not tokens:
        return [], [], ()

    counts = Counter(tokens)
    bucket_weights: dict[int, float] = {}
    for tok, tf in counts.items():
        idx = _hash_token(tok)
        weight = 1.0 + math.log(tf)
        bucket_weights[idx] = bucket_weights.get(idx, 0.0) + weight

    sorted_items = sorted(bucket_weights.items(), key=lambda x: x[0])
    indices = [k for k, _ in sorted_items]
    values = [float(v) for _, v in sorted_items]
    return indices, values, tuple(tokens)


def reciprocal_rank_fusion(
    ranked_lists: list[list[str]], *, k: int = 60, top_n: int = 30
) -> list[tuple[str, float]]:
    """Fuse multiple ordered ID lists via Reciprocal Rank Fusion (RRF)."""
    scores: dict[str, float] = {}
    for ranking in ranked_lists:
        for rank, item_id in enumerate(ranking, start=1):
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank)

    ordered = sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
    return ordered[:top_n]
