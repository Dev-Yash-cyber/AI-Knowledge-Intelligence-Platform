# AI Knowledge Intelligence Platform — Specification

Status: FINALIZED

## 1. Objective
Build a production-ready RAG-based document assistant where users upload PDF, DOCX, and TXT files into workspaces, ask natural-language questions across selected documents, and receive grounded answers citing the source document and page for every claim.

## 2. Hard Constraints & Invariants
1. **Permission Enforcement at Retrieval Time**:
   - `AccessScope(user_id, workspace_id, allowed_document_ids)` computed server-side from PostgreSQL on every request.
   - Retrieval filters (`workspace_id`, `document_id IN allowed_document_ids`) enforced inside Qdrant (dense + sparse prefetch) and inside FAISS (`IDSelectorBatch` + filtered BM25).
   - Empty `allowed_document_ids` short-circuits to `"not found in documents"` without calling Qdrant/FAISS or the LLM.
   - Chunk text re-fetched from PostgreSQL with permission predicate re-applied before reranking or prompting.
   - Unauthorized resources return HTTP `404`.
   - Conversation history leakage prevented by excluding/redacting prior turns citing documents the user can no longer access.
   - Document text is wrapped as untrusted data (`<untrusted_document_chunk>`) and never logged.
2. **Citation Accuracy**:
   - LLM produces structured JSON `{found: bool, claims: [{text, chunk_label, quote}]}`.
   - Document filename and page number come exclusively from PostgreSQL via `chunk_label`.
   - Server verifies each `quote` exists in the referenced chunk and supports the claim; unverified claims are dropped. If none remain, return explicit `"Not found in documents."` refusal.

## 3. Stack
- Backend: Python 3.12+, FastAPI, SQLAlchemy 2 async, Alembic, Pydantic v2, Argon2 (`argon2-cffi`), PyJWT, LangChain (`langchain-openai`, `langchain-google-genai`).
- Relational DB: PostgreSQL 16 (with `FOR UPDATE SKIP LOCKED` job queue).
- Vector DB: Qdrant (hybrid dense + sparse BM25 with RRF); FAISS (`faiss-cpu` with `IDSelectorBatch`) as local dev fallback.
- Storage: S3-compatible (MinIO / S3) with local filesystem storage adapter fallback.
- Frontend: React 19, TypeScript (strict), Tailwind CSS, Vite, Vitest, React Testing Library, Playwright.
- Deployment: Multi-stage non-root Dockerfiles, `docker-compose.yml`, `render.yaml`, GitHub Actions CI.
