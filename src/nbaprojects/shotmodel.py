"""What makes a jump shot go in? (CMSAC 2020 poster, rebuilt)

Every field goal attempt in the 632 SportVU-tracked games of 2015-16, re-extracted from
the raw tracking data: where the shooter and nearest defender were at release, how far
that defender was one second earlier, and the shot distance. An XGBoost classifier
predicts makes on jumpers (16-30 ft) and SHAP values (``pred_contribs``) say how much
each feature moved each prediction.

The 2020 data had to be rebuilt, not just re-modelled:

- **The release time was mirrored.** The poster's shot detector looked for the sharpest
  drop in the ball's acceleration in the second before its peak, but counted that
  index from the wrong end of the window, so a release found 0.8 s before the peak
  came out as 0.2 s before it (and vice versa). Nothing then checked that the player
  nearest the ball at that moment was the shooter the play-by-play names. Here the
  release is the last moment the ball was in a player's hands, and a shot is kept only
  if that player is the named shooter (about 4 in 5 shots survive).
- **The right-hand hoop was 3.75 ft out of place** (x = 85 instead of 88.75), so
  half the shots had the wrong distance.
- **The defender was the opponent nearest the ball**; it is now the one nearest the
  shooter.
- **The jumper filter was misaligned.** It filtered by distance, reset the index, then
  applied a defender-distance mask computed on the unfiltered frame. Now one mask.
- **3P% included the shot itself and wasn't shrunk**: a 2-for-3 shooter was a 67%
  shooter, and every made three raised its own shooter's 3P%. Season 3P% now leaves
  the shot out and is shrunk toward the league rate (35.4%) with 100 attempts of prior.
- **Closeout** (how much ground the defender made up in the last second) is added.
- **Train/test split is by game**, so shots from the same game don't straddle it.

    uv run python -m nbaprojects.shotmodel            # fit and report
    uv run python -m nbaprojects.shotmodel --rebuild  # re-extract shots from tracking first
"""

from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import roc_auc_score, log_loss

from .paths import DATA
from .tracking.core import distance_to_hoop, game_seconds_left

FEATURES = {
    "defender_dist": "Defender distance (ft)",
    "closeout": "Closeout in last second (ft)",
    "shot_dist": "Shot distance (ft)",
    "height_diff": "Defender height minus shooter height (in)",
    "fg3_pct": "Shooter's season 3P% (shrunk)",
}
JUMPER_RANGE = (16.0, 30.0)  # feet: long twos and threes
LEAGUE_3P = 0.354
PRIOR_ATTEMPTS = 100
SEED = 7


_DIST = re.compile(r"(\d+)'")


def extract_game(game_id: str, events: list[dict], names: dict[int, str]) -> list[dict]:
    """Every field goal attempt in one game that the tracking data can place.

    A shot is kept only when the player holding the ball at the detected release is
    the shooter the play-by-play names (by last name), which throws out tracking gaps
    and mis-detected releases instead of training on them.
    """
    from .tracking.core import Moments, load_game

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
            i = m.release(logged)
        except ValueError:
            continue
        slot = m.handler(i)
        shooter = int(m.player_id[i, slot])
        last = names.get(shooter, "").split(" ")[-1]
        if not last or last not in desc:
            continue
        d_slot, d_dist = m.nearest_opponent(i, slot)
        before = m.window(m.t[i] + 1.0, m.t[i] + 0.96)  # the moment one second earlier
        if len(before) == 0:
            continue
        j = before[0]
        d_before = float(np.hypot(*(m.xy[j, slot] - m.xy[j, d_slot])))
        x, y = m.xy[i, slot]
        logged_dist = _DIST.search(desc)
        rows.append({
            "game_id": game_id,
            "event": int(e["EVENTNUM"]),
            "shooter_id": shooter,
            "defender_id": int(m.player_id[i, d_slot]),
            "defender_dist": round(d_dist, 2),
            "defender_dist_1s_before": round(d_before, 2),
            "shot_dist": round(float(distance_to_hoop(x, y)), 2),
            "logged_dist": int(logged_dist.group(1)) if logged_dist else 0,
            "three": int("3PT" in desc),
            "made": int(e["EVENTMSGTYPE"] == 1),
        })
    return rows


def build_dataset(processes: int = 6) -> pd.DataFrame:
    """Re-extract every shot from the raw tracking data (downloads ~6 GB on first run)."""
    from concurrent.futures import ProcessPoolExecutor

    from .winprob import pbp_files

    names = {int(k): v for k, v in json.loads((DATA / "players.json").read_text())["names"].items()}
    pbp = {p.stem: p for p in pbp_files()}
    listing = fetch_listing()
    jobs = [(gid, pbp[gid]) for gid in listing if gid in pbp]
    with ProcessPoolExecutor(processes) as ex:
        parts = list(ex.map(_extract_one, jobs, [names] * len(jobs)))
    df = pd.DataFrame([r for part in parts for r in part])
    df.to_csv(DATA / "shot-model" / "shots-2015-16.csv", index=False)
    return df


def fetch_listing() -> list[str]:
    """Game ids with tracking data in nba-data (a local clone if NBA_DATA_DIR is set)."""
    import os

    local = os.environ.get("NBA_DATA_DIR")
    if local and (Path(local) / "trackingzipped").is_dir():
        return sorted(p.name.split(".")[0] for p in (Path(local) / "trackingzipped").glob("*.csv.7z"))
    url = "https://api.github.com/repos/avyayv/nba-data/git/trees/HEAD?recursive=1"
    with urllib.request.urlopen(url) as r:
        tree = json.load(r)["tree"]
    return sorted(Path(t["path"]).name.split(".")[0] for t in tree if t["path"].startswith("trackingzipped/"))


def _extract_one(job, names):
    gid, path = job
    try:
        return extract_game(gid, json.loads(path.read_text())["PlayByPlay"], names)
    except Exception as exc:  # one bad file shouldn't stop the run
        print(f"{gid}: {exc}")
        return []


def load(jumpers_only: bool = True) -> pd.DataFrame:
    shots = pd.read_csv(DATA / "shot-model" / "shots-2015-16.csv", dtype={"game_id": str})
    players = pd.read_csv(DATA / "shot-model" / "players-2015-16.csv").set_index("player_id")
    fg3m = players["fg3m_per_game"] * players["games"]
    fg3a = players["fg3a_per_game"] * players["games"]

    df = shots.copy()
    # Leave the shot itself out of its shooter's season 3P%, so a make doesn't predict itself.
    m3 = df["shooter_id"].map(fg3m) - df["three"] * df["made"]
    a3 = df["shooter_id"].map(fg3a) - df["three"]
    df["fg3_pct"] = (m3 + LEAGUE_3P * PRIOR_ATTEMPTS) / (a3.clip(lower=0) + PRIOR_ATTEMPTS)
    df["closeout"] = df["defender_dist_1s_before"] - df["defender_dist"]
    df["height_diff"] = df["defender_id"].map(players["height_in"]) - df["shooter_id"].map(players["height_in"])
    df["shooter"] = df["shooter_id"].map(players["name"])
    df = df.dropna(subset=["height_diff", "fg3_pct"])
    if jumpers_only:
        df = df[(df["shot_dist"] >= JUMPER_RANGE[0]) & (df["shot_dist"] <= JUMPER_RANGE[1]) & (df["defender_dist"] < 12)]
    return df.reset_index(drop=True)


def split(df: pd.DataFrame, test_share: float = 0.3, seed: int = SEED) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Hold out whole games."""
    rng = np.random.default_rng(seed)
    games = df["game_id"].unique()
    test = set(rng.choice(games, int(len(games) * test_share), replace=False))
    is_test = df["game_id"].isin(test)
    return df[~is_test], df[is_test]


def train(df: pd.DataFrame) -> xgb.XGBClassifier:
    model = xgb.XGBClassifier(
        n_estimators=200, max_depth=3, learning_rate=0.05, subsample=0.8,
        monotone_constraints=(1, 0, -1, 0, 1),  # more space helps, farther hurts, better shooters make more
        random_state=SEED, eval_metric="logloss",
    )
    model.fit(df[list(FEATURES)], df["made"])
    return model


def shap_values(model: xgb.XGBClassifier, df: pd.DataFrame) -> np.ndarray:
    """Per-shot SHAP values (log-odds), last column is the base value."""
    return model.get_booster().predict(xgb.DMatrix(df[list(FEATURES)]), pred_contribs=True)


def main() -> None:
    import sys

    if "--rebuild" in sys.argv:
        build_dataset()
    df = load()
    tr, te = split(df)
    model = train(tr)
    p = model.predict_proba(te[list(FEATURES)])[:, 1]
    print(f"{len(df):,} jumpers ({JUMPER_RANGE[0]:.0f}-{JUMPER_RANGE[1]:.0f} ft), make rate {df['made'].mean():.1%}")
    print(f"test AUC {roc_auc_score(te['made'], p):.3f}, log loss {log_loss(te['made'], p):.4f} "
          f"(constant: {log_loss(te['made'], np.full(len(te), tr['made'].mean())):.4f})")
    sv = shap_values(model, te)
    for name, imp in sorted(zip(FEATURES, np.abs(sv[:, :-1]).mean(0)), key=lambda x: -x[1]):
        print(f"  {FEATURES[name]:45s} {imp:.3f}")


if __name__ == "__main__":
    main()
