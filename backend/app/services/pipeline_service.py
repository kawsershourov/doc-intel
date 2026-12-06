"""End-to-end document pipeline: detect → extract text → segment → extract fields → validate → index.

Every stage records a ProcessingEvent (status + duration). Re-running is idempotent: the document's
pages, invoices and issues are replaced; the event history is kept across attempts.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.config import Settings
from app.db.models import Document, DocumentPage, Invoice, LineItem, ProcessingEvent, ValidationIssue
from app.extraction.extract import extract_invoice
from app.extraction.providers.base import LLMProvider
from app.extraction.schema import InvoiceExtraction
from app.extraction.spreadsheet_invoices import invoices_from_tables
from app.processing.detect import detect_file_type
from app.processing.pipeline import process_file
from app.processing.segment import segment_pages
from app.processing.types import ExtractedDocument, ProcessingError
from app.reconciliation.matcher import normalize_invoice_number, normalize_name
from app.search.embeddings import Embedder
from app.search.service import invoice_search_text
from app.validation.duplicates import duplicate_issues
from app.validation.rules import Issue, needs_review, ungrounded_issues, validate_invoice

log = logging.getLogger(__name__)
_MIN_SEGMENT_CHARS = 20


@dataclass
class _Draft:
    """An extracted invoice before persistence."""

    ext: InvoiceExtraction
    page_start: int
    page_end: int
    source: str
    page_text: str
    issues: list[Issue] = field(default_factory=list)


def _scrub(message: str, stored_path: str, settings: Settings) -> str:
    """Remove server-side paths (storage dir, the stored file) from text that is shown to API clients."""
    out = message
    for raw in {stored_path, str(Path(stored_path).resolve())}:
        out = out.replace(raw, "the uploaded file")
    for root in {str(settings.storage_dir), str(Path(settings.storage_dir).resolve())}:
        out = re.sub(re.escape(root) + r"/?\S*", "the uploaded file", out)
    return out


class _StageFailed(Exception):
    def __init__(self, stage: str, cause: Exception) -> None:
        super().__init__(str(cause))
        self.stage = stage
        self.cause = cause


async def _update_progress(engine: AsyncEngine, doc_id: uuid.UUID, done: int, total: int) -> None:
    async with AsyncSession(engine) as s:
        await s.execute(update(Document).where(Document.id == doc_id)
                        .values(processed_pages=done, page_count=total))
        await s.commit()


class _Run:
    def __init__(self, session: AsyncSession, doc: Document) -> None:
        self.session = session
        self.doc = doc

    @asynccontextmanager
    async def stage(self, name: str):
        t0 = time.perf_counter()
        try:
            yield
        except Exception as exc:
            raise _StageFailed(name, exc) from exc
        self.session.add(ProcessingEvent(document_id=self.doc.id, stage=name, status="succeeded",
                                         duration_ms=int((time.perf_counter() - t0) * 1000)))
        await self.session.commit()


async def run_pipeline(session: AsyncSession, document_id: uuid.UUID, *, settings: Settings,
                       provider: LLMProvider, embedder: Embedder) -> None:
    doc = await session.get(Document, document_id)
    if doc is None:
        log.warning("run_pipeline: document %s not found", document_id)
        return
    doc.status, doc.error_code, doc.error_message = "processing", None, None
    doc.attempts = (doc.attempts or 0) + 1
    doc.processed_pages, doc.completed_at = 0, None
    await session.execute(delete(Invoice).where(Invoice.document_id == doc.id))
    await session.execute(delete(DocumentPage).where(DocumentPage.document_id == doc.id))
    await session.commit()

    run = _Run(session, doc)
    t_start = time.perf_counter()
    try:
        await _execute(run, settings, provider, embedder)
    except asyncio.CancelledError:
        # arq cancels a job at job_timeout (and on shutdown): record it, or the row stays 'processing' forever
        await _record_failure(session.bind, document_id, "WORKER_INTERRUPTED",
                              "Processing was stopped before it finished (time limit or worker shutdown). "
                              "Reprocess the document to try again.", t_start)
        raise
    except _StageFailed as failure:
        await session.rollback()
        cause = failure.cause
        code = cause.code if isinstance(cause, ProcessingError) else "INTERNAL_ERROR"
        message = cause.message if isinstance(cause, ProcessingError) else f"{type(cause).__name__}: {cause}"
        doc = await session.get(Document, document_id, populate_existing=True)
        message = _scrub(message, doc.stored_path, settings)
        doc.status, doc.error_code, doc.error_message = "failed", code, message[:2000]
        session.add(ProcessingEvent(document_id=doc.id, stage=failure.stage, status="failed", message=message[:2000],
                                    duration_ms=int((time.perf_counter() - t_start) * 1000)))
        await session.commit()
        if not isinstance(cause, ProcessingError):
            log.exception("unexpected pipeline error for %s", document_id, exc_info=cause)
            raise cause  # noqa: B904 - re-raise the original exception for arq's retry logic


async def _record_failure(engine: AsyncEngine, doc_id: uuid.UUID, code: str, message: str, t_start: float) -> None:
    async with AsyncSession(engine) as s:
        await s.execute(update(Document).where(Document.id == doc_id)
                        .values(status="failed", error_code=code, error_message=message))
        s.add(ProcessingEvent(document_id=doc_id, stage="worker", status="failed", message=message,
                              duration_ms=int((time.perf_counter() - t_start) * 1000)))
        await s.commit()


async def fail_stale_documents(session: AsyncSession, *, older_than_s: int) -> int:
    """Mark documents stuck in 'processing' longer than a job can live as failed (worker crash / OOM kill).

    A job is cancelled by the worker at its time limit, so a row older than that has no live job behind it.
    """
    cutoff = datetime.now(UTC) - timedelta(seconds=older_than_s)
    result = await session.execute(
        update(Document).where(Document.status == "processing", Document.updated_at < cutoff)
        .values(status="failed", error_code="WORKER_LOST",
                error_message="The worker stopped while processing this document. Reprocess it to try again."))
    await session.commit()
    return result.rowcount or 0


async def _execute(run: _Run, settings: Settings, provider: LLMProvider, embedder: Embedder) -> None:
    session, doc = run.session, run.doc
    path = Path(doc.stored_path)

    async with run.stage("detect"):
        if not path.exists():
            raise ProcessingError("CORRUPT_FILE", "Stored file is missing.")
        file_type = await asyncio.to_thread(detect_file_type, path, doc.filename)
        doc.file_type = file_type.value

    loop = asyncio.get_running_loop()
    engine = session.bind

    def on_progress(done: int, total: int) -> None:
        fut = asyncio.run_coroutine_threadsafe(_update_progress(engine, doc.id, done, total), loop)
        fut.result(timeout=30)

    async with run.stage("extract_text"):
        extracted: ExtractedDocument = await asyncio.to_thread(
            process_file, path, doc.filename, settings=settings, on_progress=on_progress)
        await session.refresh(doc)
        doc.page_count = len(extracted.pages)
        doc.processed_pages = len(extracted.pages)
        doc.warnings = [_scrub(w, doc.stored_path, settings) for w in extracted.warnings[:100]]
        session.add_all(DocumentPage(document_id=doc.id, page_no=p.page_no, text=p.text, method=p.method,
                                     ocr_confidence=p.ocr_confidence) for p in extracted.pages)

    drafts: list[_Draft] = []
    segments: list[tuple[int, int]] = []
    async with run.stage("segment"):
        if extracted.file_type.is_spreadsheet:
            for ext in invoices_from_tables(extracted.tables):
                drafts.append(_Draft(ext, 1, len(extracted.pages), "spreadsheet", ""))
        if not drafts:
            segments = segment_pages(extracted.pages)

    async with run.stage("extract_fields"):
        if segments:
            drafts = await _extract_segments(extracted, segments, provider, settings)

    async with run.stage("validate"):
        today = date.today()
        for d in drafts:
            d.issues = d.issues + validate_invoice(d.ext, today=today, low_confidence=settings.low_confidence)
        invoices = [_to_row(doc, d) for d in drafts]
        session.add_all(invoices)
        await session.flush()
        for inv, d in zip(invoices, drafts, strict=True):
            all_issues = d.issues + await duplicate_issues(session, inv, doc)
            inv.needs_review = needs_review(all_issues)
            session.add_all(ValidationIssue(invoice_id=inv.id, code=i.code, severity=i.severity, field=i.field,
                                            message=i.message) for i in all_issues)

    async with run.stage("index"):
        texts = [invoice_search_text(inv, d.page_text) for inv, d in zip(invoices, drafts, strict=True)]
        vectors = await asyncio.to_thread(embedder.embed, texts) if texts else []
        for inv, st, vec in zip(invoices, texts, vectors, strict=True):
            inv.search_text, inv.embedding = st, vec
        doc.status = "completed"
        doc.completed_at = datetime.now(UTC)


async def _extract_segments(extracted: ExtractedDocument, segments: list[tuple[int, int]],
                            provider: LLMProvider, settings: Settings) -> list[_Draft]:
    by_no = {p.page_no: p.text for p in extracted.pages}
    sem = asyncio.Semaphore(max(1, settings.llm_concurrency))

    async def one(start: int, end: int) -> _Draft | Exception | None:
        text = "\n\n".join(by_no.get(n, "") for n in range(start, end + 1))
        if sum(1 for c in text if not c.isspace()) < _MIN_SEGMENT_CHARS:
            return None
        async with sem:
            try:
                ext, ungrounded = await extract_invoice(text, provider)
            except ProcessingError as exc:
                return exc
        return _Draft(ext, start, end, provider.name, text, ungrounded_issues(ungrounded))

    results = await asyncio.gather(*(one(s, e) for s, e in segments))
    drafts: list[_Draft] = []
    errors: list[ProcessingError] = []
    for (start, end), r in zip(segments, results, strict=True):
        if isinstance(r, ProcessingError):
            errors.append(r)
            text = "\n\n".join(by_no.get(n, "") for n in range(start, end + 1))
            drafts.append(_Draft(InvoiceExtraction(), start, end, provider.name, text,
                                 [Issue(r.code, "error", None, f"Extraction failed for pages {start}-{end}: "
                                        f"{r.message}")]))
        elif r is not None:
            drafts.append(r)
    if errors and len(errors) == len(drafts):
        raise errors[0]
    return drafts


def _to_row(doc: Document, d: _Draft) -> Invoice:
    v = d.ext.flat()
    inv = Invoice(id=uuid.uuid4(), document_id=doc.id, page_start=d.page_start, page_end=d.page_end, source=d.source,
                  invoice_number=v["invoice_number"], invoice_number_norm=normalize_invoice_number(v["invoice_number"]),
                  invoice_date=v["invoice_date"], supplier_name=v["supplier_name"],
                  supplier_norm=normalize_name(v["supplier_name"]), customer_name=v["customer_name"],
                  subtotal=v["subtotal"], tax=v["tax"], total=v["total"],
                  currency=(v["currency"] or None) and str(v["currency"])[:3],
                  fields=d.ext.model_dump(mode="json"))
    inv.line_items = [LineItem(position=i, description=li.description, quantity=li.quantity,
                               unit_price=li.unit_price, amount=li.amount) for i, li in enumerate(d.ext.line_items)]
    return inv
