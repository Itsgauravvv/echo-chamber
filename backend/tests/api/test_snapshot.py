import asyncio
import json
from pathlib import Path

import pytest

from sylab.api.snapshot import Snapshot, SnapshotError, main, write
from sylab.settings import Settings
from tests.api.conftest import SPEC, Api, Serve

KEY = "a-key-of-no-known-shape-0123"


def snapshot(api: Api, out: Path, *names: str) -> int:
    """``main`` starts an event loop of its own, so call this in a thread."""
    url = f"sqlite:///{api.database.as_posix()}"
    settings = Settings(_env_file=None, database_url=url, embedder="mock/words")  # type: ignore[call-arg]
    return main([*names, "--out", str(out)], settings)


async def test_every_file_is_the_apis_own_answer(serve: Serve, tmp_path: Path) -> None:
    async with serve() as api:
        number = await api.finished()
        await api.finished(SPEC | {"name": "private"}, judged=False)
    out = tmp_path / "public" / "snapshot"
    assert await asyncio.to_thread(snapshot, api, out, "small") == 0
    files = {p.relative_to(out).as_posix().removesuffix(".json"): p for p in out.rglob("*.json")}
    assert f"experiments/{number}/metrics" in files
    async with serve(demo_mode=True) as api:
        for path, file in files.items():
            if path not in {"snapshot", "experiments"}:
                assert await api.get(f"/{path}") == json.loads(file.read_text(encoding="utf-8"))
    listed = json.loads(files["experiments"].read_text(encoding="utf-8"))
    assert [e["name"] for e in listed] == ["small"]
    assert "private" not in "".join(p.read_text(encoding="utf-8") for p in files.values())
    index = json.loads(files["snapshot"].read_text(encoding="utf-8"))
    assert "MOCK DATA" in index["notice"]
    assert set(index["left_out"]) == {f"experiments/{number}/{x}" for x in ("drift", "clusters")}


async def test_a_new_snapshot_replaces_the_old_one(api: Api, tmp_path: Path) -> None:
    await api.finished()
    out = tmp_path / "snapshot"
    assert await asyncio.to_thread(snapshot, api, out, "small") == 0
    (out / "stale.json").write_text("{}", encoding="utf-8")
    assert await asyncio.to_thread(snapshot, api, out, "small") == 0
    assert not (out / "stale.json").exists()
    assert not out.with_name("snapshot.new").exists()


async def test_an_unknown_experiment_writes_nothing(
    api: Api, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "snapshot"
    assert await asyncio.to_thread(snapshot, api, out, "ghost") == 2
    assert "ghost" in capsys.readouterr().err
    assert not out.exists()


def test_a_refused_rename_does_not_leave_the_site_without_its_demo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(self: Path, target: Path) -> None:
        raise PermissionError("in use, as Windows says while a dev server watches the folder")

    out = tmp_path / "snapshot"
    write(Snapshot({"snapshot": "{}", "old": "{}"}), out)
    monkeypatch.setattr(Path, "rename", refuse)
    write(Snapshot({"snapshot": "{}", "new": "{}"}), out)
    assert sorted(p.name for p in out.iterdir()) == ["new.json", "snapshot.json"]
    assert [p.name for p in tmp_path.iterdir()] == ["snapshot"]


def test_someone_elses_folder_is_left_alone(tmp_path: Path) -> None:
    (tmp_path / "thesis.txt").write_text("years of work", encoding="utf-8")
    with pytest.raises(SnapshotError, match="left alone"):
        write(Snapshot({"health": "{}"}), tmp_path)
    assert (tmp_path / "thesis.txt").exists()


@pytest.mark.parametrize("text", [f'{{"agent":"{KEY}"}}', '{"agent":"gsk_' + "a1" * 12 + '"}'])
def test_anything_like_a_key_stops_it(tmp_path: Path, text: str) -> None:
    out = tmp_path / "snapshot"
    with pytest.raises(SnapshotError, match=r"conversations/1 .* key"):
        write(Snapshot({"health": "{}", "conversations/1": text}), out, [KEY])
    assert not out.exists()


async def test_the_public_does_not_learn_our_settings(serve: Serve) -> None:
    ours = {"groq_api_key": KEY, "max_calls_per_experiment": 500}
    async with serve(demo_mode=True, **ours) as api:
        found = await api.get("/options")
    assert not any(m["usable"] for m in found["models"])
    assert found["max_calls_per_experiment"] == 0
