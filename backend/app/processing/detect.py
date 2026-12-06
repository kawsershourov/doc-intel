"""File type detection from magic bytes (the extension is only trusted for CSV)."""

from __future__ import annotations

import zipfile
from pathlib import Path

from app.processing.types import FileType, ProcessingError

_HEAD = 8192
_OLE2 = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def detect_file_type(path: Path, original_name: str) -> FileType:
    size = path.stat().st_size
    if size == 0:
        raise ProcessingError("EMPTY_FILE", "The file is empty.")
    with open(path, "rb") as f:
        head = f.read(_HEAD)

    if b"%PDF-" in head[:1024]:
        return FileType.PDF
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return FileType.PNG
    if head.startswith(b"\xff\xd8\xff"):
        return FileType.JPEG
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return FileType.TIFF
    if head.startswith(_OLE2):
        return FileType.XLS
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as z:
                if "xl/workbook.xml" in z.namelist():
                    return FileType.XLSX
        except zipfile.BadZipFile as exc:
            raise ProcessingError("CORRUPT_FILE", "Damaged ZIP/XLSX container.") from exc
        raise ProcessingError("UNSUPPORTED_TYPE", "ZIP archive that is not an Excel workbook.")
    if original_name.lower().endswith((".csv", ".txt")) and _looks_like_text(head):
        return FileType.CSV
    raise ProcessingError("UNSUPPORTED_TYPE", f"Unsupported file type for '{original_name}'.")


def _looks_like_text(head: bytes) -> bool:
    if b"\x00" in head:
        return False
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            head.decode(enc)
            return True
        except UnicodeDecodeError:
            continue
    return False
