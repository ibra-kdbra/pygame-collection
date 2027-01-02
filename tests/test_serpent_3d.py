"""Serpent in the engine window: the same game as in the classic one, step by step. The serpent is always seen where the rules have it, or on
its way there, and never jumps; nothing that can be eaten or run into is ever out of sight; and a finger means the place on the floor that it
points at."""

import math
import random
import sys
import threading
from pathlib import Path

import numpy as np
import pygame
import pytest

from arcadium.config import HEIGHT, WIDTH
from arcadium.core.scene import Scene
from arcadium.engine.ahead import Ahead
from arcadium.games.base import by_id
from arcadium.games.serpent import art3d, effects3d, houses3d, hud3d, serpent3d, view3d
from arcadium.games.serpent import game as R
from arcadium.games.serpent.layouts import COLS, LAYOUTS, ROWS

from .conftest import close_engine

SIZE = (960, 540)
INFO = by_id("serpent")
MODES = ("Classic", "Wrap", "Maze")
KEYS = {(1, 0): pygame.K_RIGHT, (-1, 0): pygame.K_LEFT, (0, 1): pygame.K_DOWN, (0, -1): pygame.K_UP}


@pytest.fixture(scope="module")
def tools():
    path = str(Path(__file__).resolve().parents[1] / "tools")
    sys.path.insert(0, path)
    try:
        import serpent_shots

        yield serpent_shots
    finally:
        sys.path.remove(path)


def _key(key, down=True):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN if down else pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))


def _button(pos, down=True):
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN if down else pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=False))


def _move(pos):
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(1, 1), buttons=(1, 0, 0), touch=False))


def _finger(kind, across, down, fid=5):
    pygame.event.post(pygame.event.Event(kind, finger_id=fid, touch_id=1, x=across, y=down, dx=0.0, dy=0.0, pressure=1.0))


def _state(g):
    return (tuple(g.body), g.dir, tuple(g.queue), g.score, g.eaten, g.streak, g.speed_level, g.grow, g.started, g.dying, g.stage, tuple(sorted(g.obstacles)),
            tuple(sorted(g.incoming or ())), tuple((i.kind, i.pos, round(i.age, 9)) for i in g.items), round(g.acc, 9), round(g.slow_t, 9))


# ---------------------------------------------------------------- the rules, in both windows
def _plays(app, find, mode, frames, seed=11):
    """A run by somebody who is good and then gets careless: what the rules said after every frame."""
    app.input.release_all()
    app.launch(INFO, mode, replace=app.current_game is not None)
    g = app.current_game
    g.items.clear()
    g.dice, g.fallen = seed, 0
    g._spawn_apple()
    out = []
    app.step(1, 1 / 60)
    _key(KEYS[1, 0])
    app.step(1, 1 / 60)
    _key(KEYS[1, 0], False)
    for i in range(frames):
        want = find(g) if not g.queue and not g.dying and i < frames * 0.8 else None
        if want and want != g.dir:
            _key(KEYS[want])
        app.step(1, 1 / 40)
        if want and want != g.dir:
            _key(KEYS[want], False)
        out.append(_state(g))
        if g.over:
            break
    return out


@pytest.mark.parametrize("mode", MODES)
def test_it_is_the_same_game_in_both_windows(app, engine, tools, mode):
    was = engine.settings["reduced_motion"]
    here = _plays(app, tools.find, mode, 1500)
    shoot, view3d.GlassView.shoot = view3d.GlassView.shoot, lambda *_a: None
    try:
        there = _plays(engine, tools.find, mode, 1500)
    finally:
        view3d.GlassView.shoot = shoot
        engine.settings["reduced_motion"] = was
        engine.back_to_hub()
        app.back_to_hub()
    assert len(here) == len(there) > 500 and here == there
    assert max(s[4] for s in here) > 9, "somebody ate"


def test_fruit_falls_on_the_same_cells_for_everybody(app):
    """The days' challenge: however long somebody takes, and whatever else happens, the next fruit is the same one."""
    seen = []
    for wait in (0, 7):
        random.seed(5)
        app.launch(INFO, "Classic", replace=app.current_game is not None)
        g = app.current_game
        g.items.clear()                                           # (the first one fell by the dice of its own run)
        g.dice = 99
        cells = []
        for _ in range(12):
            for _ in range(wait):
                random.random()
            cells.append(g._free_cell())
        seen.append(cells)
    assert seen[0] == seen[1] and len(set(seen[0])) > 9
    app.back_to_hub()


def test_what_is_ahead(app):
    app.launch(INFO, "Maze", replace=app.current_game is not None)
    g = app.current_game
    g._begin((1, 0))
    g.items.clear()
    g.obstacles = frozenset({(16, 9)})
    g.body = [(15, 9), (14, 9), (13, 9)]
    assert g.ahead() == ((16, 9), "pot")
    g.body, g.dir = [(COLS - 1, 3), (COLS - 2, 3)], (1, 0)
    assert g.ahead() == ((COLS, 3), "wall")
    ring = [(5, 5), (5, 6), (6, 6), (6, 5)]
    g.body, g.dir = list(ring), (1, 0)
    assert g.ahead() == ((6, 5), ""), "its tail moves out of the way"
    g.grow = 1
    assert g.ahead() == ((6, 5), "body"), "but not while it grows"
    g.grow, g.wrap, g.body, g.obstacles = 0, True, [(COLS - 1, 3), (COLS - 2, 3)], frozenset()
    assert g.ahead() == ((0, 3), "")
    app.back_to_hub()


def test_slowness_ends_without_a_jump(app):
    app.launch(INFO, "Classic", replace=app.current_game is not None)
    g = app.current_game
    g._begin((1, 0))
    g.slow_t = 0.01
    g.acc = 0.5 * g.interval()
    g.update(0.02)
    assert g.slow_t <= 0 and abs(g.acc / g.interval() - 0.5) < 0.16
    app.back_to_hub()


# ---------------------------------------------------------------- what is seen in between
class _Lies:
    """Where a serpent was told to lie."""

    def pose(self, cells, begin, end, steps=0.0, turn=None, lumps=(), out=0.0, gaze=(0, 0), dive=None, gone=0.0, **how):
        at, _way = serpent3d.spine(cells, [begin, end], begin)
        self.head, self.tail, self.gone, self.lumps, self.out, self.gaze = at[0], at[1], gone, list(lumps), out, gaze
        self.long, self.turn, self.how = end - begin, turn, how
        m = np.eye(4)
        m[0, 3], m[2, 3] = art3d.at_cell(*at[0])
        self.heads = [m]


def _seen(app, mode, seed=0):
    app.launch(INFO, mode, replace=app.current_game is not None)
    g = app.current_game
    g.items.clear()
    g.dice, g.fallen = seed, 0
    g._spawn_apple()
    s = view3d.Sight(art3d.house_of(mode), 1.0, seed)

    def tell(kind, **kw):
        s.steps, s.dir = g.steps, g.dir
        s.event(kind, **kw)
    g._tell = tell
    return g, s, _Lies()


@pytest.mark.parametrize("mode, start", [("Classic", (0, -1)), ("Wrap", (-1, 0)), ("Maze", (0, 1))])
def test_nothing_jumps(app, tools, mode, start):
    """A whole run, at frames of all lengths: between two of them it never comes further than its speed allows."""
    rnd = random.Random(3)
    g, s, it = _seen(app, mode, 21)
    size, was, frames = np.array((COLS, ROWS)), None, 0
    angle = math.acos(start[0])
    for i in range(6000):
        dt = rnd.choice((1 / 60, 1 / 60, 1 / 144, 1 / 30))
        if i == 3:
            g._begin(start)
        elif g.started and g.acc > 0.4 * g.interval() and not g.queue and i < 2600:
            d = tools.find(g)
            if d and d != g.dir:
                g._queue_dir(d)
        g.update(dt)
        s.step(g, dt)
        if not s.pose(g, it) or it.gone:
            break
        now = it.head.copy(), it.tail.copy()
        if was is not None:
            fair = dt / g.interval() + (3.4 * dt if not g.dying else 5.5 * dt)          # (letting go of something it waited before, or the blow)
            if s.swung < view3d.SWING + 0.04:
                fair += 2.4 * angle * 1.6 * dt / view3d.SWING                           # (it turns round where it stands: its tail has the longest way)
            for a, b, what in zip(now, was, ("its head", "its tail"), strict=True):
                d = a - b
                d -= size * np.round(d / size)
                assert math.hypot(*d) < fair + 0.02, (what, i, g.steps, dt, s.hold, g.dying)
        was, frames = now, frames + 1
    assert frames > 1000 and g.eaten > 9 and g.dying
    app.back_to_hub()


def test_its_head_waits_before_what_is_in_its_way(app):
    """While the rules let it turn, it never has its nose in a wall."""
    for hit, setup in (("wall", lambda g: setattr(g, "body", [(COLS - 1 - i, 9) for i in range(5)])),
                       ("pot", lambda g: (setattr(g, "body", [(10 - i, 9) for i in range(5)]), setattr(g, "obstacles", frozenset({(11, 9)}))))):
        g, s, it = _seen(app, "Classic")
        g._begin((1, 0))
        g.items.clear()
        g.steps = 9
        setup(g)
        for k in np.linspace(0.0, 0.999, 40):
            g.acc = k * g.interval()
            s.step(g, 1 / 60)
            s.pose(g, it)
            nose = it.head[0] + view3d.NOSE
            assert nose <= g.body[0][0] + view3d.FREE[hit] + 1e-6, (hit, k)
        assert s.hold > 0.2
        g._queue_dir((0, 1))
        g._step()
        for _ in range(30):
            s.step(g, 1 / 60)
        assert s.hold < 0.02, "and once it has turned it catches up"
    app.back_to_hub()


def test_running_into_something_is_seen(app):
    g, s, it = _seen(app, "Wrap")
    g._begin((1, 0))
    g.items.clear()
    # (across the open edge: what it bites into is on the other side of the floor)
    g.steps, c = 40, COLS - 1
    g.body = [(c, 5), (c - 1, 5), (c - 2, 5), (c - 3, 5), (c - 3, 4), (c - 3, 3), (c - 2, 3), (c - 1, 3), (c, 3), (0, 3), (0, 4), (0, 5), (0, 6), (0, 7)]
    g.acc = g.interval() - 1e-6
    s.step(g, 1 / 60)
    s.pose(g, it)
    x = it.head[0]
    waited = 0
    for _ in range(9):
        g.update(1 / 60)
        if g.dying:
            break
        waited += 1
        s.step(g, 1 / 60)
        s.pose(g, it)
        assert abs(it.head[0] - x) < 0.02, "it waits for a moment"
    assert g.dying and s.bump == "body" and waited >= 3
    far = []
    for _ in range(22):
        s.step(g, 1 / 60)
        assert s.pose(g, it) and it.gone == 0.0
        far.append(it.head[0] - x)
    assert max(far) > 0.05 and max(far) < 0.4 and np.argmax(far) < 6, "into it"
    assert far[-1] < max(far) - 0.1, "and back"
    seconds = 0.0
    while s.pose(g, it):
        s.step(g, 1 / 60)
        seconds += 1 / 60
        assert seconds < 3
    s.step(g, 0.05)
    assert s.shed == len(g.body) and len(s.fx.leaves.alive) > 40, "then it turns into leaves, cell by cell"
    app.back_to_hub()


def test_it_looks_at_what_it_ran_into(app):
    g, s, it = _seen(app, "Classic")
    g._begin((1, 0))
    g.items.clear()
    g.body, g.steps = [(COLS - 1, 5), (COLS - 1, 4), (COLS - 1, 3), (COLS - 1, 2)], 40
    g.dir, g.head_angle = (0, 1), math.pi / 2
    g._queue_dir((1, 0))
    g.acc = g.interval() - 1e-6
    for _ in range(9):
        g.update(1 / 60)
    assert g.dying
    for _ in range(20):
        s.step(g, 1 / 60)
        s.pose(g, it)
    assert abs(it.turn - math.pi / 2) < 0.01, "to the right, where the wall is"
    app.back_to_hub()


@pytest.mark.parametrize("cells", [3, 40, 300])
def test_it_is_gone_before_the_results_come(app, cells):
    g, s, it = _seen(app, "Classic")
    g._begin((1, 0))
    row = [(x if y % 2 == 0 else COLS - 1 - x, y) for y in range(ROWS) for x in range(COLS)]
    g.body = row[:cells]
    g._die((9, 9))
    delay, t = g._results_delay, 0.0
    while s.pose(g, it):
        s.step(g, 1 / 60)
        t += 1 / 60
    assert t < delay + 0.35


def test_what_can_be_eaten_never_goes_out_of_sight(app):
    g, s, _it = _seen(app, "Classic")
    for kind, ttl in ((R.APPLE, None), (R.GOLD, 8.0), (R.SLOW, 10.0)):
        one = R.Item(kind, (4, 4), ttl)
        g.items = [one]
        for age in np.arange(0.0, ttl or 12.0, 1 / 60):
            one.age = float(age)
            s.time = float(age)
            high, size = s.lies(one)
            assert size > 0.38 and 0.0 <= high <= view3d.HIGH, (kind, age)
            assert age < 0.6 or size > 0.45 and high == 0.0, (kind, age)
    app.back_to_hub()


def test_a_fruit_is_the_same_one_for_as_long_as_it_lies_there(app):
    g, s, _it = _seen(app, "Maze")
    seen = []
    for i in range(30):
        g.items = [R.Item(R.APPLE, (i % COLS, 3))]
        s.step(g, 1 / 60)
        kind = s.kind(g.items[0])
        s.step(g, 1 / 60)
        assert s.kind(g.items[0]) == kind in s.look.fruit
        seen.append(kind)
    assert all(a != b for a, b in zip(seen, seen[1:], strict=False)) and set(seen) == set(s.look.fruit)
    one = g.items[0]
    one.age = 5.0
    s.step(g, 1 / 60)
    assert s.lies(one)[0] == 0.0
    one.pos = (20, 9)                                             # a pot came up under it
    assert s.lies(one)[0] > 0.8, "it falls down where it is now"
    app.back_to_hub()


def test_what_it_has_eaten_goes_through_it(app):
    g, s, it = _seen(app, "Classic")
    g._begin((1, 0))
    g.body, g.steps = [(12 - i, 9) for i in range(8)], 20
    g.items = [R.Item(R.APPLE, (13, 9))]
    g.items[0].age = 1.0
    where = []
    for _ in range(140):
        g.acc = min(g.acc, g.interval())
        g.update(1 / 60)
        if g.dying:
            break
        s.step(g, 1 / 60)
        s.pose(g, it)
        assert not (s.snapped and it.out), "its mouth is full"
        where.append(it.lumps[0][0] if it.lumps else None)
    got = [w for w in where if w is not None]
    assert got and got[0] < 1.2 and all(b > a - 1e-9 for a, b in zip(got, got[1:], strict=False)) and max(got) > 5
    app.back_to_hub()


# ---------------------------------------------------------------- pots
def test_pots_come_up_and_go_down(app):
    g, s, _it = _seen(app, "Maze")
    g._begin((1, 0))
    g.items.clear()
    g.stage, g.obstacles = 1, LAYOUTS[1]
    g._begin_layout_change()
    new, old = g.incoming - LAYOUTS[1], LAYOUTS[1] - g.incoming

    def up(cells):
        got = {}
        for some, high in view3d.pots(g, s):
            for c in some:
                assert c not in got, "never two pots on one cell"
                got[c] = high
        return [got.get(c, 0.0) for c in cells]

    was = up(new)
    assert not g.obstacles and set(up(old)) == {1.0}, "from now on the old ones are no walls any more,"
    down, t = up(old), 0
    while g.incoming:
        assert t == 0 or up(old) < down or set(down) == {0.0}, "and they sink"
        down, t = up(old), t + 1
        now = up(new)
        assert all(0 <= b - a < 0.05 for a, b in zip(was, now, strict=True)) and max(now) <= view3d.RISEN, "and what is only a warning is never as high"
        was = now
        g.acc = 0.0                                               # (it waits meanwhile)
        g.update(1 / 60)
        s.step(g, 1 / 60)
    walls = [c for c in new if c in g.obstacles]
    assert min(was) > 0.9 * view3d.RISEN and len(walls) > 5
    for _ in range(int(view3d.SET * 60) + 2):
        s.step(g, 1 / 60)
    assert set(up(walls)) == {1.0} and set(down) == {0.0}
    for _ in range(int(view3d.SINK * 60) + 2):
        s.step(g, 1 / 60)
    assert set(up(old | (new - g.obstacles))) == {0.0}
    app.back_to_hub()


# ---------------------------------------------------------------- effects
def test_effects_have_dice_of_their_own_and_end():
    fx = effects3d.Effects(1.0, 4)
    random.seed(1)
    np.random.seed(1)
    a = random.random(), np.random.random()
    random.seed(1)
    np.random.seed(1)
    fx.splash(0, 0.1, 0, ((255, 0, 0),), 20)
    fx.scatter(0, 0, art3d.LOOKS["palm"].coat, 12)
    fx.raise_dust(0, 0, (200, 200, 200), 5)
    fx.ring(0, 0, 0, (255, 255, 255))
    assert (random.random(), np.random.random()) == a
    assert len(fx.juice.alive) == 20 and len(fx.leaves.alive) == 12
    for _ in range(200):
        fx.update(1 / 60)
        assert (fx.leaves.pos[fx.leaves.alive, 1] > 0).all() and np.isfinite(fx.leaves.pos).all()
    assert not len(fx.juice.alive) and not len(fx.leaves.alive) and not len(fx.dust.alive) and not fx.rings
    none = effects3d.Effects(0.0, 4)
    none.splash(0, 0, 0, ((255, 0, 0),))
    none.scatter(0, 0, art3d.LOOKS["palm"].coat)
    none.raise_dust(0, 0, (9, 9, 9))
    assert not len(none.juice.alive) and not len(none.leaves.alive) and not len(none.dust.alive)


def test_what_shows_where_a_pot_comes_up_is_as_wide_as_a_cell():
    p = np.asarray(effects3d.square().positions)
    assert np.allclose(np.abs(p[:, [0, 2]]).max(axis=0), art3d.CELL * 0.47) and np.abs(p[:, 1]).max() == 0


# ---------------------------------------------------------------- where a finger points
@pytest.mark.parametrize("aspect", [4 / 3, 16 / 9, 2.4, 0.7])
@pytest.mark.parametrize("sway", [(0.0, 0.0), (0.1, 0.05)])
def test_a_point_of_the_screen_is_a_place_on_the_floor(aspect, sway):
    cam = art3d.camera(aspect, sway, (0.01, -0.02))
    for col, row in ((0, 0), (COLS - 1, 0), (13, 8.5), (0, ROWS - 1), (COLS - 1, ROWS - 1), (-3, 20)):
        x, z = art3d.at_cell(col, row)
        got = art3d.on_floor(cam, aspect, *art3d.on_screen(cam, aspect, x, 0.0, z))
        assert np.allclose(got, (col, row), atol=2e-3)


# ---------------------------------------------------------------- what is made ahead
class _Made:
    kept = ()

    def __init__(self, key, log):
        self.key, self.log = key, log

    def release(self):
        self.log.append(self.key)


def _kit(threaded):
    kit = view3d.Kit.__new__(view3d.Kit)
    kit.maker, kit.ctx, kit.houses, kit._air, kit._sent = Ahead(threaded=threaded), None, [], {}, set()
    kit.bits, kit.air = _Made("bits", []), lambda key: None
    return kit


def test_two_houses_are_kept_and_the_one_not_used_for_longest_goes(monkeypatch):
    log = []
    monkeypatch.setattr(view3d, "Place", lambda _ctx, key: _Made(key, log))
    kit = _kit(False)
    for key in ("palm", "lily", "palm", "night"):
        kit.want(key)
        assert kit.get_ready(key, 0.0)
    assert log == ["lily"] and kit.houses == ["night", "palm"]
    kit.want("lily")
    assert log == ["lily", "palm"] and not kit._sent - {"night"}


def test_a_house_that_is_being_made_is_not_waited_for(monkeypatch):
    log, go, begun = [], threading.Event(), threading.Event()

    def make(_ctx, key):
        if key == "palm":
            begun.set()
            go.wait(20)
        return _Made(key, log)

    monkeypatch.setattr(view3d, "Place", make)
    kit = _kit(True)
    kit.want("palm")
    assert begun.wait(20) and not kit.get_ready("palm", 0.01)
    kit.want("lily")
    kit.want("night")                                             # somebody can't decide on a mode
    assert "palm" in kit.houses and not log
    go.set()
    assert kit.maker.get("palm").key == "palm"
    kit.want("night")
    assert "palm" not in kit.houses and log == ["palm"]
    kit.maker.release()


# ---------------------------------------------------------------- the engine window (GPU)
@pytest.fixture(scope="module")
def engine():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    mp = pytest.MonkeyPatch()
    env = art3d.environment
    mp.setattr(art3d, "environment", lambda ctx, key, samples=16: env(ctx, key, samples))
    try:
        a = App(headless=True, audio=False, engine=True, window_size=SIZE, storage=Storage(memory=True))
    except Exception as e:  # noqa: BLE001
        mp.undo()
        pytest.skip(f"no OpenGL here: {e}")
    if a.engine is None:
        mp.undo()
        pytest.skip("no OpenGL here")
    a.storage.game("serpent")["seen_help"] = True
    a.push(Scene(a), fade=False)                                  # (in place of the launcher)
    yield a
    close_engine(a)
    mp.undo()


def _open(app, mode="Classic", body=None, items=(), started=True, draw=False, calm=False, device="keyboard", direction=(1, 0)):
    """A run with the serpent on these cells. Unless ``draw``, everything but the 3D rendering itself takes place."""
    app.settings["reduced_motion"] = calm
    if app.current_game is not None:
        app.back_to_hub()
    app.input.release_all()
    app.launch(INFO, mode)
    g = app.current_game
    g.dice, g.fallen = 7, 0
    g.view.shoot = lambda *_a: None
    g.input.last_device = device
    app.step(16, 1 / 30)                                          # until the window has faded in
    assert g.view.loaded and not g.started
    g.items = []
    g.view.sight.come, g.view.sight.rest = 9.0, 0.0               # (how it comes out from under the leaves is another test's business)
    if started:
        g._begin(direction)
        g.view.sight.swung, g.view.hud.start = 9.0, 0.0           # (and the words from before it have gone)
        g.steps = 30
    if body:
        g.body, g.dir, g.head_angle = list(body), direction, math.atan2(direction[1], direction[0])
        g.left.clear()
        g.h_old, g.t_old = g.body[1], g.body[-1]
    for kind, pos in items:
        g.items.append(R.Item(kind, pos, {R.GOLD: 8.0, R.SLOW: 10.0}.get(kind)))
        g.items[-1].age = 1.0
    g.view.sight.put.clear()
    g.view.sight.kinds.clear()
    g.acc, g.tongue_t, g.blink_t = 0.0, 1.0, 9.0
    app.toasts.items.clear()
    if draw:
        del g.view.shoot
        app.step(1, 1 / 480)
    return g


def _picture(app):
    return np.asarray(app.engine.read())[..., :3].astype(float)


def _pixel(g, col, row, high=0.0):
    x, y = g.view.screen(col, row, high)
    return round(x / g.view.ui_size[0] * SIZE[0]), round(y / g.view.ui_size[1] * SIZE[1])


def _patch(img, at, r=3):
    x, y = at
    return img[y - r:y + r + 1, x - r:x + r + 1].reshape(-1, 3).mean(axis=0)


@pytest.mark.parametrize("mode", MODES)
def test_everything_is_seen_where_the_rules_have_it(engine, mode):
    body = [(15 - i, 9) for i in range(9)]
    g = _open(engine, mode, body, [(R.APPLE, (20, 12)), (R.GOLD, (6, 13)), (R.SLOW, (22, 14))], draw=True)
    if g.maze:
        g.obstacles = frozenset({(4, 4), (5, 4), (24, 6)})
        engine.step(1, 1 / 480)
    full = _picture(engine)
    items, walls = g.items, g.obstacles
    g.items, g.obstacles = [], frozenset()
    g.view.show_hud = False
    pose, g.view.sight.pose = g.view.sight.pose, lambda *_a: False
    engine.step(1, 1 / 480)
    empty = _picture(engine)
    g.view.sight.pose = pose
    changed = np.abs(full - empty).sum(axis=2) > 36
    for (col, row), high in [*((c, 0.12) for c in body[1:-2]), *((i.pos, 0.09) for i in items), *((c, 0.13) for c in walls)]:
        x, y = _pixel(g, col, row, high)
        assert changed[y - 3:y + 4, x - 3:x + 4].mean() > 0.5, (col, row)
    for col, row in ((2, 15), (13, 2), (25, 16)):
        x, y = _pixel(g, col, row)
        assert not changed[y - 3:y + 4, x - 3:x + 4].any(), (col, row)
    assert engine.engine.ctx.error == "GL_NO_ERROR"


@pytest.mark.parametrize("mode", MODES)
def test_no_leaf_hangs_before_the_floor(engine, mode):
    """A fruit is seen on every cell of the edge, whatever grows beside it."""
    g = _open(engine, mode, [(15 - i, 9) for i in range(5)])
    v = g.view
    g.obstacles, v.show_hud, v.sway = frozenset(), False, lambda: (0.0, 0.0)
    edge = [(c, r) for r in (0, ROWS - 1) for c in range(COLS)] + [(c, r) for c in (0, COLS - 1) for r in range(1, ROWS - 1)]

    def shot(cells):
        g.items = [R.Item(R.APPLE, c) for c in cells]
        v.sight.put.clear()
        v.sight.kinds = {id(i): "strawberry" for i in g.items}
        for i in g.items:
            i.age = 2.0
        v.sight.step, v.clock = (lambda *_a: None), 1.0
        v.__dict__.pop("shoot", None)
        engine.step(1, 1 / 480)
        return _picture(engine)

    empty = shot([])
    for odd in (0, 1):
        some = [c for c in edge if (c[0] + c[1]) % 2 == odd]
        seen = np.abs(shot(some) - empty).sum(axis=2) > 30
        for c in some:
            x, y = _pixel(g, *c, 0.09)
            assert seen[y - 4:y + 5, x - 4:x + 5].mean() > 0.6, c


def test_each_mode_opens_its_house(engine):
    assert [_open(engine, m).view.key for m in MODES] == ["palm", "lily", "night"]


def test_two_runs_with_the_same_dice_look_the_same(engine):
    pics = []
    for _ in range(2):
        g = _open(engine, "Classic", [(15 - i, 9) for i in range(9)], [(R.APPLE, (20, 12))])
        g.view.sight = view3d.Sight("palm", 1.0, 3)
        g.view.clock = 1.0
        engine.step(6, 1 / 60)
        del g.view.shoot
        engine.step(1, 1 / 60)
        pics.append(_picture(engine))
    assert np.abs(pics[0] - pics[1]).max() <= 2


def test_it_waits_for_the_house_and_nothing_begins_meanwhile(engine):
    g = _open(engine, "Classic", started=False)
    ready, g.view.kit.get_ready = g.view.kit.get_ready, lambda *_a: False
    g.view.loaded = False
    engine.step(20, 1 / 30)
    said = _picture(engine)
    assert said[:60, :60].max() < 30 and said[200:300, 300:660].max() > 180, "it says what it waits for"
    _key(pygame.K_RIGHT)
    engine.step(2, 1 / 30)
    _key(pygame.K_RIGHT, False)
    engine.step(1, 1 / 30)
    assert not g.started and g.run_time == 0
    g.view.kit.get_ready = ready
    engine.step(2, 1 / 30)
    assert g.view.loaded
    _key(pygame.K_RIGHT)
    engine.step(1, 1 / 30)
    assert g.started
    _key(pygame.K_RIGHT, False)
    del g.view.kit.get_ready


@pytest.mark.parametrize("key, way", [(k, d) for d, k in KEYS.items()] + [(pygame.K_w, (0, -1)), (pygame.K_a, (-1, 0))])
def test_the_first_key_says_where_to(engine, key, way):
    g = _open(engine, "Classic", started=False)
    _key(key)
    engine.step(1, 1 / 60)
    _key(key, False)
    assert g.started and g.dir == way
    engine.step(30, 1 / 60)
    assert (g.body[0][0] - COLS // 2, g.body[0][1] - ROWS // 2) == (way[0] * g.steps, way[1] * g.steps) and g.steps


def _at(g, col, row):
    """Where in the window (pixels) a place on the floor is."""
    return _pixel(g, col, row)


@pytest.mark.parametrize("how", ["mouse", "finger"])
def test_a_tap_beside_its_head_turns_it(engine, how):
    """Measured on the floor, not on the screen: rows further back are closer together."""
    for row in (3, 14):
        for side in (-1, 1):
            g = _open(engine, "Classic", [(20 - i, row) for i in range(5)], device="touch" if how == "finger" else "mouse")
            x, y = _at(g, 21.2, row + 0.7 * side)
            if how == "mouse":
                _button((x, y))
                engine.step(1, 1 / 240)
                _button((x, y), False)
            else:
                _finger(pygame.FINGERDOWN, x / SIZE[0], y / SIZE[1])
                engine.step(1, 1 / 240)
                _finger(pygame.FINGERUP, x / SIZE[0], y / SIZE[1])
            engine.step(1, 1 / 240)
            assert g.queue == [(0, side)], (row, side)


@pytest.mark.parametrize("how", ["mouse", "finger"])
@pytest.mark.parametrize("way", [(0, 1), (0, -1)])
def test_a_swipe_turns_it_wherever_it_begins(engine, how, way):
    g = _open(engine, "Classic", [(20 - i, 9) for i in range(5)], device="touch" if how == "finger" else "mouse")
    x, y = 200, 300
    far = round(g.view.swipe * SIZE[1] / 1080) + 3
    a, b = (x, y), (x + way[0] * far, y + way[1] * far)
    if how == "mouse":
        _button(a)
        engine.step(1, 1 / 240)
        _move(b)
        engine.step(1, 1 / 240)
        assert g.queue == [way], "as soon as it is far enough, not only when it ends"
        _button(b, False)
    else:
        _finger(pygame.FINGERDOWN, a[0] / SIZE[0], a[1] / SIZE[1])
        engine.step(1, 1 / 240)
        _finger(pygame.FINGERMOTION, b[0] / SIZE[0], b[1] / SIZE[1])
        engine.step(1, 1 / 240)
        assert g.queue == [way]
        _finger(pygame.FINGERUP, b[0] / SIZE[0], b[1] / SIZE[1])
    engine.step(1, 1 / 240)
    assert g.queue == [way], "and only once"


def test_a_finger_that_stays_down_turns_one_corner_after_another(engine):
    g = _open(engine, "Classic", [(20 - i, 9) for i in range(5)], device="touch")
    far = (g.view.swipe + 4) / 1080
    x, y = 0.3, 0.4
    _finger(pygame.FINGERDOWN, x, y)
    for dx, dy, want in ((0, 1, [(0, 1)]), (1, 0, [(0, 1), (1, 0)]), (1, 0, [(0, 1), (1, 0)])):
        x, y = x + dx * far * SIZE[1] / SIZE[0], y + dy * far
        _finger(pygame.FINGERMOTION, x, y)
        engine.step(1, 1 / 240)
        assert g.queue == want


def test_two_thumbs_do_not_get_in_each_others_way(engine):
    g = _open(engine, "Classic", [(20 - i, 9) for i in range(5)], device="touch")
    (x, y), (x2, y2) = _at(g, 21, 11), _at(g, 26, 11)
    _finger(pygame.FINGERDOWN, x / SIZE[0], y / SIZE[1], 1)
    engine.step(1, 1 / 240)
    _finger(pygame.FINGERDOWN, x2 / SIZE[0], y2 / SIZE[1], 2)
    _finger(pygame.FINGERUP, x / SIZE[0], y / SIZE[1], 1)
    engine.step(1, 1 / 240)
    assert g.queue == [(0, 1)]
    _finger(pygame.FINGERUP, x2 / SIZE[0], y2 / SIZE[1], 2)
    engine.step(1, 1 / 240)
    assert g.queue == [(0, 1), (1, 0)]


@pytest.mark.parametrize("way", list(KEYS))
def test_a_tap_or_a_swipe_starts_it_that_way(engine, way):
    for swipe in (False, True):
        g = _open(engine, "Classic", started=False, device="touch")
        x, y = _at(g, COLS // 2 + 6 * way[0], ROWS // 2 + 5 * way[1])
        x, y = x / SIZE[0], y / SIZE[1]
        _finger(pygame.FINGERDOWN, *((0.5, 0.5) if swipe else (x, y)))
        # (SDL makes a mouse out of the first finger)
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(round(x * SIZE[0]), round(y * SIZE[1])), button=1, touch=True))
        engine.step(1, 1 / 240)
        assert not g.started, "not before it is known where to"
        if swipe:
            _finger(pygame.FINGERMOTION, 0.5 + way[0] * 0.06, 0.5 + way[1] * 0.08)
        else:
            _finger(pygame.FINGERUP, x, y)
        engine.step(1, 1 / 240)
        assert g.started and g.dir == way
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(9, 9), button=1, touch=True))
        engine.step(1, 1 / 240)
        assert g.queue == []


def test_a_finger_from_before_the_pause_means_nothing(engine):
    g = _open(engine, "Classic", [(20 - i, 9) for i in range(5)], device="touch")
    _finger(pygame.FINGERDOWN, 0.3, 0.5)
    engine.step(1, 1 / 240)
    engine.auto_pause()
    engine.step(20, 1 / 30)
    assert engine.top is not g
    engine.pop()
    _finger(pygame.FINGERUP, 0.3, 0.9)
    engine.step(2, 1 / 240)
    assert g.queue == [] and g.dir == (1, 0)


def test_a_run_ends_and_the_next_one_begins(engine):
    g = _open(engine, "Classic", [(COLS - 1 - i, 9) for i in range(6)])
    g.eaten, g.score = 4, 99977
    engine.step(20, 1 / 60)
    assert g.dying and g.over and g.view.sight.bump == "wall"
    assert engine.storage.best("serpent", "Classic") == 99977
    for _ in range(400):
        engine.step(1, 1 / 20)
        if engine.top is not g:
            break
    assert engine.top is not g and g.death_t > R.SHOWN, "the panel tells it first, and then the results come by themselves"
    g.restart()
    engine.step(20, 1 / 30)
    new = engine.current_game
    assert new is not g and new.view.kit is g.view.kit and new.view.loaded and not new.dying and new.score == 0


def test_nothing_is_written_over_the_floor_for_long(engine):
    """Labels are over the floor; what is said on it is gone within a second, or counts down around what it is about."""
    for size in ((1920.0, 1080.0), (1440.0, 1080.0), (2560.0, 1080.0), (810.0, 1080.0)):
        g = _open(engine, "Classic", [(15 - i, 9) for i in range(9)])
        g.view.ui_size = size
        g.view.cam = art3d.camera(g.view.aspect)
        k = g.view.hud.scale
        top = g.view.screen(COLS / 2, -0.5)[1]
        assert 76 * k + 38 * k + 8 <= top, (size, top)
        for x0, x1, down in g.view.hud.notices():
            low = g.view.screen(COLS / 2, ROWS - 0.5)[1]
            assert x1 - x0 > 290 and (down + 86 < top or low < down and down + 86 <= size[1]), (size, down, top, low)


def test_what_a_bite_was_worth_is_told(engine):
    g = _open(engine, "Classic", [(12 - i, 9) for i in range(6)], [(R.APPLE, (13, 9))])
    g.streak, g.streak_t = 2, 4.0
    engine.step(16, 1 / 60)
    assert g.eaten == 1
    (text, pos, *_rest), = g.view.hud.words
    assert text == f"+{g.score}  x3" and pos == (13, 9)
    engine.step(int(hud3d.RISE * 60) + 4, 1 / 60)
    assert not g.view.hud.words


def test_trophies_stand_side_by_side(engine):
    g = _open(engine, "Classic")
    assert g.toast_row == g.view.hud.notices()
    from arcadium.shell import intro

    texts = []

    class Quiet:
        def text(self, txt, x, y, *_a, **_k):
            texts.append((txt, x, y))

        def measure(self, txt, size, *_a, **_k):
            return len(txt) * size * 0.4

        def __getattr__(self, _name):
            return lambda *_a, **_k: None

    class Gfx:
        ui_size, icons, begin_ui = (1920.0, 1080.0), Quiet(), lambda self, font=None: Quiet()

    class Toasts:
        items = [(f"A trophy with a long name {i}", (255, 255, 255), "", 1.0, 2.0, 1.0, "Trophy unlocked") for i in range(3)]

    intro.draw_toasts(Gfx(), Toasts, row=((340.0, 840.0, 20.0), (1080.0, 1580.0, 20.0)))
    at = [(x, y) for txt, x, y in texts if txt.startswith("A trophy")]
    assert at[0][1] == at[1][1] and at[0][0] < 840 < 1080 < at[1][0] and at[2][1] > at[0][1] and at[2][0] == at[0][0]


def test_a_very_long_one_is_still_quick(engine):
    """Two hundred cells take no more than a small part of a frame to lay down."""
    import time

    row = [(x if y % 2 == 0 else COLS - 1 - x, y) for y in range(ROWS) for x in range(COLS)]
    g = _open(engine, "Classic", row[199::-1], direction=(-1, 0))
    v = g.view
    serpent = v.kit.place("palm").serpent
    best = min(_time(time, lambda: v.sight.pose(g, serpent)) for _ in range(12))
    assert best < 0.02, best
    assert engine.engine.ctx.error == "GL_NO_ERROR"


def _time(time, what):
    t0 = time.perf_counter()
    what()
    return time.perf_counter() - t0


def test_calm_means_calm(engine):
    g = _open(engine, "Classic", [(15 - i, 9) for i in range(9)], [(R.GOLD, (20, 12))], calm=True)
    v = g.view
    for _ in range(20):
        engine.step(1, 1 / 60)
        assert v.sway() == (0.0, 0.0) == v.jolt() and v.clock == 0.0
    g.items.append(R.Item(R.APPLE, (g.body[0][0] + 1, 9)))
    was = g.eaten
    for _ in range(40):
        engine.step(1, 1 / 60)
    assert g.eaten > was and not len(v.sight.fx.juice.alive) and not v.sight.fx.rings and v.sight.eaten
    for _ in range(300):
        engine.step(1, 1 / 60)
        if g.dying:
            break
    engine.step(40, 1 / 60)
    assert g.dying and not len(v.sight.fx.leaves.alive) and not len(v.sight.fx.dust.alive)
    engine.settings["reduced_motion"] = False


def test_the_picture_is_let_go_with_the_game(engine):
    g = _open(engine, "Classic")
    kit = g.view.kit
    g.view.sight.fx.splash(0, 0, 0, ((255, 0, 0),))
    engine.back_to_hub()
    engine.step(2, 1 / 30)
    assert not len(g.view.sight.fx.juice.alive) and engine.engine._shared["serpent.kit"] is kit
    assert len(kit.houses) <= view3d.KEPT


def test_the_classic_window_still_draws(app):
    app.launch(INFO, "Maze", replace=app.current_game is not None)
    g = app.current_game
    assert g.view is None and g.toast_row is None and not getattr(g, "native", False)
    app.step(4, 1 / 30)
    surf = pygame.Surface((WIDTH, HEIGHT))
    g.draw(surf)
    assert np.ptp(pygame.surfarray.array3d(surf)) > 100
    app.back_to_hub()


def test_the_height_of_a_pot_lets_the_row_behind_be_seen():
    assert houses3d.POT < art3d.CELL


# ---------------------------------------------------------------- the tool that takes the pictures
def test_somebody_who_knows_the_game_gets_far(tools, app):
    app.launch(INFO, "Classic", replace=app.current_game is not None)
    g = app.current_game
    g.dice, g.fallen = 7, 0
    g.items.clear()
    g._spawn_apple()
    g._begin((1, 0))
    for _ in range(9000):
        d = tools.find(g) if not g.queue else None
        if d and d != g.dir:
            g._queue_dir(d)
        g.update(g.interval() * 0.5)
        if g.dying or g.eaten > 40:
            break
    assert g.eaten > 40
    app.back_to_hub()


def test_every_moment_can_be_staged(tools, engine):
    assert len(tools.NAMES) == 16 and all(callable(getattr(tools.Stager, n)) for n in tools.NAMES)
    stage = tools.Stager(engine, INFO, True)
    stage.begin("Maze", eaten=7, seed=3)
    g = stage.g
    assert g.eaten == 7 and not g.dying and len(g.body) + g.grow >= 10 and g.view.loaded
    stage.drop("gold", 5)
    assert g.items[-1].kind == R.GOLD and g.items[-1].pos not in g._occupied() - {g.items[-1].pos}
    assert stage.until(lambda: g.dying or g.eaten > 7) and "shoot" not in g.view.__dict__
    engine.back_to_hub()
