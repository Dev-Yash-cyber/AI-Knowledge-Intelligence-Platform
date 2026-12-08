"""Local FAISS fallback vector store enforcing inside-query IDSelector filtering + BM25."""

import asyncio
import hashlib
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from app.providers.vector.base import AccessScope, VectorRecord, VectorSearchHit
from app.providers.vector.bm25_sparse import reciprocal_rank_fusion


def _import_faiss_numpy() -> tuple[Any, Any]:
    import faiss
    import numpy as np

    return faiss, np


@dataclass(slots=True)
class _FaissChunkMeta:
    int_id: int
    chunk_id: str
    workspace_id: str
    document_id: str
    page_number: int
    chunk_index: int
    tokens: list[str]


def _chunk_id_to_int64(chunk_id: str) -> int:
    digest = hashlib.blake2b(chunk_id.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "big") & ((1 << 63) - 1)
    return val or 1


def _normalize_rows(arr: Any) -> Any:
    _, np = _import_faiss_numpy()
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.where(norms == 0.0, 1.0, norms)
    return arr / norms


class FAISSVectorStore:
    """Disk-backed FAISS IndexIDMap2 + scoped BM25 fallback for local development."""

    def __init__(self, index_dir: str) -> None:
        self.root = Path(index_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.index_path = self.root / "chunks.faiss"
        self.meta_path = self.root / "chunks_meta.json"
        self._lock = asyncio.Lock()
        self._dimension: int | None = None
        self._index: Any = None
        self._records: dict[int, _FaissChunkMeta] = {}
        self._loaded_mtime_ns: int = 0
        self._load_sync()

    def _load_sync(self) -> None:
        if self.index_path.exists() and self.meta_path.exists():
            faiss, _ = _import_faiss_numpy()
            loaded_index = faiss.read_index(str(self.index_path))
            self._index = loaded_index
            self._dimension = int(loaded_index.d)
            raw_meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
            self._records = {
                int(item["int_id"]): _FaissChunkMeta(**item) for item in raw_meta
            }
            self._loaded_mtime_ns = self.meta_path.stat().st_mtime_ns

    def _reload_if_stale_sync(self) -> None:
        if self.meta_path.exists() and self.index_path.exists():
            disk_mtime = self.meta_path.stat().st_mtime_ns
            if disk_mtime != self._loaded_mtime_ns:
                self._load_sync()

    def _persist_sync(self) -> None:
        faiss, _ = _import_faiss_numpy()
        if self._index is not None:
            faiss.write_index(self._index, str(self.index_path))
        serialized = [asdict(meta) for meta in self._records.values()]
        self.meta_path.write_text(json.dumps(serialized), encoding="utf-8")
        self._loaded_mtime_ns = self.meta_path.stat().st_mtime_ns

    async def ensure_collection(self, dimension: int) -> None:
        faiss, _ = _import_faiss_numpy()
        async with self._lock:
            if self._index is None or self._dimension != dimension:
                base = faiss.IndexFlatIP(dimension)
                self._index = faiss.IndexIDMap2(base)
                self._dimension = dimension
                self._records = {}
                await asyncio.to_thread(self._persist_sync)

    async def upsert_chunks(self, records: list[VectorRecord]) -> None:
        if not records:
            return
        faiss, np = _import_faiss_numpy()
        dim = len(records[0].dense_vector)
        async with self._lock:
            self._reload_if_stale_sync()
            if self._index is None or self._dimension != dim:
                base = faiss.IndexFlatIP(dim)
                self._index = faiss.IndexIDMap2(base)
                self._dimension = dim
                self._records = {}

            ids_to_add: list[int] = []
            vecs_to_add: list[list[float]] = []
            for rec in records:
                iid = _chunk_id_to_int64(rec.chunk_id)
                ids_to_add.append(iid)
                vecs_to_add.append(rec.dense_vector)
                self._records[iid] = _FaissChunkMeta(
                    int_id=iid,
                    chunk_id=rec.chunk_id,
                    workspace_id=rec.workspace_id,
                    document_id=rec.document_id,
                    page_number=rec.page_number,
                    chunk_index=rec.chunk_index,
                    tokens=list(rec.tokens),
                )

            id_arr = np.array(ids_to_add, dtype="int64")
            self._index.remove_ids(id_arr)
            vec_arr = _normalize_rows(np.array(vecs_to_add, dtype="float32"))
            self._index.add_with_ids(vec_arr, id_arr)
            await asyncio.to_thread(self._persist_sync)

    @staticmethod
    def _bm25_over_allowed(
        query_tokens: list[str],
        allowed_records: list[_FaissChunkMeta],
        *,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> list[int]:
        if not query_tokens or not allowed_records:
            return []
        n_docs = len(allowed_records)
        avg_dl = sum(len(r.tokens) for r in allowed_records) / max(n_docs, 1)
        q_terms = set(query_tokens)

        df: dict[str, int] = {t: 0 for t in q_terms}
        tfs: list[Counter[str]] = []
        for rec in allowed_records:
            counts = Counter(rec.tokens)
            tfs.append(counts)
            for term in q_terms:
                if counts.get(term, 0) > 0:
                    df[term] += 1

        scored: list[tuple[int, float]] = []
        for rec, tf_map in zip(allowed_records, tfs, strict=True):
            dl = len(rec.tokens) or 1
            score = 0.0
            for term in q_terms:
                freq = tf_map.get(term, 0)
                if freq == 0:
                    continue
                idf = math.log(1.0 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
                denom = freq + k1 * (1.0 - b + b * (dl / max(avg_dl, 1.0)))
                score += idf * (freq * (k1 + 1.0)) / denom
            if score > 0.0:
                scored.append((rec.int_id, score))

        scored.sort(key=lambda item: item[1], reverse=True)
        return [iid for iid, _ in scored]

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
        del query_sparse_indices, query_sparse_values
        if not scope.allowed_document_ids:
            return []

        allowed_docs = set(scope.allowed_document_ids)
        async with self._lock:
            self._reload_if_stale_sync()
            if self._index is None or self._index.ntotal == 0:
                return []

            allowed_metas = [
                meta
                for meta in self._records.values()
                if meta.workspace_id == scope.workspace_id and meta.document_id in allowed_docs
            ]
            if not allowed_metas:
                return []

            allowed_int_ids = [meta.int_id for meta in allowed_metas]
            faiss, np = _import_faiss_numpy()
            id_selector = faiss.IDSelectorBatch(np.array(allowed_int_ids, dtype="int64"))
            search_params = faiss.SearchParameters(sel=id_selector)

            q_arr = _normalize_rows(np.array([query_vector], dtype="float32"))
            candidate_k = min(max(top_k, 30), len(allowed_int_ids))
            scores, ids = self._index.search(q_arr, candidate_k, params=search_params)

            dense_ranked_ids: list[str] = []
            dense_scores: dict[str, float] = {}
            for raw_id, raw_score in zip(ids[0], scores[0], strict=True):
                iid = int(raw_id)
                if iid <= 0 or iid not in self._records:
                    continue
                meta = self._records[iid]
                dense_ranked_ids.append(meta.chunk_id)
                dense_scores[meta.chunk_id] = float(raw_score)

            if hybrid and query_tokens:
                bm25_int_ids = self._bm25_over_allowed(query_tokens, allowed_metas)[:candidate_k]
                sparse_ranked_ids = [self._records[iid].chunk_id for iid in bm25_int_ids]
                fused = reciprocal_rank_fusion([dense_ranked_ids, sparse_ranked_ids], top_n=top_k)
                meta_by_chunk = {m.chunk_id: m for m in allowed_metas}
                return [
                    VectorSearchHit(
                        chunk_id=cid,
                        document_id=meta_by_chunk[cid].document_id,
                        page_number=meta_by_chunk[cid].page_number,
                        chunk_index=meta_by_chunk[cid].chunk_index,
                        score=float(score),
                    )
                    for cid, score in fused
                    if cid in meta_by_chunk
                ]

            meta_by_chunk = {m.chunk_id: m for m in allowed_metas}
            return [
                VectorSearchHit(
                    chunk_id=cid,
                    document_id=meta_by_chunk[cid].document_id,
                    page_number=meta_by_chunk[cid].page_number,
                    chunk_index=meta_by_chunk[cid].chunk_index,
                    score=dense_scores[cid],
                )
                for cid in dense_ranked_ids[:top_k]
                if cid in meta_by_chunk
            ]

    async def delete_document(self, *, workspace_id: str, document_id: str) -> None:
        async with self._lock:
            self._reload_if_stale_sync()
            to_remove = [
                iid
                for iid, meta in self._records.items()
                if meta.workspace_id == workspace_id and meta.document_id == document_id
            ]
            if not to_remove:
                return
            if self._index is not None:
                _, np = _import_faiss_numpy()
                self._index.remove_ids(np.array(to_remove, dtype="int64"))
            for iid in to_remove:
                self._records.pop(iid, None)
            await asyncio.to_thread(self._persist_sync)

    async def healthcheck(self) -> bool:
        return self.root.exists() and self.root.is_dir()
