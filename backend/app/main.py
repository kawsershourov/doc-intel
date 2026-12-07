"""FastAPI application factory."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import Settings, get_settings
from app.db.session import make_engine
from app.security import RequestGuard, limiter, require_api_key, security_headers

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app(settings: Settings | None = None, *, session_factory: Any = None, queue: Any = None,
               embedder: Any = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = None
        if app.state.session_factory is None:
            engine = make_engine(settings.database_url)
            app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
        if app.state.queue is None:
            from arq import create_pool
            from arq.connections import RedisSettings

            app.state.queue = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        yield
        if engine is not None:
            await engine.dispose()

    app = FastAPI(title="Document Intelligence API", version="1.0.0", lifespan=lifespan,
                  description="Upload invoices (PDF, images, spreadsheets); extract, validate, search, reconcile.")
    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.queue = queue
    app.state.embedder = embedder
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_middleware(RequestGuard, api_key=settings.api_key, open_paths=("/api/health",),
                       max_body_bytes=int(settings.max_request_mb * 1024 * 1024))
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"],
                       allow_headers=["X-API-Key", "Content-Type"], allow_credentials=False)

    headers = security_headers(settings.cors_origins)

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        for k, v in headers.items():
            response.headers.setdefault(k, v)
        return response

    from app.api.routes import documents, health, invoices, jobs, reconciliation, search

    app.include_router(health.router, prefix="/api")
    protected = [Depends(require_api_key)]
    for module in (documents, invoices, jobs, search, reconciliation):
        app.include_router(module.router, prefix="/api", dependencies=protected)
    return app


app = create_app()
