"""Split a multi-page document into per-invoice page ranges."""

from __future__ import annotations

import re

from app.processing.types import PageText

_HEADER = re.compile(r"(?i)\b(tax\s+)?invoice\b")
_NUMBER = re.compile(r"(?i)invoice\s*(?:no|number|#)[.:\s]*([A-Z0-9][A-Z0-9\-/]{2,})")
_HEAD_CHARS = 600


def _invoice_number(text: str) -> str | None:
    head = text[:_HEAD_CHARS]
    if not _HEADER.search(head):
        return None
    m = _NUMBER.search(head)
    return m.group(1).upper() if m else None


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
