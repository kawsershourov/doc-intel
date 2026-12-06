from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.db.models import Document, Invoice
from app.search.embeddings import HashEmbedder
from app.search.service import SearchFilters, search

SEED = [
    ("INV-1001", "Acme Cloud", "Cloud hosting and managed database services", Decimal("1200.00"), "USD"),
    ("INV-2002", "Bolt Furniture", "Ergonomic office chairs and standing desks", Decimal("845.50"), "EUR"),
    ("INV-3003", "Cobalt Advisory", "Strategy consulting workshop and report", Decimal("5000.00"), "USD"),
]


async def _seed(db_session, embedder) -> list[Invoice]:
    doc = Document(filename="s.pdf", stored_path="/tmp/s.pdf", sha256="cd" * 32, file_type="pdf", size_bytes=1,
                   status="completed")
    db_session.add(doc)
    await db_session.flush()
    invs = []
    for i, (num, sup, desc, total, cur) in enumerate(SEED):
        st = f"{num} {sup} {desc} {total} {cur}"
        inv = Invoice(document_id=doc.id, page_start=i + 1, page_end=i + 1, source="heuristic", invoice_number=num,
                      supplier_name=sup, total=total, currency=cur, invoice_date=date(2026, 3, i + 1),
                      needs_review=(i == 2), fields={}, search_text=st, embedding=embedder.embed([st])[0])
        db_session.add(inv)
        invs.append(inv)
    await db_session.commit()
    return invs


@pytest.fixture
def embedder():
    return HashEmbedder()


def test_hash_embedder_shape_and_determinism(embedder):
    a, b = embedder.embed(["office chairs", "office chairs"])
    assert len(a) == 384 and a == b
    assert abs(sum(x * x for x in a) - 1.0) < 1e-6


async def test_keyword_finds_by_invoice_number(db_session, embedder):
    await _seed(db_session, embedder)
    hits = await search(db_session, "INV-2002", mode="keyword", embedder=embedder)
    assert hits and hits[0].invoice_number == "INV-2002"


async def test_keyword_finds_by_supplier_word(db_session, embedder):
    await _seed(db_session, embedder)
    hits = await search(db_session, "cobalt", mode="keyword", embedder=embedder)
    assert [h.invoice_number for h in hits] == ["INV-3003"]


async def test_keyword_partial_number_fallback(db_session, embedder):
    await _seed(db_session, embedder)
    hits = await search(db_session, "300", mode="keyword", embedder=embedder)
    assert [h.invoice_number for h in hits] == ["INV-3003"]


async def test_semantic_ranks_by_score(db_session, embedder):
    await _seed(db_session, embedder)
    hits = await search(db_session, "office chairs", mode="semantic", embedder=embedder)
    assert len(hits) == 3
    assert [h.score for h in hits] == sorted([h.score for h in hits], reverse=True)
    assert hits[0].invoice_number == "INV-2002"


async def test_hybrid_merges(db_session, embedder):
    await _seed(db_session, embedder)
    hits = await search(db_session, "consulting", mode="hybrid", embedder=embedder)
    assert hits[0].invoice_number == "INV-3003"
    assert len({h.invoice_id for h in hits}) == len(hits)


async def test_filters_amount_range(db_session, embedder):
    await _seed(db_session, embedder)
    f = SearchFilters(min_total=Decimal("800"), max_total=Decimal("2000"))
    hits = await search(db_session, "", mode="keyword", filters=f, embedder=embedder)
    assert sorted(h.invoice_number for h in hits) == ["INV-1001", "INV-2002"]


async def test_filters_currency_review_dates(db_session, embedder):
    await _seed(db_session, embedder)
    hits = await search(db_session, "", mode="keyword", embedder=embedder,
                        filters=SearchFilters(currency="usd", needs_review=True))
    assert [h.invoice_number for h in hits] == ["INV-3003"]
    hits = await search(db_session, "", mode="keyword", embedder=embedder,
                        filters=SearchFilters(date_from=date(2026, 3, 2), date_to=date(2026, 3, 2)))
    assert [h.invoice_number for h in hits] == ["INV-2002"]


async def test_injection_like_query_safe(db_session, embedder):
    await _seed(db_session, embedder)
    for mode in ("keyword", "semantic", "hybrid"):
        await search(db_session, "'; DROP TABLE invoices;--", mode=mode, embedder=embedder)
    n = (await db_session.execute(text("select count(*) from invoices"))).scalar()
    assert n == 3


@pytest.mark.slow
async def test_fastembed_semantic_quality(db_session):
    from app.search.embeddings import FastEmbedder

    emb = FastEmbedder()
    await _seed(db_session, emb)
    hits = await search(db_session, "office furniture", mode="semantic", embedder=emb)
    assert hits[0].invoice_number == "INV-2002"
    hits = await search(db_session, "IT infrastructure", mode="semantic", embedder=emb)
    assert hits[0].invoice_number == "INV-1001"
