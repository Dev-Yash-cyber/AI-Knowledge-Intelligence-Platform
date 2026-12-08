"""Chunk repository with mandatory authorization re-check on reads."""

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Chunk, Document, WorkspaceMember
from app.repositories.document_repo import document_access_predicate


class ChunkRepository:
    """Data access for extracted document chunks."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def replace_document_chunks(self, document_id: str, chunks: list[Chunk]) -> None:
        await self.session.execute(delete(Chunk).where(Chunk.document_id == document_id))
        for chunk in chunks:
            self.session.add(chunk)
        await self.session.flush()

    async def list_vector_point_ids_for_document(self, document_id: str) -> list[str]:
        stmt = select(Chunk.vector_point_id).where(Chunk.document_id == document_id)
        return list((await self.session.execute(stmt)).scalars().all())

    async def fetch_authorized_chunks_by_ids(
        self,
        *,
        workspace_id: str,
        user_id: str,
        allowed_document_ids: list[str],
        chunk_ids: list[str],
    ) -> list[tuple[Chunk, Document]]:
        """Load chunks from PostgreSQL, re-enforcing workspace, ready status, and permissions."""
        if not chunk_ids or not allowed_document_ids:
            return []

        stmt = (
            select(Chunk, Document)
            .join(Document, Document.id == Chunk.document_id)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Document.workspace_id)
            .where(
                Chunk.id.in_(chunk_ids),
                Chunk.workspace_id == workspace_id,
                Document.workspace_id == workspace_id,
                Document.id.in_(allowed_document_ids),
                Document.status == "ready",
                WorkspaceMember.user_id == user_id,
                document_access_predicate(user_id),
            )
        )
        rows = (await self.session.execute(stmt)).all()
        return [(row[0], row[1]) for row in rows]

    async def list_page_chunks(
        self,
        *,
        workspace_id: str,
        document_id: str,
        page_number: int,
        user_id: str,
    ) -> list[Chunk]:
        stmt = (
            select(Chunk)
            .join(Document, Document.id == Chunk.document_id)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Document.workspace_id)
            .where(
                Chunk.workspace_id == workspace_id,
                Chunk.document_id == document_id,
                Chunk.page_number == page_number,
                Document.status == "ready",
                WorkspaceMember.user_id == user_id,
                document_access_predicate(user_id),
            )
            .order_by(Chunk.chunk_index.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
