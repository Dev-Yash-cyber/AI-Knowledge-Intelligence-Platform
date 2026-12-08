"""Async SQLAlchemy engine and session factory with Neon/PostgreSQL SSL URL normalization."""

from collections.abc import AsyncGenerator
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None
_tables_ensured: bool = False


def normalize_async_database_url(raw_url: str) -> tuple[str, dict[str, Any]]:
    """Normalize postgres:// or postgresql:// URLs and extract asyncpg SSL options."""
    if raw_url.startswith("sqlite"):
        return raw_url, {}

    url = raw_url
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    parsed = urlparse(url)
    query = parse_qs(parsed.query, keep_blank_values=True)
    connect_args: dict[str, Any] = {}

    ssl_modes = query.pop("sslmode", [])
    query.pop("channel_binding", None)
    if ssl_modes and ssl_modes[0] in {"require", "verify-ca", "verify-full"}:
        connect_args["ssl"] = "require"

    clean_query = urlencode({k: v[0] for k, v in query.items()})
    normalized = urlunparse(parsed._replace(query=clean_query))
    return normalized, connect_args


def get_engine() -> AsyncEngine:
    """Lazily initialize async SQLAlchemy engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        db_url, connect_args = normalize_async_database_url(settings.effective_database_url)
        is_sqlite = db_url.startswith("sqlite")
        kwargs: dict[str, object] = {"echo": settings.debug}
        if connect_args:
            kwargs["connect_args"] = connect_args
        if not is_sqlite:
            kwargs["pool_size"] = settings.database_pool_size
            kwargs["max_overflow"] = settings.database_max_overflow
            kwargs["pool_pre_ping"] = True
        _engine = create_async_engine(db_url, **kwargs)
        if is_sqlite:
            @event.listens_for(_engine.sync_engine, "connect")
            def _set_sqlite_pragmas(dbapi_conn: object, _record: object) -> None:
                cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA busy_timeout=5000")
                cursor.close()
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Lazily initialize async session maker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _session_factory


def reset_db_engine() -> None:
    """Reset cached engine/sessionmaker (used in tests when overriding settings)."""
    global _engine, _session_factory, _tables_ensured
    _engine = None
    _session_factory = None
    _tables_ensured = False


async def ensure_tables_created() -> None:
    """Idempotently create database tables when AUTO_CREATE_TABLES=true."""
    global _tables_ensured
    if _tables_ensured:
        return
    settings = get_settings()
    if not settings.auto_create_tables:
        _tables_ensured = True
        return
    from app.db import models as _models  # noqa: F401
    from app.db.base import Base

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    _tables_ensured = True


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async DB session."""
    try:
        await ensure_tables_created()
    except Exception:
        pass
    factory = get_session_factory()
    async with factory() as session:
        yield session
