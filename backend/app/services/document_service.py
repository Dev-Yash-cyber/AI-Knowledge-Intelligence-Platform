"""Document lifecycle service: upload, listing, permissions, page viewing, deletion."""

import hashlib

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ForbiddenError, NotFoundError
from app.db.base import new_uuid
from app.db.models import Document
from app.providers.embeddings.base import Embedder
from app.providers.storage.base import ObjectStorage
from app.providers.vector.base import VectorStore
from app.repositories.chunk_repo import ChunkRepository
from app.repositories.document_repo import DocumentRepository
from app.repositories.job_repo import IngestionJobRepository
from app.repositories.usage_repo import UsageRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.document import (
    DocumentPageChunkResponse,
    DocumentPageResponse,
    DocumentPermissionResponse,
    DocumentResponse,
    DocumentVisibility,
)
from app.services.access_service import AccessService
from app.services.extraction_service import validate_upload_bytes


def to_document_response(doc: Document) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        workspace_id=doc.workspace_id,
        uploaded_by=doc.uploaded_by,
        filename=doc.filename,
        file_ext=doc.file_ext,
        mime_type=doc.mime_type,
        size_bytes=doc.size_bytes,
        visibility=doc.visibility,  # type: ignore[arg-type]
        status=doc.status,  # type: ignore[arg-type]
        failure_reason=doc.failure_reason,
        page_count=doc.page_count,
        embedding_model=doc.embedding_model,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


class DocumentService:
    """Coordinates document upload, access management, and cascade deletion."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        storage: ObjectStorage,
        vector_store: VectorStore,
        embedder: Embedder | None = None,
    ) -> None:
        self.session = session
        self.storage = storage
        self.vector_store = vector_store
        self.embedder = embedder
        self.settings = get_settings()
        self.access = AccessService(session)
        self.doc_repo = DocumentRepository(session)
        self.chunk_repo = ChunkRepository(session)
        self.job_repo = IngestionJobRepository(session)
        self.usage_repo = UsageRepository(session)
        self.workspace_repo = WorkspaceRepository(session)

    async def upload_document(
        self,
        *,
        workspace_id: str,
        user_id: str,
        filename: str,
        data: bytes,
        visibility: DocumentVisibility = "workspace",
        granted_user_ids: list[str] | None = None,
    ) -> DocumentResponse:
        await self.access.require_member(workspace_id, user_id)
        clean_name, file_ext, mime_type = validate_upload_bytes(
            filename=filename,
            data=data,
            max_size_bytes=self.settings.max_upload_size_bytes,
        )
        doc_uuid = new_uuid()
        storage_key = f"workspaces/{workspace_id}/documents/{doc_uuid}/{clean_name}"
        sha256_hex = hashlib.sha256(data).hexdigest()

        await self.storage.put_bytes(storage_key, data, mime_type)
        try:
            doc = await self.doc_repo.create_document(
                workspace_id=workspace_id,
                uploaded_by=user_id,
                filename=clean_name,
                file_ext=file_ext,
                mime_type=mime_type,
                size_bytes=len(data),
                sha256=sha256_hex,
                storage_key=storage_key,
                visibility=visibility,
            )
            if visibility == "restricted":
                target_users = set(granted_user_ids or [])
                target_users.add(user_id)
                await self.doc_repo.replace_permissions(
                    doc, "restricted", sorted(target_users), granted_by=user_id
                )

            job = await self.job_repo.enqueue(
                document_id=doc.id,
                workspace_id=workspace_id,
                max_attempts=self.settings.worker_max_attempts,
            )
            await self.usage_repo.record_event(
                workspace_id=workspace_id,
                user_id=user_id,
                event_type="upload",
                document_id=doc.id,
                metadata={"size_bytes": len(data), "file_ext": file_ext},
            )
            await self.session.commit()
        except Exception:
            await self.storage.delete(storage_key)
            raise

        if self.settings.inline_ingestion and self.embedder is not None:
            from app.services.ingestion_service import IngestionService

            ingestion = IngestionService(
                self.session,
                storage=self.storage,
                embedder=self.embedder,
                vector_store=self.vector_store,
            )
            await ingestion.execute_job(job, inline=True)
            refreshed = await self.doc_repo.get_by_id(doc.id)
            if refreshed is not None:
                doc = refreshed

        return to_document_response(doc)

    async def list_documents(
        self,
        *,
        workspace_id: str,
        user_id: str,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[DocumentResponse], int]:
        await self.access.require_member(workspace_id, user_id)
        docs, total = await self.doc_repo.list_accessible_documents(
            workspace_id, user_id, status=status, limit=limit, offset=offset
        )
        return [to_document_response(d) for d in docs], total

    async def get_document(
        self, *, workspace_id: str, document_id: str, user_id: str
    ) -> DocumentResponse:
        await self.access.require_member(workspace_id, user_id)
        doc = await self.doc_repo.get_accessible_document(workspace_id, document_id, user_id)
        if doc is None:
            raise NotFoundError("Document not found.")
        return to_document_response(doc)

    async def get_document_page(
        self, *, workspace_id: str, document_id: str, page_number: int, user_id: str
    ) -> DocumentPageResponse:
        await self.access.require_member(workspace_id, user_id)
        doc = await self.doc_repo.get_accessible_document(workspace_id, document_id, user_id)
        if doc is None:
            raise NotFoundError("Document not found.")
        chunks = await self.chunk_repo.list_page_chunks(
            workspace_id=workspace_id,
            document_id=document_id,
            page_number=page_number,
            user_id=user_id,
        )
        return DocumentPageResponse(
            document_id=doc.id,
            filename=doc.filename,
            page_number=page_number,
            total_pages=doc.page_count,
            chunks=[
                DocumentPageChunkResponse(
                    chunk_id=c.id,
                    chunk_index=c.chunk_index,
                    line_start=c.line_start,
                    line_end=c.line_end,
                    content=c.content,
                )
                for c in chunks
            ],
        )

    async def get_permissions(
        self, *, workspace_id: str, document_id: str, user_id: str
    ) -> DocumentPermissionResponse:
        ctx = await self.access.require_member(workspace_id, user_id)
        doc = await self.doc_repo.get_accessible_document(workspace_id, document_id, user_id)
        if doc is None:
            raise NotFoundError("Document not found.")
        if doc.uploaded_by != user_id and ctx.role not in {"owner", "admin"}:
            raise ForbiddenError("Only document owners or workspace admins can view permissions.")
        granted = await self.doc_repo.list_permissions(doc.id)
        return DocumentPermissionResponse(
            document_id=doc.id,
            visibility=doc.visibility,  # type: ignore[arg-type]
            granted_user_ids=granted,
        )

    async def update_permissions(
        self,
        *,
        workspace_id: str,
        document_id: str,
        user_id: str,
        visibility: DocumentVisibility,
        user_ids: list[str],
    ) -> DocumentPermissionResponse:
        ctx = await self.access.require_member(workspace_id, user_id)
        doc = await self.doc_repo.get_accessible_document(workspace_id, document_id, user_id)
        if doc is None:
            raise NotFoundError("Document not found.")
        if doc.uploaded_by != user_id and ctx.role not in {"owner", "admin"}:
            raise ForbiddenError("Only document owners or workspace admins can change permissions.")

        # Ensure every granted user belongs to this workspace
        valid_ids: list[str] = []
        for uid in user_ids:
            if await self.workspace_repo.get_member(workspace_id, uid) is not None:
                valid_ids.append(uid)

        granted = await self.doc_repo.replace_permissions(
            doc, visibility, valid_ids, granted_by=user_id
        )
        await self.session.commit()
        return DocumentPermissionResponse(
            document_id=doc.id,
            visibility=doc.visibility,  # type: ignore[arg-type]
            granted_user_ids=granted,
        )

    async def delete_document(
        self, *, workspace_id: str, document_id: str, user_id: str
    ) -> None:
        ctx = await self.access.require_member(workspace_id, user_id)
        doc = await self.doc_repo.get_accessible_document(workspace_id, document_id, user_id)
        if doc is None:
            raise NotFoundError("Document not found.")
        if doc.uploaded_by != user_id and ctx.role not in {"owner", "admin"}:
            raise ForbiddenError("Only document owners or workspace admins can delete documents.")

        storage_key = doc.storage_key
        await self.vector_store.delete_document(workspace_id=workspace_id, document_id=doc.id)
        await self.doc_repo.delete_document(doc)
        await self.session.commit()
        await self.storage.delete(storage_key)

    async def reprocess_document(
        self, *, workspace_id: str, document_id: str, user_id: str
    ) -> DocumentResponse:
        ctx = await self.access.require_member(workspace_id, user_id)
        doc = await self.doc_repo.get_accessible_document(workspace_id, document_id, user_id)
        if doc is None:
            raise NotFoundError("Document not found.")
        if doc.uploaded_by != user_id and ctx.role not in {"owner", "admin"}:
            raise ForbiddenError(
                "Only document owners or workspace admins can reprocess documents."
            )

        doc.status = "queued"
        doc.failure_reason = None
        job = await self.job_repo.enqueue(
            document_id=doc.id,
            workspace_id=workspace_id,
            max_attempts=self.settings.worker_max_attempts,
        )
        await self.session.commit()

        if self.settings.inline_ingestion and self.embedder is not None:
            from app.services.ingestion_service import IngestionService

            ingestion = IngestionService(
                self.session,
                storage=self.storage,
                embedder=self.embedder,
                vector_store=self.vector_store,
            )
            await ingestion.execute_job(job, inline=True)
            refreshed = await self.doc_repo.get_by_id(doc.id)
            if refreshed is not None:
                doc = refreshed

        return to_document_response(doc)
