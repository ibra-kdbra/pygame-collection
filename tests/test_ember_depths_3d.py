"""Ember Depths in the engine window: the same run as in the classic one, played with any device, from the first floor to the way
out; floors that are ready before you are; and a picture that never tells more than the rules do."""

import datetime
import math
import random
import time
from types import SimpleNamespace

import numpy as np
import pygame
import pytest

from arcadium.core import input as keys
from arcadium.engine.canvas import Canvas
from arcadium.games.base import by_id
from arcadium.games.depths import art3d, data, dungeon, effects3d, halls3d, view3d
from arcadium.games.depths import game as dg
from arcadium.games.depths.world import FloorItem, World

from .conftest import close_engine

SIZE = (640, 360)
SHAPES = ((1920, 1080), (1728, 1080), (1440, 1080), (2520, 1080), (3840, 1080), (608, 1080), (810, 1080))
INFO = by_id("depths")
WAYS = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]


# ---------------------------------------------------------------- somebody to play it
class Delver:
    """Strikes who is beside it, takes what lies about, looks for the way down and takes it, going by the game's state alone."""

    def __init__(self, g, spare: bool = True, curious: int = 0):
        self.g, self.spare, self.curious, self.turns = g, spare, curious, 0

    def __call__(self):
        g, w = self.g, self.g.w
        self.turns += 1
        if self.spare:                                       # (kept alive, so that it gets there)
            w.hp, w.oil = w.max_hp, max(w.oil, 60.0)
        foes = [m for m in w.mons if m.alive and max(abs(m.x - w.px), abs(m.y - w.py)) == 1 and w.monster_visible(m)]
        if foes:
            foe = min(foes, key=lambda m: (m.hp, m.uid))
            return g._act("move", foe.x - w.px, foe.y - w.py)
        if (w.px, w.py) in w.items and len(w.inv) < data.INV_SLOTS - 1:
            return g._act("pickup")
        if w.inv and self.turns % 23 == 0:
            return g._use_slot(self.turns // 23 % len(w.inv))
        f = w.floor
        keep = {f.start, f.exit}
        far = dungeon.distance_map(f, w.px, w.py)
        edge = [(d, x, y) for (x, y), d in far.items() if d and w.explored[y * dungeon.W + x] and (x, y) not in keep
                and any(not w.explored[(y + b) * dungeon.W + x + a] for a, b in WAYS if 0 <= x + a < dungeon.W and 0 <= y + b < dungeon.H)]
        path = None
        if edge and (not w.stairs_known() or self.curious > 0):
            self.curious -= 1
            path = dungeon.find_path(f, (w.px, w.py), min(edge)[1:], frozenset(keep))
        if not path and w.stairs_known():
            path = dungeon.find_path(f, (w.px, w.py), f.exit, frozenset({f.start}))
        if not path:
            return g._act("wait")
        return g._act("move", path[0][0] - w.px, path[0][1] - w.py)


def _state(g):
    w = g.w
    return (w.depth, w.turn, w.px, w.py, w.hp, round(w.oil, 6), g.score, w.kills, sum(w.explored), w.poison, w.murk, w.clarity, [tuple(sorted(it.items())) for it in w.inv],
            [(m.kind, m.x, m.y, m.hp, m.awake, m.wind) for m in w.mons if m.alive], sorted((p, i.k) for p, i in w.items.items()), len(w.log))


def _own_chance(monkeypatch, seed=11):
    own = random.Random(seed)
    monkeypatch.setattr(dg, "random", SimpleNamespace(random=own.random, getrandbits=own.getrandbits, Random=random.Random))
    day = SimpleNamespace(today=lambda: datetime.date(2026, 12, 28))             # (a daily dungeon that is the same whenever this runs)
    monkeypatch.setattr(dg, "datetime", SimpleNamespace(date=day))


# ---------------------------------------------------------------- the classic window
@pytest.mark.parametrize("mode", ["Normal", "Daily"])
def test_the_classic_window_still_draws_itself(app, monkeypatch, mode):
    _own_chance(monkeypatch)
    app.launch(INFO, mode)
    g = app.current_game
    assert g.view is None and not getattr(g, "native", False) and g.particles.limit > 0
    play = Delver(g, curious=30)
    for _ in range(60):
        play()
        app.step(1)
    assert g.w.turn > 40
    g._toggle_inv()
    app.step(2)
    g._toggle_inv()
    g.map_mode = 1
    app.step(2)


# ---------------------------------------------------------------- floors made ahead
def test_a_floor_looked_at_ahead_of_time_is_the_floor_you_come_to():
    for seed in (1, 77, 20260101, 2 ** 31 - 1):
        w = World(seed)
        for depth in range(1, data.MAX_DEPTH + 1):
            before = w.rng.getstate(), w._uid
            peek = World.peek(seed, depth)
            assert (w.rng.getstate(), w._uid) == before
            if depth > 1:
                w.descend_to(depth)
            assert bytes(peek.floor.tiles) == bytes(w.floor.tiles) and (peek.floor.start, peek.floor.exit) == (w.floor.start, w.floor.exit)
            assert {p: (i.k, i.d) for p, i in peek.items.items()} == {p: (i.k, i.d) for p, i in w.items.items()}
            assert [(m.kind, m.x, m.y) for m in peek.mons] == [(m.kind, m.x, m.y) for m in w.mons]


class _Taker:
    """Stands in for the renderer: writes down what it is given."""

    def __init__(self):
        self.got = []

    def draw_instanced(self, part, _mat, mats, tints=None, still=None):
        self.got.append((id(part), sorted(map(tuple, np.round(np.asarray(mats)[:, :3, 3], 4).tolist())), None if tints is None else np.asarray(tints).shape))


def _near(got, at, reach):
    """Only what lies within reach: a kept choice may hold a little more."""
    out = {}
    for part, spots, _n in got:
        for x, y, z in spots:
            if abs(x / 1.5 - 0.5 - at[0]) <= reach[0] - 0.6 and abs(z / 1.5 - 0.5 - at[1]) <= reach[1] - 0.6:
                out.setdefault(part, []).append((x, y, z))
    return {k: sorted(v) for k, v in out.items()}


def test_what_is_kept_from_one_frame_to_the_next_is_what_would_be_worked_out_anew():
    """Walls and light are only chosen again when something has changed: it must never show."""
    stones, w = halls3d.Kit(), World(9)
    w.descend_to(4)
    realm = art3d.realm_for(4)
    kept, sight = halls3d.Halls(stones, w.floor, realm, w.items), halls3d.Sight()
    rng, reach, worked = random.Random(2), (9.0, 6.0), 0
    at = [float(w.px), float(w.py)]
    for step in range(60):
        dx, dy = rng.choice(WAYS)
        if w.floor.walkable(w.px + dx, w.py + dy) and (w.px + dx, w.py + dy) != w.floor.exit:
            w.px, w.py = w.px + dx, w.py + dy
            w.refresh_vision()
        for _ in range(3):
            at = [a + (b - a) * 0.4 for a, b in zip(at, (w.px, w.py), strict=True)]
            kept.follow(w.explored, 1 / 20)
            sight.follow(w, 7.0, 1 / 20)
            sight.glows = [(w.px + 1.0, w.py, (1.0, 0.5, 0.2), 1.15)] if step % 3 else []
            old = kept._choice
            one, two = _Taker(), _Taker()
            kept.draw(one, w.explored, at, reach)
            mine = kept._choice
            worked += mine is not old
            image = sight.paint(realm).copy()
            kept._choice, sight._stale = None, True
            kept.draw(two, w.explored, at, reach)
            assert _near(one.got, at, reach) == _near(two.got, at, reach)
            assert np.array_equal(sight.paint(realm), image)
            kept._choice = mine
    assert 5 < worked < 150
    for _ in range(80):
        sight.follow(w, 7.0, 1 / 20)
    assert np.array_equal(sight.seen, np.frombuffer(bytes(w.explored), np.uint8).reshape(dungeon.H, dungeon.W).astype(np.float32))
    sight.paint(realm)
    texture, sent = SimpleNamespace(write=lambda _b: sent.append(1), release=lambda: None), []
    sight.texture = texture
    for _ in range(5):
        sight.follow(w, 7.0, 1 / 20)
        sight.paint(realm)
    assert not sent                                          # nothing has changed: nothing is sent


# ---------------------------------------------------------------- the engine window (GPU)
@pytest.fixture(scope="module")
def engine():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    try:
        a = App(headless=True, audio=False, engine=True, window_size=SIZE, storage=Storage(memory=True))
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"no OpenGL here: {e}")
    if a.engine is None:
        pytest.skip("no OpenGL here")
    a.storage.game("depths")["seen_help"] = True
    yield a
    close_engine(a)


def _paint(app, on: bool) -> None:
    """Whether the 3D picture itself is painted: everything else takes place either way."""
    r, frame = app.current_game.view.r, app.engine.gfx.frame(4)
    for thing, name in ((r, "render"), (frame, "begin"), (frame, "end")):
        thing.__dict__.pop(name, None)
        if not on:
            setattr(thing, name, lambda *_a, **_k: None)


def _open(app, depth=1, seed=11, device="keyboard", draw=False, calm=False, empty=False, mode="Normal"):
    """A run on that floor. Unless ``draw``, everything but the 3D rendering itself takes place. ``empty``: nobody and nothing about."""
    app.settings["reduced_motion"], app.settings["particles"] = calm, 1.0
    if app.current_game is not None:
        app.back_to_hub()
    app.input.release_all()
    app.launch(INFO, mode)
    g = app.current_game
    _paint(app, draw)
    if mode == "Normal":
        g.w = World(seed)
        g.view.release()
        g.view.seed, g.view.depth, g.view.halls = seed, 0, None
        while g.w.depth < depth:
            g.w.descend_to(g.w.depth + 1)
    w = g.w
    if empty:
        w.mons, w.mon_at, w.items = [], {}, {}
    w.events.clear()
    g.prx, g.pry, g.rad_show = float(w.px), float(w.py), w.light_radius()
    g.input.last_device = device
    app.step(2)
    g.floor_banner = None
    app.step(8)
    app.toasts.items.clear()
    return g


def _room(g):
    """Put the player in the middle of the largest room, with everything in it known."""
    w = g.w
    x, y, rw, rh = max((r for r in w.floor.rooms), key=lambda r: min(r[2], 11) * min(r[3], 9))
    w.px, w.py = min(((a, b) for a in range(x, x + rw) for b in range(y, y + rh) if all(w.floor.at(a + i, b + j) == dungeon.FLOOR for i in (-1, 0, 1) for j in (-1, 0, 1))),
                     key=lambda p: math.dist(p, (x + rw / 2, y + rh / 2)))
    w.oil = 110.0
    w.refresh_vision()
    g.prx, g.pry, g.rad_show = float(w.px), float(w.py), w.light_radius()
    g.view.at, g.view.stood = [g.prx, g.pry], (w.px, w.py)
    return w.px, w.py


def _foe(g, kind, dx, dy, **more):
    m = g.w.spawn_mon(kind, g.w.px + dx, g.w.py + dy, awake=True)
    for name, value in more.items():
        setattr(m, name, value)
    return m


class _Spy:
    """What the HUD writes, and where."""

    def __init__(self, monkeypatch):
        self.said = said = []
        text = Canvas.text

        def write(canvas, words, x, y, size=24.0, color=(255, 255, 255), **kw):
            w = canvas.measure(str(words), size, kw.get("weight", "regular"), kw.get("tracking", 0.0))
            left = x - w * {"left": 0.0, "center": 0.5, "right": 1.0}[kw.get("align", "left")]
            top = y - size * (0.45 if kw.get("anchor") == "middle" else 0.72)
            said.append((str(words), (left, top, w, size * 0.8), color))
            return text(canvas, words, x, y, size, color, **kw)

        monkeypatch.setattr(Canvas, "text", write)

    def words(self):
        return [w for w, _box, _c in self.said]


def _post(kind, **kw):
    pygame.event.post(pygame.event.Event(kind, **kw))


def _key(app, key, steps=12):
    _post(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0)
    app.step(1)
    _post(pygame.KEYUP, key=key, mod=0, unicode="", scancode=0)
    app.step(steps)


def _button(app, button, steps=12):
    _post(pygame.CONTROLLERBUTTONDOWN, instance_id=0, button=button)
    app.step(1)
    _post(pygame.CONTROLLERBUTTONUP, instance_id=0, button=button)
    app.step(steps)


def _press(app, g, at, touch=False, steps=12):
    """A click (or a tap) on a place in the interface's own pixels."""
    ui = g.view.ui_size
    pos = (round(at[0] / ui[0] * SIZE[0]), round(at[1] / ui[1] * SIZE[1]))
    _post(pygame.MOUSEMOTION, pos=pos, rel=(9, 9), buttons=(0, 0, 0), touch=touch)
    _post(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=touch)
    app.step(1)
    _post(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=touch)
    app.step(steps)


# ---------------------------------------------------------------- the same game
@pytest.mark.parametrize("mode", ["Normal", "Daily"])
def test_both_windows_play_the_same_run(app, engine, monkeypatch, mode):
    """The same hand meets the same Depths, turn by turn, stairs and all."""
    runs = []
    if engine.current_game is not None:
        engine.back_to_hub()
    for a in (app, engine):
        _own_chance(monkeypatch)
        a.launch(INFO, mode)
        g = a.current_game
        if a is engine:
            _paint(a, False)
            g.view.show_hud = False
        else:
            monkeypatch.setattr(g, "draw", lambda _s: None)
        play, seen = Delver(g, curious=20), []
        for _ in range(260):
            play()
            a.step(1)
            seen.append(_state(g))
        runs.append(seen)
    assert runs[0] == runs[1]
    last = runs[0][-1]
    assert last[0] >= 3 and last[7] >= 4 and last[1] > 150                       # it was a real run, with stairs and blows in it


def test_all_ten_floors_down_and_out_into_the_day(engine, monkeypatch):
    """Every floor stands there as you come to it, in its realm's own stone; at the end the run counts, as in the other window."""
    _own_chance(monkeypatch, 5)
    if engine.current_game is not None:
        engine.back_to_hub()
    before = engine.storage.best("depths", "Normal")
    engine.launch(INFO, "Normal")
    g = engine.current_game
    v = g.view
    _paint(engine, False)
    v.show_hud = False
    play, realms, told = Delver(g), {}, []
    event = v.event
    v.event = lambda kind, **kw: (told.append(kind), event(kind, **kw))
    for _ in range(4000):
        if g.w.won:
            break
        play()
        engine.step(1)
        assert v.loaded and v.depth == g.w.depth and v.halls.floor.tiles == g.w.floor.tiles
        realms.setdefault(v.realm.key, set()).add(g.w.depth)
    assert g.w.won and realms == {"undercroft": {1, 2, 3}, "hollow": {4, 5}, "sunken": {6, 7, 8}, "ember": {9, 10}}
    assert told.count("floor") == 9 and {"hit", "death", "bolt", "pickup"} <= set(told)
    for _ in range(round(60 * (dg.LOOK_FOR + 1))):                               # (how it went is up for a look first)
        if engine.top is not g:
            break
        engine.step(1)
    assert engine.top is not g and dict(engine.top.stats)["Depth x 1,000"] == "11,000"
    assert (engine.storage.best("depths", "Normal") or 0) >= max(g.score, before or 0)
    assert all(g.unlocked(name) for name in ("going_down", "halfway", "warden_felled", "out_of_the_dark"))


def test_a_boss_can_be_left_and_its_floor_is_as_you_left_it(engine):
    g = _open(engine, 5)
    w, v = g.w, g.view
    fifth = v.halls
    assert "back" in {k for k, *_ in fifth.stairs}
    known = bytes(w.explored)
    w.descend_to(4, up=True)
    g._events((w.px, w.py))
    engine.step(3)
    assert v.depth == 4 and v.halls is not fifth and (w.px, w.py) == w.floor.exit
    w.descend_to(5)
    g._events((w.px, w.py))
    engine.step(3)
    assert v.halls is fifth and all(b >= a for a, b in zip(known, w.explored, strict=True))


# ---------------------------------------------------------------- floors in time
def test_a_floor_that_is_late_makes_the_game_wait_for_it(engine, monkeypatch):
    """Whoever is faster than the stones finds the stairs dark: no turn passes, nothing is lost, and it goes on by itself."""
    spy = _Spy(monkeypatch)
    g = _open(engine, 3)
    v = g.view
    floor = v.kit.floor
    monkeypatch.setattr(v.kit, "floor", lambda *_a: None)
    g.w.descend_to(4)
    g._events((g.w.px, g.w.py))
    before = _state(g)
    spy.said.clear()
    _post(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0, unicode="", scancode=0)
    engine.step(30)
    assert not v.loaded and _state(g) == before
    assert {"The Hollow", "Down to floor 4"} <= set(spy.words())
    _post(pygame.KEYUP, key=pygame.K_SPACE, mod=0, unicode="", scancode=0)
    monkeypatch.setattr(v.kit, "floor", floor)
    engine.step(2)
    assert v.loaded and v.realm.key == "hollow"
    _key(engine, pygame.K_SPACE)
    assert g.w.turn == before[1] + 1


def test_floors_are_built_beside_the_game_and_sent_a_little_at_a_time(engine, monkeypatch):
    """With a second thread, as in a real window: the floor below is asked for as you arrive, and is there a moment later."""
    host = SimpleNamespace(ctx=engine.engine.ctx, headless=False)
    kit = view3d.Kit(host)
    try:
        kit.ask(3, 1, first=True)
        end, sends, slowest = time.perf_counter() + 60, 0, 0.0
        while kit.floor(3, 1, 0.004) is None:
            assert time.perf_counter() < end
            sends += 1
            time.sleep(0.002)
        kit.ask(3, 2)
        while (3, 2) not in kit._sent:
            assert time.perf_counter() < end
            t = time.perf_counter()
            kit.go_on(3, 1)
            slowest = max(slowest, time.perf_counter() - t)
            time.sleep(0.002)
        assert sends > 3
        below = kit.floor(3, 2, 0.0)
        assert below is not None and all(t.uploaded for t in view3d._made_of(below))
        assert bytes(below.floor.tiles) == bytes(World.peek(3, 2).floor.tiles)
        kit.forget(3)
        assert not kit._sent & {(3, 1), (3, 2)} and not kit.ahead.has((3, 1))
    finally:
        kit.release()


def test_a_run_lets_go_of_its_floors_and_the_next_one_has_its_own(engine):
    g = _open(engine, 2, seed=5)
    kit = g.view.kit
    assert kit.ahead.has((5, 2))
    h = _open(engine, 1, seed=6)
    assert h.view.kit is kit and not kit.ahead.has((5, 2)) and h.view.halls.floor.tiles == h.w.floor.tiles


# ---------------------------------------------------------------- hands
@pytest.mark.parametrize("shape", SHAPES)
def test_the_pointer_finds_the_tile_it_lies_on(engine, shape):
    g = _open(engine, 2, empty=True)
    v, w = g.view, g.w
    v.ui_size = shape
    for wide in (art3d.WIDE[0], 22.0, art3d.WIDE[1]):
        v.wide = wide
        for x in range(w.px - 4, w.px + 5):
            for y in range(w.py - 3, w.py + 4):
                for dx, dy in ((0, 0), (0.4, 0.4), (-0.4, 0.3)):
                    assert g._s2t(v.screen(x + dx, y + dy)) == (x, y)


def test_keys_walk_strike_wait_and_open_things(engine):
    g = _open(engine, 2, empty=True)
    x, y = _room(g)
    _key(engine, pygame.K_RIGHT)
    _key(engine, pygame.K_z)
    assert (g.w.px, g.w.py) == (x, y + 1) and g.w.turn == 2
    foe = _foe(g, "grunt", 1, 0, hp=30, max_hp=30)
    _key(engine, pygame.K_d)
    assert foe.hp < 30 and (g.w.px, g.w.py) == (x, y + 1)
    turn = g.w.turn
    _key(engine, pygame.K_SPACE)
    assert g.w.turn == turn + 1
    _key(engine, pygame.K_i)
    assert g.inv_open
    _key(engine, pygame.K_i)
    _key(engine, pygame.K_m)
    assert not g.inv_open and g.map_mode == 1


def test_a_click_walks_there_strikes_waits_and_picks_up(engine):
    g = _open(engine, 2, device="mouse", empty=True)
    w, v = g.w, g.view
    x, y = _room(g)
    engine.step(30)
    _press(engine, g, v.screen(x + 1, y + 1), steps=40)
    assert (w.px, w.py) == (x + 1, y + 1)
    foe = _foe(g, "grunt", -1, 0, hp=30, max_hp=30)
    engine.step(30)
    _press(engine, g, v.screen(foe.x, foe.y))
    assert foe.hp < 30 and (w.px, w.py) == (x + 1, y + 1)
    w.mons, w.mon_at = [], {}
    w.items[(w.px, w.py)] = FloorItem(w.px, w.py, "potion", {"id": "heal"})
    n = len(w.inv)
    _press(engine, g, v.screen(w.px, w.py))
    assert len(w.inv) == n + 1 and (w.px, w.py) not in w.items
    turn = w.turn
    _press(engine, g, v.screen(w.px, w.py))
    assert w.turn == turn + 1


@pytest.mark.parametrize("touch", [False, True])
def test_every_button_and_the_pack_answer_a_click_and_a_finger(engine, touch):
    g = _open(engine, 2, device="touch" if touch else "mouse", empty=True)
    w, hud = g.w, g.view.hud
    _room(g)
    w.inv += [{"k": "potion", "id": "might"}, {"k": "scroll", "id": "map"}, {"k": "potion", "id": "vigor"}]
    w.items[(w.px, w.py)] = FloorItem(w.px, w.py, "scroll", {"id": "fire"})
    engine.step(4)
    turn, n = w.turn, len(w.inv)
    _press(engine, g, hud.buttons()["wait"].center, touch)
    assert w.turn == turn + 1
    _press(engine, g, hud.buttons()["get"].center, touch)
    assert len(w.inv) == n + 1
    _press(engine, g, hud.buttons()["map"].center, touch)
    assert g.map_mode == 1
    _press(engine, g, (g.view.ui_size[0] / 2, 400), touch)
    assert g.map_mode == 0
    _press(engine, g, hud.buttons()["plan"].center, touch)                       # the small plan opens the big one
    assert g.map_mode == 1
    g.map_mode = 0
    i = next(i for i, it in enumerate(w.inv) if it.get("id") == "might")
    _press(engine, g, hud.slot(i).center, touch)
    assert w.might > 0 and len(w.inv) == n
    _press(engine, g, hud.buttons()["bag"].center, touch)
    assert g.inv_open
    i = next(i for i, it in enumerate(w.inv) if it.get("id") == "vigor")
    _press(engine, g, hud.rows()[i].center, touch)
    assert g.inv_sel == i and len(w.inv) == n
    most = w.max_hp
    _press(engine, g, hud.pack_buttons()["use"].center, touch)
    assert w.max_hp > most and len(w.inv) == n - 1
    i = next(i for i, it in enumerate(w.inv) if it.get("id") == "map")
    _press(engine, g, hud.rows()[i].center, touch)
    if len(w.inv) == n - 1:                                                      # (a tap on what is chosen already uses it)
        _press(engine, g, hud.pack_buttons()["drop"].center, touch)
    assert len(w.inv) == n - 2
    _press(engine, g, hud.pack_buttons()["close"].center, touch)
    assert not g.inv_open


def test_only_a_finger_gets_a_pause_button(engine):
    g = _open(engine, 1, device="touch", empty=True)
    x, y, _r = g.view.hud._pause()
    turn = g.w.turn
    _press(engine, g, (x, y), touch=True, steps=2)
    assert engine.top is not g and g.w.turn == turn
    engine.pop() if hasattr(engine, "pop") else engine.back_to_hub()
    g = _open(engine, 1, device="mouse", empty=True)
    _press(engine, g, (x, y), steps=2)
    assert engine.top is g


@pytest.mark.parametrize("which", ["engine", "classic"])
def test_a_gamepad_plays_all_of_it(app, engine, which):
    """The cross and the stick walk, in either window; the slant too; and every button has its use."""
    a = engine if which == "engine" else app
    if a is engine:
        g = _open(a, 2, device="gamepad", empty=True)
    else:
        a.launch(INFO, "Normal")
        g = a.current_game
        a.step(2)
        g.w.mons, g.w.mon_at, g.w.items = [], {}, {}
    w = g.w
    if a is engine:
        x, y = _room(g)
    else:
        rx, ry, rw, rh = max(w.floor.rooms, key=lambda r: r[2] * r[3])
        x, y = w.px, w.py = min((c, d) for c in range(rx, rx + rw) for d in range(ry, ry + rh) if all(w.floor.at(c + i, d + j) == dungeon.FLOOR for i in (-1, 0, 1) for j in (-1, 0, 1)))
        w.refresh_vision()
    a.input.release_all()
    _button(a, keys.PAD_RIGHT)
    assert (w.px, w.py) == (x + 1, y)
    _button(a, keys.PAD_LEFT)
    _button(a, keys.PAD_DOWN)
    assert (w.px, w.py) == (x, y + 1)
    _post(pygame.CONTROLLERBUTTONDOWN, instance_id=0, button=keys.PAD_UP)        # one thumb rolls onto two of them
    a.step(1)
    _post(pygame.CONTROLLERBUTTONDOWN, instance_id=0, button=keys.PAD_RIGHT)
    a.step(7)
    assert (w.px, w.py) == (x + 1, y)
    _post(pygame.CONTROLLERBUTTONUP, instance_id=0, button=keys.PAD_UP)          # and off again: no step for that
    _post(pygame.CONTROLLERBUTTONUP, instance_id=0, button=keys.PAD_RIGHT)
    a.step(6)
    assert (w.px, w.py) == (x + 1, y)
    turn = w.turn
    for axis, value in ((0, -23000), (1, 23000)):
        _post(pygame.CONTROLLERAXISMOTION, instance_id=0, axis=axis, value=value)
    a.step(6)
    assert (w.px, w.py) == (x, y + 1) and w.turn == turn + 1
    for axis in (0, 1):
        _post(pygame.CONTROLLERAXISMOTION, instance_id=0, axis=axis, value=0)
    a.step(6)
    assert w.turn == turn + 1
    _button(a, keys.PAD_A)
    assert w.turn == turn + 2                                                    # nothing here: a turn goes by
    w.items[(w.px, w.py)] = FloorItem(w.px, w.py, "potion", {"id": "might"})
    n = len(w.inv)
    _button(a, keys.PAD_A)
    assert len(w.inv) == n + 1
    _button(a, keys.PAD_X)
    assert g.inv_open
    while w.inv[g.inv_sel].get("id") != "might":
        _button(a, keys.PAD_DOWN, 2)
    _button(a, keys.PAD_A)
    assert w.might > 0 and len(w.inv) == n
    w.inv.append({"k": "scroll", "id": "map"})
    g.inv_sel = len(w.inv) - 1
    _button(a, keys.PAD_X)
    assert len(w.inv) == n and g.inv_open
    _button(a, keys.PAD_B)
    assert not g.inv_open and a.top is g
    _button(a, keys.PAD_Y)
    assert g.map_mode == 1
    a.input.release_all()


def test_a_held_stick_keeps_walking_and_no_faster_than_a_held_key(engine):
    counts = []
    for how in ("key", "pad"):
        g = _open(engine, 2, empty=True)
        w = g.w
        _room(g)
        moves = []
        g._act = lambda kind, dx=0, dy=0, m=moves: m.append((kind, dx, dy)) or None
        if how == "key":
            _post(pygame.KEYDOWN, key=pygame.K_RIGHT, mod=0, unicode="", scancode=0)
        else:
            _post(pygame.CONTROLLERBUTTONDOWN, instance_id=0, button=keys.PAD_RIGHT)
        engine.step(120)
        engine.input.release_all()
        assert set(moves) == {("move", 1, 0)} and w.turn == 0
        counts.append(len(moves))
    assert counts[0] - 1 <= counts[1] <= counts[0] and counts[1] > 10


# ---------------------------------------------------------------- what may be seen
def _cast_spy(g):
    """Everything the scene puts on its stage in a frame: (surface, x, z, height, tint)."""
    cast, got = g.view.kit.cast, []
    add = type(cast).add
    cast.add = lambda parts: (got.extend((s, float(m[0, 3]) / 1.5 - 0.5, float(m[2, 3]) / 1.5 - 0.5, p, m, tint) for s, p, m, tint in parts), add(cast, parts))[1]
    return got


def _look(parts) -> dict:
    """What a thing looks like, however many pieces it is made of: for every surface the room it takes up, how much there is of it and its tint."""
    out = {}
    for s, _x, _y, part, m, tint in parts:
        ends = np.array([[a, b, c, 1.0] for a in (0, 1) for b in (0, 1) for c in (0, 1)])
        ends[:, :3] = part.bounds[0] + ends[:, :3] * (part.bounds[1] - part.bounds[0])
        at = (np.asarray(m) @ ends.T).T[:, :3]
        lo, hi, n, tints = out.get(s, (np.full(3, 1e9), np.full(3, -1e9), 0, set()))
        out[s] = np.minimum(lo, at.min(axis=0)), np.maximum(hi, at.max(axis=0)), n + part.index_count, tints | {tuple(round(float(c), 3) for c in tint or (1, 1, 1, 1))}
    return {s: ([round(float(v), 2) for v in (*lo, *hi)], n, tints) for s, (lo, hi, n, tints) in out.items()}


def test_nothing_is_shown_that_the_run_does_not_know_of(engine):
    """However far you look round: whoever is out of the light is not on the stage at all, nor is anything you haven't seen."""
    for depth in (2, 4, 7, 9):
        g = _open(engine, depth, seed=depth)
        g.view.show_hud = False
        play, got = Delver(g, curious=99), _cast_spy(g)
        try:
            for _ in range(70):
                play()
                engine.step(8)                                                   # until whoever went into the dark has gone
                got.clear()
                engine.step(1)
                w = g.w
                w_seen = {(m.x, m.y) for m in w.mons if m.alive and (w.monster_visible(m) or m.disguised and w.explored[m.y * dungeon.W + m.x])}
                known = w_seen | {p for p in w.items if w.explored[p[1] * dungeon.W + p[0]]} | {(w.px, w.py)}
                dying = {(m.x, m.y) for m, *_ in g.view.fx.fallen}
                for _s, x, y, *_ in got:
                    assert min(math.dist((x, y), p) for p in known | dying) < 1.6, (depth, x, y)
                assert all(g.view.folk[m.uid].there == 0 for m in w.mons if m.alive and m.uid in g.view.folk and (m.x, m.y) not in w_seen)
        finally:
            del g.view.kit.cast.add


def test_a_mimic_gives_nothing_away(engine):
    """In the light, out of it, under the pointer and on the plan: a chest is a chest."""
    looks = []
    for real in (True, False):
        g = _open(engine, 4, empty=True, device="mouse")
        x, y = _room(g)
        if real:
            g.w.items[(x + 2, y)] = FloorItem(x + 2, y, "chest", {})
        else:
            _foe(g, "mimic", 2, 0, disguised=True, awake=False)
        got, one = _cast_spy(g), []
        try:
            for there in (True, False):
                if not there:                                                    # away from it, with little light
                    g.w.oil = 0.0
                    g.w.px = x - 3
                    g.w.refresh_vision()
                    g.rad_show = g.w.light_radius()
                assert ((x + 2, y) in g.w.visible) == there
                engine.step(30)
                got.clear()
                engine.step(1)
                parts = _look([one for one in got if abs(one[1] - x - 2) < 1.2 and abs(one[2] - y) < 1.2])
                glow = [tuple(round(float(c), 3) for c in light) for a, b, light, _far in g.view.kit.sight.glows if (a, b) == (x + 2, y)]
                g.hover_tile, g.hover_btn, g.hover_slot = (x + 2, y), None, -1
                one.append((parts, glow, g.view.hud.tip()))
        finally:
            del g.view.kit.cast.add
        looks.append(one)
    assert looks[0] == looks[1]
    (near, near_glow, tip), (far, far_glow, _tip) = looks[0]
    assert near and far and near_glow[0][0] > 3 * far_glow[0][0] > 0 and tip[0] == "Chest"
    assert next(iter(far["chestwood"][2]))[0] < 0.3                              # what you only remember is dim


def test_whom_you_only_feel_is_an_outline_and_never_looks_like_someone_you_see(engine):
    g = _open(engine, 4, empty=True)
    x, y = _room(g)
    g.w.oil = 20.0
    g.w.refresh_vision()
    far = next((a, b) for a in range(1, dungeon.W - 1) for b in range(1, dungeon.H - 1) if g.w.floor.at(a, b) == dungeon.FLOOR and (a, b) not in g.w.visible and 5 < math.dist((a, b), (x, y)) < 9)
    foe = _foe(g, "brute", far[0] - x, far[1] - y, awake=False)
    near = _foe(g, "grunt", 1, 0, awake=False)
    got = _cast_spy(g)
    try:
        engine.step(20)
        got.clear()
        engine.step(1)
        assert not [s for s, a, b, *_ in got if math.dist((a, b), far) < 1.4]
        g.w.clarity = 9
        engine.step(30)
        got.clear()
        engine.step(1)
        assert {s for s, a, b, *_ in got if math.dist((a, b), far) < 1.4} == {"felt"}
        assert "felt" not in {s for s, a, b, *_ in got if math.dist((a, b), (near.x, near.y)) < 0.4}
        g.w.clarity = 0
        engine.step(30)
        got.clear()
        engine.step(1)
        assert foe.alive and not [s for s, a, b, *_ in got if math.dist((a, b), far) < 1.4]
    finally:
        del g.view.kit.cast.add


def test_a_wraith_in_a_wall_stands_out_of_the_top_of_it(engine):
    g = _open(engine, 4, empty=True)
    _room(g)
    w, v = g.w, g.view
    engine.step(40)
    wall = next(p for p in sorted(w.visible, key=lambda p: math.dist(p, (w.px, w.py))) if w.floor.at(*p) == dungeon.WALL and v.halls.top(*p) > 1.0)
    m = _foe(g, "wraith", wall[0] - w.px, wall[1] - w.py, in_wall=True)
    engine.step(40)
    assert v.halls.top(*wall) == halls3d.HIGH and v.folk[m.uid].up == pytest.approx(halls3d.HIGH - 0.45, abs=0.02)
    w.mon_at.pop((m.x, m.y))
    m.x, m.y = w.px + 1, w.py
    w.mon_at[(m.x, m.y)] = m
    engine.step(60)
    assert v.folk[m.uid].up < 0.02


def test_a_blow_you_can_see_coming_is_marked_where_it_will_land(engine):
    g = _open(engine, 5, empty=True)
    x, y = _room(g)
    v = g.view
    assert v.danger() == []
    keg = _foe(g, "bloat", 2, 0, fuse=1)
    assert set(v.danger()) == {(x + 2 + a, y + b) for a in (-1, 0, 1) for b in (-1, 0, 1) if g.w.floor.walkable(x + 2 + a, y + b)}
    keg.fuse = 0
    _foe(g, "brute", -1, 0, wind=True)
    assert v.danger() == [(x, y)]
    g.w.mons.clear()
    g.w.mon_at.clear()
    _foe(g, "boss1", 3, 0, wind=True, wdir=(-1, 0))
    assert (x, y) in v.danger() and (x + 4, y) not in v.danger()


# ---------------------------------------------------------------- the light
def test_the_lantern_opens_a_new_floor_and_shuts_when_it_is_over(engine):
    g = _open(engine, 2)
    v = g.view
    g.w.descend_to(3)
    g._events((g.w.px, g.w.py))
    reach = []
    for _ in range(60):
        engine.step(1)
        reach.append(v.reach())
    assert reach[0] < 1.6 and all(b >= a - 0.12 for a, b in zip(reach, reach[1:], strict=False)) and reach[-1] == pytest.approx(g.rad_show, abs=0.05)
    g.w._hurt_player(99, "Imp", armour=False)
    g._events((g.w.px, g.w.py))
    for _ in range(60):
        engine.step(1)
        if engine.top is not g:
            break
    assert v.end > 0.4 and v.reach() < 0.8 * g.rad_show


# ---------------------------------------------------------------- effects
MOMENTS = (("hit", dict(at=(9, 9), foe="grunt", how="crit", who=SimpleNamespace(uid=-1, kind="grunt"), dealt=5)), ("hurt", dict(amount=4, side=(9, 9))), ("explode", dict(at=(9, 9))), ("pickup", dict(at=(9, 9), what="oil")), ("drink", dict(potion="heal")), ("heal", {}),
           ("teleport", dict(left=(9, 9))), ("mapped", dict(at=(9, 9))), ("fire", dict(at=(9, 9))), ("reveal", dict(at=(9, 9))), ("summon", dict(at=(9, 9))), ("drain", {}), ("sicken", {}),
           ("dark", {}), ("open", dict(at=(9, 9))), ("bolt", dict(line=(9, 9, 12, 12, (150, 160, 255)), life=0.2)))


def test_every_effect_shows_something_comes_to_an_end_and_leaves_the_games_chance_alone(engine):
    g = _open(engine, 4, empty=True)
    _room(g)
    boss = _foe(g, "boss2", 2, 0)
    engine.step(20)
    v = g.view
    own = g.w.rng.getstate()
    random.seed(9)
    np.random.seed(9)
    want = random.random(), np.random.random()
    random.seed(9)
    np.random.seed(9)
    for kind, kw in (*MOMENTS, ("death", dict(who=boss))):
        v.event(kind, **kw)
        busy = 0
        for i in range(240):
            v.fx.update(1 / 60)
            busy = max(busy, sum(len(p.alive) for p in (v.fx.chips, v.fx.motes, v.fx.puffs)) + len(v.fx.lamps()))
            if i == 6:
                v.draw(engine.engine.gfx)
        assert busy > 3 and v.fx.quiet, kind
    assert (random.random(), np.random.random()) == want and g.w.rng.getstate() == own


def test_the_particles_setting_is_the_players():
    for amount, least, most in ((0.0, 0, 0), (0.5, 20, 60), (1.0, 50, 110)):
        fx = effects3d.Effects(3, amount)
        fx.explode(5, 5)
        fx.update(1 / 60)
        assert least <= len(fx.chips.alive) + len(fx.puffs.alive) <= most


def test_the_dead_fall_and_are_gone(engine):
    g = _open(engine, 2, empty=True)
    _room(g)
    foe = _foe(g, "grunt", 1, 0, hp=1)
    engine.step(20)
    got = _cast_spy(g)
    try:
        g.w._damage_mon(foe, 9, "hit")
        g._events((g.w.px, g.w.py))
        engine.step(4)
        assert g.view.fx.fallen and [1 for s, a, b, *_ in got if math.dist((a, b), (foe.x, foe.y)) < 0.5]
        engine.step(60)
        got.clear()
        engine.step(1)
        assert not g.view.fx.fallen and not [1 for s, a, b, *_ in got if math.dist((a, b), (foe.x, foe.y)) < 0.4 and (foe.x, foe.y) not in g.w.items]
    finally:
        del g.view.kit.cast.add


def test_with_reduced_motion_nothing_shakes_flickers_or_floats(engine, monkeypatch):
    seen = []
    for calm in (False, True):
        g = _open(engine, 4, empty=True, calm=calm)
        x, y = _room(g)
        g.w.oil = 30.0
        g.w.refresh_vision()
        g.w.items[(x + 1, y)] = FloorItem(x + 1, y, "potion", {"id": "heal"})
        engine.step(240)                                                         # (the camera has come to rest)
        r, got = g.view.r, []
        begin = type(r).begin
        r.begin = lambda cam, env, lights=(), time=0.0, r=r, got=got, begin=begin: (got.append((tuple(cam.position), time, lights[0].intensity)), begin(r, cam, env, lights=lights, time=time))[1]
        things = _cast_spy(g)
        try:
            g.shake.add(1.0)
            engine.step(12)
            bottle = [float(m[1, 3]) for _s, a, b, _p, m, _t in things if math.dist((a, b), (x + 1, y)) < 0.3]
        finally:
            del g.view.kit.cast.add, r.begin
        seen.append([np.ptp([p for p, *_ in got], axis=0).max(), np.ptp([t for _p, t, _l in got]), np.ptp([light for *_, light in got]), np.ptp(bottle)])
    assert min(seen[0]) > 0.003 and max(seen[1]) < 0.0015, seen


# ---------------------------------------------------------------- the interface
def _hits(a, b, slack=1.0):
    return a[0] + slack < b[0] + b[2] and b[0] + slack < a[0] + a[2] and a[1] + slack < b[1] + b[3] and b[1] + slack < a[1] + a[3]


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("device", ["keyboard", "mouse", "touch", "gamepad"])
def test_the_interface_fits_every_window(engine, monkeypatch, shape, device):
    """All of it lies in the window, no word on another, no button on a slot, with as much to say as there can be."""
    g = _open(engine, 5, device=device, empty=True)
    w, v = g.w, g.view
    _room(g)
    w.inv = [{"k": "potion", "id": p} for p in ("heal", "murk", "vigor", "clarity")] + [{"k": "scroll", "id": "teleport"}, {"k": "weapon", "tier": 5}, w.weapon, w.armour]
    w.poison, w.murk, w.clarity, w.oil, w.gold = 12, 14, 22, 9.0, 12345
    w.log = [["You open the chest: a Dread Greatsword (10-16). You put it into your pack for later.", (200, 200, 255), 3]] * 3
    w.items[(w.px, w.py)] = FloorItem(w.px, w.py, "armour", {"tier": 5})
    _foe(g, "boss1", 3, 0)
    monkeypatch.setattr(type(engine.engine.gfx), "ui_size", property(lambda _s: shape))
    engine.step(6)
    hud = v.hud
    spy = _Spy(monkeypatch)
    for state in ("play", "banner", "notice", "pack", "map"):
        g.inv_open, g.map_mode, g.floor_banner, g.notice = state == "pack", int(state == "map"), None, None
        if state == "banner":
            g.floor_banner = ["Floor 5", 1.0, 2.2]
        if state == "notice":
            g.notice = ["The Lantern Eater waits below", "Heal up first. Step on the stairs again to go down.", 2.0, 4.0]
        hud.point_a = float(device in ("mouse", "touch"))
        hud.pack_a, hud.map_a = float(state == "pack"), float(state == "map")
        spy.said.clear()
        hud.draw(engine.engine.gfx, 1 / 60)
        said = [(t, b) for t, b, colour in spy.said if len(colour) < 4 or colour[3] > 3]
        for text, (x, y, a, b) in said:
            assert x >= -1 and x + a <= shape[0] + 1 and y >= -1 and y + b <= shape[1] + 1, (state, text)
        first = {"pack": "Pack", "map": "The Hollow, floor 5"}.get(state)          # (these two cover what is behind them)
        over = said[max(i for i, (t, _b) in enumerate(said) if t == first):] if first else said
        assert len(over) > 2, state
        for i, (one, box) in enumerate(over):
            for two, other in over[i + 1:]:
                assert not _hits(box, other, 2.0), (state, one, two)
    rects = [hud.slot(i) for i in range(8)] + list(hud.buttons().values())
    window = pygame.Rect(0, 0, *shape)
    assert all(window.contains(r) for r in rects) and window.contains(hud.panel())
    assert not any(a.colliderect(b) for i, a in enumerate(rects) for b in rects[i + 1:])
    assert shape[1] - g.toast_low <= hud.slot(0).y - 10 and shape[1] - g.toast_low <= min(r.y for name, r in hud.buttons().items() if name != "plan") - 10 or not hud._stacked
    assert shape[1] - g.toast_low - 90 > shape[1] / 2                            # trophies are told of over the pack, and under you
    rows = hud.rows() + list(hud.pack_buttons().values()) + [hud._detail()]
    assert all(hud.panel().contains(r) for r in rows) and not any(a.colliderect(b) for i, a in enumerate(rows) for b in rows[i + 1:])


def test_numbers_over_one_head_never_lie_on_each_other(engine, monkeypatch):
    g = _open(engine, 2, empty=True)
    x, y = _room(g)
    g._pop(x, y, "-7", (255, 90, 90), 26)
    g._pop(x, y, "-1", (255, 90, 90), 26)
    g._pop(x, y - 0.4, "!!", (255, 90, 90), 24)
    g._pop(x, y, "+12", (90, 255, 90), 20)
    spy = _Spy(monkeypatch)
    engine.step(1)
    boxes = [b for t, b, _c in spy.said if t in ("-7", "-1", "!!", "+12")]
    assert len(boxes) == 4 and not any(_hits(a, b, 3.0) for i, a in enumerate(boxes) for b in boxes[i + 1:])


def test_the_interface_says_what_matters_when_it_matters(engine, monkeypatch):
    spy = _Spy(monkeypatch)
    g = _open(engine, 1, empty=True)
    words = lambda: (spy.said.clear(), engine.step(1), spy.words())[2]  # noqa: E731
    engine.step(60)
    assert {"Arrows", "Walk and strike", "Floor 1", "THE UNDERCROFT"} <= set(words())
    g.input.last_device = "gamepad"
    assert {"Stick", "Pick up or wait"} <= set(words())
    g.w.turn = 30
    engine.step(20)
    assert "Stick" not in words()
    g.w.oil = 12.0
    assert f"The lantern dies in {g.w.light_turns} turns" in words()
    g.w.oil = 0.0
    assert f"The dark bites in {g.w.dark_in} turns" in words()
    g.w.poison = 3
    assert "Poison 3" in words()
    g.w.items[(g.w.px, g.w.py)] = FloorItem(g.w.px, g.w.py, "scroll", {"id": "fire"})
    assert "Pick up: Scroll of Fire" in words()
    _room(g)
    g.view.hud.new = set()                                                       # (somebody new is told of besides)
    boss = _foe(g, "boss2", 1, 0)
    assert data.MONSTERS["boss2"]["name"] in words()
    boss.awake = False
    assert data.MONSTERS["boss2"]["name"] not in words() and "z" in words()


def test_whatever_can_be_carried_has_its_picture(engine):
    """Taken of the thing itself, once, on nothing."""
    g = _open(engine, 1, draw=True)
    kit = g.view.kit
    for it in ({"k": "potion", "id": "heal"}, {"k": "scroll", "id": "fire"}, {"k": "weapon", "tier": 3}, {"k": "armour", "tier": 5}):
        look = g.w.look.get(it.get("id"))
        picture = kit.picture(it, look)
        img = np.frombuffer(picture.read(), np.uint8).reshape(view3d.PICTURE, view3d.PICTURE, 4)
        body = img[..., 3] > 128
        assert 0.02 < body.mean() < 0.7 and img[body][:, :3].mean() > 40 and not body[0].any() and not body[-1].any()
        assert kit.picture(it, look, may_make=False) is picture
    corked = np.nonzero(np.frombuffer(kit.picture({"k": "potion", "id": "heal"}, (0, "round")).read(), np.uint8).reshape(view3d.PICTURE, view3d.PICTURE, 4)[..., 3] > 128)
    top, bottom = corked[1][corked[0] < corked[0].min() + 12], corked[1][corked[0] > corked[0].max() - 50]
    assert np.ptp(top) < np.ptp(bottom)                                          # its neck is above


def test_it_really_draws(engine):
    """A frame of the real thing: the hero's place is bright, what is not known is black."""
    g = _open(engine, 2, draw=True, empty=True)
    x, y = _room(g)
    g.view.show_hud = False
    engine.step(40, 1 / 30)
    img = engine.engine.read().astype(float).mean(axis=2)
    u, v = g.view.screen(x, y)
    ui = g.view.ui_size
    px, py = int(u / ui[0] * SIZE[0]), int(v / ui[1] * SIZE[1])
    assert img[py - 12:py + 12, px - 12:px + 12].mean() > 45
    dark = [(a, b) for a in range(2, SIZE[0], 9) for b in range(2, SIZE[1], 9)
            if (lambda t: all(not (0 <= t[0] + i < dungeon.W and 0 <= t[1] + j < dungeon.H) or not g.w.explored[(t[1] + j) * dungeon.W + t[0] + i] for i in (-2, -1, 0, 1, 2) for j in (-1, 0, 1, 2, 3)))(
                g.view.tile((a / SIZE[0] * ui[0], b / SIZE[1] * ui[1])))]
    assert len(dark) > 20 and max(img[b, a] for a, b in dark) < 14
