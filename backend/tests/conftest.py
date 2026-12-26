import pytest

from sylab.settings import Settings


@pytest.fixture(autouse=True)
def no_real_env_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """The developer's own .env holds real keys, so no test may load it, not even by default."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)
