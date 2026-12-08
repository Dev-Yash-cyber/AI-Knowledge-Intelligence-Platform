"""Optional live PostgreSQL + Qdrant integration test (runs when env vars are provided)."""

import os

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.base import Base
from app.providers.embeddings.sentence_transformer_embedder import DeterministicEmbedder
from app.providers.reranker.base import LexicalOverlapReranker
from app.providers.storage.local import LocalObjectStorage
from app.providers.vector.qdrant_store import QdrantVectorStore
from app.repositories.user_repo import UserRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.services.document_service import DocumentService
from app.services.ingestion_service import IngestionService
from app.services.retrieval_service import RetrievalService

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
TEST_QDRANT_URL = os.getenv("TEST_QDRANT_URL")


@pytest.mark.skipif(
    not (TEST_DATABASE_URL and TEST_QDRANT_URL),
    reason=(
        "Set TEST_DATABASE_URL and TEST_QDRANT_URL to run live Postgres+Qdrant integration test."
    ),
)
@pytest.mark.asyncio
async def test_live_postgres_and_qdrant_end_to_end(tmp_path) -> None:
    assert TEST_DATABASE_URL is not None
    assert TEST_QDRANT_URL is not None

    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    embedder = DeterministicEmbedder(dimension=128)
    vector_store = QdrantVectorStore(
        url=TEST_QDRANT_URL, api_key=None, collection_name="live_test_chunks"
    )
    storage = LocalObjectStorage(str(tmp_path / "uploads"))

    async with factory() as session:
        user = await UserRepository(session).create_user(
            email="live@example.com", full_name="Live User", password_hash="hash"
        )
        ws = await WorkspaceRepository(session).create_workspace(
            name="Live WS", slug="live-ws-test", owner_id=user.id
        )
        await session.commit()

        doc_svc = DocumentService(session, storage=storage, vector_store=vector_store)
        doc = await doc_svc.upload_document(
            workspace_id=ws.id,
            user_id=user.id,
            filename="live.txt",
            data=b"Live Qdrant and PostgreSQL integration verified.",
        )

    async with factory() as session:
        ing = IngestionService(
            session, storage=storage, embedder=embedder, vector_store=vector_store
        )
        assert await ing.process_next_job("live-worker") is True

    async with factory() as session:
        ret = RetrievalService(
            session,
            embedder=embedder,
            vector_store=vector_store,
            reranker=LexicalOverlapReranker(),
        )
        hits = await ret.retrieve(
            workspace_id=ws.id, user_id=user.id, query="Qdrant integration verified"
        )
        assert len(hits) == 1
        assert hits[0].document_id == doc.id

    await engine.dispose()
