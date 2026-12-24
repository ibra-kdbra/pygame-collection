"""Skyline Stack in the engine window: the same game as in the classic one, a tower drawn exactly where the rules have it,
a climb that is ready before you get there, and a run that ends with the whole tower in the city."""

import datetime
import math
import random
from types import SimpleNamespace

import numpy as np
import pygame
import pytest

from arcadium.engine import math3d as m3
from arcadium.engine.canvas import Canvas
from arcadium.games.base import by_id
from arcadium.games.skyline_stack import art3d, effects3d, hud3d, rules, world3d
from arcadium.games.skyline_stack import game as sg
from arcadium.games.skyline_stack import surfaces3d as sf

from .conftest import close_engine

SIZE = (480, 270)


# ---------------------------------------------------------------- somebody to play it
class Hand:
    """Drops every floor as far off the middle as its list says, whichever way the slab comes in."""

    def __init__(self, g, offs):
        self.g, self.offs, self.last = g, offs, None

    def tap(self):
        g = self.g
        n = len(g.floors)
        if g.over or g.lock > 0 or n > len(self.offs):
            return False
        s = g.slab
        now, last = s["pos"] - g.top.c[s["axis"]], self.last
        self.last = now if last is None or last[1] == s["idx"] else None
        self.last = (now, s["idx"])
        want = self.offs[n - 1]
        return last is not None and last[1] == s["idx"] and (last[0] - want) * (now - want) <= 0


def _offs(n, seed=3, wide=0.45):
    rng = random.Random(seed)
    return [rng.choice((0.0, 0.0, rng.uniform(-wide, wide))) for _ in range(n)]


# ---------------------------------------------------------------- the classic window
def test_the_classic_window_still_draws_itself(app):
    app.launch(by_id("skyline_stack"), "Zen")
    app.storage.game("skyline_stack")["seen_help"] = True
    app.step(3)
    g = app.current_game
    assert g.view is None and not getattr(g, "native", False)
    g.slab["pos"] = 3.0
    g.slab["phase"] = math.pi / 2
    app.step(2)
    g._place_slab()
    g._drop()
    if not g.floaters.items:                                # (a hit after all, at this end of the swing)
        g.slab["pos"] = g.top.c[g.slab["axis"]] + 9.0
        g._drop()
    assert any("try again" in f[2] for f in g.floaters.items), "it shows its own notes"
    g.draw(pygame.Surface((sg.WIDTH, sg.HEIGHT)))


# ---------------------------------------------------------------- the engine window (GPU)
@pytest.fixture(scope="module")
def engine():
    """The real thing with small paintings: what is tested here is what happens in front of them."""
    from arcadium.app import App
    from arcadium.core.storage import Storage

    mp = pytest.MonkeyPatch()
    for name in ("street", "plaza", "earth"):
        small = getattr(sf, name)(256)
        mp.setattr(sf, name, lambda *_a, small=small: small)
    env = art3d.environment
    mp.setattr(art3d, "environment", lambda ctx, look, **_k: env(ctx, look, size=(128, 64), samples=16))
    try:
        a = App(headless=True, audio=False, engine=True, window_size=SIZE, storage=Storage(memory=True))
    except Exception as e:  # noqa: BLE001
        mp.undo()
        pytest.skip(f"no OpenGL here: {e}")
    if a.engine is None:
        mp.undo()
        pytest.skip("no OpenGL here")
    a.storage.game("skyline_stack")["seen_help"] = True
    yield a
    close_engine(a)
    mp.undo()


def _open(app, mode="Classic", floors=0, seed=3, draw=False, calm=False):
    """A game with so many floors up. Unless ``draw``, everything but the 3D rendering itself takes place."""
    app.settings["reduced_motion"] = calm
    if app.current_game is not None:
        app.back_to_hub()
    app.launch(by_id("skyline_stack"), mode)
    g = app.current_game
    r = g.view.r
    r.__dict__.pop("render", None)
    if not draw:
        r.render = lambda _frame: None
    chain = 0
    for n, off in enumerate(_offs(floors, seed), start=1):
        top, axis = g.floors[-1], rules.axis_of(n - 1)
        at = list(top.c)
        at[axis] += off
        d = rules.drop(top.c, top.s, axis, at[axis], chain, g.zen, len(g.floors) - 1)
        chain = chain + 1 if d.kind == "perfect" else 0
        g.floors.append(sg.Floor(d.centre, d.size, n, 0.0, dict(kind=d.kind, grew=d.grew, piece=d.share, at=tuple(at), of=tuple(top.s), drop=rules.HOVER, side=d.side, axis=axis)))
    if floors:
        g.score, g.started = floors, True
        g._spawn_slab()
        g._frame_camera(1.0)
    if draw:
        g.view.shoot = lambda *_a: None
        app.step(16, 1 / 30)                                 # until the window has faded in
        del g.view.shoot
    app.step(2)
    app.toasts.items.clear()
    return g


def _drop(app, off, wait=0.0):
    """Let the slab go ``off`` from the middle of the tower."""
    g = app.current_game
    s = g.slab
    s["phase"], s["spawn"] = math.asin(max(-1.0, min(1.0, off / rules.AMP))), 1.0
    g._place_slab()
    if abs(off) > rules.AMP:
        s["pos"] = g.top.c[s["axis"]] + off
    g._drop()
    if wait:
        app.step(max(1, round(wait * 60)))


def _until(app, met, most=600, step=1 / 60):
    for _ in range(most):
        if met():
            return
        app.step(1, step)
    raise AssertionError("it never happened")


class Recorder:
    """Stands in for the renderer: remembers what was drawn, and where."""

    def __init__(self):
        self.calls = []

    def draw(self, data, mat, m=None, tint=(1, 1, 1, 1)):
        self.calls.append((mat.name, data, [m3.identity() if m is None else m], tint))

    def draw_instanced(self, data, mat, mats, tints=None):
        self.calls.append((mat.name, data, list(mats), tints))


def _box(shape, m):
    """How far a block's parts reach, standing at ``m``: (lowest, highest) corner."""
    p = np.concatenate([m3.transform_points(m, d.positions) for d in shape.values()])
    return p.min(axis=0), p.max(axis=0)


def _low(rec):
    """How far down what was drawn reaches."""
    return min((np.asarray(m, float) @ (*corner, 1.0))[1] for _n, d, ms, _t in rec.calls for m in ms for corner in d.bounds)


def _slab_box(c, s, y):
    x, _y, z = c[0], y, -c[1]
    return np.array((x - s[0] / 2, y, z - s[1] / 2)), np.array((x + s[0] / 2, y + rules.SLAB_H, z + s[1] / 2))


def _agree(got, want, slack=0.03):
    return all(np.allclose(p, q, atol=slack) for p, q in zip(got, want, strict=True))


# ---------------------------------------------------------------- the same game
@pytest.mark.parametrize("mode", ["Classic", "Zen"])
def test_both_windows_play_the_same_game(app, engine, monkeypatch, mode):
    """The same hand gets the same tower, floor by floor, to the last decimal."""
    offs = [*_offs(24, 7, 0.7), 9.0, *_offs(8, 8)] if mode == "Classic" else _offs(40, 9, 0.8)
    runs = []
    for a in (app, engine):
        own = random.Random(11)                                       # (each window's extras draw from the common one)
        monkeypatch.setattr(sg, "random", SimpleNamespace(Random=random.Random, choice=own.choice, uniform=own.uniform, random=own.random))
        g = _open(a, mode) if a is engine else (a.launch(by_id("skyline_stack"), mode), a.step(2), a.current_game)[2]
        hand = Hand(g, offs)
        monkeypatch.setattr(g.input, "tap", hand.tap)
        of, name = (g.view, "shoot") if a is engine else (g, "draw")
        real, count = getattr(of, name), iter(range(10 ** 6))
        setattr(of, name, lambda *w, real=real, count=count: None if next(count) % 10 else real(*w))             # every tenth picture is enough
        seen = []
        for _ in range(40):
            a.step(30)
            if a.top is not g or g.over:
                break
            seen.append((g.score, g.combo, g.perfects, round(g.slab["pos"], 9), [(tuple(f.c), tuple(f.s), f.landed) for f in g.floors]))
        runs.append((seen, g.score))
    assert runs[0] == runs[1]
    assert runs[0][1] > 10 and {f[2] for f in runs[0][0][-1][4]} <= {True, False}


def test_the_daily_challenge_is_the_same_for_everybody(app, engine, monkeypatch):
    """The same day brings the slabs in from the same sides, in either window and however well anybody plays."""
    from arcadium.core.progress import DailyChallenge

    day = DailyChallenge(datetime.date(2026, 1, 1), "skyline_stack", "Classic", 77)
    spy, sides = _Spy(monkeypatch), []
    _open(engine)
    engine.back_to_hub()
    spawn = sg.SkylineStack._spawn_slab
    monkeypatch.setattr(sg.SkylineStack, "_spawn_slab", lambda g: (spawn(g), sides[-1].append(g.slab["phase"] > 0))[0])
    for a, cuts in ((app, 4), (engine, 4), (engine, 3)):
        sides.append([])
        a.launch(by_id("skyline_stack"), "Classic", daily=day)
        for k in range(12):
            _drop(a, 0.0 if k % cuts else 0.2, 0.5)
    assert sides[0] == sides[1] == sides[2] and len(set(sides[0])) == 2
    assert "Daily challenge" in spy.words()


def test_zen_from_the_first_floor_to_the_fiftieth(engine):
    g = _open(engine, "Zen")
    g.input.tap = Hand(g, [0.3 if k in (5, 9, 17) else 0.0 for k in range(80)]).tap
    shoot, count = g.view.shoot, iter(range(10 ** 6))
    g.view.shoot = lambda *w: None if next(count) % 10 else shoot(*w)
    try:
        _until(engine, lambda: g.finished, 5000, 1 / 30)
    finally:
        g.input.__dict__.pop("tap")
    v = g.view
    assert g.score == rules.ZEN_FLOORS and v.count == rules.ZEN_FLOORS + 1
    assert len(v.sections) == (rules.ZEN_FLOORS - 2) // art3d.JOINED and v.climb > 40
    _until(engine, lambda: engine.top is not g)
    assert v.climb == pytest.approx(world3d.HOME) and v.grounded


def test_the_first_floor_waits_until_the_city_is_there(engine, monkeypatch):
    g = _open(engine)
    v = g.view
    monkeypatch.setattr(v.kit, "ready", False)
    monkeypatch.setattr(v.kit, "get_ready", lambda _s: False)
    v.loaded = False
    shown = []
    text = Canvas.text
    monkeypatch.setattr(Canvas, "text", lambda self, t, *a, **k: (shown.append(str(t)), text(self, t, *a, **k))[1])
    before, taps = g.slab["phase"], []
    monkeypatch.setattr(g, "_drop", lambda: taps.append(1))
    monkeypatch.setattr(g.input, "tap", lambda: True)
    engine.step(20)
    assert not taps and g.slab["phase"] == before and g.play_time == 0.0 and "Raising the city" in shown
    monkeypatch.setattr(v.kit, "get_ready", lambda _s: True)
    engine.step(3)
    assert v.loaded and taps and g.play_time > 0


def test_the_next_game_finds_everything_where_the_last_one_left_it(engine):
    g = _open(engine, floors=20)
    first = g.view
    parts = [first.kit.world.part(k) for k in world3d.PARTS]
    engine.back_to_hub()
    assert not first.blocks and not first.sections and first.carried is None                       # its own floors are gone ...
    g = _open(engine)
    assert g.view is not first and g.view.kit is first.kit and g.view.loaded
    assert [g.view.kit.world.part(k) for k in world3d.PARTS] == parts                              # ... the city is not


# ---------------------------------------------------------------- the tower is where the game has it
def test_every_floor_stands_where_the_game_has_it(engine):
    g = _open(engine, floors=5)
    for off in (0.0, 0.4, -0.5, 0.02, 0.0, 0.0, 0.3):
        _drop(engine, off, 0.9)
    v = g.view
    assert len(g.floors) == 13 and len(v.sections) == 1
    for f in g.floors[len(v.sections) * art3d.JOINED:]:
        b = v.blocks[f.idx]
        assert _agree(_box(b.shape, v.stand(f, b)), _slab_box(f.c, f.s, f.idx * rules.SLAB_H)), f.idx
    s, b = g.slab, v.carried
    assert b.floor == s["idx"] and tuple(b.size) == tuple(g.top.s)


@pytest.mark.parametrize("off", [0.9, -0.9])
def test_what_is_cut_off_and_what_stays_were_one_floor(engine, off):
    g = _open(engine, floors=3)
    at = list(g.top.c)
    axis, size = g.slab["axis"], tuple(g.slab["size"])
    at[axis] += off
    _drop(engine, off)
    v = g.view
    v.build(0.0)
    f, p = g.floors[-1], g.pieces[-1]
    lo, hi = _box(v.blocks[f.idx].shape, v.stand(f, v.blocks[f.idx]))
    x, y, z = p.p[0], p.p[1], -p.p[2]
    lo2, hi2 = _box(v.falling[id(p)][1].shape, m3.translate(x, y - rules.SLAB_H / 2, z))
    assert _agree((np.minimum(lo, lo2), np.maximum(hi, hi2)), _slab_box(at, size, f.idx * rules.SLAB_H + rules.HOVER))
    k = 0 if axis == 0 else 2
    gap = max(lo[k], lo2[k]) - min(hi[k], hi2[k])
    assert abs(gap) < 0.03                                   # nothing missing between them, and no overlap


def test_a_perfect_floor_slides_to_the_middle_as_it_falls(engine):
    g = _open(engine, floors=4)
    axis = g.slab["axis"]
    slab = g.view.carried
    _drop(engine, 0.09)
    g.view.build(0.0)
    f = g.floors[-1]
    b = g.view.blocks[f.idx]
    assert b is slab, "the very slab that hung there"
    places = []
    for _ in range(40):
        lo, hi = _box(b.shape, g.view.stand(f, b))
        places.append(((lo + hi) / 2)[0 if axis == 0 else 2] * (1 if axis == 0 else -1) - f.c[axis])
        if f.landed:
            break
        engine.step(1)
    assert places[0] == pytest.approx(0.09, abs=0.01) and abs(places[-1]) < 1e-3 and places == sorted(places, reverse=True)


def test_a_floor_that_grows_begins_as_large_as_the_slab_was(engine):
    g = _open(engine, floors=1)
    for off in (1.0, -1.0, 0.0, 0.0):
        _drop(engine, off, 0.6)
    small = tuple(g.slab["size"])
    _drop(engine, 0.0)
    g.view.build(0.0)
    f = g.floors[-1]
    assert f.info["grew"]
    b = g.view.blocks[f.idx]
    lo, hi = _box(b.shape, g.view.stand(f, b))
    assert np.allclose((hi - lo)[[0, 2]], small, atol=0.03)
    engine.step(60)
    lo, hi = _box(b.shape, g.view.stand(f, b))
    assert np.allclose((hi - lo)[[0, 2]], f.s, atol=0.03) and max(f.s) > max(small)


def test_pieces_fall_clear_of_the_tower_and_break_on_the_square(engine):
    for seed in range(6):
        g = _open(engine, floors=5, seed=seed)
        random.seed(seed)
        _drop(engine, 0.8 if seed % 2 else -0.8)
        g.view.build(0.0)
        p = g.pieces[-1]
        crash = []
        event = g.view.event
        g.view.event = lambda kind, event=event, crash=crash, **kw: (crash.append(kind), event(kind, **kw))
        while p in g.pieces:
            inner = p.p[2 * p.axis] * p.side - p.s[p.axis] / 2          # its near side, against the walls it is passing
            for f in g.floors[:-1]:
                if p.p[1] < (f.idx + 0.5) * rules.SLAB_H and p.p[1] > (f.idx - 0.2) * rules.SLAB_H:
                    assert inner > f.c[p.axis] * p.side + f.s[p.axis] / 2 - 0.12, (seed, f.idx)
            engine.step(1)
        assert "crash" in crash
        engine.step(1)
        assert not g.view.falling and (g.view.fx3d.chunks.life > 0).any()


# ---------------------------------------------------------------- a tall tower costs no more than a short one
def test_a_hundred_floors_take_no_more_drawing_than_twenty(engine):
    counts = {}
    for n in (20, 100):
        g = _open(engine, floors=n)
        engine.step(80)
        rec = Recorder()
        g.view.draw_tower(rec)
        counts[n] = len(rec.calls)
        assert len(g.view.blocks) <= art3d.JOINED + 2 and len(g.view.sections) == (n - 1) // art3d.JOINED
        x, y = g.view.screen(g.top.c[0], _low(rec), g.top.c[1])
        assert y > g.view.ui_size[1] * 1.3                   # what is left out lies far under the picture
    assert abs(counts[100] - counts[20]) <= 12


def test_floors_that_were_joined_are_let_go(engine, monkeypatch):
    gone = []
    release = art3d.Block.release
    monkeypatch.setattr(art3d.Block, "release", lambda b: (gone.append(b.floor), release(b))[1])
    g = _open(engine, floors=7)
    v = g.view
    gone.clear()                                             # (those of the game before)
    for _ in range(3):
        _drop(engine, 0.0, 0.5)
    _until(engine, lambda: len(v.sections) == 1)
    assert sorted(v.blocks) == list(range(art3d.JOINED, len(g.floors)))
    assert gone[-art3d.JOINED:] == list(range(art3d.JOINED))


# ---------------------------------------------------------------- the climb
def test_the_climb_follows_the_camera_up(engine):
    last = -1.0
    for n in (0, 3, 12, 25, 40, 60):
        g = _open(engine, floors=n)
        assert g.view.climb == pytest.approx(max(n, rules.climb(g.cam_ty)), abs=1.5) and g.view.climb > last
        last = g.view.climb
        assert g.view.grounded == (n < 9)


@pytest.mark.parametrize("floors", [4, 14, 36, 70])
def test_a_run_ends_with_the_whole_tower_in_the_city(engine, floors):
    """The view steps back and comes down through every height it climbed, one after the other."""
    g = _open(engine, floors=floors)
    v = g.view
    before = v.climb
    _drop(engine, 9.0)
    assert g.over and g.pull
    path, dark = [], []
    while engine.top is g:
        engine.step(1, 1 / 30)
        path.append(v.climb)
        dark.append(v.dark)
    assert path == sorted(path, reverse=True) and path[-1] == pytest.approx(min(before, world3d.HOME)) and not any(dark)
    assert max(a - b for a, b in zip([before, *path], path, strict=False)) < 0.075 * max(before, 9.0)
    w, h = v.ui_size
    top, foot = v.screen(0, (floors + 1) * rules.SLAB_H, 0), v.screen(0, 0, 0)
    assert 60 < top[1] < foot[1] < h - 40 and foot[1] - top[1] > 0.2 * h                           # all of it, and large enough to read
    assert abs(top[0] - foot[0]) < 12 and 0.2 * w < top[0] < v.hud._panel()[0] - 90                # upright, beside what is said about it


def test_the_tower_goes_on_below_until_the_city_has_come_up_to_it(engine):
    g = _open(engine, floors=40)
    v = g.view
    _drop(engine, 9.0)
    lows = []
    while engine.top is g:
        engine.step(1, 1 / 30)
        rec = Recorder()
        v.draw_tower(rec)
        low = _low(rec)
        street = -world3d.depth(v.climb, v.cam)
        lows.append(low)
        foot = v.screen(0, low, 0)
        assert low <= street + 0.1 or foot[1] > v.ui_size[1], (low, street)
    assert lows[-1] == pytest.approx(0.0, abs=0.05)


def test_reduced_motion_goes_dark_instead_of_travelling(engine):
    g = _open(engine, floors=40, calm=True)
    v = g.view
    here = v.cam.position
    engine.step(30)
    assert np.allclose(v.cam.position, here), "no sway"
    _drop(engine, 9.0)
    seen = []
    while engine.top is g:
        engine.step(1)
        seen.append((v.dark, tuple(np.round(v.cam.position, 6)), v.climb))
    engine.settings["reduced_motion"] = False
    assert len({p for _d, p, _c in seen}) == 2                                                      # there, and then here
    jump = next(i for i, s in enumerate(seen) if s[2] == world3d.HOME)
    assert seen[jump][0] > 0.9 or seen[jump - 1][0] > 0.9
    assert seen[0][0] < 0.3 and seen[-1][0] == 0.0


def test_the_view_never_touches_the_games_chance(engine):
    g = _open(engine, floors=12)
    _drop(engine, 0.6, 0.1)
    v = g.view
    random.seed(9)
    np.random.seed(9)
    want = random.random(), np.random.random()
    random.seed(9)
    np.random.seed(9)
    v.fx3d.ten(g.top.c, g.top.s, 3.0, 20)
    v.event("land", floor=g.top, chain=3)
    for _ in range(4):
        v.draw(engine.engine.gfx)
    assert (random.random(), np.random.random()) == want


# ---------------------------------------------------------------- effects
def _busy(fx):
    return sum(int((p.life > 0).sum()) for p in vars(fx).values() if isinstance(p, effects3d.Pool))


def test_every_moment_leaves_something_in_the_air_for_a_while():
    moments = {
        "cut": lambda fx: fx.cut((0, 0), (4, 4), 0, 1, 3.0, 5, 0.2),
        "land": lambda fx: fx.land((0, 0), (4, 4), 3.0, 0.4),
        "perfect": lambda fx: fx.perfect((0, 0), (4, 4), 3.0, 3),
        "grow": lambda fx: fx.grow((0, 0), (4, 4), 3.0, 5),
        "ten": lambda fx: fx.ten((0, 0), (4, 4), 3.0, 10),
        "crash": lambda fx: fx.crash((4, 0), (1, 4), 5),
    }
    for name, make in moments.items():
        few, many = effects3d.Effects(1, 0.3), effects3d.Effects(1, 1.0)
        make(few)
        make(many)
        assert 0 < _busy(few) < _busy(many) < 400, name
        for _ in range(400):
            many.update(1 / 60)
        assert not _busy(many) or name == "crash", name
        many.clear()
        assert not _busy(many)


def test_moments_reach_the_scene_and_the_words_over_the_roof(engine):
    g = _open(engine, "Zen", floors=8)
    v, said = g.view, []
    say = v.hud.say
    v.hud.say = lambda text, *a, **k: (said.append(text), say(text, *a, **k))
    _drop(engine, 0.0, 0.4)
    assert said == ["Perfect"] and _busy(v.fx3d)
    _drop(engine, 0.0, 0.4)
    assert said[-1] == "Perfect x2" and v.hud.arrived[0] == "Floor 10"
    _drop(engine, 0.7, 0.4)
    assert len(said) == 2 and v.hud.chain_a < 0.9
    _drop(engine, 9.0, 0.2)
    assert said[-1] == "Missed, try again" and not g.over
    engine.step(120)
    assert not v.hud.notes and not v.flown


# ---------------------------------------------------------------- the interface
class _Spy:
    """Everything the interface writes, and where."""

    def __init__(self, monkeypatch):
        self.said = []
        text = Canvas.text

        def spy(canvas, words, x, y, size=24.0, *a, **k):
            box = text(canvas, words, x, y, size, *a, **k)
            self.said.append((str(words), box, k.get("color", a[0] if a else None)))
            return box

        monkeypatch.setattr(Canvas, "text", spy)

    def words(self):
        return [w for w, *_ in self.said]


def test_the_hud_says_what_the_classic_one_does(engine, monkeypatch):
    g = _open(engine)
    spy = _Spy(monkeypatch)
    engine.step(40)                                                                                # until it has come up
    for device, how in (("keyboard", "Press Space"), ("touch", "Tap"), ("gamepad", "Press A"), ("mouse", "Click")):
        g.input.last_device = device
        spy.said.clear()
        engine.step(1)
        assert any(w.startswith(how) for w in spy.words()), device
    assert "0" in spy.words() and "Classic" in spy.words() and "FLOORS" in spy.words()
    _drop(engine, 0.0, 0.6)
    spy.said.clear()
    engine.step(1)
    assert "1" in spy.words() and "FLOOR" in spy.words() and "Perfect" in spy.words()
    for record, words in ((None, "21 of 50"), (40, "12 perfect, best 40"), (11, "12 perfect, new best")):
        engine.storage.game_data("skyline_stack")["zen_perfect"] = record
        g = _open(engine, "Zen", floors=21)
        g.perfects = 12
        spy.said.clear()
        engine.step(1)
        assert {"21", words, "Zen"} <= set(spy.words()) and all(look.name in spy.words() for look in art3d.LOOKS.values())
    del engine.storage.game_data("skyline_stack")["zen_perfect"]


def test_a_new_height_is_announced_once(engine, monkeypatch):
    g = _open(engine, floors=art3d.LOOKS["rooftops"].floor - 1)
    g.view.hud.place = art3d.LOOKS["street"]
    spy = _Spy(monkeypatch)
    _drop(engine, 0.0, 0.6)
    assert g.view.hud.arrived[0] == "Rooftops" and "FLOOR 8" in spy.words()
    engine.step(round(60 * hud3d.ARRIVED) + 2)
    _drop(engine, 0.0, 0.6)
    assert g.view.hud.arrived is None


@pytest.mark.parametrize("ui", [(1920, 1080), (1440, 1080), (2520, 1080), (810, 1080)])
def test_everything_the_hud_says_stays_in_the_window(engine, monkeypatch, ui):
    g = _open(engine, "Zen", floors=17)
    g.input.last_device = "touch"
    monkeypatch.setattr(type(engine.engine.gfx), "ui_size", ui, raising=False)
    spy = _Spy(monkeypatch)
    for off in (0.0, 0.0, 0.0):
        _drop(engine, off, 0.3)
    assert spy.said
    for words, (x, y, w, h), _c in spy.said:
        if words.isdigit() and h > 50:
            continue                                                                               # the number rolls behind its sign
        assert x >= 0 and y >= 0 and x + w <= ui[0] + 1 and y + h <= ui[1] + 1, words


# ---------------------------------------------------------------- pictures that can be read
def _picture(app):
    app.step(1, 1 / 480)
    return app.engine.read().astype(float)


@pytest.mark.parametrize("floors", [3, 12, 23, 36, 58])
def test_the_slab_and_its_shade_stand_out_at_every_height(engine, floors):
    """Wherever the tower has got to, the edge of the roof, the slab in the air and the shade under it can be told apart."""
    g = _open(engine, floors=floors, draw=True)
    v = g.view
    v.show_hud = False
    k = SIZE[1] / v.ui_size[1]
    s = g.slab
    s["phase"], s["spawn"] = 0.33, 1.0
    g._omega = lambda: 0.0
    img = _picture(engine)
    real, v.draw_carried = v.draw_carried, lambda *_a: None
    bare = _picture(engine)
    v.draw_carried = real

    def at(x, y, z, pic, r=1):
        px, py = v.screen(x, y, z)
        px, py = round(px * k), round(py * k)
        return pic[py - r:py + r + 1, px - r:px + r + 1].reshape(-1, 3).mean(axis=0)

    axis, top = s["axis"], g.top
    roof_y = (top.idx + 1) * rules.SLAB_H
    slab_y = s["idx"] * rules.SLAB_H + rules.HOVER + rules.SLAB_H
    middle = list(top.c)
    middle[axis] = s["pos"]
    # the slab's roof against what was seen there without it, just inside its outer edge
    ends = []
    for u in (-0.6, 0.0, 0.6):
        p = list(middle)
        p[axis] += s["size"][axis] * 0.46
        p[1 - axis] += s["size"][1 - axis] * 0.5 * u
        ends.append(np.abs(at(p[0], slab_y, p[1], img) - at(p[0], slab_y, p[1], bare)).max())
    assert np.median(ends) > 25, ends
    # its shade on the roof, where the roof can be seen past it
    changed = np.abs(img - bare).max(axis=2)
    spots = []
    for a in np.linspace(-0.45, 0.45, 13):
        for b in np.linspace(-0.45, 0.45, 13):
            p = (top.c[0] + a * top.s[0], top.c[1] + b * top.s[1])
            hidden = v.screen(p[0], roof_y, p[1])
            x, y = round(hidden[0] * k), round(hidden[1] * k)
            if abs(p[axis] - s["pos"]) < s["size"][axis] / 2 - 0.1:
                spots.append(changed[y, x])
    assert np.median(spots) > 12
    # and the tower's own roof against the world beside it
    edge = [at(top.c[0] - top.s[0] * 0.47, roof_y, top.c[1] + u * top.s[1], bare) - at(top.c[0] - top.s[0] * 0.5 - 0.35, roof_y, top.c[1] + u * top.s[1], bare) for u in (-0.3, 0.0, 0.3)]
    assert np.median(np.abs(edge).max(axis=1)) > 18, edge


def test_each_height_looks_like_itself(engine):
    """Warm streets, a pink sky, blue air, and black space: seen past the tower."""
    tone = {}
    for floors in (2, 23, 36, 60):
        g = _open(engine, floors=floors, draw=True)
        g.view.show_hud = False
        img = _picture(engine)
        g.view.show_hud = True
        side = np.concatenate([img[60:200, :110], img[60:200, -110:]], axis=1).reshape(-1, 3)
        tone[floors] = side.mean(axis=0)
    assert tone[23].sum() > 1.5 * max(tone[2].sum(), tone[36].sum(), tone[60].sum())                # the clouds are by far the brightest
    assert tone[23][0] > tone[23][2] * 0.95 and tone[36][2] > tone[36][0] * 1.4                      # rosy, then blue
    assert tone[60].sum() < 120
