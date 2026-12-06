"""Shared types for the document processing stage."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal


class FileType(StrEnum):
    PDF = "pdf"
    PNG = "png"
    JPEG = "jpeg"
    TIFF = "tiff"
    XLSX = "xlsx"
    XLS = "xls"
    CSV = "csv"

    @property
    def is_image(self) -> bool:
        return self in (FileType.PNG, FileType.JPEG, FileType.TIFF)

    @property
    def is_spreadsheet(self) -> bool:
        return self in (FileType.XLSX, FileType.XLS, FileType.CSV)


class ProcessingError(Exception):
    """A user-actionable processing failure with a stable error code."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code
        self.message = message or code


@dataclass
class PageText:
    page_no: int
    text: str
    method: Literal["text", "ocr", "sheet"]
    ocr_confidence: float | None = None


@dataclass
class SheetTable:
    sheet_name: str
    columns: list[str]
    rows: list[dict[str, Any]]
    row_numbers: list[int] = field(default_factory=list)  # 1-based source row of each record


@dataclass
class ExtractedDocument:
    file_type: FileType
    pages: list[PageText]
    tables: list[SheetTable] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(p.text for p in self.pages)
