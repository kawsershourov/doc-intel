from datetime import date
from decimal import Decimal as D

from app.extraction.schema import FieldValue, InvoiceExtraction, LineItem
from app.validation.rules import Issue, needs_review, tolerance, ungrounded_issues, validate_invoice

TODAY = date(2026, 12, 6)


def _fv(v, c=0.95):
    return FieldValue(value=v, confidence=c, evidence=str(v))


def _valid(**over) -> InvoiceExtraction:
    data = dict(
        invoice_number=_fv("INV-1"), invoice_date=_fv(date(2026, 3, 5)), supplier_name=_fv("Acme"),
        customer_name=_fv("Globex"), subtotal=_fv(D("100.00")), tax=_fv(D("15.00")), total=_fv(D("115.00")),
        currency=_fv("USD"),
        line_items=[LineItem(description="A", quantity=D("2"), unit_price=D("25.00"), amount=D("50.00")),
                    LineItem(description="B", quantity=D("1"), unit_price=D("50.00"), amount=D("50.00"))],
    )
    data.update(over)
    return InvoiceExtraction(**data)


def _codes(issues: list[Issue]) -> set[str]:
    return {i.code for i in issues}


def test_valid_invoice_no_issues():
    assert validate_invoice(_valid(), today=TODAY) == []


def test_missing_required_is_error_optional_is_warning():
    issues = validate_invoice(_valid(total=FieldValue(), customer_name=FieldValue()), today=TODAY)
    by_field = {i.field: i for i in issues if i.code == "MISSING_FIELD"}
    assert by_field["total"].severity == "error"
    assert by_field["customer_name"].severity == "warning"


def test_total_mismatch_detected():
    issues = validate_invoice(_valid(total=_fv(D("120.00"))), today=TODAY)
    assert "TOTAL_MISMATCH" in _codes(issues)
    assert next(i for i in issues if i.code == "TOTAL_MISMATCH").severity == "error"


def test_total_within_tolerance_ok():
    assert "TOTAL_MISMATCH" not in _codes(validate_invoice(_valid(total=_fv(D("115.004"))), today=TODAY))


def test_tolerance_floor_and_percentage():
    assert tolerance(D("1.00")) == D("0.01")
    assert tolerance(D("10000")) == D("50.000")


def test_line_sum_mismatch():
    issues = validate_invoice(_valid(subtotal=_fv(D("90.00")), total=_fv(D("105.00"))), today=TODAY)
    assert "SUBTOTAL_LINE_MISMATCH" in _codes(issues)


def test_line_qty_price_mismatch():
    lines = [LineItem(description="A", quantity=D("3"), unit_price=D("25.00"), amount=D("50.00")),
             LineItem(description="B", quantity=D("1"), unit_price=D("50.00"), amount=D("50.00"))]
    issues = validate_invoice(_valid(line_items=lines), today=TODAY)
    li = [i for i in issues if i.code == "LINE_AMOUNT_MISMATCH"]
    assert len(li) == 1 and li[0].severity == "warning" and li[0].field == "line_items[0]"


def test_future_date():
    assert "FUTURE_DATE" in _codes(validate_invoice(_valid(invoice_date=_fv(date(2027, 1, 1))), today=TODAY))


def test_invalid_currency():
    assert "INVALID_CURRENCY" in _codes(validate_invoice(_valid(currency=_fv("XYZ")), today=TODAY))


def test_low_confidence_flags_review():
    issues = validate_invoice(_valid(total=_fv(D("115.00"), c=0.5)), today=TODAY)
    assert "LOW_CONFIDENCE" in _codes(issues)
    assert needs_review(issues)


def test_negative_amount_warning():
    inv = _valid(subtotal=_fv(D("-100.00")), tax=_fv(D("-15.00")), total=_fv(D("-115.00")), line_items=[])
    issues = validate_invoice(inv, today=TODAY)
    neg = [i for i in issues if i.code == "NEGATIVE_AMOUNT"]
    assert len(neg) == 3 and all(i.severity == "warning" for i in neg)
    assert "TOTAL_MISMATCH" not in _codes(issues)


def test_needs_review_logic():
    assert not needs_review([])
    assert not needs_review([Issue("MISSING_FIELD", "warning", "customer_name", "x")])
    assert needs_review([Issue("TOTAL_MISMATCH", "error", "total", "x")])
    assert needs_review([Issue("DUPLICATE_INVOICE", "warning", "invoice_number", "x")])
    assert needs_review(ungrounded_issues(["supplier_name"]))


def test_ungrounded_issues():
    issues = ungrounded_issues(["total", "tax"])
    assert [(i.code, i.field, i.severity) for i in issues] == [("UNGROUNDED_VALUE", "total", "warning"),
                                                              ("UNGROUNDED_VALUE", "tax", "warning")]
