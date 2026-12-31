"""The six halls of the House of Hours: the wall with the window, the walls to either side, the floor, and what stands in them.

Metres, with the field's middle at x = 0, the floor at y = 0 and the window at z = 0; the hall runs towards the camera. Everything
here is built once. What can move (``Kit.loose``: a globe, lamps on ropes, a clock's hands) is a thing of its own; ``life3d`` moves
it, and without that it is where it belongs. In the hourglasses the sand runs.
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
    power: float = 1.0
    far: bool = False                                # one of those that only wide screens see


class Kit:
    """The materials of one hall, painted when they are first asked for."""

    def __init__(self, ctx, hall: str):
        self.ctx, self.hall, self.look = ctx, hall, art3d.LOOKS[hall]
        self.pictures, self.made = [], {}
        self.crystals: list = []                     # (a cut stone, where it stands): never merged with anything
        self.glasses: list = []                      # where hourglasses stand: their sand runs
        self.moving: dict = {}                       # what can move: name -> its parts, as they are when it stands at the origin
        self.rest: dict = {}                         # and where it belongs, once for each of them (nowhere: it only comes by)

    def _tex(self, picture, **kw):
        from ...engine.textures import Later
        self.pictures.append(Later(self.ctx, picture, **{"repeat": True, "bleed": False, **kw}))
        return self.pictures[-1]

    def skin(self, part: str, picture=None, **kw) -> Material:
        """One of the hall's own surfaces: wall, low, trim or floor. Or something else, painted by ``picture``."""
        key = (part, tuple(sorted(kw.items())))
        if key not in self.made:
            name = f"{self.hall}.{part}"
            plain = (part,)
            if plain not in self.made:
                s = picture() if picture else surfaces3d.skin(name)
                self.made[plain] = dict(base_color_tex=self._tex(s.colour), metal_rough_tex=self._tex(s.surface, srgb=False),
                                        normal_tex=self._tex(s.normal, srgb=False))
            self.made[key] = Material(name, metallic=1.0, roughness=1.0, **{**self.made[plain], **kw})
        return self.made[key]

    def plain(self, name: str, colour, rough: float = 0.5, metal: float = 0.0, **kw) -> Material:
        key = (name,)
        if key not in self.made:
            self.made[key] = Material(name, base_color=colour, roughness=rough, metallic=metal, **kw)
        return self.made[key]

    def loose(self, name: str, parts, *places) -> None:
        """Something that can move, and where. Asked for again by the same name, it is another one of them."""
        self.moving.setdefault(name, parts)
        self.rest.setdefault(name, []).extend(places)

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
    outside = pierced([loop(o[k]) for k in order], -WALL - 1, WALL + 1, 0.0, HIGH, -0.20)
    out.append((outside, Material("the wall's shadow", shadow_only=True, double_sided=True)))
    out.append((mesh.box(2 * WALL + 2, 0.1, LONG + 1).transformed(m3.translate(0, HIGH, LONG / 2)), Material("the roof's shadow", shadow_only=True)))
    # the side walls: blind arches, one after the other
    n = int((LONG - FIRST - 1.0) // BAY) + 1         # (as many as there is wall for)
    for side in (-1, 1):
        niches = [Opening(side * (FIRST + i * BAY), 0.80, 0.42, 3.4, 1.10, look.head) for i in range(n)]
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


def globe(kit: Kit) -> Material:
    """Milk glass with a light in it."""
    return kit.plain("milk glass", (255, 240, 220), 0.35, emissive=kit.look.lamp[0], emissive_strength=2.2)


def sconces(kit: Kit, lamps: list) -> list:
    """Lamps further along the side walls, on the piers between the niches, for screens that are wide enough to see them. (A little
    nearer than the piers' middles: at 16:9 the first of them would else be cut in half by the picture's edge.)"""
    out = []
    for s in (-1, 1):
        for i in (0, 1, 2):
            x, y, z = s * (WALL - 0.17), 2.35, FIRST + (i + 0.5) * BAY + 0.30
            out.append((lathe((0.0, 0.07), (0.02, 0.07), (0.035, 0.03), sides=18).transformed(m3.translate(s * WALL, y - 0.10, z) @ m3.rotate_z(s * math.pi / 2)), kit.metal))
            out.append((rod([(s * WALL, y - 0.10, z), (x + s * 0.05, y - 0.13, z), (x, y - 0.09, z), (x, y - 0.03, z)], 0.012), kit.metal))
            out.append((lathe((0.0, 0.02), (0.015, 0.055), (0.035, 0.05), sides=18).transformed(at(x, y - 0.04, z)), kit.metal))
            out.append((mesh.sphere(0.105, 22, 14).transformed(at(x, y + 0.085, z)), globe(kit)))
            lamps.append(Lamp((x, y + 0.085, z), 0.9, far=True))
    return out


# ---------------------------------------------------------------------------- books
def books(rng, x0: float, x1: float, y: float, tall: float, z: float, deep: float = 0.17) -> mesh.MeshData:
    """A row of them from ``x0`` to ``x1``, standing on ``y`` with their backs at ``z``, none higher than ``tall``. Here and there
    somebody has taken one out, or a few lean."""
    cols, rows = surfaces3d.BOOKS
    at_, parts = x0, []
    while at_ < x1 - 0.03:
        w, h = rng.uniform(0.022, 0.058), tall * rng.uniform(0.66, 0.97)
        if at_ + w > x1:
            break
        if rng.random() < 0.05:                      # a gap
            at_ += rng.uniform(0.04, 0.12)
            continue
        b = int(rng.integers(cols * rows))
        u0, v0 = b % cols / cols, b // cols / rows
        back = z - rng.uniform(0.0, 0.022)
        parts.append((at_, at_ + w - 0.0015, y, y + h, back - deep, back, u0, v0))
        at_ += w
    if not parts:
        return mesh.MeshData(np.zeros((0, 3)), np.zeros((0, 3)), np.zeros((0, 2)), np.zeros(0, np.uint32))
    a0, a1, b0, b1, c0, c1, u, v = np.array(parts, F32).T
    n, du, dv = len(a0), 1 / cols, 1 / rows
    eps = 0.03 * du
    faces, uvs, normals = [], [], []
    for corners, uv, normal in (
        (((a0, b0, c1), (a1, b0, c1), (a1, b1, c1), (a0, b1, c1)), ((eps, dv), (du - eps, dv), (du - eps, 0), (eps, 0)), (0, 0, 1)),                  # its back
        (((a0, b1, c1), (a1, b1, c1), (a1, b1, c0), (a0, b1, c0)), ((du / 2, 0.02 * dv),) * 4, (0, 1, 0)),
        (((a0, b0, c0), (a0, b0, c1), (a0, b1, c1), (a0, b1, c0)), ((du / 2, 0.02 * dv),) * 4, (-1, 0, 0)),
        (((a1, b0, c1), (a1, b0, c0), (a1, b1, c0), (a1, b1, c1)), ((du / 2, 0.02 * dv),) * 4, (1, 0, 0)),
    ):
        faces.append(np.stack([np.stack(c, axis=1) for c in corners], axis=1).reshape(-1, 3))
        uvs.append(np.stack([np.stack([u + p, v + q], axis=1) for p, q in uv], axis=1).reshape(-1, 2))
        normals.append(np.repeat(np.float32([normal]), n * 4, axis=0))
    i = np.arange(n * 4)[:, None] * 4 + np.array([[0, 1, 2, 0, 2, 3]])
    return mesh.MeshData(np.concatenate(faces), np.concatenate(normals), np.concatenate(uvs), i.reshape(-1))


# ---------------------------------------------------------------------------- what is in them
def library(kit: Kit, lamps: list) -> list:
    out = []
    rng = np.random.default_rng(7)
    wood = kit.skin("trim")
    leaves = kit.skin("books", surfaces3d.spines)
    o = window3d.openings(kit.look)["left"]
    for s in (-1, 1):
        # low cases under the outermost windows
        mid, half, z = s * art3d.CLEAR, art3d.CLEAR_HALF + 0.09, FACE + 0.27
        for y, h, d in ((0.0, 0.06, 0.28), (0.245, 0.018, 0.25), (0.440, 0.022, 0.30)):
            out.append((boxed(block(half * 2, h, d, mid, y, FACE + d / 2, 0.006, 2)), wood))
        for x in (-half + 0.012, 0.0, half - 0.012):
            out.append((boxed(block(0.024, 0.42, 0.27, mid + x, 0.03, FACE + 0.135, 0.005, 1)), wood))
        for y, tall in ((0.06, 0.18), (0.263, 0.175)):
            for x0, x1 in ((-half + 0.03, -0.02), (0.02, half - 0.03)):
                out.append((books(rng, mid + x0, mid + x1, y, tall, z - 0.03), leaves))
        # tall ones in the niches of the side walls
        for i in range(4):
            c, w = FIRST + i * BAY, 0.80
            for k in range(8):
                y = o.base - 0.15 + k * 0.37
                shelf = block(w * 2, 0.026, 0.27, s * c, y, -0.165, 0.005, 1)
                out.append((boxed(_turned(shelf, s)), wood))
                for x0, x1 in ((-w + 0.02, -0.02), (0.02, w - 0.02)):
                    out.append((_turned(books(rng, s * c + x0, s * c + x1, y + 0.026, 0.32, -0.05), s), leaves))
            out.append((boxed(_turned(block(0.03, 2.95, 0.26, s * c, 0.42, -0.165, 0.005, 1), s)), wood))
        for x in (2.79, 4.86):
            out.append((boxed(block(0.13, 4.5, 0.07, s * x, 0.0, FACE + 0.035, 0.012, 2)), wood))
        out += reading_lamp(kit, s * 3.22, 1.05, lamps)
    out += earth(kit, -4.22, 1.45)
    out += chair(kit, 4.20, 1.50, -28)
    # what somebody was reading, on the floor beside it
    cover = [kit.plain(f"a book's cover {i}", c, 0.5) for i, c in enumerate(((112, 38, 32), (34, 48, 84), (38, 66, 58)))]
    page = kit.plain("pages", (232, 218, 186), 0.8)
    for i, (w, d, h, turn) in enumerate(((0.26, 0.19, 0.05, 12), (0.23, 0.17, 0.035, -9), (0.20, 0.15, 0.045, 24))):
        y = sum((0.05, 0.035, 0.045)[:i])
        m = at(3.62, y, 1.62, turn)
        out.append((block(w, h, d, r=0.004, steps=1).transformed(m), cover[i]))
        out.append((block(w - 0.012, h - 0.010, d + 0.002, 0.004, 0.005, 0.0, 0.001, 1).transformed(m), page))
    out.append((boxed(block(6.0, 0.09, 0.42, 0, 0, FACE + 0.21, 0.015, 2)), wood))
    return out


def reading_lamp(kit: Kit, x: float, z: float, lamps: list) -> list:
    """A brass lamp that stands on the floor, with a shade of green glass."""
    brass = kit.metal
    shade = kit.plain("green glass", (24, 112, 74), 0.10, coat=0.8, emissive=(40, 150, 92), emissive_strength=0.55)
    out = [(lathe((0.0, 0.15), (0.015, 0.155), (0.03, 0.12), (0.045, 0.03), (0.07, 0.022), (0.60, 0.012), (0.62, 0.022), (0.64, 0.012), (1.44, 0.010), (1.46, 0.020), (1.49, 0.018)).transformed(at(x, 0, z)), brass),
           (lathe((0.0, 0.172), (0.004, 0.175), (0.05, 0.158), (0.10, 0.108), (0.13, 0.05), (0.14, 0.022), sides=32, caps=False).transformed(at(x, 1.36, z)), shade),
           (lathe((0.0, 0.168), (0.05, 0.150), (0.10, 0.100), sides=32).transformed(m3.translate(x, 1.366, z)), kit.plain("under the shade", (255, 232, 196), 0.6, emissive=kit.look.lamp[0], emissive_strength=2.6)),
           ]
    kit.loose("a lamp's chain", [(mesh.merge([rod([(0, 0, 0), (0, -0.15, 0)], 0.0025, 5), mesh.sphere(0.009, 8, 6).transformed(at(0, -0.155, 0))]), brass)], at(x + 0.05, 1.37, z + 0.14))
    lamps.append(Lamp((x, 1.28, z), 1.15))
    return out


def earth(kit: Kit, x: float, z: float) -> list:
    """A globe as tall as a table, in a wooden stand."""
    wood, brass = kit.skin("trim"), kit.metal
    paper = kit.plain("a globe", (255, 255, 255), 0.36, coat=0.5, base_color_tex=kit._tex(surfaces3d.globe()))
    r, y = 0.29, 0.78
    kit.loose("a globe", [(mesh.sphere(r, 40, 26), paper)], m3.translate(x, y, z) @ m3.rotate_z(math.radians(-23)) @ m3.rotate_y(1.1))
    out = []
    ring = lathe((-0.018, r + 0.02), (-0.018, r + 0.10), (0.018, r + 0.10), (0.018, r + 0.02), (-0.018, r + 0.02), sides=48, caps=False)
    out.append((boxed(ring.transformed(at(x, y, z))), wood))
    out.append((mesh.torus(r + 0.018, 0.006, 64, 8).transformed(m3.translate(x, y, z) @ m3.rotate_y(0.5) @ m3.rotate_x(math.pi / 2)), brass))
    for i in range(4):
        a = math.tau * i / 4 + 0.6
        cx, cz = x + math.cos(a) * (r + 0.06), z + math.sin(a) * (r + 0.06)
        leg = lathe((0.0, 0.016), (0.02, 0.024), (0.05, 0.016), (0.20, 0.022), (0.36, 0.030), (0.40, 0.018), (0.43, 0.030), (0.52, 0.020), (0.72, 0.026), (y - 0.018, 0.028), sides=14)
        out.append((boxed(leg.transformed(at(cx, 0, cz))), wood))
        out.append((rod([(cx, 0.20, cz), (x, 0.24, z)], 0.012, 8), wood))
    out.append((mesh.sphere(0.035, 12, 8).transformed(at(x, 0.24, z)), brass))
    return out


def chair(kit: Kit, x: float, z: float, turn: float) -> list:
    """A leather armchair that somebody has just got up from."""
    hide, wood = kit.plain("old leather", (120, 58, 34), 0.42, coat=0.35, coat_roughness=0.4), kit.skin("trim")
    m = at(x, 0, z, turn)
    out = []
    for w, h, d, px, y, pz, r in ((0.66, 0.20, 0.60, 0, 0.13, 0.0, 0.05), (0.46, 0.13, 0.54, 0, 0.32, 0.04, 0.055), (0.60, 0.62, 0.17, 0, 0.30, -0.25, 0.075),
                                  (0.13, 0.32, 0.62, -0.31, 0.26, 0.02, 0.06), (0.13, 0.32, 0.62, 0.31, 0.26, 0.02, 0.06)):
        out.append((block(w, h, d, px, y, pz, r, 4).transformed(m), hide))
    for px, pz in ((-0.28, 0.25), (0.28, 0.25), (-0.28, -0.25), (0.28, -0.25)):
        out.append((lathe((0.0, 0.015), (0.10, 0.026), (0.14, 0.026), sides=12).transformed(m @ m3.translate(px, 0, pz)), wood))
    for k in range(-1, 2):                           # buttons
        for j in (0, 1):
            out.append((mesh.sphere(0.011, 8, 6).transformed(m @ m3.translate(k * 0.16 + (0.08 if j else 0.0), 0.62 + j * 0.13, -0.163)), hide))
    return out


def bath(kit: Kit, lamps: list) -> list:
    out = []
    pot = kit.plain("a glazed pot", (22, 92, 128), 0.14, coat=0.8)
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
        # lamps on ropes
        for lx, ly, lz, size in ((3.16, 4.05, 1.5, 1.0), (4.42, 3.55, 1.0, 0.8)):
            out += float_lamp(kit, s * lx, ly, lz, size, lamps)
        for px in (2.79, 4.84):
            out.append((boxed(shaft(4.02, 0.055, 18).transformed(at(s * px, 0.0, FACE + 0.06))), kit.skin("trim")))
    out.append((boxed(block(6.4, 0.12, 0.44, 0, 0, FACE + 0.22, 0.02, 2)), kit.skin("trim")))
    # the basin's rim
    rim = kit.skin("trim")
    for x, z, w, d in ((0, 0.90, 4.9, 0.16), (0, 3.60, 4.9, 0.16), (-2.37, 2.25, 0.16, 2.54), (2.37, 2.25, 0.16, 2.54)):
        out.append((boxed(block(w, 0.07, d, x, 0.0, z, 0.02, 2)), rim))
    water = kit.plain("water", (34, 158, 156), 0.03, planar_reflection=0.55, normal_tex=kit._tex(surfaces3d.ripples(), srgb=False), normal_scale=0.10)
    out.append((mesh.plane(4.6, 2.55, 1, 0.5).transformed(m3.translate(0, 0.012, 2.25)), water))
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


def float_lamp(kit: Kit, x: float, y: float, z: float, size: float, lamps: list) -> list:
    """A glass float as fishermen use them, with a light in it, on a rope from the ceiling. It swings from there."""
    s, brass, where = size, kit.metal, at(x, HIGH, z)
    x, y, z = 0.0, y - HIGH, 0.0
    rope = kit.plain("rope", (176, 146, 104), 0.9)
    out = [(mesh.sphere(0.150 * s, 32, 20).transformed(at(x, y + 0.15 * s, z)), kit.plain("a float's glass", (190, 236, 224), 0.12, coat=0.8, emissive=(255, 198, 128), emissive_strength=0.95)),
           (lathe((0.0, 0.066), (0.02, 0.070), (0.05, 0.046), (0.07, 0.020), (0.10, 0.012)).transformed(at(x, y + 0.268 * s, z, 0, s)), brass)]
    for i in range(6):                               # the net round it
        a = math.tau * i / 6
        line = [(x + math.cos(a + 0.5 * k) * 0.153 * s * math.cos(e), y + (0.15 + 0.153 * math.sin(e)) * s, z + math.sin(a + 0.5 * k) * 0.153 * s * math.cos(e)) for k, e in enumerate(np.linspace(1.15, -1.45, 9))]
        out.append((rod(line, 0.0045 * s, 5), rope))
        line = [(x + math.cos(a - 0.5 * k) * 0.153 * s * math.cos(e), y + (0.15 + 0.153 * math.sin(e)) * s, z + math.sin(a - 0.5 * k) * 0.153 * s * math.cos(e)) for k, e in enumerate(np.linspace(1.15, -1.45, 9))]
        out.append((rod(line, 0.0045 * s, 5), rope))
    out.append((rod([(x, y + 0.36 * s, z), (x, 0.0, z)], 0.008, 6), rope))
    kit.loose(f"a lamp on a rope, {size}", together(out), where)
    lamps.append(Lamp((float(where[0, 3]), HIGH + y + 0.15 * s, float(where[2, 3])), 0.5 * size))
    return []


def station(kit: Kit, lamps: list) -> list:
    out = []
    iron, wood = kit.skin("trim"), kit.plain("a bench's boards", (134, 78, 42), 0.42, coat=0.4)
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
            out.append((mesh.sphere(0.092, 22, 14).transformed(at(px, top + 0.035, z)), globe(kit)))
            out.append((lathe((0, 0.03), (0.015, 0.02), (0.05, 0.004), sides=10).transformed(at(px, top + 0.12, z)), kit.metal))
            lamps.append(Lamp((px, top + 0.035, z), 0.34))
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
    """The station's clock. It agrees with the dial above the window."""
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
    hours, minutes = kit.look.clock
    red = kit.plain("a clock's third hand", (168, 40, 30), 0.4)
    for name, turn_, long, w, near, paint in (("hours", math.tau * (hours + minutes / 60) / 12, 0.55, 0.05, 0.055, black), ("minutes", math.tau * minutes / 60, 0.82, 0.034, 0.058, black),
                                              ("seconds", 0.0, 0.88, 0.012, 0.064, red)):
        kit.loose(f"a clock's {name}", [(block(w * r * 1.4, r * long * 1.12, 0.004, 0, -r * 0.14, near, 0.001, 1), paint)], m3.translate(x, y, z) @ m3.rotate_z(-turn_))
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
            x = art3d.CLEAR_HALF * (i / 8 - 1) * 0.94
            y = window3d.head_at(window3d.openings(kit.look)["left"], abs(x)) + 0.03
            x += s * art3d.CLEAR
            h = rng.uniform(0.10, 0.46)
            r = 0.018 + h * 0.055
            out.append((lathe((0.0, 0.002), (h * 0.3, r * 0.35), (h * 0.7, r * 0.7), (h, r), sides=9).transformed(at(x, y - h, 0.02)), kit.plain("icicles", (206, 236, 250), 0.08, alpha=0.62, alpha_mode="blend", rim=(220, 245, 255), rim_strength=0.7)))
        # an expedition has left a crate here, and the lamp that stands on it burning
        x, z = s * 3.95, 0.85
        out += crate(kit, x, z, 0.50, 0.36, 0.38, 8 * s)
        out += storm_lamp(kit, x - 0.06 * s, 0.36, z, 1.0, lamps)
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


def crate(kit: Kit, x: float, z: float, w: float, h: float, d: float, turn: float) -> list:
    """A box of boards, with battens round it."""
    board, iron = kit.plain("a crate's boards", (150, 108, 66), 0.75), kit.dark
    m, out = at(x, 0, z, turn), []
    for i in range(4):
        out.append((block(w - 0.02, h / 4 - 0.006, d - 0.02, 0, i * h / 4 + 0.003, 0, 0.005, 1).transformed(m), board))
    for px in (-w / 2 + 0.045, w / 2 - 0.045):
        out.append((block(0.06, h + 0.004, d + 0.012, px, 0, 0, 0.005, 1).transformed(m), board))
        for y in (0.05, h - 0.05):
            out.append((mesh.sphere(0.008, 8, 6).transformed(m @ m3.translate(px, y, d / 2 + 0.006)), iron))
    return out


def storm_lamp(kit: Kit, x: float, y: float, z: float, size: float, lamps: list) -> list:
    """A lamp for bad weather: a tank, a glass in a cage of wire, a chimney and a handle to carry it by."""
    metal, m = kit.metal, at(x, y, z, 0, size)
    out = [(lathe((0.0, 0.085), (0.01, 0.092), (0.06, 0.092), (0.075, 0.070), (0.10, 0.050), (0.115, 0.058), (0.12, 0.058)).transformed(m), metal),
           (lathe((0.118, 0.046), (0.15, 0.062), (0.20, 0.066), (0.25, 0.056), (0.285, 0.042), sides=24).transformed(m), globe(kit)),
           (lathe((0.28, 0.056), (0.295, 0.060), (0.31, 0.044), (0.35, 0.040), (0.36, 0.058), (0.375, 0.050), (0.40, 0.018)).transformed(m), metal)]
    for i in range(4):
        a = math.tau * i / 4 + math.pi / 4
        out.append((rod([(math.cos(a) * r, h, math.sin(a) * r) for h, r in ((0.115, 0.058), (0.16, 0.074), (0.21, 0.076), (0.29, 0.056))], 0.003, 5).transformed(m), metal))
    for s in (-1, 1):
        out.append((rod([(s * 0.085, 0.05, 0), (s * 0.112, 0.12, 0), (s * 0.112, 0.28, 0), (s * 0.05, 0.33, 0)], 0.007, 6).transformed(m), metal))
    out.append((rod(arc(0, 0.33, 0.105, 12, 168, 14), 0.004, 5).transformed(m), metal))
    lamps.append(Lamp((x, y + 0.21 * size, z), 0.95))
    return out


def observatory(kit: Kit, lamps: list) -> list:
    brass, dark = kit.metal, kit.plain("blackened wood", (38, 26, 26), 0.35, coat=0.6)
    out = []
    # a telescope on three legs
    x, z = -4.0, 1.25
    aim = m3.rotate_z(math.radians(38)) @ m3.rotate_x(math.radians(-62)) @ m3.translate(0, -0.55, 0)
    tube = lathe((0.0, 0.030), (0.03, 0.045), (0.05, 0.034), (0.20, 0.034), (0.21, 0.052), (0.23, 0.052), (0.24, 0.046), (0.55, 0.050), (0.56, 0.070), (0.60, 0.070), (0.61, 0.062),
                 (1.12, 0.074), (1.13, 0.092), (1.20, 0.092), (1.21, 0.080), (1.17, 0.078))
    kit.loose("a telescope", [(tube.transformed(aim), brass)], at(x, 1.22, z))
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
    lamps.append(Lamp((x, 1.24, z), 0.8))
    for r, a, size, c in ((0.27, 40, 0.026, (110, 170, 255)), (0.27, 230, 0.020, (255, 130, 90)), (0.19, 150, 0.016, (220, 220, 235))):
        ball = mesh.sphere(size, 14, 10).transformed(at(math.cos(math.radians(a)) * r, 0.05, math.sin(math.radians(a)) * r))
        kit.loose(f"a small world, {size}", [(ball, kit.plain(f"a small world {size}", c, 0.3, coat=0.7))], mid)
    # the great orrery that hangs before the outermost openings: only its lowest rings reach into the picture
    for s in (-1, 1):
        x, y, z = s * 3.80, 5.00, 1.0
        for r, tilt in ((0.78, 14), (0.56, -10), (0.34, 20)):
            out.append((hoop(r, 0.010, 72).transformed(m3.translate(x, y, z) @ m3.rotate_z(math.radians(tilt * s)) @ m3.rotate_x(math.radians(12))), brass))
        out.append((mesh.sphere(0.13, 28, 18).transformed(at(x, y, z)), kit.plain("a hanging sun", (255, 206, 130), 0.3, emissive=(255, 190, 100), emissive_strength=2.6)))
        lamps.append(Lamp((x, y, z), 1.0))
        for r, a, size, c in ((0.78, 200, 0.062, (92, 140, 236)), (0.56, 330, 0.048, (236, 150, 96)), (0.34, 90, 0.030, (206, 206, 224))):
            m = m3.translate(x, y, z) @ m3.rotate_z(math.radians((14 if r > 0.7 else -10 if r > 0.5 else 20) * s)) @ m3.rotate_x(math.radians(12))
            ball = mesh.sphere(size, 20, 14).transformed(at(math.cos(math.radians(a)) * r, 0, math.sin(math.radians(a)) * r))
            kit.loose(f"a hanging world, {r}", [(ball, kit.plain(f"a hanging world {size}", c, 0.35, coat=0.8))], m)
        out.append((rod([(x, y + 0.12, z), (x, HIGH, z)], 0.010, 6), brass))
        for px in (2.80, 4.84):
            out.append((boxed(shaft(4.10, 0.055, 20, 1.5, 8).transformed(at(s * px, 0, FACE + 0.06))), kit.skin("trim")))
    out.append((boxed(block(6.2, 0.10, 0.44, 0, 0, FACE + 0.22, 0.015, 2)), kit.skin("trim")))
    return out


def lookout(kit: Kit, lamps: list) -> list:
    out = []
    stone = kit.skin("trim")
    for s in (-1, 1):
        out += hourglass(kit, s * 3.40, 1.15, lamps)
        kit.glasses.append((s * 3.40, 1.15))
        for px in (2.79, 4.86):
            out.append((boxed(block(0.14, 4.9, 0.10, s * px, 0, FACE + 0.05, 0.012, 2)), stone))
    out += plate_camera(kit, 4.36, 1.55)
    out += canvas_chair(kit, -4.30, 1.50, 150)
    out.append((boxed(block(6.2, 0.10, 0.44, 0, 0, FACE + 0.22, 0.012, 2)), stone))
    return out


GLASS_Y, GLASS_HALF, GLASS_WIDE = 0.88, 0.48, 0.185  # an hourglass's waist, from there to its ends, and how wide it is
RUNS = 60                                            # its sand in so many steps: one every two seconds


def _bulb(k):
    """How wide an hourglass is ``k`` of the way from its waist to an end."""
    k = np.clip(k, 0, 1)
    return 0.012 + (GLASS_WIDE - 0.012) * np.sin(np.minimum(k * 1.12, 1.0) * math.pi / 2) ** 1.5 * (1.0 - 0.30 * np.clip((k - 0.86) / 0.14, 0, 1) ** 2)


def sand(left: float) -> mesh.MeshData:
    """What is in an hourglass that stands at (0, 0) when so much of it is still above (1-0)."""
    mid, half, out = GLASS_Y, GLASS_HALF, []
    heap_top = mid - half * 0.985
    if left < 1.0:                                   # below it lies in a heap
        low = 0.62 * (1 - left) ** 0.6
        heap = [(mid + k * half, float(_bulb(abs(k))) * 0.95) for k in np.linspace(-0.985, -0.985 + low * 0.55, 8)]
        far, foot = heap[-1][1], heap[-1][0]
        heap += [(foot + (1 - f) * low * half * 0.62, far * f + 0.002) for f in (0.75, 0.5, 0.25, 0.0)]
        out.append(lathe(*heap, sides=32))
        heap_top = heap[-1][0]
    if left > 0.0:                                   # (a bulb is narrow below: half the sand stands higher than half-way)
        top = 0.80 * left ** 0.45
        out.append(lathe(*[(mid + k * half, float(_bulb(k)) * 0.95) for k in np.linspace(0.0, top, 14)], (mid + top * 0.88 * half, 0.02), sides=32))
        out.append(rod([(0, heap_top, 0), (0, mid, 0)], 0.0035, 6))
    return mesh.merge(out)


def hourglass(kit: Kit, x: float, z: float, lamps: list) -> list:
    """One for two minutes, as tall as a child, in a brass stand. What is in it is ``sand``'s: it runs."""
    brass, m = kit.metal, at(x, 0, z)
    clear = kit.plain("an hourglass", (214, 226, 236), 0.04, alpha=0.16, alpha_mode="blend", rim=(255, 220, 180), rim_strength=0.8, casts_shadow=False)
    mid, half = GLASS_Y, GLASS_HALF
    y0, y1 = mid - half, mid + half
    out = [(lathe(*[(mid + k * half, float(_bulb(abs(k)))) for k in np.linspace(-1, 1, 41)], sides=36).transformed(m), clear)]
    for y in (y0 - 0.045, y1 - 0.005):
        out.append((lathe((0.0, 0.225), (0.008, 0.240), (0.040, 0.240), (0.048, 0.225), sides=40).transformed(at(x, y, z)), brass))
    for i in range(3):
        a = math.tau * i / 3 + 0.35
        post = lathe((0.0, 0.014), (0.03, 0.020), (0.06, 0.012), (half - 0.03, 0.013), (half, 0.022), (half + 0.03, 0.013), (2 * half - 0.06, 0.012), (2 * half - 0.03, 0.020), (2 * half, 0.014), sides=14)
        out.append((post.transformed(at(x + math.cos(a) * 0.208, y0, z + math.sin(a) * 0.208)), brass))
    out.append((boxed(block(0.50, 0.355, 0.50, x, 0, z, 0.02, 2)), kit.skin("trim")))
    lamps.append(Lamp((x, mid + 0.12, z), 1.3))
    return out


def plate_camera(kit: Kit, x: float, z: float) -> list:
    """An old camera on three legs, of the kind that wants glass plates, pointed at the sun that has gone out."""
    wood, brass, black = kit.plain("a camera's wood", (122, 70, 38), 0.38, coat=0.5), kit.metal, kit.plain("bellows", (26, 20, 24), 0.7)
    m = m3.translate(x, 1.22, z) @ m3.rotate_y(math.radians(16)) @ m3.rotate_x(math.radians(9))          # (its lens looks along -z)
    out = [(mesh.rounded_box(0.34, 0.34, 0.07, 0.008, 1).transformed(m @ m3.translate(0, 0.16, 0.14)), wood), (mesh.rounded_box(0.22, 0.26, 0.035, 0.006, 1).transformed(m @ m3.translate(0, 0.15, -0.20)), wood),
           (mesh.rounded_box(0.24, 0.025, 0.46, 0.006, 1).transformed(m @ m3.translate(0, -0.015, -0.03)), wood)]
    for i in range(12):                              # bellows: folds that get narrower to the front
        k, big = i / 11, 0.0 if i % 2 else 0.022
        w = 0.27 - 0.10 * k + big
        out.append((mesh.box(w, w, 0.014).transformed(m @ m3.translate(0, 0.155, 0.10 - k * 0.28)), black))
    lens = lathe((0.0, 0.040), (0.03, 0.044), (0.035, 0.052), (0.10, 0.052), (0.11, 0.058), (0.13, 0.058), sides=28)
    out.append((lens.transformed(m @ m3.translate(0, 0.15, -0.21) @ m3.rotate_x(-math.pi / 2)), brass))
    out.append((mesh.sphere(0.018, 10, 8).transformed(m @ m3.translate(0.19, 0.16, 0.12)), brass))
    for i in range(3):
        a = math.tau * i / 3 + 0.5
        foot = (x + math.cos(a) * 0.36, 0.0, z + math.sin(a) * 0.36)
        for off in (-0.018, 0.018):
            out.append((rod([(x + math.cos(a) * 0.05 - math.sin(a) * off * 2, 1.18, z + math.sin(a) * 0.05 + math.cos(a) * off * 2), (foot[0] - math.sin(a) * off * 0.4, 0.0, foot[2] + math.cos(a) * off * 0.4)], 0.011, 8), wood))
        out.append((mesh.sphere(0.018, 10, 8).transformed(at(foot[0], 0.012, foot[2])), brass))
    out.append((lathe((0, 0.05), (0.02, 0.075), (0.05, 0.075), (0.06, 0.04)).transformed(at(x, 1.15, z)), brass))
    return out


def canvas_chair(kit: Kit, x: float, z: float, turn: float) -> list:
    """A folding chair with a view of the sky."""
    wood, cloth = kit.plain("a camera's wood", (122, 70, 38), 0.38, coat=0.5), kit.plain("canvas", (196, 172, 132), 0.9, double_sided=True, sheen=(255, 236, 200), sheen_strength=0.3)
    m, out = at(x, 0, z, turn), []
    for s in (-1, 1):
        for a, b in (((0.27, 0.0, 0.22), (0.27, 0.50, -0.24)), ((0.27, 0.0, -0.24), (0.27, 0.50, 0.22)), ((0.27, 0.46, -0.21), (0.27, 1.02, -0.34)), ((0.27, 0.66, -0.26), (0.27, 0.64, 0.24)), ((0.27, 0.48, 0.20), (0.27, 0.65, 0.20))):
            out.append((rod([(s * a[0], *a[1:]), (s * b[0], *b[1:])], 0.014, 8).transformed(m), wood))
        out.append((block(0.052, 0.018, 0.52, s * 0.27, 0.652, 0.0, 0.006, 2).transformed(m), wood))
    for q in ((0.0, 0.22), (0.0, -0.24)):
        out.append((rod([(-0.27, 0.012 + q[0], q[1]), (0.27, 0.012 + q[0], q[1])], 0.012, 8).transformed(m), wood))
    # the seat and the back hang a little
    for rows in ([(0.49, 0.20), (0.455, 0.10), (0.445, 0.0), (0.455, -0.12), (0.49, -0.22)], [(0.74, -0.275), (0.82, -0.305), (0.90, -0.322), (0.98, -0.332)]):
        n = 9
        u = np.linspace(-1, 1, n)
        p = np.array([[(k * 0.26, y - 0.022 * (1 - k * k) * (rows[0][0] < 0.6), zz - 0.030 * (1 - k * k) * (rows[0][0] > 0.6)) for k in u] for y, zz in rows], F32)
        across, along = np.gradient(p, axis=1), np.gradient(p, axis=0)
        normal = np.cross(across, along)
        normal *= np.sign(normal[..., 1:2] if rows[0][0] < 0.6 else normal[..., 2:3]) / np.linalg.norm(normal, axis=-1, keepdims=True)
        idx = np.array([(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, i * n + j, (i + 1) * n + j + 1, (i + 1) * n + j) for i in range(len(rows) - 1) for j in range(n - 1)])
        q = p.reshape(-1, 3)
        face = np.cross(q[idx[0, 1]] - q[idx[0, 0]], q[idx[0, 2]] - q[idx[0, 0]]) @ normal.reshape(-1, 3)[idx[0, 0]]
        if face < 0:
            idx = idx[:, ::-1]
        out.append((mesh.MeshData(q, normal.reshape(-1, 3), q[:, [0, 1]], idx.reshape(-1)).transformed(m), cloth))
    return out


SHINE = ("milk glass", "under the shade", "green glass", "a float's glass", "a clock's face", "a small sun", "a hanging sun")       # what a hall's lamps are made of
ROOMS = {"dawn": (library, 1.62), "noon": (bath, 1.62), "dusk": (station, 1.62), "aurora": (ice_hall, 0.0), "stars": (observatory, 0.0), "eclipse": (lookout, 0.0)}


class Hall:
    """One hall, on the graphics card: ``draw`` puts it into a frame, and ``lights`` says what shines in it. Made on any thread.
    ``more``: called with its kit, for whatever else belongs to it."""

    def __init__(self, ctx, hall: str, more=None):
        self.ctx, self.name, self.look = ctx, hall, art3d.LOOKS[hall]
        self.kit = Kit(ctx, hall)
        self.lamps: list[Lamp] = []
        build, dado = ROOMS[hall]
        parts = shell(self.kit, dado) + build(self.kit, self.lamps) + sconces(self.kit, self.lamps)
        # the frame of the field belongs to every hall
        parts.append((window3d.frame(), self.kit.metal))
        if more is not None:
            more(self.kit)
        self.items = [(mesh.Mesh(ctx, data), material) for data, material in together(parts)]
        self.moving = {name: [(mesh.Mesh(ctx, data), material) for data, material in own] for name, own in self.kit.moving.items()}
        self.rest = {name: np.stack(places).astype(F32) for name, places in self.kit.rest.items() if places}
        self.shining = [(m, m.emissive_strength) for key, m in self.kit.made.items() if key[0] in SHINE]
        self.crystals = [(mesh.Mesh(ctx, cut.mesh()), np.stack(places), Material("a crystal of ice", base_color=(150, 222, 246), alpha_mode="blend", refraction=1.31,
                                                                                 thickness=0.30, roughness=0.05, rim=(190, 240, 255), rim_strength=0.35, rim_power=2.0)) for cut, places in self.kit.crystals]
        self.water = self.kit.made.get(("water",))
        self.glasses = [at(x, 0, z) for x, z in self.kit.glasses]
        self.sand = [mesh.Mesh(ctx, sand(i / RUNS)) for i in range(RUNS + 1)] if self.glasses else []
        self.glow = Material("glowing sand", base_color=(255, 178, 92), roughness=0.8, emissive=(255, 142, 52), emissive_strength=2.6)

    @property
    def shapes(self) -> list:
        return [*(i[0] for i in self.items), *(p[0] for own in self.moving.values() for p in own), *(c[0] for c in self.crystals), *self.sand]

    def draw(self, r, left: float = 0.55, places=None, power: float = 1.0, tick: float = 0.0, flow: float = 0.0) -> None:
        """``left``: how much sand is still above, where there are hourglasses, and ``tick`` (0-1) how much brighter it is for a moment.
        ``places``: where whatever can move is just now (name -> N x 4 x 4), if it isn't where it belongs. ``power``: the lamps'. ``flow``:
        how far the water has drifted, where there is any (in pictures of it)."""
        for material, strength in self.shining:
            material.emissive_strength = strength * power
        self.glow.emissive_strength = 2.6 * (1.0 + 0.8 * tick)
        if self.water is not None:
            self.water.uv_shift = (flow, 0.4 * flow)
        for shape, material in self.items:
            r.draw(shape, material)
        for name, own in self.moving.items():
            at_ = self.rest.get(name) if places is None or name not in places else places[name]
            if at_ is None or len(at_) == 0:
                continue
            for shape, material in own:
                r.draw_instanced(shape, material, at_)
        for shape, places, material in self.crystals:
            r.draw_instanced(shape, material, places)
        if self.sand:
            shape = self.sand[math.ceil(min(max(left, 0.0), 1.0) * RUNS)]
            for m in self.glasses:
                r.draw(shape, self.glow, m)

    def lights(self, aspect: float = 16 / 9, k: float = 1.0) -> list:
        """The hall's lamps, those that stand together as one, ``k`` as bright as usual. The far ones are left out where the picture is
        too narrow for them."""
        colour, power = self.look.lamp
        out = []
        for group in _near([p for p in self.lamps if not p.far or aspect > 2.0]):
            total = sum(p.power for p in group)
            where = np.average([p.at for p in group], axis=0, weights=[p.power for p in group])
            out.append(PointLight(tuple(where + (0.0, 0.10, 0.06)), colour, 3.45 * power * total * k, 6.0, soft=0.30, haze=1.0, seen=True))
        return out

    def release(self) -> None:
        for shape in self.shapes:
            shape.release()
        self.kit.release()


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
