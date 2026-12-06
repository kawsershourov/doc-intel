from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.extraction.providers.heuristic import HeuristicProvider
from app.main import create_app
from app.search.embeddings import HashEmbedder
from app.services.pipeline_service import run_pipeline


class FakeQueue:
    def __init__(self):
        self.jobs: list[tuple[str, tuple]] = []

    async def enqueue_job(self, fn, *args, _job_id=None):
        self.jobs.append((fn, args))
        return object()

    async def ping(self):
        return True


@pytest.fixture
async def client(settings, session_factory, db_session):
    from app.security import limiter

    limiter.reset()  # the limiter is a process-wide singleton; isolate rate-limit counts per test
    queue = FakeQueue()
    app = create_app(settings, session_factory=session_factory, queue=queue, embedder=HashEmbedder())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test",
                           headers={"X-API-Key": "test-key"}) as c:
        c.queue = queue  # type: ignore[attr-defined]
        c.app = app  # type: ignore[attr-defined]
        yield c


@pytest.fixture
def process(db_session, settings):
    """Run the pipeline inline for a document id (stand-in for the worker)."""

    async def _run(doc_id):
        import uuid

        await run_pipeline(db_session, uuid.UUID(str(doc_id)), settings=settings, provider=HeuristicProvider(),
                           embedder=HashEmbedder())

    return _run
