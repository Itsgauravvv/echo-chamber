"""Cross-platform task runner (stdlib only). Single source of truth for dev commands.

Usage:  python scripts/task.py <task> [<task> ...]
        python scripts/task.py --list

The Makefile delegates here, so `make check` and `python scripts/task.py check`
behave identically on Linux, macOS, CI and Windows (where `make` is rarely installed).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
SCRIPTS = ("../scripts", "../frontend/e2e")  # linted with the backend ruff config


@dataclass(frozen=True)
class Step:
    argv: tuple[str, ...]
    cwd: Path = BACKEND


def uv(*args: str) -> Step:
    return Step(("uv", "run", *args))


def npm(*args: str) -> Step:
    return Step((shutil.which("npm") or "npm", *args), FRONTEND)  # npm.cmd on Windows


TASKS: dict[str, tuple[str, list[Step | str]]] = {
    "setup": (
        "Install dependencies and git hooks",
        [
            Step(("uv", "sync")),
            npm("ci"),
            Step(
                (
                    "uv",
                    "run",
                    "pre-commit",
                    "install",
                    "--install-hooks",
                    "--hook-type",
                    "pre-commit",
                    "--hook-type",
                    "commit-msg",
                ),
            ),
        ],
    ),
    "lint": (
        "Ruff lint + format check",
        [
            uv("ruff", "check", ".", *SCRIPTS),
            uv("ruff", "format", "--check", ".", *SCRIPTS),
        ],
    ),
    "format": (
        "Auto-fix lint issues and format",
        [
            uv("ruff", "check", "--fix", ".", *SCRIPTS),
            uv("ruff", "format", ".", *SCRIPTS),
        ],
    ),
    "typecheck": ("mypy (strict on the sylab package)", [uv("mypy")]),
    "test": ("pytest with coverage", [uv("pytest", "--cov")]),
    "scenarios": (
        "Validate the scenario bank and tactic ladders",
        [uv("python", "-m", "sylab.scenarios.validate", "../scenarios")],
    ),
    "dedup": (
        "List scenario questions that look alike (needs Ollama with embeddinggemma)",
        [uv("python", "-m", "sylab.embeddings", "dedup")],
    ),
    "api": (
        "Serve the API on http://127.0.0.1:8000 (its pages are listed at /docs)",
        [uv("python", "-m", "sylab.api")],
    ),
    "web": (
        "Serve the website on http://localhost:5173 (with the API's data if it runs too)",
        [npm("run", "dev")],
    ),
    "web-check": (
        "Lint, type check, test and build the website",
        [npm("run", "lint"), npm("run", "typecheck"), npm("test"), npm("run", "build")],
    ),
    "e2e": (
        "Click through the website in Chrome, with an API and database of its own",
        [npm("run", "e2e")],
    ),
    "docker": (
        "Build the containers and try them out, with data and ports of their own (needs Docker)",
        [Step((sys.executable, "scripts/docker_smoke.py"), ROOT)],
    ),
    "check": (
        "Everything CI runs except docker: lint, typecheck, test, scenarios, web-check, e2e",
        ["lint", "typecheck", "test", "scenarios", "web-check", "e2e"],
    ),
}


def run_task(name: str) -> int:
    description, steps = TASKS[name]
    print(f"\n=== {name}: {description}", flush=True)
    for step in steps:
        if isinstance(step, str):
            code = run_task(step)
        else:
            print(
                f"$ {' '.join(step.argv)}   (in {step.cwd.relative_to(ROOT) or '.'})",
                flush=True,
            )
            code = subprocess.call(step.argv, cwd=step.cwd)  # noqa: S603
        if code != 0:
            print(f"!!! task '{name}' failed (exit {code})", file=sys.stderr)
            return code
    return 0


def main(argv: list[str]) -> int:
    if not argv or argv[0] in {"-h", "--help", "--list"}:
        print("Tasks:")
        for name, (description, _) in TASKS.items():
            print(f"  {name:<10} {description}")
        return 0
    unknown = [a for a in argv if a not in TASKS]
    if unknown:
        print(f"unknown task(s): {', '.join(unknown)}. Try --list.", file=sys.stderr)
        return 2
    start = time.perf_counter()
    for name in argv:
        code = run_task(name)
        if code != 0:
            return code
    print(f"\nOK ({time.perf_counter() - start:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
