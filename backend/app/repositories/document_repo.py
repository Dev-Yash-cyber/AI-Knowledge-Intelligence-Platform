"""Document and document-permission repository with server-side access predicates."""

from sqlalchemy import ColumnElement, delete, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document, DocumentPermission, WorkspaceMember


def document_access_predicate(user_id: str) -> ColumnElement[bool]:
    """SQL predicate defining whether user_id can read a document within its workspace."""
    has_grant = exists(
        select(DocumentPermission.id).where(
            DocumentPermission.document_id == Document.id,
            DocumentPermission.user_id == user_id,
        )
    )
    return or_(
        Document.visibility == "workspace",
        Document.uploaded_by == user_id,
        has_grant,
    )


class DocumentRepository:
    """Data access for documents and per-document grants."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_document(
        self,
        *,
        workspace_id: str,
        uploaded_by: str,
        filename: str,
        file_ext: str,
        mime_type: str,
        size_bytes: int,
        sha256: str,
        storage_key: str,
        visibility: str = "workspace",
    ) -> Document:
        doc = Document(
            workspace_id=workspace_id,
            uploaded_by=uploaded_by,
            filename=filename,
            file_ext=file_ext,
            mime_type=mime_type,
            size_bytes=size_bytes,
            sha256=sha256,
            storage_key=storage_key,
            visibility=visibility,
            status="queued",
        )
        self.session.add(doc)
        await self.session.flush()
        return doc

    async def get_by_id(self, document_id: str) -> Document | None:
        result = await self.session.execute(select(Document).where(Document.id == document_id))
        return result.scalar_one_or_none()

    async def get_accessible_document(
        self, workspace_id: str, document_id: str, user_id: str
    ) -> Document | None:
        stmt = (
            select(Document)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Document.workspace_id)
            .where(
                Document.id == document_id,
                Document.workspace_id == workspace_id,
                WorkspaceMember.user_id == user_id,
                document_access_predicate(user_id),
            )
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_accessible_documents(
        self,
        workspace_id: str,
        user_id: str,
        *,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Document], int]:
        filters = [
            Document.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
            document_access_predicate(user_id),
        ]
        if status is not None:
            filters.append(Document.status == status)

        count_stmt = (
            select(func.count(Document.id))
            .select_from(Document)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Document.workspace_id)
            .where(*filters)
        )
        total = int((await self.session.execute(count_stmt)).scalar_one())

        stmt = (
            select(Document)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Document.workspace_id)
            .where(*filters)
            .order_by(Document.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        docs = list((await self.session.execute(stmt)).scalars().all())
        return docs, total

    async def get_permitted_ready_document_ids(
        self,
        workspace_id: str,
        user_id: str,
        candidate_document_ids: list[str] | None = None,
    ) -> list[str]:
        """Compute permitted ready document IDs inside PostgreSQL."""
        filters = [
            Document.workspace_id == workspace_id,
            Document.status == "ready",
            WorkspaceMember.user_id == user_id,
            document_access_predicate(user_id),
        ]
        if candidate_document_ids is not None:
            if len(candidate_document_ids) == 0:
                return []
            filters.append(Document.id.in_(candidate_document_ids))

        stmt = (
            select(Document.id)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Document.workspace_id)
            .where(*filters)
            .order_by(Document.id.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_all_accessible_document_ids(
        self, workspace_id: str, user_id: str, candidate_document_ids: list[str]
    ) -> set[str]:
        """Return subset of candidate_document_ids the user can currently access."""
        if not candidate_document_ids:
            return set()
        stmt = (
            select(Document.id)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Document.workspace_id)
            .where(
                Document.workspace_id == workspace_id,
                Document.id.in_(candidate_document_ids),
                WorkspaceMember.user_id == user_id,
                document_access_predicate(user_id),
            )
        )
        return set((await self.session.execute(stmt)).scalars().all())

    async def list_permissions(self, document_id: str) -> list[str]:
        stmt = select(DocumentPermission.user_id).where(
            DocumentPermission.document_id == document_id
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def replace_permissions(
        self, document: Document, visibility: str, user_ids: list[str], granted_by: str
    ) -> list[str]:
        document.visibility = visibility
        await self.session.execute(
            delete(DocumentPermission).where(DocumentPermission.document_id == document.id)
        )
        unique_ids = sorted(set(user_ids))
        if visibility == "restricted":
            for uid in unique_ids:
                self.session.add(
                    DocumentPermission(
                        document_id=document.id,
                        user_id=uid,
                        granted_by=granted_by,
                    )
                )
        await self.session.flush()
        return unique_ids if visibility == "restricted" else []

    async def delete_document(self, document: Document) -> None:
        await self.session.delete(document)
        await self.session.flush()
