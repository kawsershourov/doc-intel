import pytest

from app.config import Settings
from app.processing.pipeline import process_file
from app.processing.segment import segment_pages
from app.processing.types import FileType, PageText, ProcessingError
from tests.fixtures.factory import (
    SAMPLE_INVOICE,
    invoice_lines,
    make_invoice,
    make_invoice_image,
    make_invoice_pdf,
    make_xlsx,
    register_rows,
)


def _page(n: int, text: str) -> PageText:
    return PageText(n, text, "text")


def _inv_text(i: int) -> str:
    return "\n".join(invoice_lines(make_invoice(i)))


def test_three_invoices_three_segments():
    pages = [_page(i + 1, _inv_text(i)) for i in range(3)]
    assert segment_pages(pages) == [(1, 1), (2, 2), (3, 3)]


def test_continuation_page_joins_previous():
    pages = [_page(1, _inv_text(1)), _page(2, "Terms and conditions\nPayment due in 30 days."),
             _page(3, _inv_text(2))]
    assert segment_pages(pages) == [(1, 2), (3, 3)]


def test_no_headers_single_segment():
    pages = [_page(1, "Delivery note\nItems shipped"), _page(2, "Packing list")]
    assert segment_pages(pages) == [(1, 2)]


def test_same_number_repeated_header_stays_one_segment():
    t = _inv_text(1)
    pages = [_page(1, t), _page(2, t.replace("INVOICE", "INVOICE (continued)"))]
    assert segment_pages(pages) == [(1, 2)]


def test_empty_pages_list():
    assert segment_pages([]) == []


@pytest.mark.parametrize("kind,expected", [("pdf", FileType.PDF), ("png", FileType.PNG), ("xlsx", FileType.XLSX)])
def test_process_file_dispatches(kind, expected, tmp_path):
    p = tmp_path / f"f.{kind}"
    if kind == "pdf":
        make_invoice_pdf(p, [SAMPLE_INVOICE])
    elif kind == "png":
        make_invoice_image(p, fmt="PNG")
    else:
        make_xlsx(p, {"S": register_rows([SAMPLE_INVOICE])})
    doc = process_file(p, p.name, settings=Settings(_env_file=None))
    assert doc.file_type == expected
    assert SAMPLE_INVOICE["invoice_number"] in doc.full_text


def test_process_file_too_large(tmp_path):
    p = make_invoice_pdf(tmp_path / "big.pdf", [SAMPLE_INVOICE])
    with pytest.raises(ProcessingError) as e:
        process_file(p, p.name, settings=Settings(_env_file=None, max_upload_mb=0.0001))
    assert e.value.code == "TOO_LARGE"


def test_cover_page_joins_first_invoice():
    pages = [_page(1, "Fax cover sheet\nTo: Accounts Payable"), _page(2, _inv_text(1)), _page(3, _inv_text(2))]
    assert segment_pages(pages) == [(1, 2), (3, 3)]


def test_header_with_unreadable_number_still_starts_an_invoice():
    # OCR turned "SI000905" into "$I000905": the number is unreadable, but the page is clearly a first page.
    pages = [PageText(1, "INVOICE\nInvoice No: $I000905\nFrom: Cobalt Software Ltd\nTotal: 10.00", "ocr"),
             PageText(2, "INVOICE\nInvoice No: INV89935\nFrom: Blue Harbor Logistics\nTotal: 20.00", "ocr"),
             PageText(3, "Terms and conditions\nPayment is due within 30 days.", "text")]
    assert segment_pages(pages) == [(1, 1), (2, 3)]


def test_leading_page_without_invoice_label_still_joins_first_invoice():
    pages = [PageText(1, "Cover letter\nPlease find our invoice attached.", "text"),
             PageText(2, "INVOICE\nInvoice No: INV-1\nTotal: 10.00", "text")]
    assert segment_pages(pages) == [(1, 2)]


@pytest.mark.parametrize("text,expected", [
    ("ACME Ltd\nINVOICE\nInvoice Number   Invoice Date   Due Date\nINV-001   2026-01-01   2026-01-31", "INV-001"),
    ("INVOICE\nInvoice Number: 2026 / 0042\nDate: 2026-01-01", "2026/0042"),
    ("INVOICE\nInvoice No: INV-7\nFrom: Acme", "INV-7"),
    ("INVOICE\nInvoice no. see attached\nDate: 2026-01-01", "?"),          # label, no number: unreadable
    ("INVOICE\nInvoice #\nDate\nTotal 50.00", "?"),
    ("Terms and conditions\nPayment within 30 days", None),               # continuation page
])
def test_invoice_number_never_reads_a_label_word(text, expected):
    from app.processing.segment import _invoice_number
    assert _invoice_number(text) == expected


def test_tabular_headers_split_into_one_invoice_each():
    pages = [PageText(n, f"ACME Ltd\nINVOICE\nInvoice Number   Invoice Date   Due Date\nINV-00{n}   2026-01-0{n}   "
                         f"2026-02-0{n}\nTotal 10{n}.00", "text") for n in (1, 2, 3)]
    assert segment_pages(pages) == [(1, 1), (2, 2), (3, 3)]


def test_consecutive_spaced_numbers_are_different_invoices():
    pages = [PageText(1, "INVOICE\nInvoice Number: 2026 / 0042\nTotal 1.00", "text"),
             PageText(2, "INVOICE\nInvoice Number: 2026 / 0043\nTotal 2.00", "text")]
    assert segment_pages(pages) == [(1, 1), (2, 2)]
