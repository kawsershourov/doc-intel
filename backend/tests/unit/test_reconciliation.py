import uuid
from datetime import date
from decimal import Decimal as D

from app.reconciliation.matcher import InvoiceRecord, reconcile


def rec(num, supplier="Acme Ltd", total="115.00", tax="15.00", subtotal="100.00", dt=date(2026, 3, 1),
        currency="USD", lines=2):
    return InvoiceRecord(id=uuid.uuid4(), document_id=uuid.uuid4(), invoice_number=num, supplier_name=supplier,
                         invoice_date=dt, subtotal=D(subtotal) if subtotal else None, tax=D(tax) if tax else None,
                         total=D(total) if total else None, currency=currency, line_count=lines)


def kinds(report):
    return [(f.kind, f.field) for f in report.findings]


def test_exact_match():
    r = reconcile([rec("INV-1")], [rec("INV-1")])
    assert kinds(r) == [("matched", None)]
    assert r.summary["matched"] == 1 and r.summary["field_mismatch"] == 0


def test_total_mismatch_reported():
    r = reconcile([rec("INV-1")], [rec("INV-1", total="125.00")])
    assert ("field_mismatch", "total") in kinds(r)
    f = next(f for f in r.findings if f.field == "total")
    assert (f.left_value, f.right_value) == ("115.00", "125.00")
    assert r.summary["field_mismatch"] == 1 and r.summary["matched"] == 0


def test_rounding_within_tolerance_is_match():
    r = reconcile([rec("INV-1")], [rec("INV-1", total="115.004")])
    assert kinds(r) == [("matched", None)]


def test_missing_each_side():
    r = reconcile([rec("INV-1"), rec("INV-2")], [rec("INV-1"), rec("INV-3")])
    assert r.summary["missing_in_right"] == 1 and r.summary["missing_in_left"] == 1
    assert {(f.kind, f.invoice_number) for f in r.findings if f.kind.startswith("missing")} == {
        ("missing_in_right", "INV-2"), ("missing_in_left", "INV-3")}


def test_number_normalization_matches():
    r = reconcile([rec("INV-0042")], [rec("inv 42")])
    assert r.summary["matched"] == 1


def test_supplier_suffix_normalization():
    r = reconcile([rec("A1", supplier="Acme Ltd")], [rec("A1", supplier="ACME Limited")])
    assert r.summary["matched"] == 1


def test_missing_supplier_falls_back_to_number():
    r = reconcile([rec("A1", supplier=None)], [rec("A1", supplier="Acme Ltd")])
    assert r.summary["matched"] == 1


def test_different_supplier_same_number_not_matched():
    r = reconcile([rec("A1", supplier="Acme")], [rec("A1", supplier="Bolt Industries")])
    assert r.summary["matched"] == 0 and r.summary["missing_in_left"] == 1 and r.summary["missing_in_right"] == 1


def test_fuzzy_number_with_same_total_matches():
    r = reconcile([rec("INV-2026-00123")], [rec("INV-2026-00128")])
    assert r.summary["matched"] == 0  # one real digit differs (ratio 90 < 92): different invoices
    r2 = reconcile([rec("INV2026O0123")], [rec("INV-2026-00123")])  # OCR read 0 as O
    assert r2.summary["matched"] == 1


def test_duplicates_within_side():
    r = reconcile([rec("INV-1"), rec("INV-1")], [rec("INV-1")])
    assert r.summary["duplicate_in_left"] == 1 and r.summary["matched"] == 1


def test_line_count_compared_only_when_both_known():
    assert reconcile([rec("A", lines=3)], [rec("A", lines=0)]).summary["matched"] == 1
    assert ("field_mismatch", "line_count") in kinds(reconcile([rec("A", lines=3)], [rec("A", lines=2)]))
