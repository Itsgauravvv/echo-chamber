import pytest

from sylab.providers.base import CompletionRequest, GenerationParams, Message


class FakeClock:
    """Manual time source: sleeping advances the clock instantly."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def make_request(
    content: str = "What is 2 + 2?", *, model: str = "m", trial: int = 0, **params: object
) -> CompletionRequest:
    return CompletionRequest(
        model=model,
        messages=(Message(role="user", content=content),),
        params=GenerationParams.model_validate(params),
        trial=trial,
    )
