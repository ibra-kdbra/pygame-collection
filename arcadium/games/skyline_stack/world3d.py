"""What lies round and under Skyline Stack's tower: the city, the clouds, the sea of cloud and the Earth, as one long climb.

Everything here follows from one number, the ``climb``: how many floors up the player's eye is. It says how far the city has
fallen away, which two of the five heights (``art3d.LOOKS``) are on either side and how far the way between them has come,
and so what stands there, in which light and behind how much haze. The tower only ever has to say how high it is, and
coming down again when a run is over is the same climb backwards.

``World`` makes its three parts one at a time, on a background thread if it is given one, and sends them to the GPU a few
milliseconds at a time.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, replace

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.ahead import Ahead
from ...engine.material import Material
from ...engine.renderer3d import Camera, Fog, PointLight
from . import art3d, city3d, rules
from . import surfaces3d as sf
from . import tower3d as t3
from .art3d import LOOKS, Look, lin, linear_to_srgb

F32 = np.float32
HOME = 9.0                                           # the climb at which a finished tower is shown whole: the city at its foot, by the last sun
STANDS = 9.0                                         # up to here the city stands still
CLOSE = 24.0                                         # what grows further from the square than this has fewer leaves
PARTS = ("city", "clouds", "earth")


def smooth(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def sink(climb: float) -> float:
    """How much further the city has fallen away than the tower has really risen, once its foot is out of the picture."""
    return 0.5 * max(0.0, climb - STANDS) ** 2


def wide(cam: Camera) -> float:
    """How many times as far off as in play the camera is: the clouds lie so much further apart, and the city so much deeper."""
    return max(1.0, math.dist(cam.position, cam.target) / art3d.DISTANCE)


def depth(climb: float, cam: Camera) -> float:
    """How far under the foot of the tower the streets are."""
    return sink(climb) * wide(cam)


def horizon(climb: float) -> float:
    """How far under the level line the edge of the Earth lies: it comes down into the picture as the tower climbs."""
    return math.radians(19.0 + 6.0 * min(1.0, max(0.0, (climb - 46) / 24)) - 2.5 * max(0.0, min(4.0, 46 - climb)))


# ---------------------------------------------------------------------------- between two heights
@dataclass(frozen=True)
class Air:
    """The light and the air at one point of the climb: ``t`` of the way from one height to the next."""

    a: Look
    b: Look
    t: float

    def share(self, key: str) -> float:
        """How much of the height called ``key`` there is in it (0-1)."""
        return (1 - self.t) * (self.a.key == key) + self.t * (self.b.key == key)

    def mix(self, name: str) -> float:
        return getattr(self.a, name) * (1 - self.t) + getattr(self.b, name) * self.t

    @property
    def post(self) -> dict:
        return {k: self.a.post[k] * (1 - self.t) + self.b.post[k] * self.t for k in self.a.post}

    @property
    def fog(self) -> tuple:
        """Its colour (linear), how dense it is and the most it hides."""
        (c0, d0, m0), (c1, d1, m1) = self.a.fog, self.b.fog
        mix = lambda x, y: x * (1 - self.t) + y * self.t  # noqa: E731
        return tuple(mix(x, y) for x, y in zip(lin(c0), lin(c1), strict=True)), mix(d0, d1), mix(m0, m1)


def air(climb: float) -> Air:
    """Where in the five heights a climb of so many floors is."""
    a, b, t = rules.between(climb)
    return Air(LOOKS[a], LOOKS[b], t)


def fog(now: Air, cam: Camera, climb: float = 0.0) -> Fog:
    """The haze, exactly as bright as the look says (the renderer lights fog by the sky). It begins beyond the tower."""
    tone, density, most = now.fog
    most += (1.0 - most) * smooth((wide(cam) - 1.0) / 2.0) * smooth((climb - 11.0) / 5.0)      # a view from far off would see the end of the city
    tone = tuple(linear_to_srgb(c / now.mix("air")) for c in tone)
    return Fog(density=density, height_falloff=0.0, color=tone, max_opacity=most, sun_scatter=0.0, start=math.dist(cam.position, cam.target) + 4.0)


def lights(now: Air) -> list:
    """The street lamps nearest to the tower."""
    bright = now.share("street")
    if bright <= 0.0:
        return []
    out = []
    for s, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
        for k in (-1, 0, 1):
            u, v = k * 4.2, s * 6.55
            x, z = (v, u) if axis == 0 else (u, v)
            out.append(PointLight((x, 0.8, z), (255, 176, 104), 1.1 * bright, 5.0, soft=0.3))
    return out


# ---------------------------------------------------------------------------- what is there
class Part:
    """Something of the world: its pictures and meshes, none of them on the GPU until they are drawn or sent."""

    def __init__(self, kit: art3d.Kit):
        self.kit, self.things = kit, []

    def _keep(self, thing):
        if thing is not None:
            self.things.append(thing)
        return thing

    def _img(self, picture, **opts):
        return self._keep(self.kit.tex(picture, **opts))

    def _obj(self, data):
        return self._keep(self.kit.mk(data))

    def release(self) -> None:
        if self.kit.ctx is not None:
            for thing in self.things:
                thing.release()
        self.things = []


class City(Part):
    """Every street and house, and what moves in them."""

    def __init__(self, kit: art3d.Kit):
        super().__init__(kit)
        img, obj = self._img, self._obj
        plan = self.plan = city3d.Plan()
        self.walls = []
        for style, data in plan.walls.items():
            colour_, light, rough_ = sf.facade(style)
            self.walls.append((obj(data), Material("wall_" + style, base_color_tex=img(colour_), metal_rough_tex=img(rough_, srgb=False), metallic=0.0, roughness=1.0,
                                                   emissive=(255, 255, 255), emissive_tex=img(light))))
        base, glows = city3d.paint_pictures()
        opts = dict(nearest=True, repeat=False)
        self.paint = Material("paint", roughness=0.7, base_color_tex=img(base, **opts), emissive=(255, 255, 255), emissive_strength=2.4, emissive_tex=img(glows, **opts))
        self.parts = obj(plan.parts)
        ground, light, rough_ = sf.street()
        self.road = Material("road", roughness=1.0, metallic=0.0, base_color_tex=img(ground), metal_rough_tex=img(rough_, srgb=False), emissive=(255, 255, 255), emissive_strength=1.3, emissive_tex=img(light))
        self.ground = obj(_ground())
        paving, bumps, rough_ = sf.plaza()
        self.paving = Material("plaza", roughness=1.0, metallic=0.0, base_color_tex=img(paving, repeat=False), normal_tex=img(bumps, srgb=False, repeat=False), metal_rough_tex=img(rough_, srgb=False, repeat=False))
        self.plaza = obj(mesh.plane(2 * city3d.SITE, 2 * city3d.SITE, uv_scale=0.5 / city3d.SITE))
        self.post = obj(city3d.lamp_post())
        self.trunk = obj(city3d.tree_trunk())
        # what grows, with fewer and larger leaves on what is too far off to tell
        self.crowns = [obj(t3.shrub(20 + i, 300, 1.1, 0.085)) for i in range(2)]
        self.far_crown, self.far_bush = obj(t3.shrub(22, 110, 1.1, 0.142)), obj(t3.shrub(5, 34, 1.0, 0.235))
        self.lamps = np.array([m3.translate(x, y, z) @ m3.rotate_y(a) for x, y, z, a in plan.lamps])
        self.trunks = city3d.turned(plan.trees)
        crowns = np.array([(x, y + 0.4 * s, z, s * 0.86, a) for x, y, z, s, a in plan.trees])
        greens = np.array(plan.greens)
        close = [np.hypot(q[:, 0], q[:, 2]) < CLOSE for q in (crowns, greens)]
        self.crown_at = [city3d.turned(crowns[close[0]][k::2]) for k in (0, 1)] + [city3d.turned(crowns[~close[0]])]
        self.greens = [city3d.turned(greens[close[1]]), city3d.turned(greens[~close[1]])]
        coat, dome = city3d.walker()
        self.coat, self.dome = obj(coat), obj(dome)
        rng = np.random.default_rng(6)
        self.folk = city3d.Walkers(plan.folk)
        self.folk_tints = F32([(*lin(city3d.UMBRELLAS[k]), 1.0) for k in rng.integers(len(city3d.UMBRELLAS), size=len(plan.folk))])
        self.cloth = Material("umbrella", base_color=(255, 255, 255), roughness=0.4, double_sided=True)
        self.traffic = city3d.Traffic()
        body, dark, lamps = city3d.car()
        self.car = (obj(body), obj(dark), obj(lamps))
        self.lacquer = Material("lacquer", base_color=(255, 255, 255), roughness=0.22, metallic=0.2)
        self.car_tints = F32([(*lin(city3d.CARS[k][0]), 1.0) for k in self.traffic.kind])
        self.beam = Material("beam", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 226, 180), emissive_strength=0.6, emissive_tex=img(sf.beam(), repeat=False), alpha_mode="add")
        self.beam_card = obj(_beam_card())

    def draw(self, r, now: Air, climb: float, cam: Camera, t: float, aspect: float, whole: bool = False) -> None:
        """``whole``: the view of the whole tower, from too far off to tell one leaf from another."""
        there = 1.0 - now.share("high")                                  # its lights go out as the sea of cloud closes over it
        if there <= 0.0:
            return
        down = depth(climb, cam)
        m, tint = m3.translate(0.0, -down, 0.0), (there, there, there, 1.0)
        for data, mat in self.walls:
            mat.emissive_strength = now.mix("city")
            r.draw(data, mat, m, tint)
        r.draw(self.parts, self.paint, m, tint)
        wet = 1.0 if whole else 1.0 - smooth((climb - 10.0) / 4.0)       # the ground mirrors what is near it
        self.road.planar_reflection, self.paving.planar_reflection = 0.8 * wet, 0.9 * wet
        if wet > 0.0:
            r.reflection_plane = -down
        r.draw(self.ground, self.road, m, tint)
        r.draw(self.plaza, self.paving, m3.translate(0, 0.004 - down, 0), tint)
        if there < 0.6:
            return
        seen = _seer(cam, aspect, down)
        put = lambda data, mat, mats, tints=None: _put(r, data, mat, mats, tints, seen, down)  # noqa: E731
        cars = self.traffic.matrices(t)
        put(self.car[0], self.lacquer, cars, self.car_tints)
        for data, mat in ((self.car[1], self.paint), (self.car[2], self.paint), (self.beam_card, self.beam), (self.trunk, self.paint)):
            put(data, mat, self.trunks if data is self.trunk else cars)
        fine = climb < 12 and not whole
        for data, mats in ((self.crowns[0] if fine else self.far_crown, self.crown_at[0]), (self.crowns[1] if fine else self.far_crown, self.crown_at[1]), (self.far_crown, self.crown_at[2]),
                           (self.kit.shrubs[0] if fine else self.far_bush, self.greens[0]), (self.far_bush, self.greens[1])):
            put(data, self.kit.leaf, mats)
        put(self.post, self.paint, self.lamps)
        if down < 30:
            folk = self.folk.matrices(t)
            put(self.coat, self.paint, folk)
            put(self.dome, self.cloth, folk, self.folk_tints)


def _seer(cam: Camera, aspect: float, down: float, spare: float = 4.0):
    """Which of some places are in the picture, or so near it (``spare`` units) that their shadow may be."""
    vp = np.asarray(cam.projection(aspect), float) @ np.asarray(cam.view(), float)
    side = np.array((cam.projection(aspect)[0, 0], cam.projection(aspect)[1, 1])) * spare

    def seen(mats) -> np.ndarray:
        at = mats[:, :3, 3] @ vp[:, :3].T + vp[:, 3] - down * vp[:, 1]
        return (np.abs(at[:, 0]) < at[:, 3] + side[0]) & (np.abs(at[:, 1]) < at[:, 3] + side[1])

    return seen


def _put(r, data, mat, mats, tints, seen, down: float) -> None:
    """Draw those of ``mats`` that can be seen, ``down`` units lower."""
    k = seen(mats)
    if k.any():
        mats = mats[k]
        mats[:, 1, 3] -= down
        r.draw_instanced(data, mat, mats, None if tints is None else tints[k])


# ---------------------------------------------------------------------------- the clouds
SHADES = np.linspace(0.3, 1.0, 6)                    # how light a cloud can be: the picture has each kind in all of these
BANKS = {"clouds": (24.0, 0.2, 1.75), "high": (36.0, 0.35, 1.15)}     # the climb at which they lie as drawn, their haze, how bright they are
FALL = 1.2                                           # how far the clouds sink with every floor
SOFT = 9.0                                           # and how far off a wall they begin to thin out
SLICES = (30.0, 90.0, 170.0)                         # they are drawn in layers, by how far beyond the tower they are
BOLT = 1.15                                          # how much brighter lightning makes one of them


class Clouds(Part):
    """Towers of cloud round the tower, and further up a whole sea of them.

    Every cloud is a picture on a card. The cards of one layer are a single mesh, sorted from the back to the front, so a sky
    full of them is a handful of draws."""

    def __init__(self, kit: art3d.Kit):
        super().__init__(kit)
        self.shapes = [sf.cloud(10 + i, light=(-0.86, -0.42, 0.3)) for i in range(4)]
        self.banks = {}
        for key, (_climb, haze, bright) in BANKS.items():
            pic = self._img(self._atlas(LOOKS[key]), repeat=False, bleed=True)
            mat = Material("cloud", base_color=(0, 0, 0), alpha=0.97, roughness=1.0, alpha_mode="blend", casts_shadow=False, fog=haze, emissive=(255, 255, 255), emissive_strength=bright, base_color_tex=pic, emissive_tex=pic, soft=SOFT)
            self.banks[key] = mat, [(low, i, self._obj(_cards(rows))) for i, (low, rows) in enumerate(_layers(key))]

    def _atlas(self, look: Look) -> np.ndarray:
        """The four clouds side by side, in every shade from dark (above) to light."""
        rows = []
        for shade in SHADES:
            row = []
            for shape in self.shapes:
                pic = sf.cloud_picture(*shape, *look.clouds)
                rgb = pic[..., :3].astype(F32) / 255
                back = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4) * F32(shade)
                pic[..., :3] = (np.where(back <= 0.0031308, back * 12.92, 1.055 * back ** (1 / 2.4) - 0.055) * 255 + 0.5).astype(np.uint8)
                row.append(pic)
            rows.append(np.concatenate(row, axis=1))
        return np.concatenate(rows)

    def draw(self, r, now: Air, climb: float, cam: Camera, t: float, bolt: tuple | None = None) -> None:
        """``bolt``: lightning, as the layer it is in and how bright it is."""
        for key, (mat, layers) in self.banks.items():
            much = now.share(key)
            if much <= 0.0:
                continue
            up = -(climb - BANKS[key][0]) * FALL
            mat.soft = SOFT * wide(cam) ** 2
            for low, i, data in layers:
                # those between the player and the foot of the picture may sink out of it, but never rise into it
                m = _frame(cam, min(0.0, up) if low else up, math.sin(t * 0.05 + i * 1.3) * (0.8 + i * 0.7))
                lit = BOLT * bolt[1] if bolt is not None and bolt[0] == i and not low else 0.0
                r.draw(data, mat, m, (1.0 + 0.8 * lit, 1.0 + 0.86 * lit, 1.0 + 1.1 * lit, much))


def _frame(cam: Camera, up: float = 0.0, across: float = 0.0) -> np.ndarray:
    """Where the clouds hang: round what the camera looks at, further apart the further off it is. They half follow its sway."""
    to, eye = np.asarray(cam.target, float), np.asarray(cam.position, float)
    d = to - eye
    yaw = math.atan2(d[0], -d[2])
    yaw = art3d.YAW + (yaw - art3d.YAW) * 0.5
    k = float(np.linalg.norm(d)) / art3d.DISTANCE
    m = m3.translate(*to) @ m3.rotate_y(-yaw) @ m3.scale(k, k, k) @ m3.translate(across, up, 0.0)
    return np.asarray(m, F32)


def _billows(key: str) -> list:
    """Where the clouds lie round the view of one height: (across, up, beyond the tower, size, picture, how light)."""
    rng = np.random.default_rng(12 if key == "clouds" else 13)
    out = []
    if key == "clouds":                                               # towers of cloud all round, with the city in the gaps
        for k in range(64):
            far = 10 + 190 * rng.random() ** 1.3
            wide = (19 + far) * 0.6
            y = -(19 + far) * rng.uniform(0.3, 0.95) * 0.62 - 6
            x, size, _d, lit = rng.uniform(-1, 1) * wide, rng.uniform(12, 26) * (0.8 + far / 80), rng.uniform(-1, 1), rng.uniform(0.7, 1.0)
            out.append((x, y, far, size, k % 4, lit))
        for k in range(34):                                           # closing over it in the distance
            far = rng.uniform(150, 260)
            out.append((rng.uniform(-1, 1) * far * 0.62, 10 - (16 + far) * rng.uniform(0.29, 0.62), far, rng.uniform(80, 130), k % 4, rng.uniform(0.62, 0.9)))
        for k in range(8):                                            # and some between the player and the foot of the picture
            x, y, far, size, _d = rng.uniform(-9, 9), -rng.uniform(8.5, 12), rng.uniform(-7, 4), rng.uniform(7, 12), rng.uniform(-1, 1)
            out.append((x, y, far, size, k % 4, 0.92))
        for k in range(60):                                           # and on to either side, for the widest windows
            far = 10 + 190 * rng.random() ** 1.1
            x = rng.choice((-1, 1)) * rng.uniform(0.62, 1.16) * (19 + far)
            out.append((x, -(19 + far) * rng.uniform(0.2, 0.95) * 0.62 - 6, far, rng.uniform(14, 28) * (0.8 + far / 80), k % 4, rng.uniform(0.7, 1.0)))
        for k in range(30):
            far = rng.uniform(150, 260)
            x = rng.choice((-1, 1)) * rng.uniform(0.62, 1.16) * far
            out.append((x, 10 - (16 + far) * rng.uniform(0.27, 0.62), far, rng.uniform(80, 130), k % 4, rng.uniform(0.62, 0.9)))
    else:                                                             # a sea of them: a dark swell, and the crests the moon catches
        for k in range(70):
            far = rng.uniform(0, 250)
            x, y, size, _d = rng.uniform(-1, 1) * (40 + far) * 0.62, -62 + rng.normal(0, 2), rng.uniform(56, 96), rng.uniform(-1, 1)
            out.append((x, y, far, size, k % 4, rng.uniform(0.3, 0.5)))
        for k in range(90):
            far = rng.uniform(6, 230)
            crest = rng.random() < 0.3
            x, y, size, _d = rng.uniform(-1, 1) * (34 + far) * 0.62, -52 + rng.normal(0, 2) + 5 * crest, rng.uniform(22, 40) * (1.25 if crest else 1.0), rng.uniform(-1, 1)
            out.append((x, y, far, size, k % 4, rng.uniform(0.62, 0.8) + 0.25 * crest))
        for k in range(130):                                          # and on to either side, for the widest windows
            swell, far, crest = k < 56, rng.uniform(0, 240), rng.random() < 0.3
            x, y = rng.choice((-1, 1)) * rng.uniform(0.64, 1.2) * (37 + far), (-62 if swell else -52 + 5 * crest) + rng.normal(0, 2)
            size = rng.uniform(56, 96) if swell else rng.uniform(22, 40) * (1.25 if crest else 1.0)
            out.append((x, y, far, size, k % 4, rng.uniform(0.3, 0.5) if swell else rng.uniform(0.62, 0.8) + 0.25 * crest))
    return out


def _layers(key: str) -> list:
    """The clouds of one height by layer, the furthest first: (whether they are the ones at the player's feet, the clouds)."""
    rows = _billows(key)
    feet = [q for q in rows if key == "clouds" and q[2] < 5]
    rest = [q for q in rows if q not in feet]
    edges = (*SLICES, math.inf)
    out = [(False, [q for q in rest if lo <= q[2] < hi]) for lo, hi in zip((-math.inf, *SLICES), edges, strict=True)]
    return [layer for layer in [*out[::-1], (True, feet)] if layer[1]]


def _cards(rows) -> mesh.MeshData:
    """A card for each cloud, all facing the player, from the furthest to the nearest."""
    s, c = math.sin(art3d.PITCH), math.cos(art3d.PITCH)
    rows = sorted(rows, key=lambda q: -(q[2] * c + q[1] * s))
    up = np.array((0.0, c, s))
    pos, uv = [], []
    for x, y, far, size, pic, lit in rows:
        at, w, h = np.array((x, y, -far)), size / 2, size * 0.65 / 2
        pos.append([at + (sx * w, 0, 0) + up * sy * h for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
        row = int(np.argmin(np.abs(SHADES - lit)))
        u, v = pic / 4, row / len(SHADES)
        uv.append([(u, v + 1 / len(SHADES)), (u + 0.25, v + 1 / len(SHADES)), (u + 0.25, v), (u, v)])
    n = len(rows)
    idx = np.arange(0, 4 * n, 4)[:, None] + np.array([0, 1, 2, 0, 2, 3])
    return mesh.MeshData(F32(pos).reshape(-1, 3), np.tile(F32([(0, -s, c)]), (4 * n, 1)), F32(uv).reshape(-1, 2), np.uint32(idx).reshape(-1))


# ---------------------------------------------------------------------------- the Earth
RADIUS = 1000.0
AWAY = 3.0                                           # and how much larger than that it is drawn, all of it so much further off
SEEN = (math.radians(2.5), math.radians(29.0), math.radians(17.0))    # the patch of it that is painted: from, to, and to either side
LEVELS = 2.4 * 0.72 ** np.arange(10)                 # how bright a light can be: the picture has each colour in all of these


class Earth(Part):
    """The Earth at night under the tower, with its towns and its air, and the stars over its edge."""

    def __init__(self, kit: art3d.Kit):
        super().__init__(kit)
        img, obj = self._img, self._obj
        picture, crowd = sf.earth()
        self.globe, self.edge = obj(_cap()), obj(_edge())
        self.soil = Material("earth", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=1.0, emissive_tex=img(picture, repeat=False), fog=0.0, casts_shadow=False)
        self.dawning = replace(self.soil, alpha_mode="blend")            # while it is only half there
        self.air = Material("air", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=2.2, emissive_tex=img(sf.limb(), repeat=False), fog=0.0, alpha_mode="add", double_sided=True)
        self.towns, self.stars = obj(_dots(*_towns(crowd), RADIUS)), obj(_dots(*_stars(), 0.0))
        self.spark = Material("spark", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=1.6 * LEVELS[0], emissive_tex=img(_sparks(), repeat=False), fog=0.0, alpha_mode="add", double_sided=True, casts_shadow=False)

    def draw(self, r, now: Air, climb: float, cam: Camera) -> None:
        much = now.share("space")
        if much <= 0.0:
            return
        eye, tint = np.asarray(cam.position, float), (much, much, much, 1.0)
        dip = horizon(climb)
        # it is as large and as far away as it takes to lie behind every cloud: that looks the same from where the player is
        middle = lambda k: m3.translate(*eye) @ m3.scale(k, k, k) @ m3.translate(0, -RADIUS / math.cos(dip), 0)  # noqa: E731
        if much < 1.0:
            r.draw(self.globe, self.dawning, middle(AWAY), (1.0, 1.0, 1.0, much))
        else:
            r.draw(self.globe, self.soil, middle(AWAY))
        r.draw(self.towns, self.spark, middle(AWAY * 0.98), tint)
        r.draw(self.edge, self.air, m3.translate(*eye) @ m3.rotate_y(math.pi / 4) @ _dipped(dip), tint)
        r.draw(self.stars, self.spark, m3.translate(*eye) @ m3.scale(AWAY, AWAY, AWAY), tint)


def _on_globe(along, across) -> np.ndarray:
    """A point of the globe, by how far round it lies from the point under the player: ahead, and to the right."""
    a, b = np.asarray(along), np.asarray(across)
    up, ahead, side = np.cos(a) * np.cos(b), np.sin(a) * np.cos(b), np.sin(b)
    q = math.sqrt(0.5)
    return np.stack([-ahead * q + side * q, up, -ahead * q - side * q], axis=-1) * RADIUS


def _cap() -> mesh.MeshData:
    n = 72
    v, u = np.mgrid[0:n + 1, 0:n + 1] / n
    lo, hi, half = SEEN
    p = _on_globe(lo + (hi - lo) * v, (u * 2 - 1) * half).reshape(-1, 3)
    k = np.arange(n)[:, None] * (n + 1) + np.arange(n)
    idx = np.stack([k, k + 1, k + n + 2, k, k + n + 2, k + n + 1], axis=-1).reshape(-1)
    uv = np.stack([u, 1 - v], axis=-1).reshape(-1, 2)
    return mesh.MeshData(F32(p), F32(p / RADIUS), F32(uv), np.uint32(idx))


def _edge() -> mesh.MeshData:
    """A band of sky just over the edge of the Earth, a unit away: 4 degrees tall and 100 wide, ahead along -z. ``_dipped``
    lays it on the horizon."""
    n = 40
    pos, uv, idx = [], [], []
    for i in range(n + 1):
        a = math.radians(-50 + 100 * i / n)
        for j in (0, 1):
            pos.append((math.sin(a), float(j), -math.cos(a)))
            uv.append((i / n, 1 - j))
        if i < n:
            k = i * 2
            idx += [k, k + 2, k + 3, k, k + 3, k + 1]
    return mesh.MeshData(F32(pos), F32([(0, 0, 1)] * len(pos)), F32(uv), np.uint32(idx))


def _dipped(dip: float, far: float = 2400.0) -> np.ndarray:
    lo, hi = math.tan(-dip), math.tan(-dip + math.radians(4.0))
    m = np.eye(4, dtype=F32) * far
    m[1, 1], m[1, 3], m[3, 3] = (hi - lo) * far, lo * far, 1.0
    return m


WARM = [(255, 176, 92), (255, 206, 140), (255, 236, 206)]              # the lamps of towns ...
STARS = [(255, 255, 255), (219, 234, 255), (255, 239, 219)]            # ... and stars


def _sparks(size: int = 32) -> np.ndarray:
    """A small round light in every colour (across) and brightness (down) that a town or a star can have."""
    dot = srgb_lin(sf.glow(size)[..., :3])
    rows = [np.concatenate([dot * F32(lin(c)) * F32(k / LEVELS[0]) for c in (*WARM, *STARS)], axis=1) for k in LEVELS]
    return sf.rgba(lin_srgb(np.concatenate(rows)))


def srgb_lin(pic) -> np.ndarray:
    c = pic.astype(F32) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_srgb(c) -> np.ndarray:
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.maximum(c, 0) ** (1 / 2.4) - 0.055)


def _dots(at, size, kind, bright, high: float) -> mesh.MeshData:
    """Lights as little cards that face the player, who is ``high`` above the middle of what they are placed round (as good as
    exactly: a few degrees off cannot be told). ``size``: how wide each looks, in radians."""
    eye = np.array((0.0, high * 1.08, 0.0))
    away = at - eye
    far = np.linalg.norm(away, axis=1)
    away /= far[:, None]
    right = np.cross(away, (0, 1, 0))
    right /= np.linalg.norm(right, axis=1, keepdims=True)
    up = np.cross(right, away)
    k = (size * far / 2)[:, None]
    pos = np.stack([at + right * k * sx + up * k * sy for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))], axis=1)
    cols, rows = len(WARM) + len(STARS), len(LEVELS)
    row = np.argmin(np.abs(np.log(np.maximum(bright, 1e-4))[:, None] - np.log(LEVELS)[None]), axis=1)
    uv = np.stack([np.stack([(kind + du) / cols, (row + dv) / rows], axis=1) for du, dv in ((0, 1), (1, 1), (1, 0), (0, 0))], axis=1)
    n = len(at)
    idx = np.arange(0, 4 * n, 4)[:, None] + np.array([0, 1, 2, 0, 2, 3])
    return mesh.MeshData(F32(pos).reshape(-1, 3), np.repeat(F32(-away), 4, axis=0), F32(uv).reshape(-1, 2), np.uint32(idx).reshape(-1))


def _towns(crowd, seed: int = 8, count: int = 5200) -> tuple:
    """The lights of the towns and of the roads between them: (where on the globe, how big, which colour, how bright)."""
    rng = np.random.default_rng(seed)
    n = crowd.shape[0]
    lo, hi, half = SEEN
    small = crowd[::4, ::4]
    p = small.ravel() ** 1.6
    pick = rng.choice(p.size, count, p=p / p.sum())
    v, u = np.divmod(pick, small.shape[1])
    v, u = (v * 4 + rng.uniform(0, 4, count)) / n, (u * 4 + rng.uniform(0, 4, count)) / n
    towns = np.stack([u, v], axis=1)[:140]
    roads = []
    for a in towns:                                                    # each town's two nearest neighbours
        d = np.hypot(*(towns - a).T)
        for b in towns[np.argsort(d)[1:3]]:
            m = max(3, int(np.hypot(*(b - a)) * 520))
            s = np.linspace(0, 1, m)[:, None]
            bend = rng.normal(0, 0.12)
            line = a + (b - a) * s + np.array([-(b - a)[1], (b - a)[0]]) * bend * np.sin(s * math.pi)
            roads.append(line + rng.normal(0, 0.0004, (m, 2)))
    roads = np.concatenate(roads)
    pts = np.concatenate([np.stack([u, v], axis=1), roads])
    lit = crowd[np.clip((pts[:, 1] * n).astype(int), 0, n - 1), np.clip((pts[:, 0] * n).astype(int), 0, n - 1)]
    keep = lit > 0.02
    pts, lit = pts[keep], lit[keep]
    at = _on_globe(lo + (hi - lo) * (1 - pts[:, 1]), (pts[:, 0] * 2 - 1) * half) * 1.0004
    kind = rng.choice(3, len(pts), p=(0.6, 0.3, 0.1))
    bright = (0.3 + 2.0 * lit * rng.random(len(pts)) ** 2) * np.clip(pts[:, 1] * 2.6, 0.12, 1.0)               # thick air dims the far ones
    return at, rng.uniform(0.0013, 0.0034, len(pts)), kind, bright


def _stars() -> tuple:
    """The stars over the edge of the Earth, as directions from the player."""
    rng = np.random.default_rng(31)
    n = 7000
    a, y = rng.uniform(0, math.tau, n), rng.uniform(-0.45, 0.2, n)
    c = np.sqrt(1 - y * y)
    kind = len(WARM) + rng.choice(3, n, p=(0.5, 0.35, 0.15))
    size = rng.uniform(0.0011, 0.0026, n)
    return np.stack([c * np.cos(a), y, c * np.sin(a)], axis=1) * 800, size, kind, 0.12 + 1.4 * rng.random(n) ** 5


# ---------------------------------------------------------------------------- the little meshes
def _ground() -> mesh.MeshData:
    """The ground of every block but the one the tower stands on, and round it all the plain that the haze takes."""
    n, half, end = city3d.FAR + 9, sf.PITCH / 2, 4000.0
    rim = n * sf.PITCH + half
    pos, idx = [], []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            x, z, k = i * sf.PITCH, j * sf.PITCH, len(pos)
            pos += [(x - half, 0, z - half), (x + half, 0, z - half), (x + half, 0, z + half), (x - half, 0, z + half)]
            idx += [k, k + 2, k + 1, k, k + 3, k + 2]
    uv = np.tile(F32([(0, 0), (1, 0), (1, 1), (0, 1)]), (len(pos) // 4, 1))
    for x0, z0, x1, z1 in ((-end, -end, end, -rim), (-end, rim, end, end), (-end, -rim, -rim, rim), (rim, -rim, end, rim)):
        k = len(pos)
        pos += [(x0, 0, z0), (x1, 0, z0), (x1, 0, z1), (x0, 0, z1)]
        idx += [k, k + 2, k + 1, k, k + 3, k + 2]
    uv = np.concatenate([uv, np.full((16, 2), 0.5, F32)])
    return mesh.MeshData(F32(pos), np.tile(F32([[0, 1, 0]]), (len(pos), 1)), uv, np.uint32(idx))


def _beam_card() -> mesh.MeshData:
    """The pool of light in front of a car."""
    return mesh.MeshData(F32([(0.3, 0.012, 0.32), (1.5, 0.012, 0.5), (1.5, 0.012, -0.5), (0.3, 0.012, -0.32)]), F32([(0, 1, 0)] * 4), F32([(0, 1), (0, 0), (1, 0), (1, 1)]), np.uint32([0, 1, 2, 0, 2, 3]))


# ---------------------------------------------------------------------------- all of it
class World:
    """The city, the clouds and the Earth, each made when it is asked for."""

    MAKERS = {"city": City, "clouds": Clouds, "earth": Earth}

    def __init__(self, kit, ahead: Ahead | None = None):
        """``kit``: the tower's ``art3d.Kit``, or how to get it (it may still be in the making itself)."""
        self._kit, self.ahead = kit if callable(kit) else lambda: kit, ahead or Ahead(threaded=False)
        self._sent: set = set()

    def _make(self, name: str) -> Part:
        return self.MAKERS[name](self._kit())

    def ask(self, *names: str) -> None:
        """Have some of it made soon, in this order."""
        for name in names:
            self.ahead.ask(("world", name), lambda name=name: self._make(name))

    def part(self, name: str) -> Part:
        """One part, now: made here if it isn't there yet."""
        return self.ahead.get(("world", name), lambda: self._make(name))

    def sent(self, name: str) -> bool:
        """Whether a part can be drawn without a wait."""
        return name in self._sent or not self.ahead.threaded

    def warm(self, name: str, seconds: float = 0.003) -> bool:
        """Send a part to the GPU, about ``seconds``' worth at a time; True once all of it is there."""
        if name in self._sent:
            return True
        if not self.ahead.ready(("world", name)):
            return False
        if not send(self.part(name).things, seconds if self.ahead.threaded else math.inf):
            return False
        self._sent.add(name)
        return True

    def draw(self, r, climb: float, cam: Camera, t: float, aspect: float = 16 / 9, whole: bool = False, bolt: tuple | None = None) -> None:
        """The world from ``climb`` floors up. What isn't there yet is left out: it never makes the game wait."""
        r.reflection_plane = None
        now = air(climb)
        if now.a.key in ("street", "rooftops", "clouds") and self.sent("city"):
            self.part("city").draw(r, now, climb, cam, t, aspect, whole)
        if now.share("clouds") + now.share("high") > 0 and self.sent("clouds"):
            self.part("clouds").draw(r, now, climb, cam, t, bolt)
        if now.share("space") > 0 and self.sent("earth"):
            self.part("earth").draw(r, now, climb, cam)

    def release(self) -> None:
        """Forget all of it (``ahead`` belongs to whoever made it)."""
        for name in PARTS:
            part = self.ahead.drop(("world", name))
            if part is not None:
                part.release()
        self._sent.clear()


def send(things, seconds: float) -> bool:
    """Send some pictures and meshes to the GPU, for about so long; True once all of them are there."""
    end = time.perf_counter() + seconds
    for thing in things:
        if not getattr(thing, "uploaded", True):
            thing.upload()
            if time.perf_counter() > end:
                return False
    return True
