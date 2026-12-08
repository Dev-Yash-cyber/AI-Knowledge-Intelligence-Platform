"""Workspace and workspace member routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db_session
from app.schemas.common import PageMeta, PaginatedResponse
from app.schemas.workspace import (
    WorkspaceCreateRequest,
    WorkspaceMemberAddRequest,
    WorkspaceMemberResponse,
    WorkspaceMemberUpdateRequest,
    WorkspaceResponse,
)
from app.services.workspace_service import WorkspaceService

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


@router.post("", response_model=WorkspaceResponse, status_code=201)
async def create_workspace(
    body: WorkspaceCreateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> WorkspaceResponse:
    return await WorkspaceService(session).create_workspace(
        user_id=current_user.id, name=body.name
    )


@router.get("", response_model=PaginatedResponse[WorkspaceResponse])
async def list_workspaces(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedResponse[WorkspaceResponse]:
    items, total = await WorkspaceService(session).list_workspaces(
        user_id=current_user.id, limit=limit, offset=offset
    )
    return PaginatedResponse(items=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> WorkspaceResponse:
    return await WorkspaceService(session).get_workspace(
        workspace_id=workspace_id, user_id=current_user.id
    )


@router.get("/{workspace_id}/members", response_model=PaginatedResponse[WorkspaceMemberResponse])
async def list_workspace_members(
    workspace_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedResponse[WorkspaceMemberResponse]:
    items, total = await WorkspaceService(session).list_members(
        workspace_id=workspace_id, user_id=current_user.id, limit=limit, offset=offset
    )
    return PaginatedResponse(items=items, meta=PageMeta(total=total, limit=limit, offset=offset))


@router.post("/{workspace_id}/members", response_model=WorkspaceMemberResponse, status_code=201)
async def add_workspace_member(
    workspace_id: str,
    body: WorkspaceMemberAddRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> WorkspaceMemberResponse:
    return await WorkspaceService(session).add_member(
        workspace_id=workspace_id,
        actor_user_id=current_user.id,
        email=body.email,
        role=body.role,
    )


@router.patch(
    "/{workspace_id}/members/{member_user_id}", response_model=WorkspaceMemberResponse
)
async def update_workspace_member(
    workspace_id: str,
    member_user_id: str,
    body: WorkspaceMemberUpdateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> WorkspaceMemberResponse:
    return await WorkspaceService(session).update_member_role(
        workspace_id=workspace_id,
        actor_user_id=current_user.id,
        target_user_id=member_user_id,
        role=body.role,
    )


@router.delete("/{workspace_id}/members/{member_user_id}", status_code=204)
async def remove_workspace_member(
    workspace_id: str,
    member_user_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> None:
    await WorkspaceService(session).remove_member(
        workspace_id=workspace_id,
        actor_user_id=current_user.id,
        target_user_id=member_user_id,
    )
