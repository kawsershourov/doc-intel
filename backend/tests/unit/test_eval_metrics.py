import pytest

from eval.metrics import field_match, line_item_f1, percentile, summarize


@pytest.mark.parametrize("field,pred,exp,ok", [
    ("invoice_number", "INV-1 ", "inv-1", True),
    ("invoice_number", "INV-7", "INV-1", False),
    ("supplier_name", "ACME Supplies Ltd.", "Acme Supplies Ltd", True),
    ("supplier_name", "Globex", "Acme Supplies Ltd", False),
    ("total", "115.004", "115.00", True),
    ("total", "115.02", "115.00", False),
    ("invoice_date", "2026-03-05", "2026-03-05", True),
    ("invoice_date", "2026-05-03", "2026-03-05", False),
    ("currency", "eur", "EUR", True),
    ("customer_name", None, None, True),       # correct abstention
    ("customer_name", "Globex", None, False),  # hallucination
    ("total", None, "10.00", False),           # miss
])
def test_field_match_rules(field, pred, exp, ok):
    assert field_match(field, pred, exp) is ok


def li(desc, amount):
    return {"description": desc, "quantity": "1", "unit_price": amount, "amount": amount}


def test_line_item_f1_perfect_and_partial():
    gold = [li("Toner cartridge black", "50.00"), li("A4 copy paper (box)", "25.00")]
    assert line_item_f1(gold, gold) == 1.0
    assert line_item_f1([], []) == 1.0
    assert line_item_f1([], gold) == 0.0
    # one right, one wrong amount, one extra: P = 1/3, R = 1/2, F1 = 0.4
    pred = [li("Toner cartridge blk", "50.00"), li("A4 copy paper (box)", "26.00"), li("Freight", "9.00")]
    assert line_item_f1(pred, gold) == pytest.approx(0.4)


def test_percentile():
    assert percentile([1, 2, 3, 4], 50) == pytest.approx(2.5)
    assert percentile([5], 95) == 5
    assert percentile([], 50) is None


def _doc(category, status, expected="completed", invoices=(), seconds=1.0, pages=1, error=None, expected_error=None):
    return {"file": f"{category}-{status}", "category": category, "status": status, "expected_status": expected,
            "error_code": error, "expected_error": expected_error, "seconds": seconds, "pages": pages,
            "invoices": list(invoices), "missing_invoices": 0, "extra_invoices": 0}


def _inv(correct: dict, hallucinated=(), line_f1=1.0, seeded=(), flagged=(), needs_review=False):
    return {"correct": correct, "hallucinated": list(hallucinated), "label_nulls": len(hallucinated) + 1,
            "line_f1": line_f1, "seeded": list(seeded), "flagged": list(flagged), "needs_review": needs_review}


def test_summarize_rates():
    all_ok = {f: True for f in ("invoice_number", "total")}
    half = {"invoice_number": True, "total": False}
    results = [
        _doc("digital_pdf", "completed", invoices=[_inv(all_ok, seeded=["TOTAL_MISMATCH"], flagged=["TOTAL_MISMATCH"],
                                                        needs_review=True), _inv(all_ok), _inv(all_ok, needs_review=True)],
             seconds=1.0, pages=2),
        _doc("scanned_pdf", "completed", invoices=[_inv(half, hallucinated=["customer_name"], line_f1=0.5,
                                                        seeded=["TOTAL_MISMATCH"])], seconds=3.0),
        _doc("corrupt", "failed", expected="failed", error="CORRUPT_FILE", expected_error="CORRUPT_FILE", seconds=0.1),
        _doc("photo", "failed", error="OCR_FAILED", seconds=2.0),
    ]
    s = summarize(results)
    assert s["documents"]["total"] == 4
    assert s["documents"]["success_rate"] == 0.75
    assert s["documents"]["unexpected_failure_rate"] == 0.25
    assert s["fields"]["per_field"] == {"invoice_number": 1.0, "total": 0.75}
    assert s["fields"]["overall"] == pytest.approx(7 / 8)
    # one seeded invoice reached review, one did not; one of two clean invoices was sent to review
    assert s["review"] == {"seeded": 2, "seeded_routed": 1, "clean": 2, "clean_routed": 1}
    assert s["hallucination"]["count"] == 1 and s["hallucination"]["rate"] == pytest.approx(1 / 5)
    assert s["line_items"]["mean_f1"] == pytest.approx(3.5 / 4)
    assert s["validation"]["TOTAL_MISMATCH"] == {"seeded": 2, "flagged": 1, "recall": 0.5}
    assert s["timing"]["digital_pdf"]["per_page_mean_s"] == 0.5
    assert s["timing"]["all"]["p50_s"] == pytest.approx(1.5)


def test_pairing_by_page_and_by_invoice_number():
    from types import SimpleNamespace as NS

    from app.reconciliation.matcher import normalize_invoice_number
    from eval.run_eval import _pair, score_invoice

    def pred(num, start, end, total="10.00"):
        return NS(invoice_number=num, invoice_number_norm=normalize_invoice_number(num), page_start=start, page_end=end,
                  invoice_date=None, supplier_name="Acme", customer_name=None, subtotal=None, tax=None,
                  total=total, currency=None, line_items=[], issues=[NS(code="TOTAL_MISMATCH", field="total")],
                  needs_review=True)

    def lab(num, start, end):
        f = dict.fromkeys(("invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "currency"))
        f.update(invoice_number=num, supplier_name="Acme", total="10.00")
        return {"page_start": start, "page_end": end, "fields": f, "line_items": [], "seeded_issues": []}

    label = {"invoices": [lab("A1", 1, 2), lab("A2", 3, 3), lab("A3", 4, 4)]}
    pairs = _pair(label, [pred("A2", 3, 3), pred("A1", 1, 1)], spreadsheet=False)
    assert [p.invoice_number if p else None for _, p in pairs] == ["A1", "A2", None]
    pairs = _pair({"invoices": [lab("A2", 1, 1), lab("A1", 1, 1)]}, [pred("A1", 1, 1), pred("A2", 1, 1)],
                  spreadsheet=True)
    assert [p.invoice_number for _, p in pairs] == ["A2", "A1"]
    s = score_invoice(lab("A1", 1, 1), pred("A1", 1, 1))
    assert all(s["correct"].values()) and s["hallucinated"] == [] and s["flagged"] == ["TOTAL_MISMATCH"]
    missing = score_invoice(lab("A3", 4, 4), None)
    assert not missing["matched"] and missing["correct"]["invoice_number"] is False
    assert missing["correct"]["customer_name"] is True  # a null label with no prediction is a correct abstention
