"""Test doubles shared across unit and API tests."""

from __future__ import annotations

from app.extraction.schema import InvoiceExtraction


class FakeProvider:
    """Returns queued results in order; queued exceptions are raised."""

    name = "fake"

    def __init__(self, results: list[InvoiceExtraction | Exception]):
        self._results = list(results)
        self.calls = 0

    async def extract(self, text: str) -> InvoiceExtraction:
        self.calls += 1
        item = self._results.pop(0) if len(self._results) > 1 else self._results[0]
        if isinstance(item, Exception):
            raise item
        return item
