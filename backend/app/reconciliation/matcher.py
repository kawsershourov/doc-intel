"""Normalisation helpers and cross-document invoice reconciliation."""

from __future__ import annotations

import re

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
