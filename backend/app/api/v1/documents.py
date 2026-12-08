"""Document upload, status, page viewer, permission, and deletion routes."""

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, provide_embedder, provide_storage, provide_vector_store
from app.core.config import get_settings
from app.db.models import User
from app.db.session import get_db_session
from app.providers.storage.base import ObjectStorage
from app.providers.vector.base import VectorStore
from app.schemas.common import PageMeta, PaginatedResponse
from app.schemas.document import (
    DocumentPageResponse,
    DocumentPermissionResponse,
    DocumentPermissionUpdateRequest,
    DocumentResponse,
    DocumentStatus,
    DocumentVisibility,
)
from app.services.document_service import DocumentService

router = APIRouter(prefix="/workspaces/{workspace_id}/documents", tags=["Documents"])


@router.post("", response_model=DocumentResponse, status_code=202)
async def upload_document(
    workspace_id: str,
    file: UploadFile = File(...),
    visibility: DocumentVisibility = Form(default="workspace"),
    granted_user_ids: str = Form(default=""),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    storage: ObjectStorage = Depends(provide_storage),
    vector_store: VectorStore = Depends(provide_vector_store),
) -> DocumentResponse:
    raw_bytes = await file.read()
    parsed_grants = [uid.strip() for uid in granted_user_ids.split(",") if uid.strip()]
    settings = get_settings()
    embedder = provide_embedder() if settings.inline_ingestion else None
    service = DocumentService(
        session,
        storage=storage,
        vector_store=vector_store,
        embedder=embedder,
    )
    return await service.upload_document(
        workspace_id=workspace_id,
        user_id=current_user.id,
        filename=file.filename or "untitled",
        data=raw_bytes,
        visibility=visibility,
        granted_user_ids=parsed_grants,
    )


@router.get("", response_model=PaginatedResponse[DocumentResponse])
async def list_documents(
    workspace_id: str,
    status: DocumentStatus | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    storage: ObjectStorage = Depends(provide_storage),
    vector_store: VectorStore = Depends(provide_vector_store),
) -> PaginatedResponse[DocumentResponse]:
    service = DocumentService(session, storage=storage, vector_store=vector_store)
    items, total = await service.list_documents(
        workspace_id=workspace_id,
        user_id=current_user.id,
        status=status,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(items=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    workspace_id: str,
    document_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    storage: ObjectStorage = Depends(provide_storage),
    vector_store: VectorStore = Depends(provide_vector_store),
) -> DocumentResponse:
    service = DocumentService(session, storage=storage, vector_store=vector_store)
    return await service.get_document(
        workspace_id=workspace_id, document_id=document_id, user_id=current_user.id
    )


@router.get("/{document_id}/pages/{page_number}", response_model=DocumentPageResponse)
async def get_document_page(
    workspace_id: str,
    document_id: str,
    page_number: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    storage: ObjectStorage = Depends(provide_storage),
    vector_store: VectorStore = Depends(provide_vector_store),
) -> DocumentPageResponse:
    service = DocumentService(session, storage=storage, vector_store=vector_store)
    return await service.get_document_page(
        workspace_id=workspace_id,
        document_id=document_id,
        page_number=page_number,
        user_id=current_user.id,
    )


@router.get("/{document_id}/permissions", response_model=DocumentPermissionResponse)
async def get_document_permissions(
    workspace_id: str,
    document_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    storage: ObjectStorage = Depends(provide_storage),
    vector_store: VectorStore = Depends(provide_vector_store),
) -> DocumentPermissionResponse:
    service = DocumentService(session, storage=storage, vector_store=vector_store)
    return await service.get_permissions(
        workspace_id=workspace_id, document_id=document_id, user_id=current_user.id
    )


@router.put("/{document_id}/permissions", response_model=DocumentPermissionResponse)
async def update_document_permissions(
    workspace_id: str,
    document_id: str,
    body: DocumentPermissionUpdateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    storage: ObjectStorage = Depends(provide_storage),
    vector_store: VectorStore = Depends(provide_vector_store),
) -> DocumentPermissionResponse:
    service = DocumentService(session, storage=storage, vector_store=vector_store)
    return await service.update_permissions(
        workspace_id=workspace_id,
        document_id=document_id,
        user_id=current_user.id,
        visibility=body.visibility,
        user_ids=body.user_ids,
    )


@router.post("/{document_id}/reprocess", response_model=DocumentResponse)
async def reprocess_document(
    workspace_id: str,
    document_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    storage: ObjectStorage = Depends(provide_storage),
    vector_store: VectorStore = Depends(provide_vector_store),
) -> DocumentResponse:
    settings = get_settings()
    embedder = provide_embedder() if settings.inline_ingestion else None
    service = DocumentService(
        session, storage=storage, vector_store=vector_store, embedder=embedder
    )
    return await service.reprocess_document(
        workspace_id=workspace_id, document_id=document_id, user_id=current_user.id
    )


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    workspace_id: str,
    document_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    storage: ObjectStorage = Depends(provide_storage),
    vector_store: VectorStore = Depends(provide_vector_store),
) -> None:
    service = DocumentService(session, storage=storage, vector_store=vector_store)
    await service.delete_document(
        workspace_id=workspace_id, document_id=document_id, user_id=current_user.id
    )
