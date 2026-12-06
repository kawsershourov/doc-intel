"""Upload storage and document queries used by the API."""

from __future__ import annotations

import hashlib
import os
import uuid
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import Document, Invoice
from app.processing.detect import detect_file_type
from app.processing.types import ProcessingError

_CHUNK = 1024 * 1024
_SAFE_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".xlsx", ".xls", ".csv", ".txt"}


class UploadRejected(Exception):
    def __init__(self, filename: str, code: str, message: str) -> None:
        super().__init__(message)
        self.filename, self.code, self.message = filename, code, message


def safe_filename(name: str | None) -> str:
    base = os.path.basename((name or "upload").replace("\\", "/")).strip().lstrip(".") or "upload"
    return "".join(c for c in base if c.isprintable())[:255]


async def store_upload(session: AsyncSession, upload: UploadFile, settings: Settings) -> Document:
    filename = safe_filename(upload.filename)
    ext = Path(filename).suffix.lower()
    storage = Path(settings.storage_dir)
    storage.mkdir(parents=True, exist_ok=True)
    dest = storage / f"{uuid.uuid4().hex}{ext if ext in _SAFE_EXT else '.bin'}"
    limit = int(settings.max_upload_mb * 1024 * 1024)
    sha, size = hashlib.sha256(), 0
    try:
        with open(dest, "wb") as out:  # noqa: ASYNC230 - local disk, 1 MB chunks
            while chunk := await upload.read(_CHUNK):
                size += len(chunk)
                if size > limit:
                    raise UploadRejected(filename, "TOO_LARGE", f"File exceeds {settings.max_upload_mb} MB.")
                sha.update(chunk)
                out.write(chunk)
        try:
            file_type = detect_file_type(dest, filename)
        except ProcessingError as exc:
            raise UploadRejected(filename, exc.code, exc.message) from exc
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    doc = Document(filename=filename, stored_path=str(dest), sha256=sha.hexdigest(), file_type=file_type.value,
                   size_bytes=size, status="queued")
    session.add(doc)
    await session.flush()
    return doc


def progress_of(doc: Document) -> float:
    if doc.status == "completed":
        return 1.0
    if doc.page_count:
        return round(min(1.0, doc.processed_pages / doc.page_count), 4)
    return 0.0


async def invoice_counts(session: AsyncSession, doc_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, int]]:
    if not doc_ids:
        return {}
    stmt = (select(Invoice.document_id, func.count(), func.count().filter(Invoice.needs_review.is_(True)))
            .where(Invoice.document_id.in_(doc_ids)).group_by(Invoice.document_id))
    return {d: (n, r) for d, n, r in (await session.execute(stmt)).all()}
