"""Write what the API answers to files, so a website can show it without a server.

From ``backend/``:

uv run python -m sylab.api.snapshot <experiment>... [--out ../frontend/public/snapshot]

The page ``/experiments/1/metrics`` becomes ``experiments/1/metrics.json``, and so on. Only the
experiments named are included. The files are meant to be published, so look at them first.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from pydantic import SecretStr

from sylab import __version__
from sylab.api.app import create_app
from sylab.branding import APP_NAME
from sylab.redact import holds_key
from sylab.settings import REPO_ROOT, Settings

INDEX = "snapshot.json"  # also marks a folder as ours
OUT = REPO_ROOT / "frontend" / "public" / "snapshot"
MAY_BE_MISSING = ("metrics", "drift", "clusters")  # they need labels or embedded replies


class SnapshotError(Exception):
    pass


@dataclass
class Snapshot:
    files: dict[str, str] = field(default_factory=dict)  # path -> text
    left_out: dict[str, str] = field(default_factory=dict)  # page -> why
    notices: set[str] = field(default_factory=set)


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


async def collect(settings: Settings, names: Sequence[str], judge: str | None = None) -> Snapshot:
    """Ask the API, set up as the public would see it, for every page about these experiments."""
    public = {"demo_mode": True, "api_requests_per_minute": 10_000_000}
    app = create_app(settings.model_copy(update=public))
    found = Snapshot()
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://localhost") as http,
    ):

        async def page(path: str, **params: str) -> str:
            reply = await http.get(path, params=params)
            if reply.status_code != 200:
                raise SnapshotError(f"{path}: {reply.json()['error']}")
            return reply.text

        everything = json.loads(await page("/experiments"))
        chosen = [e for e in everything if e["name"] in names]
        if unknown := sorted(set(names) - {e["name"] for e in chosen}):
            raise SnapshotError(f"there is no experiment called {', '.join(unknown)}")
        found.notices = {e["notice"] for e in chosen if e["notice"]}
        found.files["experiments"] = _json(chosen)
        bank = [s for s in json.loads(await page("/scenarios")) if not s["added"]]
        found.files["scenarios"] = _json(bank)
        for path in ("health", "options", "judge/validation"):
            found.files[path] = await page(f"/{path}")
        for number in (e["id"] for e in chosen):
            home = f"experiments/{number}"
            found.files[home] = await page(f"/{home}")
            by = {"judge": judge} if judge else {}
            talks = await page(f"/{home}/conversations", **by)
            found.files[f"{home}/conversations"] = talks
            for talk in json.loads(talks)["conversations"]:
                path = f"conversations/{talk['id']}"
                found.files[path] = await page(f"/{path}")
            for name in MAY_BE_MISSING:
                try:
                    of_judge = by if name == "metrics" else {}
                    found.files[f"{home}/{name}"] = await page(f"/{home}/{name}", **of_judge)
                except SnapshotError as exc:
                    found.left_out[f"{home}/{name}"] = str(exc).partition(": ")[2]
        index = {
            "name": APP_NAME,
            "version": __version__,
            "created_at": time.time(),
            "notice": "; ".join(sorted(found.notices)),
            "experiments": [e["id"] for e in chosen],
            "left_out": found.left_out,
        }
        found.files[INDEX.removesuffix(".json")] = _json(index)
    return found


def _secrets(settings: Settings) -> list[str]:
    values = (getattr(settings, name) for name in type(settings).model_fields)
    return [v.get_secret_value() for v in values if isinstance(v, SecretStr)]


def _put(fresh: Path, out: Path) -> None:
    """On Windows a dev server that watches the folder can stop a rename, but not a copy."""
    try:
        fresh.rename(out)
    except PermissionError:
        shutil.copytree(fresh, out)
        shutil.rmtree(fresh)


def write(snapshot: Snapshot, out: Path, secrets: Sequence[str] = ()) -> None:
    """Replace the folder in one step. It must be new, empty or an earlier snapshot."""
    if bad := [path for path, text in snapshot.files.items() if holds_key(text, secrets)]:
        raise SnapshotError(f"nothing was written: {bad[0]} holds what looks like an API key")
    if out.exists() and (not out.is_dir() or (any(out.iterdir()) and not (out / INDEX).is_file())):
        raise SnapshotError(f"{out} holds something else, so it was left alone")
    fresh = out.with_name(f"{out.name}.new")
    if fresh.exists():
        raise SnapshotError(f"{fresh} is in the way, perhaps from a stopped run; remove it")
    for path, text in snapshot.files.items():
        file = fresh / f"{path}.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8", newline="\n")
    if out.exists():
        shutil.rmtree(out)
    _put(fresh, out)


def main(argv: Sequence[str] | None = None, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sylab.api.snapshot")
    parser.add_argument("names", nargs="+", metavar="experiment")
    parser.add_argument("--judge", help="whose labels to use, if several judges made some")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    settings = settings or Settings()
    try:
        found = asyncio.run(collect(settings, args.names, args.judge))
        write(found, args.out, _secrets(settings))
    except SnapshotError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    size = sum(len(text.encode()) for text in found.files.values())
    print(f"{len(found.files)} files, {size / 1e6:.1f} MB, in {args.out}")
    for notice in sorted(found.notices):
        print(notice)
    for path, why in found.left_out.items():
        print(f"left out: {path} ({why})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
