"""Shared pytest fixtures for fast isolated DB, FAISS, storage, and ASGI client tests."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.deps import (
    provide_embedder,
    provide_llm_client,
    provide_reranker,
    provide_storage,
    provide_vector_store,
)
from app.core.config import get_settings
from app.core.rate_limit import get_rate_limiter
from app.db.base import Base
from app.db.session import get_db_session
from app.main import create_app
from app.providers.embeddings.sentence_transformer_embedder import DeterministicEmbedder
from app.providers.llm.langchain_llm import DeterministicFakeLLMClient
from app.providers.reranker.base import LexicalOverlapReranker
from app.providers.storage.local import LocalObjectStorage
from app.providers.vector.faiss_store import FAISSVectorStore
from tests.fakes import SpyVectorStore


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_path = tmp_path / "test.db"
    monkeypatch.setenv("ENV", "test")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("VECTOR_STORE_BACKEND", "faiss")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("EMBEDDER_PROVIDER", "fake")
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("RERANKER_PROVIDER", "lexical")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("FAISS_INDEX_DIR", str(tmp_path / "faiss"))
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-chars")
    get_settings.cache_clear()
    get_rate_limiter().reset()
    return tmp_path


@pytest.fixture()
async def db_session_factory(
    test_env: Path,
) -> AsyncGenerator[async_sessionmaker[AsyncSession], None]:
    db_url = f"sqlite+aiosqlite:///{(test_env / 'test.db').as_posix()}"
    engine = create_async_engine(db_url, echo=False)

    @event.listens_for(engine.sync_engine, "connect")
    def _fk_on(dbapi_conn: object, _record: object) -> None:
        cur = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()


@pytest.fixture()
def storage_provider(test_env: Path) -> LocalObjectStorage:
    return LocalObjectStorage(str(test_env / "uploads"))


@pytest.fixture()
def embedder_provider() -> DeterministicEmbedder:
    return DeterministicEmbedder(dimension=128, max_tokens=512)


@pytest.fixture()
def vector_store_provider(test_env: Path) -> SpyVectorStore:
    return SpyVectorStore(FAISSVectorStore(str(test_env / "faiss")))


@pytest.fixture()
def reranker_provider() -> LexicalOverlapReranker:
    return LexicalOverlapReranker()


@pytest.fixture()
def llm_provider() -> DeterministicFakeLLMClient:
    return DeterministicFakeLLMClient()


@pytest.fixture()
async def client(
    db_session_factory: async_sessionmaker[AsyncSession],
    storage_provider: LocalObjectStorage,
    embedder_provider: DeterministicEmbedder,
    vector_store_provider: SpyVectorStore,
    reranker_provider: LexicalOverlapReranker,
    llm_provider: DeterministicFakeLLMClient,
) -> AsyncGenerator[AsyncClient, None]:
    app = create_app()

    async def _override_db() -> AsyncGenerator[AsyncSession, None]:
        async with db_session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[provide_storage] = lambda: storage_provider
    app.dependency_overrides[provide_embedder] = lambda: embedder_provider
    app.dependency_overrides[provide_vector_store] = lambda: vector_store_provider
    app.dependency_overrides[provide_reranker] = lambda: reranker_provider
    app.dependency_overrides[provide_llm_client] = lambda: llm_provider

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
