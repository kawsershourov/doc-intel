"""Manual corrections: audit each change, re-validate, re-index."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import Correction, Document, DocumentPage, Invoice, LineItem, ValidationIssue
from app.extraction.money import parse_date, parse_money, parse_number
from app.extraction.schema import FIELDS, FieldValue, InvoiceExtraction
from app.extraction.schema import LineItem as LineItemModel
from app.reconciliation.matcher import normalize_invoice_number, normalize_name
from app.search.embeddings import Embedder
from app.search.service import invoice_search_text
from app.validation.duplicates import duplicate_issues
from app.validation.rules import Issue, needs_review, validate_invoice


class LineItemIn(BaseModel):
    description: str | None = Field(None, max_length=1000)
    quantity: str | None = Field(None, max_length=40)
    unit_price: str | None = Field(None, max_length=40)
    amount: str | None = Field(None, max_length=40)


class CorrectionIn(BaseModel):
    fields: dict[str, str | None] = Field(default_factory=dict)
    line_items: list[LineItemIn] | None = None
    corrected_by: str = Field("reviewer", min_length=1, max_length=120)
    approve: bool = False


class CorrectionError(ValueError):
    pass


def _parse_field(name: str, raw: str | None) -> Any:
    if name not in FIELDS:
        raise CorrectionError(f"Unknown field '{name}'.")
    if raw is None or not str(raw).strip():
        return None
    if name in ("subtotal", "tax", "total"):
        value = parse_money(raw)
    elif name == "invoice_date":
        value = parse_date(raw)
    elif name == "currency":
        value = str(raw).strip().upper()
    else:
        value = str(raw).strip()[:255]
    if value is None:
        raise CorrectionError(f"'{raw}' is not a valid value for {name}.")
    return value


def _jsonable(v: Any) -> Any:
    return v.isoformat() if isinstance(v, date) else (str(v) if v is not None and not isinstance(v, str) else v)


async def apply_correction(session: AsyncSession, inv: Invoice, body: CorrectionIn, *, settings: Settings,
                           embedder: Embedder) -> Invoice:
    ext = InvoiceExtraction.model_validate(inv.fields or {})
    corrected: set[str] = set()
    for name, raw in body.fields.items():
        new = _parse_field(name, raw)
        old = getattr(ext, name).value
        if new == old:
            continue
        session.add(Correction(invoice_id=inv.id, field=name, old_value=_jsonable(old), new_value=_jsonable(new),
                               corrected_by=body.corrected_by))
        setattr(ext, name, FieldValue(value=new, confidence=1.0, evidence="manual correction"))
        corrected.add(name)

    if body.line_items is not None:
        new_items = []
        for li in body.line_items:
            parsed = LineItemModel(description=(li.description or None), quantity=parse_number(li.quantity),
                                   unit_price=parse_money(li.unit_price), amount=parse_money(li.amount))
            for attr in ("quantity", "unit_price", "amount"):
                if getattr(li, attr) not in (None, "") and getattr(parsed, attr) is None:
                    raise CorrectionError(f"'{getattr(li, attr)}' is not a valid {attr}.")
            new_items.append(parsed)
        session.add(Correction(invoice_id=inv.id, field="line_items",
                               old_value=[i.model_dump(mode="json") for i in ext.line_items],
                               new_value=[i.model_dump(mode="json") for i in new_items],
                               corrected_by=body.corrected_by))
        ext.line_items = new_items
        corrected.add("line_items")
        await session.execute(delete(LineItem).where(LineItem.invoice_id == inv.id))
        inv.line_items = [LineItem(position=i, description=li.description, quantity=li.quantity,
                                   unit_price=li.unit_price, amount=li.amount) for i, li in enumerate(new_items)]

    v = ext.flat()
    inv.fields = ext.model_dump(mode="json")
    inv.invoice_number, inv.invoice_number_norm = v["invoice_number"], normalize_invoice_number(v["invoice_number"])
    inv.supplier_name, inv.supplier_norm = v["supplier_name"], normalize_name(v["supplier_name"])
    inv.customer_name, inv.invoice_date = v["customer_name"], v["invoice_date"]
    inv.subtotal, inv.tax, inv.total = v["subtotal"], v["tax"], v["total"]
    inv.currency = v["currency"][:3] if v["currency"] else None

    kept = [Issue(i.code, i.severity, i.field, i.message) for i in inv.issues
            if i.code == "UNGROUNDED_VALUE" and i.field not in corrected]
    issues = kept + validate_invoice(ext, today=date.today(), low_confidence=settings.low_confidence)
    doc = await session.get(Document, inv.document_id)
    issues += await duplicate_issues(session, inv, doc)
    await session.execute(delete(ValidationIssue).where(ValidationIssue.invoice_id == inv.id))
    inv.issues = [ValidationIssue(code=i.code, severity=i.severity, field=i.field, message=i.message) for i in issues]

    has_errors = any(i.severity == "error" for i in issues)
    if body.approve and not has_errors:
        inv.review_status, inv.needs_review = "approved", False
    else:
        if corrected:
            inv.review_status = "corrected"
        inv.needs_review = needs_review(issues)

    pages = (await session.execute(select(DocumentPage.text).where(
        DocumentPage.document_id == inv.document_id, DocumentPage.page_no.between(inv.page_start, inv.page_end))
    )).scalars().all()
    inv.search_text = invoice_search_text(inv, "\n".join(pages))
    inv.embedding = (await asyncio.to_thread(embedder.embed, [inv.search_text]))[0]
    await session.commit()
    return inv
