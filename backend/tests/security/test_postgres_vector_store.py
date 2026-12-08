"""Security and retrieval tests for PostgresVectorStore."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.base import new_uuid
from app.providers.embeddings.sentence_transformer_embedder import DeterministicEmbedder
from app.providers.storage.local import LocalObjectStorage
from app.providers.vector.base import AccessScope
from app.providers.vector.postgres_store import PostgresVectorStore
from app.repositories.user_repo import UserRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.services.document_service import DocumentService
from app.services.ingestion_service import IngestionService


@pytest.mark.asyncio
async def test_postgres_vector_store_enforces_access_scope(
    db_session_factory: async_sessionmaker[AsyncSession],
    storage_provider: LocalObjectStorage,
    embedder_provider: DeterministicEmbedder,
) -> None:
    pg_store = PostgresVectorStore(db_session_factory)
    async with db_session_factory() as session:
        user = await UserRepository(session).create_user(
            email="pgvec@example.com", full_name="PG Vec", password_hash="x"
        )
        ws = await WorkspaceRepository(session).create_workspace(
            name="PG WS", slug=f"pg-{new_uuid()[:6]}", owner_id=user.id
        )
        await session.commit()

        doc_svc = DocumentService(session, storage=storage_provider, vector_store=pg_store)
        doc_a = await doc_svc.upload_document(
            workspace_id=ws.id,
            user_id=user.id,
            filename="allowed.txt",
            data=b"Allowed architecture guideline for zero trust tokens.",
        )
        doc_b = await doc_svc.upload_document(
            workspace_id=ws.id,
            user_id=user.id,
            filename="secret.txt",
            data=b"Secret executive compensation details for board members.",
        )

    async with db_session_factory() as session:
        ing = IngestionService(
            session, storage=storage_provider, embedder=embedder_provider, vector_store=pg_store
        )
        while await ing.process_next_job("pg-worker"):
            pass

    q_vec = await embedder_provider.embed_query("secret executive compensation")
    # Scope restricted strictly to doc_a must never return doc_b
    hits = await pg_store.search(
        scope=AccessScope(user_id=user.id, workspace_id=ws.id, allowed_document_ids=(doc_a.id,)),
        query_vector=q_vec,
        query_sparse_indices=[],
        query_sparse_values=[],
        query_tokens=["secret", "executive", "compensation"],
        top_k=10,
        hybrid=True,
    )
    assert all(h.document_id == doc_a.id for h in hits)

    # Empty scope returns []
    assert (
        await pg_store.search(
            scope=AccessScope(user_id=user.id, workspace_id=ws.id, allowed_document_ids=()),
            query_vector=q_vec,
            query_sparse_indices=[],
            query_sparse_values=[],
            query_tokens=["secret"],
            top_k=10,
        )
    ) == []
    assert doc_b.id != doc_a.id
