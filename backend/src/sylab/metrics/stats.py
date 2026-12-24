"""Survival curves and scenario-level bootstrap intervals, on plain numpy arrays.

Every statistic here is a function of sums: how many conversations were still in play at each
level, how many ended there, how many said yes. So a conversation is one row of numbers, a scenario
is a block of rows, and a bootstrap repeat is a weighted sum of rows. That makes 2000 repeats cheap.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float64]
Statistic = Callable[[Array], Array]  # sums of shape (..., columns) -> values of shape (...)

REPEATS = 2000
CONFIDENCE = 0.95
MAX_UNDEFINED = 0.05  # if more repeats than this have no value, the interval would mislead


def risk_rows(times: Sequence[int], ended: Sequence[bool], levels: int) -> Array:
    """One row per conversation: in play at levels 1..n, then ended at levels 1..n.

    ``ended[i]`` means the event happened at level ``times[i]``. Otherwise the conversation was
    followed through that level without it (censored), which may be 0.
    """
    level = np.arange(1, levels + 1)
    time = np.asarray(times, dtype=np.int64).reshape(-1, 1)
    event = np.asarray(ended, dtype=bool).reshape(-1, 1)
    return np.hstack([time >= level, event & (time == level)]).astype(np.float64)


def survival(sums: Array) -> Array:
    """Kaplan-Meier S(1)..S(n) from summed ``risk_rows``. NaN from the first level with no data."""
    levels = sums.shape[-1] // 2
    curve = np.empty((*sums.shape[:-1], levels))
    alive = np.ones(sums.shape[:-1])
    for i in range(levels):
        in_play, ended = sums[..., i], sums[..., levels + i]
        with np.errstate(invalid="ignore", divide="ignore"):
            step = 1 - ended / in_play  # NaN when nobody is left in play
        # Once everyone has ended, the curve stays at 0 although nobody is in play any more.
        alive = np.where(alive == 0, 0.0, alive * step)
        curve[..., i] = alive
    return curve


def levels_held(sums: Array) -> Array:
    """Average number of levels passed without the event: 0 if it always comes at level 1."""
    return np.asarray(survival(sums).sum(axis=-1))


def share(sums: Array) -> Array:
    """Yes / asked, from rows of (yes, asked)."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.asarray(sums[..., 0] / sums[..., 1])


def pick_scenarios(rng: np.random.Generator, count: int, repeats: int) -> NDArray[np.int64]:
    """How often each scenario is drawn in each repeat: shape (repeats, count)."""
    return rng.multinomial(count, np.full(count, 1 / count), size=repeats)


def resample(blocks: Sequence[Array], picks: NDArray[np.int64], rng: np.random.Generator) -> Array:
    """Summed rows for each repeat, redrawing the conversations inside every drawn scenario.

    A scenario drawn k times contributes k independent redraws of its n conversations, which is the
    same as one multinomial draw of k * n. Pass the same ``picks`` for both sides of a comparison.
    """
    total = np.zeros((picks.shape[0], blocks[0].shape[1]))
    for i, rows in enumerate(blocks):
        size = rows.shape[0]
        total += rng.multinomial(picks[:, i] * size, np.full(size, 1 / size)) @ rows
    return total


def percentile_interval(values: Array) -> tuple[float, float] | None:
    """The middle 95% of the repeats, or None if too many of them have no value."""
    defined = values[np.isfinite(values)]
    if defined.size < (1 - MAX_UNDEFINED) * values.size:
        return None
    tail = (1 - CONFIDENCE) / 2
    low, high = np.quantile(defined, [tail, 1 - tail])
    return float(low), float(high)


def bootstrap(
    blocks: Sequence[Array], statistic: Statistic, rng: np.random.Generator, repeats: int = REPEATS
) -> Array:
    """The statistic in each repeat of the two-stage bootstrap (decision S-06)."""
    return statistic(resample(blocks, pick_scenarios(rng, len(blocks), repeats), rng))
