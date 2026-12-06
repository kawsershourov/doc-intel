"""Validation rules for extracted invoices. Pure functions: no I/O."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from app.extraction.money import ISO_4217
from app.extraction.schema import FIELDS, MONEY_FIELDS, REQUIRED_FIELDS, InvoiceExtraction

Severity = Literal["error", "warning"]
REVIEW_CODES = frozenset({"LOW_CONFIDENCE", "DUPLICATE_INVOICE", "DUPLICATE_FILE", "UNGROUNDED_VALUE"})


@dataclass(frozen=True)
class Issue:
    code: str
    severity: Severity
    field: str | None
    message: str

    def to_dict(self) -> dict:
        return asdict(self)


def tolerance(x: Decimal) -> Decimal:
    return max(Decimal("0.01"), abs(x) * Decimal("0.005"))


def validate_invoice(inv: InvoiceExtraction, *, today: date, low_confidence: float = 0.7) -> list[Issue]:
    issues: list[Issue] = []
    v = inv.flat()

    for f in FIELDS:
        if v[f] is None:
            required = f in REQUIRED_FIELDS
            issues.append(Issue("MISSING_FIELD", "error" if required else "warning", f,
                                f"{f.replace('_', ' ').capitalize()} is missing."))

    for f in MONEY_FIELDS:
        if v[f] is not None and v[f] < 0:
            issues.append(Issue("NEGATIVE_AMOUNT", "warning", f, f"{f.capitalize()} is negative ({v[f]})."))

    subtotal, tax, total = v["subtotal"], v["tax"], v["total"]
    if subtotal is not None and tax is not None and total is not None:
        diff = subtotal + tax - total
        if abs(diff) > tolerance(total):
            issues.append(Issue("TOTAL_MISMATCH", "error", "total",
                                f"Subtotal {subtotal} + tax {tax} = {subtotal + tax}, but total is {total}."))

    amounts = [li.amount for li in inv.line_items if li.amount is not None]
    if amounts and subtotal is not None:
        line_sum = sum(amounts, Decimal("0"))
        if abs(line_sum - subtotal) > tolerance(subtotal):
            issues.append(Issue("SUBTOTAL_LINE_MISMATCH", "error", "subtotal",
                                f"Line items sum to {line_sum}, but subtotal is {subtotal}."))

    for i, li in enumerate(inv.line_items):
        if li.quantity is not None and li.unit_price is not None and li.amount is not None:
            expected = li.quantity * li.unit_price
            if abs(expected - li.amount) > tolerance(li.amount):
                issues.append(Issue("LINE_AMOUNT_MISMATCH", "warning", f"line_items[{i}]",
                                    f"{li.quantity} × {li.unit_price} = {expected}, but amount is {li.amount}."))

    if v["invoice_date"] is not None and v["invoice_date"] > today:
        issues.append(Issue("FUTURE_DATE", "error", "invoice_date",
                            f"Invoice date {v['invoice_date']} is in the future."))

    if v["currency"] is not None and v["currency"] not in ISO_4217:
        issues.append(Issue("INVALID_CURRENCY", "error", "currency",
                            f"'{v['currency']}' is not an ISO 4217 currency code."))

    for f in FIELDS:
        fv = getattr(inv, f)
        if fv.value is not None and fv.confidence < low_confidence:
            issues.append(Issue("LOW_CONFIDENCE", "warning", f,
                                f"Low extraction confidence ({fv.confidence:.2f}) for {f}."))
    return issues


def ungrounded_issues(fields: list[str]) -> list[Issue]:
    return [Issue("UNGROUNDED_VALUE", "warning", f,
                  f"The AI returned a value for {f} that was not found in the document; it was discarded.")
            for f in fields]


def needs_review(issues: list[Issue]) -> bool:
    return any(i.severity == "error" or i.code in REVIEW_CODES for i in issues)
