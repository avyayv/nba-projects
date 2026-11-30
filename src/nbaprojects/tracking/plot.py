"""Animated court for a stretch of tracking data (needs the ``plots`` extra: plotly).

    from nbaprojects import tracking
    from nbaprojects.tracking.plot import animate
    game = tracking.load_game("0021500001")
    animate(game, start=2850, end=2840).show()     # seconds left in regulation

Ported from the 2020 ``player_tracking_help`` package, which drew players over a
bundled court image; this draws the court as lines, labels players by name, and
shades the ball by height.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..paths import DATA
from .core import BALL, HOOPS, moments


def _court_shapes() -> list[dict]:
    line = {"color": "#b9ad99", "width": 1.5}
    shapes = [
        {"type": "rect", "x0": 0, "y0": 0, "x1": 94, "y1": 50, "line": line},
        {"type": "line", "x0": 47, "y0": 0, "x1": 47, "y1": 50, "line": line},
        {"type": "circle", "x0": 41, "y0": 19, "x1": 53, "y1": 31, "line": line},
    ]
    corner = np.sqrt(23.75**2 - 22**2)
    for hx, base, d in ((HOOPS[0][0], 0, 1), (HOOPS[1][0], 94, -1)):
        shapes.append({"type": "rect", "x0": min(base, base + 19 * d), "x1": max(base, base + 19 * d), "y0": 17, "y1": 33, "line": line})
        shapes.append({"type": "circle", "x0": hx - 0.75, "x1": hx + 0.75, "y0": 24.25, "y1": 25.75, "line": line})
        theta = np.linspace(-np.arcsin(22 / 23.75), np.arcsin(22 / 23.75), 40)
        xs = hx + d * 23.75 * np.cos(theta)
        ys = 25 + 23.75 * np.sin(theta)
        path = f"M {base} 3 L {hx + d * corner} 3 " + " ".join(f"L {x:.2f} {y:.2f}" for x, y in zip(xs, ys)) + f" L {base} 47"
        shapes.append({"type": "path", "path": path, "line": line})
    return shapes


def animate(game: pd.DataFrame, start: float, end: float, fps: int = 25):
    """A plotly figure animating every moment with ``end < t <= start``."""
    import plotly.graph_objects as go

    names = {int(k): v for k, v in json.loads((DATA / "players.json").read_text())["names"].items()}
    win = moments(game, start, end)
    teams = sorted(t for t in win["team_id"].unique() if t != -1)
    colors = {teams[0]: "#257de0", teams[1]: "#f47230"} if len(teams) == 2 else {}
    frames = []
    for t, now in win.groupby("t", sort=False):
        ball = now[now["player_id"] == BALL]
        players = now[now["player_id"] != BALL]
        data = [
            go.Scatter(x=players["x_loc"], y=players["y_loc"], mode="markers+text",
                       marker={"size": 14, "color": [colors.get(tm, "#888") for tm in players["team_id"]]},
                       text=[names.get(int(p), str(p)).split(" ")[-1] for p in players["player_id"]],
                       textposition="top center", hoverinfo="text"),
            go.Scatter(x=ball["x_loc"], y=ball["y_loc"], mode="markers",
                       marker={"size": 8 + ball["radius"], "color": "#d4621b", "line": {"width": 1, "color": "white"}},
                       hovertext=[f"ball {h:.1f} ft" for h in ball["radius"]], hoverinfo="text"),
        ]
        frames.append(go.Frame(data=data, name=f"{t:.2f}"))
    if not frames:
        raise ValueError("no tracking data in that window")
    fig = go.Figure(
        data=frames[0].data, frames=frames,
        layout=go.Layout(
            xaxis={"range": [-1, 95], "visible": False}, yaxis={"range": [-1, 51], "visible": False, "scaleanchor": "x"},
            shapes=_court_shapes(), template="plotly_white", showlegend=False, height=520,
            updatemenus=[{"type": "buttons", "buttons": [{"label": "Play", "method": "animate",
                          "args": [None, {"frame": {"duration": 1000 / fps, "redraw": False}, "fromcurrent": True, "transition": {"duration": 0}}]}]}],
        ),
    )
    return fig
