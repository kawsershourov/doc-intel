"""Cross-verification runs: PDF↔PDF and PDF↔Excel invoice reconciliation."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db
from app.db.models import Document, Invoice, LineItem, ReconciliationResult, ReconciliationRun
from app.reconciliation.matcher import InvoiceRecord, reconcile

router = APIRouter(prefix="/reconciliations", tags=["reconciliation"])


class ReconcileIn(BaseModel):
    left_document_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    right_document_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class FindingOut(BaseModel):
    kind: str
    invoice_number: str | None
    left_invoice_id: uuid.UUID | None
    right_invoice_id: uuid.UUID | None
    field: str | None
    left_value: str | None
    right_value: str | None


class RunOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    left_document_ids: list[uuid.UUID]
    right_document_ids: list[uuid.UUID]
    summary: dict[str, int]
    findings: list[FindingOut] = []


async def _records(session: AsyncSession, doc_ids: list[uuid.UUID]) -> list[InvoiceRecord]:
    found = set((await session.execute(select(Document.id).where(Document.id.in_(doc_ids)))).scalars())
    missing = [str(d) for d in doc_ids if d not in found]
    if missing:
        raise HTTPException(404, f"Unknown document(s): {', '.join(missing)}")
    counts = (select(LineItem.invoice_id, func.count().label("n")).group_by(LineItem.invoice_id).subquery())
    rows = (await session.execute(
        select(Invoice, func.coalesce(counts.c.n, 0)).outerjoin(counts, counts.c.invoice_id == Invoice.id)
        .where(Invoice.document_id.in_(doc_ids)).order_by(Invoice.document_id, Invoice.page_start))).all()
    return [InvoiceRecord(id=i.id, document_id=i.document_id, invoice_number=i.invoice_number,
                          supplier_name=i.supplier_name, invoice_date=i.invoice_date, subtotal=i.subtotal,
                          tax=i.tax, total=i.total, currency=i.currency, line_count=n) for i, n in rows]


def _run_out(run: ReconciliationRun, with_findings: bool = True) -> RunOut:
    return RunOut(id=run.id, created_at=run.created_at, left_document_ids=run.left_document_ids,
                  right_document_ids=run.right_document_ids, summary=run.summary,
                  findings=[FindingOut.model_validate(r, from_attributes=True) for r in run.results]
                  if with_findings else [])


@router.post("", status_code=201, response_model=RunOut)
async def create_reconciliation(body: ReconcileIn, session: AsyncSession = Depends(get_db)):
    if set(body.left_document_ids) & set(body.right_document_ids):
        raise HTTPException(422, "A document cannot be on both sides of a reconciliation.")
    left = await _records(session, body.left_document_ids)
    right = await _records(session, body.right_document_ids)
    report = reconcile(left, right)
    run = ReconciliationRun(left_document_ids=body.left_document_ids, right_document_ids=body.right_document_ids,
                            summary=report.summary)
    run.results = [ReconciliationResult(kind=f.kind, invoice_number=f.invoice_number, left_invoice_id=f.left_id,
                                        right_invoice_id=f.right_id, field=f.field, left_value=f.left_value,
                                        right_value=f.right_value) for f in report.findings]
    session.add(run)
    await session.commit()
    run = await _load(session, run.id)
    return JSONResponse(status_code=201, content=jsonable_encoder(_run_out(run)))


async def _load(session: AsyncSession, run_id: uuid.UUID) -> ReconciliationRun:
    run = (await session.execute(select(ReconciliationRun).options(selectinload(ReconciliationRun.results))
                                 .where(ReconciliationRun.id == run_id)
                                 .execution_options(populate_existing=True))).scalar_one_or_none()
    if run is None:
        raise HTTPException(404, "Reconciliation not found.")
    return run


@router.get("", response_model=list[RunOut])
async def list_reconciliations(session: AsyncSession = Depends(get_db)):
    runs = (await session.execute(select(ReconciliationRun).order_by(ReconciliationRun.created_at.desc())
                                  .limit(50))).scalars().all()
    return [_run_out(r, with_findings=False) for r in runs]


@router.get("/{run_id}", response_model=RunOut)
async def get_reconciliation(run_id: uuid.UUID, session: AsyncSession = Depends(get_db)):
    return _run_out(await _load(session, run_id))
