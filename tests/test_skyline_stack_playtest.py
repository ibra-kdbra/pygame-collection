"""Skyline Stack, played through by made-up players (``tools/skyline_stack_playtest.py``): every run has an end, a slab falls from where
it was seen, a pause gives nothing away, and there is something to beat in Zen."""

import importlib.util
import math
from pathlib import Path

import pygame
import pytest

from arcadium.games.skyline_stack import game as sg
from arcadium.games.skyline_stack import motion3d, rules, sound

from .test_skyline_stack_feel import _let_go, _play
from .test_skyline_stack_interface import _tower


@pytest.fixture(scope="module")
def players():
    spec = importlib.util.spec_from_file_location("skyline_stack_playtest", Path(__file__).parents[1] / "tools" / "skyline_stack_playtest.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    yield tool
    tool.close()


def _middle(xs):
    return sorted(xs)[len(xs) // 2]


# ---------------------------------------------------------------- how high towers get
def test_everybody_gets_somewhere_and_every_run_ends(players):
    runs = {kind: [r["floors"] for seed in range(20) for r in players.goes(kind, seed, 0, many=5)] for kind in players.PLAYERS}
    assert min(runs["novice"]) >= 8 and 18 <= _middle(runs["novice"]) <= 30, "a beginner gets among the rooftops, and often up in the clouds"
    assert 40 <= _middle(runs["average"]) <= 60
    assert 100 <= _middle(runs["expert"]) <= 160 and max(runs["expert"]) < players.ENDLESS


def test_very_steady_hands_get_far_but_not_for_ever(players):
    """At one speed for good, with floors that grow back, nobody this exact ever came to an end."""
    assert all(players.hands(8, seed, 0)["floors"] < 300 for seed in range(12))


def test_zen_lets_everybody_get_to_the_top(players):
    for kind in players.PLAYERS:
        for r in players.goes(kind, 1, 0, zen=True, many=3):
            assert r["floors"] == rules.ZEN_FLOORS and r["misses"] <= 2


@pytest.mark.parametrize(("kind", "seed", "zen"), [("expert", 1, False), ("average", 2, False), ("novice", 3, False), ("average", 4, True)])
def test_the_tool_plays_the_game_as_it_is(players, kind, seed, zen):
    assert players.frames_ahead() == 0
    assert players.check(kind, seed, zen, 0)
    a, b, c = (players.tower(players.Player(kind, seed), other, zen) for other in (seed, seed, seed + 1))
    assert a == b != c


# ---------------------------------------------------------------- the speed, and what grows back
def test_the_slab_is_as_fast_as_before_up_to_floor_36_and_never_stops_getting_faster_at_once():
    for n in range(37):
        assert rules.omega(n) == pytest.approx(min(3.05, 1.45 + 0.045 * n))
    pace = [rules.omega(n) for n in range(300)]
    assert all(b >= a for a, b in zip(pace, pace[1:], strict=False)) and all(b > a for a, b in zip(pace[:138], pace[1:139], strict=True))
    assert pace[-1] == rules.FASTEST and max(b - a for a, b in zip(pace, pace[1:], strict=False)) < 0.046
    assert max(rules.omega(n, True) for n in range(rules.ZEN_FLOORS)) == pytest.approx(3.05 * 0.62), "Zen stays as it was"


def test_dead_centre_can_always_be_hit():
    """At its fastest the slab doesn't jump over the middle from one picture to the next."""
    assert rules.AMP * rules.FASTEST / 60 < 2 * rules.PERFECT


def test_floors_grow_back_less_and_less_above_the_edge_of_space():
    top = rules.HEIGHTS["space"]
    grown = [rules.grow(n) for n in range(300)]
    assert set(grown[:top + 1]) == {rules.GROW} and all(b < a for a, b in zip(grown[top:top + rules.WANES], grown[top + 1:], strict=False))
    assert grown[-1] == pytest.approx(rules.GROW * rules.GROW_HIGH) and grown[-1] > 0
    for floors, zen, much in ((10, False, rules.GROW), (98, False, rules.grow(98)), (49, True, rules.GROW)):
        d = rules.drop([0, 0], [2.0, 2.0], 0, 0.0, rules.GROW_FROM, zen, floors)
        assert d.grew and d.size == pytest.approx([2.0 + much] * 2)


def test_a_high_tower_grows_by_the_same_rule_in_the_game(app):
    g = _tower(_play(app), 98, cuts=((5, 40),))
    g._spawn_slab()
    size, g.combo = list(g.top.s), rules.GROW_FROM
    _let_go(g, 0.0, 0.0)
    assert g.top.s[1] == pytest.approx(size[1] + rules.grow(98))


def test_how_it_leans_and_sounds_is_as_it_was():
    """Both go by the speed at floor 36, not by the new highest one."""
    assert sound.pace(0.0, rules.QUICK) == 1.0 == sound.pace(0.0, rules.FASTEST) and sound.pace(0.0, rules.QUICK / 2) == 0.5
    assert motion3d.lean(1.0, rules.QUICK) == pytest.approx(motion3d.lean(1.0, rules.FASTEST))


# ---------------------------------------------------------------- where it falls from
def _tap(g):
    g.input.begin_frame()
    g.input.pressed_keys.add(pygame.K_SPACE)
    g.update(1 / 60)
    g.input.begin_frame()


def test_a_slab_falls_from_where_the_last_picture_showed_it(app):
    g = _play(app, floors=3)
    for wait in (7, 19, 30, 44):
        for _ in range(wait):
            g.update(1 / 60)
        seen, height, axis = g.slab["pos"], g.slab["spawn"], g.slab["axis"]
        _tap(g)
        if g.over:
            break
        assert g.top.info["at"][axis] == seen and g.top.info["drop"] == pytest.approx(rules.HOVER + (1 - height) ** 2 * 3.0)
        assert g.slab["phase"] == g.slab["side"] * rules.START, "the next one is only just coming"
    assert len(g.floors) > 4


# ---------------------------------------------------------------- pausing
def _pause(app):
    app.auto_pause()
    assert app.top is not app.current_game
    app.step(3)
    app.pop(app.top)


@pytest.mark.parametrize("mode", ["Classic", "Zen"])
def test_a_paused_slab_comes_in_again(app, mode):
    """A slab that hangs still can be looked at for as long as anybody likes. It used to drop from there."""
    g = _play(app, mode, floors=5)
    s = g.slab
    s["phase"], s["spawn"] = 0.0, 1.0                       # exactly over the middle
    g._place_slab()
    sides = g.sides.getstate()
    _pause(app)
    assert g.slab is s and s["phase"] == s["side"] * rules.START and s["spawn"] == 0.0 and abs(s["pos"] - g.top.c[s["axis"]]) > 2.5
    assert g.sides.getstate() == sides, "the slabs of the daily challenge stay the same"
    floors, misses = len(g.floors), g.misses
    _tap(g)
    assert len(g.floors) == floors and g.misses == misses and not g.over, "a second tap in a hurry is nothing yet"
    while g.lock > 0:
        g.update(1 / 60)
    _tap(g)
    assert len(g.floors) + g.misses + g.over > floors + misses, "and then it goes, wherever it is"


@pytest.mark.parametrize("mode", ["Classic", "Zen"])
def test_the_first_slab_is_no_free_look_either(app, mode):
    app.launch(sg_info(), mode)
    app.step(30)
    g = app.current_game
    g.slab["phase"] = 0.0
    _pause(app)
    assert not g.started and g.slab["phase"] == g.slab["side"] * rules.START


def test_a_pause_after_the_last_drop_changes_nothing(app):
    g = _play(app, floors=4)
    _let_go(g, 9.0, 0.0)
    assert g.over
    phase = g.slab["phase"]
    g.resume()
    assert g.slab["phase"] == phase


def sg_info():
    from arcadium.games.base import by_id

    return by_id("skyline_stack")


# ---------------------------------------------------------------- what a run tells its player
def _cuts(g, lates):
    _tower(g, 12, cuts=[(k + 1, 100 - 4 * (k + 1)) for k in range(len(lates))])
    for f, t in zip(g.floors[1:], lates, strict=False):
        f.info["late"] = t
    g.before = 90
    return g


@pytest.mark.parametrize(("lates", "habit"), [
    ([0.04] * 6, "late"), ([-0.04] * 7, "early"), ([0.03] * 9 + [-0.03], "late"),
    ([0.04] * 5, None), ([0.04] * 5 + [-0.02], None), ([0.04, -0.04] * 5, None), ([], None)])
def test_whoever_keeps_letting_go_late_is_told_so(app, lates, habit):
    g = _cuts(_play(app), lates)
    assert g._habit() == habit
    title, tip = g.ending()
    assert title == "Among the rooftops"
    assert tip == {"late": "Most cuts were late: let go a little sooner.", "early": "Most cuts were early: let go a little later."}.get(habit, tip)
    assert ("Most cuts" in tip) is (habit is not None)


def test_a_cut_knows_when_it_was_let_go(app):
    g = _play(app, floors=2)
    for late in (0.08, -0.06):
        s = g.slab
        s["phase"], s["spawn"] = late * g._omega(), 1.0
        g._place_slab()
        g.lock = 0.0
        g._drop()
        assert g.top.info["kind"] == "cut" and g.top.info["late"] == pytest.approx(late)
        for _ in range(40):
            g.update(1 / 60)


# ---------------------------------------------------------------- something to beat in Zen
def _to_the_top(app, perfects, misses=0):
    g = _play(app, "Zen", floors=rules.ZEN_FLOORS - 1)
    g.perfects, g.misses = perfects - 1, misses
    _let_go(g, 0.0, 0.6)
    assert g.finished
    return g


def test_zen_remembers_the_most_perfect_landings(app):
    kept = app.storage.game_data("skyline_stack")
    said = []
    for perfects, misses in ((31, 2), (36, 0), (36, 1), (30, 0), (50, 0), (40, 0)):
        g = _to_the_top(app, perfects, misses)
        said.append((g._results or {}).get("subtitle") or g.ending()[1])
    assert said == ["31 perfect landings and 2 misses.", "36 perfect landings, 5 more than ever.", "36 perfect landings, as many as ever.",
                    "30 perfect landings, 6 fewer than your best.", "50 floors, every one of them perfect.", "40 perfect landings, 10 fewer than your best."]
    assert kept["zen_perfect"] == 50 and _play(app, "Zen").record == 50 and _play(app).record is None


@pytest.mark.parametrize("kept", [None, "many", -3, 0, 2.5, True, [4]])
def test_a_broken_record_is_none(app, kept):
    app.storage.game_data("skyline_stack")["zen_perfect"] = kept
    assert _play(app, "Zen").record is None


def test_the_classic_window_shows_the_record_too(app, monkeypatch):
    words = []
    monkeypatch.setattr(sg, "draw_vtext", lambda surf, text, *a, **k: words.append(text))
    app.storage.game_data("skyline_stack")["zen_perfect"] = 41
    g = _play(app, "Zen", floors=3)
    g._draw_hud(app.screen)
    g.perfects = 42
    g._draw_hud(app.screen)
    assert [w for w in words if w.startswith("Most perfect")] == ["Most perfect  41", "Most perfect  42"]


def test_the_middle_of_a_swing_is_where_it_was(app):
    """The side a slab comes in from decides only how long it takes to get there."""
    g = _play(app, floors=2)
    ways = set()
    for _ in range(12):
        g._spawn_slab()
        s = g.slab
        ways.add(s["side"])
        assert abs(s["phase"]) == rules.START and math.copysign(1, s["phase"]) == s["side"] and s["pos"] == rules.swing(g.top.c[s["axis"]], s["phase"])
    assert ways == {-1, 1}
