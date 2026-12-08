"""Usage analytics repository."""

from datetime import UTC, date, datetime, time
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document, UsageEvent, User


class UsageRepository:
    """Records and aggregates workspace usage analytics."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def record_event(
        self,
        *,
        workspace_id: str,
        user_id: str | None,
        event_type: str,
        document_id: str | None = None,
        conversation_id: str | None = None,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        model_name: str | None = None,
        latency_ms: int = 0,
        metadata: dict[str, Any] | None = None,
    ) -> UsageEvent:
        event = UsageEvent(
            workspace_id=workspace_id,
            user_id=user_id,
            event_type=event_type,
            document_id=document_id,
            conversation_id=conversation_id,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            model_name=model_name,
            latency_ms=latency_ms,
            metadata_json=metadata or {},
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def get_workspace_analytics(
        self,
        workspace_id: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> dict[str, Any]:
        filters = [UsageEvent.workspace_id == workspace_id]
        if start_date is not None:
            filters.append(
                UsageEvent.created_at >= datetime.combine(start_date, time.min, tzinfo=UTC)
            )
        if end_date is not None:
            filters.append(
                UsageEvent.created_at <= datetime.combine(end_date, time.max, tzinfo=UTC)
            )

        events = list(
            (await self.session.execute(select(UsageEvent).where(*filters))).scalars().all()
        )

        total_queries = 0
        total_uploads = 0
        total_searches = 0
        total_prompt_tokens = 0
        total_completion_tokens = 0
        latencies: list[int] = []
        active_user_ids: set[str] = set()
        daily_map: dict[str, dict[str, int]] = {}
        user_stats: dict[str, dict[str, int]] = {}

        for ev in events:
            day_key = ev.created_at.astimezone(UTC).date().isoformat()
            day_bucket = daily_map.setdefault(day_key, {"queries": 0, "uploads": 0, "tokens": 0})
            if ev.user_id:
                active_user_ids.add(ev.user_id)
                u_bucket = user_stats.setdefault(
                    ev.user_id, {"query_count": 0, "upload_count": 0, "total_tokens": 0}
                )
            else:
                u_bucket = None

            if ev.event_type == "query":
                total_queries += 1
                day_bucket["queries"] += 1
                if ev.latency_ms > 0:
                    latencies.append(ev.latency_ms)
                if u_bucket is not None:
                    u_bucket["query_count"] += 1
            elif ev.event_type == "upload":
                total_uploads += 1
                day_bucket["uploads"] += 1
                if u_bucket is not None:
                    u_bucket["upload_count"] += 1
            elif ev.event_type == "search":
                total_searches += 1

            total_prompt_tokens += ev.prompt_tokens
            total_completion_tokens += ev.completion_tokens
            day_bucket["tokens"] += ev.total_tokens
            if u_bucket is not None:
                u_bucket["total_tokens"] += ev.total_tokens

        doc_counts_stmt = (
            select(Document.status, func.count(Document.id))
            .where(Document.workspace_id == workspace_id)
            .group_by(Document.status)
        )
        doc_counts = {
            str(r[0]): int(r[1]) for r in (await self.session.execute(doc_counts_stmt)).all()
        }

        top_users: list[dict[str, Any]] = []
        if user_stats:
            users_stmt = select(User).where(User.id.in_(list(user_stats.keys())))
            users_by_id = {
                u.id: u for u in (await self.session.execute(users_stmt)).scalars().all()
            }
            for uid, stats in sorted(
                user_stats.items(),
                key=lambda item: (item[1]["query_count"], item[1]["total_tokens"]),
                reverse=True,
            )[:10]:
                user = users_by_id.get(uid)
                if user is None:
                    continue
                top_users.append(
                    {
                        "user_id": uid,
                        "email": user.email,
                        "full_name": user.full_name,
                        "query_count": stats["query_count"],
                        "upload_count": stats["upload_count"],
                        "total_tokens": stats["total_tokens"],
                    }
                )

        daily_series = [
            {"day": day, **vals} for day, vals in sorted(daily_map.items(), key=lambda x: x[0])
        ]
        avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

        return {
            "total_queries": total_queries,
            "total_uploads": total_uploads,
            "total_searches": total_searches,
            "total_prompt_tokens": total_prompt_tokens,
            "total_completion_tokens": total_completion_tokens,
            "total_tokens": total_prompt_tokens + total_completion_tokens,
            "active_users": len(active_user_ids),
            "documents_ready": doc_counts.get("ready", 0),
            "documents_failed": doc_counts.get("failed", 0),
            "avg_query_latency_ms": avg_latency,
            "daily_series": daily_series,
            "top_users": top_users,
        }
