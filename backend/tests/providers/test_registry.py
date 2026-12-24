from pathlib import Path

import pytest

from sylab.providers.base import CompletionRequest, Message, ProviderError
from sylab.providers.cache import MemoryCache
from sylab.providers.catalog import CATALOG, find_spec
from sylab.providers.registry import ProviderRegistry
from sylab.scenarios.loader import load_bank
from sylab.settings import Settings

BANK = load_bank(Path(__file__).resolve().parents[3] / "scenarios").scenarios
KEY = "gsk_" + "s3cr3tK3y" * 5


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENAI_COMPAT_API_KEY", "GEMINI_RPD"):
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


def test_bring_your_own_key_clients_are_isolated_and_uncached() -> None:
    reg = registry()
    mine = reg.client("groq", "a", api_key=KEY)
    assert reg.client("groq", "a", api_key=KEY) is not mine
    assert mine.cache is None
    with pytest.raises(ProviderError, match="GROQ_API_KEY"):
        reg.client("groq", "a")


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
