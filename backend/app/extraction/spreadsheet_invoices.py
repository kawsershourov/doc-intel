"""Deterministic invoice extraction from parsed spreadsheet tables (no LLM needed)."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from app.extraction.money import parse_date, parse_money, parse_number
from app.extraction.schema import FIELDS, FieldValue, InvoiceExtraction, LineItem
from app.processing.spreadsheet import map_columns
from app.processing.types import SheetTable

_LINE_FIELDS = ("description", "quantity", "unit_price", "amount")


def _as_text(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip()
    return s or None


def _convert(field: str, v: Any) -> Any:
    if field in ("subtotal", "tax", "total"):
        return parse_money(v)
    if field == "invoice_date":
        return parse_date(v)
    if field == "currency":
        s = _as_text(v)
        return s.upper() if s else None
    return _as_text(v)


_NUMERIC_DATE = re.compile(r"^\s*(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})\s*$")
_AMBIGUOUS_DATE_CONFIDENCE = 0.5  # below the review threshold: a person decides 05/03 vs 03/05


def _date_order(values: list[Any]) -> str | None:
    """'dmy' or 'mdy' when some value in the column proves the order (a part above 12), else None."""
    day_first = month_first = False
    for v in values:
        m = _NUMERIC_DATE.match(v) if isinstance(v, str) else None
        if m:
            day_first |= int(m.group(1)) > 12
            month_first |= int(m.group(2)) > 12
    if day_first != month_first:
        return "dmy" if day_first else "mdy"
    return None


def _date_value(v: Any, order: str | None) -> tuple[date | None, bool]:
    """Parse a cell as a date in the column's order; the flag says the reading is a guess."""
    m = _NUMERIC_DATE.match(v) if isinstance(v, str) else None
    if not m:
        return parse_date(v), False
    a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    y = y + 2000 if y < 100 else y
    if order is None:
        return parse_date(v), a != b and a <= 12 and b <= 12
    try:
        return (date(y, b, a) if order == "dmy" else date(y, a, b)), False
    except ValueError:
        return None, False


def _field(field: str, v: Any, evidence: str, date_order: str | None = None) -> FieldValue:
    ambiguous = False
    if field == "invoice_date":
        value, ambiguous = _date_value(v, date_order)
    else:
        value = _convert(field, v)
    if value is None:
        return FieldValue(value=None, confidence=0.0, evidence=None)
    return FieldValue(value=value, confidence=_AMBIGUOUS_DATE_CONFIDENCE if ambiguous else 1.0, evidence=evidence)


def _row_ref(table: SheetTable, i: int) -> str:
    n = table.row_numbers[i] if i < len(table.row_numbers) else i + 2
    return f"{table.sheet_name}!R{n}"


def invoices_from_tables(tables: list[SheetTable]) -> list[InvoiceExtraction]:
    out: list[InvoiceExtraction] = []
    for table in tables:
        m = map_columns(table.columns)
        line_mode = "invoice_number" in m and "description" in m and ("amount" in m or "unit_price" in m)
        if not line_mode and "total" not in m and "amount" in m:  # a register's single "Amount" is the total
            m["total"] = m.pop("amount")
        if "invoice_number" not in m and "total" not in m:
            continue
        order = _date_order([r.get(m["invoice_date"]) for r in table.rows]) if "invoice_date" in m else None
        if line_mode:
            out.extend(_from_line_rows(table, m, order))
        else:
            for i, row in enumerate(table.rows):
                ref = _row_ref(table, i)
                fields = {f: _field(f, row.get(m[f]), ref, order) for f in FIELDS if f in m}
                if any(fv.value is not None for fv in fields.values()):
                    out.append(InvoiceExtraction(**fields))
    return out


def _from_line_rows(table: SheetTable, m: dict[str, str], order: str | None) -> list[InvoiceExtraction]:
    groups: dict[str, list[int]] = {}
    for i, row in enumerate(table.rows):
        key = _as_text(row.get(m["invoice_number"]))
        if key:
            groups.setdefault(key, []).append(i)
    result = []
    for idxs in groups.values():
        fields: dict[str, FieldValue] = {}
        for f in FIELDS:
            if f not in m:
                continue
            for i in idxs:  # first non-empty value in the group
                fv = _field(f, table.rows[i].get(m[f]), _row_ref(table, i), order)
                if fv.value is not None:
                    fields[f] = fv
                    break
        items = []
        for i in idxs:
            row = table.rows[i]
            items.append(LineItem(
                description=_as_text(row.get(m["description"])),
                quantity=parse_number(row.get(m["quantity"])) if "quantity" in m else None,
                unit_price=parse_money(row.get(m["unit_price"])) if "unit_price" in m else None,
                amount=parse_money(row.get(m["amount"])) if "amount" in m else None,
            ))
        result.append(InvoiceExtraction(**fields, line_items=items))
    return result
