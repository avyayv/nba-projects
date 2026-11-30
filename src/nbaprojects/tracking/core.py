from __future__ import annotations

import numpy as np
import pandas as pd

from ..paths import extract_7z, fetch

# Hoop centres in tracking coordinates (feet). The 2020 shot-model preprocessing used
# x = 5 and x = 85, which puts every shot at the right-hand hoop ~3.75 ft too close.
HOOPS = ((5.25, 25.0), (88.75, 25.0))

BALL = -1
FPS = 25


def game_seconds_left(period, clock) -> np.ndarray:
    """Seconds left in regulation; overtime counts down below zero (-1 to -300 in OT1)."""
    period = np.asarray(period)
    clock = np.asarray(clock, float)
    return np.where(period <= 4, (4 - period) * 720 + clock, (4 - period) * 300 + clock)


def load_game(game_id: str, keep_csv: bool = True) -> pd.DataFrame:
    """One game's tracking data, downloaded from nba-data and cached under data/cache/.

    Unzipped, a game is ~100 MB; pass ``keep_csv=False`` to delete it after reading
    (the 10 MB archive stays cached).
    """
    archive = fetch(f"trackingzipped/{game_id}.csv.7z")
    csv = extract_7z(archive) / f"{game_id}.csv"
    df = pd.read_csv(csv, dtype={"game_id": str})
    if not keep_csv:
        csv.unlink()
    # Events overlap in the raw feed, so the same moment can appear several times.
    df = df.drop_duplicates(["quarter", "game_clock", "player_id"]).copy()
    df["t"] = game_seconds_left(df["quarter"], df["game_clock"])
    return df.sort_values(["t", "player_id"], ascending=[False, True]).reset_index(drop=True)


def moments(game: pd.DataFrame, start: float, end: float) -> pd.DataFrame:
    """Rows with ``end < t <= start`` (``t`` counts down)."""
    return game[(game["t"] <= start) & (game["t"] > end)]


def _nearest_player_distance(window: pd.DataFrame) -> pd.Series:
    """For each moment in ``window``, the floor distance from the ball to the nearest player."""
    ball = window[window["player_id"] == BALL].set_index("t")[["x_loc", "y_loc"]]
    players = window[window["player_id"] != BALL].merge(ball, left_on="t", right_index=True, suffixes=("", "_ball"))
    d = np.hypot(players["x_loc"] - players["x_loc_ball"], players["y_loc"] - players["y_loc_ball"])
    return d.groupby(players["t"]).min().reindex(ball.index)


def release_time(
    game: pd.DataFrame, around: float, window: float = 5.0, in_hand: float = 2.0, max_release_height: float = 9.5
) -> float:
    """When a shot left the shooter's hands, given the play-by-play time ``around``.

    Play-by-play timestamps are typed by a scorer and can be a few seconds off. Within
    ``around +/- window`` the shot is taken to be the ball's highest point. Walking back
    from that peak, the release is the last moment the ball was still in a player's
    hands: within ``in_hand`` feet of one on the floor, and no higher than
    ``max_release_height`` (so a ball passing over someone near the rim doesn't count).
    It can land a frame or three (up to ~0.1 s) after the true release, while the ball
    is still within reach.

    The 2020 version took the most negative smoothed acceleration in the second before
    the peak, but counted that index from the wrong end of the window, so it returned
    a moment mirrored around the middle of that second. The tracking feed's ball height also isn't clean enough
    for a physics fit (it rises almost linearly into the peak), so position is used.
    """
    win = moments(game, around + window, around - window)
    ball = win[win["player_id"] == BALL]
    if len(ball) < 2 * FPS:
        raise ValueError("not enough tracking data around that time")
    t = ball["t"].to_numpy()  # counts down, so index order is time order
    height = ball["radius"].to_numpy()
    peak = int(np.argmax(height))
    near = _nearest_player_distance(win).to_numpy()
    for i in range(peak, max(-1, peak - 2 * FPS), -1):
        if near[i] <= in_hand and height[i] <= max_release_height:
            return float(t[i])
    raise ValueError("ball was never in a player's hands in the two seconds before its peak")


def ball_handler(game: pd.DataFrame, t: float) -> tuple[pd.Series, pd.Series]:
    """The player closest to the ball at moment ``t``, and the closest opponent to the ball."""
    now = game[np.isclose(game["t"], t)]
    ball = now[now["player_id"] == BALL]
    players = now[now["player_id"] != BALL]
    if ball.empty or players["team_id"].nunique() != 2:
        raise ValueError(f"no complete moment at t={t}")
    bx, by = ball[["x_loc", "y_loc"]].iloc[0]
    dist = np.hypot(players["x_loc"] - bx, players["y_loc"] - by)
    handler = players.loc[dist.idxmin()]
    opponents = players["team_id"] != handler["team_id"]
    defender = players[opponents].loc[dist[opponents].idxmin()]
    return handler, defender


def distance_to_hoop(x, y, attacking_right: bool | None = None) -> np.ndarray:
    """Distance in feet to the nearer hoop, or to the one ``attacking_right`` says."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    left = np.hypot(x - HOOPS[0][0], y - HOOPS[0][1])
    right = np.hypot(x - HOOPS[1][0], y - HOOPS[1][1])
    if attacking_right is None:
        return np.minimum(left, right)
    return right if attacking_right else left


class Moments:
    """A game as arrays: only moments with the ball and exactly ten players.

    ``t`` (n,) seconds left, counting down; ``ball`` (n, 3) x, y, height;
    ``xy`` (n, 10, 2); ``player_id`` and ``team_id`` (n, 10).
    """

    def __init__(self, game: pd.DataFrame):
        counts = game.groupby("t", sort=False)["player_id"].agg(["size", "min"])
        good = counts.index[(counts["size"] == 11) & (counts["min"] == BALL)]
        g = game[game["t"].isin(good)].sort_values(["t", "player_id"], ascending=[False, True])
        n = len(good)
        arr = g[["x_loc", "y_loc", "radius"]].to_numpy().reshape(n, 11, 3)
        ids = g["player_id"].to_numpy().reshape(n, 11)
        teams = g["team_id"].to_numpy().reshape(n, 11)
        self.t = g["t"].to_numpy()[::11]
        self.ball = arr[:, 0, :]
        self.xy = arr[:, 1:, :2]
        self.player_id = ids[:, 1:]
        self.team_id = teams[:, 1:]

    def __len__(self) -> int:
        return len(self.t)

    def window(self, start: float, end: float) -> np.ndarray:
        """Indices with ``end < t <= start``; ``t`` is descending, so this is a slice."""
        lo = np.searchsorted(-self.t, -start, side="left")
        hi = np.searchsorted(-self.t, -end, side="left")
        return np.arange(lo, hi)

    def release(self, around: float, window: float = 5.0, in_hand: float = 2.0, max_height: float = 9.5) -> int:
        """Index of the release of a shot logged at ``around`` (see ``release_time``)."""
        idx = self.window(around + window, around - window)
        if len(idx) < 2 * FPS:
            raise ValueError("not enough tracking data around that time")
        h = self.ball[idx, 2]
        peak = int(np.argmax(h))
        near = np.min(np.hypot(*(self.xy[idx] - self.ball[idx, None, :2]).transpose(2, 0, 1)), axis=1)
        for i in range(peak, max(-1, peak - 2 * FPS), -1):
            if near[i] <= in_hand and h[i] <= max_height:
                return int(idx[i])
        raise ValueError("ball was never in a player's hands in the two seconds before its peak")

    def handler(self, i: int) -> int:
        """Slot (0-9) of the player nearest the ball at moment ``i``."""
        return int(np.argmin(np.hypot(*(self.xy[i] - self.ball[i, :2]).T)))

    def nearest_opponent(self, i: int, slot: int) -> tuple[int, float]:
        """(slot, distance) of the opponent nearest to player ``slot`` at moment ``i``."""
        d = np.hypot(*(self.xy[i] - self.xy[i, slot]).T)
        d[self.team_id[i] == self.team_id[i, slot]] = np.inf
        j = int(np.argmin(d))
        return j, float(d[j])
