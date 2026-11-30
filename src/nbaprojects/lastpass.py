"""Where does the pass before a shot come from? (2015-16 SportVU tracking)

For each field goal in the 632 tracked games of 2015-16: find the release in the
tracking data, walk back through the shooter's touch to the moment they caught the
ball, keep walking back through the pass to the teammate who threw it, and record
where everyone stood. Coordinates are in feet on a half court, with the offence
attacking the hoop at the top: ``x`` from the baseline (hoop at x = 5.25), ``y``
across the floor (0-50).

    uv run --extra fetch python -m nbaprojects.lastpass --rebuild   # ~4 min, needs the tracking data

The 2020 pipeline (its output is kept in ``data/last-pass/2020/``) got several things
wrong, and this rewrite replaces it:

- **It used the poster's shot detector**, which counted its index from the wrong end
  of the one-second window before the ball's peak. Every pass was then found relative
  to the wrong moment.
- **It stopped at the shooter's first touch, not their last.** Walking forward from
  five seconds before the shot, it stopped the first time the shooter was nearest the
  ball. If the shooter touched the ball, gave it up and got it back, the "pass" it
  found was the one before the first touch.
- **It never checked that the passer was a teammate**, so steals, deflections and
  rebounds counted as passes.
- **It called every pass an assist.** It computed the play-by-play assist flag and
  then never used it. Here ``assisted`` says whether the official scorer credited the
  passer with an assist, and ``touch`` how long the shooter held the ball.
- The shot's zone was taken from the shooter's spot with a hoop that was 3.75 ft
  out of place at one end; zones now come from the play-by-play's 2/3 call and the
  shooter's spot measured to the right hoop.
"""

from __future__ import annotations

import json
import re
import sys

import numpy as np
import pandas as pd

from .paths import DATA
from .tracking.core import FPS, HOOPS

ZONES = ["Paint", "Midrange2", "Corner2", "Corner3", "AboveTheBreak3"]
ZONE_LABELS = {
    "Paint": "Paint",
    "Midrange2": "Mid-range",
    "Corner2": "Baseline two",
    "Corner3": "Corner three",
    "AboveTheBreak3": "Above-the-break three",
}
OUT = DATA / "last-pass" / "passes-2015-16.csv"

IN_HAND = 2.0  # ft between a player and the ball for the player to have it
HOLD = 8  # frames (0.32 s) a player must have the ball to count as holding it
LOOKBACK = 8.0  # seconds before the release to search for the pass


def players() -> tuple[dict[int, str], dict[int, str]]:
    """(id -> name, id -> position G/F/C)."""
    raw = json.loads((DATA / "players.json").read_text())
    names = {int(k): v for k, v in raw["names"].items()}
    position = {pid: pos for pos, ids in raw["positions"].items() for pid in ids}
    return names, position


def to_half_court(x, y, right: bool):
    """Full-court feet -> half-court feet with the attacked hoop at (x=5.25, y=25)."""
    return (94 - x, 50 - y) if right else (x, y)


def zone(x: float, y: float, three: bool) -> str:
    """Shot zone from a half-court spot and the play-by-play's 2-or-3 call."""
    corner = x <= 14.0  # corner threes run 14 ft up from the baseline
    if three:
        return "Corner3" if corner else "AboveTheBreak3"
    if abs(y - 25) <= 8 and x <= 19:
        return "Paint"
    return "Corner2" if corner else "Midrange2"


def _holder(m, i: int) -> int | None:
    """Player id within IN_HAND ft of the ball at moment i, or None if it's loose/in the air."""
    d = np.hypot(*(m.xy[i] - m.ball[i, :2]).T)
    j = int(np.argmin(d))
    if d[j] > IN_HAND or m.ball[i, 2] > 9.5:
        return None
    return int(m.player_id[i, j])


def _slot(m, i: int, pid: int) -> int:
    return int(np.where(m.player_id[i] == pid)[0][0])


def find_pass(m, release: int, shooter: int) -> dict | None:
    """Walk back from the release to the shooter's catch and the teammate who passed.

    Going back in time from the release: frames where the shooter holds the ball (or it
    is briefly loose, as on a dribble) are the shooter's touch. The first other player
    found holding the ball for HOLD consecutive frames is who the shooter got it from.
    Returns None if the ball came from an opponent (steal, rebound), the tracking has a
    gap, or nobody else had it in the LOOKBACK seconds.
    """
    team = m.team_id[release, _slot(m, release, shooter)]
    t0 = m.t[release]
    catch, loose, i = release, 0, release
    while True:
        if i == 0 or m.t[i - 1] - m.t[i] > 0.1 or m.t[i - 1] - t0 > LOOKBACK:
            return None  # start of data, a tracking gap, or too far back
        i -= 1
        h = _holder(m, i)
        if h == shooter:
            catch, loose = i, 0
            continue
        if h is None:
            loose += 1
            if loose > 2 * FPS:  # ball loose for 2 s: no pass to find
                return None
            continue
        # someone else has it: count how long they held it, going further back
        run, k = 1, i
        while run < HOLD and k > 0 and m.t[k - 1] - m.t[k] <= 0.1 and _holder(m, k - 1) == h:
            run, k = run + 1, k - 1
        if run < HOLD:
            continue  # brushed past the ball; keep walking
        passer, last = h, i
        break
    s_last = _slot(m, last, passer)
    if m.team_id[last, s_last] != team:
        return None  # came from an opponent: steal, block or rebound, not a pass
    d_slot, _ = m.nearest_opponent(last, s_last)
    return {
        "passer_id": passer, "pass_i": last, "catch_i": catch,
        "pass_defender_id": int(m.player_id[last, d_slot]),
        "passer_xy": m.xy[last, s_last], "pass_defender_xy": m.xy[last, d_slot],
    }


def extract_game(game_id: str, events: list[dict], names: dict[int, str], teams: dict[int, str]) -> list[dict]:
    from .tracking.core import Moments, game_seconds_left, load_game

    m = Moments(load_game(game_id, keep_csv=False))
    rows = []
    for e in events:
        if e["EVENTMSGTYPE"] not in (1, 2):
            continue
        desc = e.get("HOMEDESCRIPTION") or ""
        if not ("PTS" in desc or "MISS" in desc):
            desc = e.get("VISITORDESCRIPTION") or ""
        mins, secs = e["PCTIMESTRING"].split(":")
        logged = float(game_seconds_left(e["PERIOD"], int(mins) * 60 + int(secs)))
        try:
            r = m.release(logged)
        except ValueError:
            continue
        s = m.handler(r)
        shooter = int(m.player_id[r, s])
        last = names.get(shooter, "").split(" ")[-1]
        if not last or last not in desc:
            continue
        p = find_pass(m, r, shooter)
        if p is None:
            continue
        sx, sy = m.xy[r, s]
        right = np.hypot(sx - HOOPS[1][0], sy - HOOPS[1][1]) < np.hypot(sx - HOOPS[0][0], sy - HOOPS[0][1])
        hx, hy = to_half_court(sx, sy, right)
        px, py = to_half_court(*p["passer_xy"], right)
        dx, dy = to_half_court(*p["pass_defender_xy"], right)
        d_slot, _ = m.nearest_opponent(r, s)
        ox, oy = to_half_court(*m.xy[r, d_slot], right)
        three = "3PT" in desc
        rows.append({
            "game_id": game_id, "event": int(e["EVENTNUM"]),
            "passer_id": p["passer_id"], "passer_x": round(px, 2), "passer_y": round(py, 2),
            "shooter_id": shooter, "shooter_x": round(hx, 2), "shooter_y": round(hy, 2),
            "pass_defender_id": p["pass_defender_id"], "pass_defender_x": round(dx, 2), "pass_defender_y": round(dy, 2),
            "shot_defender_id": int(m.player_id[r, d_slot]), "shot_defender_x": round(ox, 2), "shot_defender_y": round(oy, 2),
            "team": teams.get(int(m.team_id[r, s]), ""),
            "shot_zone": zone(hx, hy, three), "three": int(three),
            "made": int(e["EVENTMSGTYPE"] == 1),
            "assisted": int(e["EVENTMSGTYPE"] == 1 and "AST" in desc and names.get(p["passer_id"], "~").split(" ")[-1] in desc.split("(")[-1]),
            "touch": round(float(m.t[p["catch_i"]] - m.t[r]), 2),
        })
    return rows


def _extract_one(job):
    gid, path, names, teams = job
    try:
        return extract_game(gid, json.loads(path.read_text())["PlayByPlay"], names, teams)
    except Exception as exc:  # one bad file shouldn't stop the run
        print(f"{gid}: {exc}")
        return []


def build_dataset(processes: int = 8) -> pd.DataFrame:
    from concurrent.futures import ProcessPoolExecutor

    from .shotmodel import fetch_listing
    from .winprob import pbp_files

    names, _ = players()
    teams = {int(k): v for k, v in json.loads((DATA / "teams.json").read_text()).items()}
    pbp = {p.stem: p for p in pbp_files()}
    jobs = [(gid, pbp[gid], names, teams) for gid in fetch_listing() if gid in pbp]
    with ProcessPoolExecutor(processes) as ex:
        parts = list(ex.map(_extract_one, jobs))
    df = pd.DataFrame([r for part in parts for r in part])
    df.to_csv(OUT, index=False)
    return df


def load() -> pd.DataFrame:
    df = pd.read_csv(OUT, dtype={"game_id": str}, keep_default_na=False)
    names, position = players()
    df["outcome"] = np.where(df["made"] == 1, "make", "miss")
    df["passer"] = df["passer_id"].map(names)
    df["shooter"] = df["shooter_id"].map(names)
    df["passer_pos"] = df["passer_id"].map(position)
    return df.dropna(subset=["passer"])


def assist_agreement(d: pd.DataFrame, n_games: int = 60) -> float:
    """Of the officially assisted makes (in the first ``n_games`` games), the share where
    the tracked passer is the player the scorer credited with the assist."""
    from .winprob import pbp_files

    pbp = {p.stem: p for p in pbp_files()}
    credited = agree = 0
    for gid in d["game_id"].unique()[:n_games]:
        events = {e["EVENTNUM"]: e for e in json.loads(pbp[gid].read_text())["PlayByPlay"]}
        for r in d[(d["game_id"] == gid) & (d["made"] == 1)].itertuples():
            e = events[r.event]
            if "AST" in (e.get("HOMEDESCRIPTION") or "") + (e.get("VISITORDESCRIPTION") or ""):
                credited += 1
                agree += r.assisted
    return round(agree / credited, 4)


def load_2020() -> pd.DataFrame:
    """The 2020 pipeline's output, for comparison."""
    frames = []
    for made, fname in ((1, "makes.csv"), (0, "misses.csv")):
        df = pd.read_csv(DATA / "last-pass" / "2020" / fname, index_col=0)
        df["made"] = made
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    return df.rename(columns={"AssistorName": "passer_id", "ScorerName": "shooter_id", "TeamName": "team",
                              "LocationScorer": "shot_zone", "AssistorX": "passer_x", "AssistorY": "passer_y"})


def pass_length(df: pd.DataFrame) -> np.ndarray:
    return np.hypot(df["passer_x"] - df["shooter_x"], df["passer_y"] - df["shooter_y"]).to_numpy()


if __name__ == "__main__":
    if "--rebuild" in sys.argv:
        build_dataset()
    d = load()
    print(len(d), "passes from", d["game_id"].nunique(), "games")
    print(pd.crosstab(d["shot_zone"], d["outcome"]))
    print("assisted:", round(d.loc[d.made == 1, "assisted"].mean(), 3), "of makes; median touch", d["touch"].median(), "s")
    print(d.groupby("passer").size().nlargest(10))
