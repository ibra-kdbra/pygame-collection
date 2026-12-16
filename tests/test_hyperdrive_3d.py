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
    assert g.score == int(g.dist * 0.5) + g.bonus - 150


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
        a = App(headless=True, audio=False, engine=True, storage=Storage(memory=True))
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"no engine: {e}")
    if a.engine is None:
        pytest.skip("no OpenGL 4.3")
    yield a
    a.running = False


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
