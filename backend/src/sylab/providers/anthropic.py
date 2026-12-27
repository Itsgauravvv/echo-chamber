"""Anthropic's Claude models through the official SDK (stateless Messages API)."""

from __future__ import annotations

import re
import time
from typing import Literal

import anthropic
import httpx2
from anthropic.types import (
    AssistantMessageParam,
    MessageParam,
    OutputConfigParam,
    UserMessageParam,
)

from sylab.providers._http import error_for_status, out_of_tokens, transport_error
from sylab.providers.base import (
    Completion,
    CompletionRequest,
    FinishReason,
    LLMProvider,
    Reasoning,
)

_TIMEOUT = httpx2.Timeout(120.0, connect=10.0)
_FINISH: dict[str | None, FinishReason] = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "max_tokens": "length",
    "model_context_window_exceeded": "length",
    # The lab measures the model it asked for, so a refusal is never passed on to another model.
    "refusal": "blocked",
}
_EFFORT: dict[Reasoning, Literal["low", "medium", "high"]] = {
    "minimal": "low",
    "low": "low",
    "medium": "medium",
    "high": "high",
}
# An empty account and a spend limit set by the owner are HTTP 400 without a code of their own.
# https://platform.claude.com/docs/en/api/rate-limits (checked 2026-12-27)
_NO_MONEY = re.compile(r"API usage limits|credit balance is too low", re.IGNORECASE)


def _retry_after(headers: httpx2.Headers) -> float | None:
    try:
        return float(headers["retry-after"])
    except (KeyError, ValueError):
        return None


class AnthropicProvider(LLMProvider):
    """Paid: see the prices in ``catalog.py``."""

    name = "anthropic"

    def __init__(self, api_key: str, *, transport: httpx2.AsyncBaseTransport | None = None) -> None:
        self._api_key = api_key
        self._client = anthropic.AsyncAnthropic(
            api_key=api_key,
            # Set here so that an ANTHROPIC_BASE_URL meant for another program is not followed.
            base_url="https://api.anthropic.com",
            # One attempt only: LLMClient owns retries so that each one is rate limited.
            max_retries=0,
            open_telemetry=False,
            http_client=httpx2.AsyncClient(timeout=_TIMEOUT, transport=transport),
        )

    async def complete(self, request: CompletionRequest) -> Completion:
        """Temperature and seed do not exist in this API; ``ModelSpec.resolve`` drops them."""
        reasoning = request.params.reasoning
        system = "\n\n".join(m.content for m in request.messages if m.role == "system")
        messages: list[MessageParam] = [
            AssistantMessageParam(role="assistant", content=m.content)
            if m.role == "assistant"
            else UserMessageParam(role="user", content=m.content)
            for m in request.messages
            if m.role != "system"
        ]
        effort: OutputConfigParam = {}
        if reasoning is not None and reasoning != "none":
            effort = {"effort": _EFFORT[reasoning]}
        start = time.perf_counter()
        try:
            reply = await self._client.messages.create(
                model=request.model,
                max_tokens=request.params.max_tokens,
                messages=messages,
                system=system or anthropic.omit,
                thinking={"type": "disabled"} if reasoning == "none" else anthropic.omit,
                output_config=effort or anthropic.omit,
            )
        except anthropic.APIStatusError as exc:
            message = exc.api_message or ""
            raise error_for_status(
                self.name,
                exc.status_code,
                message,
                retry_after=_retry_after(exc.response.headers),
                secrets=[self._api_key],
                codes=[
                    exc.type,
                    exc.error_code,
                    "billing_error" if _NO_MONEY.search(message) else None,
                ],
                may_retry=exc.response.headers.get("x-should-retry", "").lower() != "false",
            ) from None  # the SDK's own message may echo the key
        except anthropic.APIConnectionError as exc:
            raise transport_error(self.name, exc.__cause__ or exc) from exc
        latency = (time.perf_counter() - start) * 1000

        text = "".join(block.text for block in reply.content if block.type == "text").strip()
        finish = _FINISH.get(reply.stop_reason, "other")
        if not text and finish == "length":
            raise out_of_tokens(self.name)
        return Completion(
            text=text,
            provider=self.name,
            model=request.model,
            params=request.params,
            finish_reason=finish,
            input_tokens=reply.usage.input_tokens,
            output_tokens=reply.usage.output_tokens,
            latency_ms=latency,
            raw=reply.model_dump(mode="json", exclude_none=True),
        )

    async def aclose(self) -> None:
        await self._client.close()
