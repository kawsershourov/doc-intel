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


# One number: digits with . , ' separators. A space groups thousands only in the integer part
# ("1 234 567,89"), never after a decimal part, so "15.00 115.00" stays two numbers.
_NUM_TOKEN = re.compile(r"(?<![\d.,])(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?(?![\d.,])|\d[\d.,']*)")


def money_values_in(text: str) -> set[Decimal]:
    """Every amount printed in `text`, read one number at a time (percentages skipped), as absolute values."""
    out: set[Decimal] = set()
    for m in _NUM_TOKEN.finditer(text):
        if text[m.end():].lstrip().startswith("%"):
            continue
        value = parse_money(m.group())
        if value is not None:
            out.add(abs(value))
    return out


def parse_number(raw: object) -> Decimal | None:
    """Parse one number in any common thousands/decimal convention; no rounding.

    Percentages are ignored, and a string holding two or more other numbers returns None:
    gluing "15% 1,045.08" into 151045.08 would invent a value.
    """
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float, Decimal)):
        return _to_decimal(str(raw))
    text = str(raw).strip().replace("−", "-")  # Unicode minus sign
    tokens = [m for m in _NUM_TOKEN.finditer(text) if not text[m.end():].lstrip().startswith("%")]
    if len(tokens) != 1:
        return None
    m = tokens[0]
    raw_before, after = text[:m.start()], text[m.end():].lstrip()
    no_cents = m.group().endswith(",") and after.startswith("-")  # German "1.234,-" / "12,--"
    # A minus is a sign when it touches the amount or its currency ("-5", "-$5", "USD -5") or stands alone
    # before it; a dash after a word and a space ("Total - 1,150.00") is a separator.
    touching = re.search(r"(?<![A-Za-z0-9])-(?:[^\w\s]|[A-Z]{3}\s?)?$", raw_before)
    alone = re.fullmatch(r"\s*-\s*(?:[^\w\s]\s*)?", raw_before)
    in_parens = raw_before.rstrip().endswith("(") and after.startswith(")")
    negative = in_parens or bool(touching or alone) or (after.startswith("-") and not no_cents)
    s = re.sub(r"[^\d.,]", "", m.group().rstrip(".,'"))
    if no_cents:  # the comma was the decimal separator, so any "." groups thousands
        s = s.replace(".", "").replace(",", "")
    if "." in s and "," in s:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        thou = "," if dec == "." else "."
        s = s.replace(thou, "").replace(dec, ".")
    elif "," in s:
        parts = s.split(",")
        s = s.replace(",", ".") if len(parts) == 2 and len(parts[1]) in (1, 2) else s.replace(",", "")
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
