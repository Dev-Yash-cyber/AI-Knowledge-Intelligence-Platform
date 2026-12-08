# Testing & Evaluation Plan

## 1. Automated Test Pyramid

| Layer | Location | Scope |
|---|---|---|
| Backend Unit | `backend/tests/unit/` | Page-bounded chunking, PDF/DOCX/TXT extraction, scanned PDF rejection, citation/quote verification, sparse RRF, Argon2/JWT |
| Backend Integration | `backend/tests/integration/` | Full ASGI HTTP lifecycle: auth + refresh reuse, workspaces, upload -> worker -> page view -> delete, multi-doc RAG, admin analytics, optional live Postgres+Qdrant |
| Backend Security | `backend/tests/security/` | Cross-workspace isolation, restricted docs, forged `document_ids`, mid-conversation revocation, Qdrant filter injection, chat history redaction, prompt injection |
| Frontend Unit/Component | `frontend/src/__tests__/` | Auth login, DocumentLibrary upload/status/delete, ChatWorkspace citations & Not-Found state |
| End-to-End | `frontend/e2e/` | Playwright flow: register -> upload TXT -> wait for ready -> ask question -> inspect citation |

## 2. Evaluation Harness (`evals/`)

`evals/dataset.jsonl` contains 32 labeled cases across 4 sample documents (`company_handbook.txt`, `security_policy.txt`, `q3_architecture_spec.txt`, and `executive_restricted.txt`):
- Single-document factual questions with expected document and page numbers
- Multi-document synthesis questions
- Unanswerable questions verifying refusal accuracy
- Restricted-document probe questions verifying `permission_leakage == 0`

### Running Evaluations

```bash
# Run CI evaluation gate (exits non-zero on leakage > 0 or metric regressions)
python evals/ci_gate.py

# Run ablation comparison matrix (dense vs hybrid, reranker on/off, chunk sizes 300/500/800)
python evals/run_eval.py --matrix
```

### Metrics Measured
- **Precision@k** & **Recall@k** & **MRR** on retrieved `(document_name, page_number)` pairs
- **Citation Document Accuracy** & **Citation Page Accuracy**
- **Claim Faithfulness** (fraction of answerable questions yielding verified, DB-grounded claims)
- **Refusal Accuracy** (fraction of unanswerable/restricted questions returning `found=false`)
- **Permission Leakage** (count of restricted keywords reaching retrieval results, LLM prompt, or response — **must equal `0`**)
- **Human Calibration**: Periodically sample 10–15% of live/eval responses to compare human judgment of claim support against the automated `citation_verifier` and LLM-as-judge checks before tightening `RERANK_SCORE_THRESHOLD`.
