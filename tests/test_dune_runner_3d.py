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

from .conftest import close_engine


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
    assert time_of_day(0.5) == ("Dusk", "NIGHT", pytest.approx((0.625 - 0.5) * dr.DAY_LENGTH))
    name, nxt, left = time_of_day(0.8)
    assert (name, nxt) == ("Night", "DAWN") and left == pytest.approx(0.075 * dr.DAY_LENGTH)
    assert time_of_day(0.3)[0] == "Midday"
    assert time_of_day(0.95)[:2] == ("Dawn", "NIGHT")
    for phase in np.linspace(0.0, 1.0, 400, endpoint=False):     # each count reaches zero as the name changes
        name, _nxt, left = time_of_day(phase)
        assert time_of_day(phase + left / dr.DAY_LENGTH + 1e-4)[0] != name or left < 1e-6


# ---------------------------------------------------------------- the engine window (GPU)
@pytest.fixture
def engine_app():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    random.seed(99)
    try:
        a = App(headless=True, audio=False, engine=True, window_size=(640, 360), storage=Storage(memory=True))
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"no engine: {e}")
    if a.engine is None:
        pytest.skip("no OpenGL 4.3")
    yield a
    close_engine(a)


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


# ---------------------------------------------------------------- feel: sound, effects, motion, rumble
def test_the_loops_repeat_without_a_seam():
    from arcadium.games.dune_runner import sound

    rate = 22050
    for key, make in sound.loops().items():
        x = make(rate)
        step = np.abs(np.diff(x, axis=0)).mean(axis=0).max()
        assert np.abs(x[0] - x[-1]).max() < step * 4 + 1e-3, key
        assert 0.3 < np.abs(x).max() <= 0.55, key
    assert set(sound.SHOTS) == {"dr_step", "dr_slide", "dr_thump", "dr_sand"}


class _Ears:
    """Records what the game asks the audio and the gamepad for."""

    def __init__(self, g, monkeypatch):
        self.loops, self.plays, self.rumbles = {}, [], []
        monkeypatch.setattr(g.app.audio, "loop", lambda key, make, volume, pan=0.0: self.loops.__setitem__(
            key, (volume, pan)))
        monkeypatch.setattr(g.app.audio, "play", lambda name, volume=1.0, pitch=1.0, pan=0.0, cooldown=0.0:
                            self.plays.append((name, volume, pitch)))
        monkeypatch.setattr(g.input, "rumble", lambda low, high, ms: self.rumbles.append((low, high, ms)))

    def named(self, name):
        return [p for p in self.plays if p[0] == name]


def _running(app, speed=900.0):
    g = _classic(app)
    g.started, g.cooldown, g.speed = True, 1e9, speed
    g.t = 200.0                                                       # its target speed is near the top
    return g


def test_wind_rises_with_speed_and_the_night_brings_crickets(app, monkeypatch):
    g = _running(app, 300.0)
    ears = _Ears(g, monkeypatch)
    g.phase = 0.25
    g.update(1 / 60)
    slow = sum(v for k, (v, _p) in ears.loops.items() if k.startswith("dr_wind"))
    assert ears.loops["dr_crickets"][0] == 0.0 and ears.loops["dr_breeze"][0] > 0.1
    g.speed, g.phase = 1140.0, 0.75
    ears.loops.clear()
    g.update(1 / 60)
    fast = sum(v for k, (v, _p) in ears.loops.items() if k.startswith("dr_wind"))
    assert fast > slow * 2 and ears.loops["dr_crickets"][0] > 0.2
    assert "dr_wind2" in ears.loops                                   # the bright hiss at top speed


def test_a_drone_buzzes_louder_as_it_passes_and_pans_across(app, monkeypatch):
    g = _running(app)
    ears = _Ears(g, monkeypatch)
    drone = dr.Obstacle("drone_mid", dr.FOX_X + 900)
    g.obstacles = [drone]
    g.ducking = True
    pans, levels = [], []
    for _ in range(40):
        g.update(1 / 60)
        if "dr_rotor" in ears.loops:
            levels.append(ears.loops["dr_rotor"][0])
            pans.append(ears.loops["dr_rotor"][1])
        ears.loops.clear()
        g.ducking = True
    assert pans[0] > 0.5 and min(pans) < pans[0] and max(levels) > levels[0]


def test_footfalls_fall_twice_a_stride(app, monkeypatch):
    g = _running(app)
    ears = _Ears(g, monkeypatch)
    start = g.run_clock
    for _ in range(120):
        g.update(1 / 60)
        g.obstacles = []
    strides = (g.run_clock - start) / 6.0
    assert abs(len(ears.named("dr_step")) - 2 * strides) <= 1.5
    pitches = {p for _n, _v, p in ears.named("dr_step")}
    assert len(pitches) == 2                                          # one paw, then the other


def test_moments_are_heard_and_felt(app, monkeypatch):
    g = _running(app)
    ears = _Ears(g, monkeypatch)
    g._jump()
    assert ears.rumbles[-1][1] > 0                                    # a light buzz as it springs
    for _ in range(80):
        g.update(1 / 60)
        if g.on_ground:
            break
    thump = ears.named("dr_thump")
    assert thump and thump[-1][1] > 0.4 and ears.rumbles[-1][0] > 0.3  # a full jump lands hard
    g.input.held = lambda action: action == "down"
    g.update(1 / 60)
    g.update(1 / 60)
    assert len(ears.named("dr_slide")) == 1                           # once, as the duck begins
    g.input.held = lambda action: False
    # cleared in the air: whatever rushes by underneath whooshes
    g._jump()
    g.obstacles = [dr.Obstacle("cactus_s", dr.FOX_X - 60)]
    g.obstacles[0].x = dr.FOX_X - 30 - g.obstacles[0].w + 1
    g.update(1 / 60)
    assert ears.named("whoosh")
    # a sinkhole: sand pours after the fox, and the pad shakes long and low
    g.on_ground, g.fy, g.vy = True, dr.GROUND_Y, 0.0
    g.obstacles = [dr.Obstacle("pit", dr.FOX_X - 60, 240)]
    for _ in range(12):
        g.update(1 / 60)
    assert g.dead and ears.named("dr_sand") and ears.rumbles[-1][2] >= 500


def test_the_sounds_hold_through_the_crash_freeze(app, monkeypatch):
    g = _running(app)
    ears = _Ears(g, monkeypatch)
    g.obstacles = [dr.Obstacle("spire_t", dr.FOX_X - 10)]
    g.update(1 / 60)
    assert g.dead and g.frozen
    ears.loops.clear()
    g.update(1 / 60)
    assert "dr_breeze" in ears.loops


def test_effects_live_in_the_world_and_slide_back_with_it(engine_app):
    g = _engine_game(engine_app)
    v = g.view
    g.started, g.cooldown, g.speed = True, 1e9, 900.0
    v.fx("jump")
    fx = v.fx3d
    dust, grains = fx.dust.alive, fx.grains.alive
    assert len(dust) >= 5 and len(grains) >= 10
    x0 = fx.dust.pos[dust, 0].copy()
    fx.update(1 / 60, 0.5, 0.0)                                       # the ground slides half a metre back
    assert np.all(fx.dust.pos[dust, 0] < x0 - 0.45)
    v.fx("crash", what="drone_mid")
    assert len(fx.sparks.alive) and fx.lights()
    v.fx3d.clear()
    v.fx("crash", what="cactus_a")
    green = fx.chips.color[fx.chips.alive, 1]
    assert np.all(green > fx.chips.color[fx.chips.alive, 0])           # bits of cactus are green


def test_a_crash_knocks_the_fox_flying_and_it_comes_to_rest_feet_up(engine_app):
    g = _engine_game(engine_app)
    v = g.view
    g.started, g.cooldown = True, 1e9
    g.obstacles = [dr.Obstacle("spire_t", dr.FOX_X - 10)]
    engine_app.step(2)
    assert g.dead and v.tumble is not None and g._results_delay > 1.7       # the results wait for the tumble
    heights = []
    for _ in range(90):
        engine_app.step(1)
        heights.append(v.tumble["y"])
    t = v.tumble
    assert t["bounces"] == 2 and max(heights) > 0.3                  # up, down, a bounce, at rest
    assert abs(((t["ang"] - np.pi) + np.pi) % (2 * np.pi) - np.pi) < 0.1   # feet up
    rec = _Recorder()
    a, b, f, _l = v.day()
    v._fox(rec, a, b, f)
    parts = [(m_, mat, ms[0]) for m_, mat, ms, _t in rec.calls]
    assert v.art.fox.lowest([(p, mat, m) for p, mat, m in parts]) > -0.02   # resting on the sand, not in it
    assert v.fox_x() < -0.5                                            # knocked back, carried on by the ground


def test_landing_squashes_the_fox_and_a_new_pose_blends_in(engine_app):
    g = _engine_game(engine_app)
    v = g.view
    v.fx("land", impact=1.0)
    assert v.squash[0] > 1.0
    for _ in range(40):
        v._motion(1 / 60)
    assert abs(v.squash[0]) < 0.05                                     # settled
    rec = _Recorder()
    a, b, f, _l = v.day()
    v._fox(rec, a, b, f)                                               # running
    g.ducking = True
    v._fox(rec, a, b, f)
    assert v.blend_from is not None and v.blend_t == 0.0               # the duck blends in from the run
    v.blend_t = 0.06
    rec.calls.clear()
    v._fox(rec, a, b, f)
    half = rec.calls[0][2][0]
    v.blend_t = 1.0
    rec.calls.clear()
    v._fox(rec, a, b, f)
    assert not np.allclose(half, rec.calls[0][2][0])


def test_reduced_motion_calms_the_camera_and_the_wind(engine_app):
    g = _engine_game(engine_app)
    v = g.view
    engine_app.settings["reduced_motion"] = True
    try:
        g.started, g.speed = True, 1140.0
        g.on_ground, g.fy = False, dr.GROUND_Y - 120
        for _ in range(30):
            v._motion(1 / 60)
        assert v.lift == pytest.approx(0.0) and v.wind() == 0.0
        before = v.camera().position
        g.fy, g.on_ground = dr.GROUND_Y, True
        v.fx("crash", what="spire_s")
        g.dead = True
        g.time += 1.0
        assert v.camera().position == before
        for _ in range(90):                                          # the ground coasts on at speed,
            g.dist += g.speed / 60
            v._motion(1 / 60)
        assert v.fox_x() > -1.5                                      # but the fox stays on screen
    finally:
        engine_app.settings["reduced_motion"] = False
    g.dead, g.on_ground, g.fy = False, False, dr.GROUND_Y - 120
    for _ in range(30):
        v._motion(1 / 60)
    assert v.lift > 0.1                                                # the camera rises with a jump


# ---------------------------------------------------------------- interface: HUD, results, cover
def test_the_game_and_the_hud_agree_on_the_time_of_day():
    for phase in np.linspace(0.0, 2.0, 161):
        assert dr.time_name(phase) == time_of_day(phase)[0]


def test_results_name_what_ended_the_run_and_when(app):
    for kind, title in (("spire_t", "Wiped out"), ("cactus_a", "Wiped out"), ("drone_mid", "Zapped"),
                        ("pit", "Swallowed")):
        g = _running(app)
        g.phase = 1.55                                                # dusk of the second day
        shown = {}
        g.game_over = lambda score, _shown=shown, **kw: _shown.update(kw)
        g._crash(dr.Obstacle(kind, dr.FOX_X, 240 if kind == "pit" else 0))
        stats = dict(shown["stats"])
        assert shown["title"] == title and stats["Reached"] == "Dusk, day 2" and g.crash_kind == kind
        assert list(stats)[:4] == ["Time", "Reached", "Top speed", "Dodged"]   # the four the results show


def test_floating_text_stays_in_the_classic_window(app, engine_app):
    g = _running(app)
    g._toggle_cheat("turbo")
    g.dist, g.started = 34 * 100 + 5, True
    g.score = 101
    g._milestones()
    assert len(g.floaters.items) == 3                                 # the word, its line, and "100"
    e = _engine_game(engine_app)
    e.started, e.cooldown = True, 1e9
    e._toggle_cheat("turbo")
    e.score = 101
    e._milestones()
    assert not e.floaters.items
    hud = e.view.hud
    assert hud.banner[0] == "Turbo on" and hud.score_pop.velocity > 0


def test_the_hud_reacts_to_the_run(engine_app):
    g = _engine_game(engine_app)
    hud = g.view.hud
    g.started, g.cooldown = True, 1e9
    hud.best_at_start = 50
    g.dist = 34.0 * 60
    engine_app.step(2)
    assert hud.beat_best                                              # past the best: gold, and noted once
    g.phase = 0.373                                                   # into dusk (it begins at 0.375)
    for _ in range(200):
        engine_app.step(1)
        if hud.banner and hud.banner[0] == "Dusk":
            break
    assert hud.banner[0] == "Dusk" and hud.banner[1] == "The light turns gold"
    g.phase = 0.98                                                    # the next dawn names the day
    for _ in range(140):
        engine_app.step(1)
        if hud.banner and hud.banner[0] == "Dawn":
            break
    assert hud.banner[1] == "Day 2" and g.day == 2                    # the day turns with the dawn
    g._toggle_cheat("nightfall")                                      # the sky swings round under its banner
    for _ in range(100):
        engine_app.step(1)
    assert hud.banner is not None and hud.banner[0] == "Nightfall"
    g.obstacles = [dr.Obstacle("drone_low", dr.FOX_X - 30)]
    g.fy, g.on_ground = dr.GROUND_Y, True
    engine_app.step(40)
    assert g.dead and hud.end_age > 0.3                               # "Zapped" settles over the scene


def test_the_start_panel_and_hints_show_the_device_in_use():
    from arcadium.games.dune_runner.hud3d import control_hints, hint_key

    keys, prompt = control_hints("keyboard")
    assert keys[0] == ("Space", "Jump") and prompt == "Press Space to run"
    assert control_hints("touch")[0][0] == ("Tap above", "Jump")
    assert control_hints("gamepad")[1] == "Press A to run"
    assert hint_key("drone_mid", "keyboard") == "↓" and hint_key("pit", "gamepad") == "Hold A"
    assert hint_key("drone_low", "touch") == "Tap above"


def test_taps_ripple_where_they_land(engine_app):
    g = _engine_game(engine_app)
    hud = g.view.hud
    engine_app.step(1)
    g.press_zone, g.press_start = "jump", (600.0, 200.0, g.time)
    engine_app.step(1)
    assert hud.ripples and hud.ripples[0][0] == 600.0
    assert hud.ripples[0][1] == pytest.approx(200.0 * g.view.ui_size[1] / 720)


def test_launcher_art_is_the_rendered_cover(app, monkeypatch):
    import arcadium.games.dune_runner as pkg
    from arcadium.gfx import covers
    from arcadium.hub.home import render_thumbnail

    assert pkg.COVER.exists()
    info = by_id("dune_runner")
    art = render_thumbnail(info, (320, 180), 1.0)
    covers.CACHE.clear()
    monkeypatch.setattr(pkg, "COVER", pkg.COVER.with_name("missing.jpg"))
    drawn = render_thumbnail(info, (320, 180), 1.0)                   # without the file it falls back to the drawing
    a = pygame.surfarray.array3d(art).astype(int)
    b = pygame.surfarray.array3d(drawn).astype(int)
    assert np.abs(a - b).mean() > 10
    covers.CACHE.clear()


# ---------------------------------------------------------------- playtest: fairness, the daily course, readability
def _playtest_tool():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("dune_runner_playtest",
                                                  Path(__file__).parents[1] / "tools" / "dune_runner_playtest.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def test_reach_follows_every_choice_and_knows_what_is_impossible():
    pt = _playtest_tool()

    def through(make, speed=600.0, frames=200):
        reach = pt.Reach(dr)
        obstacles = make()
        for _ in range(frames):
            for o in obstacles:
                o.x -= speed * pt.DT
            if reach.step(*pt.boxes(obstacles)) == 0:
                return False
        return True

    assert through(lambda: [dr.Obstacle("cactus_a", 700)])                       # jump it
    assert through(lambda: [dr.Obstacle("drone_mid", 700)])                      # duck it
    assert not through(lambda: [dr.Obstacle("cactus_a", dr.FOX_X + 40)])         # on top of it: too late
    assert through(lambda: [dr.Obstacle("pit", 700, 240)])
    assert not through(lambda: [dr.Obstacle("pit", 700, 900)])                   # wider than any jump
    assert through(lambda: [dr.Obstacle("cactus_a", 700), dr.Obstacle("drone_mid", 690)])      # over them both
    wall = dr.Obstacle("cactus_a", 700)
    pillar = type("Wall", (), dict(kind="wall", x=700.0, w=40,
                                   rects=lambda o: [pygame.Rect(int(o.x), dr.GROUND_Y - 160, 40, 160)]))
    assert not through(lambda: [wall, pillar()])                                 # taller than the highest jump


def test_generated_runs_are_passable():
    pt = _playtest_tool()
    for job in ((3, 45.0, False), (4, 45.0, True)):
        got = pt.passable_run(job)
        assert got["ok"], got
        assert sum(got["met"].values()) > 12


def test_a_daily_course_is_the_same_whoever_runs_it():
    pt = _playtest_tool()
    for day in (0, 1, 2):
        first = pt.daily_run(("expert", 0.0, 60, day, 75.0))
        assert len(first) > 30
        for job in (("novice", 3.0, 60), ("average", 1.0, 144), ("average", 0.0, 30)):
            other = pt.daily_run((*job, day, 75.0))
            n = min(len(first), len(other))
            assert abs(len(first) - len(other)) <= 1 and first[:n] == other[:n]


def test_the_course_is_decided_on_its_own_clock_not_the_frames(app):
    """Kinds, places and widths come out the same at any frame rate, thresholds included."""
    def course(seed, fps):
        g = _classic(app)
        g.course_seed, g.cheats["immortal"], g.started = seed, True, True
        g._read_input = lambda: (False, False, False)
        g.cooldown = 570.0
        g._advance(570.0)
        got, spawn = [], g._spawn

        def spawned():
            assert abs(g.course_t - g.t) < 0.1           # due when the run gets there
            spawn()
            o = g.obstacles[-1]
            got.append((o.kind, o.w, round(o.phase, 9)))

        g._spawn = spawned
        while g.t < 45.0:
            g.update(1 / fps)
        return got

    for seed in (5000015, 7, 8, 9, 10):                  # the first one used to part ways at its eighth obstacle
        want = course(seed, 60)
        for fps in (30, 144):
            got = course(seed, fps)
            n = min(len(want), len(got))
            assert n > 18 and got[:n] == want[:n]


def test_the_run_opens_with_low_rocks_and_the_course_keeps_its_own_random_numbers(app):
    g = _classic(app)
    g.t = 5.0
    state = random.getstate()
    seen = set()
    for _ in range(60):
        g._spawn()
        seen.add(g.obstacles[-1].kind)
    assert seen <= {"spire_s", "cactus_s"}
    assert random.getstate() == state


def test_hit_boxes_leave_out_the_air_between_and_beside_the_rocks():
    for kind, parts in dr.SHAPES.items():
        o = dr.Obstacle(kind, 500.0)
        whole = o.rect().inflate(2, 2)
        assert all(whole.contains(r) for r in o.rects()), kind                   # never more than before
        assert min(low for _a, _b, low, _top in parts) == 0
    pair = dr.Obstacle("spire_2", 500.0)
    over_the_short_one = pygame.Rect(500, dr.GROUND_Y - 58, 30, 12)
    assert over_the_short_one.colliderect(pair.rect()) and not pair.hits(over_the_short_one)
    assert pair.hits(pygame.Rect(500 + 62, dr.GROUND_Y - 58, 10, 12))            # the tall one's tip still counts


def test_ducking_never_catches_what_is_already_behind(app):
    g = _classic(app)
    g.on_ground, g.fy = True, dr.GROUND_Y
    stand = g._fox_rect()
    g.ducking = True
    duck = g._fox_rect()
    assert duck.left == stand.left and duck.right > stand.right and duck.height < stand.height


def test_landing_over_a_sinkhole_falls_in_but_its_edge_still_forgives(app):
    def cross(width, plan):
        g = _classic(app)
        g.started, g.cooldown, g.t = True, 1e9, 30.0
        g.speed = g.target_speed
        g.obstacles = [dr.Obstacle("pit", dr.FOX_X + 60, width)]
        for _ in range(300):
            x = g.obstacles[0].x if g.obstacles else -9e9
            g._read_input = lambda jump=plan(x): (jump, True, False)
            g.update(1 / 60)
            if g.dead or not g.obstacles:
                return not g.dead
        raise AssertionError("still over it")

    assert not cross(2000, lambda x: True)                              # mashing jump no longer skips across
    assert cross(240, lambda x: x < dr.FOX_X + 12)                      # one jump from before the edge
    assert cross(240, lambda x: dr.FOX_X - 45 < x < dr.FOX_X - 14)      # or from a step past it: the grace


@pytest.mark.parametrize("phase", [0.5, 0.75])
def test_every_obstacle_stands_out_at_dusk_and_at_night(phase, engine_app):
    pt = _playtest_tool()
    seen = pt.contrast(phase, engine_app)
    assert set(seen) == set(pt.KINDS)
    assert min(seen.values()) >= 15, seen
