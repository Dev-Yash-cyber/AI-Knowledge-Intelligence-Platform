"""Admin usage analytics routes."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db_session
from app.schemas.admin import AdminAnalyticsResponse
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/workspaces/{workspace_id}/admin", tags=["Admin"])


@router.get("/analytics", response_model=AdminAnalyticsResponse)
async def get_workspace_analytics(
    workspace_id: str,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> AdminAnalyticsResponse:
    return await AnalyticsService(session).get_workspace_analytics(
        workspace_id=workspace_id,
        user_id=current_user.id,
        start_date=start_date,
        end_date=end_date,
    )
