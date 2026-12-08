"""Admin usage analytics schemas."""

from datetime import date, datetime

from pydantic import BaseModel


class DailyUsagePoint(BaseModel):
    day: str
    queries: int
    uploads: int
    tokens: int


class TopUserUsage(BaseModel):
    user_id: str
    email: str
    full_name: str
    query_count: int
    upload_count: int
    total_tokens: int


class AdminAnalyticsResponse(BaseModel):
    workspace_id: str
    start_date: date | None
    end_date: date | None
    total_queries: int
    total_uploads: int
    total_searches: int
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    active_users: int
    documents_ready: int
    documents_failed: int
    avg_query_latency_ms: float
    daily_series: list[DailyUsagePoint]
    top_users: list[TopUserUsage]
    generated_at: datetime
