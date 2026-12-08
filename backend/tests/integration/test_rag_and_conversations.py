"""Integration tests for RAG answering, multi-doc scoping, follow-ups, and analytics."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.providers.embeddings.sentence_transformer_embedder import DeterministicEmbedder
from app.providers.storage.local import LocalObjectStorage
from app.services.ingestion_service import IngestionService
from tests.fakes import SpyVectorStore
from tests.integration.test_auth_and_workspaces import auth_headers, register_user


async def _upload_and_ingest_txt(
    client: AsyncClient,
    headers: dict[str, str],
    ws_id: str,
    filename: str,
    content: str,
    db_session_factory: async_sessionmaker[AsyncSession],
    storage: LocalObjectStorage,
    embedder: DeterministicEmbedder,
    vector_store: SpyVectorStore,
    visibility: str = "workspace",
) -> str:
    resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": (filename, content.encode("utf-8"), "text/plain")},
        data={"visibility": visibility},
    )
    assert resp.status_code == 202, resp.text
    doc_id = resp.json()["id"]
    async with db_session_factory() as session:
        worker = IngestionService(
            session, storage=storage, embedder=embedder, vector_store=vector_store
        )
        assert await worker.process_next_job("test-worker") is True
    return doc_id


@pytest.mark.asyncio
async def test_multi_doc_rag_citations_followup_and_analytics(
    client: AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
    storage_provider: LocalObjectStorage,
    embedder_provider: DeterministicEmbedder,
    vector_store_provider: SpyVectorStore,
) -> None:
    admin = await register_user(client, "rag_admin@example.com", "RAG Admin")
    headers = auth_headers(admin["access_token"])
    ws_id = (await client.get("/api/v1/workspaces", headers=headers)).json()["items"][0]["id"]

    doc_hr = await _upload_and_ingest_txt(
        client,
        headers,
        ws_id,
        "hr_policy.txt",
        "Remote employees receive an annual stipend of $1200 for home office equipment.",
        db_session_factory,
        storage_provider,
        embedder_provider,
        vector_store_provider,
    )
    doc_sec = await _upload_and_ingest_txt(
        client,
        headers,
        ws_id,
        "security.txt",
        "All laptops must enable full disk encryption and screen lock after 5 minutes.",
        db_session_factory,
        storage_provider,
        embedder_provider,
        vector_store_provider,
    )

    conv_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations",
        headers=headers,
        json={"title": "Policy Q&A", "selected_document_ids": [doc_hr, doc_sec]},
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["id"]

    # Grounded answer with citation
    ask1 = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
        headers=headers,
        json={"question": "What is the annual stipend for home office equipment?"},
    )
    assert ask1.status_code == 201
    ans1 = ask1.json()["assistant_message"]
    assert ans1["found"] is True
    assert "$1200" in ans1["content"]
    assert len(ans1["citations"]) >= 1
    assert ans1["citations"][0]["document_name"] == "hr_policy.txt"
    assert ans1["citations"][0]["page_number"] == 1

    # Unanswerable question returns explicit not found
    ask2 = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
        headers=headers,
        json={"question": "What is the office cafeteria sushi menu price?"},
    )
    assert ask2.status_code == 201
    ans2 = ask2.json()["assistant_message"]
    assert ans2["found"] is False
    assert "Not found in documents" in ans2["content"]
    assert ans2["citations"] == []

    # Scoped search to only doc_sec must not return doc_hr
    search_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/search",
        headers=headers,
        json={"query": "annual stipend equipment", "document_ids": [doc_sec], "top_k": 5},
    )
    assert search_resp.status_code == 200
    for hit in search_resp.json()["hits"]:
        assert hit["document_id"] == doc_sec

    # Admin analytics reflects uploads and queries
    analytics = await client.get(f"/api/v1/workspaces/{ws_id}/admin/analytics", headers=headers)
    assert analytics.status_code == 200
    data = analytics.json()
    assert data["total_uploads"] == 2
    assert data["total_queries"] == 2
    assert data["documents_ready"] == 2
    assert data["active_users"] >= 1
