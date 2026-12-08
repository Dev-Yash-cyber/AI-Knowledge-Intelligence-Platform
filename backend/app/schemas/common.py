"""Shared pagination and common response schemas."""

from pydantic import BaseModel, Field


class PageMeta(BaseModel):
    """Pagination metadata returned on list endpoints."""

    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class PaginatedResponse[T](BaseModel):
    """Generic paginated list response."""

    items: list[T]
    meta: PageMeta


class MessageResponse(BaseModel):
    """Simple confirmation payload."""

    message: str


class HealthResponse(BaseModel):
    """Liveness response."""

    status: str
    service: str
    version: str


class ReadinessResponse(BaseModel):
    """Readiness probe reporting dependency health."""

    status: str
    database: str
    vector_store: str
    storage: str
