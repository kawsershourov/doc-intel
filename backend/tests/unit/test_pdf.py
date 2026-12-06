import pymupdf
import pytest

from app.processing.pdf import extract_pdf
from app.processing.types import ProcessingError
from tests.fixtures.factory import SAMPLE_INVOICE, make_invoice, make_invoice_pdf


def test_digital_pdf_uses_text_layer(tmp_path):
    invs = [make_invoice(1), make_invoice(2)]
    p = make_invoice_pdf(tmp_path / "d.pdf", invs)
    doc = extract_pdf(p)
    assert len(doc.pages) == 2
    assert all(pg.method == "text" for pg in doc.pages)
    assert invs[0]["invoice_number"] in doc.pages[0].text
    assert invs[1]["invoice_number"] in doc.pages[1].text


def test_scanned_pdf_uses_ocr(tmp_path):
    p = make_invoice_pdf(tmp_path / "s.pdf", [SAMPLE_INVOICE], scanned=True)
    doc = extract_pdf(p, dpi=200)
    assert doc.pages[0].method == "ocr"
    assert SAMPLE_INVOICE["invoice_number"] in doc.pages[0].text
    assert doc.pages[0].ocr_confidence and doc.pages[0].ocr_confidence > 0.5


def test_mixed_pdf(tmp_path):
    invs = [make_invoice(i) for i in range(3)]
    p = make_invoice_pdf(tmp_path / "m.pdf", invs, scanned_pages={1})
    doc = extract_pdf(p, dpi=200)
    assert [pg.method for pg in doc.pages] == ["text", "ocr", "text"]
    assert invs[1]["invoice_number"] in doc.pages[1].text


def test_encrypted_pdf_raises(tmp_path):
    src = make_invoice_pdf(tmp_path / "plain.pdf")
    d = pymupdf.open(src)
    enc = tmp_path / "enc.pdf"
    d.save(enc, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    with pytest.raises(ProcessingError) as e:
        extract_pdf(enc)
    assert e.value.code == "ENCRYPTED_PDF"


def test_corrupt_pdf_raises(tmp_path):
    p = tmp_path / "bad.pdf"
    p.write_bytes(b"%PDF-1.7\n" + b"\x13garbage" * 50)
    with pytest.raises(ProcessingError) as e:
        extract_pdf(p)
    assert e.value.code == "CORRUPT_FILE"


def test_truncated_pdf_raises_or_recovers(tmp_path):
    good = make_invoice_pdf(tmp_path / "g.pdf", [make_invoice(1), make_invoice(2)])
    p = tmp_path / "trunc.pdf"
    p.write_bytes(good.read_bytes()[:300])
    with pytest.raises(ProcessingError) as e:
        extract_pdf(p)
    assert e.value.code == "CORRUPT_FILE"


def test_too_many_pages_raises(tmp_path):
    p = make_invoice_pdf(tmp_path / "two.pdf", [make_invoice(1), make_invoice(2)])
    with pytest.raises(ProcessingError) as e:
        extract_pdf(p, max_pages=1)
    assert e.value.code == "TOO_MANY_PAGES"


def test_progress_callback_called(tmp_path):
    p = make_invoice_pdf(tmp_path / "five.pdf", [make_invoice(i) for i in range(5)])
    calls: list[tuple[int, int]] = []
    extract_pdf(p, batch_size=2, on_progress=lambda done, total: calls.append((done, total)))
    assert calls[-1] == (5, 5)
    assert [c[0] for c in calls] == [2, 4, 5]
