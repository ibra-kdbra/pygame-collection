"""Lantern Maze in the engine window: the same rules and the same reach of light as the classic one, floors that are
ready before you get to them, a map drawn as you go, and a daily challenge that builds everybody the same mazes."""

import datetime
import math
import random

import numpy as np
import pygame
import pytest

from arcadium.core.progress import DailyChallenge
from arcadium.engine.canvas import Canvas, Strokes
from arcadium.games.base import by_id
from arcadium.games.lantern_maze import art3d, cast3d, chart3d, effects3d, hud3d, life3d, sound, view3d
from arcadium.games.lantern_maze import game as lm
from arcadium.games.lantern_maze.maze import Level, is_dim_floor, place_key
from arcadium.games.lantern_maze.motion3d import LIMIT, Motion
from arcadium.gfx.text import ellipsize

from .conftest import close_engine

STEP = 1 / 20


def _launch(app, mode="Explorer", seed=5):
    """Start a run whose mazes come from ``seed``, the way a daily challenge does."""
    app.launch(by_id("lantern_maze"), mode, daily=DailyChallenge(datetime.date(2026, 1, 1), "lantern_maze", mode, seed))


def _bot(g):
    """Walks to the nearest crystals and then to the portal: (turn, move, strafe, look), as the controls give them."""
    lv, me = g.level, (int(g.px), int(g.py))
    goals = [(int(c[0]), int(c[1])) for c in g.crystals][:0 if g.crystals_got else None] or [lv.exit]
    goal = min(goals, key=lambda q: abs(q[0] - me[0]) + abs(q[1] - me[1]))
    if me == goal:
        tx, ty = goal[0] + 0.5, goal[1] + 0.5
    else:
        far = lv._bfs(goal)
        n = min(lv.neighbors(*me), key=lambda c: far.get(c, 1e9))
        tx, ty = n[0] + 0.5, n[1] + 0.5
    a = (math.atan2(ty - g.py, tx - g.px) - g.ang + math.pi) % math.tau - math.pi
    return max(-1.0, min(1.0, a * 4)), (1.0 if abs(a) < 0.5 else 0.0), 0.0, 0.0


def _state(g):
    return (g.floor, g.state, round(g.px, 9), round(g.py, 9), round(g.ang, 9), round(g.fuel, 9), g.score, g.crystals_got, bytes(g.explored))


# ---------------------------------------------------------------- the rules (classic window, no GPU needed)
def test_the_classic_window_still_draws_itself(app):
    _launch(app)
    app.step(2)
    g = app.current_game
    assert g.view is None and not getattr(g, "native", False) and g.view_size == (lm.WIDTH, lm.HEIGHT)
    g.started = True
    c = g.crystals[0]
    g.px, g.py = c[0], c[1]
    g.update(STEP)
    assert any(it[2].startswith("+") for it in g.floaters.items), "it shows its own notes"
    g.draw(pygame.Surface((lm.WIDTH, lm.HEIGHT)))


def test_the_mazes_do_not_depend_on_how_you_got_there(app):
    """A daily challenge builds everybody the same floors, all the way down, however long they took over the last one."""
    runs = []
    for steps in (3, 90):
        _launch(app, seed=77)
        g = app.current_game
        g.started = True
        seen = []
        for _ in range(4):
            seen.append((bytes(g.level.grid), g.level.exit, [tuple(c) for c in g.level.crystals]))
            for _ in range(steps):
                g.fuel = 90
                g.update(1 / 60)                    # motes, drips and footsteps have a chance of their own
            g._new_floor()
        runs.append(seen)
        app.back_to_hub()
    assert runs[0] == runs[1]
    _launch(app, seed=78)
    assert bytes(app.current_game.level.grid) != runs[0][0][0], "another day, other mazes"


# ---------------------------------------------------------------- the engine window (GPU)
@pytest.fixture(scope="module")
def engine():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    try:
        a = App(headless=True, audio=False, engine=True, window_size=(480, 270), storage=Storage(memory=True))
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"no OpenGL here: {e}")
    if a.engine is None:
        pytest.skip("no OpenGL here")
    a.storage.game("lantern_maze")["seen_help"] = True
    yield a
    close_engine(a)


def _open(app, mode="Explorer", seed=5, floor=1, draw=False, started=True):
    """A run in the engine window. Unless ``draw``, everything but the 3D rendering itself takes place."""
    app.settings["reduced_motion"] = False
    if app.current_game is not None:
        app.back_to_hub()
    _launch(app, mode, seed)
    g = app.current_game
    r = g.view.r
    r.__dict__.pop("render", None)
    r.render = lambda _frame: None
    app.step(1)
    if floor > 1:
        g.floor = floor - 1
        g._new_floor()
    g.started, g.banner_t = started, 0.0
    app.step(1)
    if draw:
        app.step(20, STEP)                                  # until the window has faded in
        g.fuel, g.banner_t = 100.0, 0.0
        del r.render
    return g


def _picture(app):
    app.toasts.items.clear()
    app.step(1)
    return app.engine.read().astype(int)


def _stand(g, target, steps):
    """Stand up to ``steps`` cells away from a cell with nothing in between, looking at it."""
    best = None
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        for far in range(steps, 0, -1):
            if all(g.level.open(target[0] - dx * k, target[1] - dy * k) for k in range(1, far + 1)):
                if best is None or far > best[0]:
                    best = (far, target[0] - dx * far + 0.5, target[1] - dy * far + 0.5, math.atan2(dy, dx))
                break
    _far, g.px, g.py, g.ang = best
    g.view.back = 0.0
    return best[0]


@pytest.mark.parametrize("mode", ["Explorer", "Hardcore"])
def test_both_windows_play_the_same_game(app, engine, mode):
    """The same maze and the same steps give the same run: where you are, the oil, the score, what the map knows."""
    runs = []
    for a in (app, engine):
        if a is engine:
            g = _open(a, mode, seed=9)
        else:
            _launch(a, mode, 9)
            g = a.current_game
            a.step(1)
            g.started, g.banner_t = True, 0.0
            a.step(1)
        g._read_input = lambda g=g: _bot(g)
        seen = []
        for _ in range(40):
            a.step(12, 1 / 30)
            seen.append(_state(g))
        runs.append(seen)
    assert runs[0] == runs[1]
    assert runs[0][-1][6] > 0 and runs[0][-1][0] >= 1


def test_the_game_is_native_and_makes_way_for_the_view(engine):
    g = _open(engine)
    assert g.native and g.toast_corner and g.particles.limit == 0
    assert g.view_size == engine.engine.gfx.ui_size and g.caster is None
    c = g.crystals[0]
    g.px, g.py = c[0], c[1]
    engine.step(1)
    assert not g.floaters.items and g.view.hud.notes[-1].text.startswith("+")


def test_no_oil_burns_before_the_first_floor_shows(engine):
    g = _open(engine)
    fuel, g.view.loaded, keep = g.fuel, False, g.view.kit.warm
    g.view.kit.warm = lambda *a, **k: False
    try:
        engine.step(20)                                     # the loading picture
        assert g.fuel == fuel
    finally:
        g.view.kit.warm = keep
    engine.step(20)
    assert g.view.loaded and g.fuel < fuel


def test_the_lantern_shines_as_far_as_the_rules_say(engine, monkeypatch):
    g = _open(engine)
    reach = []
    real = art3d.lamp
    monkeypatch.setattr(art3d, "lamp", lambda place, at, far, glow: reach.append(far) or real(place, at, far, glow))
    for fuel in (100.0, 55.0, 20.0, 2.0):
        g.fuel = fuel
        engine.step(1)
        assert reach[-1] == pytest.approx(g.light_radius() * art3d.CELL)
    assert reach == sorted(reach, reverse=True)


def test_the_portals_light_goes_round_corners_only_for_explorers(engine):
    for mode, floor in (("Explorer", 3), ("Hardcore", 3)):
        g = _open(engine, mode, floor=floor)
        h = g.view.halls
        ex, ey = g.level.exit_pos()
        # somewhere from which the stones it lights can be seen, but not the portal
        spots = [(x, y) for y in range(g.level.gh) for x in range(g.level.gw)
                 if g.level.open(x, y) and h.lit_by_portal(x, y) and not h.see(x, y)[int(ey) * g.level.gw + int(ex)]]
        assert spots
        g.crystals.clear()
        g.px, g.py = spots[0][0] + 0.5, spots[0][1] + 0.5
        engine.step(1)
        blue = [lt for lt in g.view.r.lights if tuple(lt.color) == tuple(cast3d.PORTAL)]
        assert bool(blue) == (mode == "Explorer")
        _stand(g, g.level.exit, 2)
        engine.step(1)
        blue = [lt for lt in g.view.r.lights if tuple(lt.color) == tuple(cast3d.PORTAL)]
        assert len(blue) == 1 and blue[0].shadows == (mode == "Explorer")
        assert blue[0].range > 10 if mode == "Explorer" else blue[0].range < art3d.CELL


# ---------------------------------------------------------------- from floor to floor
def _into_the_portal(g):
    ex, ey = g.level.exit_pos()
    g.px, g.py = ex - 0.3, ey


def test_the_next_floor_is_ready_ahead_and_old_ones_go(engine):
    g = _open(engine, seed=21)
    kit = g.view.kit
    for floor in range(1, 5):
        assert (g.floor, g.view.floor) == (floor, floor)
        assert g.view.halls.level.grid == g.level.grid and g.view.halls.place is g.view.place
        kept = sorted(n[2] for n in kit.ahead._items if n[0] == "floor" and n[1] == g.view.run)
        assert kept == [floor, floor + 1]
        _into_the_portal(g)
        for _ in range(300):
            engine.step(1)
            if g.floor > floor and g.state == "play":
                break
    run = g.view.run
    engine.back_to_hub()
    assert not [n for n in kit.ahead._items if n[0] == "floor" and n[1] == run]


def test_the_portals_light_waits_for_a_floor_that_is_late(engine):
    g = _open(engine, seed=22)
    real, late = g.view.ready_for, [True]
    g.view.ready_for = lambda floor: not late[0] and real(floor)
    _into_the_portal(g)
    engine.step(150)
    assert g.state == "cleared" and g.floor == 1 and g.state_t == pytest.approx(lm.SWAP_AT)
    assert hud3d.veil(g.state_t) == 1.0, "and nothing shows but light"
    late[0] = False
    engine.step(60)
    assert g.floor == 2 and g.state == "play"


def test_the_way_through_ends_in_the_middle_of_the_light(engine):
    g = _open(engine, seed=23)
    _stand(g, g.level.exit, 1)
    ex, ey = g.level.exit_pos()
    g.px, g.py = ex - 0.58 * math.cos(g.ang), ey - 0.58 * math.sin(g.ang)
    engine.step(1)
    assert g.state == "cleared"
    far = []
    while g.state_t < 1.1:
        x, y, *_rest = g.view.stand()
        far.append(math.hypot(ex - x, ey - y) * art3d.CELL)
        engine.step(1)
    assert all(b <= a + 1e-6 for a, b in zip(far, far[1:], strict=False)), "straight in, never back"
    assert far[-1] == pytest.approx(view3d.INSIDE, abs=0.01) and view3d.INSIDE < 0.36, "inside the ball"


def test_the_veil_hides_the_change_of_floors():
    assert hud3d.veil(0.0) == 0.0 and hud3d.veil(0.76) == 1.0 and hud3d.veil(1.149) == 1.0
    assert hud3d.veil(1.151) > 0.99 and hud3d.veil(1.6) == 0.0


# ---------------------------------------------------------------- crystals, dust and chance
def test_a_crystal_flies_into_the_lantern_and_lights_it_up(engine):
    g = _open(engine, seed=8)
    g.show_map = False
    c = list(g.crystals[0])
    g.px, g.py = c[0], c[1] - 0.2
    engine.step(1)
    fx = g.view.fx3d
    assert len(fx.flying) == 1 and len(fx.sparks.alive)
    first = fx.at(fx.flying[0], g.view.flame)
    assert np.linalg.norm(first - (c[0] * 3, view3d.CRYSTAL_Y, c[1] * 3)) < 0.3
    frames = 0
    while fx.flying and frames < 60:
        engine.step(1)
        frames += 1
    assert 15 <= frames <= 25 and fx.flashes, "it arrives in about a third of a second, with a flash"
    engine.step(60)
    assert not fx.flashes


def test_the_view_never_touches_the_games_chance(engine):
    g = _open(engine, seed=8)
    g.fuel = 60.0
    engine.step(30)
    c = g.crystals[0]
    g.view.event("crystal", at=tuple(c), points=10, oil=9)
    state = random.getstate()
    for _ in range(5):
        g.view.draw(engine.engine.gfx)
    g.view.kit.halls(g.view._name(g.floor + 1))
    assert random.getstate() == state


def test_dust_hangs_in_the_air_and_not_in_the_stone(engine):
    g = _open(engine, seed=8)
    engine.step(60)
    dust = g.view.fx3d.dust
    at = dust.pos[dust.alive]
    assert len(at) > 20
    inside = [g.level.open(int(x / art3d.CELL), int(z / art3d.CELL)) for x, _y, z in at]
    assert np.mean(inside) > 0.95                           # a speck may drift into a wall, where it doesn't show


def test_fewer_particles_when_asked(engine):
    engine.settings["particles"] = 0.0
    try:
        g = _open(engine, seed=8)
        engine.step(30)
        assert not len(g.view.fx3d.dust.alive)
    finally:
        engine.settings["particles"] = 1.0


def test_reduced_motion_keeps_the_picture_still(engine):
    g = _open(engine, seed=8)
    engine.settings["reduced_motion"] = True
    try:
        g._read_input = lambda: (0.0, 0.0, 0.0, 0.0)
        g.walk_phase = 1.0
        assert g.view.stand() == (g.px, g.py, g.ang, art3d.EYE)
        c = g.crystals[0]
        g.px, g.py = c[0], c[1]
        engine.step(1)
        assert not g.view.fx3d.flying, "a crystal is simply gone"
        _into_the_portal(g)
        engine.step(20)
        assert g.state == "cleared" and g.view.stand()[:2] == (g.px, g.py), "no rush into the light"
    finally:
        engine.settings["reduced_motion"] = False


# ---------------------------------------------------------------- the map
def _edges(level, explored):
    """Lines the map should have: between air and stone, once both have been seen."""
    n = 0
    for y in range(level.gh):
        for x in range(level.gw):
            for dx, dy in ((1, 0), (0, 1)):
                a, b = (x, y), (x + dx, y + dy)
                if b[0] < level.gw and b[1] < level.gh and explored[a[1] * level.gw + a[0]] and explored[b[1] * level.gw + b[0]]:
                    n += level.open(*a) != level.open(*b)
    return n


def test_the_map_shows_what_has_been_seen_and_no_more(engine):
    g = _open(engine, seed=12, floor=4)
    g._read_input = lambda: _bot(g)
    m = g.view.hud.map
    per = None
    for _ in range(12):
        engine.step(20)
        g.fuel = 90
        lines = _edges(g.level, g.explored)
        inked = m.ink.count + sum(len(lot[1]) for lot in m.fresh)       # some of it is still soaking in
        per = per or inked / lines                          # what one line takes
        assert inked == per * lines
        assert int(m._done.sum()) == sum(1 for e in g.explored if e)
    assert 0 < sum(1 for e in g.explored if e) < g.level.gw * g.level.gh


def test_a_new_floor_starts_a_new_map(engine):
    g = _open(engine, seed=12)
    engine.step(5)
    before = g.view.hud.map.ink
    g._new_floor()
    engine.step(1)
    m = g.view.hud.map
    assert m.ink is not before and int(m._done.sum()) == sum(1 for e in g.explored if e)


def test_strokes_kept_and_drawn_again_look_the_same(engine):
    gfx = engine.engine.gfx
    c = gfx.canvas

    def draw(how):
        gfx.begin_ui()
        c.rect(0, 0, *gfx.ui_size, (10, 20, 30))
        kept = Strokes()
        if how == "kept":
            with c.record(kept):
                c.line(100, 100, 900, 500, 12, (250, 200, 90))
                c.ring(600, 400, 120, 9, (90, 200, 250))
            assert kept.count > 0
            c.replay(kept)
        else:
            c.line(100, 100, 900, 500, 12, (250, 200, 90))
            c.ring(600, 400, 120, 9, (90, 200, 250))
        c.rect(300, 300, 200, 200, (200, 40, 40, 128))
        c.end()
        return engine.engine.read().astype(int)

    assert isinstance(c, Canvas)
    a, b = draw("live"), draw("kept")
    assert a.max() > 200 and np.abs(a - b).max() == 0


# ---------------------------------------------------------------- pointer and touch, in the interface's pixels
def _press(g, x, y, device="mouse"):
    inp = g.input
    inp.last_device = device
    inp.mouse_pos, inp.mouse_rel = (x, y), (0, 0)
    inp.mouse_pressed.add(1)
    inp.mouse_held.add(1)
    try:
        return g._read_input()
    finally:
        inp.mouse_pressed.clear()
        inp.mouse_held.clear()


def test_the_edges_of_the_picture_turn_you_and_the_middle_walks(engine):
    g = _open(engine)
    w, h = g.view_size
    for x, zone, way in ((w * 0.05, "left", -1), (w * 0.95, "right", 1), (w * 0.5, "mid", 0)):
        turn, move, _strafe, _look = _press(g, x, h * 0.5)
        assert g.ptr_zone == zone and np.sign(turn) == way and (move > 0) == (zone == "mid")
    assert _press(g, w * 0.5, h * 0.95)[1] < 0, "the bottom of it backs away"


def test_the_buttons_are_where_they_are_drawn(engine):
    g = _open(engine)
    hud = g.view.hud
    assert g.show_map
    _press(g, *hud.map_rect().center)
    assert not g.show_map
    small = hud.map_rect()
    assert small.w < 200
    _press(g, *small.center)
    assert g.show_map
    g.spin = 0.0
    _press(g, *hud.turn_rect().center)
    assert g.spin == pytest.approx(math.pi)
    w, h = g.view_size
    for r in (hud.map_rect(), small, hud.turn_rect()):
        assert pygame.Rect(0, 0, w, h).contains(r)


def test_hardcore_has_no_map(engine):
    g = _open(engine, "Hardcore")
    engine.step(5)
    assert g.view.hud.map.ink.count == 0
    before = g.show_map
    _press(g, *g.view.hud.map_rect().center)
    assert g.show_map == before


def test_every_state_of_the_hud_draws(engine):
    g = _open(engine, started=False)
    for device in ("keyboard", "gamepad", "mouse", "touch"):
        g.input.last_device = device
        engine.step(4)
    g.started, g.combo, g.combo_t = True, 5, 4.0
    g.banner_t, g.banner_sub = 2.0, "Find the portal"
    g.show_map = False
    g.fuel = 5.0
    engine.step(20)
    g.view.loaded = False
    g.view.hud.loading(engine.engine.gfx, STEP)
    g.view.loaded = True


# ---------------------------------------------------------------- what it looks like
DEEP = 16                                                   # the first dim floor


@pytest.mark.parametrize("floor", [1, 2, 3, 4, DEEP])
def test_walls_crystals_and_the_portal_can_be_told_apart_at_the_last_drop(engine, floor):
    """Hardcore, 1% of oil: the wall beside you still shows, the dark ahead is dark, a crystal and the portal stand out."""
    g = _open(engine, "Hardcore", seed=7, floor=floor, draw=True)
    g.view.show_hud = False
    g.view.fx3d.density = 0.0
    g.view.fx3d.clear()

    def look(target, steps):
        far = _stand(g, target, steps)
        g.fuel = 1.5
        engine.step(3)
        g.fuel = 1.5
        img = _picture(engine)
        h, w = img.shape[:2]
        cam = art3d.camera(g.px, g.py, g.ang)
        vp = cam.projection(w / h) @ cam.view()

        def patch(x, y, z, r):
            p = vp @ np.array([x, y, z, 1.0])
            px, py = (p[0] / p[3] * 0.5 + 0.5) * w, (0.5 - p[1] / p[3] * 0.5) * h
            return img[int(max(0, py - r)):int(py + r), int(max(0, px - r)):int(px + r)].reshape(-1, 3)

        return far, img, patch

    small = [c for c in g.crystals if c[2] == 0]
    c = max(small, key=lambda c: _stand(g, (int(c[0]), int(c[1])), 3))
    _far, img, patch = look((int(c[0]), int(c[1])), 3)
    gem = patch(c[0] * 3, view3d.CRYSTAL_Y, c[1] * 3, 4)
    wall = img[90:180, 0:80].reshape(-1, 3)                 # beside you, on the left
    assert np.median(wall.max(axis=1)) > 14, "the wall beside you"
    assert gem.max() > 150 and gem.max() > 1.5 * np.median(wall.max(axis=1)), "the crystal"
    assert gem[:, 2].mean() > gem[:, 0].mean() * 1.15, "cold against the lantern's warm stone"
    ex, ey = g.level.exit_pos()
    _far, img, patch = look(g.level.exit, 2)
    ball = patch(ex * 3, cast3d.CORE_Y, ey * 3, 3)
    assert ball[:, 2].mean() > 150 and ball[:, 2].mean() > ball[:, 0].mean() * 1.3, "the portal is blue and bright"


def test_the_lantern_goes_out_and_then_it_is_dark(engine):
    g = _open(engine, seed=5, draw=True)
    g.view.show_hud = False
    g.crystals.clear()
    lit = _picture(engine).mean()
    g.fuel = 0.001
    r = g.view.r
    light = []
    for until in (0.5, 1.42):
        r.render = lambda _frame: None
        while g.state_t < until:
            engine.step(1)
        assert g.state == "dying"
        del r.render
        light.append(_picture(engine).mean())
    assert lit > light[0] > light[1] and light[1] < 0.5


def test_nothing_shines_through_a_seam(engine):
    """There is nothing behind the stone: what shows between two pieces is black."""
    g = _open(engine)
    env = g.view.kit.env
    assert set(np.frombuffer(env.background.read(), np.uint8)[:3]) == {0}


def test_a_very_wide_window_does_not_stretch():
    assert art3d.lens(16 / 9) == art3d.FOV and art3d.lens(4 / 3) == art3d.FOV
    assert art3d.lens(21 / 9) == art3d.FOV
    assert 54 <= art3d.lens(32 / 9) < art3d.lens(2.6) < art3d.FOV
    assert art3d.spread(32 / 9, art3d.lens(32 / 9)) < math.radians(62)


def test_the_rings_open_square_to_whoever_comes_in():
    portal = cast3d.Portal(None)
    for way in (0.0, 1.1, 2.6, -2.0):
        toward = (math.cos(way), math.sin(way))
        opened = portal.pose(3.0, opening=1.0, toward=toward)
        rings = [m for part, _mat, m, _t in opened if any(part is r for r in portal.rings)]
        assert len(rings) == 3
        for m in rings:
            axle = m[:3, 1] / np.linalg.norm(m[:3, 1])
            assert abs(axle @ np.array([toward[0], 0.0, toward[1]])) > 0.999
            assert np.linalg.norm(m[:3, 0]) == pytest.approx(1.9, abs=1e-3)
    shut = [m for _p, _mat, m, _t in portal.pose(3.0)]
    ajar = [m for _p, _mat, m, _t in portal.pose(3.0, opening=1e-4)]
    assert max(np.abs(a - b).max() for a, b in zip(shut, ajar, strict=True)) < 0.01, "and swing from where they were"


def test_the_effects_fill_no_more_than_their_pools():
    fx = effects3d.Effects(3)
    for _ in range(200):
        fx.take(1, (1.0, 1.0, 1.0), 0.0)
        fx.update(1 / 60, (1.5, 1.6, 1.5), (1.8, 1.4, 1.5), lambda x, z: True, portal=(3.0, 0.0, 3.0))
    assert len(fx.sparks.alive) <= 220 and len(fx.flashes) <= 4 and len(fx.lights()) == len(fx.flashes)
    fx.clear()
    assert not len(fx.sparks.alive) and not fx.flying and not fx.lights()


def test_old_paper_is_pale_in_the_middle_and_burnt_at_the_edges():
    img = hud3d.parchment(64)
    assert img.shape == (64, 64, 4) and (img[4:-4, 4:-4, 3] == 255).all()
    rim = hud3d.parchment(256)[2:5, 20:-20, 3]
    assert rim.min() == 0 and rim.max() == 255, "worn away in places, and not in others"
    assert img[20:44, 20:44, :3].mean() > img[0, :, :3].mean() + 30


def test_leaving_a_game_and_starting_another(engine):
    first = _open(engine, seed=31)
    run = first.view.run
    g = _open(engine, seed=32)
    kit = g.view.kit
    assert kit is first.view.kit and g.view.run == run + 1
    runs = [n[1] for n in kit.ahead._items if n[0] == "floor"]
    assert runs.count(run) == 0 and runs.count(run + 1) == 2, "the first one's floors are gone"


# ---------------------------------------------------------------- feel: sound
def test_the_loops_repeat_without_a_seam():
    rate = 22050
    for key, make in sound.loops().items():
        x = make(rate)
        step = np.abs(np.diff(x, axis=0)).mean(axis=0).max()
        assert np.abs(x[0] - x[-1]).max() < step * 5 + 1e-3, key
        assert x.dtype == np.float32 and 0.3 < np.abs(x).max() <= 0.55 and abs(x.mean()) < 0.01, key


def test_every_sound_the_game_asks_for_exists_and_is_clean():
    import re
    from pathlib import Path

    places = set(art3d.PLACES)
    assert places == set(sound.BEDS) == set(sound.BED_LEVEL) == set(sound.FAR) == set(sound.STEPS) == set(life3d.VISITS)
    asked = {name for what, _least, _most in sound.FAR.values() for name, _v in what} | set(sound.SOON) | set(sound.STEPS.values())
    for name in ("game.py", "view3d.py", "life3d.py"):
        asked |= set(re.findall(r'"(lm_\w+)"', (Path(lm.__file__).parent / name).read_text()))
    assert asked - set(sound.loops()) - {"lm_portal_wash", "lm_black", "lm_white"} == set(sound.SHOTS)
    for name, recipe in sound.SHOTS.items():
        signal, loudness, room = recipe(22050, np.random.default_rng(1), 1.0)
        assert np.isfinite(signal).all() and 0.03 < len(signal) / 22050 < 4.0 and np.abs(signal).max() > 0, name
        assert -40.0 < loudness < 0.0 and 0.0 <= room <= 1.0, name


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

    def clear(self):
        self.loops, self.plays, self.rumbles = {}, [], []


def _classic(app, floor=1, mode="Explorer", seed=5):
    _launch(app, mode, seed)
    g = app.current_game
    if floor > 1:
        g.floor = floor - 1
        g._new_floor()
    g.started = True
    return g


def _pass(g, seconds, move=0.0, turn=0.0):
    g._read_input = lambda: (turn, move, 0.0, 0.0)
    for _ in range(round(seconds * 60)):
        g.update(1 / 60)


def _hall(g, least=5):
    """Stand at one end of the longest straight way on the floor, looking down it."""
    lv, best = g.level, (0,)
    for y in range(1, lv.gh - 1):
        for x in range(1, lv.gw - 1):
            for dx, dy in life3d.SIDES:
                n = 0
                while lv.open(x + dx * n, y + dy * n):
                    n += 1
                if n > best[0]:
                    best = (n, x, y, dx, dy)
    n, x, y, dx, dy = best
    assert n >= least
    g.px, g.py, g.ang = x + 0.5, y + 0.5, math.atan2(dy, dx)
    return n


def test_a_foot_lands_twice_in_a_stride_on_the_ground_that_is_there(app, monkeypatch):
    for floor, step in ((1, "lm_step_stone"), (2, "lm_step_brick"), (3, "lm_step_earth"), (4, "lm_step_water"), (16, "lm_step_rock")):
        g = _classic(app, floor)
        _hall(g)
        g.crystals.clear()
        ears = _Ears(g, monkeypatch)
        walked = g.walked
        _pass(g, 1.2, move=1.0)
        steps = ears.named(step)
        assert abs(len(steps) - (g.walked - walked) * lm.STRIDE / math.pi) <= 1.0 and len(steps) >= 2, floor
        assert all(a[3] * b[3] < 0 for a, b in zip(steps[:-1], steps[1:], strict=True)), "right, left, right"
        assert steps[-1][1] > 0.6 and not ears.rumbles, "a step is not a knock"
        ears.clear()
        _pass(g, 1.0)
        ears.clear()
        _pass(g, 1.0)
        assert not ears.named(step), "standing is quiet"
        app.back_to_hub()


def test_a_wall_is_met_once_however_long_you_lean_on_it(app, monkeypatch):
    g = _classic(app)
    (x, y), lv = g.level.start, g.level
    dx, dy = next(d for d in life3d.SIDES if not lv.open(x + d[0], y + d[1]))
    g.px, g.py, g.ang = x + 0.5, y + 0.5, math.atan2(dy, dx)
    g.crystals.clear()
    ears = _Ears(g, monkeypatch)
    _pass(g, 2.0, move=1.0)
    assert len(ears.named("lm_bump")) == 1 and ears.rumbles == [lm.RUMBLE["bump"]]
    _pass(g, 0.5, move=-1.0)
    _pass(g, 0.5, move=1.0)
    assert len(ears.named("lm_bump")) == 2


def test_the_call_climbs_a_scale_and_the_top_of_the_chord_is_ahead(app, monkeypatch):
    pitches = [sound.called(k / 100) for k in range(101)]
    assert pitches == sorted(pitches) and len(set(pitches)) == len(sound.SCALE) and pitches[0] == 1.0
    assert [sound.chained(n) for n in range(9)] == sorted(sound.chained(n) for n in range(9)) and sound.chained(1) == 1.0 and sound.chained(99) == 2.0
    g = _classic(app)
    ears = _Ears(g, monkeypatch)
    ex, ey = g.level.exit_pos()
    g.px, g.py = ex - 2.0, ey
    for g.ang, ahead in ((0.0, True), (math.pi, False)):
        ears.clear()
        g._exit_cue(0.0)
        g._sounds(1 / 60)
        assert ears.loops["lm_ring"][0] > 0.1 and ("lm_gleam" in ears.loops) == ahead
    g.px = ex - sound.RING_RANGE - 0.5
    ears.clear()
    g._exit_cue(0.0)
    g._sounds(1 / 60)
    assert "lm_ring" not in ears.loops


def test_a_place_fades_into_the_next_and_there_is_always_room_for_every_loop(app, monkeypatch):
    from arcadium.core.audio import LOOP_CHANNELS

    g = _classic(app)
    ears = _Ears(g, monkeypatch)
    _pass(g, 2.0)
    assert ears.loops["lm_air_crypt"][0] == pytest.approx(sound.BED_LEVEL["crypt"])
    g._new_floor()
    ex, ey = g.level.exit_pos()
    g.px, g.py, g.ang, g.fuel = ex - 1.0, ey, 0.0, 21.9
    ears.clear()
    g._exit_cue(0.0)
    g._sounds(0.3)
    assert set(ears.loops) == {"lm_air_crypt", "lm_air_cellars", "lm_burn", "lm_gutter", "lm_ring", "lm_gleam"} and len(ears.loops) <= LOOP_CHANNELS
    for _ in range(20):
        g._sounds(0.1)
    ears.clear()
    g._sounds(0.1)
    assert "lm_air_crypt" not in ears.loops and ears.loops["lm_air_cellars"][0] == pytest.approx(sound.BED_LEVEL["cellars"])


def test_far_sounds_keep_their_own_time_and_chance(app, monkeypatch):
    g = _classic(app)
    ears = _Ears(g, monkeypatch)
    state = random.getstate()
    for _ in range(60 * 60):
        g._sounds(1 / 60)
    assert {p[0] for p in ears.plays} <= {n for n, _v in sound.FAR["crypt"][0]} and 3 <= len(ears.plays) <= 10
    assert random.getstate() == state, "the mazes' chance is left alone"


def test_the_flame_is_heard_to_run_low_and_go_out(app, monkeypatch):
    g = _classic(app)
    ears = _Ears(g, monkeypatch)
    g.crystals.clear()
    g.fuel = 18.5
    _pass(g, 3.0)
    assert len(ears.named("lm_low")) == 1 and lm.RUMBLE["heart"] in ears.rumbles and ears.loops["lm_gutter"][0] > 0.1
    assert len(ears.named("heartbeat")) == ears.rumbles.count(lm.RUMBLE["heart"])
    g.fuel = 60.0
    _pass(g, 0.1)
    g.fuel = 17.0
    _pass(g, 0.1)
    assert len(ears.named("lm_low")) == 2, "and again, the next time"
    g.fuel = 0.001
    _pass(g, 1.0)
    assert g.state == "dying" and len(ears.named("lm_out")) == 1 and not ears.named("lm_dark") and lm.RUMBLE["out"] in ears.rumbles
    _pass(g, 1.0)
    assert g.over and len(ears.named("lm_dark")) == 1
    ears.clear()
    _pass(g, 0.2)
    assert not {"lm_burn", "lm_gutter"} & set(ears.loops), "nothing burns any more"


def test_a_crystal_rings_higher_in_a_chain_and_then_fills_the_lantern(app, monkeypatch):
    g = _classic(app)
    ears = _Ears(g, monkeypatch)
    for kind, name in ((0, "lm_crystal"), (1, "lm_cluster"), (0, "lm_crystal")):
        g.crystals.insert(0, [g.px, g.py, kind])
        g._collect(g.crystals[0])
        assert ears.plays[-1][0] == name
    rung = [p[2] for p in ears.plays if p[0] in ("lm_crystal", "lm_cluster")]
    assert rung == sorted(set(rung)) and ears.rumbles == [lm.RUMBLE["crystal"], lm.RUMBLE["cluster"], lm.RUMBLE["crystal"]]
    _pass(g, 0.2)
    assert len(ears.named("lm_fill")) == 3


def test_a_sound_comes_from_where_it_is(app, monkeypatch):
    g = _classic(app)
    ears = _Ears(g, monkeypatch)
    g.ang = 0.0                                             # looking along x: y is to the right
    g.hear("lm_plink", 1.0, at=(g.px, g.py + 2.0))
    g.hear("lm_plink", 1.0, at=(g.px, g.py - 6.0))
    g.hear("lm_plink", 1.0, at=(g.px, g.py))
    near, far, here = ears.plays
    assert near[3] > 0.7 and far[3] < -0.7 and here[3] == 0.0 and here[1] == 1.0 > near[1] > far[1] > 0.05


# ---------------------------------------------------------------- feel: motion
def test_the_lantern_swings_and_settles_at_any_frame_rate():
    ends = []
    for dt in (1 / 240, 1 / 60, 1 / 20):
        m, v, ang, swings, sways = Motion(), 0.0, 0.0, [], []
        for i in range(round(4.0 / dt)):
            t = i * dt
            v += ((3.0 if t < 1.0 else 0.0) - v) * (1.0 - math.exp(-11.0 * dt))
            ang += (math.pi / 0.2 * dt) if 2.0 <= t < 2.2 else 0.0
            m.update(dt, ang, v, 0.0)
            swings.append(m.swing)
            sways.append(m.sway)
            assert math.hypot(m.swing, m.sway) <= LIMIT + 1e-6
        k = round(1.0 / dt)
        assert min(swings[:k]) < -0.1, "it hangs back as you set off"
        assert max(swings[k:2 * k]) > 0.1, "and goes on when you stop"
        assert max(np.abs(sways[2 * k:3 * k])) > 0.3 and abs(sways[-1]) < 0.12, "a quick turn flings it out"
        ends.append((min(swings[:k]), max(np.abs(sways[2 * k:3 * k]))))
        m.still()
        assert m.swing == m.sway == 0.0 and not m.hand(0.0)[0] and m.hang(1.0) == (0.0, 0.0, 0.0, 0.0)
    assert np.ptp(np.array(ends), axis=0).max() < 0.12


def test_a_walk_lifts_the_eye_by_a_little_and_never_more():
    m, phase = Motion(), 0.0
    ups = []
    for _ in range(600):
        foot = int(phase / math.pi)
        phase += 3.0 / 60 * lm.STRIDE
        if int(phase / math.pi) != foot:
            m.step(foot % 2, 1.0)
        m.update(1 / 60, 0.0, 3.0, 0.0)
        ahead, right, up = m.eye(phase, 0.0)
        assert max(abs(ahead), abs(right), abs(up)) < 0.03
        ups.append((up, abs(math.sin(phase))))
    low = [u for u, k in ups[60:] if k < 0.15]
    high = [u for u, k in ups[60:] if k > 0.98]
    assert max(low) < min(high), "lowest as the foot lands"
    for kick in (lambda: m.bump(1.0, 1.0, 0.0), m.land, lambda: m.lift(1.4)):
        kick()
        for _ in range(60):
            m.update(1 / 60, 0.0, 0.0, 0.0)
            assert max(map(abs, m.eye(0.0, 0.0))) < 0.05 and max(map(abs, m.hand(0.0))) < 0.1


def test_the_oil_stays_level_in_a_leaning_tank():
    lamp = cast3d.Lantern()
    for swing, sway in ((0.3, 0.0), (0.0, -0.4), (0.2, 0.3)):
        _m, _mat, at, _t = next(p for p in lamp.pose(0.6, swing=swing, sway=sway) if p[0] is lamp.fill)
        top = lamp.fill.positions[lamp.fill.positions[:, 1] > 0.999]
        y = (np.c_[top, np.ones(len(top))] @ at.T)[:, 1]
        leaning = 2 * 0.049 * math.sin(math.hypot(swing, sway))
        assert np.ptp(y) < 0.2 * leaning, "its surface, against a tank that leans that much"
    glow = [p for p in lamp.pose(0.0, lit=0.0, ember=0.7) if p[0] is lamp.tip]
    assert len(glow) == 1 and not [p for p in lamp.pose(0.0) if p[0] is lamp.tip]


def test_the_light_swings_with_the_flame(engine):
    g = _open(engine, seed=8)
    _pass_view(engine, g, 1.2)
    v, r = g.view, g.view.r
    at = []
    for v.motion.sway in (-0.4, 0.4):
        v.motion.v_sway = 0.0
        engine.step(1, 1e-4)
        lamps = [light for light in r.lights if light.shadows]
        assert lamps and lamps[0].position == pytest.approx(v.flame, abs=1e-4)
        at.append(np.array(v.flame))
    assert 0.1 < np.linalg.norm(at[1] - at[0]) < 0.2


def _pass_view(app, g, seconds, move=0.0):
    g._read_input = lambda: (0.0, move, 0.0, 0.0)
    app.step(round(seconds * 60), 1 / 60)


def test_the_lantern_is_lit_as_the_first_floor_opens(engine):
    g = _open(engine, seed=8)
    g.awake = 0.0
    k = []
    for _ in range(12):
        engine.step(1, STEP * 2)
        k.append(g.view._burning())
    assert k[0] < 0.3 and k[-1] == 1.0
    g._new_floor()
    engine.step(1)
    assert g.view._burning() == 1.0, "and stays lit"


def test_a_crystal_wakes_as_you_come_near(engine):
    g = _open(engine, seed=8)
    c = g.crystals[0]
    far = _stand(g, (int(c[0]), int(c[1])), 5)
    assert far >= 2
    key, a = (c[0], c[1]), g.ang
    _pass_view(engine, g, 0.5)
    asleep = g.view.awake[key][0]
    g.px, g.py = c[0] - 1.0 * math.cos(a), c[1] - 1.0 * math.sin(a)
    _pass_view(engine, g, 1.0)
    wake, turned = g.view.awake[key]
    assert wake > 0.9 > asleep and turned > 1.0
    gems = cast3d.Crystals()
    assert gems.pose(0, wake=1.0)[0][3][0] > 1.3 and gems.pose(0)[0][3] is None


def test_the_portal_breathes_as_it_calls(engine):
    g = _open(engine, seed=8)
    _stand(g, g.level.exit, 2)
    g.crystals.clear()
    engine.step(2, 1 / 60)
    v = g.view
    g.hum_t, v.pulse = 0.0, 0.0
    engine.step(1, 1 / 60)
    assert v.pulse > 0.9
    loud = max(light.intensity for light in v.r.lights if light.color == cast3d.PORTAL)
    g.hum_t = 9.0
    _pass_view(engine, g, 1.5)
    assert v.pulse < 0.05 and max(light.intensity for light in v.r.lights if light.color == cast3d.PORTAL) < loud
    t = v.portal_t
    _pass_view(engine, g, 1.0)
    near = v.portal_t - t
    g.px, g.py = g.level.start_pos()
    t = v.portal_t
    _pass_view(engine, g, 1.0)
    assert near > 1.2 * (v.portal_t - t), "its rings go faster with somebody by"


# ---------------------------------------------------------------- feel: who else is there
def _long_level(floor, least=6, seeds=60):
    """A floor with a straight way of at least ``least`` cells, and where that begins: (level, x, y, ang)."""
    class Spot:
        pass

    for seed in range(seeds):
        g = Spot()
        g.level = Level(floor, random.Random(seed))
        try:
            _hall(g, least)
        except AssertionError:
            continue
        yield g.level, g.px, g.py, g.ang


def test_a_mouse_keeps_to_the_wall_and_is_gone():
    CELL, seen = art3d.CELL, 0
    for level, x, y, ang in _long_level(2):
        life = life3d.Life(seen)
        if life.visit("mouse", level, x, y, ang) is None:
            continue
        seen += 1
        was = life.mouse["at"].copy()
        for _ in range(60 * 12):
            life.update(1 / 60, "cellars", level, x, y, ang, (0, 0, 0), 0.0)
            life.next = 9.0
            if life.mouse is None:
                break
            at = life.mouse["at"]
            assert level.open(int(at[0] / CELL), int(at[2] / CELL)), "never into a wall"
            assert np.linalg.norm(at - was) < 0.2, "and never in a jump"
            was = at.copy()
        assert life.mouse is None
    assert seen > 10


def test_bats_need_room_and_come_overhead():
    beasts, seen = life3d.Beasts(), 0
    for level, x, y, ang in _long_level(16, 7):
        life = life3d.Life(seen)
        assert life.visit("bats", level, x, y, ang)
        n = len(life.bats)
        assert 5 <= n <= 7 and life.visit("bats", level, x, y, ang) is None, "one flock at a time"
        closest = 9.0
        for _ in range(60 * 8):
            life.update(1 / 60, "deep", level, x, y, ang, (0, 0, 0), 0.0)
            life.next = 9.0
            for _part, _mat, mats, tints in life.flock(beasts)[:1]:
                assert (mats[:, 1, 3] > art3d.EYE - 0.03).all() and (mats[:, 1, 3] < 2.75).all(), "over your head, under the rock"
                closest = min(closest, np.hypot(mats[:, 0, 3] - x * art3d.CELL, mats[:, 2, 3] - y * art3d.CELL).min())
                assert (tints[:, 3] <= 1.0).all()
        assert closest < 1.5 and not life.bats
        seen += 1
        if seen >= 6:
            break
    assert seen
    level = Level(1, random.Random(5))
    x, y = level.start_pos()
    assert life3d.Life(1).visit("bats", level, x, y, level.start_angle() + math.pi) is None, "none out of a wall"


def test_a_moth_comes_to_a_lamp_that_keeps_still():
    level = Level(1, random.Random(5))
    x, y = level.start_pos()
    life, flame = life3d.Life(3), np.array([x * art3d.CELL, 1.4, y * art3d.CELL])
    go = lambda seconds, pace: [life.update(1 / 60, "crypt", level, x, y, 0.0, flame, pace) for _ in range(round(seconds * 60))]  # noqa: E731
    life.visit("moth", level, x, y, 0.0)
    life.next = 99.0
    go(3.0, 0.0)
    assert life.moth[1] == 1.0 and np.linalg.norm(life.moth[2] - flame) < 0.5
    go(1.0, 1.0)
    assert life.moth[1] < 0.1 and np.linalg.norm(life.moth[2] - flame) > 0.8, "it can't keep up"
    go(3.0, 0.0)
    assert life.moth[1] == 1.0, "and finds you again"
    go(20.0, 0.0)
    assert life.moth is None


def test_nobody_down_there_shines():
    """Every light belongs to the lantern, a crystal or the portal, so none of these may look like one."""
    from arcadium.engine.material import Material

    mats = [m for m in vars(life3d.Beasts()).values() if isinstance(m, Material)]
    assert len(mats) >= 7 and all(max(m.emissive) == 0 for m in mats)


def test_each_place_has_its_own_life(engine):
    g = _open(engine, seed=8, floor=3)
    _pass_view(engine, g, 0.2)
    v = g.view
    assert v.place.key == "roots" and len(v.life.leaves.alive) > 4
    v.life.visit("moth", g.level, g.px, g.py, g.ang)
    g._new_floor()
    _pass_view(engine, g, 0.1)
    assert v.place.key == "cisterns" and v.life.moth is None and not len(v.life.leaves.alive), "nobody has followed you"


def test_water_answers_steps_and_drops(engine, monkeypatch):
    g = _open(engine, seed=8, floor=4)
    v, fx = g.view, g.view.fx3d
    ears = _Ears(g, monkeypatch)
    dry = sorted(v.halls.dry)
    assert dry and all(g.level.open(*c) for c in dry) and g.level.exit not in dry
    g.crystals.clear()
    for stone in (True, False):
        cell = next(c for c in ((x, y) for y in range(g.level.gh) for x in range(g.level.gw)) if g.level.open(*c) and (c in v.halls.dry) == stone and c != g.level.exit)
        g.px, g.py = cell[0] + 0.5, cell[1] + 0.5
        fx.rings, v.drip_t = [], 99.0
        ears.clear()
        g._footfall(0, 1.0)
        assert ears.plays[0][0] == ("lm_step_wet" if stone else "lm_step_water") and len(fx.rings) == (0 if stone else 1)
    fx.rings, fx.drops, g._far_t = [], [], 99.0                   # nothing else is falling meanwhile
    fx.drip(g.px * art3d.CELL, g.py * art3d.CELL)
    _pass_view(engine, g, 1.0)
    assert len(ears.named("lm_plink")) == 1 and len(fx.rings) == 2 and not fx.drops
    _pass_view(engine, g, 1.6)
    assert not fx.rings


def test_moments_leave_something_behind_and_it_clears(engine):
    g = _open(engine, seed=8)
    v, fx = g.view, g.view.fx3d
    _pass_view(engine, g, 0.2)
    v.life.next = 99.0
    g.fwd_v = 3.0
    g._bump(1.0)
    assert len(fx.grit.alive) > 5 and abs(v.motion.knock.velocity).max() > 0
    fx.trickle(g.px * art3d.CELL, g.py * art3d.CELL)
    _pass_view(engine, g, 0.5)
    assert len(fx.grit.alive) > 15 and len(fx.haze.alive) > 3
    _pass_view(engine, g, 4.0)
    assert not len(fx.grit.alive) and not len(fx.haze.alive) and not fx.trickles
    g.crystals.clear()
    g.fuel = 9.0
    _pass_view(engine, g, 1.0)
    assert len(fx.haze.alive) > 3, "a flame short of oil smokes"
    g.fuel = 0.001
    _pass_view(engine, g, 0.6)
    assert g.state == "dying" and v.motion.shaken > 0.5
    _pass_view(engine, g, 0.5)
    assert v.motion.shaken == 0.0


def test_the_portal_takes_you_and_what_is_loose(engine, monkeypatch):
    g = _open(engine, seed=8)
    ears = _Ears(g, monkeypatch)
    fx = g.view.fx3d
    _into_the_portal(g)
    engine.step(2, 1 / 60)
    assert g.state == "cleared" and len(ears.named("lm_through")) == 1 and lm.RUMBLE["portal"] in ears.rumbles
    ex, ey = g.level.exit_pos()
    middle = np.array([ex * art3d.CELL, cast3d.CORE_Y, ey * art3d.CELL])
    far = np.linalg.norm(fx.rise.pos[fx.rise.alive] - middle, axis=1)
    engine.step(12, 1 / 60)
    assert len(far) > 20 and np.median(np.linalg.norm(fx.rise.pos[fx.rise.alive] - middle, axis=1)) < np.median(far)
    while g.floor == 1:
        engine.step(1, 1 / 60)
    engine.step(1, 1 / 60)
    assert len(ears.named("lm_arrive")) == 1 and ears.rumbles[-1] == lm.RUMBLE["arrive"]
    assert len(fx.rise.alive) > 15 and g.view.motion.sink.velocity < 0, "some of the light comes along, and you land"


def test_reduced_motion_keeps_the_place_still_but_not_silent(engine, monkeypatch):
    g = _open(engine, seed=8, floor=3)
    engine.settings["reduced_motion"] = True
    try:
        ears = _Ears(g, monkeypatch)
        v = g.view
        v.fx3d.clear()
        v.life.clear()
        _hall(g, 3)
        g.crystals.clear()
        rings = v.portal_t
        _pass_view(engine, g, 0.8, move=1.0)
        m = v.motion
        assert (m.swing, m.sway, m.v_swing, m.shaken) == (0.0, 0.0, 0.0, 0.0) and v.portal_t == rings
        assert not len(v.life.leaves.alive) and v.life.moth is None and not len(v.fx3d.haze.alive)
        g._bump(1.0)
        g._turn_round()
        assert not len(v.fx3d.grit.alive)
        assert ears.named("lm_step_earth") and ears.named("lm_bump") and ears.named("lm_swish") and "lm_air_roots" in ears.loops
        assert v._burning() == 1.0
    finally:
        engine.settings["reduced_motion"] = False


def test_places_are_named_the_same_for_the_eye_and_the_ear():
    for floor in range(1, 41):
        key = place_key(floor, is_dim_floor(floor))
        assert art3d.place_for(floor, is_dim_floor(floor)).key == key and sound.air(key) in sound.loops()


# ---------------------------------------------------------------- interface: how it ends, fingers (classic window)
def _classic_run(app, mode="Explorer", seed=5, floor=1):
    _launch(app, mode, seed)
    app.step(1)
    g = app.current_game
    if floor > 1:
        g.floor = floor - 1
        g._new_floor()
    g.started, g.banner_t = True, 0.0
    return g


def _cells(g, target, steps):
    """A cell exactly ``steps`` cells of walking away from ``target``."""
    far = g.level._bfs(target)
    return next(c for c, d in sorted(far.items()) if d == steps)


def test_how_the_run_ended_gives_it_a_title_and_what_there_was_to_reach(app):
    g = _classic_run(app, seed=7, floor=8)
    lv = g.level
    g.crystals = []
    def ending(cell):
        g.px, g.py = cell[0] + 0.5, cell[1] + 0.5
        return g.ending()

    assert ending(_cells(g, lv.exit, 8)) == ("So close", "The portal was 24 m away.")
    away = _cells(g, lv.exit, 30)
    title, tip = ending(away)
    assert title == "Lantern out" and tip.startswith("The portal was 90 m away.")
    i, j = min((c for c in lv.dist if c != away), key=lambda c: abs(lv._bfs(away)[c] - 5))
    g.crystals = [[i + 0.5, j + 0.5, 0]]
    light = round(lm.crystal_fuel(False, False) / g.drain)
    assert ending(away) == ("One crystal short", f"The nearest was 15 m away: {light} more seconds.")
    far = lv._bfs(away)
    g.crystals = [list(c) for c in lv.crystals if far[(int(c[0]), int(c[1]))] > 6]
    assert len(g.crystals) > len(lv.crystals) / 2
    assert ending(away) == ("Out of oil", f"{len(g.crystals)} crystals were left here, each worth {light} seconds of light.")
    for text in ("14 crystals were left here, each worth 14 seconds of light.", "The portal was 888 m away. Its hum rises as you get closer."):
        assert ellipsize(text, 15, 520 - 64) == text, "cut short on the results"
    way = g.onward()
    assert way[0] == away and way[-1] == lv.exit and len(way) == 31
    assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 and lv.open(*b) for a, b in zip(way, way[1:], strict=False))


def test_the_results_look_back_and_the_deepest_floor_is_kept(app):
    for mode, floor, before, after in (("Explorer", 4, 0, 4), ("Hardcore", 2, 0, 2), ("Explorer", 3, 4, 4), ("Explorer", 6, 4, 6)):
        g = _classic_run(app, mode, floor=floor)
        assert g.deepest == before
        g._collect(g.crystals[0])
        g._collect(g.crystals[0])
        g.combo_t = 0.0
        g.update(STEP)
        g.walked = 21.4
        g.fuel = 0.001
        for _ in range(80):
            g.update(STEP)
            if g.over:
                break
        r = g._results
        assert (r["title"], r["subtitle"]) == g.ending()
        assert dict(r["stats"]) == {"Floor reached": floor, "Crystals": 2, "Longest chain": 2, "Distance": "64 m"}
        assert g.data["deepest"][mode] == after
        app.back_to_hub()
    assert g.data["deepest"] == {"Explorer": 6, "Hardcore": 2}
    g.data["deepest"] = "nonsense"                              # a damaged save starts again
    g = _classic_run(app, floor=2)
    assert g.deepest == 0
    g._keep_deepest()
    assert g.data["deepest"] == {"Explorer": 2}


def _finger(kind, finger_id, x, y):
    pygame.event.post(pygame.event.Event(kind, touch_id=1, finger_id=finger_id, x=x, y=y, dx=0.0, dy=0.0))


def test_one_thumb_walks_while_the_other_turns(app):
    g = _classic_run(app)
    _finger(pygame.FINGERDOWN, 1, 0.5, 0.5)
    app.step(1)
    assert g._read_input()[:2] == (0.0, 1.0)
    _finger(pygame.FINGERDOWN, 2, 0.99, 0.5)
    app.step(1)
    turn, move, _strafe, _look = g._read_input()
    assert turn > 0.9 and move == 1.0, "both at once"
    _finger(pygame.FINGERUP, 1, 0.5, 0.5)
    _finger(pygame.FINGERMOTION, 2, 0.02, 0.5)
    app.step(1)
    turn, move, _strafe, _look = g._read_input()
    assert turn < -0.9 and move == 0.0
    _finger(pygame.FINGERUP, 2, 0.02, 0.5)
    app.step(1)
    assert g._read_input()[:2] == (0.0, 0.0) and not g.fingers


def test_a_finger_on_a_button_presses_it_and_does_not_walk(app):
    g = _classic_run(app)
    w, h = pygame.display.get_window_size()
    k = min(w / 1280, h / 720)

    def at(rect):
        x, y = rect.center
        return ((w - 1280 * k) / 2 + x * k) / w, ((h - 720 * k) / 2 + y * k) / h

    before = g.show_map
    _finger(pygame.FINGERDOWN, 1, 0.5, 0.5)
    _finger(pygame.FINGERDOWN, 2, *at(lm.MAP_BTN))
    app.step(2)
    assert g.show_map != before and g._read_input()[:2] == (0.0, 1.0), "the other thumb walks on"
    _finger(pygame.FINGERDOWN, 3, *at(lm.TURN_BTN))
    app.step(1)
    assert g.spin > 0


def test_a_gamepad_opens_the_map_and_a_button_is_not_a_step(app):
    g = _classic_run(app)
    g.started = False
    before = g.show_map
    pygame.event.post(pygame.event.Event(pygame.CONTROLLERBUTTONDOWN, button=lm.PAD_Y, instance_id=0))
    app.step(1)
    assert g.show_map != before and not g.started
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=lm.MAP_BTN.center, button=1, touch=False))
    app.step(1)
    assert g.show_map == before and not g.started, "looking at the map burns no oil"


def test_there_and_back_are_two_lines():
    out, back = chart3d.dashes([(0, 0), (4, 0)]), chart3d.dashes([(4, 0), (0, 0)])
    assert {round(y, 2) for _x0, y, _x1, _y1 in out} == {0.13} and {round(y, 2) for _x0, y, _x1, _y1 in back} == {-0.13}
    inked = sum(math.dist(d[:2], d[2:]) for d in out)
    assert 0.5 < inked / 4 < 0.7                                # dashes, with gaps between them
    bent = chart3d.dashes([(0, 0), (0.45, 0), (0.45, 0), (0.9, 0), (0.9, 0.6), (0.9, 3)])
    assert all(math.dist(d[:2], d[2:]) <= 0.43 for d in bent) and max(d[3] for d in bent) > 2.5
    assert chart3d.dashes([(1, 1)]) == []


def test_what_the_panel_says_is_so():
    easy, hard = hud3d.BY_HEART[False], hud3d.BY_HEART[True]
    assert len(easy) == len(hard) == 3
    assert f"{lm.drain_rate(1, True) / lm.drain_rate(1, False) - 1:.0%}" in hard[0]
    assert f"{1 - lm.crystal_fuel(False, True) / lm.crystal_fuel(False, False):.0%}" in hard[1]
    prompts = [hud3d.control_hints(d)[1] for d in ("keyboard", "gamepad", "touch", "mouse")]
    assert prompts == ["Press a movement key to start", "Push the left stick to start", "Hold the screen to start walking", "Hold the button to start walking"]
    for device in ("keyboard", "gamepad", "touch", "mouse"):
        assert any("map" in f"{k} {v}".lower() for k, v in hud3d.control_hints(device)[0])
        assert not any("map" in f"{k} {v}".lower() for k, v in hud3d.control_hints(device, True)[0]), "Hardcore has none"
    assert [hud3d.tip_key("map", d) for d in ("keyboard", "gamepad", "touch", "mouse")] == ["Tab", "Y", "Tap it", "Tab"]
    assert hud3d.tip_key("turn", "gamepad") == "A" and hud3d.tip_key("hum", "keyboard") == ""


def test_launcher_art_is_the_rendered_cover(app, monkeypatch):
    import arcadium.games.lantern_maze as pkg
    from arcadium.gfx import covers
    from arcadium.hub.home import render_thumbnail

    assert pkg.COVER.exists()
    info = by_id("lantern_maze")
    art = render_thumbnail(info, (320, 180), 1.0)
    covers.CACHE.clear()
    monkeypatch.setattr(pkg, "COVER", pkg.COVER.with_name("missing.jpg"))
    drawn = render_thumbnail(info, (320, 180), 1.0)             # without the file, the drawing
    a, b = (pygame.surfarray.array3d(s).astype(int) for s in (art, drawn))
    assert np.abs(a - b).mean() > 10
    covers.CACHE.clear()


# ---------------------------------------------------------------- interface: the HUD (GPU)
def _until(app, met, most=400):
    for _ in range(most):
        if met():
            return
        app.step(1, STEP)
    raise AssertionError("it never came")


def _take(g, kind=0):
    """Pick up a crystal of a kind."""
    g._collect(next(c for c in g.crystals if c[2] == kind))


def test_points_and_oil_are_counted_where_they_land(engine):
    g = _open(engine)
    hud = g.view.hud
    g.fuel = 50.0
    engine.step(2, STEP)
    _take(g, 1)
    assert g.score == 30 == hud.held and [n.home for n in hud.notes] == ["score"]
    engine.step(1, STEP)
    assert hud.score == 0 and hud.oil < 50.1 < g.fuel, "the crystal is still on its way to the lantern"
    _until(engine, lambda: not hud.pours)
    assert hud.gain[0] == hud3d.AMBER and hud.gain[1] == pytest.approx(24, abs=0.2) and not hud.gain[4]
    _until(engine, lambda: hud.held == 0)
    engine.step(30, STEP)
    assert hud.score == 30 and hud.oil == pytest.approx(g.fuel, abs=0.1) and not hud.notes
    g.fuel = 97.0
    engine.step(1, STEP)
    _take(g)
    _until(engine, lambda: not hud.pours)
    assert hud.gain[1] == pytest.approx(3, abs=0.2) and hud.gain[4], "only what there was room for: it is full"


def test_a_floors_reward_waits_for_the_next_floor(engine):
    g = _open(engine, floor=3)
    hud = g.view.hud
    g.fuel = 40.0
    engine.step(1, STEP)
    g.crystals.clear()
    _into_the_portal(g)
    _until(engine, lambda: g.state == "cleared")
    _until(engine, lambda: g.state_t > 0.9)
    assert hud.cleared == ("Floor 3 cleared", "Every crystal found")
    assert g.score == 150 == hud.held and hud.score == 0 and hud.oil < 41 < g.fuel
    assert [(n.text, n.home, n.landed) for n in hud.notes] == [("+150", "score", False), ("+25%", "oil", False)]
    _until(engine, lambda: g.floor == 4)
    assert hud.held == 150 and hud.route == [(g.px, g.py)]
    _until(engine, lambda: hud.held == 0)
    engine.step(16, STEP)
    assert g.state == "play" and hud.score == 150 and hud.oil == pytest.approx(g.fuel, abs=0.3)


def test_a_new_best_turns_gold_once_the_points_are_home(engine):
    engine.storage.submit("lantern_maze", 25, "Explorer", True)
    g = _open(engine)
    hud = g.view.hud
    hud.best_at_start = 25
    _take(g, 1)
    engine.step(4, STEP)
    assert g.score == 30 and not hud.beat_best
    _until(engine, lambda: hud.beat_best)
    engine.step(4, STEP)
    first = _open(engine)
    first.view.hud.best_at_start = 0
    _take(first, 1)
    engine.step(40, STEP)
    assert not first.view.hud.beat_best, "the first run ever has nothing to beat"


def _dead_end(g):
    lv = g.level
    end = next(c for c in lv.dead_ends() if c not in (lv.start, lv.exit))
    x, y = next(lv.neighbors(*end))
    g.px, g.py, g.ang = end[0] + 0.5, end[1] + 0.5, math.atan2(end[1] - y, end[0] - x)


def test_hints_come_twice_and_go_when_they_are_learned(engine):
    data = engine.storage.game_data("lantern_maze")
    data.pop("tips", None)
    for run in range(3):
        g = _open(engine, seed=8)
        g.input.last_device = "keyboard"
        hud = g.view.hud
        hud.tips_done |= set(hud3d.TIPS) - {"turn"}
        engine.step(30, STEP)
        assert hud.tip is None
        g.crystals.clear()
        _dead_end(g)
        engine.step(4, STEP)
        assert (hud.tip is not None and hud.tip[3] == "turn" and hud.tip[1] == "Space") == (run < 2)
        assert data["tips"] == {"turn": min(2, run + 1)}
        if run == 1:
            engine.step(24, STEP)
            g._turn_round()
            engine.step(12, STEP)
            assert hud.tip is None, "done: it has said enough"
    data["tips"] = "nonsense"                                   # a damaged save starts again
    g = _open(engine, seed=8)
    hud = g.view.hud
    hud.tips_done |= set(hud3d.TIPS) - {"low"}
    engine.step(25, STEP)
    g.fuel = 12.0
    engine.step(3, STEP)
    assert hud.tip[3] == "low" and data["tips"] == {"low": 1}


def test_low_on_oil_comes_sooner_where_it_burns_faster(engine):
    for floor, low in ((1, False), (20, True)):                 # a fifth of the oil: 20 seconds of light, or 10
        g = _open(engine, seed=8, floor=floor)
        g.crystals.clear()
        hud, v = g.view.hud, g.view
        asked = []
        lantern = v.kit.get("lantern")
        pose = lantern.pose
        lantern.pose = lambda *a, _pose=pose, _asked=asked, **kw: _asked.append((a[0], kw["short"])) or _pose(*a, **kw)
        try:
            g.fuel = 23.5
            engine.step(12, STEP)
        finally:
            del lantern.pose
        assert g.warned == low and hud._wants("low") == low
        assert (hud.low_a > 0.9) == low and (g._gutter > 0.1) == low
        assert all((oil < short) == low for oil, short in asked[2:]) and len(asked) > 5


def test_every_hint_has_its_moment(engine):
    g = _open(engine, seed=8)
    hud = g.view.hud
    wants = lambda: {t for t in hud3d.TIPS if hud._wants(t)}  # noqa: E731
    assert wants() == {"crystal"}
    _take(g)
    g.walked, g.exit_close = 20.0, 0.1
    assert wants() == {"map"}
    g.exit_close, hud.glow_a = 0.5, 0.6
    assert wants() == {"map", "hum", "glow"}
    g.show_map = False
    g.fuel = 10.0
    assert wants() == {"low", "hum", "glow"}
    g = _open(engine, floor=DEEP)
    assert {t for t in hud3d.TIPS if g.view.hud._wants(t)} == {"deep"}


def test_the_start_panel_goes_with_the_first_step_and_leaves_the_way_open(engine):
    g = _open(engine, started=False)
    hud = g.view.hud
    engine.step(4, STEP)
    assert hud.start_a > 0.99 and hud.tip is None
    g.started = True
    engine.step(20, STEP)
    assert hud.start_a < 0.02


def test_a_touch_screen_can_pause_and_nobody_else_needs_to(engine):
    g = _open(engine)
    w, h = g.view_size
    x, y, r = g.view.hud.pause_at()
    assert r < x < w - r
    _finger(pygame.FINGERDOWN, 1, x / w, y / h)
    engine.step(1)
    assert engine.top is not g and engine.top.role == "pause"
    _finger(pygame.FINGERUP, 1, x / w, y / h)
    engine.top.close()
    engine.step(30, STEP)
    assert engine.top is g and not g.fingers
    g.input.last_device = "mouse"
    assert not g.view.hud.on_pause((x, y))                      # a mouse has Esc beside it
    engine.step(20, STEP)
    assert g.view.hud.touch_a < 0.01


def _go_dark(engine, g):
    g.fuel = 0.001
    _until(engine, lambda: g.state == "dying")


def _press_space(engine):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0, unicode=" "))
    engine.step(1, STEP)
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_SPACE, mod=0))
    engine.step(1, STEP)


def test_the_map_comes_out_when_it_is_dark_and_a_press_moves_on(engine):
    g = _open(engine, seed=12, floor=4)
    g.daily = None
    start = (g.px, g.py)
    g._read_input = lambda: _bot(g)
    engine.step(120, STEP)
    hud = g.view.hud
    assert hud.route[0] == start and len(hud.route) > 8
    assert all(math.dist(a, b) < 0.9 for a, b in zip(hud.route, hud.route[1:], strict=False)), "no step is missing"
    _go_dark(engine, g)
    assert hud.words == g.ending() and hud.onward == g.onward()
    _press_space(engine)
    assert not g.over and hud.end_t < 0                         # a key still held from walking
    _until(engine, lambda: hud.end_t > 0.2)
    _press_space(engine)
    assert not g.over, "too soon: nobody could have read it"
    _until(engine, lambda: hud.end_t > lm.SKIP_AFTER)
    came, on = hud.last.back
    assert came.count > 5 and on.count == len(hud.onward) - 2
    assert hud.route[-1] == (g.px, g.py)
    _press_space(engine)
    engine.step(2, STEP)
    assert g.over and engine.top.role == "results"


def test_the_look_back_ends_by_itself(engine):
    g = _open(engine)
    _go_dark(engine, g)
    _until(engine, lambda: g.over)
    assert g.state_t == pytest.approx(lm.DARK + lm.LOOK_BACK, abs=2 * STEP)
    engine.step(2, STEP)
    assert engine.top.role == "results"


def test_a_daily_does_not_give_the_portal_away(engine):
    g = _open(engine)
    assert g.daily is not None and not g.explored[g.level.exit[1] * g.level.gw + g.level.exit[0]]
    _go_dark(engine, g)
    assert g.view.hud.onward == []
    g = _open(engine)
    g.explored[g.level.exit[1] * g.level.gw + g.level.exit[0]] = 1
    _go_dark(engine, g)
    assert g.view.hud.onward == g.onward(), "it had been seen"


def test_new_ink_soaks_in_and_what_was_there_does_not_again(engine):
    g = _open(engine, seed=12, floor=4)
    m = g.view.hud.map
    assert m.fresh and not m.ink.count
    engine.step(12, STEP)
    dry = m.ink.count
    assert dry and not m.fresh
    g._toggle_map()
    engine.step(4, STEP)
    g._toggle_map()
    engine.step(20, STEP)
    assert m.ink.count == dry and not m.fresh
    c = next(c for c in g.crystals)
    g.explored[int(c[1]) * g.level.gw + int(c[0])] = 1
    engine.step(1, STEP)
    assert m._pop((c[0], c[1]), 0.0) > 1.3                      # put down with a flourish
    engine.step(12, STEP)
    assert m._pop((c[0], c[1]), 0.0) == 1.0


def test_strokes_follow_the_canvas(engine):
    """Kept in one place and drawn in another, they look as if they had been drawn there; and more can be added there."""
    gfx = engine.engine.gfx
    c, kept = gfx.canvas, Strokes()
    line = lambda i: c.line(200, 200 + 90 * i, 700, 260 + 90 * i, 12, (250, 200, 90))  # noqa: E731

    def picture(how):
        gfx.begin_ui()
        c.rect(0, 0, *gfx.ui_size, (10, 20, 30))
        if how == "kept":
            with c.record(kept):
                line(0)
        with c.transform((120, 60)):
            if how == "kept":
                with c.record(kept):
                    line(1)
                c.replay(kept)
            else:
                line(0)
                line(1)
        c.end()
        return engine.engine.read().astype(int)

    live, moved = picture("live"), picture("kept")
    assert kept.count == 2 and live.max() > 200 and np.abs(live - moved).max() <= 1


def test_the_first_of_the_strokes_alone(engine):
    gfx = engine.engine.gfx
    c, kept = gfx.canvas, Strokes()
    gfx.begin_ui()
    with c.record(kept):
        for i in range(5):
            c.line(100, 100 + 40 * i, 900, 100 + 40 * i, 8, (250, 200, 90))
    n = c.count
    for upto, drawn in ((2, 2), (0, 0), (99, 5), (-3, 0), (None, 5)):
        c.replay(kept, upto)
        n += drawn
        assert c.count == n
    c.end()


def test_nothing_flies_with_reduced_motion(engine):
    g = _open(engine, seed=12, floor=4)
    engine.settings["reduced_motion"] = True
    try:
        hud = g.view.hud
        g.fuel = 40.0
        engine.step(1, STEP)
        _take(g)
        engine.step(1, STEP)
        assert hud.held == 0 and hud.score == g.score == 10 and hud.oil == pytest.approx(g.fuel, abs=0.01)
        _into_the_portal(g)
        _until(engine, lambda: g.floor == 5)
        assert hud.held == 0 and not [n for n in hud.notes if n.label]
        _until(engine, lambda: g.state == "play")
        engine.step(20, STEP)
        _go_dark(engine, g)
        _until(engine, lambda: hud.end_t > 0.1)
        engine.step(10, STEP)
        assert hud.last.back is not None
    finally:
        engine.settings["reduced_motion"] = False
