"""Workspace management and membership service."""

import re
import secrets

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.repositories.user_repo import UserRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.workspace import WorkspaceMemberResponse, WorkspaceResponse, WorkspaceRole
from app.services.access_service import AccessService


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-") or "workspace"
    return f"{base[:60]}-{secrets.token_hex(3)}"


class WorkspaceService:
    """Manages workspaces and member roles."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.workspace_repo = WorkspaceRepository(session)
        self.user_repo = UserRepository(session)
        self.access = AccessService(session)

    async def create_workspace(self, *, user_id: str, name: str) -> WorkspaceResponse:
        ws = await self.workspace_repo.create_workspace(
            name=name,
            slug=_slugify(name),
            owner_id=user_id,
        )
        await self.session.commit()
        return WorkspaceResponse(
            id=ws.id,
            name=ws.name,
            slug=ws.slug,
            role="owner",
            created_at=ws.created_at,
        )

    async def list_workspaces(
        self, *, user_id: str, limit: int = 50, offset: int = 0
    ) -> tuple[list[WorkspaceResponse], int]:
        rows, total = await self.workspace_repo.list_for_user(
            user_id, limit=limit, offset=offset
        )
        items = [
            WorkspaceResponse(
                id=ws.id,
                name=ws.name,
                slug=ws.slug,
                role=role,  # type: ignore[arg-type]
                created_at=ws.created_at,
            )
            for ws, role in rows
        ]
        return items, total

    async def get_workspace(self, *, workspace_id: str, user_id: str) -> WorkspaceResponse:
        found = await self.workspace_repo.get_workspace_for_user(workspace_id, user_id)
        if found is None:
            raise NotFoundError("Workspace not found.")
        ws, role = found
        return WorkspaceResponse(
            id=ws.id,
            name=ws.name,
            slug=ws.slug,
            role=role,  # type: ignore[arg-type]
            created_at=ws.created_at,
        )

    async def list_members(
        self, *, workspace_id: str, user_id: str, limit: int = 50, offset: int = 0
    ) -> tuple[list[WorkspaceMemberResponse], int]:
        await self.access.require_member(workspace_id, user_id)
        rows, total = await self.workspace_repo.list_members(
            workspace_id, limit=limit, offset=offset
        )
        items = [
            WorkspaceMemberResponse(
                user_id=user.id,
                email=user.email,
                full_name=user.full_name,
                role=member.role,  # type: ignore[arg-type]
                created_at=member.created_at,
            )
            for member, user in rows
        ]
        return items, total

    async def add_member(
        self, *, workspace_id: str, actor_user_id: str, email: str, role: WorkspaceRole
    ) -> WorkspaceMemberResponse:
        await self.access.require_member(workspace_id, actor_user_id, min_role="admin")
        target = await self.user_repo.get_by_email(email)
        if target is None:
            raise NotFoundError("User with that email was not found.")
        existing = await self.workspace_repo.get_member(workspace_id, target.id)
        if existing is not None:
            raise ConflictError("User is already a member of this workspace.")

        member = await self.workspace_repo.add_member(workspace_id, target.id, role)
        await self.session.commit()
        return WorkspaceMemberResponse(
            user_id=target.id,
            email=target.email,
            full_name=target.full_name,
            role=role,
            created_at=member.created_at,
        )

    async def update_member_role(
        self, *, workspace_id: str, actor_user_id: str, target_user_id: str, role: WorkspaceRole
    ) -> WorkspaceMemberResponse:
        await self.access.require_member(workspace_id, actor_user_id, min_role="owner")
        member = await self.workspace_repo.get_member(workspace_id, target_user_id)
        if member is None:
            raise NotFoundError("Workspace member not found.")
        target = await self.user_repo.get_by_id(target_user_id)
        if target is None:
            raise NotFoundError("Workspace member not found.")
        if member.role == "owner" and role != "owner":
            rows, _ = await self.workspace_repo.list_members(workspace_id, limit=200, offset=0)
            owner_count = sum(1 for m, _ in rows if m.role == "owner")
            if owner_count <= 1:
                raise ValidationAppError("Workspace must retain at least one owner.")
        member.role = role
        await self.session.commit()
        return WorkspaceMemberResponse(
            user_id=target.id,
            email=target.email,
            full_name=target.full_name,
            role=role,
            created_at=member.created_at,
        )

    async def remove_member(
        self, *, workspace_id: str, actor_user_id: str, target_user_id: str
    ) -> None:
        await self.access.require_member(workspace_id, actor_user_id, min_role="admin")
        member = await self.workspace_repo.get_member(workspace_id, target_user_id)
        if member is None:
            raise NotFoundError("Workspace member not found.")
        if member.role == "owner":
            rows, _ = await self.workspace_repo.list_members(workspace_id, limit=200, offset=0)
            owner_count = sum(1 for m, _ in rows if m.role == "owner")
            if owner_count <= 1:
                raise ValidationAppError("Cannot remove the sole workspace owner.")
        await self.workspace_repo.remove_member(member)
        await self.session.commit()
