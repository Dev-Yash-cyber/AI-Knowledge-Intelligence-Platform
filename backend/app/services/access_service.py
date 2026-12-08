"""Server-side authorization and AccessScope builder."""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, NotFoundError
from app.providers.vector.base import AccessScope
from app.repositories.document_repo import DocumentRepository
from app.repositories.workspace_repo import WorkspaceRepository

ROLE_RANK = {"member": 1, "admin": 2, "owner": 3}


@dataclass(frozen=True, slots=True)
class WorkspaceContext:
    workspace_id: str
    user_id: str
    role: str


class AccessService:
    """Enforces workspace membership, role checks, and retrieval AccessScope."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.workspace_repo = WorkspaceRepository(session)
        self.document_repo = DocumentRepository(session)

    async def require_member(
        self, workspace_id: str, user_id: str, *, min_role: str | None = None
    ) -> WorkspaceContext:
        """Verify workspace membership; non-members always receive 404."""
        member = await self.workspace_repo.get_member(workspace_id, user_id)
        if member is None:
            raise NotFoundError("Workspace not found.")
        if min_role is not None and ROLE_RANK.get(member.role, 0) < ROLE_RANK.get(min_role, 99):
            raise ForbiddenError("Insufficient workspace permissions for this action.")
        return WorkspaceContext(workspace_id=workspace_id, user_id=user_id, role=member.role)

    async def build_access_scope(
        self,
        *,
        workspace_id: str,
        user_id: str,
        selected_document_ids: list[str] | None = None,
    ) -> AccessScope:
        """Compute AccessScope from PostgreSQL on every retrieval/RAG request."""
        await self.require_member(workspace_id, user_id)
        allowed_ids = await self.document_repo.get_permitted_ready_document_ids(
            workspace_id=workspace_id,
            user_id=user_id,
            candidate_document_ids=selected_document_ids,
        )
        return AccessScope(
            user_id=user_id,
            workspace_id=workspace_id,
            allowed_document_ids=tuple(allowed_ids),
        )
