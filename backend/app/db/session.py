"""Async SQLAlchemy engine, session lifecycle and tenant RLS scoping."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import event, inspect, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings, get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def _is_sqlite_url(url: str) -> bool:
    return url.startswith("sqlite")


def get_engine(settings: Settings | None = None) -> AsyncEngine:
    """Return the process-wide async engine, creating it on first use."""
    global _engine
    if _engine is None:
        resolved = settings or get_settings()
        if _is_sqlite_url(resolved.database_url):
            _engine = create_async_engine(
                resolved.database_url,
                echo=resolved.database_echo,
            )

            @event.listens_for(_engine.sync_engine, "connect")
            def _enable_sqlite_fks(dbapi_connection: Any, _record: Any) -> None:
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()
        else:
            _engine = create_async_engine(
                resolved.database_url,
                echo=resolved.database_echo,
                pool_pre_ping=True,
                pool_size=resolved.database_pool_size,
                max_overflow=resolved.database_max_overflow,
                pool_recycle=1800,
            )
    return _engine


def get_session_factory(settings: Settings | None = None) -> async_sessionmaker[AsyncSession]:
    """Return the process-wide async session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(settings),
            expire_on_commit=False,
            class_=AsyncSession,
        )
    return _session_factory


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a transactional session."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        yield session


async def set_tenant_context(
    session: AsyncSession,
    workspace_id: uuid.UUID | None,
    user_id: uuid.UUID | None = None,
) -> None:
    """Bind transaction-scoped PostgreSQL RLS settings (OD-04)."""
    bind = session.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return
    if workspace_id is not None:
        await session.execute(
            text("SELECT set_config('app.current_workspace_id', :ws_id, true)"),
            {"ws_id": str(workspace_id)},
        )
    if user_id is not None:
        await session.execute(
            text("SELECT set_config('app.current_user_id', :usr_id, true)"),
            {"usr_id": str(user_id)},
        )


# Additive columns needed for existing local SQLite databases created before access control.
# PostgreSQL uses Alembic migration 0003_document_access_control.
_SQLITE_ADDITIVE_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "workspaces": [
        ("workspace_type", "VARCHAR(20) NOT NULL DEFAULT 'research'"),
    ],
    "documents": [
        ("owner_user_id", "VARCHAR(36)"),
        ("visibility", "VARCHAR(16) NOT NULL DEFAULT 'private'"),
    ],
    "export_artefacts": [
        ("created_by_user_id", "VARCHAR(36)"),
    ],
}


def _add_missing_sqlite_columns(sync_conn: Any) -> None:
    inspector = inspect(sync_conn)
    existing_tables = set(inspector.get_table_names())
    for table, columns in _SQLITE_ADDITIVE_COLUMNS.items():
        if table not in existing_tables:
            continue
        existing_cols = {col["name"] for col in inspector.get_columns(table)}
        for col_name, ddl in columns:
            if col_name not in existing_cols:
                sync_conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col_name} {ddl}"))


async def ensure_local_sqlite_schema(settings: Settings | None = None) -> None:
    """Create tables automatically when running locally against SQLite."""
    resolved = settings or get_settings()
    if not _is_sqlite_url(resolved.database_url):
        return
    from app.models.base import Base

    engine = get_engine(resolved)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_add_missing_sqlite_columns)


async def dispose_engine() -> None:
    """Release pooled connections during application shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


def engine_options() -> dict[str, Any]:
    """Diagnostic helper describing the configured pool without exposing secrets."""
    settings = get_settings()
    return {
        "pool_size": settings.database_pool_size,
        "max_overflow": settings.database_max_overflow,
        "echo": settings.database_echo,
        "driver": settings.database_url.split("://", 1)[0],
    }
