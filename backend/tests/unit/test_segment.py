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
