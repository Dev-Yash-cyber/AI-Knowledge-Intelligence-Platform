"""Idempotent document ingestion pipeline executed by the background worker."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.base import new_uuid
from app.db.models import Chunk, IngestionJob
from app.providers.embeddings.base import Embedder
from app.providers.storage.base import ObjectStorage
from app.providers.vector.base import VectorRecord, VectorStore
from app.providers.vector.bm25_sparse import text_to_sparse_vector
from app.repositories.chunk_repo import ChunkRepository
from app.repositories.document_repo import DocumentRepository
from app.repositories.job_repo import IngestionJobRepository
from app.services.chunking_service import chunk_pages
from app.services.extraction_service import NonRetryableExtractionError, extract_pages

logger = get_logger(__name__)


class IngestionService:
    """Runs extraction, page-bounded chunking, embedding, and vector indexing."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        storage: ObjectStorage,
        embedder: Embedder,
        vector_store: VectorStore,
    ) -> None:
        self.session = session
        self.storage = storage
        self.embedder = embedder
        self.vector_store = vector_store
        self.settings = get_settings()
        self.doc_repo = DocumentRepository(session)
        self.chunk_repo = ChunkRepository(session)
        self.job_repo = IngestionJobRepository(session)

    async def process_next_job(self, worker_id: str) -> bool:
        """Claim and execute one queued job. Returns True if a job was processed."""
        job = await self.job_repo.claim_next_job(worker_id)
        if job is None:
            await self.session.rollback()
            return False
        await self.session.commit()
        await self.execute_job(job)
        return True

    async def execute_job(self, job: IngestionJob, *, inline: bool = False) -> None:
        """Execute ingestion idempotently for a claimed job."""
        if inline and job.attempts == 0:
            job.attempts = 1
        doc = await self.doc_repo.get_by_id(job.document_id)
        if doc is None:
            await self.job_repo.mark_failed(job, "Document no longer exists.", retryable=False)
            await self.session.commit()
            return

        try:
            raw_bytes = await self.storage.get_bytes(doc.storage_key)
            pages = await extract_pages(doc.file_ext, raw_bytes)
            drafts = chunk_pages(
                pages,
                target_tokens=self.settings.chunk_target_tokens,
                overlap_tokens=self.settings.chunk_overlap_tokens,
                model_max_tokens=self.embedder.max_tokens,
            )
            if not drafts:
                raise NonRetryableExtractionError("Document produced zero indexable chunks.")

            texts = [d.content for d in drafts]
            dense_vectors = await self.embedder.embed_documents(texts)

            await self.vector_store.ensure_collection(self.embedder.dimension)
            # Idempotent cleanup of prior chunks/vectors before re-indexing
            await self.vector_store.delete_document(
                workspace_id=doc.workspace_id, document_id=doc.id
            )

            db_chunks: list[Chunk] = []
            vec_records: list[VectorRecord] = []
            for draft, dense_vec in zip(drafts, dense_vectors, strict=True):
                chunk_id = new_uuid()
                point_id = new_uuid()
                sparse_idx, sparse_vals, tokens = text_to_sparse_vector(draft.content)
                db_chunks.append(
                    Chunk(
                        id=chunk_id,
                        workspace_id=doc.workspace_id,
                        document_id=doc.id,
                        page_number=draft.page_number,
                        chunk_index=draft.chunk_index,
                        line_start=draft.line_start,
                        line_end=draft.line_end,
                        token_count=draft.token_count,
                        content=draft.content,
                        embedding_model=self.embedder.model_name,
                        vector_point_id=point_id,
                    )
                )
                vec_records.append(
                    VectorRecord(
                        point_id=point_id,
                        chunk_id=chunk_id,
                        workspace_id=doc.workspace_id,
                        document_id=doc.id,
                        page_number=draft.page_number,
                        chunk_index=draft.chunk_index,
                        embedding_model=self.embedder.model_name,
                        dense_vector=dense_vec,
                        sparse_indices=sparse_idx,
                        sparse_values=sparse_vals,
                        tokens=tokens,
                    )
                )

            await self.chunk_repo.replace_document_chunks(doc.id, db_chunks)
            # Commit chunks first so separate-session vector stores satisfy FK constraints
            await self.session.commit()
            await self.vector_store.upsert_chunks(vec_records)
            await self.job_repo.mark_succeeded(
                job,
                page_count=len(pages),
                embedding_model=self.embedder.model_name,
            )
            await self.session.commit()
            logger.info(
                "Document ingestion completed",
                extra={"extra_data": {"document_id": doc.id, "chunks": len(db_chunks)}},
            )
        except NonRetryableExtractionError as exc:
            await self.job_repo.mark_failed(job, str(exc), retryable=False)
            await self.session.commit()
            logger.warning(
                "Document ingestion permanently failed",
                extra={"extra_data": {"document_id": doc.id, "reason": str(exc)}},
            )
        except Exception as exc:
            await self.job_repo.mark_failed(job, str(exc), retryable=not inline)
            await self.session.commit()
            logger.error(
                "Document ingestion attempt failed",
                extra={"extra_data": {"document_id": doc.id, "attempts": job.attempts}},
            )
