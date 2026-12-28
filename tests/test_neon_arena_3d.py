"""Neon Arena in the engine window: the same game as in the classic one, played with any device, in four quarters of the yard that
are ready before they are needed, and a field that can be read with as many enemies on it as there can be."""

import datetime
import math
import random
from types import SimpleNamespace

import numpy as np
import pygame
import pytest

from arcadium.engine.canvas import Canvas
from arcadium.games.base import by_id
from arcadium.games.neon_arena import art3d, effects3d, hud3d, view3d
from arcadium.games.neon_arena import game as ng
from arcadium.games.neon_arena import surfaces3d as sf
from arcadium.games.neon_arena.waves import WAVES

from .conftest import close_engine

SIZE = (960, 540)
INFO = by_id("neon_arena")


# ---------------------------------------------------------------- somebody to play it
class Pilot:
    """Keeps away from what is near, shoots at what is nearest and bombs when it gets tight or every ten seconds, going by the
    game's state alone."""

    def __init__(self, g, brave=150.0):
        self.g, self.brave, self.steps = g, brave, 0

    def __call__(self):
        g = self.g
        mx, my = (640 - g.px) / 400, (390 - g.py) / 400
        near = sorted((math.hypot(e.x - g.px, e.y - g.py), i, e) for i, e in enumerate(g.enemies) if not e.dead)
        for d, _i, e in near[:8]:
            if d < self.brave:
                push = (self.brave - d) / 40
                mx, my = mx - (e.x - g.px) / (d + 1) * push, my - (e.y - g.py) / (d + 1) * push
        size = max(1.0, math.hypot(mx, my))
        aim = (near[0][2].x - g.px, near[0][2].y - g.py) if near else None
        self.steps += 1
        tight = sum(d < 90 for d, *_ in near) >= 3 or self.steps % 600 == 0
        return mx / size, my / size, aim, aim is not None, tight


def _own_chance(monkeypatch, seed=11):
    """Both windows' extras draw from the common chance: give the game its own."""
    own = random.Random(seed)
    monkeypatch.setattr(ng, "random", SimpleNamespace(Random=random.Random, choice=own.choice, uniform=own.uniform, random=own.random))


# ---------------------------------------------------------------- the classic window
@pytest.mark.parametrize("mode", ["Survival", "Waves"])
def test_the_classic_window_still_draws_itself(app, monkeypatch, mode):
    app.storage.game("neon_arena")["seen_help"] = True
    app.launch(INFO, mode)
    g = app.current_game
    assert g.view is None and not getattr(g, "native", False)
    monkeypatch.setattr(g, "_read_input", Pilot(g))
    g.started = True
    app.step(900)
    assert g.kills > 3 and g.particles.limit > 0
    g._add_score(ng.gift_at(3), 640, 390)
    assert {"Extra ship, next at 225,000", "Bonus bomb"} <= {f[2] for f in g.floaters.items}, "it shows its own notes"
    g.draw(pygame.Surface((ng.WIDTH, ng.HEIGHT)))


# ---------------------------------------------------------------- the engine window (GPU)
@pytest.fixture(scope="module")
def engine():
    """The real thing with small paintings: what is tested here is what happens in front of them."""
    from arcadium.app import App
    from arcadium.core.storage import Storage

    mp = pytest.MonkeyPatch()
    small = {"asphalt": sf.asphalt(192), "puddles": sf.puddles((320, 220)), "sheet": sf.sheet((255, 255, 255), size=96)}
    for name, made in small.items():
        mp.setattr(sf, name, lambda *_a, made=made, **_k: made)
    face = sf.face
    mp.setattr(sf, "face", lambda *a, **k: tuple(p[::4, ::4] for p in face(*a, **k)))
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
    a.storage.game("neon_arena")["seen_help"] = True
    yield a
    close_engine(a)
    mp.undo()


def _open(app, mode="Survival", level=1.0, started=True, foes=(), draw=False, calm=False, device="keyboard"):
    """A game that has got to that level or wave. Unless ``draw``, everything but the 3D rendering itself takes place, and what
    is done to a finished picture."""
    app.settings["reduced_motion"] = calm
    if app.current_game is not None:
        app.back_to_hub()
    app.input.release_all()
    app.launch(INFO, mode)
    g = app.current_game
    r = g.view.r
    frame = app.engine.frame(4)
    for of, what in ((r, "render"), (frame, "begin"), (frame, "end")):
        of.__dict__.pop(what, None)
        if not draw:
            setattr(of, what, lambda *_a, **_k: None)
    app.step(1)
    g.input.last_device = device
    g.started, g.invuln = started, 0.0
    if g.waves_mode:
        g._start_wave(int(level))
    else:
        g.play_t = (level - 1) * 45.0
    if foes:
        g.queue, g.dir_t = [], 99.0
        g.enemies = [_enemy(g, *f) for f in foes]
    v = g.view
    v.here, n = v.where()
    v.lit, v.move, v.hud.news = [1.0 if i < n else 0.0 for i in range(5)], None, None
    if draw:
        v.shoot = lambda *_a: None
        app.step(16, 1 / 30)                                 # until the window has faded in
        del v.shoot
    app.step(1)
    app.toasts.items.clear()
    return g


def _enemy(g, kind, x, y):
    e = ng.Enemy(kind, x, y)
    g._init_enemy(e)
    e.born, e.ang = 1.0, 0.0
    return e


def _until(app, done, most=4000, dt=1 / 60):
    for _ in range(most):
        if done():
            return
        app.step(1, dt)
    raise AssertionError("it never happened")


class _Spy:
    """What the HUD writes, and where."""

    def __init__(self, monkeypatch):
        self.said = said = []
        text = Canvas.text

        def write(canvas, words, x, y, size, color=(255, 255, 255), **kw):
            w = canvas.measure(str(words), size, kw.get("weight", "regular"), kw.get("tracking", 0.0))
            left = x - w * {"left": 0.0, "center": 0.5, "right": 1.0}[kw.get("align", "left")]
            top = y - size * (0.5 if kw.get("anchor") == "middle" else 0.75)
            said.append((str(words), (left, top, w, size * 0.9), color))
            return text(canvas, words, x, y, size, color, **kw)

        monkeypatch.setattr(Canvas, "text", write)

    def words(self):
        return [w for w, _box, _c in self.said]


def _finger(kind, fid, pos, ui):
    pygame.event.post(pygame.event.Event(kind, finger_id=fid, touch_id=1, x=pos[0] / ui[0], y=pos[1] / ui[1], dx=0.0, dy=0.0, pressure=1.0))


# ---------------------------------------------------------------- the same game
def _state(g):
    return (g.score, g.lives, g.bombs, g.kills, g.geom_count, g.wave, g.wave_state, round(g.px, 9), round(g.py, 9), len(g.bullets), len(g.geoms),
            [(e.kind, round(e.x, 9), round(e.y, 9), e.hp) for e in g.enemies], [(s[2], s[0], s[1]) for s in g.spawns])


@pytest.mark.parametrize(("mode", "level", "seconds"), [("Survival", 5.6, 40), ("Waves", 5, 40)])
def test_both_windows_play_the_same_game(app, engine, monkeypatch, mode, level, seconds):
    """The same hand gets the same field, step by step, to the last decimal, across a change of quarter."""
    runs = []
    app.storage.game("neon_arena")["seen_help"] = True
    for a in (app, engine):
        _own_chance(monkeypatch)
        a.launch(INFO, mode)
        g = a.current_game
        g.lives, g.started = 6, True
        if g.waves_mode:
            g._start_wave(level)
        else:
            g.play_t = (level - 1) * 45.0
        monkeypatch.setattr(g, "_read_input", Pilot(g))
        if a is engine:
            g.view.shoot = lambda *_a: None
        else:
            monkeypatch.setattr(g, "draw", lambda _s: None)
        seen = []
        for _ in range(seconds * 6):
            a.step(10)
            if a.top is not g:
                break
            seen.append(_state(g))
        runs.append(seen)
    assert runs[0] == runs[1]
    assert runs[0][-1][3] > 25 and len(runs[0]) > seconds * 3                    # it was a real game,
    assert any(b[2] < a[2] and b[1] == a[1] for a, b in zip(runs[0], runs[0][1:], strict=False))          # with a smart bomb in it
    assert engine.current_game.view.here == "diner" and max(len(s[11]) for s in runs[0]) > 5


@pytest.mark.parametrize("mode", ["Survival", "Waves"])
def test_the_daily_challenge_is_the_same_for_everybody(app, engine, monkeypatch, mode):
    """The same day sends the same things to the same places in either window, however well or badly anybody plays."""
    from arcadium.core.progress import DailyChallenge

    day = DailyChallenge(datetime.date(2026, 1, 1), "neon_arena", mode, 77)
    app.storage.game("neon_arena")["seen_help"] = True
    came, send = [], ng.NeonArena._send
    monkeypatch.setattr(ng.NeonArena, "_send", lambda g, *a: (send(g, *a), came[-1].append([tuple(q[1:]) for q in g.queue[-a[2]:]]))[0])
    for a, brave in ((app, 150.0), (engine, 150.0), (engine, 60.0), (engine, 260.0)):
        came.append([])
        a.launch(INFO, mode, daily=day)
        g = a.current_game
        monkeypatch.setattr(g, "_read_input", Pilot(g, brave))
        if g.view is not None:
            g.view.shoot, g.view.show_hud = lambda *_a: None, False
        else:
            monkeypatch.setattr(g, "draw", lambda _s: None)
        g.lives, g.started = 6, True
        a.step(30 * 30, 1 / 30)
        assert g.kills > 5
    n = min(map(len, came))
    assert n >= (6 if mode == "Survival" else 4) and came[0][:n] == came[1][:n] == came[2][:n] == came[3][:n]
    assert len({q for group in came[0] for q in group}) == sum(map(len, came[0]))              # and no two come alike


def test_a_place_too_close_to_the_ship_changes_nothing_that_comes_after(app):
    """Where a thing comes is settled when its group is sent; only if the ship is in the way is there another place for it."""
    app.launch(INFO, "Survival")
    g = app.current_game
    before = g.dice.getstate()
    for pattern in ("edge", "corners", "ring", "rand"):
        for seed in (0.1, 0.7):
            g.alive = False
            x, y = g._pattern_pos(pattern, 1, 4, seed)
            assert g._pattern_pos(pattern, 1, 4, seed) == (x, y)
            g.alive, g.px, g.py = True, *((1100, 600) if x < 640 else (100, 150))
            assert g._pattern_pos(pattern, 1, 4, seed) == (x, y)
            g.px, g.py = x, y
            if pattern in ("edge", "rand"):
                assert math.dist(g._pattern_pos(pattern, 1, 4, seed), (x, y)) > 240
    assert g.dice.getstate() == before


def test_the_view_never_touches_the_games_chance(engine):
    g = _open(engine, level=6, foes=[("c", 300, 300), ("h", 800, 300), ("n", 900, 500), ("s", 400, 500)])
    v = g.view
    random.seed(9)
    np.random.seed(9)
    want = random.random(), np.random.random()
    random.seed(9)
    np.random.seed(9)
    g.losses.append(ng.Loss(1.0, "c", 4, 2, 1))
    for kind in ("lost", "back", "bomb", "go", "wave", "mult", "best"):
        v.event(kind)
    v.event("kill", enemy=g.enemies[1], key="h")
    v.event("points", points=500, x=300, y=300, colour=(255, 0, 0))
    for _ in range(4):
        v.draw(engine.engine.gfx)
    assert (random.random(), np.random.random()) == want


# ---------------------------------------------------------------- hands
def test_the_mouse_aims_at_what_is_under_the_pointer(engine):
    """Wherever the pointer lies on the net, that is where the shots go: the camera is part of the way there."""
    g = _open(engine, device="mouse")
    g.view.show_hud = False
    w, h = SIZE
    for x, y in ((200, 160), (1150, 640), (640, 110), (90, 600), (980, 330)):
        u, v = g.view.screen(x, y)
        ux, uy = g.view.ui_size
        g.px, g.py, g.pvx, g.pvy, g.bullets = 700.0, 420.0, 0.0, 0.0, []
        g.queue, g.spawns, g.enemies = [], [], []
        pos = (round(u / ux * w), round(v / uy * h))
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(9, 9), buttons=(0, 0, 0), touch=False))
        engine.step(30)
        want = math.atan2(y - g.py, x - g.px)
        assert abs((g.aim - want + math.pi) % math.tau - math.pi) < 0.02, (x, y)
        assert not g.bullets                                                    # it only fires while the button is down
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=False))
        engine.step(4)
        assert g.bullets
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=False))
        engine.step(2)


def test_pointing_alone_starts_nothing_and_a_mouse_is_no_finger(engine):
    g = _open(engine, started=False, device="mouse")
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=(300, 200), rel=(9, 9), buttons=(0, 0, 0), touch=False))
    engine.step(20)
    assert not g.started and g.view.hud.touch_a < 0.01
    bx, by, _r = hud3d.bomb_button(g.view.ui_size)                              # where a finger would find the bomb
    pos = (round(bx / g.view.ui_size[0] * SIZE[0]), round(by / g.view.ui_size[1] * SIZE[1]))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=False))
    engine.step(3)
    assert g.started and g.firing and g.bombs == ng.START_BOMBS and g.sticks == {"L": None, "R": None}
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=False))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=3, touch=False))
    engine.step(3)
    assert g.bombs == ng.START_BOMBS - 1                                        # the right button is the bomb
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=3, touch=False))
    engine.step(1)


def test_keys_move_and_fire_without_a_mouse(engine):
    g = _open(engine, started=False)
    for key in (pygame.K_d, pygame.K_UP):
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0))
    engine.step(20)
    assert g.started and g.px > 660 and g.bullets and all(b[3] < -900 for b in g.bullets) and g.bombs == ng.START_BOMBS
    for key in (pygame.K_d, pygame.K_UP):
        pygame.event.post(pygame.event.Event(pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))
    engine.step(1)


def test_a_gamepad_moves_with_one_stick_and_fires_with_the_other(engine):
    g = _open(engine, started=False, device="gamepad")
    for axis, value in ((0, -32000), (3, 32000)):
        pygame.event.post(pygame.event.Event(pygame.CONTROLLERAXISMOTION, instance_id=0, axis=axis, value=value))
    engine.step(20)
    assert g.started and g.px < 620 and g.bullets[-1][3] > 900                    # (the ship takes a moment to turn)
    pygame.event.post(pygame.event.Event(pygame.CONTROLLERBUTTONDOWN, instance_id=0, button=pygame.CONTROLLER_BUTTON_A))
    engine.step(1)
    pygame.event.post(pygame.event.Event(pygame.CONTROLLERBUTTONUP, instance_id=0, button=pygame.CONTROLLER_BUTTON_A))
    engine.step(1)
    assert g.bombs == ng.START_BOMBS - 1
    engine.input.release_all()


def test_two_thumbs_and_a_bomb_on_a_touch_screen(engine):
    """A stick comes down wherever a thumb does, in the window's own coordinates, and a third finger finds the bomb."""
    g = _open(engine, started=False, device="touch")
    ui = g.view.ui_size
    left, right = (ui[0] * 0.2, ui[1] * 0.7), (ui[0] * 0.8, ui[1] * 0.8)
    _finger(pygame.FINGERDOWN, 1, left, ui)
    _finger(pygame.FINGERDOWN, 2, right, ui)
    engine.step(2)
    assert g.started and [pytest.approx(g.sticks[s][1]) for s in "LR"] == [left, right]
    _finger(pygame.FINGERMOTION, 1, (left[0] + 105, left[1]), ui)               # a full push is a stick's own reach
    _finger(pygame.FINGERMOTION, 2, (right[0], right[1] - 60), ui)
    engine.step(20)
    assert g.pvx > 0.9 * ng.MOVE_SPEED and abs(g.pvy) < 60 and all(b[3] < -900 for b in g.bullets) and g.bullets
    _finger(pygame.FINGERMOTION, 1, (left[0] + 52.5, left[1]), ui)
    engine.step(20)
    assert g.pvx == pytest.approx(ng.MOVE_SPEED / 2, abs=40)                     # and half of one half the speed
    bx, by, r = hud3d.bomb_button(ui)
    _finger(pygame.FINGERDOWN, 3, (bx + r * 0.5, by), ui)
    engine.step(2)
    assert g.bombs == ng.START_BOMBS - 1 and [st[0] for st in g.sticks.values()] == [1, 2]
    for fid, at in ((1, left), (2, right), (3, (bx, by))):
        _finger(pygame.FINGERUP, fid, at, ui)
    engine.step(2)
    assert g.sticks == {"L": None, "R": None} and not g.fingers


# ---------------------------------------------------------------- the way through the yard
def test_all_twenty_waves_light_the_signs_letter_by_letter(engine):
    """Every wave can be finished, lights the next letter, and every fifth one moves on; the last one ends the game with all lit."""
    g = _open(engine, "Waves")
    v = g.view
    v.shoot, v.show_hud = lambda *_a: None, False
    told, seen = [], {}
    event = v.event
    v.event = lambda kind, **kw: (told.append((kind, kw)), event(kind, **kw))
    for n in range(1, len(WAVES) + 1):
        assert g.wave == n
        key, had = art3d.quarter(n)
        while g.wave_state == "active" and not g.over:
            for e in g.enemies:
                g._kill_enemy(e)
            g.invuln = 1.0
            engine.step(1, 1 / 20)
        engine.step(35)
        assert v.here == key and all(b > 0.8 for b in v.lit[:had + 1]) and all(b < 0.05 for b in v.lit[had + 1:]), n
        seen.setdefault(key, []).append(n)
        if n < len(WAVES):
            _until(engine, lambda: g.wave_state == "active")
            if art3d.quarter(n + 1)[0] != key:
                engine.step(90)
                assert v.here == art3d.quarter(n + 1)[0] and v.move is None and max(v.lit) < 0.05
    assert list(seen) == list(art3d.QUARTERS) and g.over and g.lives > 0
    assert [kw["wave"] for kind, kw in told if kind == "clear"] == list(range(1, 21))
    _until(engine, lambda: engine.top is not g, round(60 * (ng.LOOK_FOR + 1)))
    assert v.where() == ("lucky", 5) and min(v.lit) > 0.95


def test_survival_moves_on_every_five_levels(engine):
    g = _open(engine, level=5.98, foes=[("c", 200, 200)])
    v = g.view
    v.shoot = lambda *_a: None
    power, here = [], []
    travel = v.travel
    v.travel = lambda dt: (power.append(travel(dt)), here.append(v.here))[0] or power[-1]
    g.invuln = 9.0
    engine.step(300)
    assert here[0] == "motel" and here[-1] == "diner"
    assert min(power) < 0.03 and power[0] == power[-1] == 1.0
    change = here.index("diner")
    assert power[change] < 0.05                                                  # it is dark when one yard takes the other's place
    assert max(abs(a - b) for a, b in zip(power, power[1:], strict=False)) < 0.16    # and never goes out or on in a blink
    assert sum(p < 0.5 for p in power) < 45


def test_a_yard_that_is_late_never_holds_the_game_up(engine, monkeypatch):
    g = _open(engine, level=5.99, foes=[("w", 200, 200)])
    v = g.view
    v.shoot = lambda *_a: None
    warm = v.kit.warm
    monkeypatch.setattr(v.kit, "warm", lambda key, *a: key == "motel" or False)
    g.invuln = 30.0
    before = g.enemies[0].x
    engine.step(240)
    assert g.level > 6 and v.here == "motel" and v.move is None and g.enemies[0].x != before and min(v.lit) > 0.9
    monkeypatch.setattr(v.kit, "warm", warm)
    engine.step(180)
    assert v.here == "diner" and v.move is None


def test_the_game_waits_until_there_is_a_yard(engine, monkeypatch):
    g = _open(engine, started=False)
    v = g.view
    monkeypatch.setattr(v.kit, "get_ready", lambda *_a: False)
    v.loaded = False
    spy = _Spy(monkeypatch)
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_w, mod=0, unicode="", scancode=0))
    engine.step(60)
    assert not g.started and g.py == ng.ARENA.centery and g.play_time == 0.0
    assert "Switching on the yard" in spy.words() and "".join(spy.words()).startswith("MOTEL")
    monkeypatch.setattr(v.kit, "get_ready", lambda *_a: True)
    engine.step(20)
    assert v.loaded and g.started and g.py < ng.ARENA.centery                    # and the key that is held counts from then on
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_w, mod=0, unicode="", scancode=0))
    engine.step(1)


def test_quarters_are_made_once_and_in_the_order_they_come(monkeypatch):
    """The first game waits for its own quarter only; the rest go to the GPU in small pieces, and a later game finds them there."""
    pieces = {k: [SimpleNamespace(uploaded=False) for _ in range(6)] for k in ("cast", "bits", "stock", "folk", *art3d.QUARTERS)}
    order, done = [], {"cast", "stock", "folk", ("yard", "motel")}
    clock = iter(np.arange(0.0, 99.0, 0.001))
    monkeypatch.setattr(view3d.time, "perf_counter", lambda: float(next(clock)))
    kit = view3d.Kit.__new__(view3d.Kit)
    for name, things in pieces.items():
        for t in things:
            t.upload = lambda t=t, name=name: (setattr(t, "uploaded", True), order.append(name))
    kit.ahead = SimpleNamespace(threaded=True, ready=lambda n: n in done, get=lambda n, _m=None: SimpleNamespace(made=pieces[n[1] if isinstance(n, tuple) else n]))
    kit._bits, kit._envs, kit._sent = SimpleNamespace(made=pieces["bits"]), {}, set()
    lit = []
    monkeypatch.setattr(view3d.Kit, "env", lambda self, key, power=1.0: (lit.append(key), self._envs.setdefault(key, 1))[1])
    frames = 0
    while not kit.get_ready("motel", 0.0035):
        frames += 1
        assert len(order) <= 4 * frames and frames < 40                          # never more than its share of a frame
    assert set(order) == {"cast", "bits", "stock", "folk", "motel"} and lit == list(art3d.QUARTERS)
    kit.go_on()
    assert "diner" not in order and not kit.warm("lucky")                        # not made yet: nobody waits for it
    done |= {("yard", k) for k in art3d.QUARTERS}
    for _ in range(40):
        kit.go_on()
    assert order[-18:] == ["diner"] * 6 + ["lanes"] * 6 + ["lucky"] * 6 and len(order) == 48
    assert kit.get_ready("lucky", 0.0) and kit.get_ready("motel", 0.0)


def test_the_next_game_finds_the_yard_and_nothing_of_the_last_one(engine):
    g = _open(engine, level=8, foes=[("h", 500, 300), ("c", 540, 320)])
    first = g.view
    g._kill_enemy(g.enemies[0])
    engine.step(3)
    assert first.fx.rings and first.fx.sparks.alive.size
    yard = first.kit.yard("diner")
    engine.back_to_hub()
    assert not first.fx.rings and not first.fx.sparks.alive.size and not first.fx.flashes
    g = _open(engine, level=8)
    assert g.view is not first and g.view.kit is first.kit and g.view.loaded and g.view.kit.yard("diner") is yard
    assert not np.any(g.view.net.heat) or np.abs(g.view.net.points - g.view.net.home).max() < 0.2       # the net has come to rest


# ---------------------------------------------------------------- effects
def _busy(fx):
    return sum(len(p.alive) for p in (fx.sparks, fx.glass, fx.gas)) + len(fx.rings) + len(fx.flashes)


def test_every_moment_leaves_something_in_the_air_for_a_while():
    e = {k: SimpleNamespace(kind=k, x=500.0, y=300.0, r=14.0) for k in "cwsnh"}
    moments = {
        **{f"kill {k}": lambda f, k=k: f.kill(e["s" if k == "m" else k], k) for k in effects3d.BURST},
        "link": lambda f: f.link(300, 300), "hit": lambda f: f.hit(300, 300, (90, 160, 255), 1.0), "clink": lambda f: f.clink(300, 300, 1.0),
        "wall": lambda f: f.wall(40, 300, 3.0), "born": lambda f: f.born(e["w"]), "swallow": lambda f: f.swallow(e["h"], e["c"]),
        "gem": lambda f: f.gem(300, 300), "lost": lambda f: f.lost(300, 300), "back": lambda f: f.back(300, 300), "bomb": lambda f: f.bomb(300, 300)}
    assert set(effects3d.BURST) == set(ng.SCORE_BASE)
    for name, happen in moments.items():
        for density in (1.0, 0.3):
            fx = effects3d.Effects(3, density)
            happen(fx)
            assert _busy(fx) > 0, name
            for _ in range(60 * 3):
                fx.update(1 / 60)
            assert _busy(fx) == len(fx.glass.alive), name                        # what is broken lies there a little longer
            for _ in range(60 * 3):
                fx.update(1 / 60)
            assert _busy(fx) == 0, name
    none = effects3d.Effects(3, 0.0)                                             # the player's setting: no particles, but what tells you something stays
    none.kill(e["h"], "h")
    assert not none.sparks.alive.size and none.rings and none.flashes


def test_moments_of_the_game_reach_the_scene(engine):
    g = _open(engine, level=9, foes=[("h", 500, 300), ("c", 560, 320), ("n", 900, 500), ("s", 300, 560)])
    g.view.shoot = lambda *_a: None
    told, event = [], g.view.event
    g.view.event = lambda kind, **kw: (told.append(kind), event(kind, **kw))
    g.invuln = 60.0
    e = {x.kind: x for x in g.enemies}
    g._damage(e["s"], [300, 560, 900, 0, 1])
    g._absorb(e["h"], e["c"])
    g.bullets.append([1230, 300, 1000, 0, 1.0])
    engine.step(3)
    g._kill_enemy(e["n"])
    g._bomb()
    g.gifts, g.score = 2, ng.gift_at(3) - 10
    engine.step(80)
    g.px, g.py = g.geoms[0][0], g.geoms[0][1]
    g.geom_count = 9
    engine.step(3)
    g._kill_player()
    _until(engine, lambda: g.alive, 300)
    assert {"hit", "swallow", "wall", "kill", "link", "points", "bonus", "bomb", "gem", "mult", "lost", "back"} <= set(told)


# ---------------------------------------------------------------- what the interface says
def test_the_hud_tells_everybody_their_own_controls(engine, monkeypatch):
    spy = _Spy(monkeypatch)
    for device, how, keys in (("keyboard", "Press a key or click", {"W A S D", "Mouse", "Space"}), ("mouse", "Press a key or click", {"W A S D", "Mouse"}),
                              ("gamepad", "Move a stick", {"Left stick", "Right stick", "A"}), ("touch", "Touch a stick", {"Move", "Aim"})):
        g = _open(engine, started=False, device=device)
        engine.step(30)
        g.input.last_device = device
        spy.said.clear()
        engine.step(1)
        assert any(w.startswith(how) for w in spy.words()) and keys <= set(spy.words()), device
        assert (g.view.hud.touch_a > 0.9) == (device == "touch")


def test_the_hud_says_how_it_is_going(engine, monkeypatch):
    spy = _Spy(monkeypatch)
    g = _open(engine, level=7.5, foes=[("c", 200, 200), ("s", 700, 600)])
    g.score = g.view.hud.shown = 98760
    g.geom_count = 57
    spy.said.clear()
    engine.step(1)
    assert {"98,760", "×6", "LEVEL", "7", "THE DINER", "4:52"} <= set(spy.words())
    g = _open(engine, "Waves", 13, foes=[("c", 200, 200), ("s", 700, 600)])
    spy.said.clear()
    engine.step(1)
    assert {"WAVE", "13", "OF 20", "THE LANES", "2 left"} <= set(spy.words())
    for e in g.enemies:
        e.mini = True
        g._kill_enemy(e)
    g.enemies = []
    engine.step(20)
    spy.said.clear()
    engine.step(1)
    assert {"Wave 13 clear", "+3,250", "Clear"} <= set(spy.words())
    _until(engine, lambda: g.wave == 14)
    engine.step(20)
    spy.said.clear()
    engine.step(1)
    assert "Wave 14" in spy.words() and spy.words().count("THE LANES") == 1      # with the news the quarter is only told where it begins


def test_points_that_belong_together_are_one_number_and_none_cover_another(engine, monkeypatch):
    g = _open(engine, level=14, foes=[("n", 600, 300), ("c", 200, 200)])
    spy = _Spy(monkeypatch)
    g.view.hud.points = []
    g._kill_enemy(g.enemies[0])
    want = ng.SCORE_BASE["n"] * g.mult
    engine.step(1)
    links = len(g.delayed)
    _until(engine, lambda: not g.delayed, 200)
    assert sum(p.sum for p in g.view.hud.points) == want + links * 25 * g.mult and len(g.view.hud.points) < 4
    rng = random.Random(3)
    for _ in range(14):
        g._tell("points", points=rng.choice((50, 400, 12800)), x=600 + rng.uniform(-190, 190), y=300 + rng.uniform(-40, 40), colour=(255, 200, 90))
        for p in g.view.hud.points:
            p.age += 0.05
    spy.said.clear()
    engine.step(1)
    boxes = [box for words, box, _c in spy.said if words.startswith("+")]
    assert len(boxes) > 4
    for i, (x, y, w, h) in enumerate(boxes):
        for X, Y, W, H in boxes[:i]:
            assert x >= X + W - 1 or x + w - 1 <= X or y >= Y + H * 0.99 - 1 or y + h * 0.99 - 1 <= Y


@pytest.mark.parametrize("ui", [(1920, 1080), (1440, 1080), (2520, 1080), (1350, 1080), (810, 1080)])
def test_everything_the_hud_says_stays_in_the_window_and_apart(engine, monkeypatch, ui):
    engine.storage.game("neon_arena").pop("best:Waves", None)
    g = _open(engine, "Waves", 20, started=False, device="touch")
    monkeypatch.setattr(type(engine.engine.gfx), "ui_size", ui, raising=False)
    engine.step(40)
    g.started, g.lives, g.bombs, g.geom_count = True, 6, 5, 399
    g.score = g.view.hud.shown = 1_234_567
    engine.step(40)
    for what in ("bomb", "ship"):
        g._tell("bonus", what=what)
    g.view.hud.event("wave")
    engine.step(45)                                                                 # (they are in words once they have got there)
    spy = _Spy(monkeypatch)
    engine.step(1)
    corners = []
    for words, (x, y, w, h), _c in spy.said:
        assert x >= 0 and y >= 0 and x + w <= ui[0] + 1 and y + h <= ui[1] + 1, words
        if words not in ("5", "Move", "Aim"):                                     # (the thumbs' own)
            corners.append((words, x, y, w, h))
    assert {"1,234,567", "Ships full", "Bombs full", "Wave 20", "×40", "20", "OF 20", "LUCKY"} <= {c[0] for c in corners}
    for i, (a, x, y, w, h) in enumerate(corners):
        for b, X, Y, W, H in corners[:i]:
            assert x >= X + W - 1 or x + w - 1 <= X or y >= Y + H - 1 or y + h - 1 <= Y, (a, b)
    bx, by, r = hud3d.bomb_button(ui)
    rests = hud3d.rests(ui)
    assert bx + r <= ui[0] and math.hypot(rests["R"][0] - bx, rests["R"][1] - by) > r + 93         # the bomb is never under the thumb that aims
    assert g.view.hud.bomb_at((bx, by)) and not g.view.hud.bomb_at(rests["R"])


def test_reduced_motion_keeps_the_picture_still(engine, monkeypatch):
    foes = [("h", 500, 300), ("c", 560, 320), ("n", 900, 500)]
    for calm in (False, True):
        g = _open(engine, level=9, foes=foes, calm=calm)
        g.view.shoot = lambda *_a: None
        rects = []
        rect = Canvas.rect
        monkeypatch.setattr(Canvas, "rect", lambda self, *a, rect=rect, rects=rects, **k: (rects.append(a), rect(self, *a, **k))[1])
        g._bomb()
        cams = []
        for _ in range(12):
            engine.step(1)
            cams.append(tuple(g.view.cam.position))
        monkeypatch.setattr(Canvas, "rect", rect)
        ui = g.view.ui_size
        washed = [a for a in rects if a[2:4] == tuple(ui)]
        assert (len(set(cams)) == 1) == calm and (not washed) == calm
    engine.settings["reduced_motion"] = False


# ---------------------------------------------------------------- pictures that can be read
def _picture(app):
    app.step(1, 1 / 480)
    return app.engine.read().astype(float)


def _crowd(n=70, seed=4):
    rng, foes = random.Random(seed), []
    kinds = ["c"] * 28 + ["w"] * 20 + ["s"] * 13 + ["n"] * 7 + ["h"] * 2
    while len(foes) < n:
        x, y = rng.uniform(70, 1210), rng.uniform(120, 660)
        if math.hypot(x - 640, y - 420) > 120 and all(math.hypot(x - a, y - b) > 48 for _k, a, b in foes):
            foes.append((kinds[len(foes)], x, y))
    return foes


@pytest.mark.parametrize("level", [3, 8, 13, 18])
def test_seventy_enemies_can_be_told_apart_in_every_quarter(engine, level):
    """As many as Survival ever sends: each one is there, bright, and in its own colour, and they take no more draws than five do."""
    foes = _crowd()
    g = _open(engine, level=level, foes=foes, draw=True, calm=True)
    v = g.view
    g.enemies = []
    empty = _picture(engine)
    g.enemies = [_enemy(g, k, 200.0 + 180 * i, 200.0) for i, k in enumerate("cwsnh")]
    _picture(engine)
    few = v.r.stats["items"]
    g.enemies = all_of_them = [_enemy(g, *f) for f in foes]                      # (they have moved a little while the window faded in)
    full = _picture(engine)
    assert len(g.enemies) == 70 and v.r.stats["items"] <= few + 2
    w, h = SIZE
    seen = {}
    for e in all_of_them:
        u, t = v.screen(e.x, e.y)
        i, j = round(u / v.ui_size[0] * w), round(t / v.ui_size[1] * h)
        half = max(4, round(e.r / 1280 * w))
        spot = full[j - half:j + half + 1, i - half:i + half + 1].reshape(-1, 3)
        was = empty[j - half:j + half + 1, i - half:i + half + 1].reshape(-1, 3)
        glow = spot[np.argsort(spot.max(axis=1))[-12:]].mean(axis=0)
        assert glow.max() > 150 and glow.max() > was.max(axis=1).mean() + 55, (e.kind, e.x, e.y)
        tubes = spot[spot.max(axis=1) > 150].mean(axis=0)                         # (its bulbs and eyes are white, its tubes are not)
        seen.setdefault(e.kind, []).append(tubes / tubes.max())
    tone = {k: np.mean(vs, axis=0) for k, vs in seen.items()}
    for a in tone:
        for b in tone:
            assert a == b or np.abs(tone[a] - tone[b]).max() > 0.12, (a, b, tone[a], tone[b])
    assert np.argmax(tone["c"]) == 2 and np.argmax(tone["s"]) == 1 and np.argmax(tone["n"]) == 0


def test_whatever_moves_can_be_seen_while_the_yard_is_dark(engine):
    """Between two quarters there is no current for a moment, except in what flies."""
    foes = [("c", 300, 250), ("s", 900, 250), ("w", 300, 560), ("n", 960, 560)]
    g = _open(engine, level=6, foes=foes, draw=True, calm=True)
    v = g.view
    lit = _picture(engine)
    v.travel = lambda _dt: v.feeds.__setitem__(slice(None), [0.0] * 5) or 0.0
    dark = _picture(engine)
    del v.travel
    frame = [(130, 104, 8, 60), (130, 104, 8, 60)]                               # the frame along the top, in the picture's pixels
    y, x, dy, dx = frame[0]
    assert dark[y - 30:y + dy, x + 100:x + 100 + dx * 6].max() < 0.5 * lit[y - 30:y + dy, x + 100:x + 100 + dx * 6].max()
    for e in (*g.enemies, SimpleNamespace(x=g.px, y=g.py)):
        u, t = v.screen(e.x, e.y)
        i, j = round(u / v.ui_size[0] * SIZE[0]), round(t / v.ui_size[1] * SIZE[1])
        assert np.sort(dark[j - 14:j + 15, i - 14:i + 15].max(axis=2).ravel())[-12:].mean() > 150


def test_each_quarter_looks_like_itself(engine):
    tone = {}
    for level in (1, 6, 11, 16):
        g = _open(engine, level=level, draw=True, calm=True)
        g.queue, g.spawns = [], []
        img = _picture(engine)[60:, :]
        assert engine.engine.ctx.error == "GL_NO_ERROR"
        tone[g.view.here] = img.reshape(-1, 3).mean(axis=0)
        assert 4 < img.mean() < 60, (g.view.here, img.mean())                    # a night, but not a black one
    share = {k: v / v.sum() for k, v in tone.items()}
    assert list(share) == list(art3d.QUARTERS)
    for a in share:
        for b in share:
            assert a == b or np.abs(share[a] - share[b]).max() > 0.03, (a, b, share)
