"""Hyperdrive on the engine: the rules pinned as they are, the ship sized to its hit box, and the game played
in the engine window."""

import datetime
import math
import random

import numpy as np
import pygame
import pytest

from arcadium.engine import mesh
from arcadium.games.base import by_id
from arcadium.games.hyperdrive import art3d
from arcadium.games.hyperdrive import game as hd

from .conftest import close_engine


def _classic(app, mode="Normal"):
    app.launch(by_id("hyperdrive"), mode)
    app.step(2)
    return app.current_game


# ---------------------------------------------------------------- the rules stay as they are (no GPU needed)
def test_speeds_and_spacing_ramp_as_before(app):
    g = _classic(app)
    for t, cruise, gap in ((0.0, 17.0, 1.7), (50.0, 32.0, 1.175), (200.0, 52.0, 0.7)):
        g.run_time = t
        assert g._cruise() == pytest.approx(cruise) and g._time_gap() == pytest.approx(gap)
    g = _classic(app, "Insane")
    for t, cruise, gap in ((0.0, 27.0, 1.0), (50.0, 50.0, 0.5), (200.0, 78.0, 0.42)):
        g.run_time = t
        assert g._cruise() == pytest.approx(cruise) and g._time_gap() == pytest.approx(gap)
    assert g.level == g.sector + 2


def test_patterns_keep_their_sizes(app):
    g = _classic(app)
    g.v = 30.0
    random.seed(4)
    # a corridor: one wall across the whole track with a single gap, 5.6 m wide at first
    g.obs.clear()
    sx, span = g._pat_corridor(200.0, 40.0)
    a, b = sorted(g.obs, key=lambda o: o.x)
    assert (a.kind, b.kind) == ("bar", "bar") and span == 4.0
    assert a.x - a.hx == pytest.approx(-hd.WALL) and b.x + b.hx == pytest.approx(hd.WALL)
    assert (b.x - b.hx) - (a.x + a.hx) == pytest.approx(5.6)
    assert (a.x + a.hx + b.x - b.hx) / 2 == pytest.approx(sx) and a.hz == 0.8
    # zig-zag walls: three walls a step apart, their gaps alternating sides
    g.obs.clear()
    g.run_time = 100.0
    g._pat_zigzag(200.0, 40.0)
    ds = sorted({o.d for o in g.obs})
    assert len(ds) == 3 and np.allclose(np.diff(ds), 30.0 * 0.82)
    # a slalom: five half walls, open on alternate sides
    g.obs.clear()
    g._pat_slalom(200.0, 40.0)
    assert len(g.obs) == 5 and [o.x > 0 for o in g.obs] in ([True, False] * 2 + [True], [False, True] * 2 + [False])
    assert all(o.hx == pytest.approx((hd.WALL + 1.3) / 2) for o in g.obs)
    # a moving gate: the gap slides from side to side and keeps its width
    g.obs.clear()
    g.run_time = 0.0
    g._pat_gate(200.0, 40.0)
    for t in (0.0, 0.7, 1.9):
        g.run_time = t
        g._gate_update()
        a, b = sorted(g.obs, key=lambda o: o.x)
        assert (b.x - b.hx) - (a.x + a.hx) == pytest.approx(5.4)
    # scattered blocks keep their sizes
    g.obs.clear()
    g._pat_scatter(200.0, 40.0)
    sizes = {o.kind: (o.hx, o.hz, o.h) for o in g.obs}
    expect = {"cube": (0.9, 0.85, 1.7), "pyramid": (0.95, 0.95, 2.3), "pillar": (0.65, 0.65, 5.0)}
    assert sizes and all(sizes[k] == pytest.approx(expect[k]) for k in sizes)


def test_scoring_is_unchanged(app):
    g = _classic(app)
    g._begin()
    g.dist = 400.0
    obs = hd.Obs("cube", 2.0, 400.0, 0.9, 0.85, 1.7, 0, 7)
    gains = []
    for _ in range(9):
        before = g.bonus
        g._near_miss(obs, 1)
        gains.append(g.bonus - before)
    assert gains == [20, 30, 40, 50, 60, 70, 80, 80, 80]
    before = g.bonus
    g._collect([0.0, 400.0, 0.0, False])
    assert g.bonus - before == 10 and g.boost == 1.3 and g.orbs_got == 1
    before = g.bonus
    g._new_sector()
    assert g.bonus - before == 150 and g.sector == 1 and g.pal_to == 1
    assert g.score == int(g.dist * 0.5) + g.bonus          # the sector bonus counts at once


def test_ship_model_matches_the_hit_box():
    """The hull is what crashes; the wings reach the near-miss line, so a wing over a block is a near miss."""
    hull = mesh.loft(art3d.ship_rings())
    assert hull.positions[:, 0].max() == pytest.approx(hd.SHIP_HX)
    widest = [z for z, w in ((r[2][2], r[2][0]) for r in art3d.ship_rings()) if w > hd.SHIP_HX * 0.85]
    assert all(abs(z) <= hd.SHIP_HZ + 0.06 for z in widest)             # the broad hull lies inside the box
    assert hull.positions[:, 2].max() == pytest.approx(hd.SHIP_HZ, abs=0.06)      # the tail at its back
    wings = art3d.wing_data()
    assert wings.positions[:, 0].max() == pytest.approx(hd.SHIP_HX + hd.NEAR_GAP, abs=0.06)


def test_classic_window_keeps_its_own_scenery(app):
    g = _classic(app)
    assert g.view is None and g.scenery is not None and not getattr(g, "native", False)
    g._begin()
    app.step(30)
    assert g._screen(g.x, 0.8, 0.0) is not None


# ---------------------------------------------------------------- the game in the engine window (GPU)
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


def _engine_game(app, mode="Normal"):
    app.launch(by_id("hyperdrive"), mode)
    app.step(2)
    g = app.current_game
    assert g.native and g.view is not None and g.scenery is None
    return g


def _key(k, down=True):
    kind = pygame.KEYDOWN if down else pygame.KEYUP
    pygame.event.post(pygame.event.Event(kind, key=k, mod=0, unicode="", scancode=0))


class _Recorder:
    """Stands in for the renderer to see what the view draws."""

    def __init__(self):
        self.calls = []

    def draw_instanced(self, mesh_, material, matrices, tints=None):
        self.calls.append((mesh_, material, [np.asarray(m) for m in matrices], tints))

    def draw(self, mesh_, material, matrix=None, tint=None):
        self.calls.append((mesh_, material, [np.asarray(matrix)], [tint]))


def test_engine_window_draws_the_sector_world_and_hud(engine_app):
    g = _engine_game(engine_app)
    _key(pygame.K_RIGHT)
    engine_app.step(30)
    _key(pygame.K_RIGHT, False)
    assert g.started and g.x > 0
    g.near_chain, g.near_timer, g.banner = 3, 2.0, 2.0          # the chain pill and a sector banner
    engine_app.step(20)
    stats = g.view.r.stats
    assert stats["drawn"] > 10 and stats.get("reflected")      # Neon Dusk's floor mirrors the scene
    img = engine_app.engine.read()
    assert img.mean() > 8


def test_hazards_are_drawn_at_the_size_the_game_tests(engine_app):
    g = _engine_game(engine_app)
    g.obs = [hd.Obs("bar", -5.0, g.dist + 30.0, 4.8, 0.8, 2.0, 1, 1), hd.Obs("pyramid", 3.0, g.dist + 20.0, 0.95,
                                                                            0.95, 2.3, 0, 2),
             hd.Obs("cube", 0.0, g.dist + 100.0, 0.9, 0.85, 1.7, 2, 3)]
    rec = _Recorder()
    g.view._hazards(rec, g.pal, g.view.art.sector(art3d.SECTORS[0]))
    art = g.view.art
    blocks = {(c[0] is art.cube, round(float(m[0, 3]), 3)): m for c in rec.calls if c[1] is not art.glow
              for m in c[2]}
    bar = blocks[(True, -5.0)]
    assert np.allclose(bar[:3, 3], (-5.0, 1.0, -30.0)) and np.allclose(np.diag(bar)[:3], (9.6, 2.0, 1.6))
    pyr = blocks[(False, 3.0)]
    assert np.allclose(pyr[:3, 3], (3.0, 0.0, -20.0)) and np.allclose(np.diag(pyr)[:3], (1.9, 2.3, 1.9))
    far = blocks[(True, 0.0)]
    assert 0 < far[1, 1] < 1.7 * 0.5                           # still rising out of the grid, 100 m ahead
    posts = [m for c in rec.calls if c[1] is art.glow for m in c[2]]
    assert len(posts) == 2 and all(m[0, 3] == pytest.approx(-0.2) for m in posts)   # pylons at the gap only
    assert sorted(m[2, 3] for m in posts) == pytest.approx([-30.8, -29.2])          # at the wall's two corners


def test_a_sector_change_swaps_the_world_in_a_flash(engine_app):
    g = _engine_game(engine_app)
    v = g.view
    g._crash = lambda: None                                     # fly through everything
    g._begin()
    g.run_time = hd.SECTOR_TIME - 0.02
    engine_app.step(2)
    assert g.sector == 1 and g.pal_from == 0 and g.pal_to == 1
    seen = []
    for _ in range(170):
        engine_app.step(1)
        seen.append((g.pal_mix, v.shown(), v.jump()))
    before = [s for m, s, _ in seen if m < 0.5]
    after = [s for m, s, _ in seen if m >= 0.5]
    assert set(before) == {0} and set(after) == {1}
    peak = max(seen, key=lambda s: s[2])
    assert peak[2] > 0.9 and abs(peak[0] - 0.5) < 0.05           # brightest as the worlds swap
    assert seen[-1][2] == 0.0 and "emerald" in v.envs and v.r.stats["drawn"] > 10
    # skies left behind are freed: a long run keeps at most the current sky and the next
    for n in range(2, 6):
        g.run_time = hd.SECTOR_TIME * n - 8.0              # the next sky is prepared ten seconds ahead
        engine_app.step(2)
        assert art3d.sector_for(n).key in v.envs
        g.run_time = hd.SECTOR_TIME * n - 0.02
        engine_app.step(160)
        assert g.sector == n and len(v.envs) <= 2 and art3d.sector_for(n).key in v.envs


def test_effects_land_where_the_engine_draws_them(engine_app):
    g = _engine_game(engine_app)
    g.x = 3.0
    v = g.view
    point = (g.x + 0.9, 0.8, 12.0)
    cx, cy = v.project(*point)                                  # in the game's 1280 x 720 frame
    for aspect in (16 / 9, 21 / 9, 4 / 3):
        v.ui_size = (1080 * aspect, 1080.0)
        ux, uy = v.to_ui(cx, cy)
        cam = v.camera()
        p = cam.projection(aspect) @ cam.view() @ np.array([point[0], point[1], -point[2], 1.0])
        sx, sy = (p[0] / p[3] * 0.5 + 0.5) * 1080 * aspect, (0.5 - p[1] / p[3] * 0.5) * 1080
        assert math.hypot(ux - sx, uy - sy) < 0.5


def test_pointer_steering_reads_ui_pixels_in_the_engine_window(engine_app):
    g = _engine_game(engine_app)
    w, h = engine_app.engine.window_size
    engine_app.step(40)                                      # the mouse launches a run after the first half second
    for k in range(8):                                       # the mouse sweeps right and stays there
        pos = (int(w * (0.5 + 0.05 * k)), int(h * 0.6))
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(40, 0), buttons=(0, 0, 0),
                                             touch=False))
        engine_app.step(2)
    engine_app.step(60)
    assert g.ctrl == "mouse" and g.started
    want = min(1.0, (0.85 - 0.5) * 2.0 * 1.15) * hd.LANE
    assert g.x == pytest.approx(want, abs=0.3)
    assert g.view_size == pytest.approx(engine_app.engine.gfx.ui_size)


def test_a_crash_reaches_the_results_and_restart_keeps_the_shared_art(engine_app):
    from arcadium.hub.routes import role

    g = _engine_game(engine_app)
    art = engine_app.engine.shared("hyperdrive.art", art3d.Art)
    assert g.view.art is art
    g._begin()
    g.obs.append(hd.Obs("cube", g.x, g.dist + 1.5, 0.9, 0.85, 1.7, 0, 99))
    engine_app.step(4)
    assert g.dead and g.shards
    engine_app.step(20)
    assert g.view.r.stats["drawn"] > 5                         # the wreck: shards and the shock ring
    for _ in range(240):
        engine_app.step(1)
        if role(engine_app.top) == "results":
            break
    assert role(engine_app.top) == "results"
    view = g.view
    g.restart()
    engine_app.step(2)
    g2 = engine_app.current_game
    assert g2 is not g and g2.view.art is art and not view.envs   # the old run's skies were freed


def test_both_windows_draw_the_same_random_numbers(engine_app, app):
    """A daily challenge must play the same in the classic and the engine window."""
    from arcadium.core.progress import DailyChallenge

    day = DailyChallenge(datetime.date(2031, 3, 4), "hyperdrive", "Normal", 7)
    snaps = []
    for a in (app, engine_app):
        a.launch(by_id("hyperdrive"), "Normal", daily=day)
        g = a.current_game
        g._crash = lambda: None                                 # fly through everything for a minute
        g._begin()
        for _ in range(3700):
            g.update(1 / 60)
            if g.near_total < 3 and g.obs:                       # a few near misses: their effects draw too
                g._near_miss(g.obs[0], 1)
        snaps.append(([(o.kind, round(o.x, 6), round(o.d, 6)) for o in g.obs], g.sector, random.random()))
    assert snaps[0] == snaps[1] and snaps[0][1] == 2


# ---------------------------------------------------------------- feel: sound, effects, camera, rumble
def _mixer(app):
    """A working mixer for the app (headless apps run silent); SDL's dummy driver is enough."""
    from arcadium.core.audio import Audio

    audio = Audio(app.settings, enabled=True)
    if not audio.enabled:
        pytest.skip("no mixer")
    app.audio = audio
    return audio


def test_the_drive_note_loops_cleanly_and_climbs_with_speed():
    from arcadium.games.hyperdrive import sound

    last = -1
    for sp in np.linspace(0, 1, 21):
        (a, wa), (b, wb) = sound.drive_mix(sp)
        assert b == a + 1 and wa * wa + wb * wb == pytest.approx(1.0)
        heavy = a if wa >= wb else b
        assert heavy >= last                       # the dominant layer only climbs as the ship speeds up
        last = heavy
    assert sound.drive_mix(1.0)[1][0] == len(sound.DRIVE_HZ) - 1
    for key, make in sound.loops().items():
        loop = make(44100)
        assert loop.shape[1] == 2 and 0.3 < np.abs(loop).max() <= 0.6, key
        # no click where it repeats: the jump from the last sample to the first is an ordinary step
        assert abs(loop[0, 0] - loop[-1, 0]) < 4 * np.abs(np.diff(loop[:, 0])).mean(), key


def test_flying_plays_the_drive_air_and_boost_and_pausing_stops_them(app):
    _mixer(app)
    g = _classic(app)
    app.step(2)
    assert any(k.startswith("hd_drive") for k in app.audio.loops_playing())   # idling on the start screen
    g._crash = lambda: None
    g._begin()
    g.run_time, g.boost = 150.0, 2.0
    app.step(40)
    playing = app.audio.loops_playing()
    assert {"hd_air", "hd_surge"} <= set(playing) and any(k.startswith("hd_drive") for k in playing)
    app.auto_pause()                                # paused: the game stops asking for its loops, so they fade
    app.step(3)
    assert not any(k.startswith("hd_") for k in app.audio.loops_playing())
    app.audio.stop_all()


def test_near_misses_and_wall_gaps_are_heard_and_felt(app, monkeypatch):
    g = _classic(app)
    played, rumbles = [], []
    monkeypatch.setattr(g.audio, "play", lambda name, volume=1.0, **kw: played.append((name, volume)))
    monkeypatch.setattr(g.input, "rumble", lambda low, high, ms: rumbles.append((low, high, ms)))
    g._begin()
    g.v = 40.0
    # a corridor wall straight ahead with the ship in its gap, a hair from the left-hand bar
    g.obs.clear()
    g._wall(g.dist + 3.0, g.x + 2.4 - hd.SHIP_HX - 0.1, 4.8, 2.0, 0)
    for _ in range(20):
        g.update(1 / 60)
    whooshes = [v for n, v in played if n == "whoosh"]
    near = [v for n, v in played if n == "hd_near"]
    assert len(whooshes) == 1                      # one whoosh for the wall, though it is two bars
    assert len(near) == 1 and near[0] > 0.9        # a very close pass is loud
    assert any(high >= 0.5 for _low, high, _ms in rumbles)
    rumbles.clear()
    g.obs.append(hd.Obs("cube", g.x, g.dist + 1.5, 0.9, 0.85, 1.7, 0, 99))
    g.update(1 / 60)
    assert g.dead and rumbles[-1] == (0.8, 1.0, 320)


def test_effects_live_in_the_3d_world(engine_app):
    g = _engine_game(engine_app)
    v, fx = g.view, g.view.fx3d
    assert g.particles.limit == 0                  # the 2D sparks are replaced by 3D ones
    g._begin()
    engine_app.step(2)
    g._near_miss(hd.Obs("cube", g.x + 2.0, g.dist, 0.9, 0.85, 1.7, 1, 50), 1, 0.1)
    assert len(fx.sparks.alive) >= 8 and fx.flashes and v.fov_kick > 1.0
    engine_app.step(4)
    assert v.tilt[0] > 0.01                        # the ship flinches away from the block on its right
    g._collect([g.x, g.dist + 0.5, 0.0, False])
    assert fx.rings and g.orb_chain == 1           # the first orb starts a boost: a ring opens across the grid
    engine_app.step(40)
    assert not fx.rings and len(g.particles.items) == 0
    g.obs.append(hd.Obs("cube", g.x, g.dist + 1.5, 0.9, 0.85, 1.7, 0, 99))
    engine_app.step(1)
    assert g.dead and len(fx.sparks.alive) > 40 and v.crash_at is not None
    engine_app.step(20)
    moved = g.dist - v.crash_at[0]
    back = v.camera().position[2] - 6.0 - 0.7 * g.boost_k
    assert moved > 1.0 and back == pytest.approx(moved)     # the camera stays where the ship crashed


def test_speed_brings_warp_lines_and_reduced_motion_calms_the_camera(engine_app):
    g = _engine_game(engine_app)
    v = g.view
    g._begin()
    g.v, g.boost_k = 20.0, 0.0
    assert v.warp() == 0.0
    g.v = 70.0
    assert v.warp() == pytest.approx(1.0)
    g.v, g.boost_k, g.bank = 20.0, 1.0, 1.0
    assert v.warp() == pytest.approx(0.9)
    up = v.camera().up
    assert up[0] > 0.03                            # it rolls with the ship
    g.near_total = 0
    v.fov_kick = 0.0
    g._near_miss(hd.Obs("cube", g.x + 2.0, g.dist, 0.9, 0.85, 1.7, 1, 51), 1, 0.0)
    full = v.fov_kick
    engine_app.settings["reduced_motion"] = True
    try:
        assert v.warp() == 0.0 and abs(v.camera().up[0]) < 1e-9
        v.fov_kick = 0.0
        g._near_miss(hd.Obs("cube", g.x + 2.0, g.dist, 0.9, 0.85, 1.7, 1, 52), 1, 0.0)
        assert 0 < v.fov_kick < full * 0.5
    finally:
        engine_app.settings["reduced_motion"] = False


# ---------------------------------------------------------------- interface: the HUD, results and launcher art
def test_points_rise_into_a_score_that_counts_up(engine_app):
    g = _engine_game(engine_app)
    hud = g.view.hud
    g._begin()
    engine_app.step(2)
    g._near_miss(hd.Obs("cube", g.x + 2.0, g.dist, 0.9, 0.85, 1.7, 1, 60), 1, 0.2)
    assert [c[0] for c in hud.chips] == ["+20"] and not g.floaters.items     # beside the score, not in the world
    g._collect([g.x, g.dist + 0.5, 0.0, False])
    g._new_sector()
    assert [c[0] for c in hud.chips] == ["+20", "+10", "+150"] and not g.floaters.items
    assert [n[0] for n in hud.notes] == ["Boost"]
    engine_app.step(1)
    assert hud.score < g.score                     # counting up...
    engine_app.step(70)
    assert hud.score == g.score and not hud.chips  # ...and there; the chips have risen in


def test_classic_window_keeps_its_floating_text(app):
    g = _classic(app)
    g._begin()
    app.step(2)
    g._near_miss(hd.Obs("cube", g.x + 2.0, g.dist, 0.9, 0.85, 1.7, 1, 61), 1, 0.2)
    g._collect([g.x, g.dist + 0.5, 0.0, False])
    g._new_sector()
    assert [f[2] for f in g.floaters.items] == ["Close +20", "+10", "+150"]


def test_the_chain_pill_names_a_knife_edge(engine_app):
    from arcadium.games.hyperdrive import hud3d

    assert hud3d.chain_label(4) == "×4 NEAR MISS" and hud3d.chain_label(5) == "×5 KNIFE EDGE"
    assert hud3d.KNIFE_EDGE == 5                   # the trophy's chain
    g = _engine_game(engine_app)
    g._begin()
    for i in range(5):
        g._near_miss(hd.Obs("cube", g.x + 2.0, g.dist, 0.9, 0.85, 1.7, 1, 70 + i), 1, 0.2)
    assert g.near_chain == 5 and g.best_chain == 5 and [n[0] for n in g.view.hud.notes] == ["Knife edge"]
    engine_app.step(2)


def test_the_start_panel_shows_the_controls_for_the_device(engine_app):
    from arcadium.games.hyperdrive.hud3d import control_hints

    for device, key, prompt in (("keyboard", "← →", "Steer to launch"), ("gamepad", "Left stick", "Steer to launch"),
                                ("mouse", "Mouse", "Move the mouse to launch"),
                                ("touch", "Hold left or right", "Touch to launch")):
        hints, line = control_hints(device)
        assert hints[0][0] == key and line == prompt
    g = _engine_game(engine_app)
    hud = g.view.hud
    engine_app.step(10)
    assert hud.start_a > 0.9
    _key(pygame.K_RIGHT)
    engine_app.step(40)
    _key(pygame.K_RIGHT, False)
    assert g.started and hud.start_a < 0.05         # it fades as the run launches


def test_the_sector_bar_flashes_full_then_starts_again(engine_app):
    g = _engine_game(engine_app)
    hud = g.view.hud
    g._crash = lambda: None
    g._begin()
    g.run_time = hd.SECTOR_TIME - 6.0
    engine_app.step(30)
    assert 0.7 < hud.bar < 1.0
    g.run_time = hd.SECTOR_TIME - 0.02
    engine_app.step(3)
    assert g.sector == 1 and hud.bar == 1.0 and hud.bar_flash < 0.1
    engine_app.step(50)
    assert hud.bar < 0.1                            # the new sector's bar


def test_a_new_best_is_noted_once(engine_app):
    g = _engine_game(engine_app)
    hud = g.view.hud
    hud.best_at_start = 40
    g._crash = lambda: None
    g._begin()
    g.bonus = 50
    engine_app.step(3)
    g.bonus = 80
    engine_app.step(3)
    assert hud.beat_best and [n[0] for n in hud.notes] == ["New best"]


def test_results_name_the_sector_reached_and_the_best_chain(app):
    g = _classic(app)
    assert tuple(s.name for s in art3d.SECTORS) == hd.SECTOR_WORLDS
    g._begin()
    g._near_miss(hd.Obs("cube", g.x + 2.0, g.dist, 0.9, 0.85, 1.7, 1, 80), 1, 0.2)
    g._near_miss(hd.Obs("cube", g.x + 2.0, g.dist, 0.9, 0.85, 1.7, 1, 81), 1, 0.2)
    g._new_sector()
    g.pal_mix = 1.0
    g._crash()
    results = g._results
    stats = dict(results["stats"])
    assert results["title"] == "Wrecked" and "Emerald Void" in results["subtitle"]
    assert stats["Sector"] == "2 · Emerald Void" and stats["Best chain"] == "×2"


def test_the_mouse_aim_is_kept_for_the_ring_on_the_grid(engine_app):
    g = _engine_game(engine_app)
    w, h = engine_app.engine.window_size
    engine_app.step(40)
    for k in range(6):
        pos = (int(w * (0.5 - 0.05 * k)), int(h * 0.6))
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(-40, 0), buttons=(0, 0, 0),
                                             touch=False))
        engine_app.step(2)
    assert g.ctrl == "mouse" and g.aim_x == pytest.approx(-0.25 * 2.0 * 1.15 * hd.LANE, abs=0.05)


def test_launcher_art_is_the_rendered_cover(app, monkeypatch):
    import arcadium.games.hyperdrive as pkg
    from arcadium.gfx import covers
    from arcadium.hub.home import render_thumbnail

    assert pkg.COVER.exists()
    info = by_id("hyperdrive")
    art = render_thumbnail(info, (320, 180), 1.0)
    covers.CACHE.clear()
    monkeypatch.setattr(pkg, "COVER", pkg.COVER.with_name("missing.jpg"))
    drawn = render_thumbnail(info, (320, 180), 1.0)              # without the file it falls back to the drawing
    a = pygame.surfarray.array3d(art).astype(int)
    b = pygame.surfarray.array3d(drawn).astype(int)
    assert np.abs(a - b).mean() > 10
    covers.CACHE.clear()


# ---------------------------------------------------------------- playtest: fairness, gates and review fixes
def _playtest_tool():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("hyperdrive_playtest",
                                                  Path(__file__).parents[1] / "tools" / "hyperdrive_playtest.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_escape_check_tells_impossible_from_possible():
    """The playtest's fairness check: every way of steering, with the game's own physics."""
    pt = _playtest_tool()

    def escapes(obs, v=30.0):
        n = 120
        dists = [i * v * pt.DT for i in range(1, n)]
        return pt.escapable(hd, obs, 0.0, 0.0, dists, [i * pt.DT for i in range(1, n)], [v] * (n - 1),
                            max(o.d + o.hz for o in obs) + 1.3)

    assert not escapes([hd.Obs("bar", 0.0, 10.0, 9.8, 0.8, 2.0, 0, 1)])                 # a wall with no gap
    assert escapes([hd.Obs("cube", 0.0, 10.0, 0.9, 0.85, 1.7, 0, 2)])                   # a block, in time
    assert not escapes([hd.Obs("cube", 0.0, 3.0, 0.9, 0.85, 1.7, 0, 3)])                # too late to dodge
    far, near = [], []
    for d, out in ((60.0, far), (20.0, near)):                                         # a gap 6 m to the right
        out += [hd.Obs("bar", (-9.8 + 4.5) / 2, d, (4.5 + 9.8) / 2, 0.8, 2.0, 0, 4),
                hd.Obs("bar", (7.5 + 9.8) / 2, d, (9.8 - 7.5) / 2, 0.8, 2.0, 0, 4)]
    assert escapes(far, 40.0) and not escapes(near, 40.0)


def test_moving_gates_start_easy_whenever_they_first_come(app):
    for mode, first in (("Normal", 120.0), ("Insane", 60.0)):
        g = _classic(app, mode)
        g.v = 40.0
        g.run_time = first
        g.obs.clear()
        g._pat_gate(500.0, 40.0)
        gate = g.obs[0].gate
        assert gate["w"] == pytest.approx(5.4) and gate["sp"] == pytest.approx(1.7)      # the widest and slowest
        g.run_time = first + 60.0
        g.obs.clear()
        g._pat_gate(500.0, 40.0)
        assert g.obs[0].gate["w"] == pytest.approx(5.0) and g.obs[0].gate["sp"] == pytest.approx(2.05)
        g.run_time = first + 500.0
        g.obs.clear()
        g._pat_gate(500.0, 40.0)
        assert g.obs[0].gate["w"] == pytest.approx(4.6) and g.obs[0].gate["sp"] == pytest.approx(2.4)


def test_the_drive_keeps_playing_through_the_crash_freeze(app):
    _mixer(app)
    g = _classic(app)
    g._begin()
    app.step(10)
    g.obs.append(hd.Obs("cube", g.x, g.dist + 1.5, 0.9, 0.85, 1.7, 0, 99))
    app.step(1)
    assert g.dead and g.frozen
    for _ in range(3):                                  # frozen frames: the loops are still asked for, not cut
        app.step(1)
        assert any(k.startswith("hd_drive") for k in app.audio.loops_playing())
    app.audio.stop_all()


def test_near_miss_sparks_fly_off_the_block_face(engine_app):
    g = _engine_game(engine_app)
    fx = g.view.fx3d
    g._begin()
    engine_app.step(2)
    fx.clear()
    g._near_miss(hd.Obs("cube", g.x + 0.58 + 0.3 + 0.9, g.dist, 0.9, 0.85, 1.7, 0, 90), 1, 0.3)
    idx = fx.sparks.alive
    face = g.x + hd.SHIP_HX + 0.3
    assert len(idx) >= 8
    assert abs(float(fx.sparks.pos[idx, 0].mean()) - face) < 0.15        # where the wing meets the block
    assert float(fx.sparks.vel[idx, 0].mean()) < 0                       # and away from it
