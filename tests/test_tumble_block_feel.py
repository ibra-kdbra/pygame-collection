"""Tumble Block's feel: every sound is there and clean, each moment is heard and felt once, the temple gives under the block
but never changes the game, a move that is taken back rolls back, and whoever lives in the lakes never gets in the way."""

import math
import random
import re
from pathlib import Path

import numpy as np
import pytest

from arcadium.engine import math3d as m3
from arcadium.games.base import by_id
from arcadium.games.block_roll import art3d, effects3d, life3d, motion3d, rules, sound, view3d
from arcadium.games.block_roll import game as tb
from arcadium.games.block_roll import temple3d as tp
from arcadium.games.block_roll.levels import LEVELS

from .test_tumble_block_3d import _go, _open, _ruin, _until, engine  # noqa: F401 - the engine window, once for these tests too

DRESS = art3d.lk.dress                                      # (the engine window's tests leave most of it out)
ASSETS = Path(tb.__file__).parents[2] / "assets" / "audio"


# ---------------------------------------------------------------- the sounds themselves
def test_the_loops_repeat_without_a_seam():
    assert set(sound.loops()) == {sound.air(p) for p in sound.PLACES}
    for key, make in sound.loops().items():
        x = make(22050)
        step = np.abs(np.diff(x, axis=0)).mean(axis=0).max()
        assert np.abs(x[0] - x[-1]).max() < step * 5 + 1e-3, key
        assert x.dtype == np.float32 and 0.3 < np.abs(x).max() <= 0.55 and abs(x.mean()) < 0.01, key


def test_every_sound_the_game_asks_for_exists_and_is_clean():
    assert tuple(art3d.LOOKS) == sound.PLACES and set(sound.PLACES) == set(sound.BED_LEVEL) == set(sound.FAR) == set(sound.GROUND)
    asked = {name for what, _least, _most in sound.FAR.values() for name, _v in what} | set(sound.SOON) | set(sound.GROUND.values())
    asked |= set(re.findall(r'"(tb_[a-z]+)"', Path(tb.__file__).read_text()))
    assert asked == set(sound.SHOTS)
    for name, recipe in sound.SHOTS.items():
        signal, loudness, room = recipe(22050, np.random.default_rng(1), 1.0)
        assert np.isfinite(signal).all() and 0.03 < len(signal) / 22050 < 6.0 and np.abs(signal).max() > 0, name
        assert -40.0 < loudness < 0.0 and 0.0 <= room <= 1.0, name


def test_every_recording_belongs_to_a_sound():
    """A file nobody asks for would never be heard, and its sound would stay a synthesized one."""
    takes = {f.name.split(".")[0] for f in (ASSETS / "sfx").glob("tb_*.ogg")}
    assert takes <= set(sound.SHOTS) and set(sound.SOON) <= takes
    assert {f.stem for f in (ASSETS / "loops").glob("tb_*.ogg")} == set(sound.loops())


# ---------------------------------------------------------------- when they are heard, and what the gamepad does
class _Ears:
    """Records what the game asks the audio and the gamepad for."""

    def __init__(self, g, monkeypatch):
        self.loops, self.plays, self.rumbles = {}, [], []
        monkeypatch.setattr(g.app.audio, "loop", lambda key, make, volume, pan=0.0: self.loops.__setitem__(key, volume))
        monkeypatch.setattr(g.app.audio, "play", self._play)
        monkeypatch.setattr(g.input, "rumble", lambda low, high, ms: self.rumbles.append((low, high, ms)))

    def _play(self, name, volume=1.0, pitch=1.0, pan=0.0, cooldown=0.0):
        if name.startswith("tb_"):                                           # (menus and trophies have sounds of their own)
            assert 0.0 < volume <= 1.0 and 0.5 < pitch < 2.2 and -1.0 <= pan <= 1.0, name
            self.plays.append((name, volume, pitch, pan))

    def named(self, name):
        return [p for p in self.plays if p[0] == name]

    @property
    def names(self):
        return [p[0] for p in self.plays]

    def clear(self):
        self.loops, self.plays, self.rumbles = {}, [], []


def _level(app, i, calm=False):
    """A level in the classic window, with the block on it."""
    app.settings["reduced_motion"] = calm
    app.storage.game("block_roll")["seen_help"] = True
    tb.TumbleBlock._resume = None
    app.launch(by_id("block_roll"))
    g = app.current_game
    g.load_level(i)
    g._far_t = 1e9                                          # nothing far off, unless it is what the test is about
    _pass(g, 1.2)
    assert g.phase == "idle"
    return g


def _pass(g, seconds):
    for _ in range(round(seconds * 60)):
        g.update(1 / 60)


def _roll(g, d, cube=None, wait=0.4):
    if cube is not None and cube != g.active:
        g._set_active(cube)
    assert g._start_roll(d) is not False
    _pass(g, wait)


def test_a_level_comes_up_and_the_block_comes_down_on_it(app, monkeypatch):
    g = _level(app, 0)
    ears = _Ears(g, monkeypatch)
    g.load_level(1)
    _pass(g, 1.2)
    assert ears.names == ["tb_rising", "tb_thud", "tb_lime", "tb_ring"] and ears.rumbles == [tb.RUMBLE["drop"]]
    g._restart()
    _pass(g, 1.0)
    assert ears.names.count("tb_rising") == 1, "a restart doesn't sink the level"


@pytest.mark.parametrize("i", [1, 6, 12, 18])
def test_a_roll_is_its_weight_the_floor_and_the_amber(app, monkeypatch, i):
    g = _level(app, i)
    place = g.place()
    assert place == sound.PLACES[LEVELS[i].world]
    ears = _Ears(g, monkeypatch)
    for cube, d in rules.solve(g.level)[:2]:
        ears.clear()
        _roll(g, d, cube)
        extra = {"tb_press", "tb_slide", "tb_pour", "tb_gulp", "tb_lock", "tb_split", "tb_creak"}                # (whatever a floor does)
        heard = [n for n in ears.names if n not in extra]
        assert heard == ["tb_tick", "tb_thud", sound.GROUND[place], "tb_ring"], heard
        stands = g.state[0] == 1 or g.state[3] == rules.STAND             # (it was parted as it stood)
        assert ears.named("tb_ring")[0][2] == sound.NOTE["stand" if stands else "lie"]
        assert ears.rumbles[0] == tb.RUMBLE["stand" if stands else "lie"]
        assert all(abs(p[3]) <= 0.5 for p in ears.plays)
    assert list(ears.loops) == [sound.air(place)] and ears.loops[sound.air(place)] == pytest.approx(sound.BED_LEVEL[place], abs=0.02)


def _to_plate(g):
    """Play on until a plate has been stepped on; the groups it has moved."""
    for cube, d in rules.solve(g.level):
        was = g.state[-1]
        if cube is not None and cube != g.active:
            g._set_active(cube)
        g._start_roll(d)
        while g.phase == "roll":
            g.update(1 / 60)
        if g.state[-1] != was:
            return [k for k in g.level.groups if (g.state[-1] ^ was) >> k & 1], g.state[-1]
        _pass(g, 0.2)
    raise AssertionError("there is no plate on the way")


@pytest.mark.parametrize("i", [7, 13])
def test_a_plate_moves_its_bridge_once(app, monkeypatch, i):
    g = _level(app, i)
    ears = _Ears(g, monkeypatch)
    ice = g.place() == "frost"
    groups, mask = _to_plate(g)
    _pass(g, 1.4)
    up = [k for k in groups if mask >> k & 1]
    assert [p[2] for p in ears.named("tb_press")] == [sound.PLATE[k] for k in groups]
    assert len(ears.named("tb_slide")) == len(groups) and len(ears.named("tb_lock")) == len(up)
    assert len(ears.named("tb_pour")) == (0 if ice else len(up)) and len(ears.named("tb_gulp")) == (0 if ice else len(groups) - len(up))
    assert ears.rumbles.count(tb.RUMBLE["plate"]) == 1 and ears.rumbles.count(tb.RUMBLE["bridge"]) == len(up) > 0


def test_a_move_that_is_not_possible_one_that_is_taken_back_and_a_hint(app, monkeypatch):
    g = _level(app, 4)
    ears = _Ears(g, monkeypatch)
    _roll(g, rules.solve(g.level)[0][1])
    ears.clear()
    g._undo()
    _pass(g, 0.4)
    assert ears.names == ["tb_undo"] and ears.rumbles == [tb.RUMBLE["undo"]]
    ears.clear()
    g._show_hint()
    _pass(g, 0.2)
    assert ears.names == ["tb_hint", "tb_ring"] and not ears.rumbles, "and the third star goes"
    ears.clear()
    g._show_hint()
    _pass(g, 0.2)
    assert ears.names == ["tb_hint"], "that is all it costs"


def test_the_way_home(app, monkeypatch):
    g = _level(app, 0)
    ears = _Ears(g, monkeypatch)
    for _cube, d in rules.solve(g.level):
        _roll(g, d, wait=0.3)
    _pass(g, 0.8)
    assert g.phase == "win" or g.over
    assert ears.names.count("tb_home") == 1 and ears.rumbles.count(tb.RUMBLE["home"]) == 1


def test_clay_complains_before_it_breaks(app, monkeypatch):
    """Lying across baked clay is a warning, standing on it is the end."""
    g = _level(app, 6)
    ears = _Ears(g, monkeypatch)
    todo, way = [g.state], {g.state: ()}
    while todo:
        s = todo.pop(0)
        for d in range(4):
            got = rules.step(g.level, s, d, 0)
            if got is None or got.won:
                continue
            thin = [c for c in rules.cells(got.state) if g.level.tiles.get(c, (None,))[0] == rules.FRAGILE]
            if thin and not got.fell:
                for k in (*way[s], d):
                    ears.clear()
                    _roll(g, k)
                assert ears.names.count("tb_creak") == 1 and tb.RUMBLE["creak"] in ears.rumbles and "tb_crack" not in ears.names
                return
            if not got.fell and got.state not in way:
                way[got.state] = (*way[s], d)
                todo.append(got.state)
    raise AssertionError("no clay to lie on")


def test_far_sounds_keep_their_own_time_and_chance(app, monkeypatch):
    for world, place in enumerate(sound.PLACES):
        g = _level(app, world * 6)
        ears = _Ears(g, monkeypatch)
        g._far_t = 1.0
        state = random.getstate()
        for _ in range(60 * 60):
            g._sounds(1 / 60)
        assert set(ears.names) <= {n for n, _v in sound.FAR[place][0]} and 3 <= len(ears.plays) <= 12, place
        assert random.getstate() == state, "nobody else's chance is used"


def test_one_air_gives_way_to_the_next(app, monkeypatch):
    g = _level(app, 5)
    g.load_level(6)
    ears = _Ears(g, monkeypatch)
    g.update(1 / 60)
    assert set(ears.loops) == {"tb_air_meadow", "tb_air_dusk"} and ears.loops["tb_air_meadow"] > ears.loops["tb_air_dusk"]
    _pass(g, 2.0)
    ears.clear()
    g.update(1 / 60)
    assert ears.loops == {"tb_air_dusk": pytest.approx(sound.BED_LEVEL["dusk"])}


def test_what_goes_into_a_lake_is_heard_going_in(engine, monkeypatch):  # noqa: F811
    for i, name in ((3, "tb_splash"), (13, "tb_ice")):
        g = _open(engine, i)
        ears = _Ears(g, monkeypatch)
        _ruin(engine, g, "void")
        _until(engine, lambda g=g: g.phase == "drop", step=1 / 60)
        assert ears.names.count("tb_fall") == 1 and ears.names.count(name) == 1
        assert not {"tb_splash", "tb_ice"} - {name} & set(ears.names)
        assert ears.rumbles.count(tb.RUMBLE["fall"]) == ears.rumbles.count(tb.RUMBLE["splash"]) == 1


def test_a_level_that_stands_already_does_not_sound_as_if_it_rose(engine, monkeypatch):  # noqa: F811
    g = _open(engine, cleared=4)
    ears = _Ears(g, monkeypatch)
    g.load_level(2)
    engine.step(60, 1 / 60)
    assert ears.names.count("tb_rising") == 1
    ears.clear()
    g._enter_select()
    g.sel = 2
    engine.step(30, 1 / 60)
    g.load_level(2)
    engine.step(60, 1 / 60)
    assert g.phase in ("idle", "intro") and "tb_rising" not in ears.names and "tb_thud" in ears.names


# ---------------------------------------------------------------- how heavy it is
def _give(cells, speed, seconds, level=0, **on):
    """How far the floors of a level are down from frame to frame, after something has come down on ``cells``."""
    w = motion3d.Weight(art3d.Board(LEVELS[level], level))
    w.land(cells, speed)
    out = []
    for _ in range(round(seconds * 120)):
        w.update(1 / 120, cells, **on)
        out.append(w.low.copy())
    return w, np.array(out)


def test_a_floor_gives_a_little_and_comes_back():
    cell = LEVELS[0].start
    drop, roll, cube = (_give([cell], motion3d.FALL[k], 1.2) for k in ("drop", "whole", "cube"))
    n = drop[0].board.where[cell]
    most = [low[:, n].max() for _w, low in (drop, roll, cube)]
    assert most[0] > most[1] > most[2] > 0.008 and most[0] <= motion3d.MOST + motion3d.SAG
    for w, low in (drop, roll, cube):
        assert low[-1, n] == pytest.approx(motion3d.LOAD, abs=1e-3), "it stays down a little under the weight"
        assert np.abs(np.delete(low[-1], n)).max() < 1e-3, "and the others are back"
        assert np.unravel_index(np.abs(low).argmax(), low.shape)[1] == n
        beside = [i for i, c in enumerate(w.board.order) if abs(c[0] - cell[0]) + abs(c[1] - cell[1]) == 1]
        assert all(0.2 < low[:, i].max() / low[:, n].max() < 0.5 for i in beside)


def test_steps_in_a_row_never_add_up():
    """However fast somebody plays, no floor gives more than ``MOST``: it must not look like one that breaks."""
    board = art3d.Board(LEVELS[0], 0)
    w = motion3d.Weight(board)
    hand = random.Random(3)
    for _ in range(300):
        w.land([hand.choice(board.order)], motion3d.FALL["drop"])
        for _ in range(4):
            w.update(1 / 60, ())
            assert w.low.min() >= -0.5 * motion3d.MOST - 1e-9 and w.low.max() <= motion3d.MOST + motion3d.LOAD + 1e-9


def test_the_block_goes_along_with_its_floors():
    board = art3d.Board(LEVELS[0], 0)
    w = motion3d.Weight(board)
    a = next(c for c in board.order if (c[0] + 1, c[1]) in board.where)
    b = (a[0] + 1, a[1])
    w.load[board.where[a]], w.load[board.where[b]] = 0.01, 0.03
    m = w.ride((a, b))
    for cell, low in ((a, 0.01), (b, 0.03)):
        at = np.array([*board.places[board.where[cell]], 1.0])
        assert (m @ at)[1] - at[1] == pytest.approx(-low, abs=1e-9)
    assert np.allclose(w.ride((a, b), 0.0), np.eye(4)) and np.allclose(w.ride(()), np.eye(4))


def test_a_block_rocks_on_its_edge_and_never_through_the_floor():
    s = motion3d.Swing(2)
    way = np.array((1.0, 0.0, 0.0))
    edge = motion3d.leading_edge([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)], way)
    assert np.allclose(edge, (1.0 + tp.HALF, 0.0, 0.0))
    s.land(edge, way)
    corners = np.array([(x, y, z, 1.0) for x in (-0.5, 1.5) for y in (0.0, 1.0) for z in (-0.5, 0.5)])
    most = 0.0
    for _ in range(60):
        s.update(1 / 120)
        y = (corners @ s.matrix().T)[:, 1]
        assert y.min() > -1e-3
        most = max(most, y[corners[:, 1] == 0].max())
    assert 0.004 < most < 0.05 and np.allclose(s.matrix(), np.eye(4))


def test_the_lights_in_the_amber_are_thrown_about_but_stay_inside():
    s = motion3d.Swing(2)
    far = 0.0
    for i in range(240):
        x = 3.0 * min(1.0, i / 40)                          # it moves, and then it stops
        got = s.throw([(x, 0.5, 0.0), (x, 1.5, 0.0)], 1 / 120)
        far = max(far, *(float(np.linalg.norm(v)) for v in got))
    assert 0.01 < far <= motion3d.LOOSE + 1e-9
    assert max(float(np.linalg.norm(v)) for v in got) < 0.01


def test_a_move_that_is_taken_back_is_the_same_roll_the_other_way():
    level = LEVELS[0]
    for d in range(4):
        got = rules.step(level, level.initial(), d, 0)
        if got is None or got.fell:
            continue
        dx, dz = rules.DIRS[d]
        a = art3d.pose(level, level.initial(), 0)
        edge = np.array(tp.place(level, level.start, 0.0)) + np.array((dx, 0.0, -dz)) * 0.5
        b = m3.translate(*edge) @ m3.rotate_axis(np.cross((0.0, 1.0, 0.0), (dx, 0.0, -dz)), math.pi / 2) @ m3.translate(*-edge) @ a
        r = motion3d.Rewind(b, a)
        assert r.ok and np.allclose(r.matrix(), b, atol=1e-6)
        low, corners = 0.0, np.array([(x, y, z, 1.0) for x in (-0.5, 0.5) for y in (-1.0, 1.0) for z in (-0.5, 0.5)])
        while r.update(1 / 240):
            low = min(low, float((corners @ r.matrix().T)[:, 1].min()))
        assert low > -1e-3, "it rolls over its edge, not through the floor"
        assert np.allclose(r.matrix(), a, atol=1e-6)
    assert not motion3d.Rewind(np.eye(4), np.eye(4)).ok and not motion3d.Rewind(np.eye(4), m3.rotate_y(math.pi / 2)).ok


def test_taking_back_rolls_the_block_and_the_game_does_not_wait_for_it(engine):  # noqa: F811
    g = _open(engine, 4)
    before = g.state
    d = rules.solve(g.level)[0][1]
    _go(engine, g, None, d)
    engine.step(60, 1 / 60)
    there = g.view.bodies()[0][1][:3, 3].copy()
    g._undo()
    assert g.state == before and g.phase == "idle", "the game is back at once"
    engine.step(1, 1 / 60)
    first = g.view.bodies()[0][1][:3, 3].copy()
    assert np.linalg.norm(first - there) < 0.8 and g.view.rewind
    engine.step(20, 1 / 60)
    home = art3d.pose(g.level, before, 0)[:3, 3]
    assert not g.view.rewind and np.linalg.norm(g.view.bodies()[0][1][:3, 3] - home) < 0.03
    g._undo()                                               # with nothing left to take back
    engine.step(2, 1 / 60)
    assert not g.view.rewind


def test_a_wave_of_light_runs_out_and_is_gone():
    places = art3d.Board(LEVELS[8], 8).places
    at = places[0]
    seen = np.array([motion3d.wave(places, at, t) for t in np.arange(0.0, 2.5, 1 / 60)])
    assert seen.min() >= 0.0 and seen.max() <= 1.0 and seen[-1].max() < 0.02
    far = np.hypot(places[:, 0] - at[0], places[:, 2] - at[2])
    first = np.array([np.argmax(seen[:, i] > 0.02) for i in range(len(places))])
    assert (np.diff(first[np.argsort(far, kind="stable")]) >= 0).all(), "the near floors first"


# ---------------------------------------------------------------- who lives there
@pytest.fixture(scope="module")
def shores():
    """A level of every world, without a window."""
    shared, bare = art3d.Shared(None), art3d.lk.dress
    kits = {key: art3d.Kit(shared, key) for key in sound.PLACES}
    art3d.lk.dress = DRESS
    try:
        return {key: view3d.Site(kits[key], i) for i, key in zip((2, 11, 14, 21), sound.PLACES, strict=True)}
    finally:
        art3d.lk.dress = bare


class _Quiet:
    """Counts what would be drawn."""

    def __init__(self):
        self.calls, self.mats = 0, []

    def draw(self, _data, _mat, m=None, _tint=None):
        self.calls += 1
        self.mats.append(np.asarray(m, float).reshape(1, 4, 4))

    def draw_instanced(self, _data, _mat, mats, tints=None):
        self.calls += 1
        self.mats.append(np.asarray(mats, float))
        assert tints is None or len(tints) == len(mats)


def _met(life):
    """Whoever has just been heard: a point (x, z) for each."""
    out = [p for p, *_ in life.leaps] + [np.array(it[1:3]) for it in life.rings if not life.leaps] + [np.array(it[1:3]) for it in life.glows]
    out += [it[1][0] for it in life.cracks] + ([life.shoal[0]] if life.shoal is not None else [])
    return out


@pytest.mark.parametrize("place", sound.PLACES)
def test_whoever_is_heard_is_there_on_that_side_and_leaves_again(shores, place):
    site = shores[place]
    for name, _volume in sound.FAR[place][0]:
        if name == "tb_bell":                               # (it hangs in a temple that nobody sees)
            continue
        sides, came = [], 0
        for n in range(12):
            life = life3d.Life(n)
            life.update(1 / 60, site)
            pan = 0.5 if n % 2 else -0.5
            drift, still = len(life.drift.alive), None if life.fly is None else life.fly["goal"].copy()
            life.heard(name, pan)
            life.update(1 / 60, site)
            spots = _met(life)
            if name == "tb_gust":
                came += len(life.drift.alive) > drift
            elif name == "tb_swallow":
                came += len(life.birds) >= 3
            elif name == "tb_dragonfly":
                came += not np.allclose(life.fly["goal"], still)
            else:
                came += len(spots) > 0
                sides += [float((np.array((p[0], 0.0, p[1])) - (life.middle[0], 0.0, life.middle[1])) @ life.right) * pan > 0 for p in spots[:1]]
            for _ in range(60 * 5):
                life.update(1 / 60, site)
            assert not _met(life) and not life.birds, name
        assert came >= 10, name
        assert name == "tb_hum" or all(sides), "where it is heard, it is seen"


@pytest.mark.parametrize("place", sound.PLACES)
@pytest.mark.parametrize("turn", range(4))
def test_whoever_is_heard_is_in_the_picture_and_not_behind_a_pillar(shores, place, turn):
    site = shores[place]
    mid, distance, up = art3d.framing(site.level)
    yaw = art3d.YAW + turn * math.pi / 2
    cam = art3d.aimed(np.array((mid[0], 0.35, mid[2])), distance, yaw, up=up)
    eye, frame = np.array(cam.position, float), cam.projection(16 / 9) @ cam.view()
    cells = site.lake.plan.cells
    life = life3d.Life(7)
    life.update(1 / 60, site, yaw, False, eye, frame)
    seen = 0
    for n in range(8):
        for name, _volume in sound.FAR[place][0]:
            life.rings, life.leaps, life.glows, life.cracks, life.shoal = [], [], [], [], None
            life.heard(name, 0.5 if n % 2 else -0.5)
            for x, z in _met(life)[:1]:
                q = frame @ (x, tp.WATER, z, 1.0)
                assert q[3] > 0 and max(abs(q[0]), abs(q[1])) < q[3], (name, "out of the picture")
                line = np.array((x, tp.WATER, z)) + (eye - (x, tp.WATER, z)) * np.linspace(0.0, -tp.WATER / (eye[1] - tp.WATER), 100)[:, None]
                assert not (np.abs(line[:, None, [0, 2]] - cells[None]).max(axis=2) < tp.HALF).any(), (name, "behind a pillar")
                seen += 1
    assert seen >= (4 if place != "dusk" else 3)


@pytest.mark.parametrize("place", sound.PLACES)
def test_nobody_hides_a_floor_and_fish_stay_in_the_water(shores, place):
    site = shores[place]
    plan = site.lake.plan
    life, folk = life3d.Life(5), life3d.Folk(art3d.Shared(None))
    camera = type("Eye", (), {"view": staticmethod(lambda: m3.rotate_x(0.8))})

    class Bits:
        puff = ripple = crack = None

    hand = random.Random(1)
    for frame in range(60 * 12):
        if frame % 40 == 0:
            life.heard(hand.choice(sound.FAR[place][0])[0], hand.choice((-0.5, 0.5)))
            life.felt([tuple(site.board.places[hand.randrange(len(site.board.order))])], 1.0)
        life.update(1 / 60, site)
        if frame % 12:
            continue
        rec = _Quiet()
        life.draw(rec, folk, Bits, camera)
        assert 0 < rec.calls < 90
        for m in rec.mats:
            assert np.isfinite(m).all()
        if place != "frost":                                # (snow falls on everything)
            at = np.concatenate([m[:, :3, 3] for m in rec.mats])
            near = plan.distance(at[:, 0], at[:, 2]) < 0.3
            assert not near.any() or at[near, 1].max() < -1.0, "nobody is in front of a floor"
        if life.swim is not None:
            deep = life._at(plan.h, *life.swim["at"].T) < tp.WATER
            assert deep.all() and (life._at(plan.away, *life.swim["at"].T) > 0.0).all(), "no fish is on land or in a pillar"
    if place != "frost":
        assert len(life.rings) <= 14


def test_life_has_a_chance_of_its_own_and_keeps_still_when_asked(shores):
    state = random.getstate(), np.random.get_state()[1].tolist()
    folk = life3d.Folk(art3d.Shared(None))
    camera = type("Eye", (), {"view": staticmethod(lambda: np.eye(4))})
    for place, site in shores.items():
        for density in (0.0, 1.0):
            life = life3d.Life(2, density)
            life.update(1 / 60, site)
            for name, _v in sound.FAR[place][0]:
                life.heard(name, 0.5)
            life.update(1 / 30, site, calm=True)
            assert not _met(life) and not life.birds and not len(life.snow.alive) and not len(life.drift.alive)
            rec = _Quiet()
            life.draw(rec, folk, effects3d.Bits(art3d.Shared(None)), camera, calm=True)
            assert rec.calls == (2 if life.moths is not None else 0), "only moths, sitting on their lanterns"
        life = life3d.Life(2, 0.0)
        life.update(1 / 60, site)
        for _ in range(120):
            life.update(1 / 60, site)
        assert not len(life.snow.alive) and (life.specks is None or not len(life.specks["at"])), "no snow or sparks at Particles 0"
    assert (random.getstate(), np.random.get_state()[1].tolist()) == state


def test_fish_make_off_when_the_block_comes_down(shores):
    life = life3d.Life(1)
    life.update(1 / 60, shores["meadow"])
    x, z = life.swim["at"][0]
    was = np.hypot(*(life.swim["at"] - (x + 0.3, z)).T)
    life.startle(x + 0.3, z, life3d.SHY)
    for _ in range(50):
        life.update(1 / 60, shores["meadow"])
    now = np.hypot(*(life.swim["at"] - (x + 0.3, z)).T)
    assert life.swim["scared"].max() < 0.5 and now[was < 1.0].min() > was[was < 1.0].min()


def test_lilies_ride_on_rings_and_nothing_else_moves_them(shores):
    life = life3d.Life(1)
    site = shores["meadow"]
    life.update(1 / 60, site)
    mats, _tints = site.lake.things["pad", 0]
    assert np.array_equal(life.bob(mats), mats)
    x, z = mats[0, 0, 3], mats[0, 2, 3]
    life.ring(float(x) + 1.0, float(z), 1.0)
    most = 0.0
    for _ in range(90):
        life.update(1 / 60, site)
        most = max(most, float(np.abs(life.bob(mats)[:, 1, 3] - mats[:, 1, 3]).max()))
    assert 0.004 < most < 0.15


# ---------------------------------------------------------------- what it leaves in the air
def test_particles_can_be_switched_off(engine):  # noqa: F811
    was = engine.settings["particles"]
    engine.settings["particles"] = 0.0
    try:
        g = _open(engine, 6)
        _ruin(engine, g, "fragile")
        for _ in range(40):
            engine.step(1, 1 / 30)
            assert not any(len(pool.alive) for pool in g.view.fx3d.pools)
            assert not len(g.view.life.snow.alive)
    finally:
        engine.settings["particles"] = was


def test_gold_goes_up_and_water_runs_down(shores):
    fx = effects3d.Effects(1, 1.0)
    fx.home((0.0, 0.1, 0.0))
    fx.pour([(3.0, tp.WATER + 1.5, 0.0)] * 20, 0.2)
    gold, water = fx.gold.pos[fx.gold.alive][:, 1].mean(), fx.drops.pos[fx.drops.alive][:, 1].mean()
    assert len(fx.gold.alive) > 60 and len(fx.drops.alive) > 40
    for _ in range(15):
        for pool in fx.pools:
            pool.update(1 / 60)
    assert fx.gold.pos[fx.gold.alive][:, 1].mean() > gold + 0.2 and fx.drops.pos[fx.drops.alive][:, 1].mean() < water - 0.1
    fx.frozen = True
    fx.drops.clear()
    fx.pour([(3.0, tp.WATER + 1.5, 0.0)] * 20, 0.2)
    assert not len(fx.drops.alive), "nothing runs off anything in the frost"


def test_the_gamepad_can_do_what_it_is_asked():
    for kind, (low, high, ms) in tb.RUMBLE.items():
        assert 0.0 <= low <= 1.0 and 0.0 <= high <= 1.0 and max(low, high) > 0.1 and 40 <= ms <= 600, kind
    assert set(re.findall(r'self\.feel\("(\w+)"', Path(tb.__file__).read_text())) | {"stand", "lie"} == set(tb.RUMBLE)
