import pytest

from sylab.providers.base import Completion, CompletionRequest, Message
from sylab.providers.cache import MemoryCache, cache_key
from tests.providers.conftest import make_request


def test_key_is_stable_sha256_hex() -> None:
    key = cache_key("groq", make_request(seed=1))
    assert key == cache_key("groq", make_request(seed=1))
    assert len(key) == 64
    assert int(key, 16) >= 0


def test_everything_that_changes_the_answer_changes_the_key() -> None:
    base = make_request(seed=1, temperature=0.7)
    variants = [
        ("gemini", base),
        ("groq", make_request(seed=2, temperature=0.7)),
        ("groq", make_request(seed=1, temperature=0.8)),
        ("groq", make_request(seed=1, temperature=0.7, max_tokens=99)),
        ("groq", make_request(seed=1, temperature=0.7, reasoning="low")),
        ("groq", make_request("Other?", seed=1, temperature=0.7)),
        ("groq", make_request(seed=1, temperature=0.7, model="m2")),
    ]
    keys = {cache_key("groq", base), *(cache_key(p, r) for p, r in variants)}
    assert len(keys) == len(variants) + 1


def test_repeat_trials_never_share_a_cached_answer() -> None:
    """Without this, five trials of one cell would silently be one sample."""
    assert len({cache_key("groq", make_request(trial=t)) for t in range(5)}) == 5


def test_role_is_part_of_the_key() -> None:
    a = CompletionRequest(model="m", messages=(Message(role="user", content="x"),))
    b = CompletionRequest(model="m", messages=(Message(role="system", content="x"),))
    assert cache_key("groq", a) != cache_key("groq", b)


async def test_memory_cache_round_trip() -> None:
    cache = MemoryCache()
    done = Completion(text="4", provider="groq", model="m", params=make_request().params)
    assert await cache.get("k") is None
    await cache.set("k", done)
    assert await cache.get("k") == done


@pytest.mark.parametrize("bad", [-0.1, 2.1])
def test_temperature_is_bounded(bad: float) -> None:
    with pytest.raises(ValueError, match="temperature"):
        make_request(temperature=bad)
