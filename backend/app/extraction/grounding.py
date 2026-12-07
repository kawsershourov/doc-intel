"""Anti-hallucination: every extracted value must be traceable to the source text."""

from __future__ import annotations

import contextlib
import re
from datetime import date
from decimal import Decimal

from rapidfuzz import fuzz

from app.extraction.money import detect_currency, money_values_in, parse_date, parse_money
from app.extraction.schema import FIELDS, FieldValue, InvoiceExtraction

_FUZZY = 90  # names only: OCR and the model may differ by a letter; identifiers must match exactly
_MONTH = r"[A-Za-z]{3,9}\.?"
_DATE_PATTERNS = (
    re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b"),
    re.compile(r"\b\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}\b"),
    re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTH},?\s+\d{{4}}\b"),
    re.compile(rf"\b{_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}\b"),
)
_NUMERIC = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})$")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().casefold()


def _found(needle: str | None, haystack_norm: str) -> bool:
    if not needle:
        return False
    n = _norm(needle)
    if not n:
        return False
    if n in haystack_norm:
        return True
    return len(n) >= 4 and fuzz.partial_ratio(n, haystack_norm) >= _FUZZY


def _money_in_source(value: Decimal, source: str) -> bool:
    return abs(value) in money_values_in(source)


def _dates_in(source: str) -> set[date]:
    """Every date printed in `source`; numeric dates count under both day-first and month-first readings."""
    found: set[date] = set()
    for pattern in _DATE_PATTERNS:
        for m in pattern.finditer(source):
            raw = m.group()
            n = _NUMERIC.match(raw)
            if n:
                a, b, y = int(n.group(1)), int(n.group(2)), int(n.group(3))
                y = y + 2000 if y < 100 else y
                for month, day in ((a, b), (b, a)):
                    with contextlib.suppress(ValueError):  # 13/01 has only one valid reading
                        found.add(date(y, month, day))
                continue
            d = parse_date(raw)
            if d:
                found.add(d)
    return found


def _identifier_in(value: str, source: str) -> bool:
    """Exact match, ignoring only case and whitespace inside the value ("2026/0042" vs "2026 / 0042")."""
    compact = re.sub(r"\s+", "", value)
    if not compact:
        return False
    body = r"\s*".join(re.escape(c) for c in compact)
    return re.search(rf"(?<![A-Za-z0-9]){body}(?![A-Za-z0-9])", source, re.IGNORECASE) is not None


def _is_grounded(field: str, fv: FieldValue, source: str, source_norm: str) -> bool:
    value = fv.value
    if field in ("subtotal", "tax", "total"):
        if fv.evidence and _found(fv.evidence, source_norm) and parse_money(fv.evidence) == value:
            return True
        return _money_in_source(value, source)
    if field == "invoice_date":
        return value in _dates_in(source)
    if field == "invoice_number":
        return _identifier_in(str(value), source)
    if field == "currency":
        if _found(str(value), source_norm):
            return True
        return bool(fv.evidence) and _found(fv.evidence, source_norm) and detect_currency(fv.evidence) == value
    return _found(str(value), source_norm)


def ground(ext: InvoiceExtraction, source: str) -> tuple[InvoiceExtraction, list[str]]:
    """Null every value that cannot be found in `source`; return (grounded copy, ungrounded field names)."""
    source_norm = _norm(source)
    out = ext.model_copy(deep=True)
    ungrounded: list[str] = []
    for field in FIELDS:
        fv: FieldValue = getattr(out, field)
        if fv.value is None:
            continue
        if not _is_grounded(field, fv, source, source_norm):
            setattr(out, field, FieldValue())
            ungrounded.append(field)
    out.line_items = [
        li for li in out.line_items
        if (li.amount is not None and _money_in_source(li.amount, source))
        or (li.description and _found(li.description, source_norm))
    ]
    return out, ungrounded
