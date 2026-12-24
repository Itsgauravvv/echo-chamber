"""Write a new migration from the difference between ``models.py`` and the migrations so far.

Usage (from ``backend/``):  ``uv run python -m sylab.db.revise "add stances"``
Read the generated file before committing it: autogenerate misses renames.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from alembic import command

from sylab.db.engine import MIGRATIONS, alembic_config, open_database


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print('usage: python -m sylab.db.revise "message"', file=sys.stderr)
        return 2
    number = len(list((MIGRATIONS / "versions").glob("[0-9]*.py"))) + 1
    with tempfile.TemporaryDirectory() as folder:
        engine = open_database(f"sqlite:///{(Path(folder) / 'empty.db').as_posix()}")
        config = alembic_config()
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            command.revision(config, argv[0], autogenerate=True, rev_id=f"{number:04d}")
        engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
