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


def parse_number(raw: object) -> Decimal | None:
    """Parse a number with any common thousands/decimal convention; no rounding."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float, Decimal)):
        return _to_decimal(str(raw))
    s = str(raw).strip()
    if not s or not re.search(r"\d", s):
        return None
    negative = (s.startswith("(") and s.endswith(")")) or s.startswith("-") or s.endswith("-") or "-" in s[:4]
    s = re.sub(r"[A-Za-z]{3}", "", s)  # currency codes
    s = re.sub(r"[^\d.,]", "", s)  # symbols, spaces, apostrophes, signs
    if not s:
        return None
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
