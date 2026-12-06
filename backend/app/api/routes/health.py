from __future__ import annotations

from fastapi import APIRouter, Request
from sqlalchemy import text

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request):
    db_ok = queue_ok = False
    try:
        async with request.app.state.session_factory() as s:
            await s.execute(text("select 1"))
        db_ok = True
    except Exception:  # noqa: BLE001 - health must never raise
        pass
    try:
        queue_ok = bool(await request.app.state.queue.ping())
    except Exception:  # noqa: BLE001
        pass
    return {"status": "ok" if db_ok else "degraded", "database": db_ok, "queue": queue_ok}
