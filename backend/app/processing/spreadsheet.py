"""Spreadsheet parsing (XLSX, XLS, CSV): every sheet, header-row detection, column mapping."""

from __future__ import annotations

import csv
import re
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from app.processing.types import ExtractedDocument, FileType, PageText, ProcessingError, SheetTable

SYNONYMS: dict[str, set[str]] = {
    "invoice_number": {"invoice no", "invoice #", "inv no", "invoice number", "bill no", "invoice",
                       "inv #", "invoice id", "inv number", "invoice num", "document no", "invoice ref"},
    "invoice_date": {"invoice date", "date", "inv date", "bill date", "issue date", "document date"},
    "supplier_name": {"supplier", "vendor", "supplier name", "vendor name", "seller", "from", "billed by"},
    "customer_name": {"customer", "client", "customer name", "client name", "bill to", "buyer", "sold to"},
    "subtotal": {"subtotal", "sub total", "net", "net amount", "amount before tax", "net total"},
    "tax": {"tax", "vat", "gst", "tax amount", "vat amount", "sales tax"},
    "total": {"total", "grand total", "amount due", "total amount", "invoice total", "invoice amount", "gross",
              "gross amount", "total due"},
    "currency": {"currency", "curr", "ccy", "currency code"},
    "description": {"description", "item", "item description", "product", "service", "details"},
    "quantity": {"qty", "quantity", "units"},
    "unit_price": {"unit price", "price", "rate", "unit cost"},
    "amount": {"amount", "line total", "line amount", "extended price", "ext price"},
}

_HEADER_SCAN_ROWS = 20


def _norm(col: str) -> str:
    s = re.sub(r"[_\-.:/()]+", " ", str(col).lower())
    return re.sub(r"\s+", " ", s).strip()


def map_columns(columns: list[str]) -> dict[str, str]:
    """Map canonical field name → source column name using the synonym table."""
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for field, names in SYNONYMS.items():
        for col in columns:
            if col not in used and _norm(col) in names:
                mapping[field] = col
                used.add(col)
                break
    return mapping


def _clean(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, float) and pd.isna(v):
        return None
    if isinstance(v, datetime):
        return v.date().isoformat() if (v.hour, v.minute, v.second) == (0, 0, 0) else v.isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


def _find_header(rows: list[list[Any]]) -> int | None:
    fallback = None
    for i, row in enumerate(rows[:_HEADER_SCAN_ROWS]):
        cells = [str(c) for c in row if c is not None and str(c).strip()]
        if len(cells) >= 3 and len(map_columns(cells)) >= 2:
            return i
        if fallback is None and len(cells) >= 2:
            fallback = i
    return fallback


def _to_table(name: str, raw_rows: list[list[Any]]) -> SheetTable | None:
    numbered = [(n, [_clean(c) for c in r]) for n, r in enumerate(raw_rows, start=1)]
    numbered = [(n, r) for n, r in numbered if any(c is not None for c in r)]
    if not numbered:
        return None
    rows = [r for _, r in numbered]
    h = _find_header(rows)
    if h is None:
        return None
    columns: list[str] = []
    for i, c in enumerate(rows[h]):
        base = str(c).strip() if c is not None else f"col_{i + 1}"
        col, k = base, 2
        while col in columns:
            col, k = f"{base}_{k}", k + 1
        columns.append(col)
    records, row_numbers = [], []
    for n, r in numbered[h + 1:]:
        rec = {columns[i]: (r[i] if i < len(r) else None) for i in range(len(columns))}
        if any(v is not None for v in rec.values()):
            records.append(rec)
            row_numbers.append(n)
    return SheetTable(sheet_name=name, columns=columns, rows=records, row_numbers=row_numbers)


def _read_xlsx(path: Path) -> list[tuple[str, list[list[Any]]]]:
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    try:
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            return [(ws.title, [list(r) for r in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]
        finally:
            wb.close()
    except (zipfile.BadZipFile, InvalidFileException, KeyError, OSError, ValueError, EOFError) as exc:
        raise ProcessingError("CORRUPT_FILE", f"Unreadable XLSX: {exc}"[:300]) from exc


def _read_xls(path: Path) -> list[tuple[str, list[list[Any]]]]:
    import xlrd

    try:
        wb = xlrd.open_workbook(path)
    except (xlrd.XLRDError, xlrd.compdoc.CompDocError, OSError, ValueError, AssertionError) as exc:
        raise ProcessingError("CORRUPT_FILE", f"Unreadable XLS: {exc}"[:300]) from exc
    out = []
    for sh in wb.sheets():
        rows = []
        for r in range(sh.nrows):
            row = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    row.append(xlrd.xldate_as_datetime(cell.value, wb.datemode))
                elif cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    row.append(None)
                else:
                    row.append(cell.value)
            rows.append(row)
        out.append((sh.name, rows))
    return out


def _read_csv(path: Path) -> list[tuple[str, list[list[Any]]]]:
    last: Exception | None = None
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            df = pd.read_csv(path, sep=None, engine="python", header=None, dtype=str,
                             keep_default_na=False, encoding=enc, skip_blank_lines=False)
            return [(path.stem or "CSV", df.values.tolist())]
        except UnicodeDecodeError as exc:
            last = exc
        except (pd.errors.ParserError, pd.errors.EmptyDataError, csv.Error) as exc:
            raise ProcessingError("CORRUPT_FILE", f"Unreadable CSV: {exc}"[:300]) from exc
    raise ProcessingError("CORRUPT_FILE", f"Unreadable CSV encoding: {last}"[:300])


def _render_text(table: SheetTable) -> str:
    lines = [f"Sheet: {table.sheet_name}", " | ".join(table.columns)]
    for i, row in enumerate(table.rows, start=1):
        lines.append(f"Row {i}: " + "; ".join(f"{k}: {v}" for k, v in row.items() if v is not None))
    return "\n".join(lines)


def extract_spreadsheet(path: Path, file_type: FileType) -> ExtractedDocument:
    readers = {FileType.XLSX: _read_xlsx, FileType.XLS: _read_xls, FileType.CSV: _read_csv}
    sheets = readers[file_type](path)
    tables: list[SheetTable] = []
    warnings: list[str] = []
    for name, raw in sheets:
        t = _to_table(name, raw)
        if t is None:
            warnings.append(f"sheet '{name}': no data")
            continue
        tables.append(t)
    if not tables:
        raise ProcessingError("CORRUPT_FILE", "No readable data in any sheet.")
    pages = [PageText(page_no=i + 1, text=_render_text(t), method="sheet") for i, t in enumerate(tables)]
    return ExtractedDocument(file_type=file_type, pages=pages, tables=tables, warnings=warnings)
