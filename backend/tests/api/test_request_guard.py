"""Limits that must hold before a request body is read, and the global rate limit."""

from app.main import create_app
from app.search.embeddings import HashEmbedder
from tests.api.conftest import FakeQueue


def _app(settings, session_factory, **overrides):
    return create_app(settings.model_copy(update=overrides), session_factory=session_factory, queue=FakeQueue(),
                      embedder=HashEmbedder())


async def _call(app, headers, chunks=(b"",)):
    """Drive the ASGI app directly; report the status and how many body chunks it pulled."""
    pulled = 0
    pending = list(chunks)

    async def receive():
        nonlocal pulled
        if not pending:
            return {"type": "http.disconnect"}
        pulled += 1
        body = pending.pop(0)
        return {"type": "http.request", "body": body, "more_body": bool(pending)}

    sent = []

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
             "scheme": "http", "path": "/api/documents", "raw_path": b"/api/documents", "query_string": b"",
             "root_path": "", "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
             "client": ("127.0.0.1", 5000), "server": ("test", 80)}
    await app(scope, receive, send)
    return next(m["status"] for m in sent if m["type"] == "http.response.start"), pulled


async def test_missing_api_key_is_refused_before_the_body_is_read(settings, session_factory):
    app = _app(settings, session_factory)
    status, pulled = await _call(app, {"content-type": "multipart/form-data; boundary=x",
                                       "content-length": "50000000"}, [b"x" * 1000] * 3)
    assert (status, pulled) == (401, 0)


async def test_declared_oversized_body_is_refused_before_it_is_read(settings, session_factory):
    app = _app(settings, session_factory, max_request_mb=1)
    status, pulled = await _call(app, {"x-api-key": "test-key", "content-type": "multipart/form-data; boundary=x",
                                       "content-length": str(5 * 1024 * 1024)}, [b"x" * 1000] * 3)
    assert (status, pulled) == (413, 0)


async def test_undeclared_oversized_body_is_cut_off(settings, session_factory):
    app = _app(settings, session_factory, max_request_mb=0.01)  # about 10 KB
    head = (b'--x\r\nContent-Disposition: form-data; name="files"; filename="a.csv"\r\n'
            b"Content-Type: text/csv\r\n\r\n")
    status, pulled = await _call(app, {"x-api-key": "test-key", "content-type": "multipart/form-data; boundary=x",
                                       "transfer-encoding": "chunked"}, [head] + [b"x" * 4096] * 50)
    assert status == 413 and pulled < 10


async def test_default_rate_limit_applies_to_every_route(client):
    from app.security import DEFAULT_LIMIT

    limit = int(DEFAULT_LIMIT.split("/")[0])
    codes = [(await client.get("/api/documents", params={"page_size": 1})).status_code for _ in range(limit + 1)]
    assert codes[:limit] == [200] * limit and codes[-1] == 429
