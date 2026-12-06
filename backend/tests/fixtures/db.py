"""DB helpers for tests: register a file on disk as a Document row."""

from __future__ import annotations

import hashlib
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document


async def create_document(session: AsyncSession, path: Path, filename: str | None = None) -> Document:
    data = path.read_bytes()
    doc = Document(filename=filename or path.name, stored_path=str(path), sha256=hashlib.sha256(data).hexdigest(),
                   file_type=path.suffix.lstrip(".") or "bin", size_bytes=len(data))
    session.add(doc)
    await session.commit()
    return doc
