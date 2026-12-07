from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.db.models import Document, Invoice, ProcessingEvent, ValidationIssue
from app.extraction.providers.heuristic import HeuristicProvider
from app.reconciliation.matcher import normalize_invoice_number, normalize_name
from app.search.embeddings import HashEmbedder
from app.services.pipeline_service import run_pipeline
from tests.fixtures.db import create_document
from tests.fixtures.factory import make_invoice, make_invoice_pdf, make_xlsx, register_rows

STAGES = {"detect", "extract_text", "segment", "extract_fields", "validate", "index"}


async def _run(db_session, settings, doc):
    await run_pipeline(db_session, doc.id, settings=settings, provider=HeuristicProvider(), embedder=HashEmbedder())
    await db_session.refresh(doc)
    return (await db_session.execute(select(Invoice).where(Invoice.document_id == doc.id)
                                     .order_by(Invoice.page_start))).scalars().all()


async def _codes(db_session, inv) -> set[str]:
    rows = await db_session.execute(select(ValidationIssue.code).where(ValidationIssue.invoice_id == inv.id))
    return set(rows.scalars())


def test_normalizers():
    assert normalize_invoice_number("INV-0042") == normalize_invoice_number("inv 42") == "INV42"
    assert normalize_invoice_number("1000") == "1000"
    assert normalize_name("Acme Ltd.") == normalize_name("ACME Limited") == "acme"
    assert normalize_invoice_number(None) is None


async def test_pipeline_digital_pdf_completed(db_session, settings, tmp_path):
    inv_data = make_invoice(1)
    doc = await create_document(db_session, make_invoice_pdf(tmp_path / "a.pdf", [inv_data]))
    invoices = await _run(db_session, settings, doc)
    assert doc.status == "completed" and doc.page_count == 1 and doc.processed_pages == 1
    assert len(invoices) == 1
    inv = invoices[0]
    assert inv.invoice_number == inv_data["invoice_number"]
    assert inv.total == Decimal(inv_data["total"])
    assert inv.invoice_number_norm == normalize_invoice_number(inv_data["invoice_number"])
    assert inv.embedding is not None and inv.search_text
    events = (await db_session.execute(select(ProcessingEvent).where(ProcessingEvent.document_id == doc.id)
                                       )).scalars().all()
    assert {e.stage for e in events if e.status == "succeeded"} == STAGES
    assert all(e.duration_ms is not None for e in events)


async def test_pipeline_multi_invoice_pdf(db_session, settings, tmp_path):
    data = [make_invoice(i) for i in range(3)]
    doc = await create_document(db_session, make_invoice_pdf(tmp_path / "m.pdf", data, continuation={1: 1}))
    invoices = await _run(db_session, settings, doc)
    assert [i.invoice_number for i in invoices] == [d["invoice_number"] for d in data]
    assert [(i.page_start, i.page_end) for i in invoices] == [(1, 1), (2, 3), (4, 4)]


async def test_pipeline_xlsx_register(db_session, settings, tmp_path):
    data = [make_invoice(i) for i in range(3)]
    doc = await create_document(db_session, make_xlsx(tmp_path / "r.xlsx", {"Reg": register_rows(data)}))
    invoices = await _run(db_session, settings, doc)
    assert len(invoices) == 3 and {i.source for i in invoices} == {"spreadsheet"}
    assert sorted(i.total for i in invoices) == sorted(Decimal(d["total"]) for d in data)


async def test_pipeline_corrupt_file_failed(db_session, settings, tmp_path):
    p = tmp_path / "bad.pdf"
    p.write_bytes(b"%PDF-1.7\n" + b"\x13junk" * 40)
    doc = await create_document(db_session, p)
    await _run(db_session, settings, doc)
    assert doc.status == "failed" and doc.error_code == "CORRUPT_FILE"
    failed = (await db_session.execute(select(ProcessingEvent).where(ProcessingEvent.document_id == doc.id,
                                                                     ProcessingEvent.status == "failed"))).scalars().all()
    assert len(failed) == 1 and failed[0].stage == "extract_text"


async def test_pipeline_flags_math_error(db_session, settings, tmp_path):
    bad = make_invoice(5)
    bad["total"] = f"{Decimal(bad['total']) + Decimal('100.00'):.2f}"
    doc = await create_document(db_session, make_invoice_pdf(tmp_path / "x.pdf", [bad]))
    [inv] = await _run(db_session, settings, doc)
    assert inv.needs_review is True
    assert "TOTAL_MISMATCH" in await _codes(db_session, inv)


async def test_pipeline_duplicate_invoice_flag(db_session, settings, tmp_path):
    data = make_invoice(7)
    d1 = await create_document(db_session, make_invoice_pdf(tmp_path / "one.pdf", [data]))
    d2 = await create_document(db_session, make_xlsx(tmp_path / "two.xlsx", {"S": register_rows([data])}))
    [first] = await _run(db_session, settings, d1)
    [second] = await _run(db_session, settings, d2)
    assert "DUPLICATE_INVOICE" not in await _codes(db_session, first)
    assert "DUPLICATE_INVOICE" in await _codes(db_session, second)


async def test_pipeline_duplicate_file_flag(db_session, settings, tmp_path):
    p = make_invoice_pdf(tmp_path / "same.pdf", [make_invoice(8)])
    d1 = await create_document(db_session, p)
    d2 = await create_document(db_session, p, filename="same-again.pdf")
    await _run(db_session, settings, d1)
    [second] = await _run(db_session, settings, d2)
    assert "DUPLICATE_FILE" in await _codes(db_session, second)


async def test_pipeline_rerun_idempotent(db_session, settings, tmp_path):
    doc = await create_document(db_session, make_invoice_pdf(tmp_path / "r.pdf", [make_invoice(9)]))
    await _run(db_session, settings, doc)
    invoices = await _run(db_session, settings, doc)
    assert len(invoices) == 1 and doc.attempts == 2
    n = (await db_session.execute(select(func.count()).select_from(Invoice))).scalar()
    assert n == 1
    assert "DUPLICATE_INVOICE" not in await _codes(db_session, invoices[0])


async def test_pipeline_missing_document_is_noop(db_session, settings):
    import uuid

    await run_pipeline(db_session, uuid.uuid4(), settings=settings, provider=HeuristicProvider(),
                       embedder=HashEmbedder())
    assert (await db_session.execute(select(func.count()).select_from(Document))).scalar() == 0


class _FlakyOnSecond(HeuristicProvider):
    name = "flaky"

    async def extract(self, text):
        from app.extraction.providers.base import ProviderError

        if "INV-1001" in text:
            raise ProviderError("simulated outage")
        return await super().extract(text)


async def test_pipeline_partial_extraction_failure_keeps_other_invoices(db_session, settings, tmp_path,
                                                                        monkeypatch):
    import app.services.pipeline_service as ps

    real = ps.extract_invoice
    monkeypatch.setattr(ps, "extract_invoice", lambda text, provider: real(text, provider, backoff=0))
    data = [make_invoice(i) for i in range(3)]
    doc = await create_document(db_session, make_invoice_pdf(tmp_path / "p.pdf", data))
    await run_pipeline(db_session, doc.id, settings=settings, provider=_FlakyOnSecond(), embedder=HashEmbedder())
    await db_session.refresh(doc)
    invoices = (await db_session.execute(select(Invoice).where(Invoice.document_id == doc.id)
                                         .order_by(Invoice.page_start))).scalars().all()
    assert doc.status == "completed"
    assert [i.invoice_number for i in invoices] == ["INV-1000", None, "INV-1002"]
    assert invoices[1].needs_review and "EXTRACTION_FAILED" in await _codes(db_session, invoices[1])


async def test_failure_message_hides_server_paths(db_session, settings, tmp_path):
    storage = settings.storage_dir
    storage.mkdir(parents=True, exist_ok=True)
    bad = storage / "3a40464748b94e5dbd7f5aed1890fa49.pdf"
    bad.write_bytes(b"%PDF-1.7\n" + b"\x13junk" * 40)
    doc = await create_document(db_session, bad, filename="damaged.pdf")
    await _run(db_session, settings, doc)
    await db_session.refresh(doc)
    assert doc.status == "failed" and doc.error_code == "CORRUPT_FILE"
    assert str(storage) not in doc.error_message and bad.name not in doc.error_message
    assert doc.error_message.startswith("Unreadable PDF")
    events = (await db_session.execute(select(ProcessingEvent.message).where(
        ProcessingEvent.document_id == doc.id, ProcessingEvent.status == "failed"))).scalars().all()
    assert events and all(str(storage) not in m for m in events)


async def test_cancelled_job_marks_document_failed(db_session, settings, tmp_path):
    """arq cancels a job at job_timeout: the document must not stay 'processing' forever."""
    import asyncio

    started = asyncio.Event()

    class Hanging:
        name = "hanging"

        async def extract(self, text):
            started.set()
            await asyncio.sleep(3600)

    doc = await create_document(db_session, make_invoice_pdf(tmp_path / "slow.pdf", [make_invoice(1)]))
    task = asyncio.create_task(run_pipeline(db_session, doc.id, settings=settings, provider=Hanging(),
                                            embedder=HashEmbedder()))
    await asyncio.wait_for(started.wait(), 30)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):  # the cancellation must still propagate to arq
        await task
    await db_session.refresh(doc)
    assert doc.status == "failed" and doc.error_code == "WORKER_INTERRUPTED"


async def test_stale_processing_documents_are_marked_lost(db_session, tmp_path):
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import update

    from app.services.pipeline_service import fail_stale_documents

    stale = await create_document(db_session, make_invoice_pdf(tmp_path / "s.pdf", [make_invoice(1)]))
    live = await create_document(db_session, make_invoice_pdf(tmp_path / "l.pdf", [make_invoice(2)]))
    old = datetime.now(UTC) - timedelta(hours=2)
    await db_session.execute(update(Document).where(Document.id == stale.id).values(status="processing", updated_at=old))
    await db_session.execute(update(Document).where(Document.id == live.id).values(status="processing"))
    await db_session.commit()
    assert await fail_stale_documents(db_session, older_than_s=3660) == 1
    await db_session.refresh(stale)
    await db_session.refresh(live)
    assert (stale.status, stale.error_code) == ("failed", "WORKER_LOST")
    assert live.status == "processing"
