"""Paddle Duel in the engine window: the same match as in the classic one, played with any device in four rooms, with a ball that is
always where the rules have it and an interface that keeps off the court."""

import math
import random
import time
from types import SimpleNamespace

import numpy as np
import pygame
import pytest

from arcadium.config import HEIGHT, WIDTH
from arcadium.core.input import PAD_DOWN, PAD_UP
from arcadium.engine import math3d as m3
from arcadium.engine import mesh
from arcadium.engine.material import Material
from arcadium.games.base import by_id
from arcadium.games.paddle_duel import art3d, effects3d, hud3d, table3d, view3d
from arcadium.games.paddle_duel import cpu as cpus
from arcadium.games.paddle_duel import game as pd

from .conftest import close_engine

SIZE = (960, 540)
INFO = by_id("paddle_duel")
EASY, USUAL, HARD, TWO = INFO.modes
FIELD = pd.FIELD


# ---------------------------------------------------------------- somebody to play it
def _hand(g, side, good=0.42):
    """Goes to where the ball will come, a little off its middle, and now and then not far enough. By the game's state alone."""
    b = g.ball
    goal = FIELD.centery + (b.y - FIELD.centery) * 0.3
    if g.state == "play" and (b.vx < 0) == (side == 0):
        slip = math.sin(g.rally * 2.3 + g.points_played * 1.7 + side)
        goal = cpus.predict_y(b.x, b.y, b.vx, b.vy, g.paddle_x(side), FIELD.y + 10, FIELD.bottom - 10) + slip * g.ph * (good if g.rally < 9 else 0.9)
    off = goal - g.paddle_y[side]
    return 0.0 if abs(off) < 9 else math.copysign(min(1.0, abs(off) / 24), off)


def _hands(g):
    return lambda: (0.3 if g.state == "idle" else _hand(g, 0), _hand(g, 1) if g.two_players else 0.0)


def _same_dice(g, seed=21):
    """A new match draws other cards every time, on purpose. Not here: a test that depends on luck fails when nobody is looking."""
    g.dice.seed(seed)
    g.serve_dir = g.dice.choice((-1, 1))
    g._ear.seed(seed)


def _key(app, key, down=True):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN if down else pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))


def _move(pos):
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(9, 9), buttons=(0, 0, 0), touch=False))


def _button(pos, down=True):
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN if down else pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=False))


def _finger(kind, fid, across, down):
    pygame.event.post(pygame.event.Event(kind, finger_id=fid, touch_id=1, x=across, y=down, dx=0.0, dy=0.0, pressure=1.0))


# ---------------------------------------------------------------- the rules, in both windows
@pytest.mark.parametrize("mode", INFO.modes)
def test_the_classic_window_still_draws_itself(app, monkeypatch, mode):
    app.launch(INFO, mode)
    g = app.current_game
    assert g.view is None and not getattr(g, "native", False) and g.particles.limit > 0
    _same_dice(g)
    monkeypatch.setattr(g, "_keyboard_axes", _hands(g))
    lit, burst = [], g.particles.burst
    monkeypatch.setattr(g.particles, "burst", lambda *a, **k: (lit.append(1), burst(*a, **k)))
    for _ in range(3000):
        app.step(1)
        if g.points_played:
            break
    assert g.best_rally > 0 and g.points_played == 1 and lit == [1]
    g.draw(pygame.Surface((WIDTH, HEIGHT)))


def test_a_mouse_that_only_passes_by_starts_nothing(app):
    """It moves your paddle, but the match begins when somebody presses."""
    app.launch(INFO, USUAL)
    g = app.current_game
    app.step(2)
    _move((300, 250))
    app.step(1)
    _move((310, 240))
    app.step(40)
    assert g.state == "idle" and abs(g.paddle_y[0] - g.input.mouse_pos[1]) < 3 and g.paddle_y[0] < 380
    _button((310, 240))
    app.step(2)
    assert g.state == "serve"
    _button((310, 240), False)
    app.step(1)


def test_a_finger_keeps_the_paddle_it_took_hold_of(app):
    """Two people at one screen, who both forget where the middle is."""
    app.launch(INFO, TWO)
    g = app.current_game
    app.step(2)
    _finger(pygame.FINGERDOWN, 1, 0.2, 0.3)
    _finger(pygame.FINGERDOWN, 2, 0.8, 0.7)
    app.step(40)
    assert g.state == "serve" and g.finger_side == {1: 0, 2: 1}
    a, b = g.paddle_y
    assert abs(a - 0.3 * HEIGHT) < 4 and abs(b - 0.7 * HEIGHT) < 4
    _finger(pygame.FINGERMOTION, 1, 0.65, 0.6)
    app.step(40)
    assert abs(g.paddle_y[0] - 0.6 * HEIGHT) < 4 and abs(g.paddle_y[1] - b) < 1
    g.input.touches.pop(1)                                        # lifted while something else had the screen
    _finger(pygame.FINGERUP, 2, 0.8, 0.7)
    app.step(2)
    assert not g.fingers
    _finger(pygame.FINGERDOWN, 1, 0.9, 0.5)                       # the same finger again, and this time over there
    app.step(40)
    assert g.finger_side == {1: 1} and abs(g.paddle_y[1] - 0.5 * HEIGHT) < 4
    _finger(pygame.FINGERUP, 1, 0.9, 0.5)
    app.step(1)


def test_a_dragging_mouse_keeps_its_paddle_as_well(app):
    app.launch(INFO, TWO)
    g = app.current_game
    app.step(2)
    _button((900, 300))
    app.step(1)
    _move((200, 500))
    app.step(40)
    assert abs(g.paddle_y[1] - g.input.mouse_pos[1]) < 4 and g.paddle_y[0] == FIELD.centery
    _button((200, 500), False)
    app.step(2)
    _button((200, 300))
    app.step(40)
    assert abs(g.paddle_y[0] - g.input.mouse_pos[1]) < 4
    _button((200, 300), False)
    app.step(1)


@pytest.mark.parametrize("fps", [30, 60, 144])
def test_a_paddle_stops_under_the_pointer_and_never_swings_past_it(app, fps):
    app.launch(INFO, USUAL)
    g = app.current_game
    for way in (6.0, 45.0, 200.0, -380.0):
        start = 390.0 if way > 0 and way < 200 else 200.0 if way > 0 else 590.0
        g.paddle_y[0], g.paddle_vy[0], g.target_y[0] = start, 0.0, start + way
        went = []
        for _ in range(round(0.5 * fps)):
            g._move_paddles(1 / fps, (0.0, 0.0))
            went.append((g.paddle_y[0] - start) / way)
        assert max(went) * abs(way) < abs(way) + 1.5 and abs(went[-1] - 1) * abs(way) < 1.0, (way, fps)
        assert all(b >= a - 1e-6 for a, b in zip(went, went[1:], strict=False)) or max(went) * abs(way) - abs(way) < 1.5


def test_both_the_stick_and_the_cross_of_a_pad_move_you_and_never_twice_as_fast(app):
    app.launch(INFO, USUAL)
    g = app.current_game
    inp = g.input
    for button, way in ((PAD_UP, -1.0), (PAD_DOWN, 1.0)):
        inp.held_pad.add(button)
        assert g._keyboard_axes() == (way, 0.0)
        inp.held_pad.discard(button)
    inp.axes[1] = 0.9
    inp.held_keys.add(pygame.K_s)
    assert g._keyboard_axes() == (1.0, 0.0)
    inp.held_keys.discard(pygame.K_s)
    inp.held_keys.add(pygame.K_w)
    assert g._keyboard_axes()[0] == pytest.approx(-0.1)
    inp.release_all()
    assert g._keyboard_axes() == (0.0, 0.0)


# ---------------------------------------------------------------- where a lost ball goes
def test_a_lost_ball_lies_in_the_trough_until_it_is_thrown_back(monkeypatch):
    """However fast it went and wherever it went over the edge: it stays between the end rail, the side rails and the court."""
    rng = random.Random(5)
    for i in range(60):
        f, s = effects3d.Flight(), rng.choice((-1, 1))
        speed, way = rng.uniform(1.1, 3.75), rng.uniform(-1.05, 1.05)
        z = rng.uniform(-0.66, 0.66)
        f.lose(s * 1.45, z, s * speed * math.cos(way), speed * math.sin(way))
        fps, low = rng.choice((30, 60, 144)), 9.0
        for _ in range(round(pd.GOAL_PAUSE * fps)):
            f.step(1 / fps)
            x, y, z = f.at
            assert art3d.HALF[0] * 0.5 < s * x <= art3d.HALF[0] + art3d.END - art3d.BALL + 1e-6
            assert abs(z) <= art3d.HALF[1] - art3d.BALL + 1e-6 and y >= effects3d.TROUGH - 1e-9
            assert y >= art3d.BALL - 1e-3 or s * x >= art3d.HALF[0] - 1e-6, "it never sinks into the court"
            low = min(low, y)
        assert low == pytest.approx(effects3d.TROUGH, abs=1e-6) and f.at[1] < 0, i
        f.throw()
        last, high, n, there = f.at.copy(), 0.0, 0, 0
        while f.at is not None:
            f.step(1 / fps)
            n += 1
            there = there or n * f.landed
            if f.at is not None:
                assert math.dist(f.at, last) < 0.35 * 30 / min(fps, 30)
                last, high = f.at.copy(), max(high, f.at[1])
        assert math.hypot(last[0], last[2]) < 0.12 * 60 / fps + 0.02 and high > 0.25
        assert 0 < there < n and there / fps < pd.SERVE_QUICK - 0.5  # long before it is served again,
        assert n / fps < pd.SERVE_QUICK - 0.4                        # and it has done with hopping as well


def test_nothing_flies_without_particles_and_the_flash_still_comes():
    few, many = effects3d.Effects(amount=0.0), effects3d.Effects(amount=1.0)
    for fx in (few, many):
        fx.hit(200.0, 300.0, 0, 0.7)
        fx.wall(600.0, FIELD.y)
        fx.goal(1225.0, 400.0, 900.0, 100.0, 0)
        assert len(fx.lamps()) == 2 and fx.flight.at is not None
        assert all(lamp.above == art3d.UNDER and not lamp.shadows for lamp in fx.lamps())
    assert len(few.pool.alive) == 0 and len(many.pool.alive) > 60
    for _ in range(90):
        many.update(1 / 60)
    assert not many.lamps() and len(many.pool.alive) == 0


# ---------------------------------------------------------------- one piece for all that stands still
def test_what_stands_still_is_joined_and_loses_nothing():
    """One piece for each material, and one more that nobody sees and that casts all their shadows."""
    wood, brass, air = Material("wood", base_color=(90, 40, 20)), Material("brass", metallic=1.0), Material("light", casts_shadow=False)
    blind = Material("blind", shadow_only=True)
    box, plate = mesh.box(1, 1, 1), mesh.plane(2, 2)
    parts = [(box, wood, m3.translate(1, 0, 0)), (box, brass, m3.identity()), (box, wood, m3.scale(2)), (plate, air, m3.identity()), (box, blind, m3.translate(0, 3, 0))]
    made = table3d.together(parts)
    count = {m.name: len(data.indices) for data, m in made}
    n = len(box.indices)
    assert count == {"wood": 2 * n, "brass": n, "light": len(plate.indices), "shadows": 4 * n}
    for _data, m in made:
        assert m.casts_shadow == (m.name == "shadows") and m.shadow_only == (m.name == "shadows")
    assert made[-1][1].name == "shadows"
    lo, hi = (f(made[0][0].positions, axis=0) for f in (np.min, np.max))
    assert np.allclose(lo, (-1, -1, -1)) and np.allclose(hi, (1.5, 1, 1))


# ---------------------------------------------------------------- what is said
def test_everybody_is_called_by_name(app):
    words = {}
    for mode in INFO.modes:
        app.launch(INFO, mode)
        g = app.current_game
        words[mode] = [hud3d.scored(g, side, match) for match in (False, True) for side in (0, 1)]
    assert words[USUAL] == ["Your point", "Point to the Croupier", "You win the match", "The Croupier wins the match"]
    assert words[TWO] == ["Point to Player 1", "Point to Player 2", "Player 1 wins the match", "Player 2 wins the match"]
    assert "the Bellboy" in words[EASY][1] and "The Maestro" in words[HARD][3]


# ---------------------------------------------------------------- the engine window (GPU)
@pytest.fixture(scope="module")
def engine():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    mp = pytest.MonkeyPatch()
    env = art3d.environment
    mp.setattr(art3d, "environment", lambda ctx, key, samples=16: env(ctx, key, samples))
    mp.setattr(view3d, "KEPT", 4)                                 # (the tests go to and fro between all four rooms)
    try:
        a = App(headless=True, audio=False, engine=True, window_size=SIZE, storage=Storage(memory=True))
    except Exception as e:  # noqa: BLE001
        mp.undo()
        pytest.skip(f"no OpenGL here: {e}")
    if a.engine is None:
        mp.undo()
        pytest.skip("no OpenGL here")
    a.storage.game("paddle_duel")["seen_help"] = True
    yield a
    close_engine(a)
    mp.undo()


def _open(app, mode=USUAL, scores=(0, 0), rally=0, ball=None, pads=(390, 390), draw=False, calm=False, device="keyboard"):
    """A match that stands at ``scores``, with the ball at a place and with a speed (x, y, vx, vy), or before the first move. Unless
    ``draw``, everything but the 3D rendering itself takes place."""
    app.settings["reduced_motion"] = calm
    if app.current_game is not None:
        app.back_to_hub()
    app.input.release_all()
    app.launch(INFO, mode)
    g = app.current_game
    _same_dice(g)
    g.view.shoot = lambda *_a: None
    g.input.last_device = device
    app.step(16, 1 / 30)                                          # until the window has faded in
    assert g.state == "idle" and g.view.loaded
    g.scores, g.rally, g.paddle_y = list(scores), rally, [float(y) for y in pads]
    if ball is not None:
        g.state = "play"
        g.ball.x, g.ball.y, g.ball.vx, g.ball.vy = (float(v) for v in ball)
    app.toasts.items.clear()
    if draw:
        del g.view.shoot
        app.step(1, 1 / 480)
    return g


def _picture(app):
    return np.asarray(app.engine.read())[..., :3].astype(float)


def _state(g):
    b = g.ball
    return (g.state, tuple(g.scores), g.rally, g.best_rally, round(g.top_speed, 6), b.x, b.y, b.vx, b.vy, b.spin, *g.paddle_y, g.ph, g.serve_dir)


@pytest.mark.parametrize("mode", INFO.modes)
def test_both_windows_play_the_same_match(app, engine, monkeypatch, mode):
    """The same hands get the same match, step by step, to the last bit: serves, the opponent's mistakes, points."""
    runs = []
    for a in (app, engine):
        a.settings["reduced_motion"] = False
        a.launch(INFO, mode)
        g = a.current_game
        _same_dice(g)
        monkeypatch.setattr(g, "_keyboard_axes", _hands(g))
        if a is engine:
            g.view.shoot = lambda *_a: None
        else:
            monkeypatch.setattr(g, "draw", lambda _s: None)
        seen = []
        for _ in range(500):
            a.step(6)
            if a.top is not g:
                break
            seen.append(_state(g))
        runs.append(seen)
    assert runs[0] == runs[1]
    last = runs[0][-1]
    assert sum(last[1]) >= 2 and last[3] >= 4 and len(runs[0]) > 200                # it was a real match


def test_the_view_never_touches_the_games_chance(engine):
    g = _open(engine, ball=(500, 300, 700, 100), draw=True)
    v = g.view
    random.seed(9)
    np.random.seed(9)
    want = random.random(), np.random.random()
    random.seed(9)
    np.random.seed(9)
    dice = g.dice.getstate()
    v.event("hit", x=132.0, y=300.0, side=0, hard=0.8)
    v.event("wall", x=500.0, y=float(FIELD.y))
    v.event("goal", x=1225.0, y=300.0, vx=800.0, vy=100.0, scorer=0)
    v.event("serve")
    v.event("launch", side=1)
    v.event("won", winner=0)
    for _ in range(3):
        v.draw(engine.engine.gfx)
    assert (random.random(), np.random.random()) == want and g.dice.getstate() == dice
    engine.back_to_hub()


@pytest.mark.parametrize(("mode", "winner"), [(EASY, 0), (USUAL, 1), (HARD, 0), (TWO, 1)])
def test_a_match_from_the_first_key_to_the_results(engine, monkeypatch, mode, winner):
    """Everything is drawn on the way, and the result is kept."""
    g = _open(engine, mode)
    _key(engine, pygame.K_SPACE)
    engine.step(2)
    _key(engine, pygame.K_SPACE, False)
    engine.step(2)
    assert g.state == "serve"
    g.scores = [6, 6]
    over, how = g.game_over, []
    g.game_over = lambda *a, **k: (how.append(k), over(*a, **k))
    monkeypatch.setattr(g, "_keyboard_axes", lambda: (0.0, 0.0))
    if g.cpu:
        g.cpu.update = lambda *_a, **_k: 0.0
    told, event = [], g.view.event
    g.view.event = lambda kind, **kw: (told.append(kind), event(kind, **kw))
    for i in range(3000):
        if engine.top is not g:
            break
        if g.state == "play" and g.rally == 0 and abs(g.ball.vx) < 1000:           # past somebody
            g.ball.x, g.ball.y, g.ball.vx, g.ball.vy = FIELD.centerx, 200.0, 1000.0 if winner == 0 else -1000.0, 0.0
        if i % 40 == 0:                                           # (a frame every so often is enough for a slow computer)
            g.view.__dict__.pop("shoot", None)
        engine.step(1)
        g.view.shoot = lambda *_a: None
    assert engine.top is not g and g.over and g.scores[winner] == 7 and g.winner == winner
    assert told == ["launch", "goal", "won"]
    assert how[0]["won"] == (winner == 0 or g.two_players)
    assert engine.engine.ctx.error == "GL_NO_ERROR"
    engine.back_to_hub()


# ---------------------------------------------------------------- hands
def _spot(g, x, y):
    """The window pixel that shows this place on the court."""
    u, v = g.view.screen(x, y)
    return round(u / g.view.ui_size[0] * SIZE[0]), round(v / g.view.ui_size[1] * SIZE[1])


def test_your_paddle_comes_to_the_place_under_the_pointer(engine):
    g = _open(engine, device="mouse")
    for x, y in ((300, 200), (900, 600), (640, 390), (1150, 260), (90, 500)):
        _move(_spot(g, x, y))
        engine.step(40)
        assert abs(g.paddle_y[0] - y) < 5 and g.state == "idle", (x, y)
    g.shake.add(1.0)                                              # a shake moves the picture and not your hand
    before = g.view.aim((700.0, 600.0))
    engine.step(1)
    assert g.shake.offset != (0, 0) and g.view.aim((700.0, 600.0)) == before
    pos = _spot(g, 300, 200)
    _button(pos)
    engine.step(2)
    assert g.state == "serve"
    _button(pos, False)
    engine.step(1)


def test_two_people_at_one_touch_screen(engine):
    """In the window's own coordinates, on a court that is seen at an angle: near the far edge its middle is not the window's."""
    g = _open(engine, TWO, device="touch")
    ui = g.view.ui_size

    def finger(kind, fid, x, y):
        u, v = g.view.screen(x, y)
        _finger(kind, fid, u / ui[0], v / ui[1])

    finger(pygame.FINGERDOWN, 1, 600, 180)
    finger(pygame.FINGERDOWN, 2, 690, 560)
    engine.step(45)
    assert g.state == "serve" and g.finger_side == {1: 0, 2: 1}
    assert abs(g.paddle_y[0] - 180 - 0) < 5 and abs(g.paddle_y[1] - 560) < 5
    finger(pygame.FINGERMOTION, 2, 500, 300)
    engine.step(45)
    assert abs(g.paddle_y[0] - 180) < 5 and abs(g.paddle_y[1] - 300) < 5
    finger(pygame.FINGERUP, 1, 600, 180)
    finger(pygame.FINGERUP, 2, 500, 300)
    engine.step(2)
    assert not g.fingers


@pytest.mark.parametrize("angle", [40, 47, 62])
def test_everything_follows_the_cameras_angle(engine, monkeypatch, angle):
    """``art3d.UP`` is the one place where it is set: the pointer still finds the place it shows, and the count stands over the ball."""
    monkeypatch.setattr(art3d, "UP", math.radians(angle))
    g = _open(engine)
    v = g.view
    for x, y in ((100, 130), (1180, 650), (640, 390), (300, 600)):
        back = v.aim(v.screen(x, y))
        assert abs(back[0] - x) < 0.5 and abs(back[1] - y) < 0.5
    left, right = v.screen(FIELD.x, FIELD.bottom)[0], v.screen(FIELD.right, FIELD.bottom)[0]
    assert 0 < left < right < v.ui_size[0]


# ---------------------------------------------------------------- what is drawn is what the rules say
def test_the_ball_and_the_paddles_are_drawn_where_the_rules_have_them(engine):
    g = _open(engine, ball=(900, 250, 700, 200), pads=(200, 560))
    v, seen = g.view, {}
    table = v.kit.table(v.key)
    ball, paddle = table.draw_ball, table.draw_paddle
    table.draw_ball = lambda r, at, *a: (seen.__setitem__("ball", at), ball(r, at, *a))
    table.draw_paddle = lambda r, side, z, *a: (seen.__setitem__(side, (z, a[0])), paddle(r, side, z, *a))
    try:
        for _ in range(3):
            engine.step(1)
            v.__class__.shoot(v, engine.engine.gfx)
            assert np.allclose(seen["ball"], (*art3d.on_table(g.ball.x, g.ball.y)[:1], art3d.BALL, art3d.on_table(g.ball.x, g.ball.y)[1]))
            for side in (0, 1):
                assert np.allclose(seen[side], (art3d.on_table(0, g.paddle_y[side])[1], g.ph / art3d.PX))
    finally:
        del table.draw_ball, table.draw_paddle


def test_a_point_from_the_edge_to_the_next_serve(engine, monkeypatch):
    """It runs on where it went over, lies in the trough while it is said whose point it was, and is back in the middle in time."""
    g = _open(engine, scores=(2, 3), rally=6, ball=(1150, 430, 900, 200), pads=(400, 200))
    monkeypatch.setattr(g, "_keyboard_axes", lambda: (0.0, 0.0))
    g.cpu.update = lambda *_a, **_k: 0.0
    v, way = g.view, []
    for _ in range(170):
        engine.step(1)
        way.append((g.state, *v.sight.ball(g)[0], None if v.hud.news is None else v.hud.news[0]))
        if way[-1][0] == "play" and len(way) > 60:
            break
    states = [w[0] for w in way]
    assert states == sorted(states, key=("play", "goal", "serve").index) or states[-1] == "play"
    lost = [w for w in way if w[0] == "goal"]
    assert all(w[4] == "Your point" for w in lost) and lost[-1][2] < 0 < lost[-1][1] - art3d.HALF[0]
    steps = [math.dist(a[1:4], b[1:4]) for a, b in zip(way, way[1:], strict=False)]
    assert max(steps) < 0.07                                      # it never jumps
    served = [w for w in way if w[0] == "serve"]
    assert np.allclose(served[len(served) * 2 // 3][1:4], (0.0, art3d.BALL, 0.0))


def test_with_less_motion_neither_the_picture_nor_the_cat_moves(engine):
    g = _open(engine, scores=(2, 5), calm=True, ball=(1150, 430, 900, 200), pads=(400, 200))
    g.cpu.update = lambda *_a, **_k: 0.0
    v, cams, clocks = g.view, [], []
    real = view3d.compose
    view3d.compose = lambda r, place, blaze, bits, g_, sight, cam, clock: (cams.append(cam.position), clocks.append(clock))
    try:
        for _ in range(60):
            engine.step(1)
            g.shake.add(0.5)
            v.__class__.shoot(v, engine.engine.gfx)
    finally:
        view3d.compose = real
    assert len(set(cams)) == 1 and cams[0] == v.camera().position and set(clocks) == {0.0}


# ---------------------------------------------------------------- the interface keeps off the court
@pytest.mark.parametrize("size", [(1920, 1080), (1440, 1080), (1728, 1080), (2520, 1080), (3840, 1080), (720, 1080)])
@pytest.mark.parametrize("mode", [USUAL, TWO])
def test_no_plate_covers_the_court_or_another_one(engine, monkeypatch, mode, size):
    g = _open(engine, mode, scores=(6, 6), rally=14, ball=(640, 390, 500, 0))
    v = g.view
    gfx = engine.engine.gfx
    monkeypatch.setattr(type(gfx), "ui_size", size)
    v.ui_size = size
    plates = []
    real = v.hud._lacquer
    monkeypatch.setattr(v.hud, "_lacquer", lambda c, x, y, w, h, *a, **k: (plates.append(pygame.Rect(round(x), round(y), round(w), round(h))), real(c, x, y, w, h, *a, **k)))
    v.hud.rally_a, v.hud.ready_a, v.hud.t = 1.0, 0.0, 1.0
    v.hud.draw(gfx, 1 / 60)
    corners = [v.screen(x, y) for x, y in ((FIELD.x, FIELD.y), (FIELD.right, FIELD.y), (FIELD.right, FIELD.bottom), (FIELD.x, FIELD.bottom))]
    top, bottom = min(y for _x, y in corners), max(y for _x, y in corners)
    assert len(plates) == 5                                       # two corners, two match points, the rally
    screen = pygame.Rect(0, 0, *size)
    for i, p in enumerate(plates):
        assert screen.contains(p), p
        assert p.bottom < top or p.top > bottom, p
        assert not any(p.colliderect(q) for q in plates[i + 1:])
    # and before the first move: the words stand on the court, over the ball, and leave the ball and the score to be seen
    plates.clear()
    g.state, v.hud.rally_a, v.hud.ready_a = "idle", 0.0, 1.0
    v.hud.draw(gfx, 1 / 60)
    prompt = next(p for p in plates if p.y > size[1] * 0.25)
    x, y = v.screen(640, 390)
    assert prompt.top > top - 12 and prompt.bottom < y - 25 and prompt.left <= x <= prompt.right and screen.contains(prompt)
    assert all(screen.contains(p) and (p is prompt or p.bottom < top or p.top > bottom) for p in plates)


@pytest.mark.parametrize("device", ["keyboard", "mouse", "touch", "gamepad"])
def test_it_says_how_to_start_with_what_you_have_in_your_hand(engine, monkeypatch, device):
    from arcadium.engine.canvas import Canvas

    said, text = [], Canvas.text
    monkeypatch.setattr(Canvas, "text", lambda c, s, *a, **k: (said.append(s), text(c, s, *a, **k))[1])
    for mode in (USUAL, TWO):
        g = _open(engine, mode, device=device)
        g.input.last_device = device
        said.clear()
        engine.step(1)
        start = {"keyboard": "Press any key to start", "mouse": "Click to start", "touch": "Touch to start", "gamepad": "Press any button to start"}[device]
        assert start in said
        assert ("Player 2" in said) == (mode == TWO)
    g.input.last_device = "keyboard"


# ---------------------------------------------------------------- the room is made while you wait
def test_nothing_begins_before_the_table_is_laid(engine, monkeypatch):
    late, ready = [True], view3d.Kit.get_ready
    monkeypatch.setattr(view3d.Kit, "get_ready", lambda kit, key, s: False if late[0] else ready(kit, key, s))
    engine.back_to_hub()
    engine.launch(INFO, USUAL)
    g = engine.current_game
    g.view.shoot = lambda *_a: None
    _key(engine, pygame.K_SPACE)
    engine.step(50)
    _key(engine, pygame.K_SPACE, False)
    engine.step(2)
    assert not g.view.loaded and g.state == "idle" and g.play_time == 0.0 and g.view.hud.waited > 0.5
    late[0] = False
    engine.step(3)
    assert g.view.loaded and g.state == "idle"
    _key(engine, pygame.K_SPACE)
    engine.step(1)
    assert g.state == "serve"
    _key(engine, pygame.K_SPACE, False)
    engine.step(1)


def test_a_room_is_made_beside_the_window_and_the_last_two_are_kept(engine, monkeypatch):
    """No call holds the window up for long, whatever is still being made: that is what the threads are for."""
    monkeypatch.setattr(view3d, "KEPT", 2)
    kit = view3d.Kit(SimpleNamespace(ctx=engine.engine.ctx, headless=False))
    try:
        slow = []

        def wait(key):
            for _ in range(4000):
                t = time.perf_counter()
                done = kit.get_ready(key, 0.004)
                slow.append(time.perf_counter() - t)
                if done:
                    return True
                time.sleep(0.004)
            return False

        assert not kit.get_ready("salon", 0.004)
        for key in ("salon", "terrace"):
            t = time.perf_counter()
            kit.want(key)
            assert time.perf_counter() - t < 0.1
            assert wait(key)
        assert len(slow) > 20 and np.median(slow) < 0.02
        assert all(p.uploaded for key in ("salon", "terrace") for p in [*kit.table(key).kept, *kit.room(key).kept, *kit.cast(key).kept])
        salon = kit.table("salon")
        kit.want("salon")
        assert kit.table("salon") is salon and kit.get_ready("salon", 0.0) and kit.rooms == ["salon", "terrace"]
        kit.want("garden")                                        # the third: the terrace has not been used for longest
        assert kit.rooms == ["garden", "salon"] and "terrace" not in kit._envs
        kit.want("midnight")                                      # and at once the next one, while the garden is still in the making
        assert kit.rooms[0] == "midnight" and "midnight" not in kit._envs
        assert wait("midnight")
        kit.want("midnight")
        assert len(kit.rooms) <= 3
    finally:
        kit.release()
    assert engine.engine.ctx.error == "GL_NO_ERROR"


# ---------------------------------------------------------------- pictures
@pytest.mark.parametrize("mode", INFO.modes)
def test_a_frame_costs_what_was_planned(engine, mode):
    """What stands still is drawn in one piece for each material, and casts its shadows as one."""
    g = _open(engine, mode, scores=(4, 5), rally=8, ball=(700, 300, 800, 200), draw=True)
    s = g.view.kit.r.stats
    assert s["drawn"] <= 115 and s["shadow_drawn"] <= 65 and s["lamp_drawn"] <= 100, s
    assert engine.engine.ctx.error == "GL_NO_ERROR"


def test_the_light_of_a_hit_lies_on_the_table_and_not_under_it(engine, monkeypatch):
    g = _open(engine, TWO, ball=(640, 600, 10, 0), draw=True)
    v = g.view
    dark = _picture(engine)
    x, y = _spot(g, 200, 560)
    u, w = art3d.on_screen(v.camera(), v.aspect, -1.72, art3d.FLOOR, 0.55)
    i, j = round(u * SIZE[0]), round(w * SIZE[1])                 # the floor beside the table's end
    lit = {}
    for under in (art3d.UNDER, -9.0):
        monkeypatch.setattr(art3d, "UNDER", under)
        v.sight.fx.clear()
        v.event("hit", x=132.0, y=560.0, side=0, hard=1.0)
        v.sight.fx.pool.clear()
        engine.step(1, 1 / 480)
        more = _picture(engine) - dark
        lit[under] = more[y - 6:y + 6, x - 6:x + 6].mean(), abs(more[j - 4:j + 5, i - 4:i + 5]).mean()
    (top, floor), (_top, through) = lit.values()
    assert top > 12 and floor < 1.5 < through, lit


def test_a_ball_in_the_trough_still_glows(engine):
    g = _open(engine, scores=(1, 0), ball=(1200, 500, 900, 0), pads=(390, 200))
    g.cpu.update = lambda *_a, **_k: 0.0
    g._keyboard_axes = lambda: (0.0, 0.0)
    for _ in range(40):
        engine.step(1)
    assert g.state == "goal"
    at = g.view.sight.ball(g)[0]
    del g.view.shoot
    engine.step(1, 1 / 480)
    img = _picture(engine)
    u, w = art3d.on_screen(g.view.camera(), g.view.aspect, *at)
    i, j = round(u * SIZE[0]), round(w * SIZE[1])
    assert img[j - 3:j + 4, i - 3:i + 4].max() > 220
    assert img[j - 3:j + 4, i - 3:i + 4].mean() > img[j - 40:j - 34, i - 60:i - 50].mean() + 60
