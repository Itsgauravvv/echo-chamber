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
# Money, not speed: retrying never helps. OpenAI and Anthropic send most of these as 429 too.
# https://developers.openai.com/api/docs/guides/error-codes (checked 2026-12-24)
# https://platform.claude.com/docs/en/api/errors (checked 2026-12-27)
_BILLING = frozenset(
    {
        "credit_balance_exhausted",
        "billing_not_active",
        "api_key_spend_limit_exceeded",
        "project_spend_limit_exceeded",
        "organization_spend_limit_exceeded",
        "organization_usage_limit_exceeded",
        "insufficient_quota",
        "billing_error",
        "enforced_spend_limit_reached",
    }
)
_PER_DAY = re.compile(r"per\s?day|\b[RT]PD\b", re.IGNORECASE)


def error_for_status(
    provider: str,
    status: int,
    message: str,
    *,
    detail: str = "",
    retry_after: float | None = None,
    secrets: Iterable[str | None] = (),
    codes: Iterable[object] = (),
    may_retry: bool = True,
) -> ProviderError:
    """``message`` is shown (after redaction); ``detail`` is only searched for quota hints.

    ``codes`` are the error's machine-readable names. ``may_retry=False`` means the server said so.
    """
    text = f"{provider} returned HTTP {status}: {redact(message, secrets)[:500]}"
    if not _BILLING.isdisjoint(map(str, codes)):
        return QuotaExhaustedError(text, status=status, retry_after=retry_after)
    if status == 429:
        daily = _PER_DAY.search(f"{message} {detail}") or (retry_after or 0) > MAX_RETRY_AFTER
        if daily or not may_retry:
            return QuotaExhaustedError(text, status=status, retry_after=retry_after)
        return RateLimitedError(text, status=status, retryable=True, retry_after=retry_after)
    if status == 413:
        return RequestTooLargeError(text, status=status)
    retryable = may_retry and (status == 408 or status >= 500)
    return ProviderError(text, status=status, retryable=retryable, retry_after=retry_after)


def transport_error(provider: str, exc: BaseException) -> ProviderError:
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


def _error(response: httpx.Response) -> tuple[str, list[object]]:
    """The error's message, and its ``code`` and ``type`` if it has them."""
    try:
        error = response.json()["error"]
    except (ValueError, KeyError, TypeError):
        return response.text, []
    if not isinstance(error, dict):
        return str(error), []
    return str(error.get("message", error)), [error.get("code"), error.get("type")]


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
        message, codes = _error(response)
        raise error_for_status(
            provider,
            response.status_code,
            message,
            retry_after=_retry_after(response),
            secrets=secrets,
            codes=codes,
            may_retry=response.headers.get("x-should-retry", "").lower() != "false",
        )
    try:
        data = response.json()
    except ValueError as exc:
        raise ProviderError(f"{provider} sent a reply that is not JSON", retryable=True) from exc
    if not isinstance(data, dict):
        raise ProviderError(f"{provider} sent an unexpected reply", retryable=True)
    return data, latency
