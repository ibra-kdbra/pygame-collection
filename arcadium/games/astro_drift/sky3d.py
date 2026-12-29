"""What lies under Astro Drift's field: a world with its air and its ring, gas, stars, a far sun, a belt of rocks on the way down to
them, and the lamps along the field's edge.

The world is a real ball in the same sun as the rocks, six hundred metres down, so its day side and its night side are where
theirs are. It is painted by the engine's ``cosmos``, behind everything, from what ``worlds3d`` says it is made of. The far sun
stands behind the field and lights the edges of whatever is on it. Everything is placed the way the picture shows it
(``art3d.World``), whatever the window's shape.

``Edge`` and ``Belt`` use no OpenGL to be made, so both can be made on another thread. ``Heavens`` is what the window keeps: the
painter, and each place's gas, which is worked out once, a strip at a time.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.tween import clamp
from ...engine import cosmos, fx3d, mesh
from ...engine import math3d as m3
from ...engine import painting as pt
from ...engine.blaze import Blaze
from ...engine.frame import Glare
from ...engine.material import Material
from . import art3d as a
from . import field3d as fd
from . import rocks3d
from . import worlds3d as wd

F32 = np.float32
HALF = math.tan(math.radians(a.FOV) / 2)             # half a picture's height, one metre away
RIGHT = np.array((1.0, 0.0, 0.0))
REACH = a.EYE + a.AWAY                               # how far the camera is from a world, about: down to the field, and then on
GAS = 0.66, 96, 800                                  # the gas is this many rows high for each of the picture's, and at least and at most so many
RIM = 1.5                                            # how much of the far sun's light falls on the edges of things
STRIP = 24                                           # rows of gas worked out in a frame, beside a game


def under(x: float, y: float, deep: float = a.AWAY) -> np.ndarray:
    """The place ``deep`` metres under the field that is seen (x, y) from the picture's middle, in half pictures' heights."""
    k = HALF * (a.EYE + deep)
    return a.DOWN * deep + RIGHT * x * k + a.UP * y * k


def measures(world) -> tuple:
    """(where a world's middle is, its radius in metres)."""
    return under(*world.at), world.size * HALF * REACH


def axis_of(world) -> np.ndarray:
    """How a world's axis is tipped: a rotation of its poles, which stand upright in the picture at first."""
    tip, lean = (math.radians(v) for v in world.lean)
    upright = np.stack([RIGHT, a.UP, -a.DOWN], axis=1)                     # x across, y up the picture, z to the player's eye
    return upright @ (m3.rotate_z(-lean) @ m3.rotate_x(tip))[:3, :3].astype(np.float64)


def seen_at(cam, aspect: float, way) -> tuple | None:
    """Where in the picture (0 to 1, across and up) something very far off is that lies ``way``; None if it is behind the camera."""
    q = (cam.projection(aspect) @ cam.view()) @ np.append(np.asarray(cam.position, np.float64) + np.asarray(way) / np.linalg.norm(way) * 1000.0, 1.0)
    return None if q[3] <= 0 else (float(q[0] / q[3] * 0.5 + 0.5), float(q[1] / q[3] * 0.5 + 0.5))


def light_only(rgb) -> np.ndarray:
    """A picture of light (0-1, on black) as one to lay on by adding: its colours at full strength, and how much of them as the
    see-through part, so that where it is black there is nothing at all, not even a sheen."""
    rgb = np.asarray(rgb, F32)
    k = np.maximum(rgb.max(axis=-1, keepdims=True), 1e-4)
    return pt.rgba(rgb / k, k[..., 0] ** 2.2)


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


class Edge:
    """The lamps along the field's edge."""

    def __init__(self, ctx):
        self.lamp = mesh.Mesh(ctx, mesh.box(1.0, 1.0, 1.0))
        self.lit = Material("lane", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), alpha_mode="add", casts_shadow=False, fog=0.0)
        self.edge, self.across = lamps_of_the_edge()
        self.made = [self.lamp]

    def draw(self, r, look, near=((), (), ()), lane=1.0) -> None:
        """``near``: x, y and radius of whatever may come through the edge. ``lane``: how bright the lamps are, all of them or each."""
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


# ---------------------------------------------------------------------------- the belt
BELT = 260                                           # rocks in it
NEAR, DEEP = 60.0, 330.0                             # metres under the field where it begins, and where it ends
FAR_ROCK = 0.021                                     # no rock of it looks larger than this, in half pictures' heights: the smallest of the field are half as large again, and shine
THERE = 0.80                                         # how solid the nearest of it are; the further down, the more they take on the colour of what is behind them
PACE = 2.6                                           # how much faster than the worlds the nearest of it goes by on a trip


class Belt:
    """Rocks on their way round the world, between it and the field: small, and hazy with all the gas in between, so that you see how
    far down it goes. Nobody could take one for something to steer round: whatever is on the field is larger, solid, and shines."""

    def __init__(self, ctx, seed: int = 3):
        self.ctx = ctx
        self.shapes = [data if ctx is None else mesh.Mesh(ctx, data) for data in (rocks3d.boulder(i) for i in range(3))]
        rng = np.random.default_rng(seed)
        n = BELT
        self.deep = NEAR * (DEEP / NEAR) ** rng.random(n)
        self.x, self.y = rng.uniform(-1, 1, n), rng.normal(0, 1, n)
        self.size = FAR_ROCK * np.minimum(0.14 / np.maximum(rng.random(n), 0.14) ** 0.9, 1.0)
        self.turn, self.speed = rng.uniform(0, math.tau, (n, 3)), rng.normal(0, 0.10, (n, 3))
        self.drift = 0.0016 + 0.0012 * rng.random(n)
        self.which = np.arange(n) % len(self.shapes)
        self.tone = rng.uniform(0.35, 0.75, n)
        self.solid = THERE * (NEAR / self.deep) ** 0.62
        self.stuff = Material("belt", base_color=(255, 255, 255), roughness=1.0, alpha_mode="blend", casts_shadow=False, fog=0.0)
        self.made = [] if ctx is None else list(self.shapes)

    def wear(self, rocks) -> None:
        """Of the same stone as the rocks of the place."""
        crust = rocks.crust
        for k in ("base_color_tex", "normal_tex", "metal_rough_tex", "metallic"):
            setattr(self.stuff, k, getattr(crust, k))

    def where(self, aspect: float, time: float, slope: float, slide: float = 0.0) -> tuple:
        """(places, radii in metres). ``slide``: how far the worlds have gone by to the left, in half pictures' heights."""
        wide = aspect + 0.35
        near = PACE * (a.EYE + NEAR) / (a.EYE + self.deep)
        x = (self.x * wide - slide * near - self.drift * time * near + wide) % (2 * wide) - wide
        y = slope * x * 0.55 + self.y * (0.20 + 0.42 * NEAR / self.deep) - 0.05
        k = HALF * (a.EYE + self.deep)
        return a.DOWN[None] * self.deep[:, None] + RIGHT[None] * (x * k)[:, None] + a.UP[None] * (y * k)[:, None], self.size * k

    def draw(self, r, aspect: float, time: float, slope: float, slide: float = 0.0, light: float = 1.0, share: float = 1.0) -> None:
        """``share``: how many of them there are to be (the player's Particles setting)."""
        n = round(BELT * min(1.0, share))
        if light <= 0.0 or n <= 0:
            return
        p, size = self.where(aspect, time, slope, slide)
        m = fx3d.tumble(p, self.turn + self.speed * time)
        m[:, :3, :3] *= size[:, None, None]
        tint = np.ones((BELT, 4), F32)
        tint[:, :3], tint[:, 3] = self.tone[:, None], self.solid * light
        for i, shape in enumerate(self.shapes):
            some = np.nonzero(self.which[:n] == i)[0]
            if len(some):
                r.draw_instanced(shape, self.stuff, m[some].astype(F32), tint[some])

    def release(self) -> None:
        for thing in self.made:
            thing.release()


# ---------------------------------------------------------------------------- the worlds
class Sky:
    """One place's world, gas and far sun, hung where its look says."""

    def __init__(self, look):
        self.look, self.place = look, wd.place(look.world)
        w = look.world
        what = dict(self.place.planet)
        ring = what.pop("ring_look", None)
        middle, radius = measures(w)
        self.planet = cosmos.Planet(at=tuple(middle), radius=radius, axes=axis_of(w), ring=None if w.ring is None else (*w.ring, *ring), **what)
        self.middle = middle
        self.gas: cosmos.Gas | None = None

    def star(self, slid: float = 0.0, light: float = 1.0) -> cosmos.Star | None:
        """The far sun, when the sky has gone by ``slid`` half pictures' heights to the left."""
        if self.place.star is None or light <= 0.0:
            return None
        (x, y), colour, size = self.place.star
        return cosmos.Star(tuple(a.DOWN + RIGHT * (x - slid) * HALF + a.UP * y * HALF), tuple(v * light for v in colour), size)


class Heavens:
    """Every place's sky, and what paints them. Making it uses no OpenGL; ``make`` does, a little at a time."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.volume = cosmos.NoiseVolume(ctx)
        self.cosmos = cosmos.Cosmos(ctx, self.volume)
        self.blaze = Blaze(ctx, self.volume)         # (all fire is made of the same noise)
        self.skies: dict = {}
        self.made = [self.volume, self.blaze]

    def sky(self, key: str) -> Sky:
        if key not in self.skies:
            self.skies[key] = Sky(a.LOOKS[key])
        return self.skies[key]

    def ready(self, key: str) -> bool:
        sky = self.skies.get(key)
        return sky is not None and sky.gas is not None and sky.gas.ready and sky.planet.kind in self.cosmos.kinds

    def make(self, key: str, high: int, rows: int | None = None) -> bool:
        """The next piece of a place's sky for a picture ``high`` pixels high; True once all of it is there. ``rows``: of gas in one go (all of
        it, and everything else as well, unless given)."""
        sky = self.sky(key)
        while not self.ready(key):
            if sky.planet.kind not in self.cosmos.kinds:
                self.cosmos.program(sky.planet.kind)
            elif sky.gas is None:
                share, least, most = GAS
                sky.gas = cosmos.Gas(self.ctx, self.volume, sky.place.gas, height=round(clamp(high * share, least, most)))
                self.cosmos.gas_program                          # noqa: B018 - it takes a moment the first time
            else:
                sky.gas.bake(self.cosmos.gas_program, rows)
            if rows is not None:
                break
        return self.ready(key)

    def show(self, r, key: str, cam, aspect: float, time: float = 0.0, light: float = 1.0, slide: float = 0.0, gone: float = 0.0, speed: float = 0.0, gas: float = 1.0) -> Glare | None:
        """Hang it all behind what ``r`` draws, and light the edges of that with the far sun. ``light``: how far everything has come out of
        the dark (0 to 1). ``slide``: how far the world is off its place, to the right, and ``gone`` how far the stars have gone by to the
        left, in half pictures' heights; ``speed``: how fast they do, in the same measure a second. ``gas``: how much of it, and of the far
        sun, there is. Returns that sun's light in the lens."""
        sky = self.sky(key)
        w = sky.look.world
        sky.planet.at = tuple(sky.middle + RIGHT * slide * HALF * REACH)
        star = sky.star(gone, gas)
        self.cosmos.show(sky.planet, gas=sky.gas, star=star, axes=np.stack([RIGHT, a.UP, a.DOWN], axis=1), half_height=HALF, spin=w.turn + time * w.spin, time=time, light=light,
                         stars=(1.0, 1.0), slid=gone, drawn=speed / 30.0, gas_light=gas)          # (a star is drawn out as far as it goes in two frames)
        r.backdrop = self.cosmos
        if star is None or light <= 0.0:
            return None
        r.back_light = star.way, tuple(v * RIM * light for v in star.light)
        at = seen_at(cam, aspect, star.way)
        return None if at is None else Glare(at, tuple(v * light for v in star.light), shafts=0.024)          # (its haze lies over the rocks as well: no more of it than they stand out from)

    def release(self) -> None:
        for sky in self.skies.values():
            if sky.gas is not None:
                sky.gas.release()
        self.skies = {}
        self.blaze.release()
        self.cosmos.release()
        self.volume.release()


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
