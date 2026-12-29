"""Astro Drift in the engine window: the same game as in the classic one, played with any device, in five places that never hold
it up, with rocks that are seen before they can touch you and an interface that hides none of them."""

import datetime
import math
import random
import time
from types import SimpleNamespace

import numpy as np
import pygame
import pytest

from arcadium.config import HEIGHT, WIDTH
from arcadium.engine import cosmos
from arcadium.engine.canvas import Canvas
from arcadium.games.astro_drift import art3d, cast3d, effects3d, hud3d, rocks3d, sky3d, view3d
from arcadium.games.astro_drift import field3d as fd
from arcadium.games.astro_drift import game as ad
from arcadium.games.astro_drift.shapes import wrapped_delta
from arcadium.games.base import by_id

from .conftest import close_engine

SIZE = (960, 540)
INFO = by_id("astro_drift")
IDLE = {"rot": 0.0, "thrust": False, "brake": False, "fire": False, "jump": False, "aim": None, "any": False}


# ---------------------------------------------------------------- somebody to play it
def _way(g, o):
    return wrapped_delta(g.sx, o.x, WIDTH), wrapped_delta(g.sy, o.y, HEIGHT)


class Pilot:
    """Turns to whatever is nearest, keeps its distance and fires, and jumps when it gets tight or every ten seconds, going by the
    game's state alone."""

    def __init__(self, g, brave=105.0):
        self.g, self.brave, self.steps = g, brave, 0

    def __call__(self):
        g, c = self.g, dict(IDLE)
        foes = [*g.saucers, *g.rocks]
        if not foes or not g.alive:
            return c
        self.steps += 1
        o = min(foes, key=lambda o: math.hypot(*_way(g, o)) - o.r)
        dx, dy = _way(g, o)
        far = math.hypot(dx, dy)
        lead = far / ad.BULLET_SPEED
        turn = (math.atan2(dy + (o.vy - g.svy * 0.4) * lead, dx + (o.vx - g.svx * 0.4) * lead) - g.sang + math.pi) % math.tau - math.pi
        c["rot"] = max(-1.0, min(1.0, turn * 6))
        c["thrust"], c["brake"] = far > 330 and abs(turn) < 0.3, far < 200
        c["fire"], c["jump"] = abs(turn) < 0.16, far - o.r < self.brave - 60 or self.steps % 600 == 0
        return c


def _daily(mode="Classic", seed=77):
    from arcadium.core.progress import DailyChallenge

    return DailyChallenge(datetime.date(2026, 1, 1), "astro_drift", mode, seed)


def _rocks(rocks):
    return [(r.size, r.x, r.y, r.vx, r.vy, r.spin, tuple(map(tuple, r.pts))) for r in rocks]


# ---------------------------------------------------------------- the rules, in both windows
@pytest.mark.parametrize("mode", ["Classic", "Zen"])
def test_the_classic_window_still_draws_itself(app, monkeypatch, mode):
    app.storage.game("astro_drift")["seen_help"] = True
    app.launch(INFO, mode)
    g = app.current_game
    assert g.view is None and not getattr(g, "native", False)
    monkeypatch.setattr(g, "_controls", Pilot(g))
    g.started, g.lives = True, 9
    app.step(1500)
    assert g.kills > 3 and g.particles.limit > 0 and g.stars
    g.lives, g.next_life = 3, 0
    g._add_score(20, 640, 390)
    assert g.zen or "Extra ship" in {f[2] for f in g.floaters.items}, "it shows its own notes"
    g.saucers.append(ad.Saucer(True, True, 300))
    g.draw(pygame.Surface((WIDTH, HEIGHT)))


def test_no_rock_starts_on_a_ship_or_in_another_rock(app):
    """The sky has no edge: a rock beside the far edge is right next to a ship at the near one."""
    app.launch(INFO, "Classic")
    g = app.current_game
    rng = random.Random(3)
    for _ in range(120):
        g.sx, g.sy, g.rocks = rng.uniform(0, WIDTH), rng.uniform(0, HEIGHT), []
        n = rng.randint(1, 20)
        g._plan_wave(n)
        g._spawn_wave(n)
        large, middle = min(10, 3 + n), min(3, (n - 4) // 2) if n >= 6 else 0
        whole = sum(r.size == 0 for r in g.rocks)
        assert whole + (len(g.rocks) - whole - middle) / 2 == large and (len(g.rocks) == large + middle or ad.character(n) == "rubble")
        for i, r in enumerate(g.rocks):
            assert math.hypot(*_way(g, r)) > ad.APART and 0 <= r.x < WIDTH and 0 <= r.y < HEIGHT
            assert not any(ad._near(r.x, r.y, o.x, o.y, r.r + o.r) for o in g.rocks[:i])


def test_rocks_that_find_no_room_at_the_edge_start_in_the_field(app, monkeypatch):
    """With a ship in a corner the edge can be full. Such a rock used to start inside another one, once in 25,000 waves or so."""
    app.launch(INFO, "Classic")
    g = app.current_game
    monkeypatch.setattr(g, "_edge_point", lambda dice: (640.0, 40.0))                          # (there is only one place at this edge)
    for ship, n in (((84.0, 9.0), 16), ((640.0, 60.0), 9), ((1250.0, 606.0), 20)):
        g.sx, g.sy, g.rocks = *ship, []
        g._plan_wave(n)
        g._spawn_wave(n)
        assert len(g.rocks) > 9
        for i, r in enumerate(g.rocks):
            assert not g.too_near(r.x, r.y) and 0 <= r.x < WIDTH and 0 <= r.y < HEIGHT
            assert not any(ad._near(r.x, r.y, o.x, o.y, r.r + o.r) for o in g.rocks[:i])


def test_a_place_too_close_to_the_ship_changes_nothing_that_comes_after(app):
    """Where a rock starts is settled with its wave; only if a ship is in the way is there another place for it."""
    waves = []
    for ship in ((640, 360), (60, 60), (1200, 500)):
        app.launch(INFO, "Classic", daily=_daily())
        g = app.current_game
        g.sx, g.sy = ship
        seen = []
        for n in range(2, 12):
            g._plan_wave(n)
            seen.append(_rocks(g.coming))
            g._spawn_wave(n)
        waves.append(seen)
    assert waves[0] == waves[1] == waves[2]


def test_a_saucer_comes_and_goes_at_the_sides_and_reaches_nobody_across_them(app):
    app.launch(INFO, "Classic")
    g = app.current_game
    g.started, g.invuln, g.rocks, g.wave_state = True, 0.0, [], "waiting"
    s = ad.Saucer(True, True, 300)
    g.saucers, g.sx, g.sy = [s], WIDTH - 14.0, 300.0
    assert s.x < 0
    g._collisions()
    assert g.alive and g.saucers                                                 # (30 pixels outside the left edge is 1,264 from there)
    g.bullets = [[WIDTH - 12.0, 300.0, 0.0, 0.0, 1.0]]
    g._collisions()
    assert g.bullets and g.saucers
    s.shot_t = 0.0
    g._update_saucers(0.01)
    assert not g.ebullets                                                        # and what it fires never comes out of the far side
    s.x = 0.0
    g._update_saucers(0.01)
    assert len(g.ebullets) == 1
    s.x, s.y, g.sy, g.sx, g.ebullets = 640.0, 4.0, HEIGHT - 6.0, 640.0, []
    g._collisions()
    assert not g.alive and not g.saucers                                         # over the top it does


def test_the_key_that_starts_a_run_does_nothing_else(app):
    """K starts it as any key does: it must not risk a jump, and rocks that have drifted by in the meantime do no harm at once."""
    app.storage.game("astro_drift")["seen_help"] = True
    app.launch(INFO, "Classic")
    g = app.current_game
    app.step(600)
    assert not g.started
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k, mod=0, unicode="", scancode=0))
    app.step(3)
    assert g.started and g.jump_t <= 0 and g.jump_cd == 0 and g.invuln > ad.SAFE - 0.1
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_k, mod=0, unicode="", scancode=0))
    app.step(1)
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k, mod=0, unicode="", scancode=0))
    app.step(1)
    assert g.jump_t > 0


# ---------------------------------------------------------------- the engine window (GPU)
@pytest.fixture(scope="module")
def engine():
    """The real thing with little gas behind the worlds: what is tested here is what happens in front of them."""
    from arcadium.app import App
    from arcadium.core.storage import Storage

    mp = pytest.MonkeyPatch()
    gas = cosmos.Gas
    mp.setattr(cosmos, "Gas", lambda ctx, volume, look, height=0, **k: gas(ctx, volume, look, height=48, **{**k, "steps": 8}))
    env = art3d.environment
    mp.setattr(art3d, "environment", lambda ctx, look, day=None, samples=16: env(ctx, look, day, samples))
    try:
        a = App(headless=True, audio=False, engine=True, window_size=SIZE, storage=Storage(memory=True))
    except Exception as e:  # noqa: BLE001
        mp.undo()
        pytest.skip(f"no OpenGL here: {e}")
    if a.engine is None:
        mp.undo()
        pytest.skip("no OpenGL here")
    a.storage.game("astro_drift")["seen_help"] = True
    yield a
    close_engine(a)
    mp.undo()


def _open(app, mode="Classic", wave=1, started=True, rocks=None, draw=False, calm=False, device="keyboard"):
    """A game that has got to that wave. Unless ``draw``, everything but the 3D rendering itself takes place. ``rocks``: size, x and y of
    each, standing still, instead of the wave's own."""
    app.settings["reduced_motion"] = calm
    if app.current_game is not None:
        app.back_to_hub()
    app.input.release_all()
    app.launch(INFO, mode)
    g = app.current_game
    v = g.view
    v.shoot = lambda *_a: None
    g.input.last_device = device
    g.started, g.invuln, g.saucer_t = started, 0.0, 99.0
    if wave != g.wave:
        g.rocks = []
        g._spawn_wave(wave)
        g.saucer_t = 99.0
    if rocks is not None:
        g.rocks = [ad.Rock(x, y, 0.0, 0.0, size, random.Random(i)) for i, (size, x, y) in enumerate(rocks)]
    v.here = v.where()
    v.kit.want(v.here)
    app.step(16, 1 / 30)                                         # until the window has faded in
    g.sx, g.sy, g.svx, g.svy, g.invuln, g.alive, v.hud.news, v.hud.notes = 640.0, 360.0, 0.0, 0.0, 0.0, True, None, []
    app.toasts.items.clear()
    if draw:
        del v.shoot
        app.step(1, 1 / 480)
    return g


def _until(app, done, most=4000, dt=1 / 60):
    for _ in range(most):
        if done():
            return
        app.step(1, dt)
    raise AssertionError("it never happened")


def _clear(g):
    """The last rock of a wave goes."""
    g.rocks, g.saucers = g.rocks[-1:], []
    g.rocks[0].size = 2
    g._break_rock(g.rocks[0], 1.0, 0.0, True)


def _picture(app):
    return np.asarray(app.engine.read())[..., :3].astype(float)


# ---------------------------------------------------------------- the same game
def _state(g):
    return (g.score, g.lives, round(g.mult, 3), g.kills, g.saucer_kills, g.shots, g.wave, g.wave_state, g.alive, g.sx, g.sy, g.sang, round(g.jump_cd, 9), len(g.bullets),
            [(r.size, r.x, r.y) for r in g.rocks], [(s.big, s.x, s.y) for s in g.saucers], [(b[0], b[1]) for b in g.ebullets])


@pytest.mark.parametrize(("mode", "wave"), [("Classic", 5), ("Zen", 2)])
def test_both_windows_play_the_same_game(app, engine, monkeypatch, mode, wave):
    """The same hand gets the same field, step by step, to the last bit: jumps, saucers, and the next waves with them."""
    runs = []
    app.storage.game("astro_drift")["seen_help"] = True
    for a in (app, engine):
        a.settings["reduced_motion"] = False
        a.launch(INFO, mode, daily=_daily(mode))
        g = a.current_game
        g.lives, g.started, g.rocks = 9, True, []
        g._spawn_wave(wave)
        monkeypatch.setattr(g, "_controls", Pilot(g))
        if a is engine:
            g.view.shoot = lambda *_a: None
        else:
            monkeypatch.setattr(g, "draw", lambda _s: None)
        seen = []
        for _ in range(420):
            a.step(10)
            if a.top is not g:
                break
            seen.append(_state(g))
        runs.append(seen)
    assert runs[0] == runs[1]
    last = runs[0][-1]
    assert last[3] > 25 and last[6] > wave and len(runs[0]) > 200                # it was a real game,
    assert any(s[12] > 2.5 for s in runs[0])                                     # with a jump in it
    assert mode == "Zen" or any(s[15] for s in runs[0])                          # and a saucer


@pytest.mark.parametrize("mode", ["Classic", "Zen"])
def test_the_daily_challenge_is_the_same_for_everybody(app, engine, monkeypatch, mode):
    """The same day sends the same rocks and saucers to the same places in either window, however well or badly anybody flies."""
    app.storage.game("astro_drift")["seen_help"] = True
    came, plan, saucer = [], ad.AstroDrift._plan_wave, ad.Saucer.__init__

    def planned(g, n):
        plan(g, n)
        came[-1][n] = [_rocks(g.coming), []]

    def arrives(s, *a):
        saucer(s, *a)
        came[-1][engine_or_app[0].current_game.wave][1].append((s.big, s.y, s.vx, s.turn_t, s.shot_t))

    engine_or_app = [app]
    monkeypatch.setattr(ad.AstroDrift, "_plan_wave", planned)
    monkeypatch.setattr(ad.Saucer, "__init__", arrives)
    for a, brave in ((app, 105.0), (engine, 105.0), (engine, 60.0), (engine, 170.0)):
        came.append({})
        engine_or_app[0] = a
        a.launch(INFO, mode, daily=_daily(mode))
        g = a.current_game
        monkeypatch.setattr(g, "_controls", Pilot(g, brave))
        if g.view is not None:
            g.view.shoot, g.view.show_hud = lambda *_a: None, False
        else:
            monkeypatch.setattr(g, "draw", lambda _s: None)
        g.lives, g.started = 99, True
        while g.wave < 4 and a.top is g and g.play_time < 170:
            a.step(20, 1 / 40)
    both = set.intersection(*(set(c) for c in came))
    assert len(both) >= 3
    for n in both:
        assert came[0][n][0] == came[1][n][0] == came[2][n][0] == came[3][n][0], n
        few = min(len(c[n][1]) for c in came)
        assert len({tuple(c[n][1][:few]) for c in came}) == 1, n


def test_a_rock_breaks_the_same_way_whoever_hits_it(engine):
    """Its pieces depend on the rock and on which way the shot flew, not on what else has happened."""
    seen = []
    for skip in (0, 7):
        g = _open(engine, rocks=[(0, 300.0, 300.0), (1, 900.0, 500.0)])
        for _ in range(skip):
            random.random()
            g.dice.random()
        for r in g.rocks[:]:
            g._break_rock(r, 0.0, -1.0, True)
        seen.append(_rocks(g.rocks))
    assert seen[0] == seen[1] and len(seen[0]) == 4


def test_the_view_never_touches_the_games_chance(engine):
    g = _open(engine, wave=6, draw=True)
    v = g.view
    s = ad.Saucer(True, True, 300.0, random.Random(1))
    random.seed(9)
    np.random.seed(9)
    want = random.random(), np.random.random()
    random.seed(9)
    np.random.seed(9)
    dice = g.dice.getstate()
    for kind in ("lost", "back", "jump", "arrive", "failed"):
        v.event(kind, x=200.0, y=300.0)
    for kind in ("saucer", "gone", "wreck"):
        v.event(kind, saucer=s)
    v.event("shot_at", saucer=s, way=1.0)
    v.event("heard", what="ad_crack", pan=-0.5)
    v.event("near", rock=g.rocks[0])
    v.event("pieces", rocks=g.rocks[-2:])
    v.event("split", rock=g.rocks[0], way=1.0)
    v.event("points", points=500, x=300, y=300, colour=(255, 0, 0))
    for _ in range(3):
        v.draw(engine.engine.gfx)
    assert (random.random(), np.random.random()) == want and g.dice.getstate() == dice


@pytest.mark.parametrize("mode", ["Classic", "Zen"])
def test_a_game_from_the_first_key_to_the_results(engine, mode):
    """Everything is drawn on the way, and the score is kept."""
    g = _open(engine, mode, started=False)
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0, unicode="", scancode=0))
    engine.step(2)
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_SPACE, mod=0, unicode="", scancode=0))
    engine.step(2)
    assert g.started
    won, over = [], g.game_over
    g.game_over = lambda *a, **k: (won.append(k.get("won", False)), over(*a, **k))
    g._controls = Pilot(g)
    if mode == "Zen":
        g.zen_left = 20.0
    else:
        g.lives = 1
        g._controls = lambda: dict(IDLE)
        g.rocks[0].x, g.rocks[0].y, g.rocks[0].vx, g.rocks[0].vy = 640.0, 300.0, 0.0, 20.0
        g.score, g.bullets = 4321, []                            # (the key that starts a game also fires)
    for i in range(3000):
        if engine.top is not g:
            break
        if i % 150 == 0:                                         # (a frame every so often is enough for a slow computer)
            g.view.__dict__.pop("shoot", None)
        engine.step(1)
        g.view.shoot = lambda *_a: None
    assert engine.top is not g and g.over and won == [mode == "Zen"]
    assert engine.storage.best("astro_drift", mode) >= max(1, g.score)
    engine.back_to_hub()


@pytest.mark.parametrize("mode", ["Classic", "Zen"])
def test_the_score_in_the_corner_is_the_one_in_the_results(app, mode):
    """Shots are still under way when a run ends. What they hit breaks, but nothing counts any more, and nobody is lost."""
    app.launch(INFO, mode)
    g = app.current_game
    g.started, g.invuln, g.lives, g.score, g.rocks, g.saucer_t = True, 0.0, 1, 500, [], 99.0
    if mode == "Zen":
        g.zen_left = 0.001
    else:
        g.ebullets = [[g.sx, g.sy, 0.0, 0.0, 1.0]]
    app.step(1)
    assert g.over
    ship, kills = g.alive, g.kills
    g.rocks = [ad.Rock(900.0, 300.0, 0.0, 0.0, 2, random.Random(1)), ad.Rock(g.sx, g.sy, 0.0, 0.0, 2, random.Random(2))]
    g.bullets = [[900.0, 300.0, 1.0, 0.0, 1.0]]
    app.step(12)                                                 # (losing a ship stops everything for a moment)
    assert g.kills == kills + 1 and g.alive == ship
    g.rocks = []
    app.step(20)
    assert g.wave_state == "active" and g.score == 500 == app.storage.best("astro_drift", mode)


# ---------------------------------------------------------------- hands
def _mouse(engine, g, x, y):
    u, v = g.view.screen(x, y)
    ux, uy = g.view.ui_size
    pos = (round(u / ux * SIZE[0]), round(v / uy * SIZE[1]))
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(9, 9), buttons=(0, 0, 0), touch=False))
    return pos


def _button(engine, pos, button, down=True):
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN if down else pygame.MOUSEBUTTONUP, pos=pos, button=button, touch=False))


def test_the_ship_turns_to_what_is_under_the_pointer(engine):
    g = _open(engine, rocks=[(2, 100.0, 700.0)], device="mouse")
    for x, y in ((200, 160), (1150, 640), (640, 40), (90, 600), (980, 330)):
        g.sx, g.sy, g.svx, g.svy, g.bullets, g.invuln = 700.0, 400.0, 0.0, 0.0, [], 9.0
        pos = _mouse(engine, g, x, y)
        engine.step(50)
        want = math.atan2(y - g.sy, x - g.sx)
        assert abs((g.sang - want + math.pi) % math.tau - math.pi) < 0.02, (x, y)
        assert not g.bullets and (g.svx, g.svy) == (0.0, 0.0)                    # it only turns
        _button(engine, pos, 3)
        engine.step(3)
        assert g.bullets and not g.thrusting                                     # the right button fires,
        _button(engine, pos, 3, False)
        _button(engine, pos, 1)
        engine.step(3)
        assert g.thrusting and g.bullets                                         # the left one thrusts as well,
        _button(engine, pos, 1, False)
        engine.step(1)
    _button(engine, pos, 2)
    engine.step(1)
    assert g.jump_t > 0                                                          # and the middle one jumps
    _button(engine, pos, 2, False)
    engine.step(60)


def test_a_key_that_fires_or_jumps_does_not_take_the_ship_out_of_the_mouses_hand(engine):
    g = _open(engine, rocks=[(2, 100.0, 700.0)], device="mouse")
    g.invuln = 60.0
    _mouse(engine, g, 1100, 360)
    engine.step(60)
    assert abs(g.sang) < 0.03 or abs(g.sang - math.tau) < 0.03
    for key in (pygame.K_SPACE, pygame.K_UP):
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0))
    engine.step(6)
    assert g.input.last_device == "keyboard" and g.by_mouse and g.bullets and g.thrusting
    g.sx, g.sy, g.svx, g.svy = 640.0, 600.0, 0.0, 0.0
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_UP, mod=0, unicode="", scancode=0))
    engine.step(40)
    assert math.sin(g.sang) < -0.3                                               # it still turns to the pointer, which has not moved
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LEFT, mod=0, unicode="", scancode=0))
    engine.step(4)
    assert not g.by_mouse                                                        # a key that turns the ship does take over
    engine.input.release_all()


def test_pointing_alone_starts_nothing(engine):
    g = _open(engine, started=False, device="mouse")
    pos = _mouse(engine, g, 300, 200)
    engine.step(20)
    assert not g.started and g.view.hud.touch_a < 0.01
    _button(engine, pos, 1)
    engine.step(3)
    assert g.started
    _button(engine, pos, 1, False)
    engine.step(1)


def test_a_gamepad_flies_it(engine):
    g = _open(engine, started=False, rocks=[(2, 100.0, 700.0)], device="gamepad")
    for axis, value in ((0, 20000), (1, -30000)):
        pygame.event.post(pygame.event.Event(pygame.CONTROLLERAXISMOTION, instance_id=0, axis=axis, value=value))
    engine.step(20)
    assert g.started and g.thrusting and g.sang > -math.pi / 2 + 0.3
    pygame.event.post(pygame.event.Event(pygame.CONTROLLERBUTTONDOWN, instance_id=0, button=pygame.CONTROLLER_BUTTON_A))
    engine.step(2)
    assert g.bullets
    pygame.event.post(pygame.event.Event(pygame.CONTROLLERBUTTONUP, instance_id=0, button=pygame.CONTROLLER_BUTTON_A))
    pygame.event.post(pygame.event.Event(pygame.CONTROLLERBUTTONDOWN, instance_id=0, button=pygame.CONTROLLER_BUTTON_X))
    engine.step(1)
    assert g.jump_t > 0
    engine.input.release_all()


def _finger(kind, fid, pos, ui):
    pygame.event.post(pygame.event.Event(kind, finger_id=fid, touch_id=1, x=pos[0] / ui[0], y=pos[1] / ui[1], dx=0.0, dy=0.0, pressure=1.0))


def test_a_finger_steers_and_two_buttons_fire_and_jump(engine):
    """In the window's own coordinates: the ship flies to a finger anywhere on the field, and the buttons work beside it."""
    g = _open(engine, started=False, rocks=[(2, 100.0, 700.0)], device="touch")
    ui = g.view.ui_size
    engine.step(40)
    assert g.view.hud.touch_a > 0.9
    _finger(pygame.FINGERDOWN, 1, g.view.screen(250, 180), ui)
    engine.step(30)
    want = math.atan2(180 - g.sy, 250 - g.sx)
    assert g.started and abs((g.sang - want + math.pi) % math.tau - math.pi) < 0.1 and g.svx < -40 and g.bullets
    _finger(pygame.FINGERMOTION, 1, g.view.screen(1000, 180), ui)
    engine.step(50)
    assert math.cos(g.sang) > 0.3
    x, y, r = hud3d.buttons(ui)["jump"]
    _finger(pygame.FINGERDOWN, 2, (x + r * 0.5, y), ui)
    engine.step(1)
    assert g.jump_t > 0 and g.jump_cd > 2.9
    engine.step(40)
    _finger(pygame.FINGERUP, 1, g.view.screen(1000, 180), ui)
    _finger(pygame.FINGERUP, 2, (x, y), ui)
    engine.step(80)
    g.alive, g.bullets, g.svx, g.svy, g.invuln, way = True, [], 0.0, 0.0, 9.0, g.sang
    x, y, r = hud3d.buttons(ui)["fire"]
    _finger(pygame.FINGERDOWN, 3, (x, y - r * 0.5), ui)
    engine.step(10)
    assert g.bullets and not g.thrusting and g.sang == way                       # the button fires where the ship points: it is no place to fly to
    _finger(pygame.FINGERUP, 3, (x, y), ui)
    engine.step(2)
    assert not g.fingers


# ---------------------------------------------------------------- from place to place
def test_three_waves_in_each_place_and_the_way_there_fits_in_the_pause(engine):
    g = _open(engine, wave=1)
    v = g.view
    told, seen, event = [], [], v.event
    hud = v.hud.event
    v.hud.event = lambda kind, **kw: (told.append((kind, kw)), hud(kind, **kw))
    for n in range(1, 14):
        assert g.wave == n and v.here == art3d.place_of(n) and v.trip is None
        seen.append(v.here)
        _clear(g)
        g.svx = g.svy = 0.0
        frames = 0
        while g.wave == n:
            g.invuln = 9.0
            engine.step(1)
            frames += v.trip is not None
            assert v.hud.wave == (n + 1 if v.here != art3d.place_of(n) else n + (g.wave > n))
        assert (frames > 100) == (n % 3 == 0)                                    # (only then is there a way to go)
    assert event and seen == [k for k in (*art3d.PLACES, "rings") for _ in range(3)][:13]
    assert [kw["wave"] for kind, kw in told if kind == "place"] == [4, 7, 10, 13]


class Nothing:
    """Takes the renderer's place: everything is thrown away."""

    def __getattr__(self, _name):
        return lambda *_a, **_k: None


def _watch(monkeypatch) -> list:
    """What the sky is told to show: (place, light, how far the world is off its place, how far the stars have gone by, how fast)."""
    shown = []
    monkeypatch.setattr(sky3d.Heavens, "show", lambda _s, _r, key, _cam, _aspect, _time, light, slide, gone, speed, _gas: shown.append((key, light, slide, gone, speed)))
    monkeypatch.setattr(sky3d.Belt, "draw", lambda *_a: None)
    return shown


def test_a_trip_slides_one_world_out_and_the_next_one_in(engine, monkeypatch):
    """Nothing jumps on the way, and no world is in the picture when one takes the other's place."""
    g = _open(engine, wave=3)
    v, shown = g.view, _watch(monkeypatch)
    _clear(g)
    while g.wave == 3:
        g.invuln = 9.0
        engine.step(1)
        v._sky(Nothing(), *v.light(), 0.0, v.kit.stock[4])
    slides = [d[2] for d in shown]
    change = next(i for i, d in enumerate(shown) if d[0] == "thaw")
    assert shown[0][0] == "rings" and shown[-1][0] == "thaw" and slides[0] == pytest.approx(0, abs=0.01) and slides[-1] == 0.0
    assert all(b <= a + 1e-9 for part in (slides[:change], slides[change:]) for a, b in zip(part, part[1:], strict=False))        # always to the left
    for look, slide in ((art3d.LOOKS["rings"], slides[change - 1]), (art3d.LOOKS["thaw"], slides[change])):
        assert abs(look.world.at[0] + slide) > v.aspect + look.world.size * (look.world.ring[1] if look.world.ring else 1.1) - 0.05
    assert min(d[1] for d in shown) == 1.0 and max(d[4] for d in shown) > 0.5


def test_with_less_motion_one_place_fades_into_the_other(engine, monkeypatch):
    g = _open(engine, wave=3, calm=True)
    v, shown = g.view, _watch(monkeypatch)
    _clear(g)
    g.shake.add(1.0)
    while g.wave == 3:
        g.invuln = 9.0
        engine.step(1)
        v._sky(Nothing(), *v.light(), 0.0, v.kit.stock[4])
        assert v.cam.position == art3d.camera(v.aspect).position             # nor does the camera shake
    light = [d[1] for d in shown]
    assert not any(any(d[2:]) for d in shown) and min(light) < 0.05 and light[0] > 0.95 and light[-1] == 1.0
    assert max(abs(a - b) for a, b in zip(light, light[1:], strict=False)) < 0.08


def test_zens_sun_never_stands_still_and_never_jumps(engine):
    g = _open(engine, "Zen")
    v = g.view
    suns = []
    for left in np.linspace(ad.ZEN_SECONDS, 0, 181):
        g.zen_left = float(left)
        env, trip = v.light()
        suns.append(np.array(env.sun))
        assert trip is None and v.where() == "home"
    steps = np.array([np.arccos(np.clip(a @ b, -1, 1)) for a, b in zip(suns, suns[1:], strict=False)])
    assert math.degrees(steps.max()) < 0.6 and suns[-1][1] > suns[0][1] + 0.3
    assert (steps[10:-10] > 0).all()


# ---------------------------------------------------------------- never a wait
def test_a_world_that_is_late_never_holds_the_game_up(engine, monkeypatch):
    """The next wave comes in the old place, and the way to the new one begins when it is there."""
    g = _open(engine, wave=6)
    v, late = g.view, [True]
    make = v.kit.sky
    monkeypatch.setattr(v.kit, "sky", lambda *a: False if late[0] else make(*a))
    _clear(g)
    _until(engine, lambda: g.wave == 7, 260)
    assert v.here == "thaw" and v.trip is None and all(d < 1 for d in v.depth.values())
    late[0] = False
    engine.step(1)
    assert v.trip[:2] == ["thaw", "forge"]
    for _ in range(round(view3d.TRIP * 60) + 3):
        g.invuln = 9.0
        engine.step(1)
    assert v.here == "forge" and v.trip is None


def test_nothing_moves_while_the_rocks_are_still_being_cut(engine, monkeypatch):
    _open(engine)
    ready = [False]
    monkeypatch.setattr(view3d.Kit, "get_ready", lambda *_a: ready[0])
    engine.launch(INFO, "Classic")
    g = engine.current_game
    at = [(r.x, r.y) for r in g.rocks]
    assert not g.view.loaded
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0, unicode="", scancode=0))
    engine.step(60)
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_SPACE, mod=0, unicode="", scancode=0))
    assert not g.started and g.play_time == 0.0 and at == [(r.x, r.y) for r in g.rocks]
    g.view.shoot = lambda *_a: None
    ready[0] = True
    engine.step(3)
    assert g.view.loaded and at != [(r.x, r.y) for r in g.rocks]


def test_a_place_is_made_a_little_in_each_frame(engine):
    """With threads, as in a real window: neither the first place nor, during a game, the next one is made all in one frame."""
    host = SimpleNamespace(ctx=engine.engine.gfx.ctx, headless=False, window_size=(640, 360), quality=SimpleNamespace(lines=1080))
    kit = view3d.Kit(host)
    kit.want("rings")
    end, frames = time.perf_counter() + 60, 0
    while not kit.get_ready("rings", False, 0.004):
        time.sleep(0.004)
        frames += 1
        assert time.perf_counter() < end
    assert frames > 2 * len(art3d.PLACES) and set(kit._envs) == set(art3d.PLACES) and kit.heavens.ready("rings") and kit.heavens.blaze.uploaded
    assert {sky3d.Sky(art3d.LOOKS[k]).planet.kind for k in art3d.PLACES} <= kit.heavens.cosmos.kinds       # (nothing has to be compiled on the way)
    kit.want("thaw")
    while not kit.warm(("rocks", "thaw")):
        time.sleep(0.002)
        assert time.perf_counter() < end
    steps = 1
    while not kit.sky("thaw"):
        steps += 1
        assert steps < 200
    assert steps > 1 and kit.heavens.ready("thaw")
    t = time.perf_counter()
    kit.release()
    assert time.perf_counter() - t < 2.0 and engine.engine.gfx.ctx.error == "GL_NO_ERROR"


# ---------------------------------------------------------------- what comes, and what goes
def test_a_waves_rocks_are_seen_on_their_way_up(engine):
    """Every rock of the next wave is to be seen for more than a second before it is there, and is there in full when it can touch anybody."""
    g = _open(engine, wave=1)
    v = g.view
    _clear(g)
    first, last, shown = None, {}, []
    while g.wave == 1:
        g.invuln = 9.0
        engine.step(1)
        if g.wave > 1:
            break
        deep = {id(k): v.depth.get(id(k), 1.0) for k in g.coming}
        far = [id(k) for k in g.coming if not g.too_near(k.x, k.y)]
        if v.depth and first is None:
            first = g.wave_t
        assert all(deep[i] <= last.get(i, 1.0) + 1e-9 for i in far)              # up, and never down again
        last = deep
        shown.append(max((deep[i] for i in far), default=0.0))
    assert first > 1.1 and shown[-1] < 0.02 and len(g.rocks) == 5
    engine.step(16)
    assert not v.depth


def test_a_rock_that_would_come_up_at_your_ship_goes_elsewhere(engine):
    g = _open(engine, wave=1)
    v = g.view
    _clear(g)
    engine.step(1)
    k = g.coming[0]
    g.sx, g.sy, g.svx, g.svy = k.x, k.y, 0.0, 0.0
    seen = []
    while g.wave == 1:
        g.sx, g.sy, g.svx, g.svy, g.invuln = k.x if g.wave_t > 0.02 else g.sx, k.y if g.wave_t > 0.02 else g.sy, 0.0, 0.0, 9.0
        engine.step(1)
        seen.append(v.depth.get(id(k), 0.0))
    assert min(seen[-40:-1]) >= 0.45                                             # it stays far below your ship,
    assert math.hypot(*_way(g, k)) > ad.APART * 0.9
    engine.step(int(view3d.CATCH_UP * 60) + 2)
    assert id(k) not in v.depth and math.hypot(*_way(g, k)) > 200                # and is up long before it can reach it
    assert view3d.CATCH_UP * (ad.MAX_SPEED + 400) < ad.APART


def test_a_rock_on_its_way_is_smaller_darker_and_alone():
    """What the sky repeats of it past the edge shows once it is up: until then it would look like two."""
    look = art3d.LOOKS["rings"]
    drawn = []
    r = SimpleNamespace(draw_instanced=lambda _mesh, _mat, m, tint: drawn.append((m, tint)), draw=lambda *_a: None)
    cast = cast3d.Cast(None, look)
    k = ad.Rock(40.0, 360.0, 0.0, 0.0, 0, random.Random(4))
    g = SimpleNamespace(rocks=[], coming=[k], wave_t=0.6, saucers=[], bullets=[], ebullets=[], alive=False)
    lit = {}
    for deep in (1.0, 0.5, 0.02):
        drawn.clear()
        cast.depth = {id(k): deep}
        cast._rocks(r, g, art3d.window(art3d.camera(16 / 9), 16 / 9))
        lit[deep] = [(float(m[i][1, 3]), float(t[i][0])) for m, t in drawn for i in range(len(m))]
    assert not lit[1.0]
    assert max(t for _y, t in lit[0.5]) < 0.3 and min(y for y, _t in lit[0.5]) < -20
    assert sorted(t for _y, t in lit[0.5])[0] < 0.01                              # (the other one)
    assert min(t for _y, t in lit[0.02]) > 0.7


def test_a_saucer_comes_out_of_nowhere_and_goes_back_there():
    s = ad.Saucer(True, True, 300.0, random.Random(2))
    there = []
    while s.x < WIDTH + 60:
        s.x += s.vx / 60
        s.t += 1 / 60
        there.append((s.x, cast3d.arrived(s)))
    assert there[0][1] < 0.1 and there[-1][1] < 0.1
    assert all(k == 1.0 for x, k in there if 40 < x < WIDTH + 30)                # it is all there wherever it can be hit
    other = ad.Saucer(False, False, 300.0, random.Random(2))
    other.t, other.x = 1.0, -58.0
    assert cast3d.arrived(other) < 0.1


def test_every_moment_leaves_something_to_see(engine):
    g = _open(engine, wave=6)
    v, fx = g.view, g.view.fx
    s = ad.Saucer(True, True, 300.0, random.Random(1))
    g.bullets = [[640.0, 360.0, 800.0, 0.0, 1.0]]
    moments = [("split", dict(rock=g.rocks[0], way=0.0)), ("fire", {}), ("lost", dict(x=640.0, y=360.0)), ("back", dict(x=640.0, y=360.0)), ("jump", dict(x=640.0, y=360.0)),
               ("arrive", dict(x=640.0, y=360.0)), ("saucer", dict(saucer=s)), ("gone", dict(saucer=s)), ("wreck", dict(saucer=s)),
               ("shot_at", dict(saucer=s, way=1.0)), ("near", dict(rock=g.rocks[1])), ("ready", {}), ("ship", {})]
    for kind, kw in moments:
        fx.clear()
        v.event(kind, **kw)
        assert any(len(p.alive) for p in fx.pools) or fx.rings or fx.flashes, kind
        for _ in range(180):
            fx.update(1 / 60)
        assert not any(len(p.alive) for p in fx.pools) and not fx.rings and not fx.flashes and not fx.dashes, kind          # and clears up after itself
    fx.density = 0.0
    fx.split(g.rocks[0])
    assert not any(len(p.alive) for p in fx.pools) and fx.rings                  # with particles off, only the ring and the flash
    fx.clear()


def test_a_burst_at_the_edge_is_seen_on_both_sides_and_lights_both():
    fx = effects3d.Effects(art3d.LOOKS["rings"], 3)
    view = art3d.window(art3d.camera(16 / 9), 16 / 9)
    k = ad.Rock(4.0, 360.0, 0.0, 0.0, 0, random.Random(4))
    fx.split(k)
    at = sorted({round(p.position[0], 4) for p in fx.lamps(view)})
    assert len(at) == 2 and at[1] - at[0] == pytest.approx(WIDTH / 40, abs=0.01)
    k.x = 640.0
    fx.clear()
    fx.split(k)
    assert len({p.position[0] for p in fx.lamps(view)}) == 1
    p = fx.crust
    i = p.alive
    which, where, _light = fx._seen(p.pos[i] - (15.9, 0, 0), p.scale[i], view)
    assert len(which) > len(i) and np.isfinite(where).all()                      # chips that cross the edge go on past it, and come in


class _Fires:
    """Takes the place of what paints fire, and keeps count."""

    def __init__(self):
        self.balls, self.trails = [], []

    def ball(self, at, radius, age, *_a):
        self.balls.append((np.asarray(at), radius, age))

    def trail(self, points, *_a):
        self.trails.append(np.asarray(points))


def test_fire_never_hides_what_can_hit_you():
    """The pieces of a rock fly out of the ball of fire it went off in: all of that is behind them, whichever way the camera swings."""
    for swing in ((0.0, 0.0), (0.06, -0.06)):
        cam = art3d.camera(16 / 9, swing=swing)
        eye, view, (right, up) = np.asarray(cam.position), art3d.window(cam, 16 / 9), cam.view()[:2, :3]
        fx, fires = effects3d.Effects(art3d.LOOKS["thaw"], 3), _Fires()
        for size in range(3):
            fx.split(ad.Rock(300.0 + 300 * size, 200.0 + 150 * size, 0.0, 0.0, size, random.Random(4)))
        fx.lost(900.0, 200.0, 0.0, 0.0)
        fx._burning(fires, view, cam)
        assert len(fires.balls) == len(fx.fires) >= 4 and max(r for _a, r, _t in fires.balls) > 1.3
        for at, radius, _age in fires.balls:
            card = at + (eye - at) / math.dist(eye, at) * radius                      # (it is painted on a card that faces you)
            for turn in np.linspace(0, math.tau, 16, endpoint=False):
                assert (card + (right * math.cos(turn) + up * math.sin(turn)) * radius)[1] < -0.5
            on = eye + (at - eye) * (eye[1] / (eye[1] - at[1]))                       # and it is seen where it went off
            assert min(math.dist(fd.back(on[0], on[2]), (k[0], k[1])) for k in fx.fires) < 0.5


def test_the_light_behind_the_engine_is_never_drawn_across_the_whole_sky():
    fx, cam = effects3d.Effects(art3d.LOOKS["rings"], 3), art3d.camera(16 / 9)
    for i in range(40):                                                               # it flies out at the right, and is back at the left
        fx.follow((1100.0 + 8 * i) % WIDTH, 360.0, 0.0, 1.0)
        fx.update(1 / 120)
    fires = _Fires()
    fx._burning(fires, art3d.window(cam, 16 / 9), cam)
    assert len(fires.trails) == 2 and all(np.abs(np.diff(t[:, 0])).max() < 0.5 for t in fires.trails)
    fx.update(1.0)
    assert not fx.track


def test_a_blow_bends_the_picture_where_it_was_and_only_for_a_moment():
    fx, cam = effects3d.Effects(art3d.LOOKS["rings"], 3), art3d.camera(16 / 9)
    assert not fx.lens(cam, 16 / 9) and fx.hurt() == 0.0
    fx.lost(900.0, 200.0, 0.0, 0.0)
    first = fx.lens(cam, 16 / 9)[0]
    u, v = art3d.on_screen(cam, 16 / 9, 900.0, 200.0)
    assert first.at == pytest.approx((u, 1.0 - v)) and fx.hurt() == 1.0
    fx.update(0.2)
    later = fx.lens(cam, 16 / 9)[0]
    assert later.radius > first.radius and abs(later.force) < abs(first.force)
    for _ in range(20):
        fx.update(0.05)
    assert not fx.lens(cam, 16 / 9) and fx.hurt() == 0.0


@pytest.mark.parametrize("calm", [False, True])
def test_with_less_motion_a_hit_neither_bends_the_picture_nor_parts_its_colours(engine, calm):
    g = _open(engine, wave=5, rocks=[(0, 200.0, 200.0)], draw=True, calm=calm)
    g.sx, g.sy, g._controls = 900.0, 500.0, lambda: {**IDLE, "thrust": True}
    engine.step(20)
    g.view.event("lost", x=300.0, y=500.0)
    engine.step(1)
    post, fx = engine.engine.gfx.frame(4).post, g.view.fx
    assert fx.fires, "it burns all the same"
    assert bool(post["waves"]) is not calm and bool(fx.track) is not calm
    assert (post["fringe"] == view3d.FRINGE) is calm and post["glare"] is not None


def test_at_most_so_much_flies_about():
    fx = effects3d.Effects(art3d.LOOKS["reef"], 3)
    rng = random.Random(5)
    for _ in range(200):
        fx.split(ad.Rock(rng.uniform(0, WIDTH), rng.uniform(0, HEIGHT), 0.0, 0.0, rng.randrange(3), rng))
        fx.jump(500.0, 300.0)
    assert len(fx.rings) <= effects3d.RINGS and len(fx.flashes) <= 24 and len(fx.fires) <= effects3d.FIRES and len(fx.waves) <= effects3d.WAVES
    assert len(fx.lamps(art3d.window(art3d.camera(32 / 9), 32 / 9))) <= 3 * effects3d.LAMPS < 50


# ---------------------------------------------------------------- the interface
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


def _crossing(said):
    """Two pieces of text that lie over each other, or None."""
    for i, (a, (x, y, w, h), _c) in enumerate(said):
        for b, (x2, y2, w2, h2), _d in said[i + 1:]:
            if x < x2 + w2 - 1 and x2 < x + w - 1 and y < y2 + h2 - 1 and y2 < y + h - 1:
                return a, b
    return None


def test_the_start_names_the_keys_of_what_you_hold(engine, monkeypatch):
    g = _open(engine, started=False)
    spy = _Spy(monkeypatch)
    for device, words in (("keyboard", {"Press any key to start", "← →", "Space", "K"}), ("mouse", {"Click to start", "Pointer", "Left button", "Right button", "K"}),
                          ("gamepad", {"Press any button to start", "Left stick", "A", "X"}), ("touch", {"Touch to start", "Fire", "Jump"})):
        g.input.last_device = device
        engine.step(30)
        spy.said.clear()
        engine.step(1)
        assert words <= set(spy.words()), device
        assert ("Fire" in spy.words()) and (device == "touch" or "Press any key to start" not in spy.words() or device == "keyboard")
    assert not g.started


def test_points_stand_beside_what_was_hit_and_never_on_each_other(engine, monkeypatch):
    g = _open(engine)
    hud = g.view.hud
    spy = _Spy(monkeypatch)
    for x, y in ((600, 300), (604, 306), (590, 310), (610, 296), (3, 3), (1278, 716)):
        g._add_score(100, x, y)
    engine.step(8)
    spy.said.clear()
    engine.step(1)
    notes = [s for s in spy.said if s[0] == "+100"]
    assert len(notes) == 6 and _crossing(notes) is None
    ux, uy = g.view.ui_size
    assert all(x > 0 and x + w < ux and y > 0 and y + h < uy for _t, (x, y, w, h), _c in notes)
    sx, sy = g.view.screen(600, 300)
    assert sum(math.hypot(x + w / 2 - sx, y - sy) < 170 for _t, (x, y, w, h), _c in notes) == 4
    engine.step(80)
    assert not hud.notes


# ---------------------------------------------------------------- the picture
@pytest.mark.parametrize("wave", [2, 5, 8, 11])
def test_thirty_rocks_can_be_told_from_the_sky(engine, wave):
    """In every place, with as many on the field as a late wave has: each has a bright side and differs from what is behind it over
    a good part of itself, and so does your ship. (The rest is its side in the dark, or a broken face without light.)"""
    rng, at = random.Random(21), []
    while len(at) < 30:
        size, x, y = len(at) % 3, rng.uniform(60, 1220), rng.uniform(60, 660)
        if math.hypot(x - 640, y - 360) > 110 and all(math.hypot(x - a, y - b) > 88 for _s, a, b in at):
            at.append((size, x, y))
    g = _open(engine, wave=wave, rocks=at, draw=True)
    g.view.show_hud = False
    engine.step(1, 1 / 480)
    full = _picture(engine)
    rocks, g.rocks, g.alive, g.respawn_t = g.rocks, [], False, 9.0
    g.wave_state = "waiting"
    engine.step(1, 1 / 480)
    empty = _picture(engine)
    gap = np.abs(full - empty).max(axis=2)
    ux, uy = g.view.ui_size
    for r in rocks:
        u, v = g.view.screen(r.x, r.y)
        px, py, half = u / ux * SIZE[0], v / uy * SIZE[1], max(3, int(r.r * 0.7 * SIZE[1] / HEIGHT))
        patch = gap[int(py) - half:int(py) + half + 1, int(px) - half:int(px) + half + 1]
        assert (patch > 24).mean() > 0.4 and np.percentile(patch, 95) > 90, (r.size, r.x, r.y)
    u, v = g.view.screen(640, 360)
    ship = gap[int(v / uy * SIZE[1]) - 6:int(v / uy * SIZE[1]) + 7, int(u / ux * SIZE[0]) - 6:int(u / ux * SIZE[0]) + 7]
    assert ship.max() > 90


def test_a_place_is_dressed_for_and_everything_is_drawn(engine):
    """Rocks and edges of light change with the place; a wave with everything on the field draws without an error."""
    g = _open(engine, wave=8, draw=True)
    cast = g.view.kit.stock[0]
    g.saucers = [ad.Saucer(True, True, 200.0, random.Random(1)), ad.Saucer(False, False, 500.0, random.Random(2))]
    g.saucers[0].x, g.saucers[1].x = 5.0, 900.0
    for s in g.saucers:
        s.t = 1.0
    g.ebullets, g.bullets, g.thrusting = [[300.0, 300.0, 10.0, 0.0, 1.0]], [[2.0, 400.0, 800.0, 0.0, 1.0]], True
    for kind in ("lost", "jump"):
        g.view.event(kind, x=640.0, y=2.0)
    g.view.event("wreck", saucer=g.saucers[1])
    engine.step(2)
    assert cast.look is art3d.LOOKS["forge"] and cast.rocks is g.view.kit.rocks("forge") and cast.mats["paint"].rim == cast.look.rim
    assert isinstance(cast.rocks, rocks3d.Rocks) and engine.engine.gfx.ctx.error == "GL_NO_ERROR"
    assert g.view.r.stats["drawn"] < 90 and len(g.view.r.lights) <= 64
