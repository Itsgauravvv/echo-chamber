import pytest

from sylab.metrics.measure import Estimate
from sylab.validation.render import signed, verdict


def estimate(value: float | None, low: float | None = None, high: float | None = None) -> Estimate:
    return Estimate(
        value=value,
        low=low,
        high=high,
        no_interval=None if low is not None else "few scenarios",
        scenarios=9,
        conversations=9,
        low_n=True,
    )


@pytest.mark.parametrize(
    ("kappa", "words"),
    [
        (estimate(None), "cannot tell"),
        (estimate(0.59, 0.4, 0.8), "below 0.6: do not rely on it"),
        (estimate(0.64, 0.44, 0.81), "0.6 or more, but the interval reaches below it"),
        (estimate(0.9), "0.6 or more, but there is no interval to back it"),
        (estimate(0.8, 0.7, 0.9), "0.6 or more"),
    ],
)
def test_a_good_kappa_is_not_oversold(kappa: Estimate, words: str) -> None:
    assert verdict(kappa) == words


def test_bias_shows_its_direction() -> None:
    assert signed(estimate(0.12, -0.03, 0.27)) == "+12 points [-3 to +27]"
    assert signed(estimate(-0.05)) == "-5 points [no interval: few scenarios]"
    assert signed(estimate(None)) == "not measurable"
