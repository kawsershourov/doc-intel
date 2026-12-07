"""API-key authentication, rate limiting and security headers."""

from __future__ import annotations

import hmac
import json
from typing import Any

from fastapi import HTTPException, Request, status
from limits import parse
from slowapi import Limiter
from slowapi.util import get_remote_address

# Every /api route, per client address. Applied by RequestGuard, not by slowapi's middleware: FastAPI
# 0.165 nests included routers, so slowapi cannot find the route and would skip its default limits.
DEFAULT_LIMIT = "300/minute"
UPLOAD_LIMIT = "30/minute"  # the upload route's own, stricter limit (slowapi decorator)
limiter = Limiter(key_func=get_remote_address)
_DEFAULT = parse(DEFAULT_LIMIT)


async def require_api_key(request: Request) -> None:
    expected = request.app.state.settings.api_key
    if not _key_ok(request.headers.get("x-api-key", ""), expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing API key.",
                            headers={"WWW-Authenticate": "ApiKey"})


def _key_ok(supplied: str, expected: str) -> bool:
    return bool(supplied) and hmac.compare_digest(supplied.encode(), expected.encode())


class RequestGuard:
    """ASGI middleware that refuses a request before its body is read.

    FastAPI parses (and spools to disk) a multipart body before route dependencies run, so the API-key
    check and the size limit inside the route come too late to stop an anonymous or oversized upload.
    Here an /api request over the default rate limit gets 429, one without a valid key gets 401, one
    whose declared Content-Length exceeds the limit gets 413, and a body without a declared length is
    cut off at the limit with 413.
    """

    def __init__(self, app: Any, *, api_key: str, max_body_bytes: int, open_paths: tuple[str, ...] = ()):
        self.app = app
        self.api_key = api_key
        self.max_body_bytes = max_body_bytes
        self.open_paths = open_paths

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope["type"] != "http" or not path.startswith("/api/") or scope["method"] == "OPTIONS" \
                or path in self.open_paths:
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        client = (scope.get("client") or ("unknown",))[0]
        if not limiter.limiter.hit(_DEFAULT, "api-default", client):
            return await _reply(send, 429, f"Rate limit exceeded: {DEFAULT_LIMIT}.", {"retry-after": "60"})
        if not _key_ok(headers.get("x-api-key", ""), self.api_key):
            return await _reply(send, 401, "Invalid or missing API key.", {"www-authenticate": "ApiKey"})
        declared = headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > self.max_body_bytes:
            return await _reply(send, 413, self._too_large())

        received = 0
        exceeded = False
        started = False

        async def counted_receive():
            nonlocal received, exceeded
            if exceeded:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_body_bytes:
                    exceeded = True
                    return {"type": "http.disconnect"}  # stop reading; the response is replaced below
            return message

        async def guarded_send(message):
            nonlocal started
            if exceeded:
                return  # whatever the app answers to a truncated body, the client gets the 413
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, counted_receive, guarded_send)
        except Exception:
            if not exceeded:
                raise
        if exceeded and not started:
            await _reply(send, 413, self._too_large())

    def _too_large(self) -> str:
        return f"Request body exceeds {self.max_body_bytes // (1024 * 1024)} MB."


async def _reply(send, code: int, detail: str, extra: dict[str, str] | None = None) -> None:
    body = json.dumps({"detail": detail}).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    headers += [(k.encode(), v.encode()) for k, v in (extra or {}).items()]
    await send({"type": "http.response.start", "status": code, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def security_headers(cors_origins: list[str]) -> dict[str, str]:
    ancestors = " ".join(["'self'", *cors_origins])
    return {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": f"frame-ancestors {ancestors}",
        "Cache-Control": "no-store",
    }
