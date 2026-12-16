"""Neon Highway on the engine: the track as a 3D road, the city around it, and the game played in the engine window."""

import math
import random

import numpy as np
import pygame
import pytest

from arcadium.games.base import by_id
from arcadium.games.neon_highway import game as nh
from arcadium.games.neon_highway import world3d as w3
from arcadium.games.neon_highway.art import TRUCK
from arcadium.games.neon_highway.track import SEG, Track


# ---------------------------------------------------------------- the road's path (no GPU needed)
def test_path_follows_the_tracks_curves_and_hills():
    track = Track(2, random.Random(3))
    path = w3.Path(track, (10.0, 0.0, -4.0, 0.3))
    n = track.n
    step = np.linalg.norm(np.diff(path.pos[: n + 1, [0, 2]], axis=0), axis=1)
    assert np.allclose(step, w3.SEG_M, atol=1e-9)
    assert np.allclose(np.diff(path.head[: n + 1]), np.asarray(track.curve) * w3.TURN)
    assert np.allclose(path.pos[: n + 1, 1], np.asarray(track.y) * w3.RISE)
    assert path.pos[0].tolist() == [10.0, 0.0, -4.0] and path.head[0] == 0.3
    # heading 0.3 points forward along (sin h, 0, -cos h)
    d = path.pos[1] - path.pos[0]
    assert d[0] > 0 and d[2] < 0
    # past the end the road runs on straight and level until the next stage is known
    assert np.allclose(path.head[n:], path.head[n]) and np.allclose(path.pos[n:, 1], 0.0)


def test_each_stage_starts_where_the_last_one_ended():
    a = w3.Path(Track(1, random.Random(1)))
    b = w3.Path(Track(2, random.Random(2)), a.end)
    assert np.allclose(b.pos[0], a.pos[a.n]) and b.head[0] == pytest.approx(a.head[a.n])
    # sampling just past the first stage's end agrees with the start of the second (both run straight there)
    p1, h1, _ = a.sample(a.length + 3 * SEG)
    p2, h2, _ = b.sample(3 * SEG)
    assert np.allclose(p1, p2, atol=1e-6) and h1 == pytest.approx(h2)


def test_lanes_and_the_verge_fit_between_the_barriers():
    assert w3.lateral(0.66) == pytest.approx(3.96)
    assert w3.lateral(1.0) == pytest.approx(w3.LAT) and w3.lateral(-1.0) == pytest.approx(-w3.LAT)
    xs = np.linspace(-2.6, 2.6, 101)
    assert np.all(np.diff(w3.lateral(xs)) > 0)
    # the car can drive to the clamp at 2.6 road units without touching a barrier
    assert w3.lateral(2.6) + w3.PLAYER_HALF[0] < w3.BARRIER


def test_cars_touch_when_their_models_do():
    car_len, car_w = w3.hit_box(0)
    truck_len, truck_w = w3.hit_box(TRUCK)
    assert car_len * w3.M == pytest.approx(w3.SEDAN_HALF[1] + w3.PLAYER_HALF[1] - 0.25)
    assert truck_len > car_len * 1.8 and truck_w > car_w
    assert car_w * w3.LAT == pytest.approx(w3.SEDAN_HALF[0] + w3.PLAYER_HALF[0] - 0.06)
    # lanes stay passable: a car in the next lane is well clear
    assert car_w < 0.66 and truck_w < 0.66


def test_traffic_keeps_its_distance_instead_of_driving_through_a_slower_car(app):
    app.launch(by_id("neon_highway"), "Arcade")
    app.step(2)
    g = app.current_game
    for i, c in enumerate(g.cars):
        c.z, c.x, c.target, c.change_t = g.pos + 90000 + i * 20000, 0.66, 0.66, 99.0
    slow, fast = g.cars[0], g.cars[1]
    slow.x = slow.target = fast.x = fast.target = 0.0
    slow.z, slow.speed = g.pos + 40000, nh.MAX_SPEED * 0.2
    fast.z, fast.speed = g.pos + 39000, nh.MAX_SPEED * 0.5
    for _ in range(120):
        g._update_cars(1 / 60, g.pos + nh.PLAYER_Z)
    assert fast.speed == slow.speed
    assert 0 < g._rel(slow.z, fast.z) < nh.FOLLOW_GAP


# ---------------------------------------------------------------- the 3D world (GPU)
@pytest.fixture(scope="module")
def lib():
    from arcadium.engine.window import Window

    try:
        win = Window((320, 180), headless=True)
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"no OpenGL 4.3: {e}")
    library = w3.Library(win.ctx)
    yield library
    library.release()


def test_the_city_never_stands_on_the_road(lib):
    for seed in (1, 7, 42):
        stage = w3.Stage(lib.ctx, lib, Track(3, random.Random(seed)), 3).build_now()
        road = stage.path.pos[::2, [0, 2]]
        towers = [g for g in stage.groups if g.mesh in lib.towers]
        assert towers, "a stage has a city"
        for grp in towers:
            w = lib.TOWER_SIZES[lib.towers.index(grp.mesh)][0]
            spots = grp.mats[:, [0, 2], 3]
            gap = np.sqrt(((spots[:, None, :] - road[None, :, :]) ** 2).sum(-1)).min()
            assert gap > w3.BARRIER + w / 2
        stage.release()


def test_road_pieces_face_up_and_join_without_a_gap(lib):
    stage = w3.Stage(lib.ctx, lib, Track(1, random.Random(4)), 1)
    b = stage.bounds
    o0, first = stage.chunk_data(b[0], b[1])
    o1, second = stage.chunk_data(b[1], b[2])
    road0, road1 = first["road"], second["road"]
    assert (road0.normals[:, 1] > 0.95).all() and (road1.normals[:, 1] > 0.95).all()
    end0 = road0.positions[-2:] + o0                       # last row of the first piece (left, right)
    start1 = road1.positions[:2] + o1
    assert np.allclose(end0, start1, atol=1e-3)
    assert {"road", "verge", "barrier", "marks"} <= set(first)
    # the barriers' inner faces look at the road (on the straight lead-in the road runs towards -z)
    wall = first["barrier"]
    p, nrm = wall.positions, wall.normals
    near = p[:, 2] > -20
    right_foot = near & (np.abs(p[:, 0] - w3.BARRIER) < 0.05) & (p[:, 1] < 0.3)
    left_foot = near & (np.abs(p[:, 0] + w3.BARRIER) < 0.05) & (p[:, 1] < 0.3)
    assert right_foot.any() and left_foot.any()
    assert (nrm[right_foot, 0] < -0.5).all() and (nrm[left_foot, 0] > 0.5).all()


def test_stage_moods_cycle_through_the_four_looks():
    names = [w3.look_for(s).name for s in range(1, 9)]
    assert names[:4] == ["Sunset Strip", "Neon Downtown", "Harbour Fog", "Dawn Run"]
    assert names[4:] == names[:4]


# ---------------------------------------------------------------- the game in the engine window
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


def _engine_game(app, mode="Arcade"):
    app.launch(by_id("neon_highway"), mode)
    app.step(2)
    g = app.current_game
    assert g.native and g.view is not None and g.r is None
    return g


def _key(k, down=True):
    kind = pygame.KEYDOWN if down else pygame.KEYUP
    pygame.event.post(pygame.event.Event(kind, key=k, mod=0, unicode="", scancode=0))


def test_engine_window_draws_the_3d_road_and_hud(engine_app):
    g = _engine_game(engine_app)
    _key(pygame.K_UP)
    engine_app.step(30)
    assert g.started and g.speed > 0
    stats = g.view.r.stats
    assert stats["drawn"] > 20 and stats["instances"] > 100
    img = engine_app.engine.read()
    assert img.mean() > 8                                   # a lit scene, not a black frame
    # the game's effects anchor follows the car on screen: centred, in the lower half
    x, y = g.car_screen
    assert abs(x - 640) < 80 and 360 < y < 700


def test_stage_change_continues_the_road_into_the_next_mood(engine_app):
    g = _engine_game(engine_app)
    g.started = True
    old = g.view.stage
    end = old.path.end
    g.pos = g.track.length - 3000
    g.gate_i = len(g.track.gates) - 1
    g._checkpoint()                                          # the final checkpoint starts building stage 2
    assert g._prep is not None
    g.pos = g.track.length + 5
    g.speed = nh.MAX_SPEED * 0.5
    engine_app.step(1)
    assert g.stage == 2 and g.view.stage is not old and g.view.prev is old
    assert np.allclose(g.view.stage.path.pos[0], end[:3])
    assert g.banner[1] == "Neon Downtown" and g.view.stage.look.key == "downtown"
    engine_app.step(3)
    assert g.view.r.stats.get("reflected")                 # the wet city stage mirrors the scene


def test_a_crash_happens_when_the_cars_touch_on_screen(engine_app, app):
    for a, crash in ((engine_app, True), (app, False)):
        g = a.current_game if a.current_game and a.current_game.info.id == "neon_highway" else None
        if g is None:
            a.launch(by_id("neon_highway"), "Arcade")
            a.step(2)
            g = a.current_game
        g.started = True
        for i, c in enumerate(g.cars):
            c.z = g.pos + 90000 + i * 20000
        front = g.pos + nh.PLAYER_Z
        car = g.cars[0]
        car.kind, car.x, car.z = 0, g.px, front + 3.5 / w3.M    # 3.5 m ahead: bumpers touching
        hits = g.hits
        g._collide(front)
        assert (g.hits > hits) is crash


def test_pointer_steering_reads_ui_pixels_in_the_engine_window(engine_app):
    g = _engine_game(engine_app)
    w, h = engine_app.engine.window_size
    pos = (int(w * 0.85), int(h * 0.7))
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(1, 0, 0), touch=False))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=False))
    engine_app.step(20)
    assert g.ptr_mode == "gas" and g.steer > 0.3 and g.px > 0
    assert g.ptr_x == pytest.approx(pos[0] / engine_app.engine.gfx.ui_scale, abs=1)


def test_time_up_reaches_the_results_and_restart_keeps_the_shared_library(engine_app):
    from arcadium.hub.routes import role

    g = _engine_game(engine_app)
    lib = engine_app.engine.shared("neon_highway.library", w3.Library)
    assert g.view.lib is lib
    g.started = True
    g.time_left = 0.05
    for _ in range(240):
        engine_app.step(1)
        if role(engine_app.top) == "results":
            break
    assert role(engine_app.top) == "results"
    view = g.view
    g.restart()
    engine_app.step(2)
    g2 = engine_app.current_game
    assert g2 is not g and g2.view.lib is lib
    assert not view.stage.chunks                             # the finished run gave its road back


def test_endless_draws_hearts_and_the_chain(engine_app):
    g = _engine_game(engine_app, "Endless")
    g.started = True
    g.pass_combo, g.combo_t = 3, 3.0
    g.hits = 1
    engine_app.step(2)
    assert g.endless and g.view.r.stats["drawn"] > 20
    assert math.isfinite(g.points)


def test_a_still_view_stays_equally_bright_frame_after_frame():
    """The interface leaves blending on after each frame; the next 3D frame must not build on the last."""
    from arcadium.app import App
    from arcadium.core.storage import Storage

    try:
        app = App(headless=True, audio=False, engine=True, storage=Storage(memory=True), window_size=(320, 180))
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"no engine: {e}")
    if app.engine is None:
        pytest.skip("no OpenGL 4.3")
    app.launch(by_id("neon_highway"), "Arcade")
    app.step(2)
    g = app.current_game
    g.started = True
    g.pos = g.track.length - 3000                       # on to stage 2: no sun, so no shadow pass runs first
    g.gate_i = len(g.track.gates) - 1
    g._checkpoint()
    for _ in g._prep:
        pass
    g.pos = g.track.length + 5
    app.step(1)
    assert not g.view.stage.look.shadows
    for c in g.cars:
        c.z = g.pos + 90000
    means = []
    for i in range(50):
        g.speed = 0.0
        g.flash.alpha = 0.0
        app.step(1)
        if i in (4, 49):
            means.append(app.engine.read().mean())
    app.running = False
    assert abs(means[1] - means[0]) < 2.0
