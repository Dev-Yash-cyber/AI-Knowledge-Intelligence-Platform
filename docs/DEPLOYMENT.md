# Deployment & Operations Guide

## 1. Docker Compose (Local Production Simulation)

1. Copy `.env.example` to `.env` and populate `OPENAI_API_KEY` or `GEMINI_API_KEY` and a 64-byte `JWT_SECRET_KEY`.
2. Start all services (`postgres`, `qdrant`, `minio`, `api`, `worker`, `frontend`):
   ```bash
   docker compose up --build -d
   ```
3. Verify health and readiness:
   - `GET http://localhost:8000/api/v1/health`
   - `GET http://localhost:8000/api/v1/ready`

## 2. Render Blueprint (`render.yaml`)

`render.yaml` provisions:
- `knowledge-postgres` (PostgreSQL 16 managed database)
- `knowledge-qdrant` (Private service with 10 GB persistent disk at `/qdrant/storage`)
- `knowledge-api` (Docker web service running `alembic upgrade head && uvicorn ...`)
- `knowledge-worker` (Docker background worker running `python -m app.worker.main`)
- `knowledge-frontend` (Static site built from `frontend/dist` with SPA fallback rewrite)

**Object Storage on Render**: Configure `STORAGE_BACKEND=s3` with AWS S3, Cloudflare R2, or Backblaze B2 credentials (`S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`) so both `knowledge-api` and `knowledge-worker` read/write the same uploaded files across isolated containers.

## 3. Memory & Plan Sizing

- **Hosted embeddings (`openai`) + `LexicalOverlapReranker`**: ~250–350 MB RAM per container; fits easily on Render `standard` (2 GB RAM) or `starter` (512 MB RAM).
- **Local `sentence_transformers` (`all-MiniLM-L6-v2`) + `CrossEncoderReranker`**: PyTorch + transformer weights add ~700–1200 MB RAM per process (API + Worker each load them unless API disables local embedder). Allocate at least **2 GB RAM** (`standard` plan) per service if running local ML models.

## 4. Troubleshooting

- **Scanned PDF fails**: Expected when PDF has no embedded text layer (`"Scanned PDFs without embedded text are not supported (OCR is disabled in v1)"`). Run OCR externally before upload.
- **DOCX pagination differs from Word**: LibreOffice headless rendering approximates Word page breaks; slight page number shifts (+/- 1 page) can occur for complex layouts.
- **Changing embedding model**: `documents.embedding_model` and `chunks.embedding_model` track the active model. Changing `EMBEDDER_PROVIDER` or model name requires re-indexing existing documents into a new Qdrant collection matching the new vector dimension.
