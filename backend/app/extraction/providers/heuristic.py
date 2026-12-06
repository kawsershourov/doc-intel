"""Rule-based extractor: offline baseline and deterministic test double."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from app.extraction.money import detect_currency, parse_date, parse_money, parse_number
from app.extraction.schema import FieldValue, InvoiceExtraction, LineItem
from app.processing.invoice_number import find_invoice_number

_CONF = 0.6
_PATTERNS: dict[str, re.Pattern[str]] = {
    "invoice_date": re.compile(r"(?im)^\s*(?:invoice\s+)?date\s*:?\s*(.+?)\s*$"),
    "supplier_name": re.compile(r"(?im)^\s*(?:from|supplier|vendor|seller)\s*:\s*(.+?)\s*$"),
    "customer_name": re.compile(r"(?im)^\s*(?:bill\s*to|customer|client|sold\s*to)\s*:\s*(.+?)\s*$"),
    "subtotal": re.compile(r"(?im)^\s*sub\s*-?\s*total\s*:?\s*(.+?)\s*$"),
    # the rate ("15%", "(15%)") is skipped so it is never read into the amount
    "tax": re.compile(r"(?im)^\s*(?:tax|vat|gst)(?:\s*\(?\s*\d+(?:[.,]\d+)?\s*%\s*\)?)?(?:\s*\([^)]*\))?"
                      r"\s*:?\s*(.+?)\s*$"),
    "total": re.compile(r"(?im)^\s*(?:grand\s+)?total(?:\s+due)?\s*:?\s*(.+?)\s*$"),
    "currency": re.compile(r"(?im)^\s*currency\s*:\s*([A-Za-z]{3})\b"),
}
_PARSERS: dict[str, Callable[[str], Any]] = {
    "invoice_date": parse_date,
    "subtotal": parse_money,
    "tax": parse_money,
    "total": parse_money,
    "currency": lambda s: s.upper(),
}
_CUR = r"(?:[$€£¥]|[A-Z]{3})"  # a symbol or ISO code printed before or after an amount
_LINE = re.compile(rf"^\s*(?P<desc>.*?[A-Za-z].*?)\s+(?P<qty>\d+(?:[.,]\d+)?)\s+(?:{_CUR}\s?)?(?P<price>[\d.,]*\d)"
                   rf"(?:\s?{_CUR})?\s+(?:{_CUR}\s?)?(?P<amount>[\d.,]*\d)(?:\s?{_CUR})?\s*$")


class HeuristicProvider:
    name = "heuristic"

    async def extract(self, text: str) -> InvoiceExtraction:
        return extract_heuristic(text)


def extract_heuristic(text: str) -> InvoiceExtraction:
    out: dict[str, Any] = {}
    number, _ = find_invoice_number(text)
    if number:
        out["invoice_number"] = FieldValue(value=number, confidence=_CONF, evidence=number)
    for field, pattern in _PATTERNS.items():
        m = pattern.search(text)
        if not m:
            continue
        value = _PARSERS.get(field, lambda s: s.strip())(m.group(1))
        if value is None or value == "":
            continue
        out[field] = FieldValue(value=value, confidence=_CONF, evidence=m.group(0).strip())
    if "currency" not in out:
        total_line = out["total"].evidence if "total" in out else None
        code = detect_currency(total_line) or detect_currency(text)
        if code:
            out["currency"] = FieldValue(value=code, confidence=_CONF * 0.8, evidence=code)
    out["line_items"] = _line_items(text)
    return InvoiceExtraction(**out)


def _line_items(text: str) -> list[LineItem]:
    items = []
    for line in text.splitlines():
        m = _LINE.match(line)
        if not m or re.search(r"(?i)\b(total|subtotal|tax|vat|date|invoice)\b", m.group("desc")):
            continue
        items.append(LineItem(description=m.group("desc").strip(), quantity=parse_number(m.group("qty")),
                              unit_price=parse_money(m.group("price")), amount=parse_money(m.group("amount"))))
    return items
