from decimal import Decimal

import pytest

from app.processing.spreadsheet import extract_spreadsheet, map_columns
from app.processing.types import FileType, ProcessingError
from tests.fixtures.factory import make_csv, make_invoice, make_xls, make_xlsx, register_rows


def test_xlsx_multiple_sheets(tmp_path):
    rows_a = register_rows([make_invoice(1), make_invoice(2)])
    rows_b = register_rows([make_invoice(3)])
    p = make_xlsx(tmp_path / "multi.xlsx", {"January": rows_a, "February": rows_b})
    doc = extract_spreadsheet(p, FileType.XLSX)
    assert [t.sheet_name for t in doc.tables] == ["January", "February"]
    assert len(doc.tables[0].rows) == 2 and len(doc.tables[1].rows) == 1
    assert len(doc.pages) == 2 and all(pg.method == "sheet" for pg in doc.pages)
    assert "INV-1001" in doc.pages[0].text


def test_header_row_detection(tmp_path):
    rows = [["ACME Quarterly Invoice Register"], ["Generated 2026-04-01"], []] + register_rows([make_invoice(1)])
    p = make_xlsx(tmp_path / "titled.xlsx", {"Register": rows})
    doc = extract_spreadsheet(p, FileType.XLSX)
    assert doc.tables[0].columns[:3] == ["Invoice No", "Invoice Date", "Supplier"]
    assert doc.tables[0].rows[0]["Invoice No"] == "INV-1001"


def test_xls_parsed(tmp_path):
    p = make_xls(tmp_path / "old.xls", register_rows([make_invoice(1), make_invoice(2)]))
    doc = extract_spreadsheet(p, FileType.XLS)
    assert len(doc.tables[0].rows) == 2
    assert doc.tables[0].rows[1]["Invoice No"] == "INV-1002"


def test_csv_semicolon_and_cp1252(tmp_path):
    rows = register_rows([make_invoice(1)])
    rows[1][2] = "Café Müller GmbH"
    p = make_csv(tmp_path / "eu.csv", rows, delimiter=";", encoding="cp1252")
    doc = extract_spreadsheet(p, FileType.CSV)
    assert doc.tables[0].rows[0]["Supplier"] == "Café Müller GmbH"
    assert doc.tables[0].columns[0] == "Invoice No"


def test_map_columns_synonyms():
    assert map_columns(["Inv No", "Supplier", "Grand Total", "Tax"]) == {
        "invoice_number": "Inv No", "supplier_name": "Supplier", "total": "Grand Total", "tax": "Tax",
    }


def test_map_columns_line_items():
    m = map_columns(["Invoice #", "Item Description", "Qty", "Unit Price", "Line Total"])
    assert m["invoice_number"] == "Invoice #"
    assert m["description"] == "Item Description"
    assert m["quantity"] == "Qty"
    assert m["unit_price"] == "Unit Price"
    assert m["amount"] == "Line Total"


def test_corrupt_xlsx_raises(tmp_path):
    good = make_xlsx(tmp_path / "g.xlsx", {"S": register_rows([make_invoice(1)])})
    bad = tmp_path / "bad.xlsx"
    bad.write_bytes(good.read_bytes()[: len(good.read_bytes()) // 2])
    with pytest.raises(ProcessingError) as e:
        extract_spreadsheet(bad, FileType.XLSX)
    assert e.value.code == "CORRUPT_FILE"


def test_empty_sheet_skipped(tmp_path):
    p = make_xlsx(tmp_path / "e.xlsx", {"Empty": [], "Data": register_rows([make_invoice(1)])})
    doc = extract_spreadsheet(p, FileType.XLSX)
    assert [t.sheet_name for t in doc.tables] == ["Data"]


def test_register_rows_become_invoices(tmp_path):
    from app.extraction.spreadsheet_invoices import invoices_from_tables

    invs = [make_invoice(i) for i in range(3)]
    doc = extract_spreadsheet(make_xlsx(tmp_path / "r.xlsx", {"R": register_rows(invs)}), FileType.XLSX)
    out = invoices_from_tables(doc.tables)
    assert len(out) == 3
    assert out[0].invoice_number.value == "INV-1000"
    assert out[0].total.value == Decimal(invs[0]["total"])
    assert out[0].total.confidence == 1.0
    assert out[0].total.evidence == "R!R2"


def test_line_item_rows_grouped(tmp_path):
    from app.extraction.spreadsheet_invoices import invoices_from_tables

    rows = [["Invoice No", "Supplier", "Description", "Qty", "Unit Price", "Amount", "Currency"],
            ["INV-1", "Acme", "A", 1, 10, 10, "USD"],
            ["INV-1", "Acme", "B", 2, 5, 10, "USD"],
            ["INV-1", "Acme", "C", 1, 1, 1, "USD"],
            ["INV-2", "Bolt", "D", 1, 7, 7, "EUR"],
            ["INV-2", "Bolt", "E", 3, 1, 3, "EUR"]]
    doc = extract_spreadsheet(make_xlsx(tmp_path / "li.xlsx", {"Lines": rows}), FileType.XLSX)
    out = invoices_from_tables(doc.tables)
    assert [o.invoice_number.value for o in out] == ["INV-1", "INV-2"]
    assert [len(o.line_items) for o in out] == [3, 2]
    assert out[1].supplier_name.value == "Bolt"
    assert out[0].customer_name.value is None


def _csv_invoices(tmp_path, text):
    from app.extraction.spreadsheet_invoices import invoices_from_tables

    path = tmp_path / "export.csv"
    path.write_text(text, encoding="utf-8")
    return invoices_from_tables(extract_spreadsheet(path, FileType.CSV).tables)


def test_register_amount_column_is_the_total(tmp_path):
    out = _csv_invoices(tmp_path, "Invoice No;Date;Vendor;Amount;Currency\nA-1;2026-03-13;Acme;1.234,56;EUR\n")
    assert out[0].total.value == Decimal("1234.56")
    out = _csv_invoices(tmp_path, "Invoice No,Vendor,Invoice Amount\nA-2,Acme,99.00\n")
    assert out[0].total.value == Decimal("99.00")


def test_dates_in_one_column_are_read_the_same_way(tmp_path):
    from datetime import date

    out = _csv_invoices(tmp_path, "Invoice No;Date;Vendor;Total\nA-1;13/03/2026;Acme;10,00\nA-2;05/03/2026;Acme;20,00\n")
    assert [i.invoice_date.value for i in out] == [date(2026, 3, 13), date(2026, 3, 5)]  # column is day-first
    out = _csv_invoices(tmp_path, "Invoice No,Date,Vendor,Total\nA-1,03/13/2026,Acme,10.00\nA-2,03/05/2026,Acme,20.00\n")
    assert [i.invoice_date.value for i in out] == [date(2026, 3, 13), date(2026, 3, 5)]  # column is month-first


def test_ambiguous_date_column_is_not_trusted_fully(tmp_path):
    out = _csv_invoices(tmp_path, "Invoice No,Date,Vendor,Total\nA-1,05/03/2026,Acme,10.00\n")
    assert out[0].invoice_date.confidence < 0.7  # 5 March or 3 May: a person must check
