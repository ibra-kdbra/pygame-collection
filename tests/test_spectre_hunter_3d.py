"""Spectre Hunter on the engine: the classic frame mapped to metres, everyone and everything that hurts drawn where
the game tests it, Endless growing under the hunter's feet, stages made ahead of time, and the same game in both
windows."""

import datetime
import math
import random
import threading
import time

import numpy as np
import pygame
import pytest

from arcadium.games.base import by_id
from arcadium.games.spectre_hunter import actors as A
from arcadium.games.spectre_hunter import art3d, cast3d, hud3d, stage3d
from arcadium.games.spectre_hunter import game as sh
from arcadium.games.spectre_hunter import levels as L
from arcadium.games.spectre_hunter.surfaces3d import Surfaces

M = art3d.M
SHAPES = [(1920.0, 1080.0), (2520.0, 1080.0), (1440.0, 1080.0), (1728.0, 1080.0)]


def _tap(key, down=True):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN if down else pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))


# ---------------------------------------------------------------- without a GPU
def test_classic_window_keeps_its_own_frame(app):
    app.launch(by_id("spectre_hunter"), "Story")
    app.step(2)
    g = app.current_game
    assert not getattr(g, "native", False) and g.view is None and g.view_size == (sh.WIDTH, sh.HEIGHT)
    g.begin_stage(1)
    app.step(3)
    assert g.scenery is not None
    assert all(g._btn_at((x, y)) == name for name, (x, y, _r, _icon) in sh.BUTTONS.items())
    g.draw(pygame.Surface((sh.WIDTH, sh.HEIGHT)))


@pytest.mark.parametrize("size", SHAPES)
def test_every_screen_shape_shows_at_least_the_classic_frame(size):
    aspect = size[0] / size[1]
    hw, hh = stage3d.half_view(aspect)
    assert hw / hh == pytest.approx(aspect)
    assert hw >= 16 - 1e-6 and hh >= 9 - 1e-6 and min(hw - 16, hh - 9) == pytest.approx(0, abs=1e-6)
    m = L.build_stage(0)
    cx, cy = stage3d.eye(m, 1000.0, 200.0, aspect)
    assert cx == 1000 / M + 16                                     # the classic frame's middle, across
    assert cy - hh == pytest.approx(m.rows - 200 / M - 18)          # and its foot, up


@pytest.mark.parametrize("size", SHAPES)
def test_cards_and_buttons_fit_every_screen(size):
    cards = [pygame.Rect(hud3d.press_rect(i, size)) for i in range(6)]
    screen = pygame.Rect(0, 0, *map(int, size))
    assert all(screen.contains(c) for c in cards) and all(c.collidelist(cards[i + 1:]) < 0 for i, c in enumerate(cards))
    spots = hud3d.buttons(size)
    assert set(spots) == set(sh.BUTTONS)                          # the same controls as the classic window
    names = list(spots)
    for i, a in enumerate(names):
        xa, ya, ra, _ = spots[a]
        assert ra <= xa <= size[0] - ra and ra <= ya <= size[1] - ra
        for b in names[i + 1:]:
            xb, yb, rb, _ = spots[b]
            assert math.dist((xa, ya), (xb, yb)) > ra + rb, (a, b)


def test_limbs_keep_their_lengths_and_pieces_reach_between_two_points():
    rng = np.random.default_rng(5)
    for k in range(60):
        a, b, pole = rng.normal(size=3), rng.normal(size=3), rng.normal(size=3)
        if k % 6 == 0:
            b = a + (0.0, 0.0, 0.7)                                  # straight at the camera
        m = cast3d.between(a, b)
        assert np.allclose(m[:3, :3].T @ m[:3, :3], np.eye(3), atol=1e-5) and np.linalg.det(m[:3, :3]) > 0
        assert np.allclose(m[:3, 3], a, atol=1e-5)
        assert np.allclose(m[:3, 1], (b - a) / np.linalg.norm(b - a), atol=1e-5)
        end = cast3d.between(a, b, 0.4) @ np.array([0, 0.4, 0, 1.0])
        assert np.allclose(end[:3], b, atol=1e-5)
        near = a + (b - a) / np.linalg.norm(b - a) * rng.uniform(0.2, 1.6)
        joint = cast3d.limb(a, near, 0.8, 0.9, pole)
        assert (np.linalg.norm(joint - a), np.linalg.norm(joint - near)) == (pytest.approx(0.8, abs=1e-6), pytest.approx(0.9, abs=1e-6))
        far = a + (b - a) / np.linalg.norm(b - a) * 9.0              # out of reach: the limb points straight at it
        joint = cast3d.limb(a, far, 0.8, 0.9, pole)
        assert np.linalg.norm(joint - a) == pytest.approx(0.8, abs=1e-6)
        assert np.linalg.norm(np.cross(joint - a, far - a)) < 0.2


def test_a_poltergeist_throws_what_it_holds_up(app):
    app.launch(by_id("spectre_hunter"), "Story")
    g = app.current_game
    g.begin_stage(2)
    g.started = True
    p = g.player
    seen = set()
    for _ in range(12):
        g.eshots.clear()
        e = A.Poltergeist(g, p.cx + 120, p.feet - 200)
        e.cd = 0.0
        held = None
        for _ in range(240):
            e.update(g, 1 / 60)
            if e.state == "wind":
                held = e.thing if held is None else held
                assert e.thing == held                                # it doesn't change its mind
            if g.eshots:
                break
        assert g.eshots and g.eshots[0].variant == held
        seen.add(held)
    assert seen == {0, 1, 2}


class _Grid:
    """Just enough of a map for the ground to be built from."""

    def __init__(self, grid):
        self.grid, self.rows, self.cols = grid, len(grid), len(grid[0])


def test_endless_ground_grows_in_pieces_that_meet_and_lets_go_behind():
    st = stage3d.Stage(None, Surfaces(None), "graveyard")            # no GPU: its meshes wait for one
    rng = random.Random(4)
    rows = 18
    cols = 160
    world = [[L.T_STONE if r >= rows - 4 and c % 23 not in (7, 8) else 0 for c in range(900)] for r in range(rows)]
    ground = stage3d.Ground(st)
    laid, shifted = 60, 0
    ground.grow(_Grid([bytearray(row[:cols]) for row in world]), laid, shifted, most=99)
    first = list(ground.pieces)
    assert first[0].x0 <= 0
    while laid + shifted < 700:
        laid += rng.randint(8, 20)
        if laid > cols - 20:                                       # the map slides left, as the game does it
            laid, shifted = laid - 72, shifted + 72
        grid = _Grid([bytearray(row[shifted:shifted + laid] + [0] * (cols - laid)) for row in world])
        while ground.grow(grid, laid, shifted):
            pass
        assert ground.built + stage3d.PIECE + stage3d.AHEAD > laid + shifted      # nothing it could build is left
        ground.forget(laid + shifted - 70)
    edges = [(p.x0, p.x1) for p in ground.pieces]
    assert all(a[1] == b[0] for a, b in zip(edges, edges[1:], strict=False))      # they meet, with no gap or overlap
    assert len(ground.pieces) < 12 and edges[0][1] >= laid + shifted - 70
    # built a piece at a time from a sliding map, the ground is the one built from the whole course at once
    whole = stage3d.Ground(st, _Grid([bytearray(row) for row in world]))
    lo, hi = edges[1][0], edges[-2][1]

    def corners(g):
        out = []
        for piece in g.pieces:
            for part in piece.meshes.values():
                p = part._waiting[0][:, :3] + piece.at[:3, 3]
                out.append(np.round(p[(p[:, 0] > lo + 0.01) & (p[:, 0] < hi - 0.01)], 2) + 0.0)
        return set(map(tuple, np.concatenate(out).tolist()))

    pieced, whole = corners(ground), corners(whole)
    assert whole <= pieced
    seams = {a for edge in edges for a in edge}
    assert all(x in seams for x, _y, _z in pieced - whole)            # nothing more but where two pieces meet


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
    a.storage.game("spectre_hunter")["seen_help"] = True
    a.storage.game_data("spectre_hunter")["unlocked"] = 6
    yield a
    a.running = False


def _play(app, stage=0, mode="Story"):
    app.launch(by_id("spectre_hunter"), mode)
    g = app.current_game
    assert g.native and g.view is not None
    if mode == "Story":
        g.begin_stage(stage)
    g.started = True
    return g


class _Recorder:
    """Stands in for the renderer: remembers what the view hands it and draws nothing."""

    def __init__(self, real):
        self.real, self.calls, self.lights, self.stats = real, [], [], {}
        self.shadow_distance = real.shadow_distance
        self.reflection_plane = None

    def begin(self, camera, environment, lights=(), fog=None, time=0.0):
        self.calls, self.lights, self.camera = [], list(lights), camera

    def draw(self, mesh_, material, matrix=None, tint=(1.0, 1.0, 1.0, 1.0)):
        self.calls.append((mesh_, material, [np.eye(4) if matrix is None else np.asarray(matrix)], [tint]))

    def draw_instanced(self, mesh_, material, matrices, tints=None):
        self.calls.append((mesh_, material, [np.asarray(m) for m in matrices], tints))

    def render(self, frame):
        pass


@pytest.fixture
def staged(engine_app):
    """A game whose view records what it draws; ``look(g)`` draws a frame and returns the calls."""

    def look(g):
        if not isinstance(g.view.r, _Recorder):
            g.view.r = _Recorder(g.view.r)
        g.view.draw(engine_app.engine.gfx)
        return g.view.r.calls

    return engine_app, look


def _spread(calls, parts):
    """The corners (x, y) of everything drawn with one of ``parts``."""
    lo, hi = np.full(2, 1e9), np.full(2, -1e9)
    for mesh_, _mat, ms, _t in calls:
        if any(mesh_ is p for p in parts):
            (x0, y0, z0), (x1, y1, z1) = mesh_.bounds
            box = np.array([(x, y, z, 1.0) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)])
            for m in ms:
                at = (box @ m.T)[:, :2]
                lo, hi = np.minimum(lo, at.min(axis=0)), np.maximum(hi, at.max(axis=0))
    return lo, hi


def test_the_engine_window_draws_the_select_and_a_stage(engine_app):
    engine_app.launch(by_id("spectre_hunter"), "Story")
    engine_app.step(2)
    g = engine_app.current_game
    assert g.state == "select" and engine_app.engine.read().std() > 8
    _tap(pygame.K_RETURN)
    engine_app.step(2)
    assert g.state == "play" and g.stage_idx == 5                  # the furthest stage was under the cursor
    g.fade = 0
    engine_app.step(2)
    assert g.view.r.stats["drawn"] > 40 and engine_app.engine.read().std() > 15


def test_the_mouse_picks_a_card_and_presses_the_buttons_it_sees(staged):
    app, look = staged
    app.storage.game_data("spectre_hunter")["unlocked"] = 3
    app.launch(by_id("spectre_hunter"), "Story")
    app.step(2)
    g = app.current_game
    k = 640 / g.view_size[0]

    def press(x, y, down=True):
        pos = (round(x * k), round(y * k))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN if down else pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=False))

    x, y, w, h = hud3d.card_rect(4, g.view_size)
    press(x + w / 2, y + h / 2)
    app.step(1)
    assert g.state == "select"                                    # locked
    press(0, 0, False)
    x, y, w, h = hud3d.card_rect(1, g.view_size)
    press(x + w / 2, y + h / 2)
    app.step(1)
    assert g.state == "play" and g.stage_idx == 1
    press(0, 0, False)
    app.step(1)
    look(g)
    for name, (bx, by, _r, _icon) in hud3d.buttons(g.view_size).items():
        assert g._btn_at((bx, by)) == name
        pygame.event.post(pygame.event.Event(pygame.FINGERDOWN, finger_id=7, touch_id=1, dx=0, dy=0, pressure=1,
                                             x=bx / g.view_size[0], y=by / g.view_size[1]))
        app.step(1)
        assert name in g.btn_held
        pygame.event.post(pygame.event.Event(pygame.FINGERUP, finger_id=7, touch_id=1, dx=0, dy=0, pressure=0,
                                             x=bx / g.view_size[0], y=by / g.view_size[1]))
        app.step(1)


def test_the_classic_frame_maps_onto_the_play_line(staged):
    app, look = staged
    g = _play(app, 0)
    g.cam.x, g.cam.y = 1400.0, 120.0
    v = g.view
    look(g)
    for px, py in ((1400, 120), (1400 + 640, 120 + 360), (2300.0, 700.0)):
        assert v.project(px, py) == (pytest.approx((px - 1400) * 1.5, abs=0.01), pytest.approx((py - 120) * 1.5, abs=0.01))
        assert v.pick(v.project(px, py)) == (pytest.approx(px, abs=0.01), pytest.approx(py, abs=0.01))
    # the camera itself agrees with the sums
    cam = v.r.camera
    p = cam.projection(16 / 9) @ cam.view() @ np.array([*v.world(2300.0, 700.0), 0, 1.0])
    assert ((p[0] / p[3] + 1) * 960, (1 - p[1] / p[3]) * 540) == (pytest.approx(1350, abs=0.5), pytest.approx(870, abs=0.5))


@pytest.mark.parametrize("size", SHAPES[1:])
def test_other_screens_show_more_and_aim_true(staged, size):
    app, look = staged
    g = _play(app, 3)
    g.cam.x, g.cam.y = 1400.0, 120.0
    v = g.view
    v.ui_size = size
    v.at = v.eye()
    left, right = v.project(1400, 700)[0], v.project(1400 + 1280, 700)[0]
    top, bottom = v.project(1500, 120)[1], v.project(1500, 120 + 720)[1]
    assert left >= -0.01 and right <= size[0] + 0.01 and top >= -0.01 and bottom == pytest.approx(1080, abs=0.01)
    assert left + right == pytest.approx(size[0], abs=0.01)
    for pos in ((200.0, 300.0), (size[0] - 60, 900.0)):
        assert v.project(*v.pick(pos)) == (pytest.approx(pos[0], abs=0.01), pytest.approx(pos[1], abs=0.01))


SHORT = 3 / 40                          # no figure stops more than 3 px short of the box that hurts


def test_figures_fill_their_hit_boxes_through_their_whole_animation():
    """Nothing touches you, or stops a bolt, that isn't there to be seen: at any moment, whichever way it faces."""
    from arcadium.games.spectre_hunter.view3d import SHADES

    wisp, shade, polter, bat = cast3d.Wisp(), cast3d.Shade(), cast3d.Poltergeist(), cast3d.Bat()
    poses = {(A.Shade, k): lambda t, f, k=k: shade.pose(k, t, f) for k in set(SHADES.values())}
    poses |= {(A.Poltergeist, k): lambda t, f, k=k: polter.pose(k, t, f, 0.0, 0) for k in ("float", "wind")}
    poses |= {(A.Bat, d): lambda t, f, d=d: bat.pose(t, f, 15.0, 0.0, d) for d in (0.0, 0.5, 1.0)}
    poses[A.Wisp, ""] = lambda t, f: wisp.pose(t, f)
    for (who, state), pose in poses.items():
        half_w, half_h = who.hw / M, who.hh / M
        middle = half_h if who is A.Shade else 0.0                   # a shade is posed from its feet
        for face in (-1, 1):
            for t in np.linspace(0.0, 7.0, 90):
                points = np.concatenate([part.positions @ m[:2, :3].T + m[:2, 3] for part, _mat, at, *_ in pose(t, face)
                                         for m in np.asarray(at).reshape(-1, 4, 4)])
                lo, hi = points.min(axis=0), points.max(axis=0)
                gap = max(lo[0] + half_w, half_w - hi[0], lo[1] - middle + half_h, middle + half_h - hi[1])
                assert gap < SHORT, (who.kind, state, face, round(float(t), 2), round(float(gap) * M, 1))


def test_everyone_is_drawn_over_their_hit_box(staged):
    app, look = staged
    g = _play(app, 2)
    p = g.player
    g.enemies = [A.Wisp(g, p.cx + 100, p.feet - 160), A.Shade(g, p.cx + 260, p.feet),
                 A.Poltergeist(g, p.cx + 420, p.feet - 180), A.Bat(g, p.cx + 560, p.feet - 220)]
    v = g.view
    look(g)
    cast = v.cast
    calls = v.r.calls
    whole = {"wisp": cast.wisp, "shade": cast.shade, "poltergeist": cast.poltergeist, "bat": cast.bat}
    for e in g.enemies:
        lo, hi = _spread(calls, whole[e.kind].pieces)
        r = e.rect()
        x0, y1 = v.world(r.left, r.top)
        x1, y0 = v.world(r.right, r.bottom)
        assert lo[0] <= x0 + SHORT and hi[0] >= x1 - SHORT and lo[1] <= y0 + SHORT and hi[1] >= y1 - SHORT, e.kind
        assert abs((lo[0] + hi[0]) / 2 - (x0 + x1) / 2) < 0.6, e.kind
    lo, hi = _spread(calls, cast.hunter.pieces)
    r = p.rect()
    assert lo[0] <= v.world(r.left, 0)[0] and hi[0] >= v.world(r.right, 0)[0]
    assert lo[1] <= v.world(0, r.bottom)[1] + 0.02 and hi[1] >= v.world(0, r.top)[1]


def test_shots_are_drawn_where_they_hit_at_the_size_that_hurts(staged):
    app, look = staged
    g = _play(app, 2)
    g.enemies = []
    p = g.player
    g.eshots = [A.EShot(p.cx + 200, p.feet - 90, 0, 0)]
    g.bolts = [A.Bolt(p.cx + 100, p.feet - 120, -0.4)]
    calls = look(g)
    v, cast = g.view, g.view.cast
    s = g.eshots[0]
    balls = [m for mesh_, _mat, ms, _t in calls if mesh_ is cast.ball for m in ms]
    orb = [m for m in balls if np.allclose(m[:2, 3], v.world(s.x, s.y), atol=1e-4)]
    size = max(np.linalg.norm(m[:3, 0]) for m in orb)
    assert s.r / M * 0.95 <= size <= s.r / M * 1.3                 # the glass of it is what touches you
    b = g.bolts[0]
    x, y = v.world(b.x, b.y)
    hit = [m for m in balls if abs(m[2, 3] - 0.24) < 0.01]
    assert hit
    for m in hit:                                                   # nearer than the play line, but seen over (x, y)
        k = art3d.CAM_DIST / (art3d.CAM_DIST - m[2, 3])
        seen = v.at[0] + (m[0, 3] - v.at[0]) * k, v.at[1] + (m[1, 3] - v.at[1]) * k
        assert math.dist(seen, (x, y)) < 0.35


def test_pillars_are_as_wide_as_they_hurt_for_as_long_as_they_hurt(staged):
    app, look = staged
    g = _play(app, 5)
    b = g.boss
    b.engaged = True
    sx = g.arena[0] + 500
    g.player.teleport(sx + 200, g.arena[2])
    g.cam.snap(g.player.cx, g.player.feet - 120)

    def bars(age, struck):
        b.strikes = [[sx, age, struck]]
        calls = look(g)
        return [m for mesh_, _mat, ms, _t in calls if mesh_ is g.view.cast.bar for m in ms]

    x = g.view.world(sx, 0)[0]
    floor = g.view.world(0, g.arena[2])[1]
    full = bars(1.0, True)
    assert list(b.strike_rects())                                  # it hurts now
    widest = max(np.linalg.norm(m[:3, 0]) for m in full)
    assert widest == pytest.approx(22 / M, rel=0.02)
    assert all(m[0, 3] == pytest.approx(x) and m[1, 3] == pytest.approx(floor) for m in full)
    late = bars(1.31, True)
    assert not list(b.strike_rects())                              # no longer: it is thinning away
    assert max((np.linalg.norm(m[:3, 0]) for m in late), default=0.0) < widest * 0.7
    warned = bars(0.6, False)
    tall = [m for m in warned if np.linalg.norm(m[:3, 1]) > 1]
    assert max(np.linalg.norm(m[:3, 0]) for m in tall) < 0.1         # only a thread, before it falls


def test_loose_slabs_shake_go_and_fade_back(staged):
    app, look = staged
    g = _play(app, 1)
    cell = g.crumble_cells[len(g.crumble_cells) // 2]
    c, r = cell
    g.player.teleport(c * 40 + 20 - 200, r * 40)
    g.cam.snap(c * 40, r * 40)
    v = g.view

    def slab():
        calls = look(g)
        x = v.world(c * 40 + 20, 0)[0]
        y = g.m.rows - r - 0.5
        return [(m, t) for mesh_, _mat, ms, ts in calls if mesh_ is v.stage.crumble
                for m, t in zip(ms, ts, strict=True) if abs(m[0, 3] - x) < 0.2 and abs(m[1, 3] - y) < 0.2]

    (m, t), = slab()
    assert t[3] == 1.0 and m[0, 3] == pytest.approx(v.world(c * 40 + 20, 0)[0])
    g.crumble[cell] = 0.25
    (m, t), = slab()
    assert t[3] == 1.0 and m[1, 3] < g.m.rows - r - 0.5             # sinking a little
    del g.crumble[cell]
    g.m.grid[r][c] = 0
    g.gone[cell] = 2.0
    assert not slab()
    g.gone[cell] = 0.1
    (m, t), = slab()
    assert 0.6 < t[3] < 0.9                                         # on its way back, not there yet


def test_the_seal_hangs_on_every_cell_that_blocks(staged):
    app, look = staged
    g = _play(app, 2)
    g.player.teleport(g.arena[0] + 6 * 40 + 60, g.arena[2])
    g.cam.snap(g.player.cx, g.player.feet - 120)
    assert not [c for c in look(g) if c[1] is g.view.stage.seal_mat]
    g._seal_arena()
    calls = look(g)
    v = g.view
    strands = [ms for mesh_, _mat, ms, _t in calls if mesh_ is v.stage.seal["seal"]][0]
    want = {(round(v.world(c * 40 + 20, 0)[0], 3), round(g.m.rows - r - 1.0, 3)) for c, r in g.seal_cells}
    assert {(round(float(m[0, 3]), 3), round(float(m[1, 3]), 3)) for m in strands} == want and len(want) > 6
    assert g.exit_open is False and len(v.r.lights) <= 64
    g._unseal()
    assert not [c for c in look(g) if c[1] is v.stage.seal_mat]


def test_endless_stays_put_when_the_map_slides(staged):
    app, look = staged
    g = _play(app, mode="Endless")
    v = g.view
    look(g)
    p = g.player
    shifts = 0
    for _ in range(90):
        p.b.x += 160
        g.cam.x += 160
        before = (v.world(p.cx, p.feet), v.world(g.motes[-1].x, g.motes[-1].y) if g.motes else None, g.shifted)
        mote = g.motes[-1] if g.motes else None
        g._extend()
        if g.shifted != before[2]:
            shifts += 1
            assert v.world(p.cx, p.feet) == pytest.approx(before[0])
            if mote is not None:
                assert v.world(mote.x, mote.y) == pytest.approx(before[1])
        look(g)
        span = v.course.pieces
        assert span[0].x0 <= v.at[0] - v.half_w and span[-1].x1 >= v.at[0] + v.half_w     # ground right across
        assert len(span) < 14
    assert shifts >= 1


def test_nothing_moves_until_the_stage_is_ready(staged):
    app, look = staged
    from arcadium.engine.ahead import Ahead

    app.launch(by_id("spectre_hunter"), "Endless")
    g = app.current_game
    kit = g.view.kit
    real, kit.ahead = kit.ahead, Ahead(threaded=True)
    try:
        gate = threading.Event()
        kit.ahead.ask("cast", lambda: gate.wait(20) and real.get("cast", kit._cast))
        g.view.loaded = False
        g.started = True
        before = (g.player.b.x, g.stage_time, random.getstate())
        _tap(pygame.K_RIGHT)
        app.step(5)
        assert not g.view.loaded and (g.player.b.x, g.stage_time, random.getstate()) == before
        gate.set()
        kit.ask(*g.view.place)
        end = time.time() + 60
        while not g.view.loaded and time.time() < end:
            app.step(1)
            time.sleep(0.01)
        assert g.view.loaded
        app.step(3)
        assert g.stage_time > before[1]
        _tap(pygame.K_RIGHT, False)
    finally:
        kit.ahead = real


def test_the_next_stage_is_made_behind_the_results(staged):
    app, look = staged
    g = _play(app, 0)
    asked = []
    g.view.kit.ask = lambda theme, stage=None: asked.append((theme, stage))
    look(g)
    assert not asked
    g.over = True
    look(g)
    assert asked == [(L.STAGES[1]["theme"], 1)]
    del g.view.kit.ask


def test_both_windows_play_the_same_game(app, engine_app):
    """The same seed and the same keys: the same world, random number for random number."""
    keys = {5: (pygame.K_RIGHT, True), 60: (pygame.K_SPACE, True), 70: (pygame.K_SPACE, False), 90: (pygame.K_UP, True),
            110: (pygame.K_UP, False), 130: (pygame.K_SPACE, True), 215: (pygame.K_SPACE, False)}

    def run(a, mode, stage):
        a.storage.game("spectre_hunter")["seen_help"] = True
        a.storage.game_data("spectre_hunter")["unlocked"] = 6
        pygame.event.clear()
        a.launch(by_id("spectre_hunter"), mode)
        g = a.current_game
        random.seed(77)
        g.rng = random.Random(77) if mode == "Endless" else getattr(g, "rng", None)
        g.start_endless() if mode == "Endless" else g.begin_stage(stage)
        if g.view is not None:
            g.view.r = _Recorder(g.view.r)
        out = []
        for i in range(240):
            if i in keys:
                _tap(*keys[i])
            a.step(1)
            if i % 40 == 39:
                out.append((round(g.player.b.x, 3), round(g.player.b.y, 3), g.player.hp, g.score, len(g.enemies),
                            [(e.kind, round(e.x, 2), round(e.y, 2)) for e in g.enemies[:6]], len(g.bolts), round(g.cam.x, 2)))
        _tap(pygame.K_RIGHT, False)
        a.step(1)
        a.back_to_hub()
        return out

    for mode, stage in (("Story", 1), ("Endless", None)):
        assert run(app, mode, stage) == run(engine_app, mode, stage)


def test_a_cleared_stage_opens_the_next_and_a_run_is_scored(staged):
    app, look = staged
    app.storage.game_data("spectre_hunter")["unlocked"] = 1
    g = _play(app, 0)
    look(g)
    g.player.teleport(*g.exit_pos)
    app.step(30)
    assert g.over and app.storage.game_data("spectre_hunter")["unlocked"] == 2
    g = _play(app, mode="Endless")
    look(g)
    g.motes_got = 3
    g._finish_endless()
    app.step(4)
    assert g.over and g.score == 3 + int(g.distance)


def test_a_daily_run_is_the_same_in_both_windows(app, engine_app):
    from arcadium.core.progress import DailyChallenge

    day = DailyChallenge(datetime.date(2031, 3, 4), "spectre_hunter", "Endless", 7)
    snaps = []
    for a in (app, engine_app):
        a.launch(by_id("spectre_hunter"), "Endless", daily=day)
        g = a.current_game
        for _ in range(12):                                        # walk the course being laid
            g.player.b.x += 400
            g._extend()
        snaps.append(([bytes(row) for row in g.m.grid], g.gen_col, g.shifted, [(e.kind, e.x, e.y) for e in g.enemies],
                      random.random()))
    assert snaps[0] == snaps[1]
