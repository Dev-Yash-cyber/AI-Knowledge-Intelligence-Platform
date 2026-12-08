# AI Knowledge Intelligence Platform

A production-ready, multi-workspace RAG document assistant built with **FastAPI**, **PostgreSQL**, **Qdrant** (with a **FAISS** local fallback), **LangChain** (OpenAI / Gemini), and **React + TypeScript + Tailwind CSS**.

Every factual claim is grounded in retrieved passages, verified server-side against PostgreSQL source chunks, and cited with document name, page number, and supporting quote. Document permissions are enforced **inside** the vector search query and re-verified in PostgreSQL before reranking or prompting.

---

## Quickstart (Under 10 Commands)

### Option A: Full Docker Stack (API + Worker + Frontend + Postgres + Qdrant + MinIO)

```bash
cp .env.example .env
# Add OPENAI_API_KEY or GEMINI_API_KEY in .env (or set LLM_PROVIDER=fake & EMBEDDER_PROVIDER=fake for offline demo)
docker compose up --build -d
docker compose ps
```

Open `http://localhost:8080` (Frontend) or `http://localhost:8000/docs` (Swagger UI).

### Option B: Local Development (Backend + Frontend)

```bash
# 1. Backend virtualenv & dependencies
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Configure local FAISS + SQLite/Postgres or run tests
pytest -q

# 3. Export OpenAPI contract
python scripts/export_openapi.py

# 4. Run API & worker (with Postgres/Qdrant or local FAISS)
uvicorn app.main:app --reload --port 8000
python -m app.worker.main

# 5. Frontend
cd ../frontend
npm install
npm run dev
```

---

## Documentation Index

- [Architecture, Sequence Flows & Trade-Offs](docs/ARCHITECTURE.md)
- [API Reference (`/api/v1`)](docs/API.md)
- [Security Model & Permission Threat Model](docs/SECURITY.md)
- [Testing & Evaluation Plan](docs/EVALUATION.md)
- [Docker & Render Deployment Guide](docs/DEPLOYMENT.md)
- [Extending File Extractors & AI Providers](docs/EXTENDING.md)
