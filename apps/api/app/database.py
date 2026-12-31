"""Async SQLAlchemy 2 engine, session factory, and Postgres RLS tenant context."""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.settings import Settings, get_settings


class Base(DeclarativeBase):
    """Declarative base for all SQLAlchemy ORM models."""


def create_engine_from_settings(settings: Settings | None = None) -> AsyncEngine:
    """Create an async SQLAlchemy engine configured for PostgreSQL 16."""
    cfg = settings or get_settings()
    return create_async_engine(
        cfg.database_url,
        echo=cfg.debug,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an async session factory bound to the given engine."""
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


async def set_tenant_context(session: AsyncSession, tenant_id: UUID) -> None:
    """Bind transaction-local Postgres RLS setting `app.tenant_context` safely.

    Uses `set_config(..., is_local => true)` with a validated UUID parameter
    so the tenant scope never leaks across pooled connections and cannot be injected.
    """
    if not isinstance(tenant_id, UUID):
        raise TypeError("tenant_id must be a UUID instance")
    await session.execute(text("SELECT set_config('app.platform_bypass', 'false', true)"))
    await session.execute(
        text("SELECT set_config('app.tenant_context', :tenant_id, true)"),
        {"tenant_id": str(tenant_id)},
    )


async def set_user_context(session: AsyncSession, user_id: UUID) -> None:
    """Bind transaction-local Postgres RLS setting `app.user_context` safely."""
    if not isinstance(user_id, UUID):
        raise TypeError("user_id must be a UUID instance")
    await session.execute(
        text("SELECT set_config('app.user_context', :user_id, true)"),
        {"user_id": str(user_id)},
    )


async def clear_tenant_context(session: AsyncSession) -> None:
    """Reset transaction-local `app.tenant_context` and `app.user_context`."""
    await session.execute(text("SELECT set_config('app.tenant_context', '', true)"))
    await session.execute(text("SELECT set_config('app.user_context', '', true)"))


async def set_platform_bypass(session: AsyncSession, enabled: bool = True) -> None:
    """Set transaction-local `app.platform_bypass` for platform-admin or cross-tenant ops."""
    await session.execute(
        text("SELECT set_config('app.platform_bypass', :val, true)"),
        {"val": "true" if enabled else "false"},
    )


async def get_db_session(
    factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Yield a transactional async DB session from the shared app-lifespan factory."""
    async with factory() as session:
        yield session
