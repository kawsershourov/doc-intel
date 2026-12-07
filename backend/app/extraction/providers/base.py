"""LLM provider protocol and factory."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.config import Settings
from app.extraction.schema import InvoiceExtraction


class ProviderError(Exception):
    """Transient / retryable provider failure (timeout, rate limit, 5xx, malformed output)."""


@runtime_checkable
class LLMProvider(Protocol):
    name: str

    async def extract(self, text: str) -> InvoiceExtraction: ...


def get_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "heuristic":
        from app.extraction.providers.heuristic import HeuristicProvider

        return HeuristicProvider()
    if settings.llm_provider == "anthropic":
        from app.extraction.providers.anthropic_provider import AnthropicProvider

        return AnthropicProvider(api_key=settings.anthropic_api_key, model=settings.llm_model,
                                 timeout=settings.llm_timeout_s, effort=settings.llm_effort,
                                 fallbacks=settings.llm_fallbacks)
    if settings.llm_provider == "openai":
        from app.extraction.providers.openai_provider import OpenAIProvider

        return OpenAIProvider(api_key=settings.openai_api_key, model=settings.llm_model,
                              timeout=settings.llm_timeout_s, base_url=settings.openai_base_url)
    raise ValueError(f"Unknown LLM provider: {settings.llm_provider}")
