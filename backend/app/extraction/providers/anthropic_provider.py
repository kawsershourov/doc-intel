"""Claude extraction via the Anthropic SDK with structured outputs (JSON schema)."""

from __future__ import annotations

import json
from typing import Any

import anthropic

from app.extraction.prompts import LLM_JSON_SCHEMA, SYSTEM_PROMPT, build_user_prompt, from_llm_json
from app.extraction.providers.base import ProviderError
from app.extraction.schema import InvoiceExtraction
from app.processing.types import ProcessingError

DEFAULT_MODEL = "claude-opus-5-5"
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str | None = None, model: str | None = None, timeout: float = 90.0,
                 effort: str = "medium", fallbacks: bool = True, client: Any | None = None) -> None:
        self.model = model or DEFAULT_MODEL
        self.effort = effort
        self.fallbacks = fallbacks
        # Retries are handled once, in extract_invoice (also covers malformed output).
        self._client = client or anthropic.AsyncAnthropic(api_key=api_key or None, timeout=timeout, max_retries=0)

    async def extract(self, text: str) -> InvoiceExtraction:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": 16000,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": build_user_prompt(text)}],
            "output_config": {"effort": self.effort,
                              "format": {"type": "json_schema", "schema": LLM_JSON_SCHEMA}},
        }
        try:
            if self.fallbacks:
                resp = await self._client.beta.messages.create(betas=[_FALLBACK_BETA], fallbacks="default", **kwargs)
            else:
                resp = await self._client.messages.create(**kwargs)
        except (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APITimeoutError,
                anthropic.APIConnectionError) as exc:
            raise ProviderError(f"anthropic transient error: {exc}") from exc
        except anthropic.APIStatusError as exc:
            if exc.status_code in (408, 409, 429) or exc.status_code >= 500:
                raise ProviderError(f"anthropic {exc.status_code}: {exc}") from exc
            raise ProcessingError("EXTRACTION_FAILED", f"Anthropic API error {exc.status_code}: {exc}"[:300]) from exc
        except TypeError as exc:  # SDK raises this when no credentials are configured
            raise ProcessingError("EXTRACTION_FAILED", f"Anthropic credentials missing: {exc}"[:300]) from exc

        if resp.stop_reason == "refusal":
            details = getattr(resp, "stop_details", None)
            raise ProcessingError("EXTRACTION_FAILED", f"Model declined the request: {details}"[:300])
        if resp.stop_reason == "max_tokens":
            raise ProviderError("output truncated at max_tokens")
        text_block = next((b.text for b in resp.content if getattr(b, "type", None) == "text"), None)
        if not text_block:
            raise ProviderError("no text block in response")
        try:
            return from_llm_json(json.loads(text_block))
        except (json.JSONDecodeError, ValueError, TypeError) as exc:
            raise ProviderError(f"malformed JSON output: {exc}") from exc
