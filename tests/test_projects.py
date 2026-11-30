import numpy as np
import pandas as pd
import pytest

from nbaprojects import elam, shotcharts, winprob
from nbaprojects.tracking.core import BALL, Moments, game_seconds_left, release_time


# --- elam -------------------------------------------------------------------------------

def test_elam_exact_matches_simulation():
    exact = elam.win_probability(4, 8)
    sim = elam.simulate(4, 8, n=20_000, seed=1)
    assert abs(exact - sim) < 0.01


def test_elam_boundaries():
    # One point from winning with the ball: you win unless you miss and they then win.
    p = elam.win_probability(10, 0)
    assert p > 0.9
    # Probabilities are monotone in your own score.
    t = elam.win_table(11)
    assert np.all(np.diff(t, axis=0) >= -1e-12)
    assert np.all(np.diff(t, axis=1) <= 1e-12)


def test_elam_rejects_bad_input():
    with pytest.raises(ValueError):
        elam.win_probability(11, 3)
    with pytest.raises(ValueError):
        elam.shot_mix(1.5)


# --- win probability --------------------------------------------------------------------

def ev(etype, period, clock, home=None, visitor=None, score=None, margin=None):
    return {"EVENTMSGTYPE": etype, "PERIOD": period, "PCTIMESTRING": clock, "HOMEDESCRIPTION": home,
            "VISITORDESCRIPTION": visitor, "SCORE": score, "SCOREMARGIN": margin}


def game_events():
    events = [ev(12, 1, "12:00"), ev(10, 1, "12:00", home="Jump Ball")]
    events += [ev(1, 1, "11:40", home="Smith 2' Layup (2 PTS)", score="0 - 2", margin="2")]
    events += [ev(2, 1, "11:20", visitor="MISS Jones 20' Jump Shot")]
    events += [ev(4, 1, "11:18", home="Smith REBOUND (Off:0 Def:1)")]
    events += [ev(5, 1, "11:00", home="Smith Bad Pass Turnover (P1.T1)", visitor="Jones STEAL (1 STL)")]
    events += [ev(1, 4, "0:01", visitor="Jones 3PT Jump Shot (3 PTS)", score="5 - 4", margin="-1")] * 49
    return events


def test_possession_follows_events():
    g = winprob.parse_game("0021800001", game_events())
    s = g.states.set_index("t")
    assert not g.home_won
    # After the home make (11:40), the away team has the ball; after the away miss, still away
    # until the home rebound at 11:18; after the home turnover at 11:00, away again.
    assert not s.loc[2856, "home_ball"]  # 11:36
    assert s.loc[2832, "home_ball"]  # 11:12
    assert not s.loc[2808, "home_ball"]  # 10:48
    # The 2020 heuristic gets the first of these wrong: home "has the ball" after scoring.
    assert s.loc[2856, "legacy_ball"]


def test_slice_key_separates_overtime():
    keys = winprob.slice_key(np.array([2880, 0, -1, -299, -300, -301]))
    assert list(keys) == [2880, 0, -300, -2, -1, -300]


def test_legacy_model_loads():
    table = winprob.legacy_table()
    assert len(table) == 961 and table["t"].min() == 0 and table["t"].max() == 2880


# --- shot charts ------------------------------------------------------------------------

def test_zones_match_exactly():
    basic = pd.Series(["Mid-Range", "Mid-Range", "Mid-Range", "Above the Break 3", "Right Corner 3", "Restricted Area"])
    area = pd.Series(["Right Side Center(RC)", "Center(C)", "Left Side(L)", "Left Side Center(LC)", "Right Side(R)", "Center(C)"])
    assert list(shotcharts.zone_of(basic, area)) == ["mid_wing", "mid_top", "mid_baseline", "wing3", "corner3", "rim"]


# --- tracking ---------------------------------------------------------------------------

def synthetic_shot():
    """A player holds the ball at chest height, then shoots: release at t = 700.0."""
    rows = []
    times = np.round(np.arange(702.0, 698.0, -0.04), 2)
    for t in times:
        dt = 700.0 - t  # seconds since release (negative before)
        if dt <= 0:
            bx, by, bz = 20.0, 25.0, 4.0
        else:
            bx, by, bz = 20.0 - 6 * dt, 25.0, 7.0 + 20 * dt - 16 * dt**2
        rows.append((-1, BALL, bx, by, bz, t))
        rows.append((1, 101, 20.0, 25.0, 0.0, t))  # shooter stands still
        rows.append((2, 201, 22.0, 26.0, 0.0, t))  # defender
        for k in range(4):
            rows.append((1, 102 + k, 30.0 + k, 10.0, 0.0, t))
            rows.append((2, 202 + k, 31.0 + k, 40.0, 0.0, t))
    df = pd.DataFrame(rows, columns=["team_id", "player_id", "x_loc", "y_loc", "radius", "game_clock"])
    df["quarter"] = 4
    df["t"] = game_seconds_left(df["quarter"], df["game_clock"])
    return df


def test_release_time_finds_last_moment_in_hand():
    g = synthetic_shot()
    # The ball is still within reach for a moment after it leaves the hand.
    assert release_time(g, around=700.5) == pytest.approx(700.0, abs=0.15)
    m = Moments(g)
    i = m.release(700.5)
    assert m.t[i] == pytest.approx(700.0, abs=0.15)
    slot = m.handler(i)
    assert m.player_id[i, slot] == 101
    d_slot, dist = m.nearest_opponent(i, slot)
    assert m.player_id[i, d_slot] == 201 and dist == pytest.approx(np.hypot(2, 1))


# --- last pass --------------------------------------------------------------------------

def test_shot_zones_from_spot_and_call():
    from nbaprojects.lastpass import zone

    assert zone(6.0, 1.5, three=True) == "Corner3"
    assert zone(28.0, 25.0, three=True) == "AboveTheBreak3"
    assert zone(8.0, 27.0, three=False) == "Paint"
    assert zone(8.0, 40.0, three=False) == "Corner2"
    assert zone(22.0, 30.0, three=False) == "Midrange2"


def pass_then_shot():
    """Teammate 102 holds the ball, passes to 101, who holds it 1 s and shoots at t = 700."""
    rows = []
    for t in np.round(np.arange(704.0, 698.0, -0.04), 2):
        if t > 702.0:  # 102 holding at (30, 10)
            bx, by, bz = 30.0, 10.0, 4.0
        elif t > 701.0:  # in flight to 101 at (20, 25)
            f = (702.0 - t) / 1.0
            bx, by, bz = 30.0 - 10 * f, 10.0 + 15 * f, 6.0
        elif t > 700.0:  # 101 holding
            bx, by, bz = 20.0, 25.0, 4.0
        else:  # shot
            dt = 700.0 - t
            bx, by, bz = 20.0 - 6 * dt, 25.0, 7.0 + 20 * dt - 16 * dt**2
        rows.append((-1, BALL, bx, by, bz, t))
        rows.append((1, 101, 20.0, 25.0, 0.0, t))
        rows.append((1, 102, 30.0, 10.0, 0.0, t))
        for k in range(3):
            rows.append((1, 103 + k, 40.0 + k, 40.0, 0.0, t))
        for k in range(5):
            rows.append((2, 201 + k, 22.0 + 2 * k, 27.0, 0.0, t))
    df = pd.DataFrame(rows, columns=["team_id", "player_id", "x_loc", "y_loc", "radius", "game_clock"])
    df["quarter"] = 4
    df["t"] = game_seconds_left(df["quarter"], df["game_clock"])
    return df


def test_find_pass_walks_back_to_the_teammate():
    from nbaprojects.lastpass import find_pass

    m = Moments(pass_then_shot())
    r = m.release(700.5)
    p = find_pass(m, r, 101)
    assert p["passer_id"] == 102
    # The ball counts as caught once it is within reach, a frame or few before the hands.
    assert m.t[p["catch_i"]] - m.t[r] == pytest.approx(1.0, abs=0.25)
    assert tuple(p["passer_xy"]) == (30.0, 10.0)
