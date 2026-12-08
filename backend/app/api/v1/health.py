"""Health and readiness probe endpoints."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import provide_storage, provide_vector_store
from app.db.session import get_db_session
from app.providers.storage.base import ObjectStorage
from app.providers.vector.base import VectorStore
from app.schemas.common import HealthResponse, ReadinessResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="ai-knowledge-intelligence-api",
        version="1.0.0",
    )


@router.get("/ready", response_model=ReadinessResponse)
async def readiness(
    response: Response,
    session: AsyncSession = Depends(get_db_session),
    vector_store: VectorStore = Depends(provide_vector_store),
    storage: ObjectStorage = Depends(provide_storage),
) -> ReadinessResponse:
    db_ok = False
    try:
        await session.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    vec_ok = await vector_store.healthcheck()
    storage_ok = await storage.healthcheck()
    all_ok = db_ok and vec_ok and storage_ok
    if not all_ok:
        response.status_code = 503

    return ReadinessResponse(
        status="ready" if all_ok else "degraded",
        database="ok" if db_ok else "unavailable",
        vector_store="ok" if vec_ok else "unavailable",
        storage="ok" if storage_ok else "unavailable",
    )
