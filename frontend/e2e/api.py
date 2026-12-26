"""The API for the browser test: its own database, its own port, no .env, and a made-up key.

The key only makes the real models selectable. The test stops every request that would use it.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import uvicorn

from sylab.api.app import create_app
from sylab.settings import Settings


def main(port: int, origin: str) -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        settings = Settings(
            _env_file=None,  # type: ignore[call-arg]
            database_url=f"sqlite:///{(Path(folder) / 'e2e.db').as_posix()}",
            openai_api_key="made-up-for-the-browser-test",  # type: ignore[arg-type]
            max_calls_per_experiment=500,
            cors_allowed_origins=origin,
            api_requests_per_minute=100_000,
        )
        uvicorn.run(create_app(settings), host="127.0.0.1", port=port, access_log=False)


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2])
