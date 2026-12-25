"""Tumble Block's feel: every sound is there and clean, each moment is heard once and felt once, the menus are silent, floors
give and plates spring only for the eye, and reduced motion keeps every sound."""

import random
import re
from pathlib import Path

import numpy as np
import pytest

from arcadium.core import mix, recorded
from arcadium.games.base import by_id
from arcadium.games.block_roll import art3d, motion3d, rules, sound
from arcadium.games.block_roll import game as tb
from arcadium.games.block_roll.levels import LEVELS

from .test_tumble_block_3d import _go, _open, _ruin, _state, _until, engine  # noqa: F401 - the engine window, once for these tests too


# ---------------------------------------------------------------- the sounds themselves
def test_the_loops_repeat_without_a_seam():
    for key, make in sound.loops().items():
        x = make(22050)
        step = np.abs(np.diff(x, axis=0)).mean(axis=0).max()
        assert np.abs(x[0] - x[-1]).max() < step * 5 + 1e-3, key
        assert x.dtype == np.float32 and 0.3 < np.abs(x).max() <= 0.55 and abs(x.mean()) < 0.01, key


def test_every_sound_the_game_asks_for_exists_is_its_own_and_is_clean():
    assert sound.PLACES == art3d.PLACES and set(sound.PLACES) == set(sound.BEDS) == set(sound.BED_LEVEL) == set(sound.FAR)
    asked = set(sound.SOON) | {name for what in sound.FAR.values() for name, _v in what}
    for name in ("game.py", "view3d.py"):
        text = (Path(tb.__file__).parent / name).read_text()
        asked |= set(re.findall(r'"(tb_[a-z_]+)"', text))
        assert all(n.startswith("tb_") for n in re.findall(r'audio\.play\(f?"(\w+)', text)), "no shared sound is left"
        assert "audio.note" not in text
    asked |= {f"tb_{shape}_{way}" for shape in ("round", "square") for way in ("up", "down")}
    assert asked - {"tb_air_"} == set(sound.SHOTS)
    assert not set(sound.SHOTS) & set(recorded.effects()), "an old recording would be played instead"
    for name, recipe in sound.SHOTS.items():
        assert name in mix.ROLE_OF or mix.role_of(name) == "action", name
        signal, loudness, room = recipe(22050, np.random.default_rng(1), 1.0)
        assert np.isfinite(signal).all() and np.abs(signal).max() > 0, name
        assert -40.0 < loudness < 0.0 and 0.0 <= room <= 1.0, name
        most = 3.2 if mix.role_of(name) == "place" else 1.7 if name == "tb_complete" else 1.0 if name == "tb_goal" else 0.6
        assert 0.1 < len(signal) / 22050 <= most, name
    assert {mix.role_of(n) for n in ("tb_roll", "tb_clay", "tb_thin")} == {"routine"}


# ---------------------------------------------------------------- one moment, one sound
class _Ears:
    """Records what the game asks the audio and the gamepad for."""

    def __init__(self, g, monkeypatch):
        self.plays, self.loops, self.rumbles = [], {}, []
        monkeypatch.setattr(g.app.audio, "play", lambda name, volume=1.0, pitch=1.0, pan=0.0, cooldown=0.0: self.plays.append((name, pitch)))
        monkeypatch.setattr(g.app.audio, "loop", lambda key, make, volume, pan=0.0: self.loops.__setitem__(key, volume))
        monkeypatch.setattr(g.input, "rumble", lambda *a: self.rumbles.append(a))

    def heard(self):
        out = [n for n, _p in self.plays if n != "bell"]                       # (a trophy's)
        self.plays.clear()
        return out


def _play(app, level, calm=False):
    app.settings["reduced_motion"] = calm
    app.storage.game("block_roll")["seen_help"] = True
    app.launch(by_id("block_roll"))
    g = app.current_game
    g.load_level(level)
    g._far_t = 1e9                                          # nothing far off, unless it is what the test is about
    _wait(app, g)
    return g


def _wait(app, g, phase="idle"):
    for _ in range(600):
        if g.phase == phase or g.over:
            return
        app.step(1, 1 / 60)
    raise AssertionError("it never happened")


def _move(app, g, cube, d):
    if cube is not None and cube != g.active:
        g._set_active(cube)
    assert g._start_roll(d)
    app.step(1, 1 / 60)
    for _ in range(600):
        if g.phase in ("idle", "win"):
            return
        app.step(1, 1 / 60)


@pytest.mark.parametrize("i", [0, 7, 12, 18, 19])
def test_a_whole_level_has_one_sound_a_move(app, monkeypatch, i):
    g = _play(app, i)
    ears = _Ears(g, monkeypatch)
    for cube, d in rules.solve(g.level):
        got = rules.step(g.level, g.state, d, cube or 0)
        _move(app, g, cube, d)
        said = ears.heard()
        assert len(said) == (2 if got.split else 1), (said, got.toggled, got.split, got.merged, got.won)
        if got.won:
            assert said == ["tb_goal"]
        elif got.split:
            assert said == ["tb_split", "tb_roll"], "the splitter, and then the two cubes come down as one"
        elif got.merged:
            assert said == ["tb_join"]
        elif got.toggled:
            assert re.fullmatch(r"tb_(round|square)_(up|down)", said[0])
        else:
            assert said[0] in ("tb_roll", "tb_clay", "tb_thin")
    assert len(ears.rumbles) >= len(rules.solve(g.level))


def test_the_end_of_a_level_is_one_sound_or_the_trophys_bell(app, monkeypatch):
    for first in (True, False):
        g = _play(app, 0)
        ears = _Ears(g, monkeypatch)
        for cube, d in rules.solve(g.level):
            _move(app, g, cube, d)
        ears.heard()
        app.step(90, 1 / 60)
        assert g.over and ears.heard().count("tb_complete") == (0 if first else 1)


@pytest.mark.parametrize(("i", "why", "name"), [(3, "void", "tb_fall"), (6, "fragile", "tb_break"), (13, "void", "tb_fall")])
def test_losing_the_block_is_heard_once_and_so_is_coming_back(app, monkeypatch, i, why, name):
    g = _play(app, i)
    ears = _Ears(g, monkeypatch)
    heard = ears.heard
    _ruin(app, g, why)
    said = heard()
    assert said[-1] == name and said.count(name) == 1
    _wait(app, g, "drop")
    _wait(app, g)
    assert heard() == ["tb_set"], "no splash in the classic window: it has no lake"


def test_thin_ice_and_the_lake_under_it(app, engine, monkeypatch):  # noqa: F811
    for level, name in ((3, "tb_splash"), (14, "tb_plunge")):
        g = _open(engine, level)
        ears = _Ears(g, monkeypatch)
        g._far_t = 1e9
        _ruin(engine, g, "void")
        _until(engine, lambda g=g: g.phase != "fall", step=1 / 60)
        said = ears.heard()
        assert said.count(name) == 1 and said[-2:] == ["tb_fall", name]


def test_help_refusals_and_silence(app, monkeypatch):
    g = _play(app, 19)
    ears = _Ears(g, monkeypatch)
    g._rotate(1)
    g._rotate(-1)
    press = {b.key: b for b in g.buttons}                   # a button is silent; only what it does is heard
    g._press_button(press["rot_l"])
    assert ears.heard() == []
    g._press_button(press["restart"])
    assert ears.heard() == []
    _wait(app, g)
    assert ears.heard() == ["tb_set"]
    g._show_hint()
    assert ears.heard() == ["tb_hint"]
    _move(app, g, None, rules.solve(g.level)[0][1])
    ears.heard()
    g._undo()
    assert ears.heard() == ["tb_undo"]
    monkeypatch.setattr(rules, "step", lambda *a: None)
    monkeypatch.setattr(tb, "step", lambda *a: None)
    g._start_roll(0)
    assert ears.heard() == ["tb_no"]


def test_the_level_select_is_silent(app, monkeypatch):
    app.storage.game("block_roll")["seen_help"] = True
    tb.TumbleBlock._resume = None
    app.launch(by_id("block_roll"))
    g = app.current_game
    assert g.screen == "select"
    ears = _Ears(g, monkeypatch)
    for i in (1, 7, 23):                                    # the cursor moves, and a locked level is asked for
        g.sel = i
        app.step(30, 1 / 30)
    g._start_selected()
    app.step(30, 1 / 30)
    assert g.screen == "select"
    assert not ears.plays and not ears.loops


def test_each_lake_has_its_air_and_something_across_it(app, monkeypatch):
    for i in (0, 6, 12, 18):
        g = _play(app, i)
        ears = _Ears(g, monkeypatch)
        state = random.getstate()
        g._far_t = 0.0
        g._sounds(1 / 60)
        place = sound.PLACES[LEVELS[i].world]
        assert list(ears.loops) == [sound.air(place)]
        assert ears.heard()[0] in {n for n, _v in sound.FAR[place]} and sound.FAR_EVERY[0] <= g._far_t <= sound.FAR_EVERY[1]
        assert random.getstate() == state, "nobody else's chance is used"


@pytest.mark.parametrize("level", [7, 14, 19])
def test_both_windows_play_the_same_game_and_say_the_same(app, engine, monkeypatch, level):  # noqa: F811
    runs = []
    for a in (app, engine):
        g = _open(a, level) if a is engine else _play(a, level)
        g._far_t = 1e9
        with monkeypatch.context() as m:
            ears, seen = _Ears(g, m), []
            g.level_time = 0.0                              # (the two took different times to open)
            for cube, d in rules.solve(g.level):
                _go(a, g, cube, d, step=1 / 60)
                if g.phase == "win":
                    break
                _until(a, lambda g=g: g.phase == "idle", step=1 / 60)
                seen.append(_state(g))
        runs.append((seen, [n for n, _p in ears.plays if n != "bell"]))
    assert runs[0][0] == runs[1][0] and runs[0][1] == runs[1][1]


# ---------------------------------------------------------------- what moves for the eye only
def test_a_floor_gives_and_comes_to_rest():
    t = np.linspace(0, motion3d.SETTLE + 0.1, 600)
    d = np.array([motion3d.give(x, 0.05) for x in t])
    assert d[0] == 0.0 and d.max() == pytest.approx(0.05, rel=0.1) and -0.02 < d.min() < 0 and not d[t >= motion3d.SETTLE].any()
    assert np.abs(np.diff(d)).max() < 0.005


@pytest.mark.parametrize("fps", [10, 30, 60, 144])
def test_a_plate_springs_past_and_settles_at_any_frame_rate(fps):
    s = motion3d.Spring()
    path = [s.update(motion3d.PLATE, 1 / fps) for _ in range(fps)]
    assert motion3d.PLATE < max(path) < 1.6 * motion3d.PLATE and path[-1] == pytest.approx(motion3d.PLATE, abs=1e-3)


def test_the_floor_and_the_block_on_it_dip_together_and_the_rules_positions_stay(engine):  # noqa: F811
    g = _open(engine, 0)
    v = g.view
    cube, d = rules.solve(g.level)[0]
    _go(engine, g, cube, d, step=1 / 60)
    drawn = []
    real = v.scene
    v.scene = lambda gfx, site, cam, bodies, *a, **k: drawn.append((bodies[0][1][1, 3], k["low"].max())) or real(gfx, site, cam, bodies, *a, **k)
    try:
        engine.step(3, 1 / 60)
        y, low = drawn[-1]
        assert low > 0.01 and v.bodies()[0][1][1, 3] - y == pytest.approx(low, abs=1e-6)
        engine.step(60, 1 / 60)
        assert not v.gives and drawn[-1][1] == 0.0 and drawn[-1][0] == v.bodies()[0][1][1, 3]
    finally:
        del v.scene


def test_reduced_motion_drops_what_only_decorates_and_keeps_every_sound(engine, monkeypatch):  # noqa: F811
    said = []
    for calm in (False, True):
        g = _open(engine, 7)
        engine.settings["reduced_motion"] = calm
        v, fx = g.view, g.view.fx3d
        fx.clear()
        v.gives = []
        g._far_t = 1e9
        with monkeypatch.context() as m:
            ears, air = _Ears(g, m), []
            for cube, d in rules.solve(g.level):
                _go(engine, g, cube, d, step=1 / 60)
                air.append(sum(len(p.alive) for p in (fx.sparks, fx.dust, fx.drops, fx.chips, fx.flakes, fx.motes)) + len(fx.rings) + len(v.gives))
                if g.phase == "win":
                    break
            said.append([n for n, _p in ears.plays if n != "bell"])
        assert any(air) != calm
    engine.settings["reduced_motion"] = False
    assert said[0] == said[1]


def test_every_lake_has_something_living_in_it_and_it_takes_nobodys_chance(engine):  # noqa: F811
    for i in (0, 6, 12, 18):
        g = _open(engine, i)
        fx = g.view.fx3d
        state = random.getstate()
        most = 0
        for _ in range(60):
            engine.step(1, 1 / 10)
            most = max(most, len(fx.motes.alive) + len(fx.rings))
        assert most > 0 and random.getstate() == state, i
