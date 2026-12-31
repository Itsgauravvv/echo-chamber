"""Who may ask for what. Runs before any route.

The API has no accounts, so on the user's own computer it answers only requests addressed to that
computer. Checking the address matters even there: any web page can send requests to ``localhost``,
directly or by pointing a host name of its own at it.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Sequence
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from sylab.api.errors import answer

LOCAL = frozenset({"localhost", "127.0.0.1", "::1"})
READING = frozenset({"GET", "HEAD", "OPTIONS"})
MOST_ADDRESSES = 10_000


def _is_local(host: str) -> bool:
    try:
        return urlsplit(f"//{host}").hostname in LOCAL
    except ValueError:
        return False


class RateLimit:
    """A bucket of requests per address that refills steadily."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic) -> None:
        self._most = float(per_minute)
        self._clock = clock
        self._left: dict[str, tuple[float, float]] = {}  # address -> (requests left, when)

    def wait(self, address: str) -> int:
        """0 if the request may go ahead, else the seconds to wait."""
        now = self._clock()
        left, at = self._left.get(address, (self._most, now))
        left = min(self._most, left + (now - at) * self._most / 60)
        if left < 1:
            return math.ceil((1 - left) * 60 / self._most)
        if len(self._left) >= MOST_ADDRESSES:  # a minute refills any bucket, so these are full
            self._left = {a: s for a, s in self._left.items() if now - s[1] < 60}
        self._left[address] = (left - 1, now)
        return 0


class Guard:
    def __init__(
        self, app: ASGIApp, *, demo: bool, origins: Sequence[str], limit: RateLimit
    ) -> None:
        self.app = app
        self._demo = demo
        self._origins = frozenset(origins)
        self._limit = limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        if refusal := self._refuse(scope["method"], headers):
            await answer(403, refusal)(scope, receive, send)
            return
        client = scope.get("client")
        if seconds := self._limit.wait(client[0] if client else ""):
            refused = answer(429, "too many requests", {"Retry-After": str(seconds)})
            await refused(scope, receive, send)
            return
        await self.app(scope, receive, send)

    def _refuse(self, method: str, headers: Headers) -> str | None:
        host = headers.get("host", "")
        if self._demo:
            return None if method in READING else "this is a read-only demo"
        if not _is_local(host):
            return "this server answers only on localhost"
        origin = headers.get("origin")
        if origin is None:
            # A browser tells no origin when another website asks for a picture or a script. It says
            # so in these headers. Following a link is fine.
            elsewhere = headers.get("sec-fetch-site") == "cross-site"
            if not elsewhere or headers.get("sec-fetch-mode") == "navigate":
                return None
        elif origin.partition("://")[2] == host or origin in self._origins:
            return None
        return "this website may not use the API; see CORS_ALLOWED_ORIGINS"
