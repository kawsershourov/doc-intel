import pytest
from arq.worker import Retry

from app.extraction.providers.heuristic import HeuristicProvider
from app.search.embeddings import HashEmbedder
from app.worker import tasks
from tests.fixtures.db import create_document
from tests.fixtures.factory import make_invoice, make_invoice_pdf


def _ctx(session_factory, settings, job_try=1):
    return {"session_factory": session_factory, "settings": settings, "provider": HeuristicProvider(),
            "embedder": HashEmbedder(), "job_try": job_try}


async def test_process_document_task_runs_pipeline(db_session, session_factory, settings, tmp_path):
    doc = await create_document(db_session, make_invoice_pdf(tmp_path / "w.pdf", [make_invoice(1)]))
    status = await tasks.process_document(_ctx(session_factory, settings), str(doc.id))
    assert status == "completed"
    await db_session.refresh(doc)
    assert doc.status == "completed"


async def test_unexpected_error_is_retried_then_gives_up(db_session, session_factory, settings, tmp_path,
                                                         monkeypatch):
    doc = await create_document(db_session, make_invoice_pdf(tmp_path / "e.pdf", [make_invoice(2)]))

    async def boom(*a, **k):
        raise RuntimeError("worker crashed")

    monkeypatch.setattr(tasks, "run_pipeline", boom)
    with pytest.raises(Retry):
        await tasks.process_document(_ctx(session_factory, settings, job_try=1), str(doc.id))
    status = await tasks.process_document(_ctx(session_factory, settings, job_try=tasks.MAX_TRIES), str(doc.id))
    assert status == "failed"


async def test_worker_startup_builds_context(settings, monkeypatch):
    monkeypatch.setattr(tasks, "get_settings", lambda: settings)
    ctx: dict = {}
    await tasks.startup(ctx)
    try:
        assert {"session_factory", "provider", "embedder", "settings"} <= ctx.keys()
        assert ctx["provider"].name == "heuristic"
    finally:
        await tasks.shutdown(ctx)


async def test_enqueue_document_uses_unique_job_ids():
    class FakeRedis:
        def __init__(self):
            self.calls = []

        async def enqueue_job(self, fn, *args, _job_id=None):
            self.calls.append((fn, args, _job_id))
            return object()

    import uuid

    r, doc_id = FakeRedis(), uuid.uuid4()
    a = await tasks.enqueue_document(r, doc_id)
    b = await tasks.enqueue_document(r, doc_id)
    assert a != b and r.calls[0][:2] == ("process_document", (str(doc_id),))
    assert WorkerFunctionsRegistered()


def WorkerFunctionsRegistered() -> bool:
    return tasks.process_document in tasks.WorkerSettings.functions


async def test_worker_startup_fails_documents_lost_in_a_crash(settings, monkeypatch, db_session, tmp_path):
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import update

    from app.db.models import Document
    from tests.fixtures.db import create_document
    from tests.fixtures.factory import make_invoice, make_invoice_pdf

    doc = await create_document(db_session, make_invoice_pdf(tmp_path / "x.pdf", [make_invoice(1)]))
    await db_session.execute(update(Document).values(status="processing",
                                                     updated_at=datetime.now(UTC) - timedelta(hours=2)))
    await db_session.commit()
    monkeypatch.setattr(tasks, "get_settings", lambda: settings)
    ctx: dict = {}
    await tasks.startup(ctx)
    try:
        await db_session.refresh(doc)
        assert (doc.status, doc.error_code) == ("failed", "WORKER_LOST")
    finally:
        await tasks.shutdown(ctx)


async def test_periodic_sweep_is_scheduled_and_fails_stale_documents(settings, db_session, tmp_path, session_factory):
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import update

    from app.db.models import Document
    from tests.fixtures.db import create_document
    from tests.fixtures.factory import make_invoice, make_invoice_pdf

    assert any(c.coroutine is tasks.sweep_stale_documents for c in tasks.WorkerSettings.cron_jobs)
    doc = await create_document(db_session, make_invoice_pdf(tmp_path / "y.pdf", [make_invoice(1)]))
    await db_session.execute(update(Document).values(status="processing",
                                                     updated_at=datetime.now(UTC) - timedelta(hours=2)))
    await db_session.commit()
    assert await tasks.sweep_stale_documents({"settings": settings, "session_factory": session_factory}) == 1
    await db_session.refresh(doc)
    assert doc.error_code == "WORKER_LOST"
