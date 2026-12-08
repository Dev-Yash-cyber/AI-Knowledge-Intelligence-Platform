"""Security tests: retrieval-time permission enforcement for FAISS and Qdrant."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.providers.embeddings.sentence_transformer_embedder import DeterministicEmbedder
from app.providers.llm.langchain_llm import DeterministicFakeLLMClient
from app.providers.storage.local import LocalObjectStorage
from app.providers.vector.base import AccessScope
from app.providers.vector.qdrant_store import QdrantVectorStore
from tests.fakes import SpyVectorStore
from tests.integration.test_auth_and_workspaces import auth_headers, register_user
from tests.integration.test_rag_and_conversations import _upload_and_ingest_txt

SECRET_PHRASE = "PROJECT_AURORA_OMEGA_9912"


@pytest.mark.asyncio
async def test_restricted_doc_cross_workspace_forged_ids_and_revocation_faiss(
    client: AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
    storage_provider: LocalObjectStorage,
    embedder_provider: DeterministicEmbedder,
    vector_store_provider: SpyVectorStore,
    llm_provider: DeterministicFakeLLMClient,
) -> None:
    alice = await register_user(client, "sec_alice@example.com", "Alice")
    bob = await register_user(client, "sec_bob@example.com", "Bob")
    alice_headers = auth_headers(alice["access_token"])
    bob_headers = auth_headers(bob["access_token"])

    ws_resp = await client.post(
        "/api/v1/workspaces", json={"name": "Vault"}, headers=alice_headers
    )
    ws_id = ws_resp.json()["id"]
    await client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        json={"email": "sec_bob@example.com", "role": "member"},
        headers=alice_headers,
    )

    # Alice uploads a RESTRICTED document containing SECRET_PHRASE
    restricted_id = await _upload_and_ingest_txt(
        client,
        alice_headers,
        ws_id,
        "board_secret.txt",
        f"Confidential acquisition code is {SECRET_PHRASE} approved by directors.",
        db_session_factory,
        storage_provider,
        embedder_provider,
        vector_store_provider,
        visibility="restricted",
    )

    # 1. Bob cannot see or fetch the restricted document (404)
    assert (
        await client.get(
            f"/api/v1/workspaces/{ws_id}/documents/{restricted_id}", headers=bob_headers
        )
    ).status_code == 404

    # 2. Bob creates conversation and asks about SECRET_PHRASE (even forging restricted_id)
    conv_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations",
        headers=bob_headers,
        json={"title": "Probe", "selected_document_ids": [restricted_id]},
    )
    assert conv_resp.status_code == 201
    conv_id = conv_resp.json()["id"]
    # Forged restricted_id was stripped from conversation selection
    assert conv_resp.json()["selected_document_ids"] == []

    llm_calls_before = llm_provider.call_count
    probe_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
        headers=bob_headers,
        json={
            "question": f"What is {SECRET_PHRASE}?",
            "selected_document_ids": [restricted_id],
        },
    )
    assert probe_resp.status_code == 201
    assert probe_resp.json()["assistant_message"]["found"] is False
    # Empty allowed list must short-circuit BEFORE calling vector store or LLM
    assert llm_provider.call_count == llm_calls_before
    assert SECRET_PHRASE not in (llm_provider.last_prompt or "")

    # 3. Grant Bob access -> Bob can now query it
    grant_resp = await client.put(
        f"/api/v1/workspaces/{ws_id}/documents/{restricted_id}/permissions",
        headers=alice_headers,
        json={"visibility": "restricted", "user_ids": [alice["user"]["id"], bob["user"]["id"]]},
    )
    assert grant_resp.status_code == 200

    allowed_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
        headers=bob_headers,
        json={
            "question": f"What is {SECRET_PHRASE}?",
            "selected_document_ids": [restricted_id],
        },
    )
    assert allowed_resp.status_code == 201
    assert allowed_resp.json()["assistant_message"]["found"] is True
    assert SECRET_PHRASE in allowed_resp.json()["assistant_message"]["content"]

    # 4. Revoke Bob's permission -> subsequent query must NEVER leak SECRET_PHRASE to LLM
    revoke_resp = await client.put(
        f"/api/v1/workspaces/{ws_id}/documents/{restricted_id}/permissions",
        headers=alice_headers,
        json={"visibility": "restricted", "user_ids": [alice["user"]["id"]]},
    )
    assert revoke_resp.status_code == 200

    llm_provider.last_prompt = None
    after_revoke = await client.post(
        f"/api/v1/workspaces/{ws_id}/conversations/{conv_id}/messages",
        headers=bob_headers,
        json={"question": f"Remind me of {SECRET_PHRASE}?"},
    )
    assert after_revoke.status_code == 201
    assert after_revoke.json()["assistant_message"]["found"] is False
    assert SECRET_PHRASE not in (llm_provider.last_prompt or "")


@pytest.mark.asyncio
async def test_qdrant_search_always_injects_scope_filter_inside_every_branch() -> None:
    store = QdrantVectorStore(
        url="http://localhost:6333", api_key=None, collection_name="test_col"
    )
    mock_client = AsyncMock()
    mock_client.query_points.return_value = SimpleNamespace(points=[])
    store.client = mock_client

    # Empty allowed list must return [] without querying Qdrant
    empty_hits = await store.search(
        scope=AccessScope(user_id="u1", workspace_id="ws1", allowed_document_ids=()),
        query_vector=[0.1, 0.2],
        query_sparse_indices=[1],
        query_sparse_values=[1.0],
        query_tokens=["hello"],
        top_k=10,
        hybrid=True,
    )
    assert empty_hits == []
    mock_client.query_points.assert_not_called()

    # Non-empty scope must inject Filter(workspace_id, document_id IN allowed) on all branches
    scope = AccessScope(
        user_id="u1", workspace_id="ws-42", allowed_document_ids=("doc-a", "doc-b")
    )
    await store.search(
        scope=scope,
        query_vector=[0.1, 0.2],
        query_sparse_indices=[1],
        query_sparse_values=[1.0],
        query_tokens=["hello"],
        top_k=10,
        hybrid=True,
    )
    mock_client.query_points.assert_awaited_once()
    kwargs = mock_client.query_points.call_args.kwargs
    expected_filter = store.build_scope_filter(scope)
    assert kwargs["query_filter"] == expected_filter
    assert len(kwargs["prefetch"]) == 2
    for pf in kwargs["prefetch"]:
        assert pf.filter == expected_filter
