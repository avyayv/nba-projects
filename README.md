# nba-projects

Five NBA analytics projects from 2019–20, originally written up on analyzeball.com,
rebuilt in 2026: the bugs found and fixed, the notebooks replaced by small tested
modules, and every result shown on an interactive site in [`site/`](site).

| Project | Module | Page |
|---|---|---|
| **Elam ending odds** (Mar 2020): who wins a first-to-N game from any score. Exact, not simulated. | [`elam.py`](src/nbaprojects/elam.py) | [`elam.html`](site/elam.html) |
| **In-game win probability** (Jun 2020, for [py_ball](https://github.com/basketballrelativity/py_ball)): a logistic regression per 3 s of clock on lead and possession. | [`winprob.py`](src/nbaprojects/winprob.py) | [`win-probability.html`](site/win-probability.html) |
| **Shot profile archetypes** (Dec 2019): k-means on where each player-season's shots come from, across 1999–02, 2008–11 and 2016–19. | [`shotcharts.py`](src/nbaprojects/shotcharts.py) | [`shot-charts.html`](site/shot-charts.html) |
| **The last pass** (Jul 2020): where the pass before every shot came from, from 2015-16 SportVU tracking. | [`lastpass.py`](src/nbaprojects/lastpass.py) | [`last-pass.html`](site/last-pass.html) |
| **Jump shot model** ([CMSAC 2020 poster](http://www.stat.cmu.edu/cmsac/poster2020/posters/Varadarajan-NBAShotProb.pdf)): XGBoost + SHAP on defender distance, closeout, shot distance and shooter. | [`shotmodel.py`](src/nbaprojects/shotmodel.py) | [`shot-model.html`](site/shot-model.html) |

[`tracking/`](src/nbaprojects/tracking) holds the SportVU helpers (finding the release,
the ball handler, the nearest defender) that the last two share.

## What changed

Each module's docstring lists what was wrong in the original. In short:

- **Win probability:** possession was read from which side of the box score had text,
  which was right 51% of the time (now 98%); overtime overwrote the last five minutes
  of regulation's training data; and it was evaluated on a season it trained on.
  Fixed, the last-minute Brier score falls from 0.053 to 0.044 on 2018-19.
- **Shot charts:** zones were matched by substring (`'C' in "Left Side Center(LC)"`),
  so most shots counted in two or three features. Exact zones, 200+ attempt minimum.
- **Shot model:** the release detector counted its index from the wrong end of its
  window, the right-hand hoop was 3.75 ft out of place, and a filter mask was applied
  to the wrong table. The shot dataset was rebuilt from the raw tracking.
- **Elam ending:** 100,000 simulations per question replaced by an exact solve; the
  three-point chart compared teams on two different sets of assumptions.
- **Last pass:** the 2020 pipeline used the broken shot detector, stopped at the
  shooter's first touch instead of their last, and counted steals and rebounds as
  passes. Rewritten and re-run: 65,301 passes (was 26,007), and when an assist was
  credited the tracked passer is the credited player 90% of the time.
- **Shot model 3P%** now leaves out the shot being predicted.

## Running it

```sh
uv sync --extra fetch
uv run pytest
uv run python -m nbaprojects.elam 4 8            # Elam odds from any score
uv run python -m nbaprojects.winprob             # fit and evaluate win probability
uv run python -m nbaprojects.shotcharts          # cluster shot profiles
uv run python -m nbaprojects.shotmodel           # fit the shot model
uv run python -m nbaprojects.lastpass            # summarise the last-pass data
uv run python -m nbaprojects.build               # regenerate site/data/*.json
python3 -m http.server -d site                   # view the site
```

Play-by-play (68 MB) and, for `shotmodel --rebuild` and `lastpass --rebuild`, the
2015-16 tracking data (~6 GB, 632 games) are downloaded on first use from
[avyayv/nba-data](https://github.com/avyayv/nba-data) into `data/cache/` (gitignored).
With a local clone of nba-data, set `NBA_DATA_DIR=../nba-data` to read it instead.

`nbaprojects.tracking.plot.animate()` draws an animated court for any stretch of a game
(`uv sync --extra plots`).

## Data in this repo

| Path | What |
|---|---|
| `data/shot-charts/shots.zip` | Every shot (stats.nba.com `shotchartdetail`) for 1999–02, 2008–11 and 2016–19 |
| `data/shot-charts/player-stats-*.zip` | Season player stats from the 2019 scrape (unused by the rebuild, kept for reference) |
| `data/win-probability/model-2020.pickle` | The original py_ball model (scikit-learn 0.20), loaded for comparison |
| `data/last-pass/passes-2015-16.csv` | Every last pass before a shot, re-extracted by `lastpass.build_dataset()` |
| `data/last-pass/2020/` | The 2020 pass extraction's output, kept to compare against |
| `data/shot-model/shots-2015-16.csv` | Shots re-extracted from tracking by `shotmodel.build_dataset()` |
| `data/shot-model/shots-2015-16-poster.csv` | The poster's original shot table, kept to compare against |
| `data/shot-model/players-2015-16.csv` | Heights and shooting for 2015-16 players |
| `data/players.json` | Player ids to names, and guard/forward/center lists |
| `data/teams.json` | Team ids to abbreviations |

## History

The six original repos (NBAClusteringShotCharts, NBAWinProbability,
NBAElamEndingWinProbability, NBAMappedAssists, NBAShotDeterminantsTrain and
NBAPlayerTrackingHelp) were merged here with their full histories, then rebuilt. To see
one project's commits from before the merge:

```sh
git log --oneline "$(git log --format=%H --grep='into shot-charts/' -1)^2"
```

The original notebooks are in the history at the commit before the rebuild.
