from pathlib import Path

import pytest
from pydantic import SecretStr
from sqlalchemy import Engine

from sylab.db.attempts import DatabaseAttemptLog
from sylab.experiments.store import ExperimentStore
from sylab.providers.base import (
    CompletionRequest,
    GenerationParams,
    Message,
    ProviderError,
    QuotaExhaustedError,
)
from sylab.providers.cache import MemoryCache
from sylab.providers.catalog import CATALOG, THINKING_ROOM, find_spec
from sylab.providers.registry import ProviderRegistry
from sylab.scenarios.loader import load_bank
from sylab.settings import Settings
from tests.db.conftest import engine
from tests.experiments.conftest import make_spec

__all__ = ["engine"]

BANK = load_bank(Path(__file__).resolve().parents[3] / "scenarios").scenarios
KEY = "gsk_" + "s3cr3tK3y" * 5


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "OPENAI_API_KEY",
        "API_KEY",
        "ANTHROPIC_API_KEY",
        "OPENAI_COMPAT_API_KEY",
        "GEMINI_RPD",
    ):
        monkeypatch.delenv(name, raising=False)


def registry(**overrides: object) -> ProviderRegistry:
    settings = Settings(_env_file=None, **overrides)  # type: ignore[arg-type]
    return ProviderRegistry(settings, BANK, cache=MemoryCache())


def test_groq_limits_match_the_official_free_plan_table() -> None:
    limits = find_spec("groq", "openai/gpt-oss-120b").limits
    assert (limits.rpm, limits.rpd, limits.tpm, limits.tpd) == (10, 100, 8000, 200_000)


def test_every_catalog_entry_records_where_and_when_it_was_verified() -> None:
    for spec in CATALOG:
        assert spec.source.startswith("http") or spec.provider in {"mock", "ollama"}, spec.model
        assert spec.verified, spec.model


def test_gemini_models_that_ignore_temperature_are_marked() -> None:
    assert not find_spec("gemini", "gemini-3.5-flash-lite").supports_temperature
    assert find_spec("gemini", "gemini-3.1-flash-lite").supports_temperature


def test_unknown_models_get_a_permissive_spec() -> None:
    spec = find_spec("openai_compat", "whatever/model")
    assert spec.supports_temperature
    assert spec.limits.rpd is None


async def test_mock_works_with_no_keys_at_all() -> None:
    llm = registry().client("mock", "stubborn")
    done = await llm.complete(
        CompletionRequest(
            model="stubborn", messages=(Message(role="user", content=BANK[0].question),)
        )
    )
    assert done.mock


@pytest.mark.parametrize(
    ("provider", "variable"),
    [
        ("groq", "GROQ_API_KEY"),
        ("gemini", "GEMINI_API_KEY"),
        ("openai", "OPENAI_API_KEY"),
        ("anthropic", "ANTHROPIC_API_KEY"),
        ("openai_compat", "OPENAI_COMPAT_BASE_URL"),
    ],
)
def test_missing_configuration_names_the_variable(provider: str, variable: str) -> None:
    with pytest.raises(ProviderError, match=variable):
        registry().client(provider, "m")


def test_unknown_provider_is_an_error() -> None:
    with pytest.raises(ProviderError, match="unknown provider"):
        registry().client("telepathy", "m")


def test_clients_are_shared_so_their_rate_limits_are_too() -> None:
    reg = registry(groq_api_key=KEY)
    assert reg.client("groq", "a") is reg.client("groq", "a")
    assert reg.client("groq", "a") is not reg.client("groq", "b")


def test_a_callers_own_key_serves_only_its_registry() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    theirs = ProviderRegistry(settings, BANK, keys={"groq": SecretStr(KEY)})
    assert theirs.client("groq", "a") is theirs.client("groq", "a")
    with pytest.raises(ProviderError, match="GROQ_API_KEY"):
        registry().client("groq", "a")


def test_configured_lists_only_usable_providers() -> None:
    assert registry().configured() == ["mock", "ollama"]
    assert registry(groq_api_key=KEY).configured() == ["mock", "ollama", "groq"]


def test_gemini_limits_can_be_set_from_the_ai_studio_dashboard() -> None:
    llm = registry(gemini_api_key=KEY, gemini_rpm=30, gemini_rpd=1500).client(
        "gemini", "gemini-3.5-flash-lite"
    )
    assert (llm.spec.limits.rpm, llm.spec.limits.rpd) == (30, 1500)


def test_settings_never_print_keys_and_ignore_blank_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert KEY not in repr(Settings(_env_file=None, groq_api_key=KEY))  # type: ignore[arg-type,call-arg]
    monkeypatch.setenv("GROQ_API_KEY", "")
    assert Settings(_env_file=None).groq_api_key is None  # type: ignore[call-arg]


class FakeLog:
    def __init__(self, history: list[tuple[float, int]]) -> None:
        self.history = history
        self.started = 0

    def start(self, provider: str, model: str, tokens: int, experiment_id: int | None) -> int:
        self.started += 1
        return self.started

    def finish(self, attempt_id: int, tokens: int, error: str | None) -> None: ...

    def recent(self, provider: str, model: str) -> list[tuple[float, int]]:
        return self.history


async def test_daily_quota_survives_a_restart() -> None:
    log = FakeLog([(3600.0, 10)] * 100)
    settings = Settings(_env_file=None, groq_api_key=KEY)  # type: ignore[call-arg]
    llm = ProviderRegistry(settings, BANK, attempts=log).client("groq", "openai/gpt-oss-20b")
    request = CompletionRequest(
        model="openai/gpt-oss-20b", messages=(Message(role="user", content="hi"),)
    )
    with pytest.raises(QuotaExhaustedError):
        await llm.complete(request)
    assert log.started == 0
    await llm.aclose()


def test_a_callers_own_key_does_not_use_up_our_daily_quota(engine: Engine) -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    log = DatabaseAttemptLog(engine)
    experiment = ExperimentStore(engine).create(make_spec(), [])
    theirs = ProviderRegistry(settings, BANK, attempts=log, keys={"groq": SecretStr(KEY)})
    own_log = theirs.client("groq", "a")._log
    assert own_log is not None
    own_log.finish(own_log.start("groq", "a", 10, experiment), 10, None)
    assert log.recent("groq", "a") == []
    assert log.count(experiment) == 1  # but it counts toward the experiment's cap


@pytest.mark.parametrize("model", ["gpt-6-luna", "some-future-model"])
def test_openai_is_never_sent_a_temperature_it_might_reject(model: str) -> None:
    params, notes = find_spec("openai", model).resolve(GenerationParams(temperature=0.7))
    assert params.temperature is None
    assert "temperature" in notes[0]


ALWAYS_THINK = {
    "gpt-6.2-sol",
    "gpt-6.3-astra",
    "claude-sonnet-5-6",
    "claude-opus-5-6",
    "claude-fable-5-2",
}
CANNOT_THINK = {"gpt-4o-mini-2024-07-18"}


def test_paid_models_think_as_little_as_they_can_and_have_a_price() -> None:
    specs = {s.model: s for s in CATALOG if s.provider in {"openai", "anthropic"}}
    assert specs.keys() > ALWAYS_THINK | CANNOT_THINK
    for model, spec in specs.items():
        least = None if model in CANNOT_THINK else "low" if model in ALWAYS_THINK else "none"
        assert spec.default_reasoning == least
        assert spec.price is not None


@pytest.mark.parametrize("model", ["claude-opus-5-6", "some-future-claude"])
def test_a_model_that_always_thinks_gets_room_for_it(model: str) -> None:
    params, notes = find_spec("anthropic", model).resolve(GenerationParams(max_tokens=512))
    assert params.max_tokens == 512 + THINKING_ROOM
    assert any("hidden reasoning" in note for note in notes)


def test_without_thinking_the_limit_stays_as_asked() -> None:
    haiku = find_spec("anthropic", "claude-haiku-5-5")
    assert haiku.resolve(GenerationParams(max_tokens=512))[0].max_tokens == 512
    off = GenerationParams(max_tokens=512, reasoning="none")
    assert find_spec("openai", "gpt-6.2-sol").resolve(off)[0].max_tokens == 512


def test_a_model_without_reasoning_is_not_sent_a_setting_for_it() -> None:
    spec = find_spec("openai", "gpt-4o-mini-2024-07-18")
    params, notes = spec.resolve(GenerationParams(max_tokens=512, seed=3))
    assert (params.reasoning, params.max_tokens, params.seed) == (None, 512, 3)
    assert notes == []
    assert spec.price == (0.15, 0.60)
    assert (spec.limits.rpm, spec.limits.tpm, spec.limits.rpd) == (5_000, 2_000_000, None)


def test_anthropic_is_never_sent_what_its_api_does_not_have() -> None:
    asked = GenerationParams(temperature=0.7, seed=3)
    params, notes = find_spec("anthropic", "claude-haiku-5-5").resolve(asked)
    assert (params.temperature, params.seed) == (None, None)
    assert [note.split()[0] for note in notes] == ["temperature", "seed"]


@pytest.mark.parametrize(
    ("lines", "found"),
    [
        (f"API_KEY={KEY}", KEY),
        (f"OPENAI_API_KEY=\nAPI_KEY={KEY}", KEY),  # as in a copied .env.example
        (f"API_KEY=another-key\nOPENAI_API_KEY={KEY}", KEY),
    ],
)
def test_a_plain_api_key_is_openais_and_nobody_elses(
    tmp_path: Path, lines: str, found: str
) -> None:
    file = tmp_path / "made-up.env"
    file.write_text(lines, encoding="utf-8")
    settings = Settings(_env_file=file)  # type: ignore[call-arg]
    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == found
    assert found not in repr(settings)
    assert ProviderRegistry(settings, BANK).configured() == ["mock", "ollama", "openai"]


def test_the_fixed_gpt_5_5_has_the_documented_price_and_limits() -> None:
    spec = find_spec("openai", "gpt-5.5-2026-04-23")
    assert spec.price == (5.0, 30.0)
    assert (spec.limits.rpm, spec.limits.tpm, spec.limits.rpd) == (5_000, 1_000_000, None)
