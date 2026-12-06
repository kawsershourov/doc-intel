"""API response/request models."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class _ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class EventOut(_ORM):
    stage: str
    status: str
    message: str | None
    duration_ms: int | None
    created_at: datetime


class DocumentOut(_ORM):
    id: uuid.UUID
    filename: str
    file_type: str
    size_bytes: int
    status: str
    error_code: str | None
    error_message: str | None
    page_count: int | None
    processed_pages: int
    progress: float = 0.0
    attempts: int
    warnings: list[str] = []
    invoice_count: int = 0
    needs_review_count: int = 0
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class DocumentDetail(DocumentOut):
    events: list[EventOut] = []


class DocumentList(BaseModel):
    items: list[DocumentOut]
    total: int
    page: int
    page_size: int


class RejectedFile(BaseModel):
    filename: str
    code: str
    message: str


class UploadResult(BaseModel):
    documents: list[DocumentOut]
    rejected: list[RejectedFile]


class IssueOut(_ORM):
    id: uuid.UUID
    code: str
    severity: str
    field: str | None
    message: str


class LineItemOut(_ORM):
    position: int
    description: str | None
    quantity: Decimal | None
    unit_price: Decimal | None
    amount: Decimal | None


class InvoiceOut(_ORM):
    id: uuid.UUID
    document_id: uuid.UUID
    page_start: int
    page_end: int
    source: str
    invoice_number: str | None
    invoice_date: date | None
    supplier_name: str | None
    customer_name: str | None
    subtotal: Decimal | None
    tax: Decimal | None
    total: Decimal | None
    currency: str | None
    fields: dict[str, Any]
    needs_review: bool
    review_status: str
    line_items: list[LineItemOut]
    issues: list[IssueOut]
    updated_at: datetime
    filename: str | None = None


class DocumentResults(BaseModel):
    document: DocumentOut
    invoices: list[InvoiceOut]
