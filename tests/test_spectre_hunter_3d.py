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
from arcadium.games.spectre_hunter import art3d, cast3d, hud3d, menu3d, stage3d
from arcadium.games.spectre_hunter import game as sh
from arcadium.games.spectre_hunter import levels as L
from arcadium.games.spectre_hunter.surfaces3d import Surfaces

from .conftest import close_engine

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
    cards = [pygame.Rect(menu3d.press_rect(i, size)) for i in range(6)]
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
    random.seed(3)                                                    # a launch shuffles, so only now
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
    close_engine(a)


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

    x, y, w, h = menu3d.card_rect(4, g.view_size)
    press(x + w / 2, y + h / 2)
    app.step(1)
    assert g.state == "select"                                    # locked
    press(0, 0, False)
    x, y, w, h = menu3d.card_rect(1, g.view_size)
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


def test_a_boss_flat_out_is_drawn_along_its_hit_box():
    """Face first and as low as it hits: whoever clears the figure's body clears the box, and only cloth trails behind."""
    for name in ("duchess", "regent"):
        boss = cast3d.Boss(kind=name)
        e = A.Boss.__new__(A.Boss)
        e.__dict__.update(x=0.0, y=0.0, st=0.0, dying=0.0, state="dashing")
        for e.face in (-1, 1):
            r = e.touch_rect()
            for t in np.linspace(0.0, 7.0, 40):
                pieces = boss.pose("dash", t, e.face, lean=1.0)
                body = np.concatenate([q.positions @ m[:3, :3].T + m[:3, 3] for q, _mat, m, *_ in pieces
                                       if any(q is k for k in (boss.bodice, boss.mask, boss.sash))])[:, :2] * (M, -M)
                lo, hi = body.min(axis=0), body.max(axis=0)
                assert lo[0] > r.left - 8 and hi[0] < r.right + 8 and lo[1] > r.top - 8 and hi[1] < r.bottom + 8, (name, t)
                assert lo[0] < r.left + 12 if e.face < 0 else hi[0] > r.right - 12, (name, t)          # its face leads
                assert hi[0] - lo[0] > 0.8 * r.w and hi[1] - lo[1] > 0.5 * r.h, (name, t)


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


# ---------------------------------------------------------------- feel: sound
def test_the_loops_repeat_without_a_seam():
    from arcadium.games.spectre_hunter import sound

    rate = 22050
    for key, make in sound.loops().items():
        x = make(rate)
        step = np.abs(np.diff(x, axis=0)).mean(axis=0).max()
        assert np.abs(x[0] - x[-1]).max() < step * 5 + 1e-3, key
        assert x.dtype == np.float32 and 0.3 < np.abs(x).max() <= 0.55 and abs(x.mean()) < 0.01, key
    places = {spec["theme"] for spec in L.STAGES} | set(sh.ENDLESS_THEMES)
    assert places == set(sound.BEDS) == set(sound.BED_LEVEL) == set(sound.FAR) == set(sound.STEPS)
    named = {*sound.STEPS.values(), *sound.BREAKS, *(n for n, _v in sound.GOES.values()), *(f[0] for f in sound.FAR.values())}
    assert named <= set(sound.SHOTS)


class _Ears:
    """Records what the game asks the audio and the gamepad for."""

    def __init__(self, g, monkeypatch):
        self.loops, self.plays, self.rumbles = {}, [], []
        monkeypatch.setattr(g.app.audio, "loop", lambda key, make, volume, pan=0.0: self.loops.__setitem__(key, (volume, pan)))
        monkeypatch.setattr(g.app.audio, "play", lambda name, volume=1.0, pitch=1.0, pan=0.0, cooldown=0.0:
                            self.plays.append((name, volume, pitch, pan)))
        monkeypatch.setattr(g.input, "rumble", lambda low, high, ms: self.rumbles.append((low, high, ms)))

    def named(self, name):
        return [p for p in self.plays if p[0] == name]


def _classic(app, stage=0):
    app.storage.game("spectre_hunter")["seen_help"] = True
    app.storage.game_data("spectre_hunter")["unlocked"] = 6
    app.launch(by_id("spectre_hunter"), "Story")
    g = app.current_game
    g.begin_stage(stage)
    g.started = True
    g.enemies = [e for e in g.enemies if e.kind == "boss"]
    return g


def test_each_place_has_its_own_air_and_never_more_loops_than_there_are_channels(app, monkeypatch):
    from arcadium.core.audio import LOOP_CHANNELS

    for i, spec in enumerate(L.STAGES):
        g = _classic(app, i)
        ears = _Ears(g, monkeypatch)
        p = g.player
        g.enemies += [A.Wisp(g, p.cx + 100, p.cy - 90), A.Poltergeist(g, p.cx - 200, p.cy - 150)]
        if g.boss is not None:
            g.boss.engaged = True
        p.charge = 0.5
        g._sounds(1 / 60)
        assert [k for k in ears.loops if k.startswith("sh_air_")] == [f"sh_air_{spec['theme']}"]
        assert len(ears.loops) <= LOOP_CHANNELS and {"sh_wisp", "sh_moan"} <= set(ears.loops)
        assert (f"sh_{spec['boss']}" in ears.loops) if g.boss is not None else not {"sh_duchess", "sh_regent"} & set(ears.loops)
        assert set(ears.loops) <= set(g._loops)


def test_the_hum_rises_as_the_blaster_charges(app, monkeypatch):
    g = _classic(app)
    ears = _Ears(g, monkeypatch)
    levels = []
    for charge in (0.0, 0.1, 0.5, 1.0):
        ears.loops.clear()
        g.player.charge = charge
        g._sounds(1 / 60)
        hum = {k: v for k, (v, _p) in ears.loops.items() if k.startswith("sh_hum")}
        levels.append(sum(hum.values()))
    assert levels[0] == 0.0 and levels == sorted(levels) and max(hum, key=hum.get) == "sh_hum2"


def test_spectres_are_heard_where_they_are(app, monkeypatch):
    g = _classic(app)
    ears = _Ears(g, monkeypatch)
    g.view_cx = g.player.cx
    heard = {}
    for dx in (-500, 0, 500, 1400):
        ears.loops.clear()
        g.enemies = [A.Wisp(g, g.player.cx + dx, g.player.cy)]
        g._sounds(1 / 60)
        heard[dx] = ears.loops["sh_wisp"]
    assert heard[-500][1] < 0 < heard[500][1] and heard[0][1] == 0.0
    assert heard[0][0] > heard[500][0] > heard[1400][0] == 0.0
    g.hear("sh_warn", g.view_cx + 400, 0.5)
    g.hear("sh_warn", g.view_cx + 2400, 0.5)                            # too far off to be heard at all
    assert len(ears.named("sh_warn")) == 1 and ears.named("sh_warn")[0][3] > 0.2


def test_footfalls_follow_the_stride_on_what_the_place_is_paved_with(app, monkeypatch):
    for stage, name in ((0, "sh_step_stone"), (1, "sh_step_grass"), (3, "sh_step_slate")):
        g = _classic(app, stage)
        ears = _Ears(g, monkeypatch)
        p = g.player
        start = p.anim
        monkeypatch.setattr(g, "_controls", lambda: _going_right())
        for _ in range(60):
            g.update(1 / 60)
        assert p.b.on_ground and abs(len(ears.named(name)) - (p.anim - start) / 4) <= 1.5
        assert len({pitch for _n, _v, pitch, _p in ears.named(name)}) == 2         # one foot, then the other


def _going_right():
    c = A.Controls()
    c.move = 1.0
    return c


def test_moments_are_heard_and_felt(app, monkeypatch):
    g = _classic(app)
    ears = _Ears(g, monkeypatch)
    p = g.player
    p.b.y -= 300
    p.b.on_ground, p.b.vy = False, 700.0
    for _ in range(60):
        g.update(1 / 60)
        if p.b.on_ground:
            break
    assert ears.named("sh_thud") and ears.rumbles[-1][0] > 0.1            # a long fall lands hard
    for cls, name in ((A.Wisp, "sh_snuff"), (A.Shade, "sh_shade_out"), (A.Poltergeist, "sh_wail"), (A.Bat, "sh_squeak")):
        cls(g, p.cx + 100, p.cy).hurt(g, 9, 1)
        assert ears.named(name), name
    for k, name in enumerate(("sh_paper", "sh_glass", "sh_clang")):
        g._break_shot(A.EShot(p.cx, p.cy, 0, 0, "object", k))
        assert ears.named(name), name
    g.add_beam(p.cx, p.cy, 0.0)
    beam = ears.rumbles[-1]
    p.inv = 0.0
    g.hurt_player(1, p.cx + 10)
    assert ears.rumbles[-1][0] > beam[0] > 0
    p.inv, p.hp = 0.0, 1
    g.hurt_player(1, p.cx + 10)
    assert ears.rumbles[-1] == sh.RUMBLE["fallen"] and p.dead
    g.respawn()
    assert ears.named("sh_kindle")


def test_the_air_holds_through_a_hitstop_and_far_sounds_keep_their_own_time(app, monkeypatch):
    g = _classic(app, 4)
    ears = _Ears(g, monkeypatch)
    g.hitstop(0.2)
    g.update(1 / 60)
    assert g.frozen and "sh_air_vaults" in ears.loops
    state = random.getstate()
    for _ in range(1200):
        g._sounds(1 / 60)
    assert 3 <= len(ears.named("sh_drip")) <= 16 and random.getstate() == state


# ---------------------------------------------------------------- feel: moments in 3D
def test_every_moment_the_game_tells_of_is_shown():
    import re
    from pathlib import Path

    from arcadium.games.spectre_hunter.view3d import PASSING, SpectreView

    told = set()
    for name in ("game.py", "actors.py"):
        told |= set(re.findall(r'\.fx\(\s*"(\w+)"', (Path(sh.__file__).parent / name).read_text()))
    shown = {n[4:] for n in dir(SpectreView) if n.startswith("_on_")}
    assert told == shown
    assert set(sh.RUMBLE) <= told
    assert set(PASSING) == {"wisp", "shade", "poltergeist", "bat"}


def _count(fx):
    return sum(len(pool.alive) for pool in fx.pools)


def test_moments_leave_something_in_the_air(staged):
    app, look = staged
    g = _play(app, 1)
    g.enemies = []
    look(g)
    v, p = g.view, g.player
    assert not g.particles.items
    x, y = v.world(p.cx, p.feet)
    for kind, kw in (("land", dict(force=1.0)), ("leap", {}), ("hurt", dict(way=1)), ("radiant", {}), ("lantern", {}),
                     ("ping", dict(vx=700.0, vy=0.0)), ("cave_in", {}), ("broken", dict(thing=0)), ("broken", dict(thing=1)),
                     ("broken", dict(thing=2)), ("broken", dict(thing=None)), ("fallen", {}), ("strike", {})):
        v.fx3d.clear()
        g.fx(kind, p.cx, p.feet - 30, **kw)
        app.step(1)
        look(g)
        assert _count(v.fx3d) >= 3, kind
        for pool in v.fx3d.pools:
            at = pool.pos[pool.alive]
            assert np.all(np.abs(at[:, 0] - x) < 2.0) and np.all(np.abs(at[:, 1] - y) < 3.0), kind
    assert not g.particles.items                                       # none of the classic window's flat ones
    # solid bits come to rest on the ground, not under it
    v.fx3d.clear()
    g.fx("broken", p.cx, p.feet + 4, thing=1)
    for _ in range(30):
        app.step(1)
        v._motion(1 / 60)
    chips = v.fx3d.chips
    assert len(chips.alive) and np.all(chips.pos[chips.alive, 1] >= y)


def test_the_particles_setting_thins_every_effect():
    from arcadium.games.spectre_hunter.effects3d import Effects

    few, all_ = Effects(3, 0.4), Effects(3, 1.0)
    for fx in (few, all_):
        fx.beam((0.0, 1.0), (12.0, 1.0))
        fx.smash(0, 0.0, 1.0, 0.0)
        fx.finale(0.0, 5.0, (255, 120, 200))
    for a, b in zip(few.pools, all_.pools, strict=True):
        assert len(a.alive) <= 0.7 * len(b.alive) or len(b.alive) < 6
    assert len(few.rings) == len(all_.rings)                           # what tells you something stays


def test_a_moment_nobody_saw_is_forgotten(staged):
    app, look = staged
    g = _play(app, 0)
    look(g)
    v = g.view
    v.fx3d.clear()
    g.fx("fallen", g.player.cx, g.player.cy)
    g.time += 1.0                                                      # a second went by without a picture
    look(g)
    assert not v.fx3d.flashes and not v.moments and not v.fx3d.rings


def test_a_banished_spectre_is_seen_out(staged):
    from arcadium.games.spectre_hunter.view3d import PASSING

    app, look = staged
    g = _play(app, 0)
    p = g.player
    look(g)
    v = g.view
    for cls in (A.Wisp, A.Shade, A.Poltergeist, A.Bat):
        g.enemies = [cls(g, p.cx + 200, p.feet - 60 if cls is not A.Shade else p.feet)]
        app.step(1)
        where = v.world(g.enemies[0].cx, 0)[0]                        # (they drift)
        g.enemies[0].hurt(g, 9, 1)
        look(g)
        assert [q["who"] for q in v.passing] == [cls.kind]
        figure = getattr(v.cast, cls.kind)
        own = {id(part) for part in figure.pieces}
        once = sum(len(ms) for part, _mat, ms, _t in v.r.calls if id(part) in own)
        g.enemies = []                                                 # (it stays on the list for the hitstop)
        look(g)
        assert once == sum(len(ms) for part, _mat, ms, _t in v.r.calls if id(part) in own)
        sizes = []
        for _ in range(int(PASSING[cls.kind] * 60) + 4):
            at = [m for part, _mat, ms, _t in v.r.calls if id(part) in own for m in ms]
            if at:
                sizes.append(len(at))
                assert max(abs(m[0, 3] - where) for m in at) < 1.6, cls.kind
            app.step(1)
            look(g)
        assert len(sizes) >= PASSING[cls.kind] * 50 and not v.passing         # there to the end, and then gone


def test_the_flashes_are_among_the_lights_the_renderer_takes(staged):
    from arcadium.engine.renderer3d import MAX_LIGHTS

    app, look = staged
    g = _play(app, 5)
    g.player.teleport(g.arena[0] + 8 * 40, g.arena[2])
    g.cam.snap(g.player.cx, g.player.feet - 120)
    for _ in range(3):
        app.step(1)
    b = g.boss
    for _ in range(12):
        g.fx("awaken", b.x, b.y, col=b.spec["col"])
        g.add_beam(g.player.cx, g.player.cy, 0.0)
        g.fx("finale", b.x, b.y, col=b.spec["col"])
    look(g)
    v = g.view
    taken = {lt.position[:2] for lt in v.r.lights[:MAX_LIGHTS]}
    assert 4 <= len(v.fx3d.flashes) <= 8 and {(x, y) for x, y, *_ in v.fx3d.flashes} <= taken


def test_the_camera_is_knocked_and_springs_back(staged):
    app, look = staged
    g = _play(app, 0)
    look(g)
    v = g.view
    v._kick(6.0, 0.0)
    offs = []
    for _ in range(40):
        v._motion(1 / 60)
        offs.append(v.jolt[0])
    assert 0.05 < max(offs) < 0.25 and abs(offs[-1]) < 0.002
    # on a slow machine too
    v._kick(6.0, 0.0)
    for _ in range(12):
        v._motion(0.1)
        assert abs(v.jolt[0]) < 0.25
    assert abs(v.jolt[0]) < 0.01


def test_reduced_motion_keeps_the_camera_still(staged):
    app, look = staged
    app.settings["reduced_motion"] = True
    g = _play(app, 0)
    g.enemies = []
    look(g)
    v, p = g.view, g.player
    for kind, kw in (("beam", dict(end=(p.cx + 400, p.cy), aim=0.0)), ("land", dict(force=1.0)), ("hurt", dict(way=1))):
        g.fx(kind, p.cx, p.cy, **kw)
    p.hp, p.inv = 1, 0.0
    g.hurt_player(1, p.cx + 10)
    for _ in range(20):
        app.step(1)
        look(g)
        assert v.jolt == [0.0, 0.0] and v.push == 0.0 and v.at == pytest.approx(v.eye())
    assert p.dead and _count(v.fx3d)                                   # what happened is still shown


def test_an_ending_eases_the_camera_in_and_words_stay_in_place(staged):
    app, look = staged
    g = _play(app, 0)
    g.enemies = []
    look(g)
    v, p = g.view, g.player
    p.hp, p.inv = 1, 0.0
    g.hurt_player(1, p.cx + 10)
    for _ in range(50):
        app.step(1)
        look(g)
    assert 0.5 < v.push <= 1.0
    cam = v.r.camera
    for px, py in ((p.cx, p.feet), (p.cx + 300, p.feet - 200)):        # the hearts' and words' sums against the camera's
        q = cam.projection(16 / 9) @ cam.view() @ np.array([*v.world(px, py), 0, 1.0])
        w, h = v.ui_size
        assert v.project(px, py) == (pytest.approx((q[0] / q[3] + 1) * w / 2, abs=0.6), pytest.approx((1 - q[1] / q[3]) * h / 2, abs=0.6))


def test_the_hunter_turns_towards_you_and_eases_between_poses(staged):
    from arcadium.games.spectre_hunter.view3d import SETTLE, TURN, morph

    app, look = staged
    g = _play(app, 0)
    g.enemies = []
    p = g.player
    for _ in range(12):
        app.step(1)
        look(g)
    v = g.view
    hat = v.cast.hunter.brim

    def nose():
        """Which way the hat points, from the hunter's middle: x to the right, z towards you."""
        m = next(ms[0] for part, _mat, ms, _t in v.r.calls if part is hat)
        d = m[:3, :3] @ np.array([1.0, 0, 0])
        return d[0], d[2]

    assert nose()[0] > 0.6
    p.facing = -1
    seen = []
    for _ in range(int(TURN * 60) + 3):
        app.step(1)
        p.facing = -1
        look(g)
        seen.append(nose())
    assert max(z for _x, z in seen) > 0.85 and seen[-1][0] < -0.6       # past you, and round
    # a shot fired in the middle of a turn points where it goes at once
    p.facing, p.kick, p.aim, p.aim_t = 1, 1.0, 0.0, 0.3
    g.time += 1 / 60
    look(g)
    assert (v.cast.hunter.gun @ np.array([1.0, 0, 0, 0]))[0] > 0.99 and nose()[0] > 0.6
    # a change of pose takes SETTLE seconds, and pieces keep their size on the way
    a = np.array([m3_like(0.0), m3_like(2.0)])
    b = np.array([m3_like(1.0), m3_like(2.6)])
    for k in (0.0, 0.3, 0.7, 1.0):
        m = morph(a, b, k)
        assert np.allclose(np.linalg.norm(m[:, :3, :3], axis=1), 1.0, atol=1e-6)
        assert np.allclose(m[:, 0, 3], a[:, 0, 3] * (1 - k) + b[:, 0, 3] * k)
    assert np.allclose(morph(a, b, 0.0), a) and np.allclose(morph(a, b, 1.0), b) and 0.05 < SETTLE < 0.2


def m3_like(turn):
    from arcadium.engine import math3d as m3

    return m3.translate(turn, 0, 0) @ m3.rotate_y(turn)


def test_an_endless_fall_ends_on_the_ground_and_a_won_stage_walks_into_the_light(staged):
    app, look = staged
    g = _play(app, mode="Endless")
    g.enemies = []
    look(g)
    v, p = g.view, g.player
    app.step(20)
    look(g)
    floor = v.world(0, p.feet)[1]
    p.hp, p.inv = 1, 0.0
    g.hurt_player(1, p.cx + 10)
    assert g.over and p.dead
    highest = 0.0
    boot = v.cast.hunter.boot
    for _ in range(60):
        app.step(1)
        look(g)
        y = min(m[1, 3] for part, _mat, ms, _t in v.r.calls if part is boot for m in ms)
        highest = max(highest, y - floor)
    assert highest > 0.6 and abs(y - floor) < 0.4                       # knocked up, and back down on it
    g = _play(app, 0)
    look(g)
    v = g.view
    g.player.teleport(g.exit_pos[0] - 24, g.exit_pos[1])
    app.step(2)
    look(g)
    assert g.over
    torso, there = v.cast.hunter.torso, []
    for _ in range(58):
        app.step(1)
        look(g)
        there.append(next((t[0][3] for part, _mat, ms, t in v.r.calls if part is torso), 0.0))
    assert there[0] == pytest.approx(1.0, abs=0.01) and there[-1] < 0.1 and there == sorted(there, reverse=True)


@pytest.mark.parametrize("stage", range(6))
def test_the_air_of_a_place_drifts_across_the_whole_screen(staged, stage):
    app, look = staged
    g = _play(app, stage)
    g.enemies = [e for e in g.enemies if e.kind == "boss"]
    look(g)
    v = g.view
    air = v.airs[g.theme]
    seen = []

    class Tap:
        def draw_instanced(self, _mesh, _mat, mats, tints):
            assert len(mats) == len(tints) and np.isfinite(mats).all()
            seen.append(np.asarray(mats)[:, :3, 3])

    lamps = [(v.at[0] - 9, 4.0), (v.at[0] + 9, 4.0)]
    for t in np.arange(0.0, 12.0, 0.8):
        n = len(seen)
        air.draw(Tap(), v.cast, v.at[0], float(t), 16.0, stage3d.GROUND, lamps)
        assert len(seen) - n <= 2                                       # one draw, and ripples in the vaults
    at = np.concatenate(seen)
    assert np.all(np.abs(at[:, 0] - v.at[0]) < 19.5) and at[:, 0].min() < v.at[0] - 6 and at[:, 0].max() > v.at[0] + 6
    assert np.all(at[:, 1] > stage3d.GROUND - 2.5) and np.all(at[:, 1] < stage3d.GROUND + 13)


def test_a_boss_fight_is_the_same_in_both_windows(app, engine_app):
    """Every effect, death and sound on: still the same fight, random number for random number."""

    def run(a):
        a.storage.game("spectre_hunter")["seen_help"] = True
        a.storage.game_data("spectre_hunter")["unlocked"] = 6
        pygame.event.clear()
        a.launch(by_id("spectre_hunter"), "Story")
        g = a.current_game
        random.seed(5)
        g.begin_stage(2)
        g.started = True
        if g.view is not None:
            g.view.r = _Recorder(g.view.r)
        g.player.teleport(g.arena[0] + 8 * 40, g.arena[2])
        out = []
        for i in range(420):
            p = g.player
            if i % 90 == 30:
                g.add_beam(p.cx, p.cy, math.atan2(g.boss.y - p.cy, g.boss.x - p.cx))
            if i in (150, 260):
                g.boss.hurt(g, 13, 1)
            if i == 330 and not p.dead:
                p.inv = 0.0
                g.hurt_player(1, p.cx + 5)
            a.step(1)
            out.append((round(g.boss.x, 4), round(g.boss.y, 4), g.boss.hp, g.boss.state, p.hp, round(p.b.x, 4), len(g.eshots),
                        len(g.motes), g.kills))
        a.back_to_hub()
        return out, random.random()

    assert run(app) == run(engine_app)


# ---------------------------------------------------------------- interface: the menu, the HUD, the ends, the cover
@pytest.mark.parametrize("size", SHAPES)
def test_the_stage_menu_fits_every_screen(size):
    screen = pygame.Rect(0, 0, *map(int, size))
    cards = [menu3d.press_rect(i, size) for i in range(len(L.STAGES))]
    panel, play = menu3d.as_rect(menu3d.panel_rect(size)), menu3d.as_rect(menu3d.play_rect(size))
    assert screen.contains(panel) and panel.contains(play) and panel.collidelist(cards) < 0
    assert panel.bottom < size[1] - 60                                    # room for the key hints under it


def test_every_place_has_its_picture_and_every_stage_its_map():
    for i, spec in enumerate(L.STAGES):
        w, h = pygame.image.load(menu3d.FOLDER / f"{spec['theme']}.jpg").get_size()
        assert w == 2 * h >= 1280
        surf, marks = menu3d.chart(i)
        kinds = [what for what, _u, _v in marks]
        assert surf.get_size() == menu3d.MAP_SIZE and pygame.surfarray.array3d(surf).std() > 8
        assert kinds.count("start") == kinds.count("exit") == 1 and kinds.count("lantern") >= 2
        assert ("boss" in kinds) == bool(spec["boss"]) and all(0 < u < 1 and 0 < v < 1 for _w, u, v in marks)


def test_a_picture_fills_its_card_without_stretching():
    class Picture:
        size = (1280, 640)

    for w, h, zoom in ((570, 284, 1.0), (1920, 1080, 1.0), (300, 284, 1.1), (900, 200, 1.0)):
        u0, v0, u1, v1 = menu3d.cover(Picture, 0, 0, w, h, zoom, (0.7, 0.2))
        assert 0 <= u0 < u1 <= 1 + 1e-9 and 0 <= v0 < v1 <= 1 + 1e-9
        assert (u1 - u0) * 1280 / w == pytest.approx((v1 - v0) * 640 / h)


def test_the_chosen_place_stands_behind_the_menu(staged):
    app, look = staged
    app.storage.game_data("spectre_hunter")["unlocked"] = 3
    app.launch(by_id("spectre_hunter"), "Story")
    g = app.current_game
    v, menu = g.view, g.view.menu
    g.cursor = 1
    for _ in range(3):
        g.time += 0.1
        calls = look(g)
    assert v.dressed == 1 and len(calls) > 40 and menu.live == 1.0
    g.cursor = 5                                                          # not open yet: only its picture, darkened
    for _ in range(12):
        g.time += 0.1
        look(g)
    assert menu.shown == 5 and menu.live == 0.0 and v.dressed == 1
    x, y, w, h = menu3d.card_rect(5, g.view_size)
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(round((x + 40) / 3), round((y + 40) / 3)), button=1, touch=False))
    app.step(1)
    assert g.state == "select" and menu.refused[0] == 5 and menu.refused[1] < 0.2      # it shakes its head
    g.cursor = 2
    px, py = menu.play_rect().center
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(0, 0), button=1, touch=False))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(round(px / 3), round(py / 3)), button=1, touch=False))
    app.step(1)
    assert g.state == "play" and g.stage_idx == 2                          # the Play button starts the chosen one


def _hud(app, look, stage=0, mode="Story"):
    """A stage with nobody about, the HUD drawn once."""
    g = _play(app, stage, mode)
    g.enemies = [e for e in g.enemies if e.kind == "boss"]
    g.view.hud.tips_done.update(hud3d.TIPS)
    look(g)
    return g, g.view.hud


def test_hearts_break_and_mend_and_the_last_one_warns(staged):
    app, look = staged
    g, hud = _hud(app, look)
    p = g.player
    assert hud.hp == sh.MAX_HP and not hud.broke
    p.inv = 0.0
    g.hurt_player(1, p.cx + 10, "wisp")
    look(g)
    assert set(hud.broke) == {4} and hud.hurt_t < 0.1
    for _ in range(70):                                                    # every frame of it, past its end
        g.time += 1 / 60
        look(g)
    assert not hud.broke
    p.hp += 1
    look(g)
    assert set(hud.mended) == {4}
    beats = {round(hud.beat(), 2) for hud.t in np.linspace(0, 1, 30)}
    assert len(beats) > 8 and min(beats) >= 0 and max(beats) <= 1
    g.view.fresh()                                                         # another stage: nothing left over
    assert not hud.mended and hud.hp is None


def test_motes_fly_to_where_they_count(staged):
    app, look = staged
    for mode in ("Story", "Endless"):
        g, hud = _hud(app, look, mode=mode)
        p = g.player
        for k in range(3):
            g.collect_mote(A.Mote(p.cx + 9 * k, p.cy))
        look(g)
        assert g.motes_got == 3 and len(hud.flying) == 3
        for _ in range(8):
            g.time += 0.1
            look(g)
        assert not hud.flying and hud.oil.value > 0.03
    app.settings["reduced_motion"] = True
    g.collect_mote(A.Mote(p.cx, p.cy))
    assert not hud.flying and hud.beat() == 0.5


def test_a_lantern_lights_on_the_line_and_the_score_counts_up(staged):
    app, look = staged
    g, hud = _hud(app, look)
    g.lanterns[1]["lit"] = True
    g.score = 500
    look(g)
    assert set(hud.lit) == {1} and 0 <= hud.score.value < 500
    for _ in range(20):
        g.time += 0.1
        look(g)
    assert hud.score.value == pytest.approx(500, abs=1)


def test_a_boss_is_announced_and_its_bar_trails_the_damage(staged):
    app, look = staged
    g, hud = _hud(app, look, 2)
    assert hud.boss_t == 0 and hud.banner is None
    g._seal_arena()
    look(g)
    assert hud.banner[0] == "The Mourning Duchess" and not g.floaters.items
    g.time += 0.1
    look(g)
    boss = g.boss
    boss.inv = 0.0
    boss.hurt(g, 10, 1)
    look(g)
    assert hud.boss_lag == 1.0 > hud.boss_hp.target == pytest.approx(28 / 38)
    for _ in range(20):
        g.time += 0.1
        look(g)
    assert hud.boss_lag == pytest.approx(28 / 38, abs=0.01) == pytest.approx(hud.boss_hp.value, abs=0.02)
    boss.hp, boss.dying, boss.dead = 0, 3.0, True
    g.on_boss_dead(boss)
    look(g)
    assert hud.banner[0] == "The gate opens" and not any(f[2] == "The gate opens" for f in g.floaters.items)
    g.view.fresh()
    boss.engaged = False                                                   # it waits again: a full bar next time
    look(g)
    assert hud.boss_hp.value == 1.0 and hud.boss_t == 0.0


def test_hints_teach_each_thing_twice_and_show_the_device_in_use(staged):
    app, look = staged
    data = app.storage.game_data("spectre_hunter")
    for run in range(3):
        g = _play(app, 0)
        hud, p = g.view.hud, g.player
        g.enemies = [A.Wisp(g, p.cx + 300, p.cy - 90)]
        look(g)
        assert (hud.tip is not None and hud.tip[0] == "shoot") == (run < 2)
        assert data["tips"] == {"shoot": min(2, run + 1)}
    data["tips"] = "nonsense"                                              # a damaged save starts again
    g = _play(app, 0)
    g.enemies = [A.Wisp(g, g.player.cx + 300, g.player.cy - 90)]
    look(g)
    assert data["tips"] == {"shoot": 1}
    assert [hud3d.tip_key("shoot", d) for d in ("keyboard", "gamepad", "touch", "mouse")] == ["Space", "A", "Fire", "Click"]
    assert hud3d.tip_key("light", "keyboard") == ""
    for device, prompt in (("keyboard", "Press any key to start"), ("gamepad", "Press any button to start"),
                           ("touch", "Tap anywhere to start"), ("mouse", "Click to start")):
        assert hud3d.control_hints(device)[1] == prompt


def test_endless_marks_each_hundred_metres_and_a_new_best(staged):
    app, look = staged
    app.storage.submit("spectre_hunter", 150, "Endless", True)
    g, hud = _hud(app, look, mode="Endless")
    assert hud.best_at_start == 150 and not hud.beat_best
    g.max_x = g.start_x + 120 * sh.T
    g.score = 120
    look(g)
    assert hud.mile == 1 and not hud.beat_best
    g.score = 160
    look(g)
    assert hud.beat_best and hud.best_t < 0.1


def test_what_puts_the_lantern_out_gives_the_end_its_title(app):
    def hurt(stage, act):
        g = _classic(app, stage)
        g.player.inv, g.ended_by = 0.0, ""
        act(g, g.player)
        return g.ended_by

    def meet(cls):
        def act(g, p):
            e = cls(g, p.cx, p.cy)
            e.active = True
            e.update = lambda *_: None                                    # it stays on the hunter
            g.enemies = [e]
            g._update_actors(1e-4)
        return act

    def shot(kind):
        def act(g, p):
            g.eshots = [A.EShot(p.cx, p.cy, 0.0, 0.0, kind, 0)]
            g._update_shots(1e-4)
        return act

    def fall(g, p):
        p.b.y = g.m.height + 100
        g._player_bounds(1e-4)

    def spikes(g, p):
        c, r = next((c, r) for r in range(g.m.rows) for c in range(g.m.cols) if g.m.kind_at(c, r) == "hazard")
        p.teleport(c * sh.T + 20, (r + 1) * sh.T)
        g._hazards()

    for by, stage, act in (("wisp", 0, meet(A.Wisp)), ("bat", 0, meet(A.Bat)), ("poltergeist", 0, meet(A.Poltergeist)),
                           ("object", 0, shot("object")), ("orb", 0, shot("orb")), ("fall", 0, fall), ("spikes", 4, spikes)):
        assert hurt(stage, act) == by
        assert all(sh.ENDINGS[by])
    g = _classic(app, 0)
    assert g.ending() == ("Swallowed by the night", "")
    for by, (title, _tip) in sh.ENDINGS.items():
        g.ended_by = by
        assert g.ending()[0] == title and len(title) < 24


def test_an_endless_run_ends_with_what_did_it_and_a_press_moves_on(staged):
    app, look = staged
    g, hud = _hud(app, look, mode="Endless")
    g.player.hp, g.player.inv = 1, 0.0
    g.hurt_player(1, g.player.cx + 10, "bat")
    look(g)
    assert g._results["title"] == "Caught by a bat" and "dives" in g._results["subtitle"]
    app.step(4)
    _tap(pygame.K_SPACE)
    app.step(2)
    assert app.top is g                                                   # too soon: the fall is still showing
    _tap(pygame.K_SPACE, False)
    hud.end_t = 1.0
    app.step(1)
    _tap(pygame.K_SPACE)
    app.step(3)
    assert app.top is not g and app.top.role == "results"


def test_the_gate_adds_the_stage_up(staged):
    app, look = staged
    data = app.storage.game_data("spectre_hunter")
    data["stage_best"] = [900, 0, 0, 0, 0, 0]
    g, hud = _hud(app, look)
    g.motes_got, g.kills, g.shots_hit, g.player.shots, g.stage_time = 40, 10, 8, 10, 100.0
    g._finish_stage()
    look(g)
    assert dict(hud.tally) == {"Motes": 400, "Spectres": 250, "Time": 160, "Untouched": 500, "Aim": 240, "Cleared": 500}
    assert sum(points for _name, points in hud.tally) == g.score == data["stage_best"][0] == 2050
    assert hud.beaten and g._results["title"] == "Stage 1 clear" and g.result_label == "All stages"
    assert g._results["subtitle"] == "Lamplit streets: 2,050 points, your best yet"
    for t in (0.5, 1.0, 2.0, 3.5):
        hud.end_t = t
        look(g)
    app.step(int(60 * 4.4))
    assert app.top.role == "results"


def test_the_pause_menu_leads_back_to_the_stages(app):
    g = _classic(app, 1)
    (label, _icon, go), = g.pause_actions()
    assert label == "Choose a stage"
    go()
    app.step(1)
    assert app.current_game is not g and app.current_game.state == "select"
    app.launch(by_id("spectre_hunter"), "Endless")
    assert app.current_game.pause_actions() == []


def test_floating_words_the_hud_replaces_stay_in_the_classic_window(app):
    g = _classic(app, 2)
    g._seal_arena()
    g.on_boss_dead(g.boss)
    assert {"The Mourning Duchess", "The gate opens"} <= {f[2] for f in g.floaters.items}


def test_launcher_art_is_the_rendered_cover(app, monkeypatch):
    import arcadium.games.spectre_hunter as pkg
    from arcadium.gfx import covers
    from arcadium.hub.home import render_thumbnail

    assert pkg.COVER.exists()
    info = by_id("spectre_hunter")
    art = render_thumbnail(info, (320, 180), 1.0)
    covers.CACHE.clear()
    monkeypatch.setattr(pkg, "COVER", pkg.COVER.with_name("missing.jpg"))
    drawn = render_thumbnail(info, (320, 180), 1.0)                       # without the file, the drawing
    a, b = (pygame.surfarray.array3d(s).astype(int) for s in (art, drawn))
    assert np.abs(a - b).mean() > 10
    covers.CACHE.clear()
