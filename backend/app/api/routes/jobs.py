"""Reprocessing (single document and all failed jobs) and operational metrics."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.api.routes.documents import document_out, load_document
from app.db.models import Correction, Document, Invoice, ProcessingEvent
from app.services.pipeline_service import fail_stale_documents
from app.worker.tasks import enqueue_document

router = APIRouter(tags=["jobs"])


def _requeue(doc: Document) -> None:
    doc.status, doc.error_code, doc.error_message = "queued", None, None
    doc.processed_pages, doc.completed_at = 0, None


@router.post("/documents/{doc_id}/reprocess", status_code=202)
async def reprocess_document(request: Request, doc_id: uuid.UUID, force: bool = False,
                             session: AsyncSession = Depends(get_db)):
    """Queue the document again. Reprocessing replaces its invoices, so it is refused while reviewers'
    corrections exist unless `force=true` (which discards them along with their audit trail)."""
    await fail_stale_documents(session, older_than_s=request.app.state.settings.stale_processing_s)
    doc = await load_document(session, doc_id)
    if doc.status == "processing":
        raise HTTPException(409, "Document is being processed right now.")
    if not force:
        corrected = (await session.execute(
            select(func.count()).select_from(Correction).join(Invoice, Invoice.id == Correction.invoice_id)
            .where(Invoice.document_id == doc.id))).scalar_one()
        if corrected:
            raise HTTPException(409, f"This document has {corrected} manual correction(s). Reprocessing would "
                                     "discard them and their history; repeat with force=true to proceed.")
    _requeue(doc)
    await session.commit()
    await session.refresh(doc)
    await enqueue_document(request.app.state.queue, doc.id)
    return JSONResponse(status_code=202, content=jsonable_encoder(document_out(doc)))


@router.post("/jobs/reprocess-failed")
async def reprocess_failed(request: Request, session: AsyncSession = Depends(get_db)):
    await fail_stale_documents(session, older_than_s=request.app.state.settings.stale_processing_s)
    docs = (await session.execute(select(Document).where(Document.status == "failed"))).scalars().all()
    for doc in docs:
        _requeue(doc)
    await session.commit()
    for doc in docs:
        await enqueue_document(request.app.state.queue, doc.id)
    return {"requeued": len(docs)}


@router.get("/metrics")
async def metrics(session: AsyncSession = Depends(get_db)):
    by_status = dict((await session.execute(select(Document.status, func.count()).group_by(Document.status))).all())
    done, failed = by_status.get("completed", 0), by_status.get("failed", 0)
    finished = done + failed
    inv_total, inv_review = (await session.execute(
        select(func.count(), func.count().filter(Invoice.needs_review.is_(True))))).one()
    stage_rows = (await session.execute(
        select(ProcessingEvent.stage, func.avg(ProcessingEvent.duration_ms), func.count())
        .where(ProcessingEvent.status == "succeeded").group_by(ProcessingEvent.stage))).all()
    pages = (await session.execute(select(func.coalesce(func.sum(Document.page_count), 0))
                                   .where(Document.status == "completed"))).scalar_one()
    return {
        "documents": {
            "total": sum(by_status.values()), "by_status": by_status,
            "success_rate": round(done / finished, 4) if finished else None,
            "failure_rate": round(failed / finished, 4) if finished else None,
            "pages_processed": int(pages),
        },
        "invoices": {"total": inv_total, "needs_review": inv_review},
        "stage_avg_ms": {stage: round(float(avg), 1) for stage, avg, _ in stage_rows},
    }
