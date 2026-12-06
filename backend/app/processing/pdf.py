"""PDF text extraction: text layer first, batched OCR for scanned / text-less pages."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pymupdf
from PIL import Image

from app.processing.ocr import ocr_many
from app.processing.types import ExtractedDocument, FileType, PageText, ProcessingError

ProgressFn = Callable[[int, int], None]


def _open(path: Path) -> pymupdf.Document:
    try:
        doc = pymupdf.open(path, filetype="pdf")
    except (pymupdf.FileDataError, pymupdf.EmptyFileError, RuntimeError, ValueError) as exc:
        raise ProcessingError("CORRUPT_FILE", "Unreadable PDF: the file is damaged or is not a valid PDF.") from exc
    if doc.needs_pass:
        doc.close()
        raise ProcessingError("ENCRYPTED_PDF", "The PDF is password-protected.")
    if doc.page_count == 0:
        doc.close()
        raise ProcessingError("CORRUPT_FILE", "The PDF has no readable pages.")
    return doc


def _render(page: pymupdf.Page, dpi: int) -> Image.Image:
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def _non_ws_len(text: str) -> int:
    return sum(1 for c in text if not c.isspace())


def extract_pdf(path: Path, *, ocr_min_chars: int = 30, dpi: int = 300, max_pages: int = 2000,
                on_progress: ProgressFn | None = None, batch_size: int = 16,
                ocr_workers: int | None = None) -> ExtractedDocument:
    doc = _open(path)
    try:
        total = doc.page_count
        if total > max_pages:
            raise ProcessingError("TOO_MANY_PAGES", f"{total} pages exceeds the limit of {max_pages}.")
        pages: list[PageText] = []
        warnings: list[str] = []
        for start in range(0, total, batch_size):
            batch: list[PageText] = []
            to_ocr: list[tuple[int, Image.Image]] = []
            for idx in range(start, min(start + batch_size, total)):
                page_no = idx + 1
                try:
                    page = doc.load_page(idx)
                    text = page.get_text("text") or ""
                    if _non_ws_len(text) >= ocr_min_chars:
                        batch.append(PageText(page_no, text, "text"))
                        continue
                    to_ocr.append((len(batch), _render(page, dpi)))
                    batch.append(PageText(page_no, text, "ocr"))
                except Exception as exc:  # one bad page must not fail the document
                    warnings.append(f"page {page_no}: {exc}"[:300])
                    batch.append(PageText(page_no, "", "text"))
            if to_ocr:
                results = ocr_many([img for _, img in to_ocr], workers=ocr_workers)
                for (pos, _), (text, conf) in zip(to_ocr, results, strict=True):
                    batch[pos].text = text
                    batch[pos].ocr_confidence = round(conf, 4)
            pages.extend(batch)
            if on_progress:
                on_progress(len(pages), total)
        return ExtractedDocument(file_type=FileType.PDF, pages=pages, warnings=warnings)
    finally:
        doc.close()
