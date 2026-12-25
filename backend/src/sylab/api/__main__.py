"""Serve the API. From ``backend/``: uv run python -m sylab.api [--host 127.0.0.1] [--port 8000]"""

from __future__ import annotations

import argparse

import uvicorn

from sylab.api.app import create_app
from sylab.api.log import set_up
from sylab.settings import Settings


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m sylab.api")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    settings = Settings()
    set_up(settings.log_level)
    uvicorn.run(
        create_app(settings),
        host=args.host,
        port=args.port,
        log_config=None,  # ours, which removes keys
        access_log=False,  # it would log query strings
        timeout_graceful_shutdown=2,  # open progress streams would hold it up
    )


if __name__ == "__main__":
    main()
