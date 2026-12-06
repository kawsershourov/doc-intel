"""Find the invoice number printed after an "Invoice No / Number / #" label.

Shared by segmentation and the rule-based extractor. A candidate must contain a digit and must not
look like a date or an amount, so label words ("Invoice Number   Invoice Date"), dates and totals are
never read as the number. In a header row of labels the value is taken from the next line.
"""

from __future__ import annotations

import re

_LABEL = re.compile(r"(?i)\binvoice\s*(?:no\b\.?|number\b|#)\s*[:.#]?")
_TOKEN = re.compile(r"[A-Za-z0-9$][A-Za-z0-9$\-/]*(?: ?[/-] ?[A-Za-z0-9$][A-Za-z0-9$\-/]*)*")
_DATE_LIKE = re.compile(r"^\d{1,4}[-/.]\d{1,2}[-/.]\d{2,4}$")
_MONEY_LIKE = re.compile(r"^\d{1,3}(?:[.,']\d{3})*[.,]\d{2}$")


def _candidate(segment: str) -> str | None:
    for m in _TOKEN.finditer(segment):
        raw = m.group().strip("-/")
        compact = raw.replace(" ", "")
        if len(compact) >= 3 and re.search(r"\d", compact) and not _DATE_LIKE.match(compact) \
                and not _MONEY_LIKE.match(compact):
            return raw
    return None


def _line(text: str, start: int) -> tuple[str, int]:
    end = text.find("\n", start)
    end = len(text) if end == -1 else end
    return text[start:end], end


def find_invoice_number(text: str) -> tuple[str | None, bool]:
    """Return (number as printed, label_found). The number is None when a label has no readable value."""
    labels = list(_LABEL.finditer(text))
    for lab in labels:
        rest, end = _line(text, lab.end())
        found = _candidate(rest)
        if found:
            return found, True
        if not re.search(r"\d", rest) and end < len(text):  # a row of labels: the values are on the next line
            nxt, _ = _line(text, end + 1)
            found = _candidate(nxt)
            if found:
                return found, True
    return None, bool(labels)


def compact_number(number: str) -> str:
    return number.replace(" ", "").upper()
