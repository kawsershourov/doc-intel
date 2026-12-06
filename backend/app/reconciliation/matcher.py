"""Normalisation helpers and cross-document invoice reconciliation."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from rapidfuzz import fuzz

_SUFFIXES = {"ltd", "limited", "inc", "incorporated", "llc", "gmbh", "co", "corp", "corporation", "plc", "sa",
             "ag", "bv", "pvt", "private", "company"}


def normalize_invoice_number(s: str | None) -> str | None:
    if not s:
        return None
    out = re.sub(r"[^A-Z0-9]", "", str(s).upper())
    out = re.sub(r"(?<!\d)0+(?=\d)", "", out)
    return out or None


def normalize_name(s: str | None) -> str | None:
    if not s:
        return None
    words = re.sub(r"[^\w\s]", " ", str(s).casefold()).split()
    while words and words[-1] in _SUFFIXES:
        words.pop()
    return " ".join(words) or None


# --------------------------------------------------------------------------- reconciliation

@dataclass
class InvoiceRecord:
    id: uuid.UUID
    document_id: uuid.UUID
    invoice_number: str | None
    supplier_name: str | None
    invoice_date: date | None
    subtotal: Decimal | None
    tax: Decimal | None
    total: Decimal | None
    currency: str | None
    line_count: int = 0


@dataclass
class Finding:
    kind: str  # matched | field_mismatch | missing_in_right | missing_in_left | duplicate_in_left | duplicate_in_right
    invoice_number: str | None
    left_id: uuid.UUID | None = None
    right_id: uuid.UUID | None = None
    field: str | None = None
    left_value: str | None = None
    right_value: str | None = None


@dataclass
class ReconciliationReport:
    findings: list[Finding] = field(default_factory=list)
    summary: dict[str, int] = field(default_factory=dict)


KINDS = ("matched", "field_mismatch", "missing_in_right", "missing_in_left", "duplicate_in_left",
         "duplicate_in_right")
_FUZZY_NUMBER = 92
_COMPARED = ("invoice_date", "subtotal", "tax", "total", "currency")


def _key(r: InvoiceRecord) -> tuple[str | None, str | None]:
    return normalize_invoice_number(r.invoice_number), normalize_name(r.supplier_name)


def _dedupe(records: list[InvoiceRecord], kind: str, findings: list[Finding]) -> list[InvoiceRecord]:
    """Keep the first record per (number, supplier); report later ones as duplicates on that side."""
    seen: dict[tuple, InvoiceRecord] = {}
    unique = []
    for r in records:
        k = _key(r)
        if k[0] is not None and k in seen:
            first = seen[k]
            # left_id/right_id here hold the first occurrence and the duplicate (same side)
            findings.append(Finding(kind, r.invoice_number, left_id=first.id, right_id=r.id))
            continue
        if k[0] is not None:
            seen[k] = r
        unique.append(r)
    return unique


_OCR_FOLD = str.maketrans({"O": "0", "I": "1", "L": "1", "S": "5", "B": "8", "Z": "2"})


def _ocr_fold(num: str) -> str:
    """Undo typical OCR letter/digit confusions next to digits (INV2026O0123 → INV202600123)."""
    return re.sub(r"(?<=\d)[OILSBZ]|[OILSBZ](?=\d)", lambda m: m.group(0).translate(_OCR_FOLD), num)


def _same_amount(a: Decimal, b: Decimal) -> bool:
    from app.validation.rules import tolerance  # local import: rules ← matcher would be circular

    return abs(a - b) <= tolerance(max(abs(a), abs(b)))


def _supplier_compatible(a: str | None, b: str | None) -> bool:
    return a is None or b is None or a == b


def _find(left: InvoiceRecord, pool: list[InvoiceRecord]) -> InvoiceRecord | None:
    num, sup = _key(left)
    if num is None:
        return None
    for r in pool:  # 1. exact number + supplier
        if _key(r) == (num, sup) and sup is not None:
            return r
    for r in pool:  # 2. number only, when a supplier is missing on one side
        rn, rs = _key(r)
        if rn == num and (sup is None or rs is None):
            return r
    for r in pool:  # 3. fuzzy number (OCR slips) with equal total and compatible supplier
        rn, rs = _key(r)
        if (rn and fuzz.ratio(_ocr_fold(num), _ocr_fold(rn)) >= _FUZZY_NUMBER and _supplier_compatible(sup, rs)
                and left.total is not None and r.total is not None and _same_amount(left.total, r.total)):
            return r
    return None


def _fmt(v: object) -> str | None:
    if v is None:
        return None
    return v.isoformat() if isinstance(v, date) else str(v)


def _compare(a: InvoiceRecord, b: InvoiceRecord) -> list[Finding]:
    out = []
    for f in _COMPARED:
        va, vb = getattr(a, f), getattr(b, f)
        if va is None or vb is None:
            continue
        same = _same_amount(va, vb) if isinstance(va, Decimal) else va == vb
        if not same:
            out.append(Finding("field_mismatch", a.invoice_number, a.id, b.id, f, _fmt(va), _fmt(vb)))
    if a.line_count and b.line_count and a.line_count != b.line_count:
        out.append(Finding("field_mismatch", a.invoice_number, a.id, b.id, "line_count", str(a.line_count),
                           str(b.line_count)))
    return out


def reconcile(left: list[InvoiceRecord], right: list[InvoiceRecord]) -> ReconciliationReport:
    findings: list[Finding] = []
    left_u = _dedupe(left, "duplicate_in_left", findings)
    right_u = _dedupe(right, "duplicate_in_right", findings)
    pool = list(right_u)
    summary = dict.fromkeys(KINDS, 0)
    summary["duplicate_in_left"] = sum(1 for f in findings if f.kind == "duplicate_in_left")
    summary["duplicate_in_right"] = sum(1 for f in findings if f.kind == "duplicate_in_right")
    for a in left_u:
        b = _find(a, pool)
        if b is None:
            findings.append(Finding("missing_in_right", a.invoice_number, left_id=a.id))
            summary["missing_in_right"] += 1
            continue
        pool.remove(b)
        diffs = _compare(a, b)
        if diffs:
            findings.extend(diffs)
            summary["field_mismatch"] += 1
        else:
            findings.append(Finding("matched", a.invoice_number, a.id, b.id))
            summary["matched"] += 1
    for b in pool:
        findings.append(Finding("missing_in_left", b.invoice_number, right_id=b.id))
        summary["missing_in_left"] += 1
    return ReconciliationReport(findings=findings, summary=summary)
