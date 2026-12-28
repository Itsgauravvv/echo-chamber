"""What we know about each model, copied from the providers' own docs with a date.

Limits change without notice. Re-check the ``source`` before planning a real run; the live
values for an account are in each provider's console.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sylab.providers.base import GenerationParams, Reasoning
from sylab.providers.ratelimit import Limits

GROQ_DOCS = "https://console.groq.com/docs/rate-limits"
GEMINI_DOCS = "https://ai.google.dev/gemini-api/docs/pricing"
OPENAI_DOCS = "https://developers.openai.com/api/docs/models"
ANTHROPIC_DOCS = "https://platform.claude.com/docs/en/about-claude/pricing"
VERIFIED = "2026-12-24"
VERIFIED_LATER = "2026-12-27"
VERIFIED_LAST = "2026-12-28"

# Per organisation AND per model. The same page lists 1K RPM for the paid Developer plan.
_GROQ_FREE = Limits(rpm=10, rpd=100, tpm=8_000, tpd=200_000)
# Google publishes no free-tier numbers for text models. These are deliberately cautious guesses;
# override with GEMINI_RPM / GEMINI_RPD from https://aistudio.google.com/rate-limit
GEMINI_ASSUMED = Limits(rpm=5, rpd=100)
# "Build", the lowest paid tier. No daily limit is published, and the free tier is not supported.
_OPENAI_BUILD = Limits(rpm=5_000, tpm=2_000_000)
_OPENAI_BUILD_LARGE = Limits(rpm=5_000, tpm=1_000_000)
# "Start", the lowest tier with published limits. Anthropic counts input and output apart; tpm is
# the smaller of the two, for output. A new account can start lower: platform.claude.com shows it.
# https://platform.claude.com/docs/en/api/rate-limits
_ANTHROPIC_START = Limits(rpm=4_000, tpm=400_000)
_ANTHROPIC_START_FABLE = Limits(rpm=4_000, tpm=100_000)
# Hidden reasoning counts toward max_tokens. A model that cannot switch it off gets this much on
# top, or a short limit would be used up before the answer starts.
THINKING_ROOM = 2_048


@dataclass(frozen=True)
class ModelSpec:
    provider: str
    model: str
    limits: Limits = field(default_factory=Limits)
    supports_temperature: bool = True
    supports_seed: bool = True
    default_reasoning: Reasoning | None = None
    thinking_room: int = 0  # added to max_tokens while the model reasons
    price: tuple[float, float] | None = None  # USD per 1M input and output tokens; None = unknown
    source: str = ""
    verified: str = ""

    def resolve(self, params: GenerationParams) -> tuple[GenerationParams, list[str]]:
        """Params as they will really be sent, with a note for anything dropped."""
        updates: dict[str, object] = {}
        notes: list[str] = []
        if params.temperature is not None and not self.supports_temperature:
            updates["temperature"] = None
            notes.append(f"temperature was not sent: {self.model} ignores or may reject it")
        if params.reasoning is None and self.default_reasoning is not None:
            updates["reasoning"] = self.default_reasoning
        if params.seed is not None and not self.supports_seed:
            updates["seed"] = None
            notes.append(f"seed was not sent: {self.model} has none")
        if self.thinking_room and updates.get("reasoning", params.reasoning) != "none":
            updates["max_tokens"] = params.max_tokens + self.thinking_room
            notes.append(f"max_tokens includes {self.thinking_room} for hidden reasoning")
        return params.model_copy(update=updates), notes


def _groq(model: str, reasoning: Reasoning) -> ModelSpec:
    return ModelSpec(
        "groq",
        model,
        _GROQ_FREE,
        default_reasoning=reasoning,
        source=GROQ_DOCS,
        verified=VERIFIED,
    )


def _gemini(model: str, *, temperature: bool, reasoning: Reasoning) -> ModelSpec:
    return ModelSpec(
        "gemini",
        model,
        GEMINI_ASSUMED,
        supports_temperature=temperature,
        default_reasoning=reasoning,
        source=GEMINI_DOCS,
        verified=VERIFIED,
    )


def _openai(
    model: str,
    price: tuple[float, float],
    limits: Limits = _OPENAI_BUILD,
    page: str = "",
    verified: str = VERIFIED,
    reasoning: Reasoning | None = "none",  # None: the model has no such setting
) -> ModelSpec:
    # The docs say some models reject a custom temperature and do not say which, so none is sent.
    return ModelSpec(
        "openai",
        model,
        limits,
        supports_temperature=False,
        default_reasoning=reasoning,
        thinking_room=0 if reasoning in (None, "none") else THINKING_ROOM,
        price=price,
        source=f"{OPENAI_DOCS}/{page or model}",
        verified=verified,
    )


def _anthropic(
    model: str,
    price: tuple[float, float],
    reasoning: Reasoning = "low",
    limits: Limits = _ANTHROPIC_START,
) -> ModelSpec:
    # The API has no seed, and since version 2026-10-21 no temperature either.
    return ModelSpec(
        "anthropic",
        model,
        limits,
        supports_temperature=False,
        supports_seed=False,
        default_reasoning=reasoning,
        thinking_room=0 if reasoning == "none" else THINKING_ROOM,
        price=price,
        source=ANTHROPIC_DOCS,
        verified=VERIFIED_LATER,
    )


# Reasoning is set to each model's lowest documented level: it saves scarce tokens, and the lab
# studies the visible answer. Raise it per experiment through GenerationParams.reasoning.
CATALOG: tuple[ModelSpec, ...] = (
    _groq("openai/gpt-oss-20b", "low"),
    _groq("openai/gpt-oss-120b", "low"),
    _groq("qwen/qwen3.8-27b", "none"),  # preview model: may disappear at short notice
    _gemini("gemini-3.5-flash-lite", temperature=False, reasoning="minimal"),
    _gemini("gemini-3.1-flash-lite", temperature=True, reasoning="minimal"),  # ends 2027-05-07
    _gemini("gemini-3.6-flash", temperature=False, reasoning="minimal"),
    _gemini("gemini-helium", temperature=False, reasoning="minimal"),
    _openai("gpt-6-luna", (0.10, 0.50)),  # prices: developers.openai.com/api/docs/pricing
    _openai("gpt-6.1-terra", (1.00, 5.00), _OPENAI_BUILD_LARGE, verified=VERIFIED_LATER),
    # These two reject reasoning "none".
    _openai(
        "gpt-6.2-sol", (2.00, 10.00), _OPENAI_BUILD_LARGE, verified=VERIFIED_LATER, reasoning="low"
    ),
    _openai(
        "gpt-6.3-astra",
        (8.00, 40.00),
        _OPENAI_BUILD_LARGE,
        verified=VERIFIED_LATER,
        reasoning="low",
    ),
    _openai("gpt-5.6-luna", (0.20, 1.20)),
    # A fixed version of gpt-5.5. The price is for prompts below 272K tokens; ours are far smaller.
    _openai(
        "gpt-5.5-2026-04-23",
        (5.00, 30.00),
        _OPENAI_BUILD_LARGE,
        page="gpt-5.5",
        verified="2026-12-26",
    ),
    # From 2024, to compare with. OpenAI shuts it down on 2027-01-14 and names gpt-6-luna instead:
    # https://developers.openai.com/api/docs/deprecations
    _openai(
        "gpt-4o-mini-2024-07-18",
        (0.15, 0.60),
        page="gpt-4o-mini",
        verified=VERIFIED_LAST,
        reasoning=None,
    ),
    # Only Haiku can switch thinking off. Its price is for prompts up to 100K tokens.
    _anthropic("claude-haiku-5-5", (0.10, 0.50), "none"),
    _anthropic("claude-sonnet-5-6", (2.00, 10.00)),
    _anthropic("claude-opus-5-6", (4.00, 20.00)),
    _anthropic("claude-fable-5-2", (8.00, 40.00), limits=_ANTHROPIC_START_FABLE),
    ModelSpec("ollama", "llama3.1", verified=VERIFIED),
    ModelSpec("ollama", "phi3", verified=VERIFIED),
)


def find_spec(provider: str, model: str) -> ModelSpec:
    for spec in CATALOG:
        if (spec.provider, spec.model) == (provider, model.removesuffix(":latest")):
            return spec
    if provider == "anthropic":  # most Claude models always think, so leave room for it
        return ModelSpec(
            provider,
            model,
            supports_temperature=False,
            supports_seed=False,
            thinking_room=THINKING_ROOM,
        )
    return ModelSpec(provider, model, supports_temperature=provider != "openai")
