"""The one interface every LLM provider implements, and the errors they may raise."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["system", "user", "assistant"]
FinishReason = Literal["stop", "length", "blocked", "other"]
Reasoning = Literal["none", "minimal", "low", "medium", "high"]


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Message(_Frozen):
    role: Role
    content: str


class GenerationParams(_Frozen):
    # None means "not sent, provider default applies".
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int = Field(default=512, ge=1)
    seed: int | None = None
    reasoning: Reasoning | None = None


class CompletionRequest(_Frozen):
    model: str
    messages: tuple[Message, ...] = Field(min_length=1)
    params: GenerationParams = GenerationParams()
    # Which repeat this is. Never sent to the provider; it keeps repeats apart in the cache.
    trial: int = Field(default=0, ge=0)


class Completion(BaseModel):
    """A provider's answer plus everything needed to audit it later."""

    model_config = ConfigDict(extra="forbid")

    text: str
    provider: str
    model: str
    params: GenerationParams  # what was actually sent, after dropping unsupported settings
    finish_reason: FinishReason = "stop"
    input_tokens: int = 0
    output_tokens: int = 0  # includes hidden reasoning tokens
    latency_ms: float = 0.0
    raw: dict[str, Any] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)
    mock: bool = False
    cached: bool = False
    cache_key: str | None = None  # where the reply is stored, if it is


class ProviderError(Exception):
    """A provider call failed. ``retryable`` says whether trying again could help."""

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        retryable: bool = False,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.retryable = retryable
        self.retry_after = retry_after


class RateLimitedError(ProviderError):
    """HTTP 429 that should clear up within seconds or minutes."""


class QuotaExhaustedError(ProviderError):
    """A daily quota or the account's credit is used up. Retrying is pointless; pause."""


class RequestTooLargeError(ProviderError):
    """One request needs more tokens than the per-minute limit can ever grant."""


class LLMProvider(ABC):
    name: str
    is_mock: bool = False

    @abstractmethod
    async def complete(self, request: CompletionRequest) -> Completion:
        """Make exactly one attempt. Retries and rate limits live in ``LLMClient``."""

    async def aclose(self) -> None:  # noqa: B027 - optional hook
        """Release network resources, if any."""


def estimate_tokens(text: str) -> int:
    """Rough size (about four characters per token), used only for budgeting."""
    return max(1, len(text) // 4)
