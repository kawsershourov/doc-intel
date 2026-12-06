"""FastAPI dependencies resolved from app.state (so tests can inject fakes)."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.search.embeddings import Embedder, get_embedder


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        yield session


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_app_embedder(request: Request) -> Embedder:
    if request.app.state.embedder is None:
        request.app.state.embedder = get_embedder(request.app.state.settings)
    return request.app.state.embedder
