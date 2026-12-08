"""Integration tests for upload, worker ingestion, page viewing, and cascade delete."""

from io import BytesIO

import pytest
from httpx import AsyncClient
from reportlab.pdfgen import canvas
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.providers.embeddings.sentence_transformer_embedder import DeterministicEmbedder
from app.providers.storage.local import LocalObjectStorage
from app.services.ingestion_service import IngestionService
from tests.fakes import SpyVectorStore
from tests.integration.test_auth_and_workspaces import auth_headers, register_user


def _build_two_page_pdf() -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 720, "Page 1: Our API gateway timeout is 30 seconds.")
    c.showPage()
    c.drawString(72, 720, "Page 2: Backups run nightly at 02:00 UTC.")
    c.showPage()
    c.save()
    return buf.getvalue()


@pytest.mark.asyncio
async def test_upload_ingest_page_view_and_delete(
    client: AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
    storage_provider: LocalObjectStorage,
    embedder_provider: DeterministicEmbedder,
    vector_store_provider: SpyVectorStore,
) -> None:
    user = await register_user(client, "ingestor@example.com", "Ingestor")
    headers = auth_headers(user["access_token"])

    ws_list = await client.get("/api/v1/workspaces", headers=headers)
    ws_id = ws_list.json()["items"][0]["id"]

    pdf_bytes = _build_two_page_pdf()
    up_resp = await client.post(
        f"/api/v1/workspaces/{ws_id}/documents",
        headers=headers,
        files={"file": ("architecture.pdf", pdf_bytes, "application/pdf")},
        data={"visibility": "workspace"},
    )
    assert up_resp.status_code == 202, up_resp.text
    doc_id = up_resp.json()["id"]
    assert up_resp.json()["status"] == "queued"

    # Run worker job
    async with db_session_factory() as session:
        worker = IngestionService(
            session,
            storage=storage_provider,
            embedder=embedder_provider,
            vector_store=vector_store_provider,
        )
        processed = await worker.process_next_job("test-worker-1")
        assert processed is True

    doc_resp = await client.get(f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=headers)
    assert doc_resp.status_code == 200
    assert doc_resp.json()["status"] == "ready"
    assert doc_resp.json()["page_count"] == 2

    page_resp = await client.get(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/pages/2", headers=headers
    )
    assert page_resp.status_code == 200
    assert "02:00 UTC" in page_resp.json()["chunks"][0]["content"]

    # Delete removes DB rows, vectors, and stored file
    del_resp = await client.delete(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=headers
    )
    assert del_resp.status_code == 204

    after_del = await client.get(f"/api/v1/workspaces/{ws_id}/documents/{doc_id}", headers=headers)
    assert after_del.status_code == 404
