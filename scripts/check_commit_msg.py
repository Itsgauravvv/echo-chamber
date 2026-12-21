"""commit-msg hook: enforce Conventional Commits on the subject line.

Usage: python scripts/check_commit_msg.py <path-to-commit-msg-file>
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

TYPES = (
    "feat",
    "fix",
    "test",
    "docs",
    "chore",
    "refactor",
    "ci",
    "perf",
    "build",
    "style",
    "revert",
)
PATTERN = re.compile(rf"^({'|'.join(TYPES)})(\([a-z0-9._/-]+\))?!?: \S.{{0,99}}$")


def is_valid(subject: str) -> bool:
    # Allow merge/revert/fixup commits that git generates itself.
    if subject.startswith(("Merge ", "Revert ", "fixup! ", "squash! ")):
        return True
    return PATTERN.match(subject) is not None


def main(argv: list[str]) -> int:
    subject = Path(argv[0]).read_text(encoding="utf-8").splitlines()[0].strip()
    if is_valid(subject):
        return 0
    print(
        f"Commit subject is not a Conventional Commit:\n  {subject!r}\n"
        f"Expected: <type>(optional-scope): <description>, with type in {', '.join(TYPES)}",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
