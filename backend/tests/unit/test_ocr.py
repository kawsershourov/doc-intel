import pytest
from PIL import Image

from app.processing.image import extract_image
from app.processing.ocr import ocr_image, ocr_many, preprocess
from app.processing.types import FileType, ProcessingError
from tests.fixtures.factory import (
    SAMPLE_INVOICE,
    make_invoice,
    make_invoice_image,
    make_tiff,
    render_invoice_image,
)


def test_ocr_clean_image_reads_invoice_number():
    text, conf = ocr_image(render_invoice_image(SAMPLE_INVOICE))
    assert SAMPLE_INVOICE["invoice_number"] in text
    assert conf > 0.6


def test_ocr_noisy_rotated_image():
    img = render_invoice_image(SAMPLE_INVOICE, noise=0.15, rotate=4)
    text, _ = ocr_image(img)
    assert SAMPLE_INVOICE["invoice_number"] in text.replace(" ", "")


def test_preprocess_returns_binary_array():
    arr = preprocess(render_invoice_image(SAMPLE_INVOICE, width=800))
    assert arr.ndim == 2
    assert set(map(int, set(arr.flatten().tolist()))) <= {0, 255}


def test_multipage_tiff_yields_pages(tmp_path):
    invs = [make_invoice(i) for i in range(3)]
    p = make_tiff(tmp_path / "multi.tiff", invs)
    doc = extract_image(p, FileType.TIFF)
    assert [pg.page_no for pg in doc.pages] == [1, 2, 3]
    assert all(pg.method == "ocr" for pg in doc.pages)
    for pg, inv in zip(doc.pages, invs):
        assert inv["invoice_number"] in pg.text


def test_jpeg_low_quality_still_readable(tmp_path):
    p = make_invoice_image(tmp_path / "low.jpg", fmt="JPEG", quality=30, blur=0.8)
    doc = extract_image(p, FileType.JPEG)
    assert SAMPLE_INVOICE["invoice_number"] in doc.pages[0].text
    assert doc.pages[0].ocr_confidence is not None


def test_truncated_png_raises_corrupt(tmp_path):
    good = make_invoice_image(tmp_path / "good.png", fmt="PNG")
    bad = tmp_path / "bad.png"
    bad.write_bytes(good.read_bytes()[:200])
    with pytest.raises(ProcessingError) as e:
        extract_image(bad, FileType.PNG)
    assert e.value.code == "CORRUPT_FILE"


def test_ocr_many_preserves_order():
    invs = [make_invoice(i) for i in range(4)]
    imgs: list[Image.Image] = [render_invoice_image(inv) for inv in invs]
    results = ocr_many(imgs, workers=2)
    assert len(results) == 4
    for (text, _), inv in zip(results, invs):
        assert inv["invoice_number"] in text


@pytest.mark.parametrize("noise", [0.03, 0.05, 0.08])
def test_light_noise_image_is_readable(noise):
    inv = make_invoice(70 + int(noise * 100))
    text, _ = ocr_image(render_invoice_image(inv, noise=noise))
    flat = text.replace(" ", "")
    assert inv["invoice_number"] in flat and inv["total"] in flat


@pytest.mark.parametrize("noise", [0.05, 0.12])
def test_noisy_scanned_pdf_page_is_readable(tmp_path, noise):
    from app.processing.pdf import extract_pdf
    from tests.fixtures.factory import make_invoice_pdf

    invs = [make_invoice(80), make_invoice(81)]
    doc = extract_pdf(make_invoice_pdf(tmp_path / "s.pdf", invs, scanned=True, noise=noise), dpi=300)
    for page, inv in zip(doc.pages, invs):
        flat = page.text.replace(" ", "")
        assert inv["invoice_number"] in flat and inv["total"] in flat, (page.page_no, page.text[:200])


def test_ocr_pool_recovers_after_a_worker_process_dies():
    """A child killed mid-job (Tesseract segfault, OOM) must not disable OCR for the rest of the worker's life."""
    import os
    from concurrent.futures.process import BrokenProcessPool

    from app.processing import ocr

    with pytest.raises(BrokenProcessPool):
        ocr._pool(2).submit(os._exit, 1).result()
    imgs = [render_invoice_image(make_invoice(i)) for i in (1, 2)]
    results = ocr_many(imgs, workers=2)
    assert [make_invoice(i)["invoice_number"] in t for i, (t, _) in zip((1, 2), results, strict=True)] == [True, True]
