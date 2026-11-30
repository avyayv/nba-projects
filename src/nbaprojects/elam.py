"""Win probability under the Elam ending, solved exactly.

The Elam ending turns off the clock and sets a target score: the first team to reach it
wins. With no clock, a game is a sequence of alternating possessions, so the chance that
either side wins from any score depends only on the two scores and who has the ball.

The 2020 version estimated this with 100,000 Monte Carlo games per question. That is
unnecessary: the state space is small (target^2 * 2 states) and the win probability
satisfies a linear system we can solve directly.

Let ``p[k]`` be the chance a possession scores ``k`` points (k = 0..4). Write
``A(x, y)`` for the chance the team *with* the ball wins when it has ``x`` and the
other team has ``y``. After this possession the other team has the ball, so

    A(x, y) = sum_k p[k] * (1 if x + k >= T else 1 - A(y, x + k))

The k = 0 term refers back to ``A(y, x)``, so states ``(x, y)`` and ``(y, x)`` are
solved together as a 2x2 system; everything else refers to higher scores, which are
already known if we work downward from the target.

    uv run python -m nbaprojects.elam 4 8          # team with the ball has 4, other has 8
    uv run python -m nbaprojects.elam 4 8 --target 24
"""

from __future__ import annotations

import argparse
from functools import lru_cache

import numpy as np

# Points per possession in overtime, 2011-12 to 2018-19 (from the 2020 post):
# 0, 1, 2, 3 and 4 points.
OT_POSSESSION = (0.505, 0.031, 0.325, 0.137, 0.002)


def shot_mix(three_rate: float, base=OT_POSSESSION) -> tuple[float, ...]:
    """Possession outcomes for a team taking ``three_rate`` of its shots from three.

    Keeps the 2020 assumptions: a two goes in 50% of the time, a three 35%, and the
    1- and 4-point outcomes (free throws, and-ones) stay at the league rate.
    """
    if not 0 <= three_rate <= 1:
        raise ValueError("three_rate must be between 0 and 1")
    p1, p4 = base[1], base[4]
    p2 = 0.5 * (1 - three_rate) * (1 - p1 - p4)
    p3 = 0.35 * three_rate * (1 - p1 - p4)
    return (1 - p1 - p2 - p3 - p4, p1, p2, p3, p4)


def win_table(target: int, offense=OT_POSSESSION, defense=None) -> np.ndarray:
    """``W[x, y]``: chance the team with the ball wins, holding x against y.

    ``offense`` is the possession distribution of the team with the ball now, and
    ``defense`` that of the other team (default: the same). With two different teams
    the table is for the ``offense`` team having the ball.
    """
    pa = np.asarray(offense, float)
    pb = np.asarray(offense if defense is None else defense, float)
    for p in (pa, pb):
        if p.shape != (5,) or not np.isclose(p.sum(), 1) or (p < 0).any():
            raise ValueError("a possession distribution is five probabilities for 0-4 points")
    if pa[0] == 1 and pb[0] == 1:
        raise ValueError("nobody can ever score")

    # A[x, y]: team A has the ball, A has x, B has y -> P(A wins)
    # B[x, y]: team B has the ball, A has x, B has y -> P(A wins)
    A = np.zeros((target, target))
    B = np.zeros((target, target))

    def a_after(x, y, k):  # A scored k: B gets the ball
        return 1.0 if x + k >= target else B[x + k, y]

    def b_after(x, y, k):  # B scored k: A gets the ball
        return 0.0 if y + k >= target else A[x, y + k]

    # Work down from the highest total so every k >= 1 successor is already solved.
    for total in range(2 * target - 2, -1, -1):
        for x in range(max(0, total - target + 1), min(target - 1, total) + 1):
            y = total - x
            ra = sum(pa[k] * a_after(x, y, k) for k in range(1, 5))
            rb = sum(pb[k] * b_after(x, y, k) for k in range(1, 5))
            # A = pa0 * B + ra ;  B = pb0 * A + rb
            denom = 1 - pa[0] * pb[0]
            A[x, y] = (pa[0] * rb + ra) / denom
            B[x, y] = pb[0] * A[x, y] + rb
    return A


@lru_cache(maxsize=64)
def _table(target: int) -> np.ndarray:
    return win_table(target)


def win_probability(with_ball: int, without_ball: int, target: int = 11) -> float:
    """Chance the team with the ball wins, for two league-average overtime teams."""
    if with_ball >= target or without_ball >= target:
        raise ValueError("game is already over")
    return float(_table(target)[with_ball, without_ball])


def simulate(with_ball: int, without_ball: int, target: int = 11, n: int = 100_000, seed: int = 0) -> float:
    """The 2020 Monte Carlo estimate, kept to check the exact answer against."""
    rng = np.random.default_rng(seed)
    wins = 0
    for _ in range(n):
        scores, team = [with_ball, without_ball], 0
        while max(scores) < target:
            scores[team] += rng.choice(5, p=OT_POSSESSION)
            team = 1 - team
        wins += scores[0] >= target
    return wins / n


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Elam ending win probability")
    ap.add_argument("with_ball", type=int, help="score of the team with the ball")
    ap.add_argument("without_ball", type=int, help="score of the other team")
    ap.add_argument("--target", type=int, default=11, help="target score (default 11)")
    a = ap.parse_args(argv)
    p = win_probability(a.with_ball, a.without_ball, a.target)
    print(f"Team with the ball:    {p:.1%}")
    print(f"Team without the ball: {1 - p:.1%}")


if __name__ == "__main__":
    main()
