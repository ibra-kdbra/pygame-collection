"""What lies under Astro Drift's field: a world, its ring and its air, stars, gas, and the lamps along the field's edge.

The world is a real ball in the same sun as the rocks, six hundred metres down, so its day side and its night side are where
theirs are. It stands still and its picture slides round it: that is how it turns. Everything is placed the way the picture
shows it (``art3d.World``), whatever the window's shape.

``Space`` is what every place has: stars, and the lamps. ``Sky`` is one place's world. Making either uses no OpenGL, so both can
be made on another thread; what they are made of goes to the GPU when it is first drawn.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine import painting as pt
from ...engine.fx3d import soft_disc
from ...engine.material import Material
from . import art3d as a
from . import field3d as fd
from . import worlds3d as wd

F32 = np.float32
HALF = math.tan(math.radians(a.FOV) / 2)             # half a picture's height, one metre away
RIGHT = np.array((1.0, 0.0, 0.0))
REACH = 60.0 + a.AWAY                                # how far the camera is from a world, about: 60 metres to the field and then down


def under(x: float, y: float, deep: float = a.AWAY) -> np.ndarray:
    """The place ``deep`` metres under the field that is seen (x, y) from the picture's middle, in half pictures' heights."""
    k = HALF * (60.0 + deep)
    return a.DOWN * deep + RIGHT * x * k + a.UP * y * k


def measures(world) -> tuple:
    """(where a world's middle is, its radius in metres)."""
    return under(*world.at), world.size * HALF * REACH


def axis_of(world) -> np.ndarray:
    """How a world's axis is tipped: a rotation of its poles, which stand upright in the picture at first."""
    tip, lean = (math.radians(v) for v in world.lean)
    upright = np.stack([RIGHT, a.UP, -a.DOWN], axis=1)                     # x across, y up the picture, z to the player's eye
    return upright @ (m3.rotate_z(-lean) @ m3.rotate_x(tip))[:3, :3].astype(np.float64)


def light_only(rgb) -> np.ndarray:
    """A picture of light (0-1, on black) as one to lay on by adding: its colours at full strength, and how much of them as the
    see-through part, so that where it is black there is nothing at all, not even a sheen."""
    rgb = np.asarray(rgb, F32)
    k = np.maximum(rgb.max(axis=-1, keepdims=True), 1e-4)
    return pt.rgba(rgb / k, k[..., 0] ** 2.2)


def ring_shade(points, sun, world, middle, radius, picture) -> np.ndarray:
    """How much light gets through the ring to points of the ball (1: all of it)."""
    n = axis_of(world)[:, 1]
    along = float(sun @ n)
    if abs(along) < 1e-3:
        return np.ones(len(points))
    rel = points - middle
    t = -(rel @ n) / along
    hit = rel + t[:, None] * sun
    rho = np.linalg.norm(hit, axis=1) / radius
    _c, first, last = world.ring
    thick = np.convolve(picture[:, 3], np.ones(41) / 41, "same")
    k = np.interp((rho - first) / (last - first), np.linspace(0, 1, len(thick)), thick, left=0, right=0)
    return 1 - 0.82 * np.where(t > 0, k, 0)


def ball(world, sun, picture=None) -> mesh.MeshData:
    """The world itself, in place, with its ring's shadow lying on it."""
    middle, radius = measures(world)
    data = mesh.sphere(1.0, 192, 96)
    turn = axis_of(world)
    normals = data.normals @ turn.T
    points = normals * radius + middle
    out = mesh.MeshData(points, normals, data.uvs, data.indices)
    return out if picture is None else out.shaded(ring_shade(points, sun, world, middle, radius, picture))


def ring(world, sun, around: int = 256, across: int = 10) -> mesh.MeshData:
    """And its ring, with the world's shadow across it."""
    middle, radius = measures(world)
    turn = axis_of(world)
    _c, first, last = world.ring
    j, i = np.mgrid[0:around + 1, 0:across + 1]
    t, k = j.reshape(-1) / around * math.tau, i.reshape(-1) / across
    rel = np.stack([np.cos(t), np.zeros(len(t)), np.sin(t)], axis=1) * (first + (last - first) * k)[:, None] * radius
    p = rel @ turn.T
    toward = p @ sun
    off = np.linalg.norm(p - toward[:, None] * sun, axis=1) / radius
    dark = np.where(toward < 0, np.clip((1.03 - off) / 0.06, 0, 1), 0)
    n = turn[:, 1] * (1 if turn[:, 1] @ a.DOWN < 0 else -1)                # (the side that is seen)
    tri = mesh._grid_indices(around, across).reshape(-1, 3)
    q = p[tri[0]]
    if np.cross(q[1] - q[0], q[2] - q[0]) @ n < 0:
        tri = tri[:, ::-1]
    data = mesh.MeshData(p + middle, np.tile(n, (len(p), 1)), np.stack([k, j.reshape(-1) / around], axis=1), tri.reshape(-1))
    return data.shaded(1 - 0.97 * dark)


def air_picture(size: int = 128) -> np.ndarray:
    """A world's glowing edge: across, from inside the ball to out in the dark; down, from its day side to its night side."""
    x = np.linspace(0, 1, size, dtype=F32)[None]
    y = np.linspace(0, 1, size, dtype=F32)[:, None]
    limb = 0.62                                                            # (where the ball ends)
    inner = np.where(x < limb, np.clip(x / limb, 0, 1) ** 3.2 * 0.62, 0)
    outer = np.where(x >= limb, np.exp(-(x - limb) / 0.085) * pt.step(1.0, 0.8, x), 0)
    return np.clip((inner + outer) * pt.step(0.80, 0.18, y) ** 1.4, 0, 1)


def air(world, sun, eye) -> mesh.MeshData:
    """The air: a hoop in front of the ball that lies exactly along its edge, seen from ``eye``."""
    middle, radius = measures(world)
    to = middle - eye
    far = np.linalg.norm(to)
    to = to / far
    near = far - radius * 1.02
    edge = near * math.tan(math.asin(radius / far))
    s = sun - to * (sun @ to)
    s = s / max(np.linalg.norm(s), 1e-6)
    side = np.cross(to, s)
    around, spans = 192, (0.80, 1.1165)                                    # (the limb is at 0.62 of the way across)
    t = np.arange(around + 1) / around * math.tau
    rim = np.cos(t)[:, None] * s + np.sin(t)[:, None] * side
    points = np.stack([eye + to * near + rim * edge * k for k in spans], axis=1).reshape(-1, 3)
    v = (1 - np.cos(t)) / 2
    uv = np.stack([np.tile((0.0, 1.0), around + 1), np.repeat(v, 2)], axis=1)
    return mesh.MeshData(points, np.tile(-to, (len(points), 1)), uv, mesh._grid_indices(around, 1).reshape(-1))


STARS = 3.9                                          # how far to either side there are stars, in half pictures' heights


def star_places(seed: int, n: int = 1500) -> tuple:
    """(places, sizes, light) of the stars: many faint ones, a few bright, thicker along a band."""
    rng = np.random.default_rng(seed)
    x, y = rng.uniform(-STARS, STARS, n), rng.uniform(-2.0, 2.0, n)
    band = rng.random(n) < 0.35
    y[band] = 0.35 * x[band] + rng.normal(0, 0.28, band.sum()) + 0.1
    bright = rng.random(n) ** 9
    p = np.stack([under(u, v, 1700.0) for u, v in zip(x, y, strict=True)])
    warm = rng.random(n)[:, None]
    colour = np.float32((0.62, 0.78, 1.0)) * (1 - warm) + np.float32((1.0, 0.82, 0.6)) * warm
    return p, 1.1 + 3.6 * bright, colour * (0.30 + 3.2 * bright)[:, None]


# ---------------------------------------------------------------------------- the edge
STEP = 80.0                                          # pixels from one lamp of the edge to the next


def lamps_of_the_edge() -> tuple:
    """(places in pixels, True where the edge runs across) of the lamps along the field's edge."""
    from ...config import HEIGHT, WIDTH

    xs, ys = np.arange(STEP / 2, WIDTH, STEP), np.arange(STEP / 2, HEIGHT, STEP)
    p = [(x, y) for y in (0.0, float(HEIGHT)) for x in xs] + [(x, y) for x in (0.0, float(WIDTH)) for y in ys]
    return np.array(p), np.arange(len(p)) < 2 * len(xs)


def warning(places, x, y, r) -> np.ndarray:
    """How strongly each lamp shines (0-1) because something is about to come through beside it, or is just doing so."""
    if not len(np.atleast_1d(x)):
        return np.zeros(len(places))
    d = np.hypot(places[:, None, 0] - np.asarray(x)[None], places[:, None, 1] - np.asarray(y)[None]) - np.asarray(r)[None]
    k = np.clip(1.0 - d.min(axis=1) / 90.0, 0, 1)
    return k * k * (3 - 2 * k)


class Space:
    """What is there wherever the game is, from the first picture on: stars, and the lamps along the field's edge."""

    def __init__(self, ctx):
        self.card, self.lamp = mesh.Mesh(ctx, _card()), mesh.Mesh(ctx, mesh.box(1.0, 1.0, 1.0))
        self.dot = soft_disc(ctx, 32, later=True)
        self.star = Material("star", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), base_color_tex=self.dot, alpha_mode="add", casts_shadow=False, fog=0.0)
        self.lit = Material("lane", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), alpha_mode="add", casts_shadow=False, fog=0.0)
        self.edge, self.across = lamps_of_the_edge()
        self.made = [self.card, self.lamp, self.dot]
        self._stars: dict = {}

    def stars(self, look, gone: float = 0.0, speed: float = 0.0, light: float = 1.0) -> tuple:
        """(matrices, tints) of a place's stars. ``gone``: how far the whole sky has slid to the left, in half pictures' heights;
        ``speed``: how fast it does, in the same measure a second, which draws them out into lines."""
        if look.seed not in self._stars:
            p, size, colour = star_places(look.seed)
            self._stars[look.seed] = _cards(p, size), np.concatenate([colour, np.ones((len(p), 1), F32)], axis=1).astype(F32)
        m, tint = self._stars[look.seed]
        if gone or speed or light != 1.0:
            m, tint = m.copy(), tint.copy()
            wide = 2 * STARS * HALF * (60.0 + 1700.0)
            m[:, 0, 3] = (m[:, 0, 3] - gone * HALF * (60.0 + 1700.0) + wide / 2) % wide - wide / 2
            m[:, 0, 0] += speed * HALF * (60.0 + 1700.0) / 24.0             # (twice as far as one goes in a frame: its line is as long as the way of two)
            m[:, :3, 1] *= (1.0 + 0.6 * speed) ** -0.5                       # (and thinner)
            tint[:, :3] *= light * (1.0 + 0.2 * speed) ** -0.5
        return m, tint

    def draw(self, r, look, near=((), (), ()), lane=1.0, gone: float = 0.0, speed: float = 0.0, light: float = 1.0) -> None:
        """``near``: x, y and radius of whatever may come through the edge. ``lane``: how bright the lamps are, all of them or each."""
        r.draw_instanced(self.card, self.star, *self.stars(look, gone, speed, light))
        if np.max(lane) <= 0:
            return
        on = warning(self.edge, *near)
        x, z = fd.place(self.edge[:, 0], self.edge[:, 1])
        m = np.zeros((len(on), 4, 4), F32)
        long, thin = 0.34 + 0.5 * on, 0.030 + 0.022 * on
        m[:, 0, 0], m[:, 2, 2] = np.where(self.across, long, thin), np.where(self.across, thin, long)
        m[:, 1, 1], m[:, 3, 3] = 0.02, 1.0
        m[:, 0, 3], m[:, 2, 3] = x, z
        tint = np.ones((len(on), 4), F32)
        tint[:, :3] = a.lin(look.lane)[None] * ((0.16 + 2.6 * on ** 2) * lane)[:, None]
        r.draw_instanced(self.lamp, self.lit, m, tint)

    def release(self) -> None:
        for thing in self.made:
            thing.release()


class Sky:
    """One place's world and the gas behind it. ``pictures`` is what ``paint`` made."""

    def __init__(self, ctx, look, pictures=None):
        self.ctx, self.look = ctx, look
        self.sun, _c = a.sun_of(look)
        world = look.world
        surface, glow, ring_, gas = pictures or paint(look)

        def tex(x, repeat=False):
            return textures.Later(ctx, x, repeat=repeat, bleed=False)

        self.textures = [tex(surface, repeat=True)]
        k = world.light
        self.skin = Material("world", base_color=tuple(255 * k ** (1 / 2.2) for _ in range(3)), roughness=0.92, base_color_tex=self.textures[0], casts_shadow=False, fog=0.0)
        if glow is not None:
            self.textures.append(tex(glow, repeat=True))
            self.skin.emissive, self.skin.emissive_strength, self.skin.emissive_tex = (255, 255, 255), world.glow, self.textures[-1]
        self.ring = None
        cross = None
        if world.ring:
            cross = ring_
            self.textures.append(tex(pt.rgba(np.repeat(ring_[None, :, :3], 4, axis=0), np.repeat(ring_[None, :, 3], 4, axis=0))))
            self.band = Material("ring", base_color=(150, 150, 150), roughness=0.9, base_color_tex=self.textures[-1], alpha_mode="blend", translucency=0.4, double_sided=False,
                                 casts_shadow=False, fog=0.0)
            self.ring = mesh.Mesh(ctx, ring(world, self.sun))
        self.ball = mesh.Mesh(ctx, ball(world, self.sun, cross))
        self.textures.append(tex(gas))
        self.gas = Material("gas", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=look.clouds[3] * 0.5, emissive_tex=self.textures[-1], base_color_tex=self.textures[-1], alpha_mode="add",
                            casts_shadow=False, fog=0.0)
        self.card = mesh.Mesh(ctx, _card())
        edge = air_picture()
        self.textures.append(tex(pt.rgba(np.ones_like(edge), edge)))
        self.sheen = Material("air", base_color=(0, 0, 0), roughness=1.0, emissive=world.air, emissive_strength=world.haze, base_color_tex=self.textures[-1], alpha_mode="add",
                              double_sided=True, casts_shadow=False, fog=0.0)
        self.sheet = None
        self.made = [m for m in (self.ball, self.ring, self.card) if m is not None] + self.textures

    def _air(self, eye, sun) -> tuple:
        """The air as ``eye`` sees it, and how far it is turned: its bright side follows the sun."""
        if self.sheet is None or np.abs(self.sheet[0] - eye).max() > 1.0:          # (a shake is too small to show)
            if self.sheet is not None:
                self.sheet[1].release()
            self.sheet = eye, mesh.Mesh(self.ctx, air(self.look.world, self.sun, eye))
        at, sheet = self.sheet
        if np.allclose(sun, self.sun, atol=1e-4):
            return sheet, m3.identity()
        to = measures(self.look.world)[0] - at
        to = to / np.linalg.norm(to)
        one, two = (v - to * (v @ to) for v in (np.asarray(self.sun, np.float64), np.asarray(sun, np.float64)))
        turn = math.atan2(float(np.cross(one, two) @ to), float(one @ two))
        return sheet, m3.translate(*at) @ m3.quat_matrix(m3.quat_axis(to, turn)) @ m3.translate(*-at)

    def draw(self, r, cam, time: float = 0.0, sun=None, light: float = 1.0, slide: float = 0.0, gas: float = 1.0) -> None:
        """``sun``: where it is now, if it moves. ``light``: how far the world has come out of the dark (0 to 1). ``slide``: how far
        it is off its place, to the right, in half pictures' heights."""
        if gas > 0:
            r.draw(self.card, self.gas, _cards(under(0, 0, 1800.0)[None], np.array([HALF * 1860.0 * 2]))[0] @ m3.scale(3.2, 1.6, 1.0), (gas * light, gas * light, gas * light, 1.0))
        if light <= 0:
            return
        self.skin.uv_shift = (self.look.world.turn - time * self.look.world.spin, 0.0)
        there = m3.translate(slide * HALF * REACH, 0.0, 0.0)
        full, solid = (light, light, light, min(1.0, light * 4.0)), (light, light, light, light)
        r.draw(self.ball, self.skin, there, full)
        if self.ring is not None:
            r.draw(self.ring, self.band, there, solid)
        sheet, turn = self._air(np.asarray(cam.position, np.float64), self.sun if sun is None else sun)
        r.draw(sheet, self.sheen, there @ turn, full)

    def release(self) -> None:
        for thing in self.made:
            thing.release()
        if self.sheet is not None:
            self.sheet[1].release()


def _card() -> mesh.MeshData:
    """A square one metre wide that faces +z."""
    p = np.array([(-0.5, -0.5, 0), (0.5, -0.5, 0), (0.5, 0.5, 0), (-0.5, 0.5, 0)], F32)
    return mesh.MeshData(p, np.tile(F32((0, 0, 1)), (4, 1)), np.array([(0, 1), (1, 1), (1, 0), (0, 0)], F32), np.array([0, 1, 2, 0, 2, 3], np.uint32))


def _cards(points, size) -> np.ndarray:
    """Matrices that lay cards square to the camera's gaze."""
    m = np.zeros((len(points), 4, 4), F32)
    m[:, :3, 0], m[:, :3, 1], m[:, :3, 2] = RIGHT * size[:, None], a.UP * size[:, None], -a.DOWN * size[:, None]
    m[:, :3, 3], m[:, 3, 3] = points, 1.0
    return m


def paint(look, w: int = 3072, hands: int | None = None, stop=None) -> tuple:
    """The pictures of one place's sky: nothing here needs OpenGL, so it can be done ahead of time on another thread. ``hands``:
    how many threads may paint at once (as many as the processor has to spare unless given). ``stop()`` says whether nobody
    wants it any more, which ends it with ``worlds3d.Stopped``."""
    world = look.world
    surface, glow = wd.paint(world.kind, w, w // 2, hands, stop)
    cross = wd.ring_picture(world.ring[0], look.seed) if world.ring else None
    return pt.rgba(surface), None if glow is None else pt.rgba(glow), cross, light_only(wd.nebula(960, 480, look.clouds[:3], look.seed))
