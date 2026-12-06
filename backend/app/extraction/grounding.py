"""Anti-hallucination: every extracted value must be traceable to the source text."""

from __future__ import annotations

import re
from decimal import Decimal

from rapidfuzz import fuzz

from app.extraction.money import detect_currency, parse_money
from app.extraction.schema import FIELDS, FieldValue, InvoiceExtraction

_FUZZY = 90
_MONEY_TOKEN = re.compile(r"\(?-?\d[\d.,' ]*\d\)?|\d")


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
    return any(parse_money(tok) == value for tok in _MONEY_TOKEN.findall(source))


def _is_grounded(field: str, fv: FieldValue, source: str, source_norm: str) -> bool:
    value = fv.value
    if field in ("subtotal", "tax", "total"):
        if fv.evidence and _found(fv.evidence, source_norm) and parse_money(fv.evidence) == value:
            return True
        return _money_in_source(value, source)
    if field == "invoice_date":
        return _found(fv.evidence, source_norm) or value.isoformat() in source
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
