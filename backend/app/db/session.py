"""Async engine / session factory and the FastAPI session dependency."""

from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings


def make_engine(url: str) -> AsyncEngine:
    return create_async_engine(url, pool_size=10, max_overflow=20, pool_pre_ping=True)


@lru_cache
def _default_factory() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(make_engine(get_settings().database_url), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with _default_factory()() as session:
        yield session
