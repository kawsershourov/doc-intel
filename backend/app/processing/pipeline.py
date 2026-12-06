"""Dispatch a stored file to the right extractor."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from app.config import Settings
from app.processing.detect import detect_file_type
from app.processing.image import extract_image
from app.processing.pdf import extract_pdf
from app.processing.spreadsheet import extract_spreadsheet
from app.processing.types import ExtractedDocument, FileType, ProcessingError


def process_file(path: Path, original_name: str, *, settings: Settings,
                 on_progress: Callable[[int, int], None] | None = None) -> ExtractedDocument:
    size = path.stat().st_size
    if size > settings.max_upload_mb * 1024 * 1024:
        raise ProcessingError("TOO_LARGE", f"File exceeds {settings.max_upload_mb} MB.")
    file_type = detect_file_type(path, original_name)
    if file_type == FileType.PDF:
        return extract_pdf(path, ocr_min_chars=settings.ocr_min_chars, dpi=settings.ocr_dpi,
                           max_pages=settings.max_pdf_pages, on_progress=on_progress,
                           ocr_workers=settings.ocr_workers)
    if file_type.is_image:
        doc = extract_image(path, file_type, workers=settings.ocr_workers)
    else:
        doc = extract_spreadsheet(path, file_type)
    if on_progress:
        on_progress(len(doc.pages), len(doc.pages))
    return doc
