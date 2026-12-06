"""arq background worker: OCR + AI extraction run here, never in the API process.

Run: arq app.worker.tasks.WorkerSettings
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, ClassVar

from arq.connections import RedisSettings
from arq.cron import cron
from arq.worker import Retry
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import get_settings
from app.db.session import make_engine
from app.extraction.providers.base import get_provider
from app.search.embeddings import get_embedder
from app.services.pipeline_service import fail_stale_documents, run_pipeline

log = logging.getLogger(__name__)
MAX_TRIES = 3


async def process_document(ctx: dict[str, Any], document_id: str) -> str:
    doc_id = uuid.UUID(document_id)
    async with ctx["session_factory"]() as session:
        try:
            await run_pipeline(session, doc_id, settings=ctx["settings"], provider=ctx["provider"],
                               embedder=ctx["embedder"])
        except Exception as exc:  # unexpected (non-ProcessingError): already recorded as INTERNAL_ERROR
            job_try = ctx.get("job_try", 1)
            if job_try < MAX_TRIES:
                log.warning("document %s attempt %d failed (%s); retrying", document_id, job_try, exc)
                raise Retry(defer=5 * job_try) from exc
            log.error("document %s failed after %d attempts: %s", document_id, job_try, exc)
            return "failed"
        from app.db.models import Document

        doc = await session.get(Document, doc_id, populate_existing=True)
        return doc.status if doc else "missing"


async def enqueue_document(redis: Any, document_id: uuid.UUID) -> str:
    job_id = f"doc:{document_id}:{uuid.uuid4().hex[:8]}"
    await redis.enqueue_job("process_document", str(document_id), _job_id=job_id)
    return job_id


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    ctx["settings"] = settings
    ctx["engine"] = engine
    ctx["session_factory"] = async_sessionmaker(engine, expire_on_commit=False)
    ctx["provider"] = get_provider(settings)
    ctx["embedder"] = get_embedder(settings)
    ctx["embedder"].embed(["warm-up"])
    await sweep_stale_documents(ctx)  # documents orphaned by a crashed worker
    log.info("worker ready: provider=%s embedding=%s", ctx["provider"].name, settings.embedding_backend)


async def sweep_stale_documents(ctx: dict[str, Any]) -> int:
    """Fail documents a stopped worker left in 'processing'; runs at startup and every 10 minutes."""
    async with ctx["session_factory"]() as session:
        lost = await fail_stale_documents(session, older_than_s=ctx["settings"].stale_processing_s)
    if lost:
        log.warning("marked %d document(s) left in 'processing' by a stopped worker as failed", lost)
    return lost


async def shutdown(ctx: dict[str, Any]) -> None:
    if "engine" in ctx:
        await ctx["engine"].dispose()


class WorkerSettings:
    functions: ClassVar = [process_document]
    cron_jobs: ClassVar = [cron(sweep_stale_documents, minute=set(range(0, 60, 10)), run_at_startup=False)]
    on_startup = startup
    on_shutdown = shutdown
    max_jobs = 4
    job_timeout = 3600
    max_tries = MAX_TRIES
    retry_jobs = True
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
