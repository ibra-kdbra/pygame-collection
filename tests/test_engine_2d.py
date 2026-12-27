"""Engine 2D kit: textures, atlases, GPU particles and 2D lighting, checked offscreen."""

import math

import numpy as np
import pytest

moderngl = pytest.importorskip("moderngl")

from arcadium.engine import Window, procedural, textures  # noqa: E402
from arcadium.engine.atlas import Atlas  # noqa: E402
from arcadium.engine.canvas import Canvas  # noqa: E402
from arcadium.engine.lights2d import Light, Lighting2D  # noqa: E402
from arcadium.engine.particles import Particles  # noqa: E402

SIZE = (320, 180)


@pytest.fixture(scope="module")
def win():
    try:
        return Window(SIZE, headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")


@pytest.fixture(scope="module")
def canvas(win):
    c = Canvas(win.ctx)
    yield c
    c.release()


def _screen(win):
    data = np.frombuffer(win.read(), np.uint8).reshape(SIZE[1], SIZE[0], 3)
    return data.astype(int)


def _float_target(ctx, size=SIZE):
    tex = ctx.texture(size, 4, dtype="f4")
    return tex, ctx.framebuffer(color_attachments=[tex])


def _read_float(tex):
    w, h = tex.size
    data = np.frombuffer(tex.read(), np.float32).reshape(h, w, 4)
    return data[::-1]                       # top row first, like the screen


# ---------------------------------------------------------------------------- textures
def test_bleed_grows_the_colour_ring_by_ring_and_round_the_edges():
    """Against the plain way to say it: each empty pixel next to coloured ones takes their mean, once for every pass."""
    rng = np.random.default_rng(4)
    for h, w, share in ((9, 14, 0.15), (3, 20, 0.05), (12, 12, 0.5), (2, 5, 0.2)):
        img = rng.integers(0, 256, (h, w, 4), np.uint8)
        img[..., 3] = np.where(rng.random((h, w)) < share, 255, 0)
        img[1, 1, 3] = 255
        for passes in (1, 2, 8):
            rgb, known = img[..., :3].astype(float), img[..., 3] > 0
            mean = rgb[known].mean(axis=0)
            for _ in range(passes):
                was, had = rgb.copy(), known.copy()
                for y in range(h):
                    for x in range(w):
                        near = [((y + dy) % h, (x + dx) % w) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx]
                        near = [was[p] for p in near if had[p]]
                        if near and not had[y, x]:
                            rgb[y, x], known[y, x] = np.mean(near, axis=0), True
            rgb[~known] = mean
            out = textures.bleed_alpha(img, passes)
            assert np.abs(out[..., :3] - rgb).max() <= 0.51 and (out[..., 3] == img[..., 3]).all()


def test_bleed_gives_transparent_pixels_their_neighbours_colour():
    img = np.zeros((8, 8, 4), np.uint8)
    img[2:6, 2:6] = (200, 40, 20, 255)
    out = textures.bleed_alpha(img)
    assert tuple(out[1, 3, :3]) == (200, 40, 20)          # next to the visible block
    assert tuple(out[0, 0, :3]) == (200, 40, 20)          # far away: the mean visible colour
    assert (out[..., 3] == img[..., 3]).all()


def test_normal_map_from_height_is_flat_on_flat_ground_and_tilts_with_slopes():
    flat = textures.normal_map_from_height(np.zeros((8, 8), np.float32))
    assert tuple(flat[4, 4]) == (128, 128, 255, 255)
    ramp = np.tile(np.linspace(0, 1, 16, dtype=np.float32), (16, 1))     # rises to the right
    n = textures.normal_map_from_height(ramp, 8.0)
    assert n[8, 8, 0] < 120 and abs(int(n[8, 8, 1]) - 128) <= 1          # faces left (towards lower ground)
    hill = np.tile(np.linspace(0, 1, 16, dtype=np.float32)[:, None], (1, 16))   # rises towards the bottom
    n = textures.normal_map_from_height(hill, 8.0)
    assert n[8, 8, 1] > 136                                               # faces up (green up)


def test_srgb_texture_draws_its_exact_colours_on_the_interface(win, canvas):
    img = np.zeros((4, 4, 4), np.uint8)
    img[..., :3] = (200, 100, 50)
    img[..., 3] = 255
    tex = textures.from_array(win.ctx, img, mipmaps=False)
    win.screen.clear(0.0, 0.0, 0.0, 1.0)
    canvas.begin(win.screen, SIZE)
    canvas.image(tex, 40, 40, 64, 64)
    canvas.end()
    px = _screen(win)[72, 72]
    assert np.abs(px - (200, 100, 50)).max() <= 2
    tex.release()


def test_image_defaults_to_the_texture_size(win, canvas):
    img = np.full((10, 30, 4), 255, np.uint8)
    tex = textures.from_array(win.ctx, img, mipmaps=False)
    win.screen.clear(0.0, 0.0, 0.0, 1.0)
    canvas.begin(win.screen, SIZE)
    canvas.image(tex, 100, 100)
    canvas.end()
    s = _screen(win)
    assert s[105, 101].min() > 240 and s[105, 128].min() > 240
    assert s[105, 132].max() < 10 and s[112, 110].max() < 10
    tex.release()


# ---------------------------------------------------------------------------- atlas
def _solid(w, h, color):
    a = np.zeros((h, w, 4), np.uint8)
    a[..., :3] = color
    a[..., 3] = 255
    return a


def _ring_part(win, canvas, draw, scale=1.0):
    """How much of each eighth of a circle is lit, clockwise from the right."""
    win.screen.clear(0, 0, 0)
    canvas.begin(win.screen, SIZE, scale=scale)
    draw(canvas)
    canvas.end()
    img = _screen(win)[..., 0] / 255
    y, x = np.mgrid[0:SIZE[1], 0:SIZE[0]]
    turn = np.degrees(np.arctan2(y + 0.5 - SIZE[1] / 2, x + 0.5 - SIZE[0] / 2)) % 360
    return [img[(turn >= k * 45) & (turn < k * 45 + 45)].sum() for k in range(8)]


def test_an_arc_is_the_part_of_a_ring_it_says(win, canvas):
    cx, cy, r = SIZE[0] / 2, SIZE[1] / 2, SIZE[1] * 0.4
    white = (255, 255, 255)
    whole = _ring_part(win, canvas, lambda c: c.ring(cx, cy, r, 6, white))
    assert min(whole) > 0.9 * max(whole) > 0
    part = _ring_part(win, canvas, lambda c: c.arc(cx, cy, r, 6, 0.0, math.pi / 2, white))      # down and to the left of "right": clockwise
    assert part[:2] == pytest.approx(whole[:2], rel=0.12) and sum(part[2:]) < 0.25 * whole[0], "with a little over at its round ends"
    over = _ring_part(win, canvas, lambda c: c.arc(cx, cy, r, 6, math.radians(-90), math.radians(180), white))      # three quarters, through the seam
    assert over[6:] + over[:4] == pytest.approx([whole[0]] * 6, rel=0.12) and sum(over[4:6]) < 0.25 * whole[0]
    assert sum(_ring_part(win, canvas, lambda c: c.arc(cx, cy, r, 6, 1.0, 1.0, white))) == 0.0, "nothing from here to here"


def test_a_rings_width_grows_with_the_interface(win, canvas):
    """Twice the pixels to a unit: twice the ring, not a thinner one."""
    W, H = SIZE
    one = sum(_ring_part(win, canvas, lambda c: c.ring(W / 2, H / 2, H * 0.4, 6, (255, 255, 255))))
    same = sum(_ring_part(win, canvas, lambda c: c.ring(W / 4, H / 4, H * 0.2, 3, (255, 255, 255)), scale=2.0))
    assert same == pytest.approx(one, rel=0.03)


def test_atlas_packs_sprites_without_overlap_and_draws_each(win, canvas):
    atlas = Atlas(win.ctx)
    atlas.add("red", _solid(20, 20, (255, 0, 0)))
    atlas.add("green", _solid(30, 10, (0, 255, 0)))
    strip = np.concatenate([_solid(16, 16, (0, 0, 255)), _solid(16, 16, (255, 255, 0))], axis=1)
    assert atlas.add_sheet("anim", strip, 16, 16) == 2
    atlas.build()
    assert atlas.frames("anim") == ["anim:0", "anim:1"]
    boxes = []
    for r in atlas.regions.values():
        boxes.append((r.u0, r.v0, r.u1, r.v1))
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]
    win.screen.clear(0.0, 0.0, 0.0, 1.0)
    canvas.begin(win.screen, SIZE)
    canvas.sprite(atlas, "red", 40, 40)
    canvas.sprite(atlas, "green", 120, 40, scale=2.0)
    canvas.sprite(atlas, "anim:1", 200, 40, anchor=(0.0, 0.0))
    canvas.end()
    s = _screen(win)
    assert tuple(s[40, 40]) == (255, 0, 0)
    assert tuple(s[40, 95]) == (0, 255, 0) and tuple(s[40, 155]) == (0, 0, 0)     # 60 px wide at scale 2
    assert tuple(s[48, 208]) == (255, 255, 0)
    assert tuple(s[36, 196]) == (0, 0, 0)                 # anchored at its top-left corner
    atlas.release()


def test_sprite_turns_about_its_anchor(win, canvas):
    atlas = Atlas(win.ctx)
    atlas.add("bar", _solid(40, 8, (255, 255, 255)))
    atlas.build()
    win.screen.clear(0.0, 0.0, 0.0, 1.0)
    canvas.begin(win.screen, SIZE)
    canvas.sprite(atlas, "bar", 160, 90, rotation=math.pi / 2, anchor=(0.0, 0.5))   # points down from (160, 90)
    canvas.end()
    s = _screen(win)
    assert s[120, 160].min() > 200 and s[60, 160].max() < 20
    atlas.release()


# ---------------------------------------------------------------------------- particles
def test_particles_spawn_fall_and_die(win):
    ps = Particles(win.ctx, 4096)
    ps.emit(500, (100, 50), area=10, speed=0, life=0.5)
    assert ps.alive() == 500
    pos = ps.positions()
    assert np.abs(pos - (100, 50)).max() <= 10.01
    for _ in range(10):
        ps.update(0.02, gravity=(0, 1000))
    assert ps.positions()[:, 1].mean() > 60                 # fell under gravity
    for _ in range(30):
        ps.update(0.02)
    assert ps.alive() == 0
    ps.release()


def test_particles_ring_buffer_keeps_the_newest(win):
    ps = Particles(win.ctx, 256)
    ps.emit(200, (10, 10), life=5)
    ps.emit(200, (300, 10), life=5)
    pos = ps.positions()
    assert len(pos) == 256
    assert (pos[:, 0] > 200).sum() == 200                   # all of the second burst survives
    ps.release()


def test_particles_drag_settles_on_the_wind(win):
    ps = Particles(win.ctx, 1024)
    ps.emit(100, (0, 0), speed=(200, 200), angle=0.0, spread=0.0, life=10, drag=20.0, gravity=0.0)
    for _ in range(40):
        ps.update(0.05, wind=(0.0, 50.0))
    from arcadium.engine.particles import FLOATS

    data = np.frombuffer(ps.buffer.read(), np.float32).reshape(-1, FLOATS)[:100]
    assert np.allclose(data[:, 2], 0.0, atol=0.5) and np.allclose(data[:, 3], 50.0, atol=0.5)
    ps.release()


def test_particles_draw_light_where_they_are(win):
    ps = Particles(win.ctx, 1024)
    ps.emit(50, (80, 90), speed=0, life=5, size=10, color=(255, 200, 100), intensity=2.0)
    tex, fbo = _float_target(win.ctx)
    fbo.clear()
    ps.draw(fbo, SIZE)
    img = _read_float(tex)
    assert img[90, 80, 0] > 1.0 and img[90, 80, 0] > img[90, 80, 2]
    assert img[90, 240].max() == 0.0
    ps.release()
    fbo.release()
    tex.release()


# ---------------------------------------------------------------------------- lighting
def _lit(win, canvas, lights, occluders=(), normal=(128, 128, 255), view="side", ambient=(0, 0, 0)):
    lt = Lighting2D(win.ctx, SIZE)
    lt.view = view
    with lt.albedo(canvas) as c:
        c.rect(0, 0, *SIZE, (255, 255, 255))
    with lt.normals(canvas) as c:
        c.rect(0, 0, *SIZE, normal)
    with lt.occluders(canvas) as c:
        for x, y, w, h in occluders:
            c.rect(x, y, w, h, (255, 255, 255))
    tex, fbo = _float_target(win.ctx)
    fbo.clear()
    lt.render(fbo, lights, ambient=ambient)
    img = _read_float(tex)
    lt.release()
    fbo.release()
    tex.release()
    return img


def test_light_falls_off_with_distance(win, canvas):
    img = _lit(win, canvas, [Light(160, 90, 120, intensity=2.0, shadows=False)])
    centre, near, edge, outside = img[90, 160, 0], img[90, 200, 0], img[90, 270, 0], img[90, 300, 0]
    assert centre > near > edge >= 0.0 and outside == 0.0


def test_occluder_casts_a_shadow(win, canvas):
    wall = (150, 40, 12, 40)                                # a short wall right of the light
    img = _lit(win, canvas, [Light(110, 60, 160, intensity=2.0)], occluders=[wall])
    behind = img[60, 200, 0]                                 # right of the wall
    mirror = img[60, 20, 0]                                  # same distance on the open side
    assert mirror > 0.05 and behind < mirror * 0.2


def test_shadows_off_lets_light_through(win, canvas):
    wall = (150, 40, 12, 40)
    img = _lit(win, canvas, [Light(110, 60, 160, intensity=2.0, shadows=False)], occluders=[wall])
    assert img[60, 200, 0] == pytest.approx(img[60, 20, 0], rel=0.05)


def test_normals_facing_away_get_less_light(win, canvas):
    towards = _lit(win, canvas, [Light(60, 90, 200, height=40, shadows=False)], normal=(30, 128, 200))
    away = _lit(win, canvas, [Light(60, 90, 200, height=40, shadows=False)], normal=(226, 128, 200))
    # the light is left of (120, 90): a surface tilted left faces it
    assert towards[90, 120, 0] > away[90, 120, 0] * 2


def test_spot_light_only_lights_its_cone(win, canvas):
    img = _lit(win, canvas, [Light(160, 90, 150, shadows=False, cone=(0.0, math.radians(20), 0.05))])
    assert img[90, 220, 0] > 0.05                            # ahead (to the right)
    assert img[90, 100, 0] == 0.0 and img[30, 160, 0] == 0.0  # behind and to the side


def test_view_modes_light_wall_tops_or_faces(win, canvas):
    wall = (180, 20, 100, 140)
    light = [Light(120, 90, 200, intensity=2.0)]
    side = _lit(win, canvas, light, occluders=[wall], view="side")
    top = _lit(win, canvas, light, occluders=[wall], view="top")
    assert side[90, 186, 0] > 0.02                           # the face that sees the light
    assert side[90, 260, 0] == 0.0                           # deep inside: dark
    assert top[90, 260, 0] > 0.01                            # seen from above: lit
    assert top[90, 300, 0] == 0.0                            # still casts its shadow


def test_ambient_lights_everything_drawn(win, canvas):
    img = _lit(win, canvas, [], ambient=(128, 128, 128))
    assert img[10, 10, 0] > 0.1 and img[170, 310, 0] > 0.1


# ---------------------------------------------------------------------------- procedural
def test_noise_tiles_and_repeats_for_a_seed():
    a = procedural.fbm(64, 64, cells=4, octaves=4, seed=3)
    b = procedural.fbm(64, 64, cells=4, octaves=4, seed=3)
    assert np.array_equal(a, b) and a.min() >= 0.0 and a.max() <= 1.0
    seam = np.abs(a[:, 0] - a[:, -1]).mean()
    inside = np.abs(a[:, 31] - a[:, 32]).mean()
    assert seam < inside * 3 + 0.02                          # the wrap is as smooth as any column step


def test_bricks_have_mortar_lower_than_bricks():
    color, height = procedural.bricks(128, 128, rows=4, cols=2, seed=1)
    assert color.shape == (128, 128, 4) and height.shape == (128, 128)
    assert height[0, 5] < height[16, 32]                     # mortar line vs brick middle
