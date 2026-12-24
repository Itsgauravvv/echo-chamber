"""Local models through Ollama's native API. Free, private, no key, no quota."""

from __future__ import annotations

from typing import Any

import httpx

from sylab.providers._http import out_of_tokens, post_json
from sylab.providers.base import Completion, CompletionRequest, LLMProvider, ProviderError

DEFAULT_URL = "http://localhost:11434"
# Ollama silently drops the oldest messages past num_ctx, which would erase the question.
NUM_CTX = 8192


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(
        self, base_url: str = DEFAULT_URL, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._base_url = base_url
        # CPU-only generation can take minutes, so the read timeout is generous.
        timeout = httpx.Timeout(600.0, connect=5.0)
        self._http = httpx.AsyncClient(base_url=base_url, timeout=timeout, transport=transport)

    async def complete(self, request: CompletionRequest) -> Completion:
        params = request.params
        options: dict[str, Any] = {"num_predict": params.max_tokens, "num_ctx": NUM_CTX}
        if params.temperature is not None:
            options["temperature"] = params.temperature
        if params.seed is not None:
            options["seed"] = params.seed
        body: dict[str, Any] = {
            "model": request.model,
            "messages": [m.model_dump() for m in request.messages],
            "stream": False,
            "options": options,
        }
        if params.reasoning is not None:
            level = "low" if params.reasoning == "minimal" else params.reasoning
            body["think"] = False if level == "none" else level
        try:
            data, latency = await post_json(self._http, "/api/chat", body, provider=self.name)
        except ProviderError as exc:
            if exc.status == 404:
                hint = f"model not found; run: ollama pull {request.model}"
                raise ProviderError(hint, status=404) from exc
            if isinstance(exc.__cause__, httpx.ConnectError):
                raise ProviderError(f"cannot reach {self._base_url}; is Ollama running?") from exc
            raise
        text = str((data.get("message") or {}).get("content") or "").strip()
        finish = "length" if data.get("done_reason") == "length" else "stop"
        if not text and finish == "length":
            raise out_of_tokens(self.name)
        return Completion(
            text=text,
            provider=self.name,
            model=request.model,
            params=params,
            finish_reason="length" if finish == "length" else "stop",
            input_tokens=data.get("prompt_eval_count") or 0,
            output_tokens=data.get("eval_count") or 0,
            latency_ms=latency,
            raw=data,
        )

    async def aclose(self) -> None:
        await self._http.aclose()
