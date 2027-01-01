"""Blockfall's feel: every sound is there and clean, each moment is heard and felt once, a blow runs on through the stones and is over,
nothing you press is lost while rows burn, and whoever comes by is seen where they are heard and never before the window."""

import ast
import math
import random
import re
from pathlib import Path

import numpy as np
import pygame
import pytest

from arcadium.core import mix
from arcadium.core.audio import LOOP_CHANNELS
from arcadium.engine import mesh
from arcadium.games.blockfall import art3d, effects3d, halls3d, life3d, sound, view3d
from arcadium.games.blockfall import game as bf
from arcadium.games.blockfall import logic as L

from .test_blockfall_3d import FOUR, INFO, LONG, MARATHON, ULTRA, _deal, _open, _picture, _pixel, _state, engine, tools  # noqa: F401 - the engine window, once for these tests too

ASSETS = Path(bf.__file__).parents[2] / "assets" / "audio"
HUMS = {"bf_strain", "bf_sand"}
SOURCE = Path(bf.__file__).read_text(encoding="utf-8")
STEP = 1 / 60
HALLS = (*sound.HALLS, "eclipse")
GUESTS = [(hall, name) for hall in HALLS for name, _v in sound.FAR[hall][0]]


# ---------------------------------------------------------------- the sounds themselves
def test_the_loops_repeat_without_a_seam():
    assert set(sound.loops()) == {sound.air(h) for h in HALLS} | HUMS
    for key, make in sound.loops().items():
        x = make(22050)
        step = np.abs(np.diff(x, axis=0)).mean(axis=0).max()
        assert np.abs(x[0] - x[-1]).max() < step * 5 + 1e-3, key
        assert x.dtype == np.float32 and 0.3 < np.abs(x).max() <= 0.6 and abs(x.mean()) < 0.01, key


def test_every_sound_the_game_asks_for_exists_and_is_clean():
    assert set(art3d.LOOKS) == set(sound.BEDS) == set(sound.BED_LEVEL) == set(sound.FAR) == set(HALLS)
    far = {name for _hall, name in GUESTS}
    asked = far | set(sound.SOON) | {f"bf_row{n}" for n in (1, 2, 3, 4)} | set(re.findall(r'"(bf_[a-z0-9]{3,})"', SOURCE))
    assert asked == set(sound.SHOTS) | HUMS
    assert far == set(life3d.LASTS), "whatever is heard far off is seen there"
    assert set(sound.WHERE) | set(sound.LEAD) | (set(sound.TUNED)) <= far
    assert {k for k in mix.ROLE_OF if k.startswith("bf_")} <= set(sound.SHOTS)
    for name, recipe in sound.SHOTS.items():
        signal, loudness, room = recipe(22050, np.random.default_rng(1), 1.0)
        assert np.isfinite(signal).all() and 0.02 < len(signal) / 22050 < 7.0 and np.abs(signal).max() > 0, name
        assert -45.0 < loudness < 0.0 and 0.0 <= room <= 1.0, name


def test_every_recording_belongs_to_a_sound():
    """A file nobody asks for would never be heard, and its sound would stay a synthesized one."""
    takes = {f.name.split(".")[0] for f in (ASSETS / "sfx").glob("bf_*.ogg")}
    assert len(takes) > 30 and takes <= set(sound.SHOTS)
    assert {f.stem for f in (ASSETS / "loops").glob("bf_*.ogg")} == {sound.air(h) for h in HALLS} - {"bf_air_stars"}


def test_the_sounds_know_the_same_halls_as_the_picture():
    assert view3d.ROW_OUT == sound.OUT, "the rows go dark as they are heard to"
    for lines in range(0, 190):
        assert sound.hall(False, lines) == art3d.hall_of(MARATHON, lines) and sound.hall(True, lines) == art3d.hall_of(ULTRA, lines) == "eclipse"


def test_every_stone_has_a_note_and_rows_climb_a_scale():
    notes = {k: round(12 * math.log2(sound.note(k))) for k in L.KINDS}
    assert len(set(notes.values())) == 7 and {n % 12 for n in notes.values()} <= set(sound.SCALE)
    up = [sound.climb(n) for n in range(1, 40)]
    assert up[: sound.TOP] == sorted(set(up[: sound.TOP])) and max(up) < 5.0
    assert {round(12 * math.log2(p / up[0])) % 12 for p in up} <= {(b - a) % 12 for a in sound.SCALE for b in sound.SCALE}
    last = [sound.last(s) for s in range(bf.LAST, 0, -1)]
    assert last == sorted(last) and 0.4 < last[0] < last[-1] < 5.0, "the last seconds go up"


def test_the_gamepad_can_do_what_it_is_asked():
    for kind, (low, high, ms, weight) in bf.RUMBLE.items():
        assert 0.0 <= low <= 1.0 and 0.0 <= high <= 1.0 and max(low, high) > 0.1 and 30 <= ms <= 650 and weight > 0, kind
    asked = {name for line in SOURCE.splitlines() if "self.feel(" in line for name in re.findall(r'"(\w+)"', line)}
    assert asked | {f"row{n}" for n in (1, 2, 3, 4)} == set(bf.RUMBLE)


def test_the_target_scene_can_be_played():
    """Its stand-in for keyboard, pointer and gamepad knows everything the game asks for."""
    source = (Path(bf.__file__).parents[3] / "tools" / "demos" / "blockfall_target.py").read_text(encoding="utf-8")
    hands, = [n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == "Hands"]
    knows = {n.name for n in hands.body if isinstance(n, ast.FunctionDef)} | {n.target.id for n in hands.body if isinstance(n, ast.AnnAssign)} \
        | {t.id for n in hands.body if isinstance(n, ast.Assign) for t in n.targets}
    assert set(re.findall(r"\b(?:self\.input|inp)\.(\w+)", SOURCE)) <= knows


# ---------------------------------------------------------------- when they are heard, and what the gamepad does
class _Ears:
    """Records what the game asks the audio and the gamepad for."""

    def __init__(self, g, monkeypatch):
        self.g = g
        self.clear()
        monkeypatch.setattr(g.app.audio, "loop", self._loop)
        monkeypatch.setattr(g.app.audio, "play", self._play)
        monkeypatch.setattr(g.input, "rumble", lambda low, high, ms: self.rumbles.append((low, high, ms)))

    def _loop(self, key, _make, volume, pan=0.0):
        assert 0.0 < volume <= 1.0 and -1.0 <= pan <= 1.0, key
        self.loops[key] = volume

    def _play(self, name, volume=1.0, pitch=1.0, pan=0.0, cooldown=0.0):
        if name.startswith("bf_"):                                           # (menus and trophies have sounds of their own)
            assert 0.0 < volume <= 1.0 and 0.4 < pitch < 5.0 and -1.0 <= pan <= 1.0, (name, volume, pitch, pan)
            self.plays.append((name, volume, pitch, pan))

    def named(self, name):
        return [p for p in self.plays if p[0] == name]

    @property
    def names(self):
        return [p[0] for p in self.plays]

    def clear(self):
        self.loops, self.plays, self.rumbles = {}, [], []


def _classic(app, mode=MARATHON, lines=0, grid=None, piece=None):
    """A run in the classic window that has begun, with nothing far off."""
    app.settings["reduced_motion"] = False
    app.input.release_all()
    app.launch(INFO, mode)
    g = app.current_game
    _deal(g)
    app.step(16, 1 / 30)
    g.started, g.lines, g.level, g._far_t = True, lines, 1 + lines // 10, 1e9
    g.hall = sound.hall(g.ultra, lines)
    g._level.setdefault(sound.air(g.hall), 0.0)
    for i, row in enumerate(grid or ()):
        g.grid[L.ROWS - 1 - i] = [0 if c == "." else L.KINDS.index(c) + 1 for c in row]
    if piece is not None:
        g.piece = L.Piece(*piece)
        g._refresh_ghost()
    return g


def _pass(g, seconds):
    for _ in range(round(seconds * 60)):
        g.update(STEP)


def _felt(kind, k=1.0):
    low, high, ms, _weight = bf.RUMBLE[kind]
    return low * k, high * k, ms


def test_the_further_a_piece_is_dropped_the_harder_it_lands(app, monkeypatch):
    loud, shaken = [], []
    for y in (2, 10, 18):
        g = _classic(app, piece=("O", 0, 0, y))
        ears = _Ears(g, monkeypatch)
        g._hard_drop()
        drop, = ears.named("bf_drop")
        loud.append(drop[1])
        shaken.append(ears.rumbles[0][0])
        assert drop[3] < -0.3, "from the left, where it landed"
        assert len(ears.named("bf_set")) == len(ears.named("bf_note")) == 1
        assert bool(ears.named("bf_thud")) == (L.ROWS - 2 - y >= bf.FAR_DOWN), "only from high up does the frame feel it"
        assert len(ears.rumbles) == 1, "its settings closing isn't felt over the blow"
    assert loud == sorted(set(loud), reverse=True) and shaken == sorted(set(shaken), reverse=True)


def test_every_number_of_rows_has_a_sound_and_a_shake_of_its_own(app, monkeypatch):
    for n in (1, 2, 3, 4):
        lying = [*FOUR[:n], "II....OO.."]
        g = _classic(app, lines=3, grid=lying, piece=("I", 1, 6, 10))
        ears = _Ears(g, monkeypatch)
        g._hard_drop()
        assert g.state == "clear" and len(g.clear_rows) == n
        assert [x for x in ears.names if "row" in x] == [f"bf_row{n}"] and ears.rumbles[-1] == _felt(f"row{n}")
        assert not ears.named("bf_note") and not ears.named("bf_combo")
        _pass(g, 0.6)
        assert len(ears.named("bf_fall")) == 1, "what was left comes down"


def test_one_full_row_after_the_other_climbs(app, monkeypatch):
    g = _classic(app, lines=2)
    ears, heard = _Ears(g, monkeypatch), []
    for i in range(4):
        g.grid[L.ROWS - 1] = [1] * 9 + [0]
        g.grid[L.ROWS - 2] = [2] + [0] * 9
        g.piece = L.Piece("I", 1, 7, 6)
        g._refresh_ghost()
        ears.clear()
        g._hard_drop()
        _pass(g, 0.75)
        assert len(ears.named("bf_combo")) == (i > 0)
        heard += [p[2] for p in ears.named("bf_combo")]
        for y in range(L.ROWS):
            g.grid[y] = [0] * L.COLS
    assert heard == sorted(set(heard)) and len(heard) == 3


def test_a_piece_that_cannot_turn_says_so(app, monkeypatch):
    well = ["IIIII.IIII"] * 6
    g = _classic(app, grid=well, piece=("I", 1, 3, L.ROWS - 4))
    before = _state(g)
    ears = _Ears(g, monkeypatch)
    g._rotate(1)
    assert _state(g) == before and ears.names == ["bf_stuck"] and ears.rumbles == [_felt("stuck")]


def test_a_small_thing_never_cuts_a_big_one_short(app, monkeypatch):
    g = _classic(app)
    ears = _Ears(g, monkeypatch)
    g.feel("row4")
    g.feel("set")
    g.feel("drop")
    assert ears.rumbles == [_felt("row4")]
    g.feel("won")
    assert len(ears.rumbles) == 2
    _pass(g, 1.0)
    ears.clear()
    g.feel("set")
    assert ears.rumbles == [_felt("set")]


def test_the_last_seconds_of_ultra_are_counted(app, monkeypatch):
    g = _classic(app, ULTRA)
    ears = _Ears(g, monkeypatch)
    g.time_left, g._last_sec, before = 11.6, 12, g.grid
    g._gravity = lambda _dt: None
    _pass(g, 11.0)
    ticks = ears.named("bf_tick")
    assert len(ticks) == bf.LAST and [t[1] for t in ticks] == sorted(t[1] for t in ticks) and [t[2] for t in ticks] == sorted(t[2] for t in ticks)
    assert ears.rumbles == [_felt("tick")] * (bf.LAST // 2) and not ears.named("bf_time")
    _pass(g, 0.8)
    assert len(ears.named("bf_time")) == 1 and not ears.named("bf_won") and not ears.named("bf_out") and g.over and g.grid is before


def test_the_two_other_ends(app, monkeypatch):
    g = _classic(app, lines=bf.MARATHON_GOAL - 4, grid=[*FOUR, "II....OO.."], piece=LONG)
    ears = _Ears(g, monkeypatch)
    g._hard_drop()
    _pass(g, 0.6)
    assert g.over and len(ears.named("bf_won")) == 1 and _felt("won") in ears.rumbles and not {"bf_time", "bf_out", "bf_lost"} & set(ears.names)
    g = _classic(app)
    ears = _Ears(g, monkeypatch)
    g._die()
    g._die()
    _pass(g, 1.0)
    assert ears.names == ["bf_out", "bf_lost"] and ears.rumbles == [_felt("lost")]


def test_a_window_that_is_nearly_full_groans(app, monkeypatch):
    g = _classic(app)
    ears = _Ears(g, monkeypatch)
    g._gravity = lambda _dt: None
    _pass(g, 3.0)
    assert set(ears.loops) == {"bf_air_dawn"} and g.danger() == 0.0
    calm = ears.loops["bf_air_dawn"]
    for i in range(18):
        g.grid[L.ROWS - 1 - i][0] = 1
    ears.loops = {}
    _pass(g, 3.0)
    assert g.danger() > 0.8 and ears.loops["bf_strain"] > 0.1 and ears.loops["bf_air_dawn"] < calm


@pytest.mark.parametrize("mode", INFO.modes)
def test_no_more_than_the_mixer_has_room_for(app, monkeypatch, tools, mode):  # noqa: F811
    """A run of five minutes, or as long as it lasts, played by somebody who knows how: every hour's air comes and goes."""
    g = _classic(app, mode)
    ears, most, airs = _Ears(g, monkeypatch), 0, set()
    for i in range(60 * (118 if g.ultra else 170)):
        if g.over:
            break
        if g.state == "play" and g.piece is not None and i % 5 == 0:
            g.piece.rot, g.piece.x = tools.best_place(g.grid, g.piece.kind, False)
            g._refresh_ghost()
            g._hard_drop()
        ears.loops = {}
        g.update(STEP)
        most = max(most, len(ears.loops))
        airs |= {k for k in ears.loops if k.startswith("bf_air")}
    assert 2 <= most <= LOOP_CHANNELS and g.lines > 60 and len(ears.named("bf_hour")) == len(airs) - 1
    assert airs == ({"bf_air_eclipse"} if g.ultra else {sound.air(h) for h in sound.HALLS[:len(airs)]}) and (g.ultra or len(airs) >= 3)


def test_far_sounds_keep_their_own_time_and_chance(app, monkeypatch):
    for hall in HALLS:
        g = _classic(app, ULTRA if hall == "eclipse" else MARATHON, lines=30 * HALLS.index(hall) if hall != "eclipse" else 0)
        ears = _Ears(g, monkeypatch)
        g._ear, g._far_t = random.Random(4), 1.0
        state, dice = random.getstate(), g.rng.getstate()
        for _ in range(60 * 120):
            g._sounds(STEP)
        names, least, most = sound.FAR[hall]
        assert set(ears.names) == {n for n, _v in names} and 120 / most - 1 <= len(ears.plays) <= 120 / least + 2, hall
        assert all(a != b for a, b in zip(ears.names, ears.names[1:], strict=False)), "never the same one twice in a row"
        for name, _v, pitch, pan in ears.plays:
            assert pitch == 1.0 or name not in sound.TUNED, (name, "it plays notes, and the band is in G")
            assert pan == sound.WHERE[name] if name in sound.WHERE else 0.4 <= abs(pan) <= 0.85, (name, "it is on one side, where it can be seen")
        assert random.getstate() == state and g.rng.getstate() == dice, "nobody else's chance is used"


def test_nobody_disturbs_you_when_it_gets_close(app, monkeypatch):
    g = _classic(app)
    ears = _Ears(g, monkeypatch)
    g._gravity, g._far_t = lambda _dt: None, 0.5
    for i in range(17):
        g.grid[L.ROWS - 1 - i][0] = 1
    _pass(g, 8.0)
    assert not ears.plays
    for row in g.grid:
        row[0] = 0
    _pass(g, 4.5)
    assert len(ears.plays) == 1


# ---------------------------------------------------------------- nothing you press is lost
def _press(g, *keys, seconds=0.0):
    for k in keys:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
    g.app.step(1)
    for k in keys:
        pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))
    g.app.step(1 + round(seconds * 60))


def _burning(app, windowed):
    if windowed:
        g = _open(app, lines=2, grid=FOUR[:1] + ["II....OO.."], piece=("I", 1, 6, 10))
        g._far_t = 1e9
    else:
        g = _classic(app, lines=2, grid=FOUR[:1] + ["II....OO.."], piece=("I", 1, 6, 10))
    g.bag = L.Bag(random.Random(3))
    while g.bag.peek(1)[0] in "OIS":                                  # one that is seen to have been turned
        g.bag.pop()
    g._hard_drop()
    assert g.state == "clear" and g.piece is None
    return g


@pytest.mark.parametrize("windowed", (False, True))
@pytest.mark.parametrize(("keys", "turned", "moved"), [((pygame.K_LEFT,), 0, -1), ((pygame.K_UP,), 1, 0), ((pygame.K_z,), 3, 0), ((pygame.K_RIGHT, pygame.K_UP), 1, 1)])
def test_what_is_pressed_while_rows_burn_is_for_the_next_piece(app, engine, windowed, keys, turned, moved):  # noqa: F811
    g = _burning(engine if windowed else app, windowed)
    kind = g.bag.peek(1)[0]
    _press(g, *keys)
    assert g.state == "clear"
    for _ in range(40):
        if g.state == "play" and not g._kept:
            break
        g.app.step(1)
    g.app.step(1)
    p = g.piece
    assert (p.kind, p.rot, p.x) == (kind, turned, L.Piece(kind).x + moved) and not g._kept


def test_a_hold_is_kept_as_well_but_never_a_drop(app):
    g = _burning(app, False)
    first, second = g.bag.peek(2)
    _press(g, pygame.K_c)
    _press(g, pygame.K_SPACE)
    assert g._kept == ["hold"]
    g.app.step(30)
    assert g.hold_kind == first and g.piece.kind == second and g.pieces == 1 and g.piece.y < 4


def test_a_direction_that_is_held_slides_the_next_piece_at_once(app):
    g = _burning(app, False)
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LEFT, mod=0, unicode="", scancode=0))
    for _ in range(40):
        g.app.step(1)
        if g.state == "play" and g.piece is not None:
            break
    g.app.step(12)
    assert min(x for x, _y in g.piece.cells()) == 0, "it is at the wall already"
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_LEFT, mod=0, unicode="", scancode=0))
    g.app.step(1)
    assert g.das_dir == 0 and not g._kept


# ---------------------------------------------------------------- the weight of stones
def test_a_blow_runs_on_through_the_stones_and_is_over():
    fx = effects3d.Effects(1, 0.0)
    fx.strike("T", [(4, 20), (3, 21), (4, 21), (5, 21)], 16)
    near, far, seen = [], [], 0.0
    for _ in range(60):
        near.append(fx.lift(4, 22))
        far.append(fx.lift(9, 21))
        seen = max(seen, near[-1][1])
        fx.update(STEP)
    light = [[sum(k[0]) for k in place] for place in (near, far)]
    assert int(np.argmax(light[0])) < int(np.argmax(light[1])), "it gets there later"
    assert max(light[0]) > max(light[1]) > 3.02, "and weaker"
    assert 0.01 < seen <= effects3d.SAG and seen < 0.15 * art3d.CELL, "they give, but never into each other"
    assert not fx.waves and fx.lift(4, 22) == ((1.0, 1.0, 1.0), 0.0)


def test_a_higher_drop_is_a_harder_blow():
    def most(rows):
        fx = effects3d.Effects(1, 1.0)
        fx.strike("I", [(5, 23)], rows)
        return max(sum(fx.lift(4, 23)[0]), sum(fx.lift(5, 23)[0])), fx.lift(5, 23)[1], len(fx.pool.alive)

    small, big = most(1), most(18)
    assert all(a < b for a, b in zip(small, big, strict=True))


def test_light_runs_up_the_frame_and_a_row_after_the_other_keeps_it_warm():
    fx = effects3d.Effects(1, 1.0)
    fx.run()
    fx.rise(1.0)
    low = [fx.waves[0].on(3, L.ROWS - 1), fx.waves[0].on(3, L.HIDDEN)]
    for _ in range(30):
        fx.update(STEP)
    assert low[0] > 0.9 > 0.01 > low[1] and fx.runs
    heat = []
    for combo in (-1, 0, 1, 3, 6, 30):
        for _ in range(60):
            fx.update(STEP, combo)
        heat.append(fx.heat)
    assert not fx.runs and not fx.waves and heat[:2] == [0.0, 0.0] and heat[2:5] == sorted(heat[2:5]) and heat[2] > 0.1 and heat[-1] <= 1.0
    for _ in range(300):
        fx.update(STEP, -1)
    assert fx.heat < 0.01


class _Paper:
    """Stands in for the renderer: remembers what was drawn, and where."""

    def __init__(self):
        self.calls = []

    def draw(self, data, mat, m=None, tint=None):
        self.draw_instanced(data, mat, [np.eye(4) if m is None else m], tint)

    def draw_instanced(self, data, mat, mats, tints=None, **_kw):
        assert np.isfinite(mats).all() and (tints is None or np.isfinite(tints).all())
        self.calls.append((mat.name, np.asarray(mats), tints))


class _Bits:
    """Everything is a square here."""

    def __getattr__(self, name):
        return type("Material", (), {"name": name})()


def test_what_glows_in_the_frame_never_covers_the_field():
    fx, r = effects3d.Effects(1, 1.0), _Paper()
    fx.run()
    for i in range(36):
        fx.update(STEP, 12)
        fx._frame(r, _Bits())
        assert r.calls or i == 0
    for _name, mats, _tints in r.calls:
        for m in mats:
            x, y, w, h = m[0, 3], m[1, 3], m[0, 0] / 2, m[1, 1] / 2
            beside = abs(x) - w >= art3d.SIDE - 1e-6
            assert beside or y - h >= art3d.TOP - 1e-6 or y + h <= art3d.SILL + 1e-6, (x, y, w, h)


@pytest.mark.parametrize("fps", [30, 60, 144])
def test_a_blow_moves_the_hall_and_not_the_window(app, fps):
    g = _classic(app)
    sight = view3d.Sight(0.0)
    sight.event("drop", stone="I", cells=[(3, 23)], rows=18)
    dips = []
    for _ in range(fps):
        sight.step(g, 1 / fps)
        dips.append(sight.dip)
    assert -0.07 < min(dips) < -0.025 and max(map(abs, dips[-fps // 5:])) < 1e-3
    still, kicked = (art3d.camera(16 / 9, (0.0, d)) for d in (0.0, min(dips)))
    for x, y in ((-art3d.SIDE, art3d.SILL), (art3d.SIDE, art3d.TOP), (-art3d.LANCET, 3.0)):
        assert np.abs(np.subtract(art3d.on_screen(still, 16 / 9, x, y), art3d.on_screen(kicked, 16 / 9, x, y))).max() < 1e-6
    behind = [art3d.on_screen(c, 16 / 9, 12.0, 2.0, -60.0)[1] for c in (still, kicked)]
    assert 2.0 < abs(behind[0] - behind[1]) * 720 < 7.0, "what is far outside moves by a few pixels"


def test_a_piece_that_cannot_turn_shudders_and_is_straight_again(app):
    g = _classic(app)
    sight = view3d.Sight(0.0)
    sight.step(g, STEP)
    before = sight.hand.turn
    sight.event("stuck", way=1)
    assert sight.hand.turn == before + view3d.SHUDDER
    for _ in range(30):
        sight.step(g, STEP)
    assert abs(sight.hand.turn) < 0.05


def test_the_lamps_know_how_full_the_window_is(app):
    g = _classic(app)
    sight = view3d.Sight(0.0)
    sight.step(g, STEP)
    assert sight.power == 1.0
    for i in range(20):
        g.grid[L.ROWS - 1 - i][0] = 1
    for _ in range(300):
        sight.step(g, STEP)
    assert sight.power == pytest.approx(1.0 - view3d.DIM, abs=0.01)
    sight.event("clear", rows={y: ["I"] * 10 for y in (20, 21, 22, 23)}, spin=False)
    assert sight.power > 1.4 * (1.0 - view3d.DIM)
    sight.leaving = True
    assert sight.power < 1.0, "that light is for the next hour"


def test_with_reduced_motion_nothing_runs_gives_or_comes_by(app):
    g = _classic(app)
    sight = view3d.Sight(1.0)
    sight.step(g, STEP, True, "noon")
    was = [m.copy() for m in (sight.life.motes.x, sight.life.motes.y)]
    sight.event("drop", stone="I", cells=[(3, 23)], rows=18)
    sight.event("level")
    sight.event("heard", what="bf_orange", pan=0.6)
    for _ in range(100):
        sight.step(g, STEP, True, "noon")
        assert sight.dip == 0.0 and not sight.fx.waves and not sight.fx.runs and sight.life.quiet
        assert not sight.life.places({"a pool": np.eye(4)[None]})
    assert (sight.life.motes.x == was[0]).all() and (sight.life.motes.y == was[1]).all()


# ---------------------------------------------------------------- the halls by themselves
@pytest.fixture(scope="module")
def kits():
    """Every hall with whoever comes by, without a graphics card."""
    out = {}
    for hall in HALLS:
        kit = halls3d.Kit(None, hall)
        build, _dado = halls3d.ROOMS[hall]
        build(kit, [])
        life3d.furnish(kit)
        out[hall] = kit
    return out


def _rest(kit):
    return {name: np.stack(places) for name, places in kit.rest.items() if places}


def _seen(kit, name, m):
    """Where every corner of a thing is seen: on the window's plane, from where you stand."""
    p = np.concatenate([np.asarray(d.positions, float) for d, _mat in kit.moving[name]]) @ m[:3, :3].T + m[:3, 3]
    k = art3d.AWAY / (art3d.AWAY - p[:, 2])
    return np.stack([p[:, 0] * k, art3d.EYE + (p[:, 1] - art3d.EYE) * k], axis=1)


def _own(life, kit):
    """The things that somebody who comes by is made of, or moves."""
    return {name: m for name, m in life.places(_rest(kit)).items() if not kit.rest.get(name)}


@pytest.mark.parametrize(("hall", "what"), GUESTS)
@pytest.mark.parametrize("pan", (-0.6, 0.6))
def test_whoever_is_heard_comes_by_on_that_side_and_never_before_the_window(kits, hall, what, pan):
    pan = sound.WHERE.get(what, pan)
    kit, life, side, there = kits[hall], life3d.Life(5), math.copysign(1.0, pan), 0
    life.enter(hall)
    still = life.places(_rest(kit))
    life.heard(what, pan)
    moved = False
    for _ in range(round(life3d.LASTS[what] * 60) + 2):
        life.update(STEP)
        r = _Paper()
        life.draw(r, _Bits())
        things = {name: [_seen(kit, name, m) for m in ms] for name, ms in _own(life, kit).items()}
        for name, corners in things.items():
            for at in corners:
                over = at[at[:, 1] > art3d.SILL]                      # (below the sill there is only the floor)
                assert not len(over) or (np.sign(over[:, 0]) == side).all() and np.abs(over[:, 0]).min() > art3d.LANCET, (name, over[:, 0])
                there += 1
        now = life.places(_rest(kit))
        moved |= any(not np.allclose(now[k], still[k], atol=0.02) for k in still)
        for _name, mats, tints in r.calls:                               # what only glows, or drifts by
            x = mats[:, 0, 3] * art3d.AWAY / (art3d.AWAY - mats[:, 2, 3])
            y = art3d.EYE + (mats[:, 1, 3] - art3d.EYE) * art3d.AWAY / (art3d.AWAY - mats[:, 2, 3])
            assert (np.abs(x)[(y > art3d.SILL) & (np.max(tints[:, :3], axis=1) > 0.002)] > art3d.LANCET).all()
        moved |= len(r.calls) > 1 or life.gust > 0.5 or life.flash > 0.5
    assert there > 20 or moved, "somebody has to be seen"
    assert not life.now
    if what not in ("bf_page", "bf_orange"):
        assert not _own(life, kit), "and they are gone again"


def test_what_is_heard_is_seen_at_that_moment():
    """An orange lands twice and then there is water; an icicle breaks on the sill; a robin has sat down before it sings."""
    floor = [life3d.orange(life3d.Visit("bf_orange", 0.5, t))[1] for t in life3d.DROP]
    assert floor[0] == pytest.approx(0.056, abs=0.01) and floor[1] == pytest.approx(0.056, abs=0.01) and floor[2] < 0.07
    lead = sound.LEAD
    assert lead["bf_orange"] == life3d.DROP[0] and lead["bf_icicle"] == life3d.LET_GO
    for side in (-1.0, 1.0):
        a, b = life3d.robin(side, lead["bf_robin"]), life3d.robin(side, lead["bf_robin"] + 2.4)
        assert a[-1] is None and b[-1] is None and np.abs(a[0] - b[0]).max() < 0.05 and a[0][1] == pytest.approx(life3d.BASE, abs=0.05)
        assert life3d.robin(side, 0.1)[-1] is not None


@pytest.mark.parametrize("what", sorted(life3d.FLIGHTS))
def test_nobody_who_flies_jumps_from_one_place_to_another(what):
    _name, size, path = life3d.FLIGHTS[what]
    for side in (-1.0, 1.0):
        at = np.array([path(side, t)[0] for t in np.arange(0, life3d.LASTS[what], STEP)])
        step = np.linalg.norm(np.diff(at, axis=0), axis=1)
        assert step.max() < 0.34 * size and np.isfinite(at).all(), what


def test_pages_and_oranges_are_tidied_up(kits):
    for hall, what, name in (("dawn", "bf_page", "a page"), ("noon", "bf_orange", "an orange")):
        life = life3d.Life(3)
        life.enter(hall)
        for i in range(6):
            life.heard(what, 0.6 if i % 2 else -0.6)
            most = 0
            for _ in range(260):
                life.update(STEP)
                most = max(most, len(life.places(_rest(kits[hall])).get(name, ())))
            assert 1 <= most <= life3d.STAY and len(life.left) == min(i + 1, life3d.STAY)


@pytest.mark.parametrize("fps", [30, 60, 144])
def test_what_hangs_in_a_hall_swings_when_something_lands_and_comes_to_rest(kits, fps):
    life, rest = life3d.Life(3), _rest(kits["noon"])
    life.enter("noon")
    life.places(rest)

    def far():
        return max(float(np.abs(out).max()) for out, _fast in life.swing.values())

    for _ in range(fps * 4):
        life.update(1 / fps)
    assert 0.0 < far() < 0.012, "a breath of air"
    life.shake(3.0)
    most = 0.0
    for _ in range(fps * 3):
        life.update(1 / fps)
        most = max(most, far())
    assert 0.02 < most < 0.35
    for _ in range(fps * 25):
        life.update(1 / fps)
    assert far() < 0.012


def test_dust_stays_to_either_side_of_the_window():
    for hall in HALLS:
        for amount, many in ((0.0, 0), (0.5, 0.5), (1.0, 1.0)):
            life = life3d.Life(3, amount)
            life.enter(hall)
            assert len(life.motes.x) == round(life3d.AIRS[hall].many * many)
            life.shine(1.0)
            if hall == "eclipse":
                life.heard("bf_dune", 0.6)
            for i in range(600):
                life.update(STEP)
                if i % 60 == 0 and amount:
                    m = life.motes
                    assert m.x.min() > life3d.EDGE and m.x.max() < art3d.WALL and m.y.min() > 0 and m.y.max() < life3d.AIRS[hall].top + 1e-6


def test_the_station_clock_keeps_time():
    life = life3d.Life(3)
    life.enter("dusk")
    for _ in range(60 * 90):
        life.update(STEP)
    turns = {k: life.hand(f"a clock's {k}") / math.tau for k in ("seconds", "minutes", "hours")}
    assert turns["seconds"] == pytest.approx(1.5, abs=0.02) and turns["minutes"] == pytest.approx(1.5 / 60, abs=1e-3) and turns["hours"] == pytest.approx(1.5 / 720, abs=1e-4)


# ---------------------------------------------------------------- in the engine window
def test_an_hour_is_heard_when_it_is_seen(engine, monkeypatch):  # noqa: F811
    """The next hall may still be on its way when its thirtieth line is there: its sound waits for its light."""
    g = _open(engine, lines=27, grid=FOUR, piece=LONG)
    ears = _Ears(g, monkeypatch)
    ready = g.view.kit.get_ready
    monkeypatch.setattr(g.view.kit, "get_ready", lambda *_a: False)
    g._hard_drop()
    engine.step(40)
    assert g.lines == 31 and g.view.here == g.hall == "dawn" and not ears.named("bf_hour")
    monkeypatch.setattr(g.view.kit, "get_ready", ready)
    engine.step(3)
    assert g.view.here == g.hall == "noon" == g.view.sight.life.hall and len(ears.named("bf_hour")) == 1 and _felt("hour") in ears.rumbles


def test_every_moment_moves_the_picture_and_not_the_rules(engine):  # noqa: F811
    g = _open(engine, lines=12, grid=[*FOUR, "II....OO.."], piece=LONG)
    v, sight = g.view, g.view.sight
    before = _state(g)
    chance = random.getstate(), g.rng.getstate()
    v.event("drop", stone="I", cells=[(8, y) for y in range(20, 24)], rows=15)
    assert sight.fx.waves and sight.fx.streaks and len(sight.fx.pool.alive)
    v.event("twist", cells=[(8, 20), (7, 21), (8, 21), (9, 21)])
    v.event("clear", rows={y: ["I"] * 10 for y in (20, 21, 22, 23)}, spin=False)
    assert sight.fx.pulse == 1.0 and sight.life.motes.waves
    for kind in ("level", "empty", "won", "start"):
        v.event(kind)
    assert len(sight.fx.runs) == 4
    v.event("heard", what="bf_robin", pan=0.6)
    sight.step(g, STEP, False, "dawn")
    assert sight.life.of("bf_robin") and sight.dip < 0
    assert _state(g) == before and (random.getstate(), g.rng.getstate()) == chance
    for _ in range(420):
        sight.step(g, STEP, False, "dawn")
    assert not sight.fx.waves and not sight.fx.runs and sight.fx.pulse < 1e-3 and abs(sight.dip) < 1e-6 and sight.life.quiet


@pytest.mark.parametrize("hall", HALLS)
def test_nobody_who_comes_by_is_seen_in_the_window_and_all_of_them_cost_little(engine, hall):  # noqa: F811
    """Everybody at once, in a real picture: the field is the same to the last shade, and the sides are not."""
    ultra = hall == "eclipse"
    g = _open(engine, ULTRA if ultra else MARATHON, lines=0 if ultra else 30 * HALLS.index(hall) + 4, grid=[*FOUR, "II....OO.."], piece=("T", 0, 3, 8), draw=True)
    v, life = g.view, g.view.sight.life
    life.enter(hall)
    v.shoot(engine.engine.gfx)
    empty, drawn = _picture(engine), v.r.stats["drawn"]
    for name, _volume in sound.FAR[hall][0]:
        life.heard(name, sound.WHERE.get(name, 0.6 if name != "bf_steam" else -0.6))
    for _ in range(66):
        life.update(STEP)
    life.motes.waves.clear()
    v.shoot(engine.engine.gfx)
    busy = _picture(engine)
    (x0, y1), (x1, y0) = _pixel(g, -art3d.SIDE, art3d.SILL), _pixel(g, art3d.SIDE, art3d.TOP)
    inside = np.abs(busy - empty)[y0 + 3:y1 - 3, x0 + 3:x1 - 3]
    outside = np.abs(busy - empty)[:, [*range(0, 250), *range(710, 960)]]
    assert inside.mean() < 0.6 and np.percentile(inside, 99) < 8, "nothing of it is in the field"
    assert outside.max() > 40, "but somebody is there"
    assert v.r.stats["drawn"] <= drawn + 14 and v.r.stats["drawn"] < 90 and engine.engine.ctx.error == "GL_NO_ERROR"


def test_the_staged_moments_of_the_feel_phase(engine, tools):  # noqa: F811
    """The tool that takes the pictures still finds every moment it is asked for."""
    stage = tools.Stager(engine, INFO, True)
    stage.shown = lambda *_a: None
    for name in tools.FEEL:
        getattr(stage, name)()
        life, fx = stage.g.view.sight.life, stage.g.view.sight.fx
        if name in ("blow", "twist", "four", "combo", "level", "back"):
            assert fx.waves or fx.runs or fx.streaks or fx.heat > 0.2 or fx.pulse > 0.05 or len(fx.pool.alive), name
        else:
            assert life.now and life.now[0].what == f"bf_{name}", name


def test_shapes_that_can_move_are_whole(kits):
    for hall, kit in kits.items():
        assert set(kit.rest) == set(kit.moving) and kit.moving, hall
        for name, parts in kit.moving.items():
            for data, _mat in parts:
                assert isinstance(data, mesh.MeshData) and np.isfinite(data.positions).all() and len(data.indices) % 3 == 0, name
