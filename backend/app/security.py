"""API-key authentication, rate limiting and security headers."""

from __future__ import annotations

import hmac

from fastapi import HTTPException, Request, status
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address, default_limits=["300/minute"])
UPLOAD_LIMIT = "30/minute"


async def require_api_key(request: Request) -> None:
    expected = request.app.state.settings.api_key
    supplied = request.headers.get("x-api-key", "")
    if not supplied or not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing API key.",
                            headers={"WWW-Authenticate": "ApiKey"})


def security_headers(cors_origins: list[str]) -> dict[str, str]:
    ancestors = " ".join(["'self'", *cors_origins])
    return {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": f"frame-ancestors {ancestors}",
        "Cache-Control": "no-store",
    }
