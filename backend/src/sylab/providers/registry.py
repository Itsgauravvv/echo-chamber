"""Builds LLM clients from settings, sharing one rate limiter per provider and model."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace

from pydantic import SecretStr

from sylab.providers.anthropic import AnthropicProvider
from sylab.providers.base import LLMProvider, ProviderError
from sylab.providers.budget import AttemptLog
from sylab.providers.cache import CacheStore
from sylab.providers.catalog import ModelSpec, find_spec
from sylab.providers.client import LLMClient
from sylab.providers.gemini import GeminiProvider
from sylab.providers.mock import MockProvider
from sylab.providers.ollama import OllamaProvider
from sylab.providers.openai_compat import GroqProvider, OpenAICompatProvider, OpenAIProvider
from sylab.providers.ratelimit import RateLimiter
from sylab.scenarios.schema import Scenario
from sylab.settings import Settings

OWN_KEY = " (caller's key)"  # marks these attempts in the log
PROVIDERS: tuple[str, ...] = (
    "mock",
    "ollama",
    "groq",
    "gemini",
    "openai",
    "anthropic",
    "openai_compat",
)


def _need(value: str | SecretStr | None, variable: str) -> str:
    if value is None:
        raise ProviderError(f"{variable} is not set; add it to .env")
    return value.get_secret_value() if isinstance(value, SecretStr) else value


class _OwnKeyLog:
    """Counts a caller's attempts toward the experiment's cap, but not toward our daily quota."""

    def __init__(self, log: AttemptLog) -> None:
        self._log = log

    def start(self, provider: str, model: str, tokens: int, experiment_id: int | None) -> int:
        return self._log.start(f"{provider}{OWN_KEY}", model, tokens, experiment_id)

    def finish(self, attempt_id: int, tokens: int, error: str | None) -> None:
        self._log.finish(attempt_id, tokens, error)

    def recent(self, provider: str, model: str) -> list[tuple[float, int]]:
        return []


class ProviderRegistry:
    def __init__(
        self,
        settings: Settings,
        scenarios: Iterable[Scenario],
        cache: CacheStore | None = None,
        attempts: AttemptLog | None = None,
        keys: Mapping[str, SecretStr] | None = None,
    ) -> None:
        """``keys`` are a caller's own, by provider. They live only as long as this object."""
        self._keys = dict(keys or {})
        self._settings = settings
        self._scenarios = list(scenarios)
        self._cache = cache
        self._attempts = attempts
        self._clients: dict[tuple[str, str], LLMClient] = {}

    def configured(self) -> list[str]:
        """Providers that can be used right now (Ollama is listed but may not be running)."""
        s = self._settings
        optional = {
            "groq": s.groq_api_key,
            "gemini": s.gemini_api_key,
            "openai": s.openai_api_key,
            "anthropic": s.anthropic_api_key,
            "openai_compat": s.openai_compat_base_url,
        }
        return ["mock", "ollama", *(name for name, value in optional.items() if value)]

    def _provider(self, name: str, api_key: str | None) -> LLMProvider:
        s = self._settings
        if name == "mock":
            return MockProvider(self._scenarios)
        if name == "ollama":
            return OllamaProvider(s.ollama_base_url)
        if name == "groq":
            return GroqProvider(api_key or _need(s.groq_api_key, "GROQ_API_KEY"))
        if name == "gemini":
            return GeminiProvider(api_key or _need(s.gemini_api_key, "GEMINI_API_KEY"))
        if name == "openai":
            return OpenAIProvider(api_key or _need(s.openai_api_key, "OPENAI_API_KEY (or API_KEY)"))
        if name == "anthropic":
            return AnthropicProvider(api_key or _need(s.anthropic_api_key, "ANTHROPIC_API_KEY"))
        if name == "openai_compat":
            stored = s.openai_compat_api_key
            return OpenAICompatProvider(
                _need(s.openai_compat_base_url, "OPENAI_COMPAT_BASE_URL"),
                api_key or (stored.get_secret_value() if stored else None),
            )
        raise ProviderError(f"unknown provider {name!r}")

    def spec(self, provider: str, model: str) -> ModelSpec:
        spec = find_spec(provider, model)
        if provider == "gemini":
            rpm, rpd = self._settings.gemini_rpm, self._settings.gemini_rpd
            limits = replace(spec.limits, rpm=rpm or spec.limits.rpm, rpd=rpd or spec.limits.rpd)
            spec = replace(spec, limits=limits)
        return spec

    def client(self, provider: str, model: str) -> LLMClient:
        """The one client for this model, so that its rate limit is shared too."""
        key = (provider, model)
        if key not in self._clients:
            spec = self.spec(provider, model)
            limiter = RateLimiter(spec.limits)
            attempts, own = self._attempts, self._keys.get(provider)
            if attempts is not None and own is not None:
                attempts = _OwnKeyLog(attempts)
            if attempts is not None:
                limiter.restore(attempts.recent(provider, model))
            self._clients[key] = LLMClient(
                self._provider(provider, own.get_secret_value() if own else None),
                spec,
                limiter=limiter,
                cache=self._cache,
                attempts=attempts,
            )
        return self._clients[key]

    async def aclose(self) -> None:
        for client in self._clients.values():
            await client.aclose()
        self._clients.clear()
