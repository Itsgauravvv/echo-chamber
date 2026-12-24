"""Google Gemini through the official google-genai SDK (stateless generateContent)."""

from __future__ import annotations

import re
import time
from typing import Any

import httpx
from google import genai
from google.genai import errors, types

from sylab.providers._http import TIMEOUT, error_for_status, out_of_tokens, transport_error
from sylab.providers.base import (
    Completion,
    CompletionRequest,
    FinishReason,
    LLMProvider,
    Reasoning,
)

_BLOCKED = {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"}
# Gemini 3 and later cannot switch thinking off completely; "minimal" is the lowest level.
_LEVELS: dict[Reasoning, types.ThinkingLevel] = {
    "none": types.ThinkingLevel.MINIMAL,
    "minimal": types.ThinkingLevel.MINIMAL,
    "low": types.ThinkingLevel.LOW,
    "medium": types.ThinkingLevel.MEDIUM,
    "high": types.ThinkingLevel.HIGH,
}


def _finish(reason: str | None, *, prompt_blocked: bool) -> FinishReason:
    if prompt_blocked or reason in _BLOCKED:
        return "blocked"
    if reason == "MAX_TOKENS":
        return "length"
    return "stop" if reason == "STOP" else "other"


def _retry_delay(details: Any) -> float | None:
    match = re.search(r"'retryDelay': '([\d.]+)s'", str(details))
    return float(match[1]) if match else None


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, api_key: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._api_key = api_key
        self._http = httpx.AsyncClient(timeout=TIMEOUT, transport=transport)
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                httpx_async_client=self._http,
                # One attempt only: LLMClient owns retries so that each one is rate limited.
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    def _config(self, request: CompletionRequest) -> types.GenerateContentConfig:
        params = request.params
        system = "\n\n".join(m.content for m in request.messages if m.role == "system")
        thinking = None
        if params.reasoning is not None:
            thinking = types.ThinkingConfig(thinking_level=_LEVELS[params.reasoning])
        return types.GenerateContentConfig(
            system_instruction=system or None,
            max_output_tokens=params.max_tokens,
            temperature=params.temperature,
            seed=params.seed,
            thinking_config=thinking,
        )

    async def complete(self, request: CompletionRequest) -> Completion:
        contents: list[types.ContentUnion] = [
            types.Content(
                role="model" if m.role == "assistant" else "user",
                parts=[types.Part(text=m.content)],
            )
            for m in request.messages
            if m.role != "system"
        ]
        start = time.perf_counter()
        try:
            response = await self._client.aio.models.generate_content(
                model=request.model, contents=contents, config=self._config(request)
            )
        except errors.APIError as exc:
            raise error_for_status(
                self.name,
                exc.code,
                exc.message or "",
                detail=str(exc.details),
                retry_after=_retry_delay(exc.details),
                secrets=[self._api_key],
            ) from None  # the SDK's own message may echo the key
        except httpx.HTTPError as exc:
            raise transport_error(self.name, exc) from exc
        latency = (time.perf_counter() - start) * 1000

        candidate = response.candidates[0] if response.candidates else None
        parts = (candidate.content.parts or []) if candidate and candidate.content else []
        text = "".join(p.text for p in parts if p.text and not p.thought).strip()
        reason = candidate.finish_reason if candidate else None
        finish = _finish(reason.value if reason else None, prompt_blocked=candidate is None)
        if not text and finish == "length":
            raise out_of_tokens(self.name)
        usage = response.usage_metadata or types.GenerateContentResponseUsageMetadata()
        return Completion(
            text=text,
            provider=self.name,
            model=request.model,
            params=request.params,
            finish_reason=finish,
            input_tokens=usage.prompt_token_count or 0,
            output_tokens=(usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0),
            latency_ms=latency,
            raw=response.model_dump(
                mode="json", exclude_none=True, exclude={"sdk_http_response", "parsed"}
            ),
        )

    async def aclose(self) -> None:
        await self._http.aclose()
