# Architecture, Request Flows & Design Trade-Offs

## 1. System Architecture

```mermaid
flowchart LR
    U[React + Tailwind SPA] -->|/api/v1 REST & SSE| API[FastAPI Backend]
    API -->|Auth, Metadata, Chunks, Jobs| PG[(PostgreSQL 16)]
    API -->|Raw Upload Bytes| S3[(S3 / MinIO / Local)]
    W[Ingestion Worker\nFOR UPDATE SKIP LOCKED] -->|Claims Jobs & Writes Chunks| PG
    W -->|Reads Uploaded Files| S3
    W -->|Dense + Sparse Upsert| VEC[(Qdrant / FAISS Fallback)]
    API -->|Permission-Filtered Hybrid RRF| VEC
    API -->|Rerank + Grounded Output| LLM[LangChain LLM\nOpenAI / Gemini]
```

## 2. Document Upload & Ingestion Flow

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI API
    participant S3 as Object Storage
    participant PG as PostgreSQL
    participant Worker as Ingestion Worker
    participant Emb as Embedder
    participant Vec as Qdrant / FAISS

    User->>API: POST /workspaces/{ws}/documents (file, visibility)
    API->>PG: Verify workspace membership (404 if non-member)
    API->>API: Validate ext, size <= 25MB, magic bytes
    API->>S3: put_bytes(storage_key, raw_bytes)
    API->>PG: Insert Document(queued) + IngestionJob + UsageEvent
    API-->>User: 202 Accepted (status=queued)

    Worker->>PG: SELECT ... FOR UPDATE SKIP LOCKED (status=queued)
    Worker->>S3: get_bytes(storage_key)
    Worker->>Worker: Extract per-page text (PDF/DOCX/TXT)
    Worker->>Worker: Chunk per page (~500 tok, 80 overlap)
    Worker->>Emb: embed_documents(chunk_texts)
    Worker->>Vec: upsert_chunks(dense + BM25 sparse + metadata IDs)
    Worker->>PG: Replace Chunks + mark Document & Job ready
```

## 3. Question Answering (RAG) Flow

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI API
    participant PG as PostgreSQL
    participant Vec as Qdrant / FAISS
    participant Rerank as Backend Reranker
    participant LLM as LangChain LLM

    User->>API: POST /conversations/{id}/messages
    API->>PG: Compute AccessScope = permitted_ready ∩ selected
    alt Allowed documents empty
        API-->>User: "Not found in documents." (0 vector/LLM calls)
    end
    API->>PG: Load history, redact turns citing revoked docs
    opt Prior authorized turns exist
        API->>LLM: Rewrite follow-up into standalone query
    end
    API->>Vec: Hybrid Search (dense + sparse RRF) WITH AccessScope filter
    Vec-->>API: Top 30 candidate chunk_ids
    API->>PG: Re-load chunks WITH permission predicate re-applied
    API->>Rerank: Score authorized chunks, keep top 6 >= threshold
    API->>LLM: Generate structured {found, claims[{text, chunk_label, quote}]}
    API->>API: Server verifies chunk_label, verbatim quote, and claim support
    API->>PG: Persist Message, verified MessageCitations, UsageEvent
    API-->>User: Verified answer + clickable citations (or Not Found)
```

## 4. Chunking Strategy Justification

- **Target ~500 tokens with 80-token overlap**, strictly clamped to `embedder.max_tokens - 16`.
- **Never crosses page boundaries:** Every chunk maps to an unambiguous single `page_number` (and `line_start`/`line_end` for TXT), making page-level citations deterministic without heuristic multi-page span resolution.
- **Paragraph → Sentence splitting:** Preserves semantic coherence within clauses/policies compared to fixed-character windows while keeping passages focused enough for high precision@k.
- **500 vs 300 vs 800 tokens:** 300 tokens fragments multi-sentence policy conditions and increases index volume; 800 tokens dilutes cosine similarity across multiple subtopics and exceeds 512-token local models (`all-MiniLM-L6-v2`). 500 tokens (or 496 max when `max_tokens=512`) balances recall and precision.

## 5. Key Design Trade-Offs

| Decision | Trade-Off & Rationale |
|---|---|
| **Chunk size (500 / 80 overlap)** | Smaller chunks (300) boost pinpoint precision but split cross-sentence context; larger chunks (800) hurt dense retrieval signal-to-noise and exceed 512-token local embedding models. |
| **Qdrant vs FAISS** | **Qdrant** natively supports payload-filtered hybrid dense+sparse RRF queries, horizontal persistence, and concurrent writes across API & worker processes. **FAISS** (`IndexIDMap2` + `IDSelectorBatch` + local BM25) eliminates external infra for local dev/CI tests, at the cost of single-process file locking and manual metadata persistence. |
| **Reranker placement & latency** | Reranking runs in the backend *after* PostgreSQL permission re-verification on ~30 candidates (keeping top 6). Running it inside a vector proxy would require trusting unverified text; running it on 100+ chunks adds unacceptable CPU/GPU latency (+300–1200ms). `LexicalOverlapReranker` keeps latency <10ms on CPU, while `CrossEncoderReranker` improves semantic precision when GPU/RAM allows. |
| **Hosted vs local embeddings** | Hosted (`text-embedding-3-small`) needs zero local RAM and scales effortlessly, but adds network latency and per-token cost. Local (`all-MiniLM-L6-v2`) keeps data in-house with zero API fees, but requires ~400–800 MB RAM per process. Swappable `Embedder` protocol supports both. |
| **Verification cost vs citation accuracy** | Server-side quote + lexical support verification adds ~1–2ms CPU overhead and drops unverified LLM claims (never streaming raw unverified tokens). This eliminates fabricated citations and enforces strict faithfulness at the cost of slightly higher refusal rates on heavily paraphrased claims. |
