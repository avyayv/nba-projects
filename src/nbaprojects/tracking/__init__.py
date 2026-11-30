"""Helpers for the 2015-16 SportVU tracking data.

The tracking files (one CSV per game, from sealneaward/nba-movement-data, re-hosted in
avyayv/nba-data) have one row per entity per moment, 25 moments a second:

    team_id, player_id, x_loc, y_loc, radius, game_clock, shot_clock, quarter, game_id, event_id

The ball is ``player_id == -1`` and its ``radius`` is its height in feet. Coordinates are
in feet on a 94 x 50 court with the hoops at x = 5.25 and x = 88.75.

    from nbaprojects import tracking
    game = tracking.load_game("0021500001")          # downloads and caches one game
    t = tracking.release_time(game, around=2700)     # when a shot logged near 2700 s left really left the hand
    handler, defender = tracking.ball_handler(game, t)
"""

from .core import (
    HOOPS,
    ball_handler,
    distance_to_hoop,
    game_seconds_left,
    load_game,
    moments,
    release_time,
)

__all__ = [
    "HOOPS",
    "ball_handler",
    "distance_to_hoop",
    "game_seconds_left",
    "load_game",
    "moments",
    "release_time",
]
