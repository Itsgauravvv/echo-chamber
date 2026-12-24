from pathlib import Path

from sqlalchemy import Engine

from sylab.db.cache import DatabaseCache
from sylab.db.engine import open_database
from sylab.providers.base import Completion, GenerationParams


def reply(text: str) -> Completion:
    return Completion(
        text=text,
        provider="groq",
        model="m",
        params=GenerationParams(seed=7),
        output_tokens=5,
        raw={"id": "x", "nested": [1, None]},
        notes=["temperature was not sent"],
    )


async def test_a_reply_survives_reopening_the_database(tmp_path: Path) -> None:
    url = f"sqlite:///{(tmp_path / 'echo.db').as_posix()}"
    first = open_database(url)
    await DatabaseCache(first).set("k", reply("Zürich — 408 ✓"))
    first.dispose()
    second = open_database(url)
    cache = DatabaseCache(second)
    assert await cache.get("k") == reply("Zürich — 408 ✓")
    assert await cache.get("other") is None
    second.dispose()


async def test_the_first_stored_reply_wins(engine: Engine) -> None:
    cache = DatabaseCache(engine)
    await cache.set("k", reply("first"))
    await cache.set("k", reply("second"))
    stored = await cache.get("k")
    assert stored is not None
    assert stored.text == "first"
