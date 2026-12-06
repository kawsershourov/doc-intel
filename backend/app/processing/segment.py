"""Split a multi-page document into per-invoice page ranges."""

from __future__ import annotations

import re

from app.processing.invoice_number import compact_number, find_invoice_number
from app.processing.types import PageText

_HEADER = re.compile(r"(?i)\b(tax\s+)?invoice\b")
_HEAD_CHARS = 600
UNREADABLE = "?"  # a first page whose number OCR could not read


def _invoice_number(text: str) -> str | None:
    head = text[:_HEAD_CHARS]
    if not _HEADER.search(head):
        return None
    number, labelled = find_invoice_number(head)
    if number:
        return compact_number(number)
    return UNREADABLE if labelled else None


def segment_pages(pages: list[PageText]) -> list[tuple[int, int]]:
    """Return 1-based inclusive (start, end) page ranges, one per invoice.

    A page starts a new invoice when its header carries an invoice number different from the
    current segment's; pages without one are continuation pages of the current segment.
    """
    if not pages:
        return []
    segments: list[list[int]] = []
    current: str | None = None
    for page in pages:
        number = _invoice_number(page.text)
        if number == UNREADABLE:  # an invoice-number label means a first page, even when the number is garbled
            number = f"{UNREADABLE}{page.page_no}"
        if not segments or (number is not None and number != current):
            if segments and current is None and number is not None:
                # leading pages without a header belong to the first invoice found
                segments[-1][1] = page.page_no
                current = number
                continue
            segments.append([page.page_no, page.page_no])
            current = number if number is not None else current
        else:
            segments[-1][1] = page.page_no
    return [(s, e) for s, e in segments]
