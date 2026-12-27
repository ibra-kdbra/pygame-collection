"""Tumble Block, played through by made-up players (``tools/tumble_block_playtest.py``): every place gets harder level by level, a fall
costs one step and a hint the third star, quick hands and held keys do what they mean, and what was won before stays won."""

import copy
import importlib.util
import itertools
import statistics
from pathlib import Path

import numpy as np
import pygame
import pytest

from arcadium.core.input import PAD_X
from arcadium.games.base import by_id
from arcadium.games.block_roll import game as tb
from arcadium.games.block_roll import hud3d, levels, rules, sound
from arcadium.games.block_roll.levels import LEVELS, PARS

from . import test_tumble_block_3d as kit3d
from .test_tumble_block_3d import _go, _open, _ruin, _until
from .test_tumble_block_feel import _Ears, _level, _pass
from .test_tumble_block_interface import OPPOSITE, _button, _home, _tap, _there

engine = kit3d.engine                                   # the same bare lakes
AT = {lv.name: i for i, lv in enumerate(LEVELS)}
KEYS = (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT)


@pytest.fixture(scope="module")
def players():
    spec = importlib.util.spec_from_file_location("tumble_block_playtest", Path(__file__).parents[1] / "tools" / "tumble_block_playtest.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    yield tool
    tool.close()


def _key(g, d):
    return KEYS[next(s for s in range(4) if g._grid_dir(s) == d)]


def _press(key, down=True):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN if down else pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))


def _deadly(g):
    """A way that loses the block right where it is, over an edge."""
    return next(d for d in range(4) if (r := rules.step(g.level, g.state, d, g.active)) is not None and r.fell and r.why == "void")


# ---------------------------------------------------------------- the order of the levels
def test_every_place_gets_harder(players):
    """For an average player: 150 goes at every level, by the seconds of the one in the middle."""
    took = [statistics.median(players.Player(players.maze(i), "average", seed).go(step_back=True)["time"] for seed in range(150)) for i in range(24)]
    for world in range(4):
        mine = took[world * 6:world * 6 + 6]
        right = [a < b for a, b in itertools.combinations(mine, 2)]
        assert sum(right) >= 12, (sound.PLACES[world], [round(t) for t in mine])
        assert min(mine) == min(mine[:2]) and max(mine) in mine[3:], "it starts easy and gets hard last"


def test_no_level_is_a_dead_end_and_the_clay_in_fracture_has_to_be_crossed():
    level = LEVELS[AT["Fracture"]]
    assert len(rules.solve(level)) == PARS[AT["Fracture"]] == 19
    solid = copy.deepcopy(level)
    solid.tiles = {c: (rules.NORMAL, g) if k == rules.FRAGILE else (k, g) for c, (k, g) in level.tiles.items()}
    assert len(rules.solve(solid)) == 15, "around it is longer"
    without = copy.deepcopy(level)
    without.tiles = {c: t for c, t in level.tiles.items() if t[0] != rules.FRAGILE}
    assert not rules.solve(without), "and there is no way that never touches it"


def test_a_lake_stays_with_its_level():
    assert sorted(lv.lake for lv in LEVELS) == list(range(24)) and [lv.world for lv in LEVELS] == [i // 6 for i in range(24)]
    assert LEVELS[AT["Twilight Switch"]].lake == 7 and AT["Twilight Switch"] == 9


def test_what_is_new_is_pointed_at_where_it_first_lies():
    for i, calls in hud3d.CALLS.items():
        for kind, _words in calls:
            what = {"goal": rules.GOAL, "clay": rules.FRAGILE, "round": rules.SOFT, "bridge": rules.BRIDGE, "square": rules.HARD, "gate": rules.TELE}[kind]
            assert [n for n, lv in enumerate(LEVELS) if any(k == what for k, _g in lv.tiles.values())][0] == i, kind


# ---------------------------------------------------------------- what was won before
def _saved(app, **data):
    """The game opened with a save of its own."""
    app.storage.game("block_roll")["seen_help"] = True
    mine = app.storage.game_data("block_roll")
    mine.clear()
    mine.update(copy.deepcopy(data))
    tb.TumbleBlock._resume = None
    app.launch(by_id("block_roll"))
    return app.current_game


def test_a_save_from_before_goes_along_with_its_levels(app):
    won = {str(i): {"moves": 100 + i, "stars": 1 + i % 3} for i in range(9)} | {"21": {"moves": 15, "stars": 3}}
    g = _saved(app, levels=won, last=8, seen=[0] * 24, tips={"undo": 2})
    for was, name in {0: "First Roll", 5: "Hilltop Loop", 6: "Brittle Bridge", 7: "Twilight Switch", 8: "Cracked Ridge"}.items():
        assert g._best_moves(AT[name]) == 100 + was and g._stars(AT[name]) == 1 + was % 3, name
    assert g._best_moves(AT["Fracture"]) == 19 and g._stars(AT["Fracture"]) == 3, "its shortest way is four moves longer now"
    assert g._total_stars() == sum(e["stars"] for e in won.values()) and len(g._prog()) == len(won)
    assert g.data["last"] == AT["Cracked Ridge"] == g.sel and g.data["seen"] == [g._stars(i) for i in range(24)] and g.data["tips"] == {"undo": 2}
    assert all(g._unlocked(AT[n]) for n in ("Twilight Switch", "Cracked Ridge", "Fracture", "Lantern Walk")), "what was won stays open"
    assert AT["Lantern Walk"] in g.data["open"] and not g._stars(AT["Lantern Walk"]), "and so does the one that came next"
    assert not g._unlocked(AT["Aurora Span"] + 1) and not g._unlocked(AT["Moth Crossing"])
    now, still = copy.deepcopy(g._prog()), list(g.data["open"])
    app.back_to_hub()
    tb.TumbleBlock._resume = None
    app.launch(by_id("block_roll"))
    assert app.current_game._prog() == now and app.current_game.data["open"] == still, "once, and not again"


@pytest.mark.parametrize("won", range(24))
def test_whoever_had_come_so_far_can_go_on_there(app, won):
    """Every level won up to one, and at work on the next: that one is still open, wherever it is now."""
    g = _saved(app, levels={str(i): {"moves": 50, "stars": 1} for i in range(won)}, last=won)
    here = levels.MOVED[won]
    assert g._unlocked(here) and g.sel == here and LEVELS[here].lake == won
    assert {i for i in range(24) if g._unlocked(i)} >= {levels.MOVED[i] for i in range(won + 1)}


@pytest.mark.parametrize("data", [{}, {"levels": {}}, {"levels": None}, {"levels": {"7": None, "9": {"stars": 2}, "x": 3, "21": {"moves": "?", "stars": 1}}, "last": 99}], ids=["new", "empty", "none", "odd"])
def test_odd_saves_do_no_harm(app, data):
    g = _saved(app, **data)
    assert g.screen == "select" and g.data["order"] == levels.ORDER and g._total_stars() == (3 if len(data.get("levels") or {}) else 0)
    g.load_level(0)
    _pass(g, 1.2)
    assert g.phase == "idle"


def test_stars_that_were_carried_over_are_no_news(engine):
    g = _open(engine)
    engine.back_to_hub()
    data = engine.storage.game_data("block_roll")
    data.pop("order")
    data.update(levels={str(i): {"moves": PARS[0] + 30, "stars": 1} for i in range(9)}, last=3, seen=[1] * 9 + [0] * 15)
    engine.launch(by_id("block_roll"))
    g = engine.current_game
    assert g.data["order"] == levels.ORDER and not g.view.menu.fresh and not g.view.menu.opening and g._total_stars() == 9


# ---------------------------------------------------------------- a fall costs a step
@pytest.mark.parametrize("window", ["classic", "engine"])
@pytest.mark.parametrize("why", ["void", "fragile"])
def test_a_fall_is_one_step_back(app, window, why, request):
    if window == "engine":
        app = request.getfixturevalue("engine")
        g = _open(app, 6)
    else:
        g = _level(app, 6)
    for cube, d in rules.solve(g.level)[:3]:
        _go(app, g, cube, d)
    _ruin(app, g, why)
    st, active, moves = g.undo[-1]
    n = len(g.undo)
    assert g.moves == moves + 1
    _until(app, lambda: g.phase != "fall")
    assert (g.state, g.active, g.moves, g.phase, len(g.undo)) == (st, active, moves, "drop", n - 1) and moves >= 3
    assert g.falls == g.tumbles == 1 and g.undos == 0 and g.broken is None and g.block.off_y > 0
    _until(app, lambda: g.phase == "idle")
    assert g.block.off_y == 0.0
    _home(app, g)
    assert g.undos == 0 and g.moves == len(g.undo)


def test_a_bridge_that_the_last_step_moved_is_back_too(app):
    """A plate is pressed, and in the same roll the block is lost: the bridge is as it was before."""
    for i, level in enumerate(LEVELS):
        todo, way = [level.initial()], {level.initial(): ()}
        while todo:
            s = todo.pop(0)
            for cube, d in itertools.product((0, 1) if s[0] else (0,), range(4)):
                r = rules.step(level, s, d, cube)
                if r is None or r.won:
                    continue
                if r.fell and r.state[-1] != s[-1]:
                    g = _level(app, i)
                    for c, k in (*way[s], (cube, d)):
                        g._set_active(c)
                        g._start_roll(k)
                        while g.phase not in ("idle", "drop"):
                            g.update(1 / 60)
                    assert g.state == s and g.prog == {k: float(s[-1] >> k & 1) for k in level.groups}
                    return
                if not r.fell and r.state not in way:
                    way[r.state] = (*way[s], (cube, d))
                    todo.append(r.state)
    pytest.skip("no level has such a place")


def test_a_cube_that_falls_comes_back_to_the_other(engine):
    g = _open(engine, 18)
    for cube, d in rules.solve(g.level):
        _go(engine, g, cube, d)
        if g.state[0] == 1:
            break
    _go(engine, g, 1, next(d for d in range(4) if (r := rules.step(g.level, g.state, d, 1)) is not None and not r.fell and not r.merged))
    ears = []
    real = g._impact
    g._impact = lambda cells, power: ears.append(list(cells)) or real(cells, power)
    _ruin(engine, g, "void")
    before, which = g.undo[-1][0], g.cubes.index(g.fall["body"])
    ears.clear()
    still = g.cubes[1 - which]
    there = still.c
    _until(engine, lambda: g.phase == "drop", step=1 / 60)
    assert g.state == before and g.cubes[which].off_y > 5 and still.off_y == 0.0 and still.vis and still.c == there
    engine.step(1, 1 / 60)
    assert g.view.weight is not None and {w for w, _m in g.view.bodies()} >= {1 - which}
    _until(engine, lambda: g.phase == "idle", step=1 / 60)
    assert ears == [[rules.cells(before)[which]]], "only where it lands"
    assert still.c == there == g._pose(before, 1 - which)[0] and len(g.view.past) == len(g.undo)


def test_the_ends_of_the_block_are_as_before_the_fall(engine):
    g = _open(engine, 3)
    for cube, d in rules.solve(g.level)[:3]:
        _go(engine, g, cube, d)
    engine.step(60, 1 / 60)
    lie, at = g.view.lie[0].copy(), g.view.bodies()[0][1]
    while not any((r := rules.step(g.level, g.state, d, 0)) is not None and r.fell for d in range(4)):
        _go(engine, g, None, rules.solve(g.level, g.state)[0][1])
        engine.step(60, 1 / 60)
        lie, at = g.view.lie[0].copy(), g.view.bodies()[0][1]
    g._start_roll(_deadly(g))
    _until(engine, lambda: g.phase == "fall")
    _until(engine, lambda: g.phase == "idle")
    engine.step(60, 1 / 60)
    assert np.allclose(g.view.lie[0], lie) and np.allclose(g.view.bodies()[0][1], at, atol=0.02) and g.view.tip is None


def test_a_level_won_with_a_fall_is_not_flawless(app, monkeypatch):
    got = []
    for fall in (True, False):
        g = _level(app, 1)
        monkeypatch.setattr(g, "unlock", lambda name, g=g: got.append((name, g.falls)))
        if fall:
            _ruin(app, g, "void")
            _until(app, lambda g=g: g.phase == "idle")
        while g.undo:
            g._undo()
        g.undos = 0
        _home(app, g)
        assert g.ending()[0] == ("Every star" if fall else "Flawless") and g.done["stars"] == 3
        _pass(g, 4.0)
    assert ("first_clear", 1) in got and ("par_clear", 1) not in got and ("par_clear", 0) in got


def test_starting_again_makes_it_a_new_go(app):
    g = _level(app, 1)
    _ruin(app, g, "void")
    _until(app, lambda: g.phase == "idle")
    g._show_hint()
    assert (g.falls, g.tumbles, g.hints) == (1, 1, 1)
    g._restart()
    assert (g.falls, g.tumbles, g.hints, g.undos, g.moves) == (0, 1, 0, 0, 0), "but how long somebody has been stuck here is not forgotten"
    g.load_level(1)
    assert g.tumbles == 0


# ---------------------------------------------------------------- a hint costs the third star
def test_a_hint_costs_the_third_star_until_the_level_starts_again(engine):
    g = _open(engine, 3)
    told = []
    event = g.view.hud.event
    g.view.hud.event = lambda kind, **kw: told.append((kind, kw.get("stars"))) or event(kind, **kw)
    assert g.worth(0) == 3 and g.view.hud.stars_left == 3
    g._show_hint()
    assert g.worth(0) == 2 and told == [("star", 2)] and g.view.hud.stars_left == 2 and "third star" in g.toast
    g._show_hint()
    assert told == [("star", 2)] and "third star" not in g.toast, "said once"
    d = _there(g.level)
    g.toast_t = 0.0
    _go(engine, g, None, d)
    g.view.hud.tip_wait = 0.0
    assert not g.view.hud._wants("undo"), "undo wouldn't bring it back"
    g._undo()
    assert g.view.hud.stars_left == 2
    g._restart()
    assert g.view.hud.stars_left == 3 and g.worth(0) == 3
    _until(engine, lambda: g.phase == "idle")
    _home(engine, g)
    assert g.done["stars"] == 3


def test_a_hint_after_too_many_moves_says_what_it_costs_as_well(app):
    g = _level(app, 0)
    d = _there(g.level)
    for k in (d, OPPOSITE[d], d, OPPOSITE[d]):
        _go(app, g, None, k)
    assert g.worth(g.moves) < 3
    g._show_hint()
    assert "third star" in g.toast
    while g.undo:
        g._undo()
    assert g.moves == 0 and g.worth(0) == 2
    g._show_hint()
    assert "third star" not in g.toast


def test_a_star_that_was_won_stays_whatever_is_asked_later(app):
    g = _level(app, 0)
    _home(app, g)
    assert g._stars(0) == 3
    g = _level(app, 0)
    _button(g, PAD_X)
    assert g.hints == 1 and "third star" not in g.toast, "there is none to lose"
    _home(app, g)
    assert g.done["stars"] == 2 and g.done["had"] == 3 and g._stars(0) == 3


def test_the_hint_tells_its_price_before(engine):
    g = _open(engine, 3)
    g.input.last_device = "keyboard"
    hud = g.view.hud
    assert hud._tips()["hint"] == "There is always a way home: H shows the next move, for the third star"
    g._count(g.par + 1)
    assert hud._tips()["hint"].endswith(", for the third star"), "undo could still bring it back"
    g._count(0)
    g._prog()["3"] = {"moves": g.par, "stars": 3}
    assert hud._tips()["hint"].endswith("the next move")
    g.input.last_device = "touch"
    assert hud._tips()["hint"].endswith("Tap the lamp to see the next move")


# ---------------------------------------------------------------- hands
@pytest.mark.parametrize("name", ["First Roll", "Hilltop Loop", "Ice Latch", "Mirror Twins", "Grand Merge"])
def test_whoever_knows_the_way_can_type_it(players, name):
    for rate in (4, 6, 8):
        assert players.typed(AT[name], rate) == players.HOME, rate


@pytest.mark.parametrize("name", ["First Roll", "Clover Path", "Brittle Bridge", "Snowdrift", "Pixel Drift"])
def test_a_key_that_is_held_down_never_loses_the_block(players, name):
    assert players.held(AT[name], 3.0) == 0


def test_a_held_key_rolls_on_and_stops_at_the_edge_and_a_new_press_goes_over_it(app):
    i, d = max(itertools.product(range(24), range(4)), key=lambda way: _run(LEVELS[way[0]], way[1]))
    g = _level(app, i)
    long, key = _run(g.level, d), _key(g, d)
    assert long >= 3
    _press(key)
    app.step(180, 1 / 60)
    assert g.moves == long and g.phase == "idle" and not g.falls
    _press(key, False)
    app.step(2, 1 / 60)
    _press(key)
    app.step(1, 1 / 60)
    _until(app, lambda: g.phase == "fall")
    _until(app, lambda: g.phase == "idle")
    app.step(120, 1 / 60)
    assert g.falls == 1 and g.moves == long, "still held, but that was one press"
    _press(key, False)
    app.step(1)


def _run(level, d):
    """How often the block can roll that way from the start."""
    n, s = 0, level.initial()
    while (r := rules.step(level, s, d, 0)) is not None and not r.fell and not r.won:
        n, s = n + 1, r.state
    return n


def _split(app, window, request):
    """The first level with a splitter, up to just before the roll that parts the block; and that roll."""
    if window == "engine":
        app = request.getfixturevalue("engine")
        g = _open(app, 18)
    else:
        g = _level(app, 18)
    for cube, d in rules.solve(g.level):
        if rules.step(g.level, g.state, d, g.active).split:
            return app, g, d
        _go(app, g, cube, d)


@pytest.mark.parametrize("window", ["classic", "engine"])
def test_a_key_held_through_a_split_or_a_merge_ends_there(app, window, request):
    app, g, d = _split(app, window, request)
    key, moves = _key(g, d), g.moves
    _press(key)
    app.step(150, 1 / 60)
    assert g.state[0] == 1 and g.moves == moves + 1 and g.phase == "idle", "the cube isn't driven on"
    _press(key, False)
    app.step(2, 1 / 60)
    way = rules.solve(g.level, g.state)
    for cube, d in way:
        if cube is not None and cube != g.active:
            g._set_active(cube)
        if rules.step(g.level, g.state, d, g.active).merged:
            break
        _go(app, g, cube, d)
    key, moves = _key(g, d), g.moves
    _press(key)
    app.step(150, 1 / 60)
    assert g.state[0] == 0 and g.moves == moves + 1 and not g.falls, "nor the block"
    _press(key, False)
    app.step(1)


def test_a_key_that_was_held_first_goes_on_when_the_other_is_let_go(app):
    """Right held down, a tap on Up: then Right again, for it is still held."""
    i, d = max(itertools.product(range(24), range(4)), key=lambda way: _run(LEVELS[way[0]], way[1]))
    g = _level(app, i)
    key = _key(g, d)
    other = next(k for k in KEYS if k not in (key, _key(g, OPPOSITE[d])))
    rolled = []
    g._queue_dir = rolled.append
    _press(key)
    app.step(30, 1 / 60)
    _press(other)
    app.step(3, 1 / 60)
    n = len(rolled)
    _press(other, False)
    app.step(30, 1 / 60)
    assert n >= 2 and rolled[n - 1] != d and set(rolled[n:]) == {d}
    _press(key, False)
    app.step(1)


def test_rolls_wait_for_each_other_and_then_go_faster(app):
    way = [d for _c, d in rules.solve(LEVELS[5])][:4]
    took = []
    for waiting in (False, True):
        g = _level(app, 5)
        t = 0
        for d in way if not waiting else ():
            g._queue_dir(d)
            while g.phase != "idle" or g.queue:
                g.update(1 / 60)
                t += 1
        if waiting:
            g._queue_dir(way[0])
            g.update(1 / 60)
            for d in (*way[1:], way[0], way[0]):                # more than can wait: those are gone
                g._queue_dir(d)
            assert g.queue == way[1:] and len(way[1:]) == tb.WAITING
            while g.phase != "idle" or g.queue:
                g.update(1 / 60)
                t += 1
        want = g.level.initial()
        for d in way:
            want = rules.step(g.level, want, d, 0).state
        assert g.state == want and g.moves == 4
        took.append(t)
    assert took[1] < 0.75 * took[0]


def test_undo_first_takes_back_what_has_not_happened(app):
    g = _level(app, 5)
    way = [d for _c, d in rules.solve(g.level)][:3]
    for d in way:
        g._queue_dir(d)
    g.update(1 / 60)
    assert g.phase == "roll" and len(g.queue) == 2
    g._undo()
    assert not g.queue and not g.undos
    _pass(g, 0.5)
    assert g.moves == 1 and g.state == rules.step(g.level, g.level.initial(), way[0], 0).state
    g._undo()
    assert g.moves == 0 and g.undos == 1


def test_the_other_cube_waits_for_its_turn_too(app):
    """Tab in the middle of quick typing: the rolls before it are the one cube's, those after it the other's."""
    g = _level(app, 18)
    for cube, d in rules.solve(g.level):
        _go(app, g, cube, d)
        if g.state[0] == 1:
            break
    first = g.active
    there = [next(d for d in range(4) if (r := rules.step(g.level, g.state, d, which)) is not None and not r.fell and not r.merged) for which in (0, 1)]
    was = rules.cells(g.state)
    g._queue_dir(there[first])
    g._queue_dir(OPPOSITE[there[first]])
    g._swap_cube()
    g._queue_dir(there[1 - first])
    assert g.queue == [there[first], OPPOSITE[there[first]], tb.SWAP, there[1 - first]] and g.active == first
    _pass(g, 1.5)
    now = rules.cells(g.state)
    dx, dz = rules.DIRS[there[1 - first]]
    assert g.active == 1 - first and now[first] == was[first] and now[1 - first] == (was[1 - first][0] + dx, was[1 - first][1] + dz)


@pytest.mark.parametrize("window", ["classic", "engine"])
def test_a_tap_on_the_other_cube_waits_for_its_turn_too(app, window, request):
    app, g, d = _split(app, window, request)
    _go(app, g, None, d)
    _until(app, lambda: g.phase == "idle")
    there = [next(d for d in range(4) if (r := rules.step(g.level, g.state, d, which)) is not None and not r.fell and not r.merged) for which in (0, 1)]
    was = rules.cells(g.state)
    monkey = g.view.over if g.view is not None else None
    at = {0: (400, 300), 1: (700, 300)}
    if g.view is not None:
        g.view.over = lambda c: at[g.cubes.index(c)]
    else:
        g.r3d.project = lambda p: at[min((0, 1), key=lambda i: abs(g.cubes[i].c[0] - p[0]) + abs(g.cubes[i].c[2] - p[2]))]
    for k in (there[0], OPPOSITE[there[0]]):
        g._queue_dir(k)
    g.update(1 / 60)
    assert g.phase == "roll" and g.queue == [OPPOSITE[there[0]]]
    g._tap_world(at[1])
    assert g.active == 0 and g.queue == [OPPOSITE[there[0]], tb.SWAP]
    g._tap_world(at[1])
    assert g.queue[-1] == tb.SWAP and len(g.queue) == 2, "it is on its way already"
    g._tap_world(at[0])
    assert g.queue == [OPPOSITE[there[0]]], "and back"
    g._tap_world(at[1])
    _pass(g, 1.2)
    assert rules.cells(g.state) == was and g.active == 1 and g.moves == len(g.undo)
    if monkey is not None:
        g.view.over = monkey


def test_changing_cubes_again_and_again_is_not_a_long_wait(app):
    app, g, d = _split(app, "classic", None)
    _go(app, g, None, d)
    _until(app, lambda: g.phase == "idle")
    there = next(d for d in range(4) if (r := rules.step(g.level, g.state, d, 0)) is not None and not r.fell and not r.merged)
    g._queue_dir(there)
    g.update(1 / 60)
    g._queue_dir(OPPOSITE[there])
    for n in range(21):
        g._swap_cube()
        assert len(g.queue) == 2 - n % 2 and g._waiting() == 1
    _pass(g, 1.2)
    assert g.active == 1 and not g.queue


def test_what_waits_is_dropped_when_something_is_in_the_way(app, monkeypatch):
    """No level has such a place today: two cubes that touch always join."""
    g = _level(app, 1)
    was = g.state
    monkeypatch.setattr(tb, "step", lambda *a: None)
    for d in (0, 1, 0):
        g._queue_dir(d)
    g.update(1 / 60)
    assert not g.queue and g.state == was and g.phase == "idle" and not g.moves


def test_what_waits_is_dropped_after_a_fall(app, monkeypatch):
    g = _level(app, 1)
    ears = _Ears(g, monkeypatch)
    d = _deadly(g) if any((r := rules.step(g.level, g.state, d, 0)) is not None and r.fell for d in range(4)) else None
    assert d is not None
    for k in (d, OPPOSITE[d], d):
        g._queue_dir(k)
    _until(app, lambda: g.phase == "drop")
    assert not g.queue and g.moves == 0 and ears.names.count("tb_splash") <= 1
    _pass(g, 1.0)
    assert g.falls == 1 and g.moves == 0 and g.phase == "idle"


@pytest.mark.parametrize("window", ["classic", "engine"])
def test_a_quick_hand_in_either_window(app, window, request):
    if window == "engine":
        app = request.getfixturevalue("engine")
        g = _open(app, 5)
    else:
        g = _level(app, 5)
    for _c, d in rules.solve(g.level):
        _tap(app, _key(g, d))                               # two frames a key: far quicker than it rolls
        app.step(5, 1 / 60)
    _until(app, lambda: g.phase == "win")
    assert g.moves == g.par and not g.falls


# ---------------------------------------------------------------- the tool
def test_the_tool_plays_the_game_as_it_is(players):
    assert players.steps_back()
    for i, kind in ((3, "novice"), (AT["Ice Latch"], "average"), (AT["Double Take"], "novice")):
        r = players.Player(players.maze(i), kind, 5).go(step_back=True)
        got = players.played(i, r["log"])
        assert got == {k: r[k] for k in ("home", "moves", "undos", "falls")}, (i, kind)
    assert players.asked(4)["stars"] == 2
