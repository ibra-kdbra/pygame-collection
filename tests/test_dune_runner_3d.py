"""Dune Runner on the engine: the classic frame mapped to metres, the desert drawn where the game tests things,
sinkholes cut into the run, the day moving through its skies, and the game played in the engine window."""

import datetime
import random

import numpy as np
import pygame
import pytest

from arcadium.games.base import by_id
from arcadium.games.dune_runner import art3d
from arcadium.games.dune_runner import game as dr
from arcadium.games.dune_runner.hud3d import time_of_day


def _classic(app):
    app.launch(by_id("dune_runner"), None)
    app.step(2)
    return app.current_game


# ---------------------------------------------------------------- the classic window (no GPU needed)
def test_classic_window_keeps_its_layers_and_shows_real_speeds(app):
    g = _classic(app)
    assert not getattr(g, "native", False) and g.view is None
    g.started = True
    g.top_speed = 1140.0
    shown = {}
    g.game_over = lambda score, **kw: shown.update(kw)
    g._crash(dr.Obstacle("spire_s", dr.FOX_X))
    assert dict(shown["stats"])["Top speed"] == "41 km/h"          # 11.4 m/s: a fox's sprint
    surf = pygame.Surface((dr.WIDTH, dr.HEIGHT))
    g.draw(surf)                                                    # the classic frame still draws


def test_hud_counts_down_to_night_and_then_to_dawn():
    assert time_of_day(0.05)[:2] == ("Dawn", "NIGHT")
    assert time_of_day(0.5) == ("Dusk", "NIGHT", pytest.approx((0.665 - 0.5) * dr.DAY_LENGTH))
    name, nxt, left = time_of_day(0.8)
    assert (name, nxt) == ("Night", "DAWN") and left == pytest.approx(0.2 * dr.DAY_LENGTH)
    assert time_of_day(0.3)[0] == "Midday"


# ---------------------------------------------------------------- the engine window (GPU)
@pytest.fixture
def engine_app():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    random.seed(99)
    try:
        a = App(headless=True, audio=False, engine=True, storage=Storage(memory=True))
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"no engine: {e}")
    if a.engine is None:
        pytest.skip("no OpenGL 4.3")
    yield a
    a.running = False


def _engine_game(app):
    app.storage.game("dune_runner")["seen_help"] = True
    app.launch(by_id("dune_runner"), None)
    app.step(2)
    g = app.current_game
    assert g.native and g.view is not None
    return g


class _Recorder:
    """Stands in for the renderer to see what the view draws."""

    def __init__(self):
        self.calls = []

    def draw_instanced(self, mesh_, material, matrices, tints=None):
        self.calls.append((mesh_, material, [np.asarray(m) for m in matrices], tints))

    def draw(self, mesh_, material, matrix=None, tint=None):
        self.calls.append((mesh_, material, [np.asarray(matrix)], [tint]))


def test_engine_window_draws_the_desert_and_its_hud(engine_app):
    g = _engine_game(engine_app)
    art = engine_app.engine.shared("dune_runner.art", art3d.Art)
    assert g.view.art is art and g.toast_corner
    engine_app.step(10)
    assert g.view.r.stats["drawn"] > 30                             # dunes, strip, buttes, sun, fox and more
    img = engine_app.engine.read()
    assert img.std() > 10


def test_the_classic_frame_maps_onto_the_run_line(engine_app):
    g = _engine_game(engine_app)
    v = g.view
    v.ui_size, v.aspect, v.view_proj = (1920.0, 1080.0), 16 / 9, None
    fx, fy = v.project(dr.FOX_X, dr.GROUND_Y)
    assert (fx, fy) == (pytest.approx(dr.FOX_X * 1.5, abs=0.5), pytest.approx(dr.GROUND_Y * 1.5, abs=0.5))
    x, y = v.project(dr.FOX_X + 100, dr.GROUND_Y - 100)              # a metre on: 150 UI pixels
    assert (x - fx, fy - y) == (pytest.approx(150, abs=0.5), pytest.approx(150, abs=0.5))
    v.ui_size, v.aspect, v.view_proj = (1440.0, 1080.0), 4 / 3, None
    assert v.project(dr.FOX_X, dr.GROUND_Y)[0] == pytest.approx(1440 * dr.FOX_X / 1280, abs=0.5)


def test_obstacles_stand_where_the_game_tests_them(engine_app):
    g = _engine_game(engine_app)
    v = g.view
    spire, cactus = dr.Obstacle("spire_t", 700), dr.Obstacle("cactus_a", 900)
    drone, skimmer = dr.Obstacle("drone_mid", 1000), dr.Obstacle("drone_low", 520)
    g.obstacles = [spire, cactus, drone, skimmer]
    rec = _Recorder()
    v._obstacles(rec)
    placed = {}
    for mesh_, _mat, ms, _t in rec.calls:
        for kind, m in v.art.obstacles.items():
            if mesh_ is m:
                placed.setdefault(kind, []).extend(ms)
    assert placed["spire_t"][0][0, 3] == pytest.approx((spire.x + spire.w / 2 - dr.FOX_X) / 100)
    assert placed["cactus_a"][0][0, 3] == pytest.approx((cactus.x + cactus.w / 2 - dr.FOX_X) / 100)
    # each drone's hull spans its hit box, bob included
    for o in (drone, skimmer):
        hull = v.art.drones[o.kind == "drone_low"]["hull"]
        m = next(ms[0] for mesh_, _mat, ms, _t in rec.calls if mesh_ is hull and
                 abs(ms[0][0, 3] - v.drone_at(o)[0]) < 1e-6)
        r = o.rect()
        assert m[0, 3] - 0.31 == pytest.approx((r.left - dr.FOX_X) / 100, abs=0.011)
        assert m[0, 3] + 0.31 == pytest.approx((r.right - dr.FOX_X) / 100, abs=0.011)
        assert m[1, 3] == pytest.approx((dr.GROUND_Y - r.centery) / 100, abs=0.011)


def test_the_fox_takes_the_pose_the_game_is_in(engine_app):
    g = _engine_game(engine_app)
    v = g.view
    g.run_clock = 9.0
    assert v.fox_pose() == ("run", 1.5, 0.0)
    g.ducking = True
    assert v.fox_pose()[0] == "duck"
    g.ducking, g.on_ground, g.vy = False, False, dr.JUMP_V
    kind, _stride, vy = v.fox_pose()
    assert kind == "jump" and vy == pytest.approx(8.8)


def test_a_sinkhole_is_cut_into_the_run_where_it_lies(engine_app):
    g = _engine_game(engine_app)
    v = g.view
    g.started = True
    g.cooldown = 1e9                                                # nothing else comes
    pit = dr.Obstacle("pit", 1100, 320)
    g.obstacles = [pit]
    engine_app.step(2)
    (left, right, w, key), = v._holes()
    assert w == 320 and right - left == pytest.approx(3.2)
    assert any(a == pytest.approx(left - art3d.PIT_MARGIN) for a, _b in v.strip[2])
    assert key in v.pits and v.pits[key][1] == pytest.approx((left + right) / 2)
    strip = v.strip
    for _ in range(20):                                             # it stays put in the world as it slides by,
        engine_app.step(3)                                          # and the strip is not built again for it
        if pit in g.obstacles:
            assert v._holes()[0][0] == left and v.strip is strip
    g.obstacles = []
    engine_app.step(2)
    assert not v.pits and v.strip[2] == ()


def test_the_strip_follows_the_run(engine_app):
    g = _engine_game(engine_app)
    v = g.view
    engine_app.step(2)
    first = v.strip[1]
    g.dist += 200 * 100.0                                           # 200 m further on
    engine_app.step(2)
    assert v.strip[1] > first and v.strip[1] < v.dist < v.strip[1] + art3d_span()


def art3d_span():
    from arcadium.games.dune_runner.view3d import STRIP_SPAN

    return STRIP_SPAN


def test_the_day_blends_the_skies_and_moves_the_light(engine_app):
    g = _engine_game(engine_app)
    v = g.view
    for phase in (0.1, 0.4, 0.62, 0.9):
        g.phase, g.phase_offset = phase, 0.0
        engine_app.step(1)
        a, b, f = art3d.look_at(phase)
        env = v.env
        assert env.a is v.skies[art3d.LOOKS.index(a)] and env.b is v.skies[art3d.LOOKS.index(b)]
        assert env.mix == pytest.approx(f, abs=0.02)
        assert np.allclose(env.sun, art3d.light_at(g.sky_phase)[0], atol=0.02) and not env.sun_disc
    g.phase = 0.75
    engine_app.step(1)
    assert v.env.stars > 1.0 and art3d.light_at(g.sky_phase)[2]       # stars, and the moon lights the night
    g.phase_offset = 0.5                                             # Nightfall swaps day and night
    engine_app.step(1)
    assert v.env.stars < 0.1


def test_pointer_zones_read_ui_pixels_in_the_engine_window(engine_app):
    g = _engine_game(engine_app)
    h = g.view_size[1]
    for y, duck in ((dr.ZONE_Y / dr.HEIGHT * h + 40, True), (dr.ZONE_Y / dr.HEIGHT * h - 80, False)):
        g.press_zone = None
        g.input.mouse_pos = (900, y)
        g.input.clicked = lambda b: b == 1
        g.input.mouse_down = lambda b: b == 1
        jump, _held, ducked = g._read_input()
        assert (ducked, jump) == (duck, not duck)


def test_a_crash_reaches_the_results_and_restart_keeps_the_shared_art(engine_app):
    from arcadium.hub.routes import role

    g = _engine_game(engine_app)
    art = engine_app.engine.shared("dune_runner.art", art3d.Art)
    g.started = True
    g.cooldown = 1e9
    g.obstacles = [dr.Obstacle("spire_t", dr.FOX_X - 10)]
    engine_app.step(3)
    assert g.dead
    for _ in range(240):
        engine_app.step(1)
        if role(engine_app.top) == "results":
            break
    assert role(engine_app.top) == "results"
    view = g.view
    g.restart()
    engine_app.step(2)
    g2 = engine_app.current_game
    assert g2 is not g and g2.view.art is art and view.strip is None and not view.pits
    engine_app.engine.release()                                     # the window closing frees the shared skies
    assert not g2.view.skies


def test_falling_into_a_sinkhole_drops_the_fox_into_it(engine_app):
    g = _engine_game(engine_app)
    g.started = True
    g.cooldown = 1e9
    g.obstacles = [dr.Obstacle("pit", dr.FOX_X - 60, 240)]
    engine_app.step(12)
    assert g.dead and g.pit_death
    engine_app.step(20)
    rec = _Recorder()
    a, b, f, _light = g.view.day()
    g.view._fox(rec, a, b, f)
    lowest = min(ms[0][1, 3] for _m, _mat, ms, _t in rec.calls)
    assert lowest < -0.2                                             # down in the hole, below the sand


def test_both_windows_draw_the_same_random_numbers(engine_app, app):
    """A daily challenge must play the same in the classic and the engine window."""
    from arcadium.core.progress import DailyChallenge

    day = DailyChallenge(datetime.date(2031, 3, 4), "dune_runner", None, 7)
    snaps = []
    for a in (app, engine_app):
        a.launch(by_id("dune_runner"), None, daily=day)
        g = a.current_game
        g.cheats["immortal"] = True                                  # run through everything for two minutes
        g.started = True
        for i in range(7200):
            g.update(1 / 60)
            if a is engine_app and i % 30 == 0:
                a.engine.compose([g])                                # and draw now and then (draws only)
        snaps.append(([(o.kind, round(o.x, 3), o.w) for o in g.obstacles], round(g.dist, 3), random.random()))
    assert snaps[0] == snaps[1]
