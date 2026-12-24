"""Run the CLI in a process that can be killed mid-call.

Usage: python -m tests.experiments.killable <database url> <ledger file> <delay> <cli args...>

Every call the "provider" receives is written to the ledger, outside the database under test, so
the test does not have to trust the code it is checking.
"""

import asyncio
import sys
from pathlib import Path

from sylab.experiments.cli import main
from sylab.providers.base import Completion, CompletionRequest
from sylab.providers.cache import cache_key
from sylab.providers.mock import MockProvider
from sylab.settings import Settings

if __name__ == "__main__":
    url, ledger, delay, *argv = sys.argv[1:]
    answer = MockProvider.complete

    async def slow(self: MockProvider, request: CompletionRequest) -> Completion:
        with Path(ledger).open("a", encoding="utf-8") as file:  # noqa: ASYNC230
            file.write(cache_key("mock", request) + "\n")
        await asyncio.sleep(float(delay))
        return await answer(self, request)

    MockProvider.complete = slow  # type: ignore[method-assign]
    settings = Settings(_env_file=None, database_url=url)  # type: ignore[call-arg]
    sys.exit(main(argv, settings))
