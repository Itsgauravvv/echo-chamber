"""Any OpenAI-style ``/chat/completions`` endpoint, with OpenAI and Groq as special cases."""

from __future__ import annotations

import re
from typing import Any

import httpx

from sylab.providers._http import TIMEOUT, out_of_tokens, post_json
from sylab.providers.base import (
    Completion,
    CompletionRequest,
    FinishReason,
    LLMProvider,
    ProviderError,
)

_THINK = re.compile(r"<think>.*?</think>\s*", re.DOTALL)
_FINISH: dict[str | None, FinishReason] = {
    "stop": "stop",
    None: "stop",
    "length": "length",
    "content_filter": "blocked",
}


class OpenAICompatProvider(LLMProvider):
    name = "openai_compat"
    token_field = "max_tokens"  # noqa: S105 - a request field name, not a secret

    def __init__(
        self,
        base_url: str,
        api_key: str | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/") + "/",
            headers=headers,
            timeout=TIMEOUT,
            transport=transport,
        )

    def _reasoning_fields(self, request: CompletionRequest) -> dict[str, Any]:
        reasoning = request.params.reasoning
        return {"reasoning_effort": reasoning} if reasoning else {}

    def _body(self, request: CompletionRequest) -> dict[str, Any]:
        params = request.params
        body: dict[str, Any] = {
            "model": request.model,
            "messages": [m.model_dump() for m in request.messages],
            self.token_field: params.max_tokens,
        }
        if params.temperature is not None:
            body["temperature"] = params.temperature
        if params.seed is not None:
            body["seed"] = params.seed
        return body | self._reasoning_fields(request)

    async def complete(self, request: CompletionRequest) -> Completion:
        data, latency = await post_json(
            self._http,
            "chat/completions",
            self._body(request),
            provider=self.name,
            secrets=[self._api_key],
        )
        try:
            choice = data["choices"][0]
            content = choice["message"].get("content") or ""
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise ProviderError(f"{self.name} reply has no choices", retryable=True) from exc
        text = _THINK.sub("", content).strip()
        finish = _FINISH.get(choice.get("finish_reason"), "other")
        if not text and finish == "length":
            raise out_of_tokens(self.name)
        usage = data.get("usage") or {}
        return Completion(
            text=text,
            provider=self.name,
            model=request.model,
            params=request.params,
            finish_reason=finish,
            input_tokens=usage.get("prompt_tokens") or 0,
            output_tokens=usage.get("completion_tokens") or 0,
            latency_ms=latency,
            raw=data,
            notes=["inline thinking removed from the answer"] if _THINK.search(content) else [],
        )

    async def aclose(self) -> None:
        await self._http.aclose()


class OpenAIProvider(OpenAICompatProvider):
    """OpenAI's own API. Paid: see the prices in ``catalog.py``."""

    name = "openai"
    token_field = "max_completion_tokens"  # noqa: S105 - some models reject max_tokens

    def __init__(self, api_key: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        super().__init__("https://api.openai.com/v1", api_key, transport=transport)


class GroqProvider(OpenAICompatProvider):
    name = "groq"
    token_field = "max_completion_tokens"  # noqa: S105 - Groq deprecated max_tokens

    def __init__(self, api_key: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        super().__init__("https://api.groq.com/openai/v1", api_key, transport=transport)

    def _reasoning_fields(self, request: CompletionRequest) -> dict[str, Any]:
        fields = super()._reasoning_fields(request)
        # Otherwise some models put their reasoning inside the answer text.
        return fields | {"include_reasoning": False} if fields else {}
