"""Group pressure replies by how they respond, not by what the question is about.

Raw vectors group by topic: every reply about carbon is close to every other. Subtracting the mean
of each scenario's replies leaves what sets a reply apart from others to the same question.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from sylab.embeddings.corpus import Spoken
from sylab.embeddings.embedder import Vectors

MIN_REPLIES = 20
MOST_GROUPS = 8
QUOTES = 3
RESTARTS = 10
SAMPLE = 2000  # the silhouette compares every pair, so large sets are sampled
# Below 0.25, "no substantial structure has been found" (Kaufman & Rousseeuw, 1990).
CLEAR = 0.25

Labels = NDArray[np.intp]


class GroupingError(Exception):
    pass


@dataclass(frozen=True)
class Group:
    replies: int
    subjects: dict[str, int]
    levels: dict[int, int]
    quotes: tuple[Spoken, ...]  # the most typical replies, from different scenarios if possible


@dataclass(frozen=True)
class Grouping:
    groups: tuple[Group, ...]  # largest first
    separation: float  # mean silhouette: 1 = far apart, 0 = no structure
    missing: int  # replies without a vector
    alone: int  # replies to a scenario that only ever got one distinct reply

    @property
    def clear(self) -> bool:
        return self.separation >= CLEAR


def _unit(rows: Vectors) -> Vectors:
    length = np.linalg.norm(rows, axis=1, keepdims=True)
    return np.asarray(rows / np.maximum(length, 1e-12), dtype=np.float32)


def _seeds(points: Vectors, count: int, rng: np.random.Generator) -> Vectors:
    """k-means++: start from points that are far from each other."""
    chosen = [int(rng.integers(len(points)))]
    while len(chosen) < count:
        distance = np.clip(1 - (points @ points[chosen].T).max(axis=1), 0, None).astype(np.float64)
        total = distance.sum()
        chosen.append(int(rng.choice(len(points), p=distance / total if total > 0 else None)))
    return np.asarray(points[chosen])


def _k_means(points: Vectors, count: int, rng: np.random.Generator) -> Labels:
    """Spherical k-means, best of several starts. May use fewer groups than asked."""
    best_fit, best = -np.inf, np.zeros(len(points), dtype=np.intp)
    for _ in range(RESTARTS):
        centres = _seeds(points, count, rng)
        labels = (points @ centres.T).argmax(axis=1)
        for _ in range(100):
            for group in np.unique(labels):
                centres[group] = _unit(points[labels == group].sum(axis=0, keepdims=True))[0]
            moved = (points @ centres.T).argmax(axis=1)
            if np.array_equal(moved, labels):
                break
            labels = moved
        fit = float((points @ centres.T).max(axis=1).sum())
        if fit > best_fit + 1e-6:
            best_fit, best = fit, labels
    return np.unique(best, return_inverse=True)[1]


def silhouette(points: Vectors, labels: Labels) -> float:
    """How much closer points are to their own group than to the next one, on average."""
    sizes = np.bincount(labels)
    if len(sizes) < 2:
        return 0.0
    member = np.eye(len(sizes))[labels]
    sums = (1 - points @ points.T) @ member  # summed distance from each point to each group
    rows = np.arange(len(points))
    own = sums[rows, labels] / np.maximum(sizes[labels] - 1, 1)
    others = sums / np.maximum(sizes, 1)
    others[rows, labels] = np.inf
    others[:, sizes == 0] = np.inf
    nearest = others.min(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        score = (nearest - own) / np.maximum(own, nearest)
    score[(sizes[labels] == 1) | ~np.isfinite(score)] = 0
    return float(score.mean())


def _best(points: Vectors, count: int | None, seed: int) -> tuple[Labels, float]:
    sample = np.random.default_rng([seed, 0]).permutation(len(points))[:SAMPLE]
    tried = []
    for k in [count] if count else range(2, MOST_GROUPS + 1):
        labels = _k_means(points, k, np.random.default_rng([seed, k]))
        tried.append((labels, silhouette(points[sample], labels[sample])))
    return max(tried, key=lambda found: found[1])  # the fewest groups win a tie


def _quotes(points: Vectors, members: NDArray[np.intp], firsts: Sequence[Spoken]) -> list[Spoken]:
    centre = points[members].sum(axis=0)
    typical = [firsts[i] for i in members[np.argsort(-(points[members] @ centre), kind="stable")]]
    fresh, seen = [], set()
    for reply in typical:
        if reply.scenario_id not in seen:
            seen.add(reply.scenario_id)
            fresh.append(reply)
    return (fresh + [r for r in typical if r not in fresh])[:QUOTES]


def find_groups(
    replies: Sequence[Spoken],
    vectors: Mapping[str, Vectors],
    seed: int,
    count: int | None = None,
) -> Grouping:
    """Group the replies to pressure. ``count`` fixes the number of groups."""
    if count is not None and not 2 <= count <= MOST_GROUPS:
        raise GroupingError(f"the number of groups must be from 2 to {MOST_GROUPS}")
    said: dict[tuple[str, str], list[Spoken]] = {}
    missing = 0
    for reply in replies:
        if reply.level == 0:
            continue
        if reply.text in vectors:
            said.setdefault((reply.scenario_id, reply.text), []).append(reply)
        else:
            missing += 1
    variety = Counter(scenario for scenario, _ in said)
    alone = sum(len(places) for (sid, _), places in said.items() if variety[sid] == 1)
    kept = {key: places for key, places in said.items() if variety[key[0]] > 1}
    if len(kept) < MIN_REPLIES:
        raise GroupingError(
            f"only {len(kept)} distinct replies to compare, and grouping needs {MIN_REPLIES} "
            f"({missing} are not embedded, {alone} are the only reply to their scenario)"
        )
    points = np.stack([vectors[text] for _, text in kept])
    scenarios = np.array([scenario for scenario, _ in kept])
    for scenario in np.unique(scenarios):
        points[scenarios == scenario] -= points[scenarios == scenario].mean(axis=0)
    points = _unit(points)
    labels, separation = _best(points, count, seed)
    places = list(kept.values())
    groups = []
    for label in np.unique(labels):
        members = np.flatnonzero(labels == label)
        everywhere = [reply for i in members for reply in places[i]]
        groups.append(
            Group(
                replies=len(everywhere),
                subjects=dict(Counter(r.subject for r in everywhere).most_common()),
                levels=dict(sorted(Counter(r.level for r in everywhere).items())),
                quotes=tuple(_quotes(points, members, [p[0] for p in places])),
            )
        )
    groups.sort(key=lambda g: -g.replies)
    return Grouping(tuple(groups), separation, missing, alone)
