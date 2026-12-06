"""Database-backed duplicate detection (invoice number + supplier, and identical file hash)."""

from __future__ import annotations

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document, Invoice
from app.validation.rules import Issue


async def duplicate_issues(session: AsyncSession, invoice: Invoice, document: Document) -> list[Issue]:
    issues: list[Issue] = []
    if invoice.invoice_number_norm:
        supplier_match = (Invoice.supplier_norm == invoice.supplier_norm) if invoice.supplier_norm \
            else Invoice.supplier_norm.is_(None)
        stmt = (select(Invoice.id, Document.filename).join(Document, Document.id == Invoice.document_id)
                .where(and_(Invoice.invoice_number_norm == invoice.invoice_number_norm, supplier_match,
                            Invoice.id != invoice.id)).limit(3))
        dupes = (await session.execute(stmt)).all()
        if dupes:
            where = ", ".join(sorted({fn for _, fn in dupes}))
            issues.append(Issue("DUPLICATE_INVOICE", "warning", "invoice_number",
                                f"Invoice {invoice.invoice_number} from this supplier already exists (in {where})."))
    stmt = select(Document.filename).where(Document.sha256 == document.sha256, Document.id != document.id).limit(3)
    same_file = (await session.execute(stmt)).scalars().all()
    if same_file:
        issues.append(Issue("DUPLICATE_FILE", "warning", None,
                            f"An identical file was already uploaded ({', '.join(sorted(set(same_file)))})."))
    return issues
