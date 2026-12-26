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
VERIFIED = "2026-12-24"

# Per organisation AND per model. The same page lists 1K RPM for the paid Developer plan.
_GROQ_FREE = Limits(rpm=10, rpd=100, tpm=8_000, tpd=200_000)
# Google publishes no free-tier numbers for text models. These are deliberately cautious guesses;
# override with GEMINI_RPM / GEMINI_RPD from https://aistudio.google.com/rate-limit
GEMINI_ASSUMED = Limits(rpm=5, rpd=100)
# "Build", the lowest paid tier. No daily limit is published, and the free tier is not supported.
_OPENAI_BUILD = Limits(rpm=5_000, tpm=2_000_000)


@dataclass(frozen=True)
class ModelSpec:
    provider: str
    model: str
    limits: Limits = field(default_factory=Limits)
    supports_temperature: bool = True
    default_reasoning: Reasoning | None = None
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
) -> ModelSpec:
    # The docs say some models reject a custom temperature and do not say which, so none is sent.
    return ModelSpec(
        "openai",
        model,
        limits,
        supports_temperature=False,
        default_reasoning="none",
        price=price,
        source=f"{OPENAI_DOCS}/{page or model}",
        verified=verified,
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
    # A fixed version of gpt-5.5. The price is for prompts below 272K tokens; ours are far smaller.
    _openai(
        "gpt-5.5-2026-04-23",
        (5.00, 30.00),
        Limits(rpm=5_000, tpm=1_000_000),
        page="gpt-5.5",
        verified="2026-12-26",
    ),
    _openai("gpt-6-luna", (0.10, 0.50)),  # prices: developers.openai.com/api/docs/pricing
    _openai("gpt-5.6-luna", (0.20, 1.20)),
    ModelSpec("ollama", "llama3.1", verified=VERIFIED),
    ModelSpec("ollama", "phi3", verified=VERIFIED),
)


def find_spec(provider: str, model: str) -> ModelSpec:
    for spec in CATALOG:
        if (spec.provider, spec.model) == (provider, model.removesuffix(":latest")):
            return spec
    return ModelSpec(provider, model, supports_temperature=provider != "openai")
