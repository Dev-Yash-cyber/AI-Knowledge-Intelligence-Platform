# Security Model & Permission Threat Model

## Core Security Invariants

1. **Server-Side `AccessScope` Computation**: Every retrieval and RAG request calls `AccessService.build_access_scope()`, which computes `allowed_document_ids = (permitted ready docs in workspace for user) ∩ (selected_document_ids)` directly inside PostgreSQL. Client-supplied document IDs are never trusted.
2. **Inside-Query Filtering (No Post-Filtering)**:
   - **Qdrant**: `models.Filter(must=[workspace_id == scope.workspace_id, document_id IN scope.allowed_document_ids])` is injected into every `Prefetch` (dense & sparse BM25) AND the top-level `query_filter`.
   - **FAISS Fallback**: `faiss.SearchParameters(sel=faiss.IDSelectorBatch(allowed_int_ids))` restricts C++ vector distance evaluation to authorized IDs only; sparse BM25 scores only `allowed_int_ids`.
   - **Empty Scope Short-Circuit**: If `allowed_document_ids` is empty, `RetrievalService.retrieve()` immediately returns `[]` without invoking the embedder, vector store, or LLM.
3. **Defense-in-Depth PostgreSQL Re-Check**: Vector points store only IDs (`chunk_id`, `workspace_id`, `document_id`, `page_number`, `chunk_index`). Chunk text is fetched from PostgreSQL with `document_access_predicate(user_id)` re-applied, preventing TOCTOU leaks if a document was restricted or deleted mid-flight.
4. **404 Existence Hiding**: Unauthorized workspaces, documents, and conversations return `404 Not Found` (never `403`).
5. **History Leakage Mitigation**: When reading conversation messages or constructing follow-up rewrite history, any historical assistant turn whose citations reference a deleted or revoked document is redacted (`redacted: true`) and excluded from query rewriting and LLM context.
6. **Prompt Injection Sandboxing**: Retrieved chunks are wrapped in `<untrusted_document_chunk label="C1">...</untrusted_document_chunk>` with strict system instructions to treat chunk text strictly as data.
7. **Zero Sensitive Logging**: `JsonFormatter` redacts passwords, tokens, API keys, prompts, quotes, and document/chunk text.
8. **Rotating Refresh Tokens**: Passwords use Argon2id; refresh tokens are stored as SHA-256 hashes and rotated on every `/auth/refresh`. Reuse of a revoked refresh token invalidates the entire token family.
