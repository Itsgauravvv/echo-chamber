"""Strip API keys from anything that might be logged, stored or shown."""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable

REDACTED = "[REDACTED]"

_KEY_SHAPES = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    r"AIza[A-Za-z0-9_-]{30,}"  # Google API key
    r"|AQ\.[A-Za-z0-9_-]{20,}"  # Google auth key
    r"|gsk_[A-Za-z0-9]{16,}"  # Groq
    r"|sk-[A-Za-z0-9_-]{16,}"  # OpenAI, Anthropic and OpenRouter style
    r")"
)
_LABELLED = re.compile(
    r"(?i)((?:authorization|x-goog-api-key|api[-_]?key)[\"']?\s*[:=]\s*[\"']?(?:bearer\s+)?)"
    r"[^\s\"',}]+"
)


def redact(text: str, secrets: Iterable[str | None] = ()) -> str:
    """Remove the given ``secrets`` plus anything that looks like a provider key."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, REDACTED)
    text = _KEY_SHAPES.sub(REDACTED, text)
    return _LABELLED.sub(rf"\1{REDACTED}", text)


def holds_key(text: str, secrets: Iterable[str] = ()) -> bool:
    """Whether ``text`` has one of these ``secrets`` or anything shaped like a provider key."""
    return bool(_KEY_SHAPES.search(text)) or any(secret in text for secret in secrets if secret)


class RedactingFilter(logging.Filter):
    """Attach to a handler (or logger) so no record leaves with a key in it."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = ()
        if record.exc_info:
            record.exc_text = redact(logging.Formatter().formatException(record.exc_info))
        return True
