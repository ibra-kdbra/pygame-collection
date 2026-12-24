"""Marble Garden, played through by made-up players (``tools/marble_garden_playtest.py``): the limits let beginners get home, the
stars ask for more than getting there, and no time is better than it should be."""

import importlib.util
from pathlib import Path

import pytest

from arcadium.games.marble_tilt import game as mg
from arcadium.games.marble_tilt.levels import COURSES
from arcadium.games.marble_tilt.physics import FALL_PENALTY, GEM_BONUS, centre

from .test_marble_garden_feel import _play
from .test_marble_garden_interface import _put


@pytest.fixture(scope="module")
def players():
    spec = importlib.util.spec_from_file_location("marble_garden_playtest", Path(__file__).parents[1] / "tools" / "marble_garden_playtest.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    yield tool
    tool.close()


@pytest.mark.parametrize("i", range(len(COURSES)))
def test_every_star_can_be_had_and_none_comes_by_itself(players, i):
    """A practised player wins all three without a fall. A beginner gets home more often than not, but seldom with all of them."""
    good = [players.play("expert", i, seed) for seed in range(3)]
    assert any(r["stars"] == 3 and not r["falls"] for r in good)
    first = [players.play("novice", i, seed) for seed in range(6)]
    assert sum(r["won"] for r in first) >= 3
    assert sum(r["stars"] == 3 for r in first) <= 4


def test_the_same_player_plays_the_same_run_again(players):
    a, b = (players.play("average", 5, 3) for _ in range(2))
    assert a == b and a != players.play("average", 5, 4)


def test_a_limit_leaves_more_than_the_star_does():
    for c in COURSES:
        assert 0.4 * c.time_limit <= c.star <= c.time_limit - 8, c.name


def test_nobody_is_home_in_no_time(players):
    """With 1.5 s back for each gem, a good run of Checkpoint Run came to nothing, and could never be beaten."""
    for seed in range(3):
        r = players.play("expert", 7, seed)
        assert r["got"] == 6 and r["used"] > 2.0


# ---------------------------------------------------------------- times from before
def test_old_best_times_are_written_as_they_would_be_now(app):
    data = app.storage.game_data("marble_tilt")
    data["courses"] = {"0": {"stars": 3, "time": 4.2, "score": 500}, "7": {"stars": 3, "time": 0.5, "score": 900}, "9": {"stars": 1, "time": None}}
    app.storage.game("marble_tilt")["best:Time Attack"] = 150_000
    g = _play(app, 0)
    now = {"0": 4.2 + 0.5 * 3, "7": 0.5 + 0.5 * 6}
    assert {k: e["time"] for k, e in g._prog().items() if e["time"]} == pytest.approx(now) and g._stars(7) == 3
    app.back_to_hub()
    again = _play(app, 0)
    assert again._best_time(7) == pytest.approx(now["7"]), "only once"
    gems = sum(len(c.gems) for c in COURSES)
    assert app.storage.best("marble_tilt", "Time Attack") == 150_000 + 500 * gems, "a run with every gem would come to that now"


def test_new_players_have_nothing_to_convert(app):
    g = _play(app, 0)
    assert g.data["gem"] == GEM_BONUS and g._best_time(0) is None


# ---------------------------------------------------------------- Time Attack's total
def test_starting_over_does_not_give_a_fall_back(app):
    """R after a fall used to be faster than playing on: only the time spent rolling was kept."""
    g = _play(app, 2, mode="Time Attack")
    g.ta_idx = 2
    g.phase, g.run_time, g.falls, g.time_left = "run", 6.0, 2, g.limit - 6.0 - 2 * FALL_PENALTY
    before = g.ta_total()
    assert before == pytest.approx(6.0 + 2 * FALL_PENALTY)
    g._restart_course()
    assert g.falls == 0 and g.ta_total() == pytest.approx(before)


def test_starting_over_does_not_save_a_run_that_is_lost(app):
    """With the clock run out on the way down, R used to hand out a full one."""
    g = _play(app, 2, mode="Time Attack")
    g.ta_idx = 2
    g._read_input = lambda: (0.0, 0.0)
    g.phase, g.time_left = "run", 2.0
    hole = next(iter(g.course.holes))
    for _ in range(30):
        _put(g, *centre(hole))
        g.update(1 / 60)
        if g.phase == "fall":
            break
    assert g.phase == "fall" and g.time_left <= 0
    g._restart_course()
    assert g.phase == "fall" and g.time_left <= 0
    for _ in range(60):
        g.update(1 / 60)
    assert g.phase == "lose"


def test_the_running_total_is_the_one_that_counts(app):
    """What is shown on the way is what the course adds in the end: gems come off, falls go on."""
    g = _play(app, 0, mode="Time Attack")
    g._read_input = lambda: (0.0, 0.0)
    g.phase = "run"
    for cell in list(g.course.gems):
        _put(g, *centre(cell))
        g.update(1 / 60)
        g.update(1 / 60)
    for _ in range(300):                                    # long enough that a course can't come to less than nothing
        _put(g, 0.5, 0.5)
        g.update(1 / 60)
    shown = g.ta_total()
    assert shown == pytest.approx(g.run_time - 3 * GEM_BONUS, abs=0.01)
    _put(g, *centre(g.course.exit))
    g.update(1 / 60)
    assert g.phase == "win" and g.ta_total() == pytest.approx(shown, abs=0.05)
    while g.phase != "next":
        g.update(1 / 60)
    assert g.ta_idx == 1 and g.ta_total() == pytest.approx(shown, abs=0.05)


def test_a_gem_says_what_it_gives():
    from arcadium.games.marble_tilt import hud3d

    said = dict(hud3d.CALLS[0])["gem"]
    assert said == f"Gems add {GEM_BONUS:g} second" and mg.count(2, "gem") == "2 gems" and mg.count(1.5, "second") == "1.5 seconds"
