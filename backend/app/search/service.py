"""Invoice search: keyword (tsvector), semantic (pgvector cosine) and hybrid (reciprocal rank fusion)."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document, Invoice
from app.search.embeddings import Embedder

Mode = Literal["keyword", "semantic", "hybrid"]
RRF_K = 60
CANDIDATES = 50


@dataclass
class SearchFilters:
    supplier: str | None = None
    currency: str | None = None
    needs_review: bool | None = None
    date_from: date | None = None
    date_to: date | None = None
    min_total: Decimal | None = None
    max_total: Decimal | None = None
    status: str | None = None
    document_id: uuid.UUID | None = None


@dataclass
class SearchHit:
    invoice_id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    invoice_number: str | None
    supplier_name: str | None
    invoice_date: date | None
    total: Decimal | None
    currency: str | None
    needs_review: bool
    score: float
    snippet: str


def invoice_search_text(inv: Invoice, page_text: str = "") -> str:
    parts = [inv.invoice_number, inv.supplier_name, inv.customer_name,
             inv.invoice_date.isoformat() if inv.invoice_date else None,
             f"{inv.total} {inv.currency or ''}".strip() if inv.total is not None else inv.currency]
    parts += [li.description for li in inv.line_items]
    parts.append(page_text[:2000])
    return "\n".join(p for p in parts if p)


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _base(filters: SearchFilters | None) -> Select:
    stmt = select(Invoice, Document.filename).join(Document, Document.id == Invoice.document_id)
    f = filters or SearchFilters()
    if f.supplier:
        stmt = stmt.where(Invoice.supplier_name.ilike(f"%{_escape_like(f.supplier)}%", escape="\\"))
    if f.currency:
        stmt = stmt.where(Invoice.currency == f.currency.upper())
    if f.needs_review is not None:
        stmt = stmt.where(Invoice.needs_review.is_(f.needs_review))
    if f.date_from:
        stmt = stmt.where(Invoice.invoice_date >= f.date_from)
    if f.date_to:
        stmt = stmt.where(Invoice.invoice_date <= f.date_to)
    if f.min_total is not None:
        stmt = stmt.where(Invoice.total >= f.min_total)
    if f.max_total is not None:
        stmt = stmt.where(Invoice.total <= f.max_total)
    if f.status:
        stmt = stmt.where(Document.status == f.status)
    if f.document_id:
        stmt = stmt.where(Invoice.document_id == f.document_id)
    return stmt


def _hit(inv: Invoice, filename: str, score: float) -> SearchHit:
    snippet = " ".join((inv.search_text or "").split())[:220]
    return SearchHit(invoice_id=inv.id, document_id=inv.document_id, filename=filename,
                     invoice_number=inv.invoice_number, supplier_name=inv.supplier_name,
                     invoice_date=inv.invoice_date, total=inv.total, currency=inv.currency,
                     needs_review=inv.needs_review, score=round(float(score), 6), snippet=snippet)


async def _keyword(session: AsyncSession, q: str, filters: SearchFilters | None, limit: int) -> list[SearchHit]:
    if not q.strip():
        stmt = _base(filters).order_by(Invoice.invoice_date.desc().nulls_last(), Invoice.created_at.desc())
        return [_hit(inv, fn, 0.0) for inv, fn in (await session.execute(stmt.limit(limit))).all()]
    tsq = func.websearch_to_tsquery("simple", q)
    rank = func.ts_rank_cd(Invoice.search_tsv, tsq)
    stmt = _base(filters).add_columns(rank).where(Invoice.search_tsv.op("@@")(tsq)).order_by(rank.desc())
    rows = (await session.execute(stmt.limit(limit))).all()
    if not rows:
        like = f"%{_escape_like(q.strip())}%"
        stmt = _base(filters).add_columns(func.cast(0.1, Invoice.total.type)).where(
            Invoice.invoice_number.ilike(like, escape="\\") | Invoice.supplier_name.ilike(like, escape="\\"))
        rows = (await session.execute(stmt.limit(limit))).all()
    return [_hit(inv, fn, score) for inv, fn, score in rows]


async def _semantic(session: AsyncSession, q: str, filters: SearchFilters | None, limit: int,
                    embedder: Embedder) -> list[SearchHit]:
    qvec = await asyncio.to_thread(embedder.embed_query, q)
    dist = Invoice.embedding.cosine_distance(qvec)
    stmt = _base(filters).add_columns(dist).where(Invoice.embedding.is_not(None)).order_by(dist)
    rows = (await session.execute(stmt.limit(limit))).all()
    return [_hit(inv, fn, 1.0 - float(d)) for inv, fn, d in rows]


async def search(session: AsyncSession, q: str, *, mode: Mode = "hybrid", limit: int = 20,
                 filters: SearchFilters | None = None, embedder: Embedder) -> list[SearchHit]:
    if mode == "keyword" or not q.strip():
        return await _keyword(session, q, filters, limit)
    if mode == "semantic":
        return await _semantic(session, q, filters, limit, embedder)
    kw = await _keyword(session, q, filters, CANDIDATES)
    sem = await _semantic(session, q, filters, CANDIDATES, embedder)
    fused: dict[uuid.UUID, tuple[float, SearchHit]] = {}
    for hits in (kw, sem):
        for rank, h in enumerate(hits, start=1):
            prev = fused.get(h.invoice_id)
            fused[h.invoice_id] = ((prev[0] if prev else 0.0) + 1.0 / (RRF_K + rank), h)
    ranked = sorted(fused.values(), key=lambda t: t[0], reverse=True)[:limit]
    out = []
    for score, h in ranked:
        h.score = round(score, 6)
        out.append(h)
    return out
