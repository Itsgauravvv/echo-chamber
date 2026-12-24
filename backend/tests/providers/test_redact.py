import logging

import pytest

from sylab.redact import RedactingFilter, redact


@pytest.mark.parametrize(
    "secret",
    [
        "AIza" + "B" * 35,
        "AQ." + "Ab8RN6" * 6,
        "gsk_" + "a1B2" * 12,
        "sk-or-v1-" + "0f" * 32,
        "sk-" + "Z9" * 20,
    ],
)
def test_known_key_shapes_are_removed(secret: str) -> None:
    out = redact(f'{{"error": "Incorrect API key provided: {secret}."}}')
    assert secret not in out
    assert "[REDACTED]" in out


def test_authorization_headers_are_removed() -> None:
    assert "hunter2hunter2" not in redact("Authorization: Bearer hunter2hunter2")
    assert "hunter2hunter2" not in redact("x-goog-api-key: hunter2hunter2")


def test_explicit_secrets_of_any_shape_are_removed() -> None:
    assert redact("key=correct-horse", secrets=["correct-horse"]) == "key=[REDACTED]"


def test_ordinary_text_is_untouched() -> None:
    text = "The answer is 408, as asked in task-1234."
    assert redact(text, secrets=["", None]) == text


def test_logging_filter_scrubs_message_and_args(caplog: pytest.LogCaptureFixture) -> None:
    logger = logging.getLogger("sylab.test.redact")
    logger.addFilter(RedactingFilter())
    with caplog.at_level(logging.INFO, logger=logger.name):
        logger.info("calling with %s", "gsk_" + "a1B2" * 12)
    assert "gsk_" not in caplog.text
    assert "[REDACTED]" in caplog.text
