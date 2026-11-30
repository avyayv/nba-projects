# nba-projects

NBA analytics projects from 2020–21, most written up on analyzeball.com. Each folder was
its own repo; they were merged here with their full commit histories.

| Folder | What it is | Write-up |
|---|---|---|
| [`shot-charts/`](shot-charts) | K-means clustering of NBA shot charts, and how players move between clusters over time | [Clustering NBA shot charts](https://analyzeball.com/2019/12/24/clustering-nba-shot-charts-part-2/) |
| [`win-probability/`](win-probability) | Logistic-regression in-game win probability for the [py_ball](https://github.com/basketballrelativity/py_ball) package | |
| [`elam-ending/`](elam-ending) | Win probability under the Elam ending: `python winp.py scoreX scoreY` | [Elam ending analytics](https://analyzeball.com/2020/03/15/elam-ending-analytics/) |
| [`mapped-assists/`](mapped-assists) | Where assists come from, from SportVU tracking data, as court heatmaps | [Where do assists come from?](https://analyzeball.com/2020/07/05/where-do-assists-come-from-part-2/) |
| [`shot-determinants/`](shot-determinants) | XGBoost shot make/miss model on tracking features (defender distance, height gap), and its interpretation | [CMSAC 2020 poster](http://www.stat.cmu.edu/cmsac/poster2020/posters/Varadarajan-NBAShotProb.pdf) |
| [`tracking/`](tracking) | Small package for SportVU tracking data: true shot times, ball handler and defender, animated court plots | |

The raw tracking and play-by-play data behind `shot-determinants/` (about 6 GB) stays in
its own repo, [NBAShotDeterminantsData](https://github.com/avyayv/NBAShotDeterminantsData).

## History

Each project's commits are intact. To see one project's history from before the merge:

```sh
git log --oneline "$(git log --format=%H --grep='into shot-charts/' -1)^2"
```
