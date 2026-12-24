"""Marble Garden's art for the engine remake: the ground cut out of the game's own courses, the plants on it, the things
that stand on the lawns, and the camera. The game's physics decides what is true; the picture has to agree with it."""

import math
import random

import numpy as np
import pytest

from arcadium.engine import math3d as m3
from arcadium.games.marble_tilt import art3d as a
from arcadium.games.marble_tilt import cast3d as c3
from arcadium.games.marble_tilt import ground3d as gd
from arcadium.games.marble_tilt import levels, physics
from arcadium.games.marble_tilt import surfaces3d as sf

COURSES = range(len(levels.COURSES))
HOLED = [i for i in COURSES if levels.COURSES[i].holes]
LEANS = [(x, z) for x in (-1, 0, 1) for z in (-1, 0, 1)]
WET = [i for i in COURSES if levels.COURSES[i].ramps]


COUNTRY = ("valley", "coast", "woods", "lake", "peaks")


@pytest.fixture(scope="module")
def common():
    """What the gardens share, but for the clouds: they take a second each, and the country has a test of its own."""
    real, sf.cloud = sf.cloud, lambda *_a: (np.zeros((8, 8)), np.ones((8, 8)))
    try:
        return a.Common(None)
    finally:
        sf.cloud = real


@pytest.fixture(scope="module")
def cast(common):
    return common.cast


@pytest.fixture(scope="module")
def plots(common):
    """Every course in its own garden, thinly planted: without a window it is all plain data."""
    small = {name: getattr(sf, name) for name in COUNTRY}
    for name in small:
        setattr(sf, name, lambda *_a: np.zeros((8, 8, 4), np.uint8))
    try:
        kits = [a.Kit(None, a.LOOKS[key], common) for key in a.WORLDS]
    finally:
        for name, make in small.items():
            setattr(sf, name, make)
    return [a.Plot(kits[c.world], c, seed=i, thick=0.12) for i, c in enumerate(levels.COURSES)]


def _bounds(pieces, m=None):
    m = m3.identity() if m is None else m
    pts = np.concatenate([m3.transform_points(m @ q, p.positions) for p, mat, q, _t in pieces if mat.alpha_mode != "add" and not mat.shadow_only])
    return pts.min(axis=0), pts.max(axis=0)


def _sound(data):
    p, n, idx = data.positions, data.normals, data.indices
    assert len(idx) and len(idx) % 3 == 0 and idx.max() < len(p)
    assert np.isfinite(p).all() and np.isfinite(data.uvs).all() and np.isfinite(data.tangents).all()
    assert np.abs(np.linalg.norm(n, axis=1) - 1).max() < 1e-3


def _area(tri):
    a, b = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]


def _parts(plot, name):
    return [p for p, mat in plot.parts if mat.name == name]


# ---------------------------------------------------------------------------- the ground
@pytest.mark.parametrize("i", COURSES)
def test_every_course_becomes_a_garden(plots, i):
    plot = plots[i]
    names = {mat.name for _p, mat in plot.parts}
    for data in [p for p, _m in plot.parts] + [p for p, _way in plot.streams]:
        _sound(data)
    c = plot.course
    assert {"turf", "stone", "rock", "grass", "petals"} <= names
    assert ("leaves" in names) and ("earth" in names) == bool(c.holes) and ("bed" in names) == bool(c.ramps) == bool(plot.streams)
    assert bool(plot.lamps) == plot.look.lanterns and ("snow" in names) == (plot.look.snow and bool(c.walls))


@pytest.mark.parametrize("i", HOLED)
def test_a_hole_is_drawn_where_the_marble_falls(plots, i):
    plan, c = plots[i].plan, levels.COURSES[i]
    ball = physics.Marble(c)
    rng = np.random.default_rng(i)
    cells = sorted(c.holes)
    for _ in range(400):
        hx, hz = physics.centre(cells[rng.integers(len(cells))])
        x, z = hx + rng.uniform(-0.8, 0.8), hz + rng.uniform(-0.8, 0.8)
        near = min(math.dist((x, z), physics.centre(q)) for q in cells)
        d = float(plan.sample("hole", x - c.w / 2, z - c.h / 2))
        if near < physics.HOLE_R - 0.03:                           # nobody falls through grass ...
            assert d < 0.0
            ball.respawn((0, 0))
            ball.x, ball.z, ball.grace = x, z, 0.0
            ball.step(1 / 200, (0.0, 0.0))
            assert ball.state == "falling"
        if (math.floor(x), math.floor(z)) not in c.holes:          # ... and no hole reaches past its own cell, but for
            corner = math.dist((x, z), (round(x), round(z))) < 0.25      # the round it takes off a corner of lawn
            assert d > (-0.09 if corner else gd.RIM - 0.06)


@pytest.mark.parametrize("i", COURSES)
def test_the_lawn_covers_all_the_dry_ground_and_only_that(plots, i):
    plan = plots[i].plan
    lawn = _parts(plots[i], "turf")[0]
    tri = lawn.positions[lawn.indices.reshape(-1, 3)]
    mid = tri.mean(axis=1)
    for name in ("hole", "water", "cup"):
        assert plan.sample(name, mid[:, 0], mid[:, 2]).min() > -0.02
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    area = 0.5 * np.abs(e1[:, 0] * e2[:, 2] - e1[:, 2] * e2[:, 0]).sum()
    dry = np.minimum.reduce([plan.edge, plan.hole - gd.RIM, plan.water - gd.SHORE, plan.cup])          # but for the stone edges
    assert area == pytest.approx(np.clip(dry * gd.FINE + 0.5, 0, 1).sum() / gd.FINE ** 2, rel=0.01)
    lit = (np.cross(e1, e2)[:, 1] * lawn.normals[lawn.indices.reshape(-1, 3)[:, 0], 1])
    assert lit.min() > -1e-7                                        # and all of it faces up


@pytest.mark.parametrize("i", COURSES)
def test_walls_stand_where_the_marble_stops(plots, i):
    plot, c = plots[i], levels.COURSES[i]
    W, H = c.w / 2, c.h / 2
    if c.walls:
        body = _parts(plot, "hedge_core")[0].positions
        low = body[body[:, 1] < 0.1]
        x, z = low[:, 0] + W, low[:, 2] + H
        gap = np.min([np.hypot(np.maximum(np.abs(x - q[0] - 0.5) - 0.5, 0), np.maximum(np.abs(z - q[1] - 0.5) - 0.5, 0)) for q in c.walls], axis=0)
        assert gap.max() < 0.02                                     # no hedge reaches into a free cell ...
        blocks = [{(m, n) for m in range(x0, x1) for n in range(z0, z1)} for x0, z0, x1, z1 in gd.hedge_cells(c)]
        assert set().union(*blocks) == c.walls and sum(map(len, blocks)) == len(c.walls)            # ... and none is left out
        leaves = _parts(plot, "leaves")[0].positions                # leaves may brush the marble, no more
        x, z = leaves[:, 0] + W, leaves[:, 2] + H
        on = (np.abs(leaves[:, 0]) < W - 0.05) & (np.abs(leaves[:, 2]) < H - 0.05)
        gap = np.min([np.hypot(np.maximum(np.abs(x - q[0] - 0.5) - 0.5, 0), np.maximum(np.abs(z - q[1] - 0.5) - 0.5, 0)) for q in c.walls], axis=0)
        assert gap[on].max() < 0.12
    kerb = gd.kerb(plot.plan, i).positions
    out = np.maximum(np.abs(kerb[:, 0]) - W, np.abs(kerb[:, 2]) - H)
    assert out.min() > -0.02 and out.max() < gd.KERB + 0.06


@pytest.mark.parametrize("i", COURSES)
def test_nothing_grows_over_what_the_player_has_to_read(plots, i):
    plot, c = plots[i], levels.COURSES[i]
    at = plot.plan.at
    for data in _parts(plot, "grass") + _parts(plot, "petals"):
        p = data.positions
        lawn = (np.abs(p[:, 0]) < c.w / 2) & (np.abs(p[:, 2]) < c.h / 2) & (p[:, 1] < 0.2)
        root = p[lawn]
        assert plot.plan.sample("hole", root[:, 0], root[:, 2]).min(initial=9) > -0.09
        assert plot.plan.sample("water", root[:, 0], root[:, 2]).min(initial=9) > -0.09
        for cell in c.pads:
            x, z = at(cell)
            assert np.maximum(np.abs(root[:, 0] - x), np.abs(root[:, 2] - z)).min(initial=9) > 0.33
        for cell in [*c.flags, c.start]:
            x, z = at(cell)
            assert np.hypot(root[:, 0] - x, root[:, 2] - z).min(initial=9) > 0.31
    front = np.concatenate([d.positions for d in _parts(plot, "grass")])
    front = front[(front[:, 2] > c.h / 2) & (np.abs(front[:, 0]) < c.w / 2)]
    assert front[:, 1].max() < gd.KERB_H + 0.08                     # the wild border never hides the near edge


@pytest.mark.parametrize("i", HOLED)
def test_only_sky_shows_through_a_hole(plots, i):
    """No part of the island's underside turns to the camera behind a hole, whichever way the garden leans."""
    plot, c = plots[i], levels.COURSES[i]
    eye = np.asarray(a.camera(c).position)
    rock = _parts(plot, "rock")[0]
    tri = rock.positions[rock.indices.reshape(-1, 3)].astype(float)
    out = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    for tx, tz in LEANS:
        e = m3.transform_points(np.linalg.inv(a.lean(tx * a.TILT, tz * a.TILT)), [eye])[0]
        p = tri[((e - tri[:, 0]) * out).sum(axis=1) > 1e-9].reshape(-1, 3)
        k = e[1] / (e[1] - p[:, 1])                                 # where the line from the eye crosses the lawn
        x, z = e[0] + (p[:, 0] - e[0]) * k, e[2] + (p[:, 2] - e[2]) * k
        assert plot.plan.sample("hole", x, z).min() > 0.0, (tx, tz)


@pytest.mark.parametrize("i", WET)
def test_the_water_runs_the_way_it_pushes(plots, i):
    plot, c = plots[i], levels.COURSES[i]
    assert {way for _m, way in plot.streams} == set(c.ramps.values())
    for data, way in plot.streams:
        x, z = data.positions[:, 0], data.positions[:, 2]
        cells = set(zip(np.floor(x + c.w / 2 - way[0] * 1e-3).astype(int).tolist(), np.floor(z + c.h / 2 - way[1] * 1e-3).astype(int).tolist(), strict=True))
        assert any(c.ramps.get(q) == way for q in cells)
        assert np.allclose(data.uvs[:, 1], -(x * way[0] + z * way[1]), atol=1e-4)       # up the picture is downstream ...
        tri = data.uvs[data.indices.reshape(-1, 3)]
        p = data.positions[data.indices.reshape(-1, 3)][:, :, [0, 2]]
        assert np.allclose(_area(tri), _area(p), atol=1e-4)                                    # ... and never mirrored
    for way in c.ramps.values():                                    # the sunken arrow has its point downstream too
        (arrow, _mat, m, _t), = plot.kit.cast["plates"].under_water(way, 0.0)
        p = m3.transform_points(m, arrow.positions)
        along, across = p[:, 0] * way[0] + p[:, 2] * way[1], np.abs(p[:, 0] * way[1] + p[:, 2] * way[0])
        assert along[across < 0.03].max() > along[across > across.max() - 0.03].max() + 0.05


def test_the_foams_arrowheads_point_downstream():
    """Up the picture is downstream: the ripples' middles lead their ends."""
    img = sf.foam(256)[..., 3].astype(float)
    middle, side = img[:, 120:136].mean(axis=1), img[:, 176:192].mean(axis=1)
    f = np.fft.fft
    lag = int(np.fft.ifft(f(side - side.mean()) * np.conj(f(middle - middle.mean()))).real.argmax())
    assert 8 < lag < 128                                             # rows count down the picture


# ---------------------------------------------------------------------------- the things on the lawns
def test_everything_is_as_big_as_the_physics_says(cast):
    lo, hi = _bounds(cast["marble"].pose())
    assert np.allclose(hi, physics.R, atol=0.003) and np.allclose(lo, -physics.R, atol=0.003)
    wide = physics.Bumper(0, 0).radius
    lo, hi = _bounds(cast["toadstool"].pose())
    assert hi[0] == pytest.approx(wide, abs=0.02) and -lo[0] == pytest.approx(wide, abs=0.02) and lo[1] > -0.05
    for t in np.linspace(0, 7, 15):
        lo, hi = _bounds(cast["gem"].pose(t, 0.6))
        assert max(hi[0], hi[2], -lo[0], -lo[2]) < physics.GEM_R - 0.15 and lo[1] > 0.05 and hi[1] < 0.75
    lo, hi = _bounds(cast["cup"].pose())
    assert max(hi[0], hi[2]) < 0.5 and gd.CUP_R >= physics.EXIT_R
    lo, hi = _bounds(cast["plates"].pose((1, 0), 0.4))
    assert max(np.abs(lo).max(), np.abs(hi).max()) < 0.5 and hi[1] < 0.06   # flat enough to roll over


@pytest.mark.parametrize("way", sorted(physics.PADS.values()))
def test_a_plates_arrows_point_the_way_it_kicks(cast, way):
    glow = [q for q in cast["plates"].pose(way, 0.0) if q[1].emissive_strength > 0 and max(q[1].emissive) > 0]
    assert glow
    for part, _mat, m, _t in glow:
        p = m3.transform_points(m, part.positions)
        along, across = p[:, 0] * way[0] + p[:, 2] * way[1], np.abs(p[:, 0] * way[1] + p[:, 2] * way[0])
        assert along[across < 0.05].max() > along[across > across.max() - 0.02].max() + 0.05


def test_a_checkpoint_turns_from_pink_to_green_and_its_buds_open(cast):
    flags = cast["flags"]
    shut, reached = flags.checkpoint(1.0, 0.0), flags.checkpoint(1.0, 1.0)
    colours = lambda pose: {tuple(q[1].base_color) for q in pose}  # noqa: E731
    assert colours(shut) != colours(reached) or [q[3] for q in shut] != [q[3] for q in reached]
    for pose in (shut, reached, flags.cup(0.3)):
        for part, _mat, _m, _t in pose:
            _sound(part)
    assert _bounds(flags.cup(0.0))[1][1] > _bounds(shut)[1][1] + 0.2             # the way out stands highest


def test_the_marble_rolls_the_way_it_moves(cast):
    """Its heart turns with it, and its glass stays where the ball is."""
    still, rolled = cast["marble"].pose(m3.identity()), cast["marble"].pose(m3.rotate_z(-0.5))
    heart = [m3.transform_points(p[1][2], [(0, 0.1, 0)])[0] for p in (still, rolled)]
    assert heart[1][0] > heart[0][0] + 0.03                         # rolling to the right carries its top to the right
    assert np.allclose(rolled[0][2][:3, 3], 0)


# ---------------------------------------------------------------------------- the camera
@pytest.mark.parametrize("aspect", [16 / 9, 16 / 10, 4 / 3, 21 / 9])
def test_every_course_fits_the_window_whichever_way_it_leans(aspect):
    for c in levels.COURSES:
        cam = a.camera(c, aspect)
        vp = cam.projection(aspect) @ cam.view()
        for tx, tz in LEANS:
            m = vp @ a.lean(tx * a.TILT, tz * a.TILT)
            pts = [(x * c.w / 2, y, z * c.h / 2) for x in (-1, 1) for z in (-1, 1) for y in (0.0, gd.HEDGE_H)]
            p = m3.transform_points(m, pts)
            assert np.abs(p[:, :2]).max() < 0.99, (c.name, tx, tz)
        flat = m3.transform_points(vp, [(x * c.w / 2, 0, z * c.h / 2) for x in (-1, 1) for z in (-1, 1)])
        assert flat[:, 1].max() < 0.83                               # clear of the clock at the top
        assert np.ptp(flat[:, 0]) > 1.55 or np.ptp(flat[:, 1]) > 1.2  # and no smaller than it has to be


@pytest.mark.parametrize("aspect", [16 / 9, 4 / 3, 21 / 9])
def test_the_garden_can_stand_beside_the_middle(aspect):
    """The course select shows it on the right, with the cards on the left."""
    for c in levels.COURSES[::3]:
        cam = a.camera(c, aspect, (960.0, 340.0, 480.0, 320.0))
        p = m3.transform_points(cam.projection(aspect) @ cam.view(), [(x * (c.w / 2 + gd.KERB), y, z * (c.h / 2 + gd.KERB)) for x in (-1, 1) for z in (-1, 1) for y in (0.0, 0.3)])
        across, up = (p[:, 0].min() + p[:, 0].max()) / 4 + 0.5, 0.5 - (p[:, 1].min() + p[:, 1].max()) / 4
        assert across == pytest.approx(0.75, abs=0.01) and up == pytest.approx(340 / 720, abs=0.02)
        assert np.ptp(p[:, 0]) / 2 * min(1.0, aspect / (16 / 9)) <= 0.38 and p[:, 0].max() < 0.98


@pytest.mark.parametrize("i", COURSES)
def test_the_marble_is_never_lost_behind_a_hedge(i):
    c = levels.COURSES[i]
    eye = np.asarray(a.camera(c).position)
    for x, z in sorted(c.walls):
        if (x, z - 1) in c.walls or z == 0:
            continue
        ball = np.array((x + 0.5 - c.w / 2, physics.R, z - physics.R - c.h / 2))   # touching the hedge's far side
        for tx, tz in LEANS:
            m = a.lean(tx * a.TILT, tz * a.TILT)
            e = m3.transform_points(np.linalg.inv(m), [eye])[0]                      # the eye, seen from the board
            top = np.array((0, gd.HEDGE_H + 0.04, z - c.h / 2))
            k = (top[2] - e[2]) / (ball[2] - e[2])
            over = e[1] + (ball[1] + physics.R * 0.35 - e[1]) * k                     # its upper third clears the top
            assert over > top[1], (c.name, (x, z), tx, tz)


def test_the_garden_leans_the_way_the_marble_is_pulled():
    right = a.lean(a.TILT, 0) @ np.array((3.0, 0, 0, 1))
    near = a.lean(0, a.TILT) @ np.array((0, 0, 3.0, 1))
    assert right[1] < -0.4 and near[1] < -0.4
    plan = gd.Plan(levels.COURSES[0])
    m = a.marble_at(plan, 2.5, 3.5)
    assert np.allclose(m[:3, 3], (*np.array(plan.at((2, 3)))[:1], physics.R, plan.at((2, 3))[1]))
    assert a.marble_at(plan, 2.5, 3.5, 0.6)[1, 3] < 0


# ---------------------------------------------------------------------------- the five gardens
def test_every_world_has_its_garden_and_the_colours_that_matter_stand_out():
    assert len(a.WORLDS) == len(levels.WORLDS) if hasattr(levels, "WORLDS") else len(a.WORLDS) >= max(c.world for c in levels.COURSES) + 1
    for look in a.LOOKS.values():
        lawn = np.array(look.soil, float)
        for colour in (c3.CRIMSON, c3.GEM, c3.AMBER, c3.CUP, c3.CAP):
            assert np.abs(lawn - colour).max() > 60, look.name
        assert callable(getattr(sf, look.land)) and look.sun[0] > 25


@pytest.mark.parametrize("key", a.WORLDS)
def test_the_country_below_is_painted_from_edge_to_edge(key):
    img = getattr(sf, a.LOOKS[key].land)()
    assert img.dtype == np.uint8 and img.shape[2] == 4 and img.shape[1] > img.shape[0] >= 512
    assert img[..., :3].std() > 12 and (img[..., 3] == 255).all()
    blocks = img[: img.shape[0] // 128 * 128, :, :3].reshape(-1, 128, img.shape[1] // 128, 128, 3).std(axis=(1, 3)).max(axis=2)
    assert blocks.min() > 2                                         # nowhere is just one flat colour


def test_a_garden_always_looks_the_same_and_leaves_the_games_chance_alone(plots):
    random.seed(4)
    np.random.seed(4)
    want = random.random(), np.random.random()
    random.seed(4)
    np.random.seed(4)
    again = a.Plot(plots[1].kit, levels.COURSES[1], seed=1, thick=0.12)
    assert (random.random(), np.random.random()) == want
    for (p, _m), (q, _n) in zip(plots[1].parts, again.parts, strict=True):
        assert np.array_equal(p.positions, q.positions) and np.array_equal(p.uvs, q.uvs)


def test_lanterns_stand_on_hedges_and_walls_not_on_the_lawn(plots):
    for plot in plots:
        for k, (x, _y, z) in enumerate(plot.lamps):
            cell = (math.floor(x + plot.plan.W / 2), math.floor(z + plot.plan.H / 2))
            assert plot.course.is_wall(cell)
            assert all(math.dist((x, z), (q[0], q[2])) > 2.9 for q in plot.lamps[:k])
        assert len(plot.lamps) <= 24


def test_a_garden_draws_with_holes_to_look_through_and_a_marble_that_falls():
    pytest.importorskip("moderngl")
    from arcadium.engine import Frame, Window
    from arcadium.engine.renderer3d import Renderer3D

    size = (480, 270)
    try:
        win = Window(size, headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    look = a.LOOKS["meadow"]
    kit = a.Kit(win.ctx, look)
    env = a.environment(win.ctx, look, size=(128, 64), samples=16)
    r = Renderer3D(win.ctx, size, shadow_size=1024, cascades=2)
    r.ssao = False
    frame = Frame(win.ctx, size)
    frame.post.update(vignette=0.0, bloom=0.0)
    c = levels.COURSES[2]
    plot = a.Plot(kit, c, seed=2, thick=0.3)
    cam = a.camera(c, 16 / 9)
    far = float(np.linalg.norm(cam.position))
    r.shadow_near, r.shadow_distance = far - 12, far + 13

    def shot(ball=None, drop=0.0, garden=True, gems=()):
        r.begin(cam, env, lights=[], fog=None, time=0.0)
        kit.draw_sky(r, cam, 0.0)
        if garden:
            plot.draw(r, m3.identity(), 0.0, gems=set(gems), sun=env.sun, marble=None if ball is None else (a.marble_at(plot.plan, *ball, drop), m3.identity()))
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
        return np.frombuffer(win.read(), np.uint8).reshape(size[1], size[0], 3).astype(int)

    vp = cam.projection(16 / 9) @ cam.view()

    def pixel(x, z, y=0.0):
        p = m3.transform_points(vp, [(x - c.w / 2, y, z - c.h / 2)])[0]
        return round((0.5 - p[1] / 2) * size[1]), round((p[0] / 2 + 0.5) * size[0])

    sky, empty = shot(garden=False), shot()
    deep = [q for q in c.holes if (q[0], q[1] - 1) in c.holes and (q[0], q[1] + 1) in c.holes]
    for q in deep[::3]:                                             # the country below shows in the holes ...
        y, x = pixel(*physics.centre(q))
        assert np.abs(empty[y, x] - sky[y, x]).max() < 10
    y, x = pixel(8.5, 5.5)
    lawn = empty[y - 4:y + 5, x - 4:x + 5].mean(axis=(0, 1))
    assert lawn[1] > lawn[0] + 15 and lawn[1] > lawn[2] + 25        # ... and grass is green everywhere else
    y, x = pixel(8.5, 5.5, physics.R)
    ball = shot((8.5, 5.5))[y - 3:y + 4, x - 3:x + 4].mean(axis=(0, 1))
    assert ball[0] > ball[1] + 40                                   # the marble is red ...
    hole = physics.centre(deep[0])
    on, gone = shot(hole), shot(hole, drop=5.0)
    assert np.abs(on - empty).max(axis=2).astype(bool).sum() > np.abs(gone - empty).max(axis=2).astype(bool).sum()
    gem = sorted(c.gems)[0]
    y, x = pixel(*physics.centre(gem), c3.GEM_AT)
    lit = shot(gems=[gem])[y - 2:y + 3, x - 2:x + 3].mean(axis=(0, 1))
    assert lit[2] > lit[0] + 40                                     # ... and a gem is cyan
    plot.release()
    kit.release()
