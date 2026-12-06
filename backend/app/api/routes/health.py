from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from sqlalchemy import text

router = APIRouter(tags=["health"])
log = logging.getLogger(__name__)


@router.get("/health")
async def health(request: Request):
    db_ok = queue_ok = False
    try:
        async with request.app.state.session_factory() as s:
            await s.execute(text("select 1"))
        db_ok = True
    except Exception as exc:  # health must never raise
        log.warning("health: database check failed: %s", exc)
    try:
        queue_ok = bool(await request.app.state.queue.ping())
    except Exception as exc:
        log.warning("health: queue check failed: %s", exc)
    return {"status": "ok" if db_ok else "degraded", "database": db_ok, "queue": queue_ok}
