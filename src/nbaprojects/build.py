"""Regenerate every JSON file the website reads (site/data/*.json).

    uv run --extra fetch python -m nbaprojects.build            # everything
    uv run --extra fetch python -m nbaprojects.build winprob    # one project
"""

from __future__ import annotations

import json
import sys
import warnings
import zipfile

import numpy as np
import pandas as pd

from . import lastpass, shotcharts, shotmodel, winprob
from .paths import DATA, SITE_DATA

warnings.filterwarnings("ignore", category=UserWarning)


def _write(name: str, obj) -> None:
    SITE_DATA.mkdir(parents=True, exist_ok=True)
    path = SITE_DATA / f"{name}.json"
    path.write_text(json.dumps(obj, separators=(",", ":"), allow_nan=False))
    print(f"wrote {path.relative_to(SITE_DATA.parent.parent)} ({path.stat().st_size / 1024:.0f} KB)")


def _r(x, nd=4):
    return [round(float(v), nd) for v in x]


# --- win probability -------------------------------------------------------------------

def _team_lookup() -> dict[str, tuple[str, str]]:
    """game_id -> (home, away) abbreviations, from the 2016-19 shot data."""
    with zipfile.ZipFile(DATA / "shot-charts" / "shots.zip") as z:
        df = pd.read_csv(z.open("recent.csv"), header=None, usecols=[1, 22, 23]).drop_duplicates(1)
    return {f"00{gid}": (h, a) for gid, h, a in df.itertuples(index=False)}


def build_winprob() -> None:
    games = winprob.load_games()
    snaps = winprob.snapshots(games)
    train = snaps[snaps["season"].isin(winprob.TRAIN_SEASONS)]
    test = snaps[snaps["season"] == winprob.TEST_SEASON]
    table = winprob.fit(train)
    legacy = winprob.legacy_table()
    y = test["home_won"].to_numpy()
    preds = {
        "legacy": winprob.legacy_predict(legacy, test["t"], test["margin"], test["legacy_ball"]),
        "rebuilt": winprob.predict(table, test["t"], test["margin"], test["home_ball"]),
        "scoreclock": winprob.score_clock(test["t"], test["margin"]),
    }
    t = test["t"].to_numpy()
    phases = [
        ("Quarters 1-3", t > 720),
        ("4th, 12-5 min left", (t <= 720) & (t > 300)),
        ("Last 5 minutes", (t <= 300) & (t >= 0)),
        ("Last minute", (t <= 60) & (t >= 0)),
        ("Overtime", t < 0),
        ("Whole game", np.ones_like(t, bool)),
    ]
    brier = [{"phase": name, "n": int(m.sum()), **{k: round(winprob.brier(p[m], y[m]), 4) for k, p in preds.items()}} for name, m in phases]
    late = (t <= 300) & (t >= 0)
    calib = {k: winprob.calibration(p[late], y[late]) for k, p in preds.items()}

    # Possession accuracy: before every shot, did we think the shooter's team had the ball?
    poss = {"rebuilt": [0, 0], "legacy": [0, 0]}
    for path in winprob.pbp_files()[-1230:]:  # 2019-20 sample is enough
        events = json.loads(path.read_text())["PlayByPlay"]
        g = winprob.parse_game(path.stem, events)
        if g is None:
            continue
        ev_t = np.array([winprob._clock(e["PERIOD"], e["PCTIMESTRING"]) for e in events])
        for e, et in zip(events, ev_t):
            if e["EVENTMSGTYPE"] not in (1, 2):
                continue
            hd = e.get("HOMEDESCRIPTION") or ""
            shooter_home = "PTS" in hd or "MISS" in hd
            before = g.states[g.states["t"] > et]
            if before.empty:
                continue
            last = before.iloc[-1]
            for k, col in (("rebuilt", "home_ball"), ("legacy", "legacy_ball")):
                poss[k][0] += bool(last[col]) == shooter_home
                poss[k][1] += 1
        if poss["rebuilt"][1] > 60000:
            break

    teams = _team_lookup()
    test_games = [g for g in games if winprob.season_of(g.game_id) == winprob.TEST_SEASON]
    examples = []

    def curve(g):
        s = g.states
        return {
            "t": [int(v) for v in s["t"]],
            "margin": [int(v) for v in s["margin"]],
            "ball": [int(v) for v in s["home_ball"]],
            "legacy_ball": [int(v) for v in s["legacy_ball"]],
        }

    scored = []
    for g in test_games:
        p = winprob.predict(table, g.states["t"], g.states["margin"], g.states["home_ball"])
        winner_p = p if g.home_won else 1 - p
        scored.append((float(winner_p.min()), g, bool((g.states["t"] < 0).any())))
    picks = []
    comeback = min(scored, key=lambda x: x[0])
    picks.append(("Biggest comeback of 2018-19", comeback[1]))
    ot = [s for s in scored if s[2] and s[1] is not comeback[1]]
    if ot:
        longest = min(ot, key=lambda s: s[1].states["t"].min())[1]
        n_ot = int(np.ceil(-longest.states["t"].min() / winprob.OT_SECONDS))
        picks.append((f"Longest game: {n_ot} overtimes" if n_ot > 1 else "Overtime", longest))
    close = [s for s in scored if not s[2] and abs(s[1].final_margin) <= 2 and s[1] is not comeback[1]]
    if close:
        picks.append(("Decided at the buzzer", min(close, key=lambda s: s[0])[1]))
    blowout = max(scored, key=lambda s: abs(s[1].final_margin))
    picks.append(("Wire-to-wire blowout", blowout[1]))
    for label, g in picks:
        home, away = teams.get(g.game_id, ("Home", "Away"))
        examples.append({"label": label, "id": g.game_id, "home": home, "away": away,
                         "final_margin": g.final_margin, **curve(g)})

    def tab(df):
        return {"t": [int(v) for v in df["t"]], "b0": _r(df["b0"]), "bm": _r(df["b_margin"]), "bb": _r(df["b_ball"])}

    _write("winprob", {
        "train": list(winprob.TRAIN_SEASONS), "test": winprob.TEST_SEASON,
        "games": {"train": int(train["game_id"].nunique()), "test": int(test["game_id"].nunique())},
        "legacy": tab(legacy), "rebuilt": tab(table), "brier": brier, "calibration": calib,
        "possession": {k: round(a / n, 4) for k, (a, n) in poss.items()}, "possession_n": poss["rebuilt"][1],
        "examples": examples,
    })


# --- shot charts -----------------------------------------------------------------------

ARCHETYPES = {
    "rim": ("Rim runners", "Almost everything at the rim: lob finishers, rollers, putbacks."),
    "post": ("Paint bigs", "Rim and short paint shots, a little mid-range, almost no threes."),
    "mid": ("Mid-range creators", "Shots from everywhere, with the biggest share from mid-range."),
    "rim3": ("Rim & three", "Drive or shoot the three. The Moreyball diet."),
    "three": ("Three-point specialists", "Over half their shots from deep."),
}


def _name_clusters(centres: pd.DataFrame) -> dict[int, str]:
    c = centres.copy()
    c["threes"] = c[["corner3", "wing3", "top3"]].sum(axis=1)
    c["mids"] = c[["mid_baseline", "mid_wing", "mid_top"]].sum(axis=1)
    left = set(c.index)
    names = {}
    for key, col in (("rim", "rim"), ("three", "threes"), ("mid", "mids")):
        i = c.loc[list(left), col].idxmax()
        names[i] = key
        left.remove(i)
    a, b = sorted(left, key=lambda i: c.loc[i, "threes"])
    names[a], names[b] = "post", "rim3"
    return names


def _hexbin(x, y, size=12.0, max_y=320.0):
    """Pointy-top hexagon bins in shot-chart units (tenths of a foot)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    keep = (y <= max_y) & (np.abs(x) <= 250)
    x, y = x[keep], y[keep]
    q = (np.sqrt(3) / 3 * x - y / 3) / size
    r = (2 / 3 * y) / size
    # cube round
    cx, cz = q, r
    cy = -cx - cz
    rx, ry, rz = np.round(cx), np.round(cy), np.round(cz)
    dx, dy, dz = np.abs(rx - cx), np.abs(ry - cy), np.abs(rz - cz)
    fix_x = (dx > dy) & (dx > dz)
    fix_y = ~fix_x & (dy > dz)
    rx = np.where(fix_x, -ry - rz, rx)
    rz = np.where(~fix_x & ~fix_y, -rx - ry, rz)
    keys, counts = np.unique(np.column_stack([rx, rz]).astype(int), axis=0, return_counts=True)
    share = counts / len(x)
    keep = share >= 0.0004
    return [[int(a), int(b), round(float(s), 5)] for (a, b), s in zip(keys[keep], share[keep])]


def build_shotcharts() -> None:
    eras = {era: shotcharts.load_shots(era) for era in shotcharts.ERAS}
    prof = pd.concat([shotcharts.profiles(s) for s in eras.values()], ignore_index=True)
    fit_prof = prof[prof["era"] == shotcharts.FIT_ERA]
    model = shotcharts.fit(fit_prof)
    zones = list(shotcharts.ZONES)
    prof["cluster"] = model.predict(prof[zones].to_numpy())
    centres = pd.DataFrame(model.cluster_centers_, columns=zones)
    keys = _name_clusters(centres)
    order = ["rim", "post", "mid", "rim3", "three"]
    remap = {old: order.index(k) for old, k in keys.items()}
    prof["cluster"] = prof["cluster"].map(remap)

    clusters = []
    for old, key in sorted(keys.items(), key=lambda kv: order.index(kv[1])):
        cid = order.index(key)
        sub = prof[prof["cluster"] == cid]
        recent = eras[shotcharts.FIT_ERA]
        ids = set(zip(sub.loc[sub["era"] == shotcharts.FIT_ERA, "player_id"], sub.loc[sub["era"] == shotcharts.FIT_ERA, "season"]))
        mask = pd.Series(list(zip(recent["player_id"], recent["season"])), index=recent.index).isin(ids)
        name, blurb = ARCHETYPES[key]
        clusters.append({
            "id": cid, "key": key, "name": name, "blurb": blurb,
            "centre": _r(centres.loc[old, zones], 4),
            "efg": {era: round(float(np.average(g["efg"], weights=g["fga"])), 4) for era, g in sub.groupby("era")},
            "hex": _hexbin(recent.loc[mask, "x"], recent.loc[mask, "y"]),
            "examples": {era: [f"{p} ({s})" for p, s in zip(g.nlargest(6, "fga")["player"], g.nlargest(6, "fga")["season"])]
                         for era, g in sub.groupby("era")},
        })

    share = pd.crosstab(prof["era"], prof["cluster"], normalize="index")
    league = {era: {z: round(float(v), 4) for z, v in s["zone"].value_counts(normalize=True).reindex(zones, fill_value=0).items()}
              for era, s in eras.items()}
    players = [
        [r.player, r.season, r.team, int(r.cluster), int(r.fga), round(float(r.efg), 3), *[round(float(getattr(r, z)), 3) for z in zones]]
        for r in prof.sort_values(["season", "fga"], ascending=[True, False]).itertuples()
    ]
    _write("shotcharts", {
        "zones": [{"key": z, "label": shotcharts.ZONES[z]} for z in zones],
        "eras": list(shotcharts.ERAS), "fit_era": shotcharts.FIT_ERA, "min_fga": shotcharts.MIN_FGA,
        "clusters": clusters,
        "era_share": {era: [round(float(share.loc[era].get(c, 0)), 4) for c in range(len(order))] for era in shotcharts.ERAS},
        "league_zones": league,
        "elbow": shotcharts.elbow(fit_prof),
        "players": players,
        "counts": {era: int((prof["era"] == era).sum()) for era in shotcharts.ERAS},
    })


# --- last pass -------------------------------------------------------------------------

def build_lastpass() -> None:
    d = lastpass.load()
    old = lastpass.load_2020()
    passers = sorted(d["passer"].unique())
    pidx = {p: i for i, p in enumerate(passers)}
    teams = sorted(d["team"].unique())
    tidx = {t: i for i, t in enumerate(teams)}
    zidx = {z: i for i, z in enumerate(lastpass.ZONES)}
    pos = {"G": 0, "F": 1, "C": 2}
    cols = {
        "px": _r(d["passer_x"], 1), "py": _r(d["passer_y"], 1),
        "sx": _r(d["shooter_x"], 1), "sy": _r(d["shooter_y"], 1),
        "zone": [zidx[z] for z in d["shot_zone"]],
        "made": [int(v) for v in d["made"]],
        "ast": [int(v) for v in d["assisted"]],
        "touch": _r(d["touch"], 1),
        "passer": [pidx[p] for p in d["passer"]],
        "team": [tidx[t] for t in d["team"]],
        "pos": [pos.get(p, -1) if isinstance(p, str) else -1 for p in d["passer_pos"]],
    }
    makes = d[d["made"] == 1]
    _write("lastpass", {
        "zones": [{"key": z, "label": lastpass.ZONE_LABELS[z]} for z in lastpass.ZONES],
        "passers": passers, "teams": teams, "rows": cols,
        "games": int(d["game_id"].nunique()),
        "old_n": int(len(old)),
        "assist_match": lastpass.assist_agreement(d),
        "backcourt": round(float((d["passer_x"] > 47).mean()), 4),
        "assisted_share": round(float(makes["assisted"].mean()), 4),
        "catch_shoot": {
            "fast": round(float(d.loc[d["touch"] < 1, "made"].mean()), 4),
            "slow": round(float(d.loc[d["touch"] >= 2, "made"].mean()), 4),
        },
        "zone_rates": {z: round(float(g["made"].mean()), 4) for z, g in d.groupby("shot_zone")},
    })


# --- shot model ------------------------------------------------------------------------

def build_shotmodel() -> None:
    from sklearn.metrics import log_loss, roc_auc_score

    raw = pd.read_csv(DATA / "shot-model" / "shots-2015-16.csv", dtype={"game_id": str})
    df = shotmodel.load()
    tr, te = shotmodel.split(df)
    model = shotmodel.train(tr)
    feats = list(shotmodel.FEATURES)
    p = model.predict_proba(te[feats])[:, 1]
    base = np.full(len(te), tr["made"].mean())
    sv = shotmodel.shap_values(model, te)
    importance = {f: round(float(v), 4) for f, v in zip(feats, np.abs(sv[:, :-1]).mean(0))}

    rng = np.random.default_rng(0)
    sample = rng.choice(len(te), min(1500, len(te)), replace=False)
    beeswarm = {f: {"x": _r(te[f].to_numpy()[sample], 3), "shap": _r(sv[sample, i], 4)} for i, f in enumerate(feats)}

    edges = {
        "defender_dist": np.arange(0, 12.1, 1.0),
        "closeout": np.arange(-4, 12.1, 2.0),
        "shot_dist": np.arange(16, 30.1, 1.0),
        "height_diff": np.arange(-12, 12.1, 3.0),
        "fg3_pct": np.array([0.28, 0.32, 0.34, 0.35, 0.36, 0.37, 0.38, 0.40, 0.44]),
    }
    dependence = {}
    for i, f in enumerate(feats):
        e = edges[f]
        cut = pd.cut(df[f], e)
        g = df.groupby(cut, observed=False)["made"].agg(["mean", "size"])
        mids = (e[:-1] + e[1:]) / 2
        dependence[f] = {"x": _r(mids, 3), "rate": [round(float(m), 4) if n >= 50 else None for m, n in zip(g["mean"], g["size"])],
                         "n": [int(n) for n in g["size"]]}

    trees = [json.loads(t) for t in model.get_booster().get_dump(dump_format="json")]
    base_margin = _base_margin(model, te[feats], trees)
    medians = {f: round(float(df[f].median()), 3) for f in feats}
    ranges = {f: [round(float(df[f].quantile(0.02)), 2), round(float(df[f].quantile(0.98)), 2)] for f in feats}
    within = ((raw["shot_dist"] - raw["logged_dist"]).abs() <= 3)[raw["logged_dist"] > 0].mean()
    poster = pd.read_csv(DATA / "shot-model" / "shots-2015-16-poster.csv")
    bins = [0, 3, 6, 10, 14, 18, 22, 24, 26, 28, 32]

    def by_distance(frame):
        g = frame.groupby(pd.cut(frame["shot_dist"], bins), observed=False)["made"].agg(["mean", "size"])
        return [round(float(m), 4) if n >= 100 else None for m, n in zip(g["mean"], g["size"])]

    def by_defender(frame):
        e = [0, 2, 3, 4, 5, 6, 8, 12]
        j = frame[(frame["shot_dist"] >= 16) & (frame["shot_dist"] <= 30)]
        g = j.groupby(pd.cut(j["defender_dist"], e), observed=False)["made"].agg(["mean", "size"])
        return [round(float(m), 4) if n >= 100 else None for m, n in zip(g["mean"], g["size"])]

    rebuild = {
        "distance_bins": bins, "poster_by_distance": by_distance(poster), "rebuilt_by_distance": by_distance(raw),
        "defender_bins": [0, 2, 3, 4, 5, 6, 8, 12], "poster_by_defender": by_defender(poster), "rebuilt_by_defender": by_defender(raw),
        "poster_n": int(len(poster)),
    }
    _write("shotmodel", {
        "n_all": int(len(raw)), "n": int(len(df)), "n_games": int(raw["game_id"].nunique()),
        "make_rate": round(float(df["made"].mean()), 4),
        "auc": round(float(roc_auc_score(te["made"], p)), 4),
        "logloss": round(float(log_loss(te["made"], p)), 4), "logloss_base": round(float(log_loss(te["made"], base)), 4),
        "distance_agreement": round(float(within), 4), "rebuild": rebuild,
        "features": [{"key": f, "label": shotmodel.FEATURES[f], "importance": importance[f], "median": medians[f], "range": ranges[f]} for f in feats],
        "beeswarm": beeswarm, "dependence": dependence,
        "model": {"base_margin": round(base_margin, 6), "trees": trees},
    })


# --- tracking demo ---------------------------------------------------------------------

def build_tracking(game_id: str = "0021500001") -> None:
    """One possession from the season opener, for the animated court."""
    from .tracking.core import Moments, load_game

    names = {int(k): v for k, v in json.loads((DATA / "players.json").read_text())["names"].items()}
    pbp = next(p for p in winprob.pbp_files() if p.stem == game_id)
    events = json.loads(pbp.read_text())["PlayByPlay"]
    m = Moments(load_game(game_id))
    plays = []
    for e in events:
        if e["EVENTMSGTYPE"] != 1:
            continue
        desc = e.get("HOMEDESCRIPTION") or e.get("VISITORDESCRIPTION") or ""
        if "3PT" not in desc or "AST" not in desc:
            continue
        mins, secs = e["PCTIMESTRING"].split(":")
        logged = winprob._clock(e["PERIOD"], e["PCTIMESTRING"])
        try:
            i = m.release(logged)
        except ValueError:
            continue
        slot = m.handler(i)
        if names.get(int(m.player_id[i, slot]), "~").split(" ")[-1] not in desc:
            continue
        plays.append((e, i, slot, desc))
    e, i, slot, desc = plays[0]
    legacy_i = _legacy_release(m, winprob._clock(e["PERIOD"], e["PCTIMESTRING"]))
    idx = m.window(m.t[i] + 7.0, m.t[i] - 2.0)
    idx = idx[::2]  # 12.5 fps is plenty
    d_slot, _ = m.nearest_opponent(i, slot)
    ids = [int(v) for v in m.player_id[idx[0]]]
    teams = [int(v) for v in m.team_id[idx[0]]]
    _write("tracking", {
        "game": game_id, "description": desc, "period": int(e["PERIOD"]), "clock": e["PCTIMESTRING"],
        "release": float(m.t[i]), "legacy_release": float(m.t[legacy_i]), "shooter": int(m.player_id[i, slot]), "defender": int(m.player_id[i, d_slot]),
        "players": [{"id": pid, "name": names.get(pid, str(pid)), "team": t} for pid, t in zip(ids, teams)],
        "t": _r(m.t[idx], 2),
        "ball": [[round(float(a), 2) for a in row] for row in m.ball[idx]],
        "xy": [[[round(float(a), 2) for a in p] for p in frame] for frame in m.xy[idx]],
    })


def _eval_tree(node, row):
    while "leaf" not in node:
        v = row[node["split"]]
        nxt = node["yes"] if np.float32(v) < np.float32(node["split_condition"]) else node["no"]
        node = next(c for c in node["children"] if c["nodeid"] == nxt)
    return node["leaf"]


def _base_margin(model, X: pd.DataFrame, trees) -> float:
    """The constant the JSON trees are added to, checked on a few rows."""
    margins = model.predict(X.iloc[:20], output_margin=True)
    sums = [sum(_eval_tree(t, row) for t in trees) for _, row in X.iloc[:20].iterrows()]
    base = np.array(margins) - np.array(sums)
    assert np.ptp(base) < 1e-4, "tree dump doesn't reproduce the model"
    return float(base.mean())


def _legacy_release(m, around: float) -> int:
    """The 2020 detector: smoothed acceleration minimum, with its window indexed from the wrong end."""
    idx = m.window(around + 5, around - 5)
    h = m.ball[idx, 2]
    half, order, dt = 10, 3, 1 / 25

    def savgol(deriv):
        offsets = np.arange(-half, half + 1) * dt
        coeffs = np.linalg.pinv(np.vander(offsets, order + 1, increasing=True))[deriv] * (2 if deriv == 2 else 1)
        out = np.zeros(len(h))
        for k in range(half, len(h) - half):
            out[k] = coeffs @ h[k - half : k + half + 1]
        return out

    pos, acc = savgol(0), savgol(2)
    peak = int(np.argmax(pos))
    window = acc[max(0, peak - 25) : peak]
    return int(idx[peak - int(np.argmin(window))])


BUILDERS = {
    "winprob": build_winprob, "shotcharts": build_shotcharts, "lastpass": build_lastpass,
    "shotmodel": build_shotmodel, "tracking": build_tracking,
}


def main() -> None:
    names = sys.argv[1:] or list(BUILDERS)
    for n in names:
        BUILDERS[n]()


if __name__ == "__main__":
    main()
