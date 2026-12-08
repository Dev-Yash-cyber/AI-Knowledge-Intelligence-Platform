"""Workspace and workspace membership repository."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User, Workspace, WorkspaceMember


class WorkspaceRepository:
    """Data access for workspaces and member roles."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_workspace(self, *, name: str, slug: str, owner_id: str) -> Workspace:
        workspace = Workspace(name=name.strip(), slug=slug, created_by=owner_id)
        self.session.add(workspace)
        await self.session.flush()
        membership = WorkspaceMember(
            workspace_id=workspace.id,
            user_id=owner_id,
            role="owner",
        )
        self.session.add(membership)
        await self.session.flush()
        return workspace

    async def get_by_slug(self, slug: str) -> Workspace | None:
        result = await self.session.execute(select(Workspace).where(Workspace.slug == slug))
        return result.scalar_one_or_none()

    async def get_member(self, workspace_id: str, user_id: str) -> WorkspaceMember | None:
        result = await self.session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self, user_id: str, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[tuple[Workspace, str]], int]:
        count_stmt = (
            select(func.count())
            .select_from(WorkspaceMember)
            .where(WorkspaceMember.user_id == user_id)
        )
        total = int((await self.session.execute(count_stmt)).scalar_one())

        stmt = (
            select(Workspace, WorkspaceMember.role)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(WorkspaceMember.user_id == user_id)
            .order_by(Workspace.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self.session.execute(stmt)).all()
        return [(row[0], str(row[1])) for row in rows], total

    async def get_workspace_for_user(
        self, workspace_id: str, user_id: str
    ) -> tuple[Workspace, str] | None:
        stmt = (
            select(Workspace, WorkspaceMember.role)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(Workspace.id == workspace_id, WorkspaceMember.user_id == user_id)
        )
        row = (await self.session.execute(stmt)).first()
        if row is None:
            return None
        return row[0], str(row[1])

    async def list_members(
        self, workspace_id: str, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[tuple[WorkspaceMember, User]], int]:
        count_stmt = (
            select(func.count())
            .select_from(WorkspaceMember)
            .where(WorkspaceMember.workspace_id == workspace_id)
        )
        total = int((await self.session.execute(count_stmt)).scalar_one())

        stmt = (
            select(WorkspaceMember, User)
            .join(User, User.id == WorkspaceMember.user_id)
            .where(WorkspaceMember.workspace_id == workspace_id)
            .order_by(WorkspaceMember.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self.session.execute(stmt)).all()
        return [(row[0], row[1]) for row in rows], total

    async def add_member(self, workspace_id: str, user_id: str, role: str) -> WorkspaceMember:
        member = WorkspaceMember(workspace_id=workspace_id, user_id=user_id, role=role)
        self.session.add(member)
        await self.session.flush()
        return member

    async def remove_member(self, member: WorkspaceMember) -> None:
        await self.session.delete(member)
        await self.session.flush()
