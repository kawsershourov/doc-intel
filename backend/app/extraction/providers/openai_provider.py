"""OpenAI extraction via the openai SDK with strict JSON-schema response format."""

from __future__ import annotations

import json
from typing import Any

import openai

from app.extraction.prompts import LLM_JSON_SCHEMA, SYSTEM_PROMPT, build_user_prompt, from_llm_json
from app.extraction.providers.base import ProviderError
from app.extraction.schema import InvoiceExtraction
from app.processing.types import ProcessingError


class OpenAIProvider:
    name = "openai"

    def __init__(self, api_key: str | None = None, model: str | None = None, timeout: float = 90.0,
                 client: Any | None = None, base_url: str | None = None) -> None:
        if not model:
            raise ValueError("LLM_MODEL must be set when LLM_PROVIDER=openai")
        self.model = model
        self._client = client or openai.AsyncOpenAI(api_key=api_key or None, base_url=base_url or None,
                                                     timeout=timeout, max_retries=0)

    async def extract(self, text: str) -> InvoiceExtraction:
        try:
            resp = await self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user", "content": build_user_prompt(text)}],
                response_format={"type": "json_schema",
                                 "json_schema": {"name": "invoice", "schema": LLM_JSON_SCHEMA, "strict": True}},
            )
        except (openai.RateLimitError, openai.InternalServerError, openai.APITimeoutError,
                openai.APIConnectionError) as exc:
            raise ProviderError(f"openai transient error: {exc}") from exc
        except openai.APIStatusError as exc:
            raise ProcessingError("EXTRACTION_FAILED", f"OpenAI API error {exc.status_code}: {exc}"[:300]) from exc
        except openai.OpenAIError as exc:  # e.g. missing API key
            raise ProcessingError("EXTRACTION_FAILED", f"OpenAI client error: {exc}"[:300]) from exc

        choice = resp.choices[0]
        if getattr(choice.message, "refusal", None):
            raise ProcessingError("EXTRACTION_FAILED", f"Model refused: {choice.message.refusal}"[:300])
        if choice.finish_reason == "length":
            raise ProviderError("output truncated")
        try:
            return from_llm_json(json.loads(choice.message.content or ""))
        except (json.JSONDecodeError, ValueError, TypeError) as exc:
            raise ProviderError(f"malformed JSON output: {exc}") from exc
