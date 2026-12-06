"""Extraction with retries + grounding. Also a CLI smoke test: python -m app.extraction.extract FILE."""

from __future__ import annotations

import asyncio
import logging

from app.extraction.grounding import ground
from app.extraction.providers.base import LLMProvider, ProviderError
from app.extraction.schema import InvoiceExtraction
from app.processing.types import ProcessingError

log = logging.getLogger(__name__)


async def extract_invoice(text: str, provider: LLMProvider, *, retries: int = 2,
                          backoff: float = 1.0) -> tuple[InvoiceExtraction, list[str]]:
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            ext = await provider.extract(text)
            return ground(ext, text)
        except ProviderError as exc:
            last = exc
            log.warning("extraction attempt %d/%d failed: %s", attempt + 1, retries + 1, exc)
            if attempt < retries and backoff:
                await asyncio.sleep(backoff * (2 ** attempt))
    raise ProcessingError("EXTRACTION_FAILED", f"AI extraction failed after {retries + 1} attempts: {last}"[:300])


def _main() -> None:  # pragma: no cover - manual smoke test
    import json
    import sys
    from pathlib import Path

    from app.config import get_settings
    from app.extraction.providers.base import get_provider
    from app.processing.pipeline import process_file

    settings = get_settings()
    path = Path(sys.argv[1])
    doc = process_file(path, path.name, settings=settings)
    ext, ungrounded = asyncio.run(extract_invoice(doc.full_text, get_provider(settings)))
    print(json.dumps({"extraction": ext.model_dump(mode="json"), "ungrounded": ungrounded}, indent=2))


if __name__ == "__main__":  # pragma: no cover
    _main()
