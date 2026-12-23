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
from arcadium.games.lantern_maze import art3d, cast3d, effects3d, hud3d, view3d
from arcadium.games.lantern_maze import game as lm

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
    assert not g.floaters.items and g.view.hud.notes[-1][0].startswith("+")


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
        g.view.pace = 1.0
        x, y, ang, bob, height = g.view.stand()
        assert (x, y, ang, bob, height) == (g.px, g.py, g.ang, 0.0, art3d.EYE)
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
        per = per or m.ink.count / lines                    # what one line takes
        assert m.ink.count == per * lines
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
    g.banner_t, g.hint, g.hint_t = 2.0, "A crystal: walk into it", 5.0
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
    assert img.shape == (64, 64, 4) and (img[..., 3] == 255).all()
    assert img[20:44, 20:44, :3].mean() > img[0, :, :3].mean() + 30


def test_leaving_a_game_and_starting_another(engine):
    first = _open(engine, seed=31)
    run = first.view.run
    g = _open(engine, seed=32)
    kit = g.view.kit
    assert kit is first.view.kit and g.view.run == run + 1
    runs = [n[1] for n in kit.ahead._items if n[0] == "floor"]
    assert runs.count(run) == 0 and runs.count(run + 1) == 2, "the first one's floors are gone"
