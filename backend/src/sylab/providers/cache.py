"""Response cache keyed by everything that can change the answer.

Stage 3 adds the database-backed store (``llm_calls_cache``); both satisfy ``CacheStore``.
"""

from __future__ import annotations

import hashlib
import json
from typing import Protocol

from sylab.providers.base import Completion, CompletionRequest


def cache_key(provider: str, request: CompletionRequest) -> str:
    """sha256(provider, model, params, messages, trial). API keys are never part of it."""
    payload = {"provider": provider, **request.model_dump(mode="json")}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


class CacheStore(Protocol):
    async def get(self, key: str) -> Completion | None: ...

    async def set(self, key: str, completion: Completion) -> None: ...


class MemoryCache:
    def __init__(self) -> None:
        self._items: dict[str, Completion] = {}

    async def get(self, key: str) -> Completion | None:
        return self._items.get(key)

    async def set(self, key: str, completion: Completion) -> None:
        self._items[key] = completion
