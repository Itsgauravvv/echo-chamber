"""Serve the API. From ``backend/``: uv run python -m sylab.api [--host 127.0.0.1] [--port 8000]"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

import uvicorn

from sylab.api.app import create_app
from sylab.api.guard import LOCAL
from sylab.api.log import set_up
from sylab.settings import Settings


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m sylab.api")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--published-on-localhost",
        action="store_true",
        help="for a container whose port is open to this computer only, as in compose.yaml",
    )
    args = parser.parse_args(argv)
    settings = Settings()
    if args.host not in LOCAL and not (settings.demo_mode or args.published_on_localhost):
        # Anyone on the network could claim to be calling localhost.
        parser.error("only a read-only server may be reached from elsewhere; set DEMO_MODE=true")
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
