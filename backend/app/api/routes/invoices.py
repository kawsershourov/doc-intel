"""Invoices: review queue, detail, manual corrections and their audit log."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_app_embedder, get_db
from app.api.schemas import InvoiceOut
from app.db.models import Correction, Document, Invoice
from app.services.corrections import CorrectionError, CorrectionIn, apply_correction

router = APIRouter(prefix="/invoices", tags=["invoices"])


class InvoiceList(BaseModel):
    items: list[InvoiceOut]
    total: int
    page: int
    page_size: int


class CorrectionOut(BaseModel):
    field: str
    old_value: Any
    new_value: Any
    corrected_by: str
    created_at: datetime


def _query():
    return (select(Invoice, Document.filename).join(Document, Document.id == Invoice.document_id)
            .options(selectinload(Invoice.line_items), selectinload(Invoice.issues)))


def _out(inv: Invoice, filename: str) -> InvoiceOut:
    out = InvoiceOut.model_validate(inv)
    out.filename = filename
    return out


async def _load(session: AsyncSession, invoice_id: uuid.UUID) -> tuple[Invoice, str]:
    row = (await session.execute(_query().where(Invoice.id == invoice_id))).first()
    if row is None:
        raise HTTPException(404, "Invoice not found.")
    return row[0], row[1]


@router.get("", response_model=InvoiceList)
async def list_invoices(needs_review: bool | None = None, review_status: str | None = None,
                        document_id: uuid.UUID | None = None, page: int = Query(1, ge=1),
                        page_size: int = Query(50, ge=1, le=200), session: AsyncSession = Depends(get_db)):
    stmt = _query()
    if needs_review is not None:
        stmt = stmt.where(Invoice.needs_review.is_(needs_review))
    if review_status:
        stmt = stmt.where(Invoice.review_status == review_status)
    if document_id:
        stmt = stmt.where(Invoice.document_id == document_id)
    total = (await session.execute(select(func.count()).select_from(stmt.with_only_columns(Invoice.id)
                                                                     .subquery()))).scalar_one()
    rows = (await session.execute(stmt.order_by(Invoice.created_at.desc(), Invoice.page_start)
                                  .offset((page - 1) * page_size).limit(page_size))).all()
    return InvoiceList(items=[_out(i, fn) for i, fn in rows], total=total, page=page, page_size=page_size)


@router.get("/{invoice_id}", response_model=InvoiceOut)
async def get_invoice(invoice_id: uuid.UUID, session: AsyncSession = Depends(get_db)):
    return _out(*await _load(session, invoice_id))


@router.patch("/{invoice_id}", response_model=InvoiceOut)
async def correct_invoice(request: Request, invoice_id: uuid.UUID, body: CorrectionIn,
                          session: AsyncSession = Depends(get_db)):
    inv, _ = await _load(session, invoice_id)
    try:
        await apply_correction(session, inv, body, settings=request.app.state.settings,
                               embedder=get_app_embedder(request))
    except CorrectionError as exc:
        await session.rollback()
        raise HTTPException(422, str(exc)) from exc
    session.expunge_all()
    return _out(*await _load(session, invoice_id))


@router.get("/{invoice_id}/corrections", response_model=list[CorrectionOut])
async def list_corrections(invoice_id: uuid.UUID, session: AsyncSession = Depends(get_db)):
    await _load(session, invoice_id)
    rows = (await session.execute(select(Correction).where(Correction.invoice_id == invoice_id)
                                  .order_by(Correction.created_at))).scalars().all()
    return [CorrectionOut.model_validate(r, from_attributes=True) for r in rows]
