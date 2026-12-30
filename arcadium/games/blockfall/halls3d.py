"""The six halls of the House of Hours: the wall with the window, the walls to either side, the floor, and what stands in them.

Metres, with the field's middle at x = 0, the floor at y = 0 and the window at z = 0; the hall runs towards the camera. Everything
here is built once and keeps still. Whatever is alive in a hall, its flames above all, is lit and drawn by ``Hall.draw``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ...engine import gems, mesh
from ...engine import math3d as m3
from ...engine.material import Material
from ...engine.renderer3d import PointLight
from . import art3d, surfaces3d, window3d
from .art3d import FACE, LONG, WALL
from .surfaces3d import boxed
from .window3d import Opening, loop, pierced, reveal

F32 = np.float32
HIGH = 9.6                                           # the ceiling: never in the picture
BAY = 2.6                                            # from one niche in the side walls to the next
FIRST = 1.35                                         # and where the first of them is


# ---------------------------------------------------------------------------- shapes
def at(x: float, y: float, z: float, turn: float = 0.0, size: float = 1.0) -> np.ndarray:
    return m3.translate(x, y, z) @ m3.rotate_y(math.radians(turn)) @ m3.scale(size)


def block(w: float, h: float, d: float, x: float = 0.0, y: float = 0.0, z: float = 0.0, r: float = 0.012, steps: int = 2) -> mesh.MeshData:
    """A block standing on ``y``."""
    return mesh.rounded_box(w, h, d, r, steps).transformed(m3.translate(x, y + h / 2, z))


def lathe(*line, sides: int = 28, caps: bool = True) -> mesh.MeshData:
    """Something turned: (height, radius) from its foot up."""
    return mesh.tube([(y, r, r) for y, r in line], sides, caps)


def rod(points, r: float = 0.012, sides: int = 8) -> mesh.MeshData:
    return mesh.sweep(np.asarray(points, np.float64), r, sides)


def arc(cx: float, cy: float, r: float, a0: float, a1: float, n: int = 20, z: float = 0.0) -> np.ndarray:
    a = np.radians(np.linspace(a0, a1, n))
    return np.stack([cx + np.cos(a) * r, cy + np.sin(a) * r, np.full(n, z)], axis=1)


def hoop(r: float, thick: float, seg: int = 56, sides: int = 10) -> mesh.MeshData:
    """A ring round the y axis."""
    return mesh.torus(r, thick, seg, sides)


def shaft(h: float, r: float, sides: int = 26, foot: float = 1.5, flutes: int = 0) -> mesh.MeshData:
    """A column with a moulded foot and head."""
    line = [(0.0, r * foot), (0.05, r * foot), (0.09, r * foot * 0.94), (0.12, r * 1.22), (0.17, r * 1.26), (0.21, r * 1.02),
            (h - 0.34, r * 0.94), (h - 0.30, r * 1.10), (h - 0.27, r * 0.96), (h - 0.18, r * 1.10), (h - 0.08, r * 1.42), (h - 0.07, r * 1.5), (h, r * 1.5)]
    if flutes:
        cut = 1.0 - 0.07 * np.abs(np.sin(np.linspace(0, math.tau, flutes * 6, endpoint=False) * flutes / 2)) ** 0.6
        return mesh.loft([mesh.ring(b, b, y, flutes * 6, 0.0, cut if 0.2 < y < h - 0.33 else None) for y, b in line])
    return lathe(*line, sides=sides)


def flame(h: float = 0.10, r: float = 0.022) -> mesh.MeshData:
    return lathe((0.0, r * 0.25), (h * 0.12, r * 0.8), (h * 0.28, r), (h * 0.52, r * 0.72), (h * 0.78, r * 0.32), (h, 0.001), sides=10)


def candle(h: float, r: float = 0.022) -> mesh.MeshData:
    return lathe((0.0, r), (h * 0.9, r), (h, r * 0.86), (h * 0.985, r * 0.4), sides=12)


def crystal(seed: int, r: float = 0.15, lean: float = 0.0) -> gems.Cut:
    """A tall six-sided stone with a point, as it grew, a metre high. Its foot is at the origin, sunk a little into what it stands on."""
    rng = np.random.default_rng(seed)
    h, planes = 1.0, [(0.0, -1.0, 0.0, 0.10)]
    off = rng.uniform(0, 1.0)
    for i in range(6):
        a = (i + off) * math.tau / 6
        d = r * rng.uniform(0.82, 1.12)
        planes.append((math.cos(a), -0.05, math.sin(a), d))
        up = rng.uniform(0.55, 0.8)
        planes.append((math.cos(a) * up, 1.0, math.sin(a) * up, h * rng.uniform(0.92, 1.0)))
    return gems.Cut([_level(x, y - lean * x, z, d) for x, y, z, d in planes], "crystal")          # (leaning over: a plane follows its normal)


def _level(x: float, y: float, z: float, d: float) -> tuple:
    """A plane whose normal has any length, as ``gems.Cut`` wants it: how far out it lies is measured along a normal of 1."""
    size = math.sqrt(x * x + y * y + z * z)
    return x / size, y / size, z / size, d / size


# ---------------------------------------------------------------------------- the hall
@dataclass
class Lamp:
    at: tuple
    size: float = 1.0                                # of its flame
    power: float = 1.0
    colour: tuple | None = None
    far: bool = False                                # one of those that only wide screens see


class Kit:
    """The materials of one hall, painted when they are first asked for."""

    def __init__(self, ctx, hall: str):
        self.ctx, self.hall, self.look = ctx, hall, art3d.LOOKS[hall]
        self.pictures, self.made = [], {}
        self.crystals: list = []                     # (a cut stone, where it stands): never merged with anything

    def _tex(self, picture, **kw):
        from ...engine.textures import Later
        self.pictures.append(Later(self.ctx, picture, **{"repeat": True, "bleed": False, **kw}))
        return self.pictures[-1]

    def skin(self, part: str, **kw) -> Material:
        """One of the hall's own surfaces: wall, low, trim or floor."""
        key = (part, tuple(sorted(kw.items())))
        if key not in self.made:
            name = f"{self.hall}.{part}"
            plain = (part,)
            if plain not in self.made:
                s = surfaces3d.skin(name)
                self.made[plain] = dict(base_color_tex=self._tex(s.colour), metal_rough_tex=self._tex(s.surface, srgb=False),
                                        normal_tex=self._tex(s.normal, srgb=False))
            self.made[key] = Material(name, metallic=1.0, roughness=1.0, **{**self.made[plain], **kw})
        return self.made[key]

    def plain(self, name: str, colour, rough: float = 0.5, metal: float = 0.0, **kw) -> Material:
        key = (name,)
        if key not in self.made:
            self.made[key] = Material(name, base_color=colour, roughness=rough, metallic=metal, **kw)
        return self.made[key]

    @property
    def metal(self) -> Material:
        return self.plain("fittings", self.look.metal, 0.30, 1.0)

    @property
    def dark(self) -> Material:
        return self.plain("dark iron", (36, 34, 38), 0.48, 0.9)

    def release(self) -> None:
        for t in self.pictures:
            if t.uploaded:
                t.release()


def together(parts) -> list:
    """Things that never move, as few pieces as will do: every material becomes one."""
    by: dict = {}
    for data, material in parts:
        by.setdefault(id(material), (material, []))[1].append(data)
    return [(mesh.merge(shapes), material) for material, shapes in by.values()]


def _turned(data: mesh.MeshData, side: int) -> mesh.MeshData:
    """From the plane of the end wall onto a side wall: ``side`` -1 the left, 1 the right. What was to the right goes on into the
    hall on the right wall, and what was to the left on the left one."""
    m = np.eye(4, dtype=F32)
    if side < 0:
        m[:3, :3] = [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]
    else:
        m[:3, :3] = [[0, 0, -1], [0, 1, 0], [1, 0, 0]]
    m[0, 3] = side * WALL
    return data.transformed(m)


def shell(kit: Kit, dado: float = 0.0) -> list:
    """Walls, floor, and the window's stone. ``dado``: how high the lower walls have a surface of their own."""
    look = kit.look
    wall, trim, floor = kit.skin("wall"), kit.skin("trim"), kit.skin("floor", planar_reflection=0.55)
    o = window3d.openings(look)
    order = ("left", "held", "field", "next", "right")
    holes = [loop(o[k], 0.105) for k in order]
    out = []
    if dado:
        low = kit.skin("low")
        out += [(boxed(pierced(holes, -WALL, WALL, 0.0, dado, FACE)), low), (boxed(pierced(holes, -WALL, WALL, dado, HIGH, FACE)), wall)]
    else:
        out.append((boxed(pierced(holes, -WALL, WALL, 0.0, HIGH, FACE)), wall))
    out += [(boxed(reveal(o[k], window3d.MOULD)), trim) for k in order]
    # the wall as the sun sees it, from outside
    outside = pierced([loop(o[k], 0.0, True) for k in order], -WALL - 1, WALL + 1, 0.0, HIGH, -0.20)
    out.append((outside, Material("the wall's shadow", shadow_only=True, double_sided=True)))
    out.append((mesh.box(2 * WALL + 2, 0.1, LONG + 1).transformed(m3.translate(0, HIGH, LONG / 2)), Material("the roof's shadow", shadow_only=True)))
    # the side walls: blind arches, one after the other
    n = int((LONG - FIRST - 1.0) // BAY) + 1         # (as many as there is wall for)
    for side in (-1, 1):
        niches = [Opening(side * (FIRST + i * BAY), 0.80, 0.42, 3.4, 1.10, look.head, o["left"].foils) for i in range(n)]
        lines = [loop(q, 0.10) for q in (niches if side > 0 else niches[::-1])]
        x0, x1 = (0.0, LONG) if side > 0 else (-LONG, 0.0)
        flat = []
        if dado:
            flat.append((_turned(pierced(lines, x0, x1, 0.0, dado, 0.0), side), kit.skin("low")))
        flat.append((_turned(pierced(lines, x0, x1, dado, HIGH, 0.0), side), wall))
        for q in niches[:4]:
            flat.append((_turned(reveal(q, ((0.10, -0.01), (0.10, 0.03), (0.08, 0.045), (0.03, 0.03), (0.0, 0.0), (0.0, -0.32))), side), trim))
        flat.append((_turned(window3d._flat([((x0, 0), (x1, 0), (x1, HIGH), (x0, HIGH))], -0.32), side), wall))
        flat.append((_turned(mesh.box(LONG, HIGH, 0.1).transformed(m3.translate(side * LONG / 2, HIGH / 2, -0.4)), side), Material("a wall's shadow", shadow_only=True)))
        out += [(boxed(d) if not m.shadow_only else d, m) for d, m in flat]
    p = mesh.plane(2 * WALL, LONG + 1.0, 1).transformed(m3.translate(0, 0, LONG / 2 - 0.5))
    out.append((boxed(p), floor))
    return out


def rail(y: float, h: float, out: float, x0: float, x1: float, z: float = FACE) -> mesh.MeshData:
    """A moulding along the end wall."""
    line = [(0.0, y), (out * 0.7, y + h * 0.10), (out, y + h * 0.35), (out, y + h * 0.65), (out * 0.55, y + h * 0.90), (0.0, y + h)]
    a, b = (np.array([(x, yy, z + d) for d, yy in line]) for x in (x0, x1))
    pos = [np.stack([a[i], b[i], b[i + 1], a[i + 1]]) for i in range(len(line) - 1)]
    p = np.concatenate(pos)
    idx = (np.arange(len(pos))[:, None] * 4 + np.array([[0, 1, 2, 0, 2, 3]])).reshape(-1)
    return mesh.MeshData(p, None, p[:, :2], idx)


def sconces(kit: Kit, lamps: list) -> list:
    """A light in every niche further along the side walls, for screens that are wide enough to see them."""
    out = []
    globes = kit.hall in ("dusk", "stars")
    ball = kit.plain("milk glass", (255, 236, 208), 0.35, emissive=kit.look.lamp[0], emissive_strength=2.4) if globes else None
    for s in (-1, 1):
        for i in (1, 2, 3):
            x, y, z = s * (WALL + 0.10), 2.05, FIRST + i * BAY
            out.append((lathe((0.0, 0.015), (0.03, 0.03), (0.06, 0.05), (0.10, 0.125), (0.13, 0.135), (0.125, 0.11), (0.09, 0.06), sides=20).transformed(at(x, y, z)), kit.metal))
            out.append((rod([(s * (WALL + 0.32), y + 0.02, z), (x + s * 0.10, y - 0.06, z), (x, y - 0.03, z), (x, y + 0.03, z)], 0.016), kit.metal))
            if globes:
                out.append((mesh.sphere(0.105, 22, 14).transformed(at(x, y + 0.19, z)), ball))
            lamps.append(Lamp((x, y + 0.11, z), 0.0 if globes else 2.2, 0.9, far=True))
    return out


def candlestick(kit: Kit, x: float, z: float, tall: float, candles, lamps: list) -> list:
    """An iron stand with a crown of candles: ``candles`` are (turn in degrees, how far out, how long)."""
    iron, wax = kit.dark, kit.plain("wax", (244, 232, 204), 0.42, translucency=0.5)
    out = [(lathe((0.0, 0.17), (0.02, 0.17), (0.04, 0.05), (0.07, 0.026), (tall * 0.45, 0.020), (tall * 0.47, 0.045), (tall * 0.49, 0.020), (tall - 0.05, 0.018), (tall, 0.05)).transformed(at(x, 0, z)), iron)]
    for i in range(3):
        a = math.tau * i / 3 + 0.4
        out.append((rod([(x, 0.10, z), (x + math.cos(a) * 0.13, 0.08, z + math.sin(a) * 0.13), (x + math.cos(a) * 0.21, 0.0, z + math.sin(a) * 0.21)], 0.014), iron))
    reach = max(c[1] for c in candles)
    if reach > 0:
        out.append((hoop(reach, 0.012).transformed(at(x, tall - 0.01, z)), iron))
    for turn, far, long in candles:
        a = math.radians(turn)
        px, pz = x + math.cos(a) * far, z + math.sin(a) * far
        if far:
            out.append((rod([(x, tall - 0.12, z), ((x + px) / 2, tall - 0.10, (z + pz) / 2), (px, tall, pz)], 0.008), iron))
        out.append((lathe((0, 0.034), (0.012, 0.040), (0.02, 0.030), sides=14).transformed(at(px, tall, pz)), iron))
        out.append((candle(long).transformed(at(px, tall + 0.015, pz)), wax))
        lamps.append(Lamp((px, tall + long + 0.012, pz), 0.75 + 0.5 * (long / 0.3), 1.0 / len(candles)))
    return out


# ---------------------------------------------------------------------------- what is in them
def chapel(kit: Kit, lamps: list) -> list:
    out = []
    for s in (-1, 1):
        out += candlestick(kit, s * 3.28, 1.10, 1.12, [(0, 0.0, 0.30)] + [(i * 60 + 15, 0.17, 0.12 + 0.05 * ((i * 5) % 4)) for i in range(6)], lamps)
        out += candlestick(kit, s * 4.34, 1.75, 0.80, [(i * 90 + 30, 0.12, 0.10 + 0.05 * ((i * 3) % 4)) for i in range(4)], lamps)
        # slender shafts on either side of the outermost openings
        for x in (2.79, 4.84):
            out.append((boxed(shaft(4.02, 0.050, 16).transformed(at(s * x, 0.0, FACE + 0.055))), kit.skin("trim")))
    # a step under the window, worn in the middle
    out.append((boxed(block(5.9, 0.14, 0.50, 0, 0, FACE + 0.25, 0.03, 3)), kit.skin("trim")))
    out.append((boxed(block(6.5, 0.07, 0.80, 0, 0, FACE + 0.38, 0.025, 3)), kit.skin("trim")))
    return out


def bath(kit: Kit, lamps: list) -> list:
    out = []
    brass, pot = kit.metal, kit.plain("a glazed pot", (22, 92, 128), 0.14, coat=0.8)
    leaf = kit.plain("leaves", (84, 156, 40), 0.72, translucency=0.7, double_sided=True)
    fruit = kit.plain("oranges", (255, 142, 30), 0.42, translucency=0.2)
    rng = np.random.default_rng(4)
    for s in (-1, 1):
        # an orange tree in a pot
        x, z = s * 4.10, 1.20
        out.append((lathe((0, 0.16), (0.03, 0.18), (0.20, 0.25), (0.34, 0.24), (0.40, 0.21), (0.43, 0.25), (0.46, 0.25), (0.46, 0.20)).transformed(at(x, 0, z)), pot))
        bark = kit.plain("bark", (104, 78, 56), 0.85)
        out.append((rod([(x, 0.40, z), (x + 0.02, 0.62, z), (x - 0.01, 0.86, z + 0.01), (x, 1.10, z)], [0.032, 0.028, 0.026, 0.02], 8), bark))
        leaves = []
        for _ in range(330):
            d = rng.normal(size=3)
            d /= np.linalg.norm(d)
            p = np.array([x, 1.36, z]) + d * np.array([0.40, 0.38, 0.40]) * rng.uniform(0.72, 1.02)
            leaves.append(_leaf(p, d, rng))
        out.append((mesh.merge(leaves), leaf))
        for _ in range(9):
            d = rng.normal(size=3)
            d[2] = abs(d[2])
            d /= np.linalg.norm(d)
            out.append((mesh.sphere(0.052, 14, 10).transformed(at(*(np.array([x, 1.33, z]) + d * 0.385))), fruit))
        # brass lanterns on chains
        for lx, ly, lz, size in ((3.16, 4.05, 1.5, 1.0), (4.42, 3.55, 1.0, 0.8)):
            out += lantern(kit, s * lx, ly, lz, size, lamps)
        for px in (2.79, 4.84):
            out.append((boxed(shaft(4.02, 0.055, 18).transformed(at(s * px, 0.0, FACE + 0.06))), kit.skin("trim")))
    out.append((boxed(block(6.4, 0.12, 0.44, 0, 0, FACE + 0.22, 0.02, 2)), kit.skin("trim")))
    # the basin's rim
    rim = kit.skin("trim")
    for x, z, w, d in ((0, 0.90, 4.9, 0.16), (0, 3.60, 4.9, 0.16), (-2.37, 2.25, 0.16, 2.54), (2.37, 2.25, 0.16, 2.54)):
        out.append((boxed(block(w, 0.07, d, x, 0.0, z, 0.02, 2)), rim))
    water = kit.plain("water", (34, 158, 156), 0.03, planar_reflection=0.55, normal_tex=kit._tex(surfaces3d.ripples(), srgb=False), normal_scale=0.10)
    out.append((mesh.plane(4.6, 2.55, 1, 0.5).transformed(m3.translate(0, 0.012, 2.25)), water))
    del brass
    return out


def _leaf(p, d, rng) -> mesh.MeshData:
    """One leaf of a bush, 7 cm long, lying about as its outside does."""
    side = np.cross(d, rng.normal(size=3))
    side /= np.linalg.norm(side)
    up = np.cross(side, d) * 0.9 + d * rng.uniform(-0.2, 0.6)
    up /= np.linalg.norm(up)
    n = np.cross(side, up)
    a, b = 0.024 * rng.uniform(0.8, 1.3), 0.078 * rng.uniform(0.8, 1.2)
    pts = [p, p + side * a + up * b * 0.45 - n * 0.006, p + up * b, p - side * a + up * b * 0.45 - n * 0.006]
    outside = n @ d > 0                              # (which of its two sides that is)
    nor = d * 0.75 + n * (0.4 if outside else -0.4)
    return mesh.MeshData(pts, np.repeat(nor[None] / np.linalg.norm(nor), 4, 0), [(0.5, 1), (1, 0.5), (0.5, 0), (0, 0.5)], [0, 1, 2, 0, 2, 3] if outside else [0, 2, 1, 0, 3, 2])


def lantern(kit: Kit, x: float, y: float, z: float, size: float, lamps: list) -> list:
    """A lantern of pierced brass with coloured glass in it, on a chain."""
    brass = kit.metal
    glass = kit.plain("lantern glass", (255, 190, 110), 0.3, emissive=(255, 176, 92), emissive_strength=1.5)
    s = size
    body = [(0.0, 0.02), (0.03, 0.05), (0.06, 0.11), (0.24, 0.155), (0.30, 0.15), (0.38, 0.085), (0.44, 0.04), (0.50, 0.028), (0.53, 0.012)]
    out = [(mesh.tube([(a * s, b * s, b * s) for a, b in body[2:5]], 8).transformed(at(x, y, z)), glass)]
    for lo, hi in ((0, 3), (4, 9)):
        out.append((mesh.tube([(a * s, b * s * 1.03, b * s * 1.03) for a, b in body[lo:hi]], 8).transformed(at(x, y, z)), brass))
    for i in range(8):
        a = math.tau * i / 8
        out.append((rod([(x + math.cos(a) * r * s * 1.03, y + h * s, z + math.sin(a) * r * s * 1.03) for h, r in body[2:5]], 0.008 * s, 6), brass))
        b = math.tau * (i + 0.5) / 8
        out.append((rod([(x + math.cos(t) * r * s * 0.99, y + h * s, z + math.sin(t) * r * s * 0.99) for h, r, t in ((0.07, 0.112, a), (0.15, 0.130, b), (0.24, 0.150, a + math.tau / 8))], 0.004 * s, 5), brass))
        out.append((rod([(x + math.cos(t) * r * s * 0.99, y + h * s, z + math.sin(t) * r * s * 0.99) for h, r, t in ((0.07, 0.112, a + math.tau / 8), (0.15, 0.130, b), (0.24, 0.150, a))], 0.004 * s, 5), brass))
    out.append((mesh.sphere(0.022 * s, 10, 6).transformed(at(x, y - 0.012 * s, z)), brass))
    out.append((rod([(x, y + 0.52 * s, z), (x, HIGH, z)], 0.005, 5), brass))
    lamps.append(Lamp((x, y + 0.18 * s, z), 0.0, 0.5 * size))
    return out


def station(kit: Kit, lamps: list) -> list:
    out = []
    iron, wood = kit.skin("trim"), kit.plain("a bench's boards", (134, 78, 42), 0.42, coat=0.4)
    globe = kit.plain("milk glass", (255, 236, 208), 0.35, emissive=(255, 206, 140), emissive_strength=2.4)
    for s in (-1, 1):
        # iron columns with brackets, and lamps on them
        for x, z in ((2.80, 0.34), (4.80, 0.34)):
            out.append((boxed(shaft(4.6, 0.066, 20, 1.7, 10).transformed(at(s * x, 0, z))), iron))
        x, z = s * 3.02, 1.55
        out.append((boxed(shaft(2.62, 0.040, 16, 2.3).transformed(at(x, 0, z))), iron))
        for w in (-1, 0, 1):
            top = 2.62 + (0.18 if w == 0 else 0.0)
            if w:
                out.append((rod([(x, 2.36, z), (x + w * 0.12, 2.34, z), (x + w * 0.21, 2.42, z), (x + w * 0.21, 2.54, z)], 0.013), iron))
            else:
                out.append((rod([(x, 2.6, z), (x, 2.74, z)], 0.018), iron))
            px = x + w * 0.21
            out.append((lathe((0, 0.02), (0.02, 0.055), (0.035, 0.05), sides=16).transformed(at(px, top - 0.08, z)), kit.metal))
            out.append((mesh.sphere(0.092, 22, 14).transformed(at(px, top + 0.035, z)), globe))
            out.append((lathe((0, 0.03), (0.015, 0.02), (0.05, 0.004), sides=10).transformed(at(px, top + 0.12, z)), kit.metal))
            lamps.append(Lamp((px, top + 0.035, z), 0.0, 0.34))
        # a bench, and luggage left on it
        bx, bz = s * 4.12, 1.15
        for i in range(4):
            out.append((block(1.15, 0.022, 0.085, bx, 0.43, bz - 0.15 + i * 0.10, 0.008), wood))
        for i in range(3):
            out.append((block(1.15, 0.075, 0.020, bx, 0.56 + i * 0.11, bz - 0.24 - i * 0.02, 0.008), wood))
        for w in (-0.46, 0.46):
            out.append((rod([(bx + w, 0, bz + 0.18), (bx + w, 0.20, bz + 0.14), (bx + w, 0.42, bz + 0.17), (bx + w, 0.42, bz - 0.20), (bx + w, 0.92, bz - 0.30)], 0.018), kit.dark))
            out.append((rod([(bx + w, 0.42, bz - 0.18), (bx + w, 0.0, bz - 0.26)], 0.018), kit.dark))
        # arches of iron over the outermost openings, with a wheel in the corner between
    case = kit.plain("a suitcase", (116, 60, 34), 0.5)
    strap = kit.plain("straps", (58, 34, 22), 0.6)
    for w, h, x, y, z in ((0.46, 0.30, 3.98, 0.453, 1.12), (0.36, 0.24, 4.05, 0.755, 1.10), (0.40, 0.50, -4.42, 0.0, 1.62)):
        out.append((block(w, h, 0.17, x, y, z, 0.03, 3), case))
        for k in (-0.28, 0.28):
            out.append((block(0.028, h + 0.008, 0.178, x + k * w, y - 0.002, z, 0.006), strap))
        out.append((rod([(x - 0.05, y + h, z), (x - 0.045, y + h + 0.03, z), (x + 0.045, y + h + 0.03, z), (x + 0.05, y + h, z)], 0.008), strap))
        for k in (-1, 1):
            for j in (0, 1):
                out.append((mesh.sphere(0.024, 8, 6).transformed(at(x + k * (w / 2 - 0.018), y + 0.02 + j * (h - 0.04), z + 0.074)), kit.metal))
    out += clock(kit, -4.30, 4.55, 0.50)
    return out


def clock(kit: Kit, x: float, y: float, z: float, r: float = 0.34) -> list:
    """The station's clock: ten to four."""
    face = kit.plain("a clock's face", (250, 240, 216), 0.4, emissive=(255, 226, 176), emissive_strength=0.9)
    black = kit.plain("a clock's hands", (16, 14, 18), 0.4)
    turn = m3.translate(x, y, z) @ m3.rotate_x(math.pi / 2)
    out = [(lathe((-0.05, r), (0.0, r * 1.12), (0.05, r * 1.12), (0.07, r * 1.02), (0.05, r * 0.98), sides=48, caps=False).transformed(turn), kit.metal),
           (lathe((-0.02, r * 0.99), (0.045, r * 0.99), sides=48).transformed(turn), face)]
    for i in range(60):
        a, long = math.tau * i / 60, 0.10 if i % 5 == 0 else 0.03
        w = 0.022 if i % 5 == 0 else 0.006
        b = block(w * r / 0.34, long * r / 0.34 * 0.6, 0.004, 0, r * 0.93 - long * r / 0.34 * 0.6, 0.047, 0.001, 1)
        out.append((b.transformed(m3.translate(x, y, z) @ m3.rotate_z(-a)), black))
    for turn_, long, w in ((math.tau * (3 + 50 / 60) / 12, 0.55, 0.05), (math.tau * 50 / 60, 0.82, 0.034)):
        out.append((block(w * r * 1.4, r * long * 1.12, 0.006, 0, -r * 0.14, 0.055, 0.002, 1).transformed(m3.translate(x, y, z) @ m3.rotate_z(-turn_)), black))
    out.append((lathe((0, 0.02), (0.02, 0.012), sides=14).transformed(m3.translate(x, y, z + 0.055) @ m3.rotate_x(math.pi / 2)), kit.metal))
    out.append((rod([(x, y + r * 1.1, z), (x, HIGH, z)], 0.016, 8), kit.dark))
    return out


def ice_hall(kit: Kit, lamps: list) -> list:
    out = []
    rng = np.random.default_rng(12)
    stones = []
    for s in (-1, 1):
        for x, z, many, tall in ((3.35, 0.95, 6, 0.95), (4.55, 1.45, 7, 1.45), (4.75, 2.6, 5, 1.0)):
            for i in range(many):
                a, far = rng.uniform(0, math.tau), 0.0 if i == 0 else rng.uniform(0.12, 0.34)
                h = tall * (1.0 if i == 0 else rng.uniform(0.35, 0.72))
                stones.append(((s * x + math.cos(a) * far, 0.0, z + math.sin(a) * far * 0.7), h, rng.uniform(0, 360)))
        # icicles from the heads of the outermost openings
        for i in range(17):
            x = s * (art3d.CLEAR + (i / 16 - 0.5) * 1.7)
            k = 1 - abs(i / 16 - 0.5) * 2
            y = 4.0 + 1.24 * k ** 0.62
            h = rng.uniform(0.10, 0.46)
            r = 0.018 + h * 0.055
            out.append((lathe((0.0, 0.002), (h * 0.3, r * 0.35), (h * 0.7, r * 0.7), (h, r), sides=9).transformed(at(x, y - h, 0.02)), kit.plain("icicles", (206, 236, 250), 0.08, alpha=0.62, alpha_mode="blend", rim=(220, 245, 255), rim_strength=0.7)))
        # bowls of cold fire on blocks of ice
        x, z = s * 3.95, 0.80
        out.append((boxed(block(0.42, 0.62, 0.42, x, 0, z, 0.03, 2)), kit.skin("trim")))
        out.append((lathe((0.0, 0.05), (0.03, 0.06), (0.05, 0.13), (0.12, 0.19), (0.15, 0.20), (0.145, 0.175), (0.08, 0.11)).transformed(at(x, 0.62, z)), kit.metal))
        lamps.append(Lamp((x, 0.74, z), 3.0, 0.9))
    # five kinds of them, each of which stands about in several places: light is followed through every one
    for i in range(5):
        kit.crystals.append((crystal(40 + i, (0.15, 0.13, 0.17, 0.14, 0.16)[i], (-0.12, 0.10, 0.0, 0.16, -0.05)[i]), [at(*p, turn, h) for p, h, turn in stones[i::5]]))
    # drifts of snow along the walls
    snow = kit.plain("snow", (232, 242, 252), 0.85, sheen=(170, 210, 255), sheen_strength=0.4)
    for s in (-1, 1):
        for i in range(9):
            r = rng.uniform(0.35, 0.8)
            out.append((mesh.sphere(1.0, 24, 14).transformed(m3.translate(s * (4.95 + rng.uniform(-0.15, 0.1)), -0.03, 0.3 + i * 0.75) @ m3.scale((r, r * 0.34, r * 1.1))), snow))
    for i in range(8):
        r = rng.uniform(0.3, 0.6)
        out.append((mesh.sphere(1.0, 24, 14).transformed(m3.translate(-4.2 + i * 1.2 + rng.uniform(-0.2, 0.2), -0.02, FACE) @ m3.scale((r * 1.5, r * 0.32, r * 0.7))), snow))
    return out


def observatory(kit: Kit, lamps: list) -> list:
    brass, dark = kit.metal, kit.plain("blackened wood", (38, 26, 26), 0.35, coat=0.6)
    out = []
    # a telescope on three legs
    x, z = -4.0, 1.25
    aim = m3.translate(x, 1.22, z) @ m3.rotate_z(math.radians(38)) @ m3.rotate_x(math.radians(-62)) @ m3.translate(0, -0.55, 0)
    tube = lathe((0.0, 0.030), (0.03, 0.045), (0.05, 0.034), (0.20, 0.034), (0.21, 0.052), (0.23, 0.052), (0.24, 0.046), (0.55, 0.050), (0.56, 0.070), (0.60, 0.070), (0.61, 0.062),
                 (1.12, 0.074), (1.13, 0.092), (1.20, 0.092), (1.21, 0.080), (1.17, 0.078))
    out.append((tube.transformed(aim), brass))
    for i in range(3):
        a = math.tau * i / 3 + 0.5
        out.append((rod([(x, 1.13, z), (x + math.cos(a) * 0.36, 0.0, z + math.sin(a) * 0.36)], 0.020), dark))
        out.append((mesh.sphere(0.026, 10, 8).transformed(at(x + math.cos(a) * 0.36, 0.02, z + math.sin(a) * 0.36)), brass))
    out.append((lathe((0, 0.05), (0.05, 0.065), (0.09, 0.03), (0.16, 0.03)).transformed(at(x, 1.05, z)), brass))
    out.append((hoop(0.16, 0.007).transformed(at(x, 0.60, z)), brass))
    # an armillary sphere on a foot of marble
    x, z = 4.05, 1.25
    out.append((boxed(block(0.44, 0.52, 0.44, x, 0, z, 0.02, 2)), kit.skin("trim")))
    out.append((lathe((0, 0.15), (0.03, 0.15), (0.05, 0.06), (0.12, 0.03), (0.20, 0.045), (0.24, 0.02), (0.36, 0.02)).transformed(at(x, 0.52, z)), brass))
    mid = m3.translate(x, 1.24, z)
    for r, tilt, turn, thick in ((0.42, 90, 0, 0.012), (0.42, 90, 90, 0.012), (0.40, 0, 0, 0.012), (0.385, 23, 30, 0.010), (0.27, 66, 50, 0.008), (0.19, 40, -40, 0.007)):
        out.append((hoop(r, thick).transformed(mid @ m3.rotate_z(math.radians(18)) @ m3.rotate_y(math.radians(turn)) @ m3.rotate_x(math.radians(tilt))), brass))
    out.append((rod([(x - 0.17, 1.24 + 0.52, z), (x + 0.17, 1.24 - 0.52, z)], 0.008), brass))
    out.append((mesh.sphere(0.072, 24, 16).transformed(mid), kit.plain("a small sun", (255, 200, 110), 0.3, emissive=(255, 184, 92), emissive_strength=3.2)))
    lamps.append(Lamp((x, 1.24, z), 0.0, 0.8))
    for r, a, size, c in ((0.27, 40, 0.026, (110, 170, 255)), (0.27, 230, 0.020, (255, 130, 90)), (0.19, 150, 0.016, (220, 220, 235))):
        out.append((mesh.sphere(size, 14, 10).transformed(mid @ at(math.cos(math.radians(a)) * r, 0.05, math.sin(math.radians(a)) * r)), kit.plain(f"a small world {size}", c, 0.3, coat=0.7)))
    # the great orrery that hangs before the outermost openings: only its lowest rings reach into the picture
    for s in (-1, 1):
        x, y, z = s * 3.80, 5.00, 1.0
        for r, tilt in ((0.78, 14), (0.56, -10), (0.34, 20)):
            out.append((hoop(r, 0.010, 72).transformed(m3.translate(x, y, z) @ m3.rotate_z(math.radians(tilt * s)) @ m3.rotate_x(math.radians(12))), brass))
        out.append((mesh.sphere(0.13, 28, 18).transformed(at(x, y, z)), kit.plain("a hanging sun", (255, 206, 130), 0.3, emissive=(255, 190, 100), emissive_strength=2.6)))
        lamps.append(Lamp((x, y, z), 0.0, 1.0))
        for r, a, size, c in ((0.78, 200, 0.062, (92, 140, 236)), (0.56, 330, 0.048, (236, 150, 96)), (0.34, 90, 0.030, (206, 206, 224))):
            m = m3.translate(x, y, z) @ m3.rotate_z(math.radians((14 if r > 0.7 else -10 if r > 0.5 else 20) * s)) @ m3.rotate_x(math.radians(12))
            out.append((mesh.sphere(size, 20, 14).transformed(m @ at(math.cos(math.radians(a)) * r, 0, math.sin(math.radians(a)) * r)), kit.plain(f"a hanging world {size}", c, 0.35, coat=0.8)))
        out.append((rod([(x, y + 0.12, z), (x, HIGH, z)], 0.010, 6), brass))
        for px in (2.80, 4.84):
            out.append((boxed(shaft(4.10, 0.055, 20, 1.5, 8).transformed(at(s * px, 0, FACE + 0.06))), kit.skin("trim")))
    out.append((boxed(block(6.2, 0.10, 0.44, 0, 0, FACE + 0.22, 0.015, 2)), kit.skin("trim")))
    return out


def temple(kit: Kit, lamps: list) -> list:
    out = []
    stone, gold = kit.skin("trim"), kit.metal
    for s in (-1, 1):
        # bowls of fire on stepped feet
        x, z = s * 3.42, 1.20
        for i, (w, h) in enumerate(((0.62, 0.14), (0.48, 0.14), (0.34, 0.42))):
            out.append((boxed(block(w, h, w, x, sum((0.14, 0.14, 0.42)[:i]), z, 0.015, 2)), stone))
        out.append((lathe((0.0, 0.10), (0.03, 0.11), (0.06, 0.10), (0.12, 0.20), (0.20, 0.27), (0.24, 0.28), (0.235, 0.25), (0.16, 0.18)).transformed(at(x, 0.70, z)), gold))
        out.append((lathe((0.0, 0.20), (0.03, 0.17), (0.05, 0.08), sides=9).transformed(at(x, 0.86, z)), kit.plain("embers", (40, 14, 8), 0.8, emissive=(255, 86, 20), emissive_strength=2.4)))
        lamps.append(Lamp((x, 0.90, z), 4.2, 1.4))
        # a guardian: a great cat of dark stone, sitting
        out += [(boxed(d), stone) for d in cat(s * 4.42, 1.35, -s)]
        out.append((hoop(0.115, 0.018).transformed(at(s * 4.42, 0.86, 1.43)), gold))
        for px in (2.79, 4.84):
            out.append((boxed(block(0.17, 4.4, 0.16, s * px, 0, FACE + 0.08, 0.012, 2)), stone))
    for i, (w, h, d) in enumerate(((7.0, 0.09, 1.0), (6.6, 0.09, 0.72), (6.2, 0.09, 0.46))):
        out.append((boxed(block(w, h, d, 0, i * 0.09, FACE + d / 2, 0.012, 2)), stone))
    return out


def cat(x: float, z: float, look_to: int) -> list:
    """A sitting cat, 1.2 m high, on a plinth: smooth volumes, as such things are carved."""
    def ball(cx, cy, cz, rx, ry, rz):
        return mesh.sphere(1.0, 22, 14).transformed(m3.translate(x + cx * look_to, cy, z + cz) @ m3.scale((rx, ry, rz)))

    parts = [block(0.56, 0.20, 0.72, x, 0, z, 0.02, 2)]
    parts += [ball(0, 0.42, -0.10, 0.20, 0.23, 0.25), ball(0, 0.64, 0.05, 0.145, 0.27, 0.16), ball(0, 0.98, 0.12, 0.120, 0.115, 0.125), ball(0, 0.945, 0.225, 0.060, 0.045, 0.060)]
    for s in (-1, 1):
        parts.append(mesh.tube([(0.20, 0.052, 0.075), (0.24, 0.045, 0.060), (0.55, 0.045, 0.050), (0.70, 0.060, 0.065)], 12).transformed(m3.translate(x + s * 0.075, 0, z + 0.17)))
        parts.append(ball(s * 0.15 * look_to, 0.33, -0.02, 0.075, 0.13, 0.19))
        ear = mesh.tube([(0.0, 0.040, 0.022), (0.06, 0.026, 0.014), (0.10, 0.004, 0.003)], 8)
        parts.append(ear.transformed(m3.translate(x + s * 0.070, 1.06, z + 0.10) @ m3.rotate_z(-s * 0.18)))
    return parts


ROOMS = {"dawn": (chapel, 0.0), "noon": (bath, 1.62), "dusk": (station, 1.62), "aurora": (ice_hall, 0.0), "stars": (observatory, 0.0), "eclipse": (temple, 0.0)}


class Hall:
    """One hall, on the graphics card: ``draw`` puts it into a frame, and ``lights`` says what shines in it."""

    def __init__(self, ctx, hall: str):
        self.ctx, self.name, self.look = ctx, hall, art3d.LOOKS[hall]
        self.kit = Kit(ctx, hall)
        self.lamps: list[Lamp] = []
        build, dado = ROOMS[hall]
        parts = shell(self.kit, dado) + build(self.kit, self.lamps) + sconces(self.kit, self.lamps)
        # the frame of the field belongs to every hall
        parts.append((window3d.frame(), self.kit.metal))
        self.items = [(mesh.Mesh(ctx, data), material) for data, material in together(parts)]
        self.crystals = [(mesh.Mesh(ctx, cut.mesh()), np.stack(places), Material("a crystal of ice", base_color=(150, 222, 246), alpha_mode="blend", refraction=1.31,
                                                                                 thickness=0.30, roughness=0.05, rim=(190, 240, 255), rim_strength=0.35, rim_power=2.0)) for cut, places in self.kit.crystals]
        self.flame = mesh.Mesh(ctx, flame())
        c = self.look.lamp[0]
        self.fire = Material("fire", base_color=(0, 0, 0), emissive=c, emissive_strength=9.0, casts_shadow=False)

    def draw(self, r, t: float = 0.0) -> None:
        for shape, material in self.items:
            r.draw(shape, material)
        for shape, places, material in self.crystals:
            r.draw_instanced(shape, material, places)
        lit = [(i, p) for i, p in enumerate(self.lamps) if p.size > 0]
        if lit:
            out = []
            for i, p in lit:
                k = flicker(t, i)
                # a big fire is a few flames together
                many = 1 if p.size < 2 else 5
                for j in range(many):
                    a = j * 2.4 + i
                    far = 0.0 if many == 1 else 0.026 * p.size * (0.35 + 0.65 * (j > 0))
                    s = p.size * (1.0 if j == 0 else 0.55 + 0.25 * flicker(t * 1.3, i * 7 + j))
                    m = m3.translate(p.at[0] + math.cos(a) * far, p.at[1], p.at[2] + math.sin(a) * far) @ m3.rotate_z(0.10 * math.sin(t * 5.1 + i * 1.7 + j))
                    out.append(m @ m3.scale((s, s * (0.72 + 0.42 * k), s)))
            r.draw_instanced(self.flame, self.fire, np.stack(out))

    def lights(self, t: float = 0.0, aspect: float = 16 / 9) -> list:
        """The hall's lamps, those that stand together as one. The far ones are left out where the picture is too narrow for them."""
        colour, power = self.look.lamp
        out = []
        for i, group in enumerate(_near([p for p in self.lamps if not p.far or aspect > 2.0])):
            total = sum(p.power for p in group)
            where = np.average([p.at for p in group], axis=0, weights=[p.power for p in group])
            out.append(PointLight(tuple(where + (0.0, 0.10, 0.06)), colour, 3.4 * power * total * (0.86 + 0.20 * flicker(t, i * 3)), 6.0, soft=0.30, haze=1.0, seen=True))
        return out

    def release(self) -> None:
        for shape in (*(i[0] for i in self.items), *(c[0] for c in self.crystals)):
            shape.release()
        self.flame.release()
        self.kit.release()


def flicker(t: float, i: int) -> float:
    """How a flame burns just now, about 0.5 to 1."""
    return 0.78 + 0.12 * math.sin(t * 7.3 + i * 2.1) + 0.07 * math.sin(t * 13.7 + i * 4.3) + 0.05 * math.sin(t * 23.1 + i)


def _near(lamps, reach: float = 0.75) -> list:
    out: list = []
    for p in lamps:
        for group in out:
            if math.dist(group[0].at, p.at) < reach:
                group.append(p)
                break
        else:
            out.append([p])
    return out
