"""Clustering player shot profiles, and how the league's profiles moved between eras.

Every player-season is described by where its shots come from: the share of its field
goal attempts in each of eight court zones. K-means groups those profiles into five
archetypes, fit on 2016-17 to 2018-19, and the same five centres are then used to
classify 1999-2002 and 2008-2011 players, so the eras can be compared on one scale.

Changes from the 2019 notebook:

- **Zones are matched exactly.** The old code tested ``'C' in zone_area``, which is true
  for "Center(C)", "Left Side Center(LC)" *and* "Right Side Center(RC)", so most shots
  were counted in two or three of its 14 features.
- **Left and right are merged** (a left-wing three and a right-wing three are the same
  shot for this purpose), giving eight zones instead of fourteen.
- **Only player-seasons with at least 200 attempts** are clustered; the old version
  clustered every player who took a shot, so a 3-for-5 season counted as much as a
  1,500-shot one.
- Field goal percentages come from the shots themselves rather than a second scrape.

    uv run python -m nbaprojects.shotcharts
"""

from __future__ import annotations

import zipfile

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans

from .paths import DATA

ERAS = {"1999-02": "old.csv", "2008-11": "mid.csv", "2016-19": "recent.csv"}
FIT_ERA = "2016-19"
MIN_FGA = 200
K = 5

COLUMNS = [
    "grid", "game_id", "event_id", "player_id", "player", "team_id", "team", "period", "min", "sec",
    "event", "action", "shot_type", "zone_basic", "zone_area", "zone_range", "distance", "x", "y",
    "attempted", "made", "date", "home", "away",
]

ZONES = {
    "rim": "Restricted area",
    "paint": "Paint (non-restricted)",
    "mid_baseline": "Baseline mid-range",
    "mid_wing": "Wing mid-range",
    "mid_top": "Top-of-key mid-range",
    "corner3": "Corner three",
    "wing3": "Wing three",
    "top3": "Top-of-key three",
}


def zone_of(basic: pd.Series, area: pd.Series) -> pd.Series:
    area = area.str.extract(r"\((\w+)\)$", expand=False)
    out = pd.Series(pd.NA, index=basic.index, dtype="object")
    out[basic == "Restricted Area"] = "rim"
    out[basic == "In The Paint (Non-RA)"] = "paint"
    mid = basic == "Mid-Range"
    out[mid & area.isin(["L", "R"])] = "mid_baseline"
    out[mid & area.isin(["LC", "RC"])] = "mid_wing"
    out[mid & (area == "C")] = "mid_top"
    out[basic.isin(["Left Corner 3", "Right Corner 3"])] = "corner3"
    ab3 = basic == "Above the Break 3"
    out[ab3 & area.isin(["LC", "RC"])] = "wing3"
    out[ab3 & (area == "C")] = "top3"
    return out


def load_shots(era: str) -> pd.DataFrame:
    with zipfile.ZipFile(DATA / "shot-charts" / "shots.zip") as z:
        df = pd.read_csv(z.open(ERAS[era]), header=None, names=COLUMNS,
                         usecols=["game_id", "player_id", "player", "team", "zone_basic", "zone_area", "x", "y", "made", "shot_type"])
    df["zone"] = zone_of(df["zone_basic"], df["zone_area"])
    df = df.dropna(subset=["zone"])  # backcourt heaves
    start = 2000 + (df["game_id"] // 100000) % 100  # 0021600014 -> 16
    start = np.where(start > 2050, start - 100, start)  # 1999-00 ids are 00299...
    df["season"] = [f"{s}-{str(s + 1)[-2:]}" for s in start]
    df["three"] = df["shot_type"].str.startswith("3")
    df["era"] = era
    return df.drop(columns=["zone_basic", "zone_area", "shot_type"])


def profiles(shots: pd.DataFrame, min_fga: int = MIN_FGA) -> pd.DataFrame:
    """One row per player-season: zone shares, attempts, eFG%."""
    g = shots.groupby(["player_id", "season"])
    shares = pd.crosstab([shots["player_id"], shots["season"]], shots["zone"], normalize="index")
    shares = shares.reindex(columns=list(ZONES), fill_value=0.0)
    info = g.agg(player=("player", "last"), team=("team", "last"), era=("era", "first"),
                 fga=("made", "size"), fgm=("made", "sum"), threes_made=("three", lambda s: int((s & shots.loc[s.index, "made"].astype(bool)).sum())))
    info["efg"] = (info["fgm"] + 0.5 * info["threes_made"]) / info["fga"]
    out = info.join(shares)
    return out[out["fga"] >= min_fga].reset_index()


def fit(profiles_fit: pd.DataFrame, k: int = K, seed: int = 2000) -> KMeans:
    return KMeans(n_clusters=k, n_init=20, random_state=seed).fit(profiles_fit[list(ZONES)].to_numpy())


def elbow(profiles_fit: pd.DataFrame, ks=range(2, 11)) -> list[dict]:
    X = profiles_fit[list(ZONES)].to_numpy()
    return [{"k": k, "inertia": float(KMeans(n_clusters=k, n_init=10, random_state=0).fit(X).inertia_)} for k in ks]


def main() -> None:
    eras = {era: load_shots(era) for era in ERAS}
    prof = pd.concat([profiles(s) for s in eras.values()], ignore_index=True)
    model = fit(prof[prof["era"] == FIT_ERA])
    prof["cluster"] = model.predict(prof[list(ZONES)].to_numpy())
    pd.set_option("display.width", 200)
    print(pd.DataFrame(model.cluster_centers_, columns=list(ZONES)).round(2))
    print(pd.crosstab(prof["era"], prof["cluster"], normalize="index").round(2))
    for c in range(K):
        top = prof[(prof["cluster"] == c) & (prof["era"] == FIT_ERA)].nlargest(8, "fga")
        print(c, ", ".join(f"{p} {s}" for p, s in zip(top["player"], top["season"])))


if __name__ == "__main__":
    main()
