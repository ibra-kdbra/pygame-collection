"""Deep space, fire and the lens: what the engine paints behind a scene, into it, and over it."""

import math

import numpy as np
import pytest

from arcadium.engine import cosmos, mesh
from arcadium.engine import math3d as m3
from arcadium.engine.blaze import Blaze
from arcadium.engine.frame import LENS, Glare, Wave
from arcadium.engine.material import Material

from . import test_engine_3d as kit

SIZE = kit.SIZE
gpu = kit.gpu
RAMP = cosmos.ramp_picture([(0.0, (90, 60, 40)), (0.5, (170, 130, 90)), (1.0, (240, 220, 200))], [(0.0, (30, 60, 110)), (1.0, (200, 220, 240))])


# ---------------------------------------------------------------------------- the noise (no GPU)
def test_the_noise_goes_on_without_a_seam_and_knows_its_own_slopes():
    """The shaders lean on the slopes to stop adding detail in time, so they have to be the real ones."""
    a = cosmos.noise_block(5)
    assert a.shape == (cosmos.SIDE,) * 3 + (4,) and np.array_equal(a, cosmos.noise_block(5)) and not np.array_equal(a, cosmos.noise_block(6))
    h = a[..., 3]
    assert abs(h.mean()) < 0.05 and 0.8 < np.abs(h).max() < 1.3
    for axis, part in ((2, 0), (1, 1), (0, 2)):
        step = np.roll(h, -1, axis) - h
        seam = np.take(step, -1, axis)
        assert np.abs(seam).max() <= np.abs(step).max() and seam.std() < 1.3 * step.std()
        slope = (np.roll(h, -1, axis) - np.roll(h, 1, axis)) / 2 * cosmos.SIDE / cosmos.CELLS
        assert np.allclose(a[..., part], slope, atol=1e-4)


# ---------------------------------------------------------------------------- behind everything
@pytest.fixture(scope="module")
def space(gpu):
    volume = cosmos.NoiseVolume(gpu["win"].ctx)
    assert not volume.uploaded
    sky = cosmos.Cosmos(gpu["win"].ctx, volume)
    yield sky
    sky.release()
    volume.release()


CAMERA = dict(position=(0.0, 0.0, 10.0), target=(0.0, 0.0, 0.0), fov=40.0)


def _world(kind="giant", at=(0.0, 0.0, -20.0), radius=5.0, **kw):
    return cosmos.Planet(kind, at, radius, np.eye(3), RAMP, **{"glow": (0.6, 0.2, 0.1) if kind == "molten" else (0.0, 0.0, 0.0), **kw})


def _picture(gpu, space=None, items=(), post=None, setup=None, extra=None):
    r, frame, win = gpu["r"], gpu["frame"], gpu["win"]
    r.ssao = False
    r.begin(kit._cam(**CAMERA), gpu["env"])
    r.backdrop = space
    if setup is not None:
        setup(r)
    for it in items:
        it(r)
    if extra is not None:
        r.draw_extra(extra)
    old, frame.frame_no = dict(frame.post), 0                         # (the same dither in all of them)
    frame.post = {**old, **(post or {})}
    try:
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
    finally:
        frame.post = old
    assert win.ctx.error == "GL_NO_ERROR"
    return np.frombuffer(win.read(), np.uint8).reshape(SIZE[1], SIZE[0], 3).astype(int)


def _at(x, y, z=-20.0):
    """The pixel a place in the scene is seen at."""
    cam = kit._cam(**CAMERA)
    p = cam.projection(SIZE[0] / SIZE[1]) @ cam.view() @ (x, y, z, 1.0)
    return int((1 - p[1] / p[3]) / 2 * SIZE[1]), int((p[0] / p[3] + 1) / 2 * SIZE[0])


@pytest.mark.parametrize("kind", cosmos.KINDS)
def test_a_world_is_a_ball_in_the_suns_light(gpu, space, kind):
    space.show(_world(kind, haze=(0.5, 0.01, 0.4, 0.05)), stars=(0.0, 0.0))
    img = _picture(gpu, space).sum(axis=2)
    way = np.array(gpu["env"].sun)
    way = way[:2] / np.linalg.norm(way[:2])
    day, night = (img[_at(*(way * 3.6 * k))] for k in (1.0, -1.0))
    assert day > 60 and (kind == "molten" or night < day)
    ys, xs = np.nonzero(img)
    y0, x0 = _at(0.0, 0.0)
    far = np.hypot(xs + 0.5 - x0, ys + 0.5 - y0) / (_at(5.0, 0.0)[1] - x0)
    assert 0.95 < far.max() < 1.12, "round, with a little air, and nothing beside it"


def test_less_of_the_sun_makes_a_darker_world_and_leaves_the_rest_alone(gpu, space):
    seen = []
    ball = kit._mesh(gpu, "ball", mesh.sphere(1.0, 24, 12))
    for share in (1.0, 0.4):
        space.show(_world(sunlight=share), stars=(0.0, 0.0))
        seen.append(_picture(gpu, space, [lambda r: r.draw(ball, Material("m", (190, 190, 190)), m3.translate(2.6, 1.4, 4.0))]))
    y, x = _at(2.6, 1.4, 4.0)
    assert np.array_equal(seen[0][y, x], seen[1][y, x]) and seen[0][y, x].sum() > 60
    y, x = _at(-1.0, 0.0)
    assert seen[1][y, x].sum() < 0.85 * seen[0][y, x].sum()


def test_a_world_hides_what_is_behind_it_and_nothing_before_it(gpu, space):
    """See-through things and fire, which come after it; what is solid comes first, and is always nearer than a world."""
    space.show(_world(), stars=(0.0, 0.0))
    box = kit._mesh(gpu, "box", mesh.box(1, 1, 1))
    red, thin = (Material(n, (0, 0, 0), emissive=(255, 0, 0), emissive_strength=6.0, alpha_mode=mode) for n, mode in (("red", "opaque"), ("thin", "blend")))
    empty = _picture(gpu, space)
    behind = _picture(gpu, space, [lambda r: r.draw(box, thin, m3.translate(0, 0, -34) @ m3.scale(4, 4, 1))])
    y, x = _at(0.0, 0.0)
    assert np.array_equal(empty, behind)
    for mat in (red, thin):
        assert _picture(gpu, space, [lambda r, mat=mat: r.draw(box, mat, m3.translate(0, 0, -10))])[y, x, 0] > empty[y, x, 0] + 60


def test_a_ring_goes_round_its_world(gpu, space):
    ring = cosmos.ring_bands((230, 210, 170), 3)
    axes = m3.rotate_x(math.radians(35))[:3, :3]
    space.show(_world(ring=(1.3, 2.0, 1.0, 0.3), ring_picture=ring), stars=(0.0, 0.0))
    space.planet.axes = axes
    img = _picture(gpu, space).sum(axis=2)
    side = [img[_at(s * 8.2, 0.0)] for s in (-1, 1)]
    assert min(side) > 60 and img[_at(0.0, 9.5)] < 20
    space.planet.ring = None
    assert _picture(gpu, space).sum(axis=2)[_at(8.2, 0.0)] == 0


def test_the_far_sun_stands_where_it_should_and_goes_down_behind_a_world(gpu, space):
    way = np.array((7.0, 4.0, -30.0))
    space.show(None, star=cosmos.Star(tuple(way), (2.0, 2.0, 2.0), 0.03), stars=(0.0, 0.0))
    img = _picture(gpu, space).sum(axis=2)
    y, x = _at(7.0, 4.0)
    assert img[y, x] == 765 == img.max() and img[-1, 0] < 60
    space.show(_world(at=(7.0, 4.0, -20.0)), star=cosmos.Star(tuple(way), (2.0, 2.0, 2.0), 0.03), stars=(0.0, 0.0))
    assert _picture(gpu, space).sum(axis=2)[y, x] < 500


def test_stars_go_by_and_everything_can_go_dark(gpu, space):
    space.show(None, stars=(1.0, 3.0))
    one = _picture(gpu, space)
    assert np.array_equal(one, _picture(gpu, space)) and 0.002 < (one.max(axis=2) > 60).mean() < 0.2
    space.show(None, stars=(1.0, 3.0), slid=0.31)
    assert not np.array_equal(one, _picture(gpu, space))
    space.show(_world(), star=cosmos.Star((0.3, 0.3, -1.0), (2.0, 2.0, 2.0)), light=0.0)
    assert _picture(gpu, space).max() == 0


def test_gas_made_strip_by_strip_is_the_same_as_made_at_once(gpu, space):
    ctx, look = gpu["win"].ctx, cosmos.GasLook(((0.1, 0.02, 0.2), (0.4, 0.1, 0.3), (1.0, 0.6, 0.4)), lamps=((-0.4, 0.2, 0.3, 1.0, (1.0, 0.5, 0.3)),), amount=0.2)
    made = []
    for rows in (None, 7):
        gas = cosmos.Gas(ctx, space.volume, look, height=48, steps=10)
        n = 1
        while not gas.bake(space.gas_program, rows):
            n += 1
        assert gas.ready and n == (1 if rows is None else math.ceil(48 / 7))
        made.append(np.frombuffer(gas.gl.read(), np.float16))
        if rows:
            gas.release()
        else:
            whole = gas
    assert np.array_equal(*made) and np.isfinite(made[0]).all() and made[0].max() > 0.02
    space.show(None, gas=whole, stars=(0.0, 0.0))
    lit = _picture(gpu, space)
    space.show(None, gas=whole, gas_light=0.0, stars=(0.0, 0.0))
    assert lit.max() > 30 and _picture(gpu, space).max() == 0
    whole.release()


def test_the_backdrop_and_the_second_sun_are_for_one_picture_only(gpu, space):
    """Whoever draws next with the same renderer gets the sky of the environment, and one sun."""
    r = gpu["r"]
    plain = _picture(gpu)
    space.show(None, stars=(0.0, 0.0))
    dark = _picture(gpu, space, setup=lambda r: setattr(r, "back_light", ((0.0, 0.0, -1.0), (4.0, 4.0, 4.0))))
    assert dark.max() < plain.max() // 4
    r.begin(kit._cam(**CAMERA), gpu["env"])
    assert r.backdrop is None and r.back_light is None
    assert np.array_equal(plain, _picture(gpu))


def test_a_second_sun_lights_the_edges_that_face_it(gpu, space):
    ball = kit._mesh(gpu, "ball", mesh.sphere(1.0, 24, 12))
    space.show(None, stars=(0.0, 0.0))
    items = [lambda r: r.draw(ball, Material("m", (190, 190, 190)), m3.scale(3, 3, 3))]
    without = _picture(gpu, space, items)
    lit = _picture(gpu, space, items, setup=lambda r: setattr(r, "back_light", ((-1.0, 0.0, -0.4), (3.0, 3.0, 3.0))))
    more = (lit - without).sum(axis=2)
    left, right = _at(-2.7, 0.0, 0.0), _at(2.7, 0.0, 0.0)
    assert more[left] > 60 and more[right] == 0 and more.min() >= 0


# ---------------------------------------------------------------------------- the lens
def _boxes(gpu):
    box = kit._mesh(gpu, "box", mesh.box(1, 1, 1))
    mats = Material("red", (230, 60, 60)), Material("lamp", (0, 0, 0), emissive=(255, 255, 255), emissive_strength=3.0)
    return [lambda r: r.draw(box, mats[0], m3.translate(-2.4, 0.6, 0) @ m3.scale(2, 2, 2)), lambda r: r.draw(box, mats[1], m3.translate(2.9, 1.8, 0))]


def test_a_frame_nobody_wants_a_lens_for_never_makes_one(gpu):
    from arcadium.engine import Frame
    from arcadium.engine.frame import DEFAULT_POST

    assert not any(k in DEFAULT_POST for k in LENS)
    frame, win = Frame(gpu["win"].ctx, SIZE), gpu["win"]
    frame.begin((0.2, 0.1, 0.3))
    frame.end(win.screen)
    before = win.read()
    assert frame.lens is None and frame.glare is None
    frame.post = {**frame.post, "waves": (Wave((0.5, 0.5), 0.2, 0.05, 0.0),)}                        # (a wave that bends nothing)
    frame.begin((0.2, 0.1, 0.3))
    frame.end(win.screen)
    assert frame.lens is not None
    frame.frame_no = 0
    after = np.frombuffer(win.read(), np.uint8).astype(int)
    assert np.abs(after - np.frombuffer(before, np.uint8)).max() <= 1
    frame.release()


def test_whatever_stands_before_a_light_takes_its_glare_away(gpu, space):
    space.show(None, star=cosmos.Star((0.0, 0.0, -1.0), (2.0, 2.0, 2.0), 0.02), stars=(0.0, 0.0))
    box, dark = kit._mesh(gpu, "box", mesh.box(1, 1, 1)), Material("dark", (0, 0, 0), roughness=1.0)
    glare = {"glare": Glare((0.5, 0.5), (2.0, 2.0, 2.0), shafts=0.2, streak=0.2, burst=0.2, ghosts=0.05)}
    open_, shut = [], []
    for post in ({}, glare):
        open_.append(_picture(gpu, space, post=post))
        shut.append(_picture(gpu, space, [lambda r: r.draw(box, dark, m3.scale(3, 3, 1))], post=post))
    more, less = ((b - a)[SIZE[1] // 2 - 30:SIZE[1] // 2 + 30, 20:-20].mean() for a, b in (open_, shut))
    assert more > 8 and less < 0.35 * more


def test_a_wave_bends_the_picture_where_it_is_and_nowhere_else(gpu):
    items = _boxes(gpu)
    plain = _picture(gpu, items=items)
    u, v = 0.5 - 1.4 / 3.64 / 2 / (SIZE[0] / SIZE[1]), 0.5                  # the red box's right side
    bent = _picture(gpu, items=items, post={"waves": (Wave((u, v), 0.10, 0.08, 0.05),)})
    ys, xs = np.nonzero(np.abs(bent - plain).max(axis=2) > 12)
    off = np.hypot((xs + 0.5) / SIZE[1] - u * SIZE[0] / SIZE[1], (ys + 0.5) / SIZE[1] - (1 - v))
    assert len(xs) > 30 and off.max() < 0.10 + 0.08 + 0.02


def test_colours_part_towards_the_edges_only(gpu):
    items = _boxes(gpu)
    plain, parted = _picture(gpu, items=items), _picture(gpu, items=items, post={"fringe": 0.3})
    h, w = SIZE[1] // 2, SIZE[0] // 2
    assert np.abs(parted - plain)[h - 8:h + 8, w - 8:w + 8].max() <= 2 < 20 < np.abs(parted - plain).max()


# ---------------------------------------------------------------------------- fire
@pytest.fixture(scope="module")
def blaze(gpu, space):
    b = Blaze(gpu["win"].ctx, space.volume)
    yield b
    b.release()


HOT, COOL = (4.0, 2.2, 0.8), (1.2, 0.2, 0.05)


def test_fire_can_be_told_of_before_there_is_a_graphics_card():
    b = Blaze(None, None)
    b.ball((0, 0, 0), 1.0, 0.2, 1.0, HOT, COOL)
    b.halo((0, 0, 0), 1.0, HOT, 0.5)
    b.flame((0, 0, 0), (1, 0, 0), 0.2, HOT, COOL)
    b.bolt((0, 0, 0), (1, 0, 0), 0.2, HOT, COOL)
    b.trail([(0, 0, 0), (1, 0, 0), (2, 0, 1)], 0.1, HOT, (0, 5, 0))
    b.trail([(0, 0, 0)], 0.1, HOT, (0, 5, 0))                        # (one point is no line)
    assert not b.uploaded and [len(x) for x in (b.balls, b.soft, b.flames, b.trails)] == [1, 1, 2, 1]
    assert np.isfinite(b.trails[0]).all() and len(b.trails[0]) == 12
    b.clear()
    assert not (b.balls or b.soft or b.flames or b.trails)


def _burn(gpu, space, blaze, tell, items=()):
    space.show(None, stars=(0.0, 0.0))
    blaze.clear(1.0)
    tell(blaze)
    return _picture(gpu, space, items, extra=blaze).sum(axis=2)


@pytest.mark.parametrize("tell", [
    lambda b: b.ball((0, 0, 0), 2.0, 0.15, 3.0, HOT, COOL),
    lambda b: b.halo((0, 0, 0), 2.0, HOT),
    lambda b: b.flame((-1.5, 0, 0), (3.0, 0, 0), 1.6, HOT, COOL),
    lambda b: b.bolt((1.5, 0, 0), (3.0, 0, 0), 1.6, HOT, COOL),
    lambda b: b.trail(np.linspace((-2, 0, 0), (2, 0, 0), 9), 1.0, HOT, (0, 0, 10)),
], ids=["ball", "halo", "flame", "bolt", "trail"])
def test_fire_shines_where_it_is_and_solid_things_stand_before_it(gpu, space, blaze, tell):
    img = _burn(gpu, space, blaze, tell)
    ys, xs = np.nonzero(img > 30)
    (y0, x0), (y1, x1) = _at(-2.2, 2.2, 0.0), _at(2.2, -2.2, 0.0)
    assert len(ys) > 40 and y0 <= ys.min() and ys.max() <= y1 and x0 <= xs.min() and xs.max() <= x1
    box, dark = kit._mesh(gpu, "box", mesh.box(1, 1, 1)), Material("dark", (0, 0, 0), roughness=1.0)
    wall = [lambda r: r.draw(box, dark, m3.translate(0, 0, 4) @ m3.scale(5, 5, 0.2))]
    assert np.array_equal(_burn(gpu, space, blaze, tell, wall), _burn(gpu, space, blaze, lambda b: None, wall))


def test_a_ball_of_fire_burns_out(gpu, space, blaze):
    ages = [_burn(gpu, space, blaze, lambda b, a=age: b.ball((0, 0, 0), 2.0, a, 3.0, HOT, COOL)).sum() for age in (0.1, 0.6, 0.95, 1.0)]
    assert ages[0] > ages[1] > ages[2] >= ages[3] and ages[3] < 0.01 * ages[0]


def test_a_halo_darkens_the_ground_it_lies_on(gpu, space, blaze):
    """So that what stands in the middle of it is seen on a bright world as well."""
    wall = [lambda r: r.draw(kit._mesh(gpu, "box", mesh.box(1, 1, 1)), Material("w", (0, 0, 0), emissive=(188, 188, 188)), m3.translate(0, 0, -4) @ m3.scale(30, 20, 1))]
    plain = _burn(gpu, space, blaze, lambda b: None, wall)
    shaded = _burn(gpu, space, blaze, lambda b: b.halo((0, 0, 0), 2.0, (0, 0, 0), shade=0.6), wall)
    y, x = _at(0, 0, 0)
    assert shaded[y, x] < 0.8 * plain[y, x] and shaded[2, 2] == plain[2, 2]
