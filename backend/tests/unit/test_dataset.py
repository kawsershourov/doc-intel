import json
from collections import Counter
from decimal import Decimal as D
from pathlib import Path

import pymupdf
import pytest

from app.processing.pipeline import process_file
from app.processing.types import ProcessingError
from eval.generate_dataset import generate
from tests.conftest import make_test_settings


@pytest.fixture(scope="module")
def small(tmp_path_factory):
    out = tmp_path_factory.mktemp("ds")
    generate(out, seed=42, count_scale=0.1, big_pages=8)
    return out, json.loads((out / "labels.json").read_text())


def _money(v):
    return None if v is None else D(v)


def test_generator_small(small):
    out, labels = small
    assert labels, "no labels"
    cats = Counter(e["category"] for e in labels)
    for c in ("digital_pdf", "scanned_pdf", "photo", "tiff", "xlsx", "xls", "csv", "corrupt", "big_pdf"):
        assert cats[c] >= 1, c
    for e in labels:
        assert (out / "files" / e["file"]).is_file(), e["file"]
        assert e["expected_status"] in ("completed", "failed")
        if e["expected_status"] == "failed":
            assert e["expected_error"] and not e["invoices"]
            continue
        assert e["invoices"]
        for inv in e["invoices"]:
            f = inv["fields"]
            assert set(f) == {"invoice_number", "invoice_date", "supplier_name", "customer_name",
                              "subtotal", "tax", "total", "currency"}
            seeded = set(inv["seeded_issues"])
            sub, tax, tot = _money(f["subtotal"]), _money(f["tax"]), _money(f["total"])
            if "TOTAL_MISMATCH" not in seeded:
                assert sub + tax == tot, (e["file"], f)
            else:
                assert sub + tax != tot
            lines = inv["line_items"]
            for li in lines:
                assert (D(li["quantity"]) * D(li["unit_price"])).quantize(D("0.01"), "ROUND_HALF_UP") == D(li["amount"])
            if lines and "SUBTOTAL_LINE_MISMATCH" not in seeded:
                assert sum(D(li["amount"]) for li in lines) == sub, (e["file"], f)
            if "MISSING_FIELD" in seeded:
                assert f["customer_name"] is None


def test_seeded_errors_present(small):
    _, labels = small
    seeded = Counter(code for e in labels for inv in e["invoices"] for code in inv["seeded_issues"])
    for code in ("TOTAL_MISMATCH", "SUBTOTAL_LINE_MISMATCH", "DUPLICATE_INVOICE", "MISSING_FIELD"):
        assert seeded[code] >= 1, code


def test_duplicates_point_at_an_earlier_invoice(small):
    _, labels = small
    seen = set()
    for e in labels:
        for inv in e["invoices"]:
            key = (inv["fields"]["invoice_number"], inv["fields"]["supplier_name"])
            if "DUPLICATE_INVOICE" in inv["seeded_issues"]:
                assert key in seen, key
            seen.add(key)


def test_digital_pdf_text_matches_labels(small):
    out, labels = small
    for e in (x for x in labels if x["category"] == "digital_pdf"):
        doc = pymupdf.open(out / "files" / e["file"])
        for inv in e["invoices"]:
            text = doc[inv["page_start"] - 1].get_text()
            assert inv["fields"]["invoice_number"] in text, (e["file"], inv["fields"]["invoice_number"])
        assert doc.page_count == max(i["page_end"] for i in e["invoices"])


def test_big_pdf_page_ranges(small):
    out, labels = small
    big = next(e for e in labels if e["category"] == "big_pdf")
    assert pymupdf.open(out / "files" / big["file"]).page_count == 8
    assert [(i["page_start"], i["page_end"]) for i in big["invoices"]] == [(1, 4), (5, 8)]


def test_corrupt_files_fail_with_expected_code(small, tmp_path):
    out, labels = small
    settings = make_test_settings(tmp_path)
    for e in (x for x in labels if x["expected_status"] == "failed"):
        with pytest.raises(ProcessingError) as err:
            process_file(out / "files" / e["file"], e["file"], settings=settings)
        assert err.value.code == e["expected_error"], e["file"]


def test_deterministic(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    generate(a, seed=7, count_scale=0.05, big_pages=0)
    generate(b, seed=7, count_scale=0.05, big_pages=0)
    assert (a / "labels.json").read_text() == (b / "labels.json").read_text()
    assert Path(a / "labels.json").stat().st_size > 0


def test_currency_symbols_survive_in_pdf_text(small):
    out, labels = small
    for e in (x for x in labels if x["category"] == "digital_pdf"):
        doc = pymupdf.open(out / "files" / e["file"])
        for inv in e["invoices"]:
            text = doc[inv["page_start"] - 1].get_text()
            assert "·" not in text, e["file"]
            cur = inv["fields"]["currency"]
            assert cur in text or {"EUR": "€", "GBP": "£", "USD": "$"}.get(cur, "\0") in text, (e["file"], cur)
