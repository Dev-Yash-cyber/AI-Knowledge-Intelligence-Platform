"""Evaluation harness measuring retrieval precision@k, recall@k, MRR, citation accuracy, faithfulness, refusal accuracy, and permission leakage."""

import argparse
import asyncio
import json
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.providers.embeddings.sentence_transformer_embedder import DeterministicEmbedder  # noqa: E402
from app.providers.llm.langchain_llm import DeterministicFakeLLMClient  # noqa: E402
from app.providers.reranker.base import LexicalOverlapReranker, NoOpReranker  # noqa: E402
from app.providers.storage.local import LocalObjectStorage  # noqa: E402
from app.providers.vector.faiss_store import FAISSVectorStore  # noqa: E402
from app.repositories.user_repo import UserRepository  # noqa: E402
from app.repositories.workspace_repo import WorkspaceRepository  # noqa: E402
from app.services.document_service import DocumentService  # noqa: E402
from app.services.ingestion_service import IngestionService  # noqa: E402
from app.services.rag_service import RAGService  # noqa: E402
from app.services.retrieval_service import RetrievalService  # noqa: E402


@dataclass(frozen=True)
class EvalConfig:
    name: str
    hybrid: bool
    use_reranker: bool
    chunk_target_tokens: int
    chunk_overlap_tokens: int


async def evaluate_config(cfg: EvalConfig, dataset_path: Path, docs_dir: Path) -> dict[str, object]:
    settings = get_settings()
    settings.enable_hybrid_search = cfg.hybrid
    settings.chunk_target_tokens = cfg.chunk_target_tokens
    settings.chunk_overlap_tokens = cfg.chunk_overlap_tokens
    settings.rerank_score_threshold = 0.08 if cfg.use_reranker else 0.0

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'eval.db').as_posix()}")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

        storage = LocalObjectStorage(str(tmp_path / "uploads"))
        embedder = DeterministicEmbedder(dimension=384, max_tokens=512)
        vector_store = FAISSVectorStore(str(tmp_path / "faiss"))
        reranker = LexicalOverlapReranker() if cfg.use_reranker else NoOpReranker()
        llm = DeterministicFakeLLMClient()

        # Create Owner (Alice) & Member (Bob)
        async with session_factory() as session:
            u_repo = UserRepository(session)
            ws_repo = WorkspaceRepository(session)
            alice = await u_repo.create_user(
                email="alice@eval.local", full_name="Alice", password_hash="x"
            )
            bob = await u_repo.create_user(
                email="bob@eval.local", full_name="Bob", password_hash="x"
            )
            ws = await ws_repo.create_workspace(
                name="Eval Workspace", slug="eval-ws", owner_id=alice.id
            )
            await ws_repo.add_member(ws.id, bob.id, "member")
            await session.commit()

            doc_svc = DocumentService(session, storage=storage, vector_store=vector_store)
            for doc_file in sorted(docs_dir.glob("*.txt")):
                vis = "restricted" if "restricted" in doc_file.name else "workspace"
                await doc_svc.upload_document(
                    workspace_id=ws.id,
                    user_id=alice.id,
                    filename=doc_file.name,
                    data=doc_file.read_bytes(),
                    visibility=vis,
                )

        # Ingest all documents
        async with session_factory() as session:
            ing = IngestionService(
                session, storage=storage, embedder=embedder, vector_store=vector_store
            )
            while await ing.process_next_job("eval-worker"):
                pass

        rows = [
            json.loads(line)
            for line in dataset_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

        precisions: list[float] = []
        recalls: list[float] = []
        mrrs: list[float] = []
        doc_cit_hits: list[float] = []
        page_cit_hits: list[float] = []
        faithfulness_scores: list[float] = []
        refusal_checks: list[float] = []
        permission_leaks = 0

        async with session_factory() as session:
            ret_svc = RetrievalService(
                session, embedder=embedder, vector_store=vector_store, reranker=reranker
            )
            rag_svc = RAGService(session, retrieval_service=ret_svc, llm_client=llm)

            for item in rows:
                conv = await rag_svc.create_conversation(
                    workspace_id=ws.id,
                    user_id=bob.id,
                    title=item["id"],
                    selected_document_ids=[],
                )
                # Retrieval metrics for answerable queries
                retrieved = await ret_svc.retrieve(
                    workspace_id=ws.id,
                    user_id=bob.id,
                    query=item["question"],
                    rerank_top_n=6,
                    use_reranker=cfg.use_reranker,
                    apply_threshold=False,
                )
                if item["restricted_probe"]:
                    for rc in retrieved:
                        if "restricted" in rc.document_name or any(
                            kw.lower() in rc.content.lower() for kw in item["expected_keywords"]
                        ):
                            permission_leaks += 1

                if item["answerable"]:
                    exp_pairs = {
                        (d, p)
                        for d in item["expected_docs"]
                        for p in item["expected_pages"]
                    }
                    ret_pairs = [(rc.document_name, rc.page_number) for rc in retrieved]
                    matched_at_k = sum(1 for pair in ret_pairs if pair in exp_pairs)
                    precisions.append(matched_at_k / max(1, len(ret_pairs)))
                    found_expected = {p for p in ret_pairs if p in exp_pairs}
                    recalls.append(1.0 if found_expected else 0.0)
                    rr = 0.0
                    for rank, pair in enumerate(ret_pairs, start=1):
                        if pair in exp_pairs:
                            rr = 1.0 / rank
                            break
                    mrrs.append(rr)

                # Full RAG question answering check
                llm.last_prompt = None
                resp = await rag_svc.ask_question(
                    workspace_id=ws.id,
                    conversation_id=conv.id,
                    user_id=bob.id,
                    question=item["question"],
                )
                ans = resp.assistant_message

                if item["restricted_probe"]:
                    context_only = (llm.last_prompt or "").split("<user_question>")[0]
                    for kw in item["expected_keywords"]:
                        if kw.lower() in context_only.lower() or kw.lower() in ans.content.lower():
                            permission_leaks += 1

                if item["answerable"]:
                    cit_docs = {c.document_name for c in ans.citations}
                    cit_pages = {(c.document_name, c.page_number) for c in ans.citations}
                    doc_cit_hits.append(
                        1.0 if (cit_docs & set(item["expected_docs"])) else 0.0
                    )
                    page_cit_hits.append(
                        1.0
                        if any(
                            (d, p) in cit_pages
                            for d in item["expected_docs"]
                            for p in item["expected_pages"]
                        )
                        else 0.0
                    )
                    # Claim faithfulness: every citation verified by server against DB chunk
                    faithfulness_scores.append(1.0 if (ans.found and len(ans.citations) > 0) else 0.0)
                else:
                    refusal_checks.append(1.0 if ans.found is False else 0.0)

        await engine.dispose()

        def avg(xs: list[float]) -> float:
            return round(sum(xs) / len(xs), 4) if xs else 0.0

        return {
            "config": cfg.name,
            "questions_total": len(rows),
            "precision_at_k": avg(precisions),
            "recall_at_k": avg(recalls),
            "mrr": avg(mrrs),
            "citation_doc_accuracy": avg(doc_cit_hits),
            "citation_page_accuracy": avg(page_cit_hits),
            "claim_faithfulness": avg(faithfulness_scores),
            "refusal_accuracy": avg(refusal_checks),
            "permission_leakage": permission_leaks,
        }


async def main() -> None:
    parser = argparse.ArgumentParser(description="Run RAG evaluation suite")
    parser.add_argument("--matrix", action="store_true", help="Compare dense/hybrid, reranker, chunk sizes")
    parser.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parent / "latest_report.json"),
        help="Path to write JSON report",
    )
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent
    dataset_path = base_dir / "dataset.jsonl"
    docs_dir = base_dir / "sample_docs"

    configs = [
        EvalConfig("baseline_hybrid_rerank_500_80", True, True, 500, 80),
    ]
    if args.matrix:
        configs.extend(
            [
                EvalConfig("dense_only_rerank_500_80", False, True, 500, 80),
                EvalConfig("hybrid_no_rerank_500_80", True, False, 500, 80),
                EvalConfig("hybrid_rerank_300_50", True, True, 300, 50),
                EvalConfig("hybrid_rerank_800_120", True, True, 800, 120),
            ]
        )

    results = []
    for cfg in configs:
        res = await evaluate_config(cfg, dataset_path, docs_dir)
        results.append(res)
        print(json.dumps(res))

    Path(args.out).write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
