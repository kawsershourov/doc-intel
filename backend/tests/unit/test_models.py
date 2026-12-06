from decimal import Decimal

from sqlalchemy import select, text

from app.db.models import Document, Invoice, LineItem, ProcessingEvent, ValidationIssue

TABLES = {"documents", "document_pages", "invoices", "line_items", "validation_issues", "corrections",
          "processing_events", "reconciliation_runs", "reconciliation_results"}


async def test_migration_creates_tables(db_session):
    rows = (await db_session.execute(text("select tablename from pg_tables where schemaname='public'"))).scalars()
    assert set(rows) >= TABLES
    idx = (await db_session.execute(text("select indexdef from pg_indexes where tablename='invoices'"))).scalars().all()
    assert any("hnsw" in d and "vector_cosine_ops" in d for d in idx)
    assert any("gin" in d and "search_tsv" in d for d in idx)


async def _doc(db_session) -> Document:
    doc = Document(filename="a.pdf", stored_path="/tmp/a.pdf", sha256="ab" * 32, file_type="pdf", size_bytes=10)
    db_session.add(doc)
    await db_session.flush()
    return doc


async def test_invoice_roundtrip_with_embedding(db_session):
    doc = await _doc(db_session)
    inv = Invoice(document_id=doc.id, page_start=1, page_end=1, source="heuristic", invoice_number="INV-1",
                  total=Decimal("115.00"), currency="USD", fields={"total": {"value": "115.00"}},
                  search_text="INV-1 Acme", embedding=[0.1] * 384)
    inv.line_items.append(LineItem(position=0, description="A", amount=Decimal("100.00")))
    inv.issues.append(ValidationIssue(code="MISSING_FIELD", severity="error", field="supplier_name", message="m"))
    db_session.add(inv)
    db_session.add(ProcessingEvent(document_id=doc.id, stage="detect", status="succeeded", duration_ms=3))
    await db_session.commit()

    got = (await db_session.execute(select(Invoice).where(Invoice.id == inv.id))).scalar_one()
    assert got.total == Decimal("115.00")
    assert len(got.embedding) == 384 and abs(float(got.embedding[0]) - 0.1) < 1e-6
    assert got.review_status == "pending" and got.needs_review is False
    assert doc.status == "queued"


async def test_search_tsv_generated(db_session):
    doc = await _doc(db_session)
    db_session.add(Invoice(document_id=doc.id, page_start=1, page_end=1, source="heuristic",
                           search_text="Acme Supplies steel widgets", fields={}))
    await db_session.commit()
    n = (await db_session.execute(text(
        "select count(*) from invoices where search_tsv @@ websearch_to_tsquery('simple', 'widgets')"))).scalar()
    assert n == 1
