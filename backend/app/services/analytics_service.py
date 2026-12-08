"""Admin usage analytics service."""

from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utc_now
from app.repositories.usage_repo import UsageRepository
from app.schemas.admin import AdminAnalyticsResponse, DailyUsagePoint, TopUserUsage
from app.services.access_service import AccessService


class AnalyticsService:
    """Provides admin-only workspace usage metrics."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.access = AccessService(session)
        self.usage_repo = UsageRepository(session)

    async def get_workspace_analytics(
        self,
        *,
        workspace_id: str,
        user_id: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> AdminAnalyticsResponse:
        await self.access.require_member(workspace_id, user_id, min_role="admin")
        raw = await self.usage_repo.get_workspace_analytics(
            workspace_id, start_date=start_date, end_date=end_date
        )
        return AdminAnalyticsResponse(
            workspace_id=workspace_id,
            start_date=start_date,
            end_date=end_date,
            total_queries=raw["total_queries"],
            total_uploads=raw["total_uploads"],
            total_searches=raw["total_searches"],
            total_prompt_tokens=raw["total_prompt_tokens"],
            total_completion_tokens=raw["total_completion_tokens"],
            total_tokens=raw["total_tokens"],
            active_users=raw["active_users"],
            documents_ready=raw["documents_ready"],
            documents_failed=raw["documents_failed"],
            avg_query_latency_ms=raw["avg_query_latency_ms"],
            daily_series=[DailyUsagePoint(**pt) for pt in raw["daily_series"]],
            top_users=[TopUserUsage(**u) for u in raw["top_users"]],
            generated_at=utc_now(),
        )
