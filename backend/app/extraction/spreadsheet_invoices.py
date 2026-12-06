"""Deterministic invoice extraction from parsed spreadsheet tables (no LLM needed)."""

from __future__ import annotations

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


def _field(field: str, v: Any, evidence: str) -> FieldValue:
    value = _convert(field, v)
    return FieldValue(value=value, confidence=1.0 if value is not None else 0.0,
                      evidence=evidence if value is not None else None)


def _row_ref(table: SheetTable, i: int) -> str:
    n = table.row_numbers[i] if i < len(table.row_numbers) else i + 2
    return f"{table.sheet_name}!R{n}"


def invoices_from_tables(tables: list[SheetTable]) -> list[InvoiceExtraction]:
    out: list[InvoiceExtraction] = []
    for table in tables:
        m = map_columns(table.columns)
        if "invoice_number" not in m and "total" not in m:
            continue
        line_mode = "invoice_number" in m and "description" in m and ("amount" in m or "unit_price" in m)
        if line_mode:
            out.extend(_from_line_rows(table, m))
        else:
            for i, row in enumerate(table.rows):
                ref = _row_ref(table, i)
                fields = {f: _field(f, row.get(m[f]), ref) for f in FIELDS if f in m}
                if any(fv.value is not None for fv in fields.values()):
                    out.append(InvoiceExtraction(**fields))
    return out


def _from_line_rows(table: SheetTable, m: dict[str, str]) -> list[InvoiceExtraction]:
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
                fv = _field(f, table.rows[i].get(m[f]), _row_ref(table, i))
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
