"""Structured extraction schema: every scalar field carries value, confidence and evidence."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class FieldValue(BaseModel, Generic[T]):
    value: T | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence: str | None = None


class LineItem(BaseModel):
    description: str | None = None
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    amount: Decimal | None = None


class InvoiceExtraction(BaseModel):
    invoice_number: FieldValue[str] = Field(default_factory=FieldValue[str])
    invoice_date: FieldValue[date] = Field(default_factory=FieldValue[date])
    supplier_name: FieldValue[str] = Field(default_factory=FieldValue[str])
    customer_name: FieldValue[str] = Field(default_factory=FieldValue[str])
    subtotal: FieldValue[Decimal] = Field(default_factory=FieldValue[Decimal])
    tax: FieldValue[Decimal] = Field(default_factory=FieldValue[Decimal])
    total: FieldValue[Decimal] = Field(default_factory=FieldValue[Decimal])
    currency: FieldValue[str] = Field(default_factory=FieldValue[str])
    line_items: list[LineItem] = Field(default_factory=list)

    def flat(self) -> dict[str, Any]:
        return {f: getattr(self, f).value for f in FIELDS}


FIELDS: tuple[str, ...] = ("invoice_number", "invoice_date", "supplier_name", "customer_name",
                           "subtotal", "tax", "total", "currency")
MONEY_FIELDS: tuple[str, ...] = ("subtotal", "tax", "total")
REQUIRED_FIELDS: tuple[str, ...] = ("invoice_number", "invoice_date", "supplier_name", "total", "currency")
