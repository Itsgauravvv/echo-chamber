"""Shared HTTP plumbing: one attempt, and one consistent mapping from failures to errors."""

from __future__ import annotations

import re
import time
from collections.abc import Iterable
from typing import Any

import httpx

from sylab.providers.base import (
    ProviderError,
    QuotaExhaustedError,
    RateLimitedError,
    RequestTooLargeError,
)
from sylab.redact import redact

TIMEOUT = httpx.Timeout(120.0, connect=10.0)
# A 429 asking for longer than this is a daily quota in disguise, not a brief slowdown.
MAX_RETRY_AFTER = 120.0
_PER_DAY = re.compile(r"per\s?day|\b[RT]PD\b", re.IGNORECASE)


def error_for_status(
    provider: str,
    status: int,
    message: str,
    *,
    detail: str = "",
    retry_after: float | None = None,
    secrets: Iterable[str | None] = (),
) -> ProviderError:
    """``message`` is shown (after redaction); ``detail`` is only searched for quota hints."""
    text = f"{provider} returned HTTP {status}: {redact(message, secrets)[:500]}"
    if status == 429:
        daily = _PER_DAY.search(f"{message} {detail}") or (retry_after or 0) > MAX_RETRY_AFTER
        if daily:
            return QuotaExhaustedError(text, status=status, retry_after=retry_after)
        return RateLimitedError(text, status=status, retryable=True, retry_after=retry_after)
    if status == 413:
        return RequestTooLargeError(text, status=status)
    retryable = status == 408 or status >= 500
    return ProviderError(text, status=status, retryable=retryable, retry_after=retry_after)


def transport_error(provider: str, exc: httpx.HTTPError) -> ProviderError:
    return ProviderError(f"{provider} request failed: {type(exc).__name__}", retryable=True)


def out_of_tokens(provider: str) -> ProviderError:
    return ProviderError(
        f"{provider} hit max_tokens before writing any answer; raise max_tokens or lower reasoning"
    )


def _retry_after(response: httpx.Response) -> float | None:
    try:
        return float(response.headers["retry-after"])
    except (KeyError, ValueError):
        return None


def _error_message(response: httpx.Response) -> str:
    try:
        error = response.json()["error"]
    except (ValueError, KeyError, TypeError):
        return response.text
    return str(error.get("message", error)) if isinstance(error, dict) else str(error)


async def post_json(
    client: httpx.AsyncClient,
    path: str,
    body: dict[str, Any],
    *,
    provider: str,
    secrets: Iterable[str | None] = (),
) -> tuple[dict[str, Any], float]:
    """POST once; return the JSON object and the latency in milliseconds."""
    start = time.perf_counter()
    try:
        response = await client.post(path, json=body)
    except httpx.HTTPError as exc:
        raise transport_error(provider, exc) from exc
    latency = (time.perf_counter() - start) * 1000
    if response.is_error:
        raise error_for_status(
            provider,
            response.status_code,
            _error_message(response),
            retry_after=_retry_after(response),
            secrets=secrets,
        )
    try:
        data = response.json()
    except ValueError as exc:
        raise ProviderError(f"{provider} sent a reply that is not JSON", retryable=True) from exc
    if not isinstance(data, dict):
        raise ProviderError(f"{provider} sent an unexpected reply", retryable=True)
    return data, latency
