"""Document upload, listing, status, results and original-file download."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db
from app.api.schemas import (
    DocumentDetail,
    DocumentList,
    DocumentOut,
    DocumentResults,
    EventOut,
    InvoiceOut,
    RejectedFile,
    UploadResult,
)
from app.db.models import Document, Invoice
from app.security import UPLOAD_LIMIT, limiter
from app.services.documents import UploadRejected, invoice_counts, progress_of, store_upload
from app.worker.tasks import enqueue_document

router = APIRouter(prefix="/documents", tags=["documents"])

MEDIA_TYPES = {
    "pdf": "application/pdf", "png": "image/png", "jpeg": "image/jpeg", "tiff": "image/tiff",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "xls": "application/vnd.ms-excel", "csv": "text/csv",
}


def document_out(doc: Document, counts: tuple[int, int] = (0, 0)) -> DocumentOut:
    out = DocumentOut.model_validate(doc)
    out.progress = progress_of(doc)
    out.invoice_count, out.needs_review_count = counts
    return out


async def load_document(session: AsyncSession, doc_id: uuid.UUID) -> Document:
    doc = await session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "Document not found.")
    return doc


@router.post("", status_code=202, response_model=UploadResult)
@limiter.limit(UPLOAD_LIMIT)
async def upload_documents(request: Request, files: list[UploadFile] = File(...),
                           session: AsyncSession = Depends(get_db)):
    settings = request.app.state.settings
    if len(files) > settings.max_files_per_request:
        raise HTTPException(400, f"At most {settings.max_files_per_request} files per request.")
    accepted: list[Document] = []
    rejected: list[RejectedFile] = []
    for f in files:
        try:
            accepted.append(await store_upload(session, f, settings))
        except UploadRejected as exc:
            rejected.append(RejectedFile(filename=exc.filename, code=exc.code, message=exc.message))
    await session.commit()
    for doc in accepted:
        await enqueue_document(request.app.state.queue, doc.id)
    result = UploadResult(documents=[document_out(d) for d in accepted], rejected=rejected)
    return JSONResponse(status_code=202 if accepted else 422, content=jsonable_encoder(result))


@router.get("", response_model=DocumentList)
async def list_documents(status: str | None = None, needs_review: bool | None = None,
                         q: str | None = Query(None, max_length=200), page: int = Query(1, ge=1),
                         page_size: int = Query(25, ge=1, le=200), session: AsyncSession = Depends(get_db)):
    stmt = select(Document)
    if status:
        stmt = stmt.where(Document.status == status)
    if q:
        stmt = stmt.where(Document.filename.ilike(f"%{q.replace('%', r'\%').replace('_', r'\_')}%", escape="\\"))
    if needs_review is not None:
        flagged = exists().where(Invoice.document_id == Document.id, Invoice.needs_review.is_(True))
        stmt = stmt.where(flagged if needs_review else ~flagged)
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    docs = (await session.execute(stmt.order_by(Document.created_at.desc(), Document.id)
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    counts = await invoice_counts(session, [d.id for d in docs])
    return DocumentList(items=[document_out(d, counts.get(d.id, (0, 0))) for d in docs], total=total, page=page,
                        page_size=page_size)


@router.get("/{doc_id}", response_model=DocumentDetail)
async def get_document(doc_id: uuid.UUID, session: AsyncSession = Depends(get_db)):
    doc = (await session.execute(select(Document).options(selectinload(Document.events))
                                 .where(Document.id == doc_id))).scalar_one_or_none()
    if doc is None:
        raise HTTPException(404, "Document not found.")
    counts = await invoice_counts(session, [doc.id])
    detail = DocumentDetail(**document_out(doc, counts.get(doc.id, (0, 0))).model_dump())
    detail.events = [EventOut.model_validate(e) for e in doc.events]
    return detail


def invoice_query():
    return select(Invoice).options(selectinload(Invoice.line_items), selectinload(Invoice.issues))


@router.get("/{doc_id}/results", response_model=DocumentResults)
async def get_results(doc_id: uuid.UUID, session: AsyncSession = Depends(get_db)):
    doc = await load_document(session, doc_id)
    invoices = (await session.execute(invoice_query().where(Invoice.document_id == doc_id)
                                      .order_by(Invoice.page_start, Invoice.created_at))).scalars().all()
    counts = await invoice_counts(session, [doc.id])
    return DocumentResults(document=document_out(doc, counts.get(doc.id, (0, 0))),
                           invoices=[InvoiceOut.model_validate(i) for i in invoices])


@router.get("/{doc_id}/pages")
async def get_pages(doc_id: uuid.UUID, session: AsyncSession = Depends(get_db)):
    doc = (await session.execute(select(Document).options(selectinload(Document.pages))
                                 .where(Document.id == doc_id))).scalar_one_or_none()
    if doc is None:
        raise HTTPException(404, "Document not found.")
    return [{"page_no": p.page_no, "method": p.method, "ocr_confidence": p.ocr_confidence, "text": p.text}
            for p in doc.pages]


@router.get("/{doc_id}/file")
async def download_file(request: Request, doc_id: uuid.UUID, session: AsyncSession = Depends(get_db)):
    doc = await load_document(session, doc_id)
    storage = Path(request.app.state.settings.storage_dir).resolve()
    path = Path(doc.stored_path).resolve()
    if storage not in path.parents or not path.exists():
        raise HTTPException(404, "File not available.")
    return FileResponse(path, media_type=MEDIA_TYPES.get(doc.file_type, "application/octet-stream"),
                        filename=doc.filename, content_disposition_type="inline")
