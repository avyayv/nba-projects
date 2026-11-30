"""In-game win probability from play-by-play, 2013-14 to 2017-18.

The 2020 model (built for the py_ball package) cut the game into 3-second slices and fit
a separate logistic regression in each, on two inputs: the home team's lead and whether
it had the ball. Looking back, the idea holds up but the implementation had problems:

1. **Overtime polluted the last five minutes.** Overtime moments were folded onto the
   0-300 second slices of regulation, so a tie with 10 seconds left in the 4th quarter
   was learned together with ties late in overtime.
2. **...and then were mostly thrown away.** ``if key in time_to_train_x`` tested the
   raw (negative) overtime key instead of the folded one, so each overtime moment
   *replaced* the slice's training data instead of adding to it.
3. **Possession was guessed from which side of the box score had text.** A rebound,
   made shot or turnover is recorded on one team's side, so "home has a description"
   was read as "home has the ball". That is backwards after a made basket and right
   only some of the time otherwise; its learned possession effect is near zero or
   negative late in games, where possession matters most.
4. **It was tested on games it trained on.** It was fit on 2013-14 to 2017-18 and its
   Brier score reported on games from the same seasons.

This module rebuilds it: possession from the event types (a made shot gives the ball
to the other team, a defensive rebound to the rebounder, ...), overtime modelled on
its own clock, slices that borrow strength from their neighbours, and a held-out season.

    uv run python -m nbaprojects.winprob      # parse, fit, evaluate, print a summary
"""

from __future__ import annotations

import json
import pickle
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from .paths import DATA, extract_7z, fetch

STEP = 3  # seconds between snapshots, as in 2020
REG_SECONDS = 2880
OT_SECONDS = 300
TRAIN_SEASONS = ("2013-14", "2014-15", "2015-16", "2016-17", "2017-18")  # same seasons as 2020
TEST_SEASON = "2018-19"  # neither model saw it

_FT = re.compile(r"Free Throw .*?(\d) of (\d)")


def season_of(game_id: str) -> str:
    y = 2000 + int(game_id[3:5])
    return f"{y}-{str(y + 1)[-2:]}"


def pbp_files() -> list[Path]:
    """Regular-season play-by-play from nba-data (py_ball format), downloaded once."""
    folder = extract_7z(fetch("pbpzipped/pbp.7z"))
    return sorted(p for p in (folder / "py_ball").glob("002*.json"))


def _clock(period: int, pctime: str) -> float:
    m, s = pctime.split(":")
    left = int(m) * 60 + int(s)
    if period <= 4:
        return (4 - period) * 720 + left
    return -((period - 5) * OT_SECONDS + (OT_SECONDS - left))  # 0 to -300 in OT1, ...


@dataclass
class Game:
    game_id: str
    home_won: bool
    final_margin: int
    # one row per snapshot: seconds_left (negative in OT), margin (home), home_ball (new), legacy_home_ball
    states: pd.DataFrame


def parse_game(game_id: str, events: list[dict]) -> Game | None:
    """Snapshots every 3 seconds of game clock: score margin and who has the ball."""
    if len(events) < 50:
        return None
    final = next((e["SCORE"] for e in reversed(events) if e.get("SCORE")), None)
    if final is None:
        return None
    away, home = (int(x) for x in final.split(" - "))
    if home == away:
        return None

    times, margins, poss, legacy = [], [], [], []
    margin = 0
    home_ball = None  # unknown until the first event that settles it
    legacy_ball = events[1].get("HOMEDESCRIPTION") is not None if len(events) > 1 else False

    for e in events:
        etype = e["EVENTMSGTYPE"]
        hd, vd = e.get("HOMEDESCRIPTION"), e.get("VISITORDESCRIPTION")
        t = _clock(e["PERIOD"], e["PCTIMESTRING"])

        # 2020 heuristic, kept so the old model can be scored on its own inputs.
        if etype not in (12, 13):
            if hd and not vd:
                legacy_ball = True
            elif vd and not hd:
                legacy_ball = False
            elif hd and vd:
                legacy_ball = "STEAL" in hd or "BLOCK" in hd

        if etype == 1:  # made field goal: the other team inbounds
            home_ball = not (hd is not None and "PTS" in hd)
        elif etype == 2:  # missed field goal: shooter's team until the rebound
            home_ball = bool(hd and "MISS" in hd)
        elif etype == 3:  # free throw
            shooter_home = bool(hd and "Free Throw" in hd)
            desc = hd if shooter_home else (vd or "")
            m = _FT.search(desc or "")
            last = m is not None and m.group(1) == m.group(2)
            if last and "MISS" not in (desc or ""):
                home_ball = not shooter_home
            else:
                home_ball = shooter_home
        elif etype == 4:  # rebound
            if hd and not vd:
                home_ball = True
            elif vd and not hd:
                home_ball = False
        elif etype == 5:  # turnover
            if hd and "turnover" in hd.lower():
                home_ball = False
            elif vd and "turnover" in vd.lower():
                home_ball = True

        if e.get("SCOREMARGIN"):
            margin = 0 if e["SCOREMARGIN"] == "TIE" else int(e["SCOREMARGIN"])

        times.append(t)
        margins.append(margin)
        poss.append(home_ball)
        legacy.append(legacy_ball)

    ev = pd.DataFrame({"t": times, "margin": margins, "home_ball": poss, "legacy_ball": legacy})
    ev["home_ball"] = ev["home_ball"].bfill().fillna(False).astype(bool)

    end = ev["t"].min()
    grid = np.arange(REG_SECONDS - STEP, end - 1e-9, -STEP, dtype=float)
    grid = grid[grid > end]
    # State at a snapshot = state after the last event at or before it (events count down).
    idx = np.searchsorted(-ev["t"].to_numpy(), -grid, side="right") - 1
    keep = idx >= 0
    snap = ev.iloc[idx[keep]].reset_index(drop=True)
    snap["t"] = grid[keep]
    return Game(game_id, home > away, home - away, snap)


def load_games(limit: int | None = None) -> list[Game]:
    games = []
    for path in pbp_files()[:limit]:
        try:
            events = json.loads(path.read_text())["PlayByPlay"]
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError):
            continue
        g = parse_game(path.stem, events)
        if g is not None:
            games.append(g)
    return games


def snapshots(games: list[Game]) -> pd.DataFrame:
    frames = []
    for g in games:
        s = g.states.copy()
        s["game_id"] = g.game_id
        s["season"] = season_of(g.game_id)
        s["home_won"] = g.home_won
        frames.append(s)
    return pd.concat(frames, ignore_index=True)


# --- the 2020 model ------------------------------------------------------------------

class _LegacyUnpickler(pickle.Unpickler):
    """Loads the 2020 scikit-learn 0.20 pickle; only its coefficients are used."""

    def find_class(self, module, name):
        if module == "sklearn.linear_model.logistic":
            module = "sklearn.linear_model._logistic"
        return super().find_class(module, name)


def legacy_table() -> pd.DataFrame:
    """The 2020 model as a table: one row per slice, ``seconds_left`` 0-2880."""
    import warnings

    with open(DATA / "win-probability" / "model-2020.pickle", "rb") as f, warnings.catch_warnings():
        warnings.simplefilter("ignore")
        models = _LegacyUnpickler(f).load()
    rows = [
        {"t": t, "b0": float(m.intercept_[0]), "b_margin": float(m.coef_[0][0]), "b_ball": float(m.coef_[0][1])}
        for t, m in sorted(models.items())
    ]
    return pd.DataFrame(rows)


def legacy_predict(table: pd.DataFrame, t, margin, home_ball) -> np.ndarray:
    """2020 predictions; overtime is folded onto the last five minutes, as it was trained."""
    t = np.asarray(t, float)
    folded = np.where(t < 0, np.mod(t, OT_SECONDS), t)
    keys = table["t"].to_numpy()
    i = np.clip(np.searchsorted(keys, folded), 0, len(keys) - 1)
    z = table["b0"].to_numpy()[i] + table["b_margin"].to_numpy()[i] * margin + table["b_ball"].to_numpy()[i] * home_ball
    return 1 / (1 + np.exp(-z))


# --- the rebuilt model -----------------------------------------------------------------

def slice_key(t) -> np.ndarray:
    """Regulation: seconds left (0-2880). Overtime: -1 - seconds left in that overtime (-301..-1)."""
    t = np.asarray(t, float)
    elapsed = np.mod(-t, OT_SECONDS)
    left = np.where((elapsed == 0) & (t < 0), 0.0, OT_SECONDS - elapsed)
    return np.where(t >= 0, t, -1 - left)


def fit(snaps: pd.DataFrame, slice_every: int = 6, half_width: int = 15) -> pd.DataFrame:
    """Logistic regression per slice of clock, each fit on snapshots within ``half_width`` s.

    Regulation slices run 0-2880 s left; overtime slices are keyed by ``slice_key`` and
    fit on every overtime period pooled.
    """
    rows = []
    reg = snaps[snaps["t"] >= 0]
    ot = snaps[snaps["t"] < 0].copy()
    ot["t"] = slice_key(ot["t"])
    for frame, centres in ((reg, np.arange(0, REG_SECONDS + 1, slice_every)), (ot, np.arange(-1 - OT_SECONDS, 0, slice_every))):
        t_all = frame["t"].to_numpy()
        for c in centres:
            sel = np.abs(t_all - c) <= half_width
            sub = frame[sel]
            X = np.column_stack([sub["margin"], sub["home_ball"].astype(float)])
            y = sub["home_won"].to_numpy()
            if len(np.unique(y)) < 2:
                continue
            m = LogisticRegression(C=10.0, max_iter=1000).fit(X, y)
            rows.append({"t": int(c), "b0": float(m.intercept_[0]), "b_margin": float(m.coef_[0][0]),
                         "b_ball": float(m.coef_[0][1]), "n": int(len(sub))})
    return pd.DataFrame(rows).sort_values("t").reset_index(drop=True)


def predict(table: pd.DataFrame, t, margin, home_ball) -> np.ndarray:
    t = slice_key(t)
    keys = table["t"].to_numpy()
    i = np.clip(np.searchsorted(keys, t), 0, len(keys) - 1)
    # nearest slice centre
    left = np.clip(i - 1, 0, len(keys) - 1)
    i = np.where(np.abs(keys[left] - t) < np.abs(keys[i] - t), left, i)
    z = table["b0"].to_numpy()[i] + table["b_margin"].to_numpy()[i] * margin + table["b_ball"].to_numpy()[i] * home_ball
    return 1 / (1 + np.exp(-z))


def score_clock(t, margin, home_edge: float = 3.78, sigma: float = 20.3) -> np.ndarray:
    """The score-and-clock model behind nba.avyayv.com's live games (no possession, no ratings)."""
    from math import erf, sqrt

    t = np.asarray(t, float)
    left = np.where(t >= 0, t, OT_SECONDS - np.mod(-t, OT_SECONDS))  # seconds left in the period for OT
    r = left / REG_SECONDS
    r = np.maximum(r, 1e-4)
    z = (np.asarray(margin, float) + home_edge * r) / (sigma * np.sqrt(r))
    return 0.5 * (1 + np.vectorize(erf)(z / sqrt(2)))


def brier(p, y) -> float:
    return float(np.mean((np.asarray(p, float) - np.asarray(y, float)) ** 2))


def calibration(p, y, bins: int = 10) -> list[dict]:
    p, y = np.asarray(p, float), np.asarray(y, float)
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        sel = (p >= lo) & (p < hi if hi < 1 else p <= hi)
        if sel.sum():
            out.append({"lo": round(lo, 2), "hi": round(hi, 2), "pred": float(p[sel].mean()), "actual": float(y[sel].mean()), "n": int(sel.sum())})
    return out


def main() -> None:
    games = load_games()
    snaps = snapshots(games)
    train = snaps[snaps["season"].isin(TRAIN_SEASONS)]
    test = snaps[snaps["season"] == TEST_SEASON]
    table = fit(train)
    legacy = legacy_table()
    y = test["home_won"].to_numpy()
    print(f"{len(games)} games, {len(snaps):,} snapshots; test {TEST_SEASON}: {test['game_id'].nunique()} games")
    print("Brier (lower is better)")
    print(f"  2020 model:                               {brier(legacy_predict(legacy, test['t'], test['margin'], test['legacy_ball']), y):.4f}")
    print(f"  rebuilt model:                            {brier(predict(table, test['t'], test['margin'], test['home_ball']), y):.4f}")
    print(f"  score + clock only:                       {brier(score_clock(test['t'], test['margin']), y):.4f}")


if __name__ == "__main__":
    main()
