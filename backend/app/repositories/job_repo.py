"""Ingestion job queue repository using PostgreSQL FOR UPDATE SKIP LOCKED."""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utc_now
from app.db.models import Document, IngestionJob


class IngestionJobRepository:
    """Transactional job queue repository."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def enqueue(
        self, *, document_id: str, workspace_id: str, max_attempts: int = 3
    ) -> IngestionJob:
        job = IngestionJob(
            document_id=document_id,
            workspace_id=workspace_id,
            status="queued",
            max_attempts=max_attempts,
            run_after=utc_now(),
        )
        self.session.add(job)
        await self.session.flush()
        return job

    async def claim_next_job(self, worker_id: str) -> IngestionJob | None:
        """Claim one queued job using FOR UPDATE SKIP LOCKED on PostgreSQL."""
        now = utc_now()
        stmt = (
            select(IngestionJob)
            .where(
                IngestionJob.status == "queued",
                IngestionJob.run_after <= now,
            )
            .order_by(IngestionJob.created_at.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        job = (await self.session.execute(stmt)).scalar_one_or_none()
        if job is None:
            return None

        job.status = "processing"
        job.attempts += 1
        job.locked_at = now
        job.locked_by = worker_id
        doc = (
            await self.session.execute(select(Document).where(Document.id == job.document_id))
        ).scalar_one_or_none()
        if doc is not None:
            doc.status = "processing"
            doc.failure_reason = None
        await self.session.flush()
        return job

    async def mark_succeeded(
        self, job: IngestionJob, *, page_count: int, embedding_model: str
    ) -> None:
        job.status = "ready"
        job.last_error = None
        doc = (
            await self.session.execute(select(Document).where(Document.id == job.document_id))
        ).scalar_one_or_none()
        if doc is not None:
            doc.status = "ready"
            doc.page_count = page_count
            doc.embedding_model = embedding_model
            doc.failure_reason = None
        await self.session.flush()

    async def mark_failed(self, job: IngestionJob, error_message: str, *, retryable: bool) -> None:
        truncated = error_message[:2000]
        job.last_error = truncated
        job.locked_at = None
        job.locked_by = None

        can_retry = retryable and job.attempts < job.max_attempts
        if can_retry:
            job.status = "queued"
            job.run_after = utc_now() + timedelta(seconds=min(60, 5 * job.attempts))
            new_doc_status = "queued"
        else:
            job.status = "failed"
            new_doc_status = "failed"

        doc = (
            await self.session.execute(select(Document).where(Document.id == job.document_id))
        ).scalar_one_or_none()
        if doc is not None:
            doc.status = new_doc_status
            doc.failure_reason = truncated if new_doc_status == "failed" else None
        await self.session.flush()
