"""Locale-tolerant parsing of money, dates and currencies."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from dateutil import parser as dateparser

_ISO_4217_CODES = """
AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BRL BSD BTN BWP BYN
BZD CAD CDF CHF CLP CNY COP CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS
GIP GMD GNF GTQ GYD HKD HNL HTG HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW
KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MYR MZN NAD
NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD
SHP SLE SOS SRD SSP STN SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VES VND
VUV WST XAF XCD XOF XPF YER ZAR ZMW ZWL
"""
ISO_4217: frozenset[str] = frozenset(_ISO_4217_CODES.split())

_SYMBOLS = {"€": "EUR", "£": "GBP", "৳": "BDT", "¥": "JPY", "₹": "INR", "₩": "KRW", "₽": "RUB", "$": "USD"}
_CODE_RE = re.compile(r"\b([A-Za-z]{3})\b")
_CENT = Decimal("0.01")


def _to_decimal(s: str) -> Decimal | None:
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


# One number: digits with . , ' separators; a space only as a thousands separator (followed by 3 digits).
_NUM_TOKEN = re.compile(r"(?<![\d.,])\d(?:[\d.,']|[ \u00a0\u202f](?=\d{3}(?![\d])))*")


def parse_number(raw: object) -> Decimal | None:
    """Parse one number in any common thousands/decimal convention; no rounding.

    Percentages are ignored, and a string holding two or more other numbers returns None:
    gluing "15% 1,045.08" into 151045.08 would invent a value.
    """
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float, Decimal)):
        return _to_decimal(str(raw))
    text = str(raw).strip()
    tokens = [m for m in _NUM_TOKEN.finditer(text) if not text[m.end():].lstrip().startswith("%")]
    if len(tokens) != 1:
        return None
    m = tokens[0]
    before, after = text[:m.start()].rstrip(), text[m.end():].lstrip()
    minus_before = re.search(r"(?<![A-Za-z])-\s*(?:[^\w\s]|[A-Z]{3})?\s*$", before)  # "-$5", "USD -5"
    negative = (before.endswith("(") and after.startswith(")")) or bool(minus_before) or after.startswith("-")
    s = re.sub(r"[^\d.,]", "", m.group().rstrip(".,'"))
    if "." in s and "," in s:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        thou = "," if dec == "." else "."
        s = s.replace(thou, "").replace(dec, ".")
    elif "," in s:
        parts = s.split(",")
        s = s.replace(",", ".") if len(parts) == 2 and len(parts[1]) == 2 else s.replace(",", "")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    if not re.fullmatch(r"\d+(\.\d+)?", s):
        return None
    value = _to_decimal(s)
    return -value if (value is not None and negative) else value


def parse_money(raw: object) -> Decimal | None:
    value = parse_number(raw)
    return value.quantize(_CENT) if value is not None else None


def detect_currency(text: str | None) -> str | None:
    if not text:
        return None
    for m in _CODE_RE.finditer(text):
        code = m.group(1).upper()
        if code in ISO_4217:
            return code
    for sym, code in _SYMBOLS.items():
        if sym in text:
            return code
    return None


_NUMERIC_DATE = re.compile(r"^\s*(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})\s*$")


def parse_date(raw: object) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    s = str(raw).strip()
    if not s or not re.search(r"\d", s):
        return None
    try:
        if re.match(r"^\d{4}-\d{2}-\d{2}", s):
            return date.fromisoformat(s[:10])
        m = _NUMERIC_DATE.match(s)
        if m:
            a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            y = y + 2000 if y < 100 else y
            day_first = a > 12
            return date(y, b, a) if day_first else date(y, a, b)
        return dateparser.parse(s, fuzzy=False).date()
    except (ValueError, OverflowError, dateparser.ParserError):
        return None
