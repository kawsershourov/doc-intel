"""Image documents (JPG, PNG, single/multi-page TIFF) → OCR'd pages."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageSequence, UnidentifiedImageError

from app.processing.ocr import ocr_many
from app.processing.types import ExtractedDocument, FileType, PageText, ProcessingError


def extract_image(path: Path, file_type: FileType, *, workers: int | None = None) -> ExtractedDocument:
    try:
        with Image.open(path) as im:
            frames = [frame.convert("L") for frame in ImageSequence.Iterator(im)]
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as exc:
        raise ProcessingError("CORRUPT_FILE", f"Unreadable image: {exc}"[:300]) from exc
    if not frames:
        raise ProcessingError("CORRUPT_FILE", "Image has no frames.")

    results = ocr_many(frames, workers=workers)
    pages = [PageText(page_no=i + 1, text=text, method="ocr", ocr_confidence=round(conf, 4))
             for i, (text, conf) in enumerate(results)]
    return ExtractedDocument(file_type=file_type, pages=pages)
