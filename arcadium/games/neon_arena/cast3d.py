"""Neon Arena's cast in 3D: everything that moves is a piece of a neon sign.

An enemy is a glass tube, bent into the shape it always had and filled with a gas that glows in its colour, on a bit of steel.
The shapes, sizes and colours are the classic game's (``art.py``), to the pixel: what looks the same must hit the same. The
ship is a white tube on polished aluminium, shots are sparks, and gems are lime glass.

Everything is drawn in many copies at once. ``Cast`` collects one frame's copies and hands them to the renderer, and tells the
floor's light map (``GroundLight``) how each of them shines. A shape lies in the x-z plane with its nose along +x, as the
game's angle 0 has it.
"""

from __future__ import annotations

import functools
import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.material import Material, srgb_to_linear
from . import art, motion3d
from .net3d import METRE, place

F32 = np.float32
RIDE = 0.34                                          # how high above the net everything flies, in metres
SIZE = {"c": 13.0 / METRE, "w": 14.0 / METRE, "s": 19.0 / METRE, "m": 10.0 / METRE, "n": 14.0 / METRE, "h": 26.0 / METRE}
BODY = 7.0 / METRE                                   # one link of the snake
WELL_HP = 14                                         # bulbs round a gravity well: one for every hit it still takes
TUBE = 0.052                                         # the glass's radius
# what each gas looks like lit. The classic colours, a little deeper: light this strong bleaches in the lens
GAS = {"c": (28, 108, 255), "w": (136, 44, 255), "s": (22, 240, 96), "m": (22, 240, 96), "n": (255, 108, 12), "h": (255, 28, 128)}
SHIP, SHOT, GEM = (226, 242, 255), (255, 206, 104), (150, 255, 60)
POWER = {"c": 1.25, "w": 1.35, "s": 0.95, "m": 1.0, "n": 1.1, "h": 1.25}           # how strongly, so that all look alike


def lin(rgb, k: float = 1.0) -> np.ndarray:
    return np.array([srgb_to_linear(c) * k for c in rgb[:3]], F32)


def hot(colour, k=1.0) -> np.ndarray:
    """The thread of gas in the middle of a lit tube: so bright that it is nearly white."""
    return (lin(colour, 6.5) + 0.35) * k


def tinted(colour, k=1.0) -> np.ndarray:
    """And the glass round it, which has the colour."""
    return lin(colour, 2.6) * k


DEAD = np.array((0.012, 0.013, 0.016), F32)          # a tube without its gas


def tube_materials() -> tuple:
    """(gas, glass). What they give off comes as the tints of the copies."""
    gas = Material("gas", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False)
    skin = Material("glass", base_color=(255, 255, 255), alpha=0.5, roughness=0.08, alpha_mode="blend", emissive=(255, 255, 255), rim=(255, 255, 255), rim_strength=0.5,
                    rim_power=2.0, casts_shadow=False)
    return gas, skin


_SPILL = {k: lin(c, 16.0) for k, c in GAS.items()}                         # and what of it lands on the floor


# ---------------------------------------------------------------------------- bending glass
def rounded(points, radius: float, steps: int = 4, closed: bool = True) -> np.ndarray:
    """A path with its corners bent round, as glass has to be. ``radius`` is how far from the corner the bend begins."""
    p = [np.asarray(q, np.float64) for q in points]
    out, n = [], len(p)
    for i in range(n):
        if not closed and i in (0, n - 1):
            out.append(p[i])
            continue
        a, b, c = p[i - 1], p[i], p[(i + 1) % n]
        u, v = a - b, c - b
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        s, e = b + u * min(radius / lu, 0.45), b + v * min(radius / lv, 0.45)
        for k in range(steps + 1):
            t = k / steps
            out.append((1 - t) ** 2 * s + 2 * t * (1 - t) * b + t * t * e)
    return np.array(out)


def flat(points, scale: float = 1.0, y=0.0) -> list:
    """The classic drawing's points (x, y down) as points in the x-z plane."""
    ys = np.broadcast_to(y, (len(points),))
    return [(px * scale, h, py * scale) for (px, py), h in zip(points, ys, strict=True)]


def glass(paths, radius: float = TUBE, sides: int = 10) -> tuple:
    """(gas, glass) for one or more bent tubes: each a path, or (path, closed)."""
    gas, skin = [], []
    for q in paths:
        path, closed = q if isinstance(q, tuple) else (q, True)
        gas.append(mesh.sweep(path, radius * 0.4, sides=max(6, sides - 2), closed=closed))
        skin.append(mesh.sweep(path, radius, sides=sides, closed=closed))
    return mesh.merge(gas), mesh.merge(skin)


def turned(part, m):
    return part.transformed(m)


def rod(a, b, radius: float = 0.012, sides: int = 6):
    return mesh.sweep([a, b], radius, sides=sides)


# ---------------------------------------------------------------------------- the shapes, each as (gas, glass, steel)
def chaser() -> tuple:
    """A diamond with a smaller one held up inside it, so that it has a point to lead with from any side."""
    r = SIZE["c"]
    outer = rounded(flat(art._DIAMOND, r * 0.95), 0.05)
    inner = rounded(flat(art._DIAMOND, r * 0.42, 0.13), 0.03)
    gas, skin = glass([outer])
    g2, s2 = glass([inner], TUBE * 0.62)
    steel = [rod((px * r * 0.86, -0.01, py * r * 0.86), (px * r * 0.42, 0.12, py * r * 0.42)) for px, py in art._DIAMOND]
    keel = mesh.tube([(-0.075, 0.03, 0.02), (-0.045, r * 0.72, r * 0.46)], sides=4)
    return mesh.merge([gas, g2]), mesh.merge([skin, s2]), mesh.merge([*steel, keel])


def wanderer() -> tuple:
    """A pinwheel, its blades pitched like a fan's."""
    r = SIZE["w"]
    lift = [0.0, 0.10, -0.08] * 4
    path = rounded(flat(art._PINWHEEL, r, np.array(lift)), 0.045)
    gas, skin = glass([path])
    hub = mesh.sphere(0.07, segments=14, rings=8)
    spokes = [rod((0, 0, 0), (px * r * 0.62, (h - 0.02) * 0.6, py * r * 0.62), 0.014) for (px, py), h in zip(art._PINWHEEL, lift, strict=True) if math.hypot(px, py) > 0.9]
    return gas, skin, mesh.merge([hub, *spokes])


def _square(half: float, y: float, corner: float) -> np.ndarray:
    return rounded([(-half, y, -half), (half, y, -half), (half, y, half), (-half, y, half)], corner)


def splitter() -> tuple:
    """A cage of two square tubes, one over the other, with posts at its corners."""
    h = SIZE["s"] * 0.8
    gas, skin = glass([_square(h, 0.10, 0.09), _square(h, -0.12, 0.09)], TUBE * 1.1)
    k = h - 0.035
    posts = [rod((sx * k, -0.12, sz * k), (sx * k, 0.10, sz * k), 0.022) for sx in (-1, 1) for sz in (-1, 1)]
    cross = [rod((-k, -0.13, -k), (k, -0.13, k), 0.014), rod((-k, -0.13, k), (k, -0.13, -k), 0.014)]
    return gas, skin, mesh.merge(posts + cross)


def splitter_core() -> tuple:
    """The small square that turns the other way inside it."""
    gas, skin = glass([_square(SIZE["s"] * 0.40, 0.02, 0.05)], TUBE * 0.7)
    return gas, skin, None


def mini() -> tuple:
    h = SIZE["m"] * 0.8
    gas, skin = glass([_square(h, 0.0, 0.05)], TUBE * 0.95)
    return gas, skin, mesh.merge([rod((-h, -0.03, 0), (h, -0.03, 0), 0.014), rod((0, -0.03, -h), (0, -0.03, h), 0.014)])


def snake_head() -> tuple:
    """A six-sided tube round a steel plate, with one eye that looks where it goes."""
    r = SIZE["n"]
    hexagon = [(math.cos(k * math.pi / 3) * r, 0.03, math.sin(k * math.pi / 3) * r) for k in range(6)]
    gas, skin = glass([rounded(hexagon, 0.06)])
    plate = mesh.tube([(-0.10, r * 0.55, r * 0.55), (-0.02, r * 0.86, r * 0.86), (0.02, r * 0.80, r * 0.80)], sides=6)
    return gas, skin, plate


def snake_link() -> tuple:
    """One link of its body: a steel shell that shots glance off, with a thin ring of light round it."""
    r = BODY
    a = np.linspace(0, math.tau, 18, endpoint=False)
    band = np.stack([np.cos(a) * r * 0.98, np.full(18, -0.02), np.sin(a) * r * 0.98], axis=1)
    gas, skin = glass([band], TUBE * 0.55, sides=8)
    shell = mesh.tube([(-0.09, r * 0.5, r * 0.5), (-0.03, r * 0.92, r * 0.92), (0.05, r * 0.80, r * 0.80), (0.10, r * 0.48, r * 0.48), (0.12, r * 0.12, r * 0.12)], sides=14)
    return gas, skin, shell


def well() -> tuple:
    """The ring round a gravity well."""
    r = SIZE["h"]
    a = np.linspace(0, math.tau, 48, endpoint=False)
    ring = np.stack([np.cos(a) * r, np.zeros(48), np.sin(a) * r], axis=1)
    gas, skin = glass([ring], TUBE * 1.35, sides=12)
    return gas, skin, None


def well_arc() -> tuple:
    """A third of a turn of thin tube with its ends capped: two of these sets turn round the ring, each its own way."""
    a = np.linspace(0, 1.1, 20)
    parts = [(np.stack([np.cos(a + q * 2.1), np.zeros(20), np.sin(a + q * 2.1)], axis=1), False) for q in range(3)]
    gas, skin = glass(parts, TUBE * 0.62, sides=8)
    return gas, skin, None


HULL = [(x * 1.5 / METRE, y * 1.5 / METRE) for x, y in art.PLAYER_SHAPE]
CLAWS = [[(x * 1.5 / METRE, y * 1.5 / METRE) for x, y in claw] for claw in art._CLAW]


def ship() -> tuple:
    """The ship: the classic arrow and its two claws as one white tube each, on a hull of polished aluminium."""
    edge = rounded(flat(HULL, 1.0, 0.03), 0.05)
    claws = [(rounded(flat(c, 1.0, 0.03), 0.05, closed=False), False) for c in CLAWS]
    gas, skin = glass([edge, *claws], TUBE * 0.85)
    faces, side = mesh.extrude([(x * 0.90, -z * 0.86) for x, z in HULL], depth=0.12, bevel=0.03)
    lie = m3.translate(0.0, -0.09, 0.0) @ m3.rotate_x(-math.pi / 2)          # the board's face turned upwards
    ridge = mesh.loft([[(0.46, 0.0, 0.0), (0.44, 0.02, -0.01), (0.44, 0.02, 0.01)], [(0.10, 0.03, -0.09), (0.10, 0.12, 0.0), (0.10, 0.03, 0.09)],
                       [(-0.13, 0.03, -0.05), (-0.13, 0.08, 0.0), (-0.13, 0.03, 0.05)]])
    arms = [rod((0.20, -0.01, s * 0.12), (CLAWS[0][1][0] - 0.02, 0.01, s * CLAWS[0][1][1] * 0.98), 0.02) for s in (-1, 1)]
    return gas, skin, mesh.merge([faces.transformed(lie), side.transformed(lie), ridge, *arms])


def gem():
    """A cut stone, twice as tall as it is wide in the classic drawing: here it spins, so it glints."""
    r, h = 0.115, 0.15
    ring = [(math.cos(k * math.pi / 2) * r, 0.0, math.sin(k * math.pi / 2) * r) for k in range(4)]
    pos, tri = [], []
    for k in range(4):
        a, b = ring[k], ring[(k + 1) % 4]
        for tip, order in (((0, h, 0), (0, 2, 1)), ((0, -h, 0), (0, 1, 2))):
            corner = [a, b, tip]
            base = len(pos)
            pos += [corner[i] for i in order]
            tri += [base, base + 1, base + 2]
    pos, tri = np.array(pos, F32), np.array(tri, np.uint32)
    side = np.repeat(np.arange(8) // 2, 3)           # each side of the stone shines a little differently: see ``FACETS``
    return mesh.MeshData(pos, mesh.flat_normals(pos, tri), np.stack([(side + 0.5) / 4, np.full(24, 0.5)], axis=1), tri)


FACETS = (255, 120, 190, 84)


def shard():
    """A splinter of a tube: a piece of its wall."""
    a = np.linspace(-0.7, 0.7, 5)
    top = np.stack([np.full(5, 0.06), np.cos(a) * TUBE, np.sin(a) * TUBE], axis=1)
    bottom = np.stack([-0.06 + 0.05 * np.sin(a * 2.3), np.cos(a) * TUBE, np.sin(a) * TUBE], axis=1)
    pos = np.concatenate([top, bottom]).astype(F32)
    tri = []
    for i in range(4):
        tri += [i, i + 5, i + 1, i + 1, i + 5, i + 6]
    nor = np.concatenate([np.stack([np.zeros(5), np.cos(a), np.sin(a)], axis=1)] * 2).astype(F32)
    return mesh.MeshData(pos, nor, None, np.array(tri, np.uint32))


@functools.lru_cache(maxsize=1)
def shapes() -> dict:
    """Every shape's parts, made once."""
    return {"c": chaser(), "w": wanderer(), "s": splitter(), "core": splitter_core(), "m": mini(), "n": snake_head(), "link": snake_link(),
            "h": well(), "arc": well_arc(), "ship": ship()}


# ---------------------------------------------------------------------------- one frame's copies
def placed(x, y, z, angle=0.0, scale=1.0, tilt=0.0, roll=0.0) -> np.ndarray:
    """N matrices: at (x, y, z), turned by the game's ``angle`` (clockwise seen from above, as its y runs down), leaning
    forwards by ``tilt`` and sideways by ``roll``."""
    x, y, z, angle, scale, tilt, roll = np.broadcast_arrays(*(np.atleast_1d(np.asarray(v, np.float64)) for v in (x, y, z, angle, scale, tilt, roll)))
    m = np.zeros((len(x), 4, 4), F32)
    ca, sa, ct, st, cr, sr = np.cos(angle), np.sin(angle), np.cos(tilt), np.sin(tilt), np.cos(roll), np.sin(roll)
    # nose, up and right wing after leaning, then turned round y so that +x points along (cos, sin) in x-z
    nose = np.stack([ct, -st, np.zeros_like(ct)], axis=1)
    wing = np.stack([st * sr, ct * sr, cr], axis=1)
    top = np.cross(wing, nose)
    for k, v in enumerate((nose, top, wing)):
        m[:, 0, k] = (v[:, 0] * ca - v[:, 2] * sa) * scale
        m[:, 1, k] = v[:, 1] * scale
        m[:, 2, k] = (v[:, 0] * sa + v[:, 2] * ca) * scale
    m[:, 0, 3], m[:, 1, 3], m[:, 2, 3], m[:, 3, 3] = x, y, z, 1.0
    return m


def _hit(e) -> float:
    """How white an enemy still is from the last hit."""
    return min(1.0, e.flash * 8.0)


class Cast:
    """The shapes and materials, and what of them is seen this frame."""

    def __init__(self, ctx):
        self.parts = {}
        for key, (gas, skin, steel) in shapes().items():
            self.parts[key] = (mesh.Mesh(ctx, gas), mesh.Mesh(ctx, skin), mesh.Mesh(ctx, steel) if steel is not None else None)
        self.ball = mesh.Mesh(ctx, mesh.sphere(1.0, segments=32, rings=18))
        self.bulb = mesh.Mesh(ctx, mesh.sphere(1.0, segments=10, rings=6))
        self.gem = mesh.Mesh(ctx, gem())
        self.shard = mesh.Mesh(ctx, shard())
        self.bolt = mesh.Mesh(ctx, mesh.tube([(-0.5, 0.25, 0.25), (-0.36, 0.8, 0.8), (0.1, 1.0, 1.0), (0.42, 0.7, 0.7), (0.5, 0.2, 0.2)], sides=8).transformed(m3.rotate_z(-math.pi / 2)))
        self.gas, self.skin = tube_materials()
        self.steel = Material("steel", base_color=(176, 180, 192), metallic=0.75, roughness=0.42)
        self.hull = Material("aluminium", base_color=(150, 156, 168), metallic=1.0, roughness=0.3)
        self.black = Material("nothing", base_color=(0, 0, 0), roughness=1.0, rim=(255, 62, 150), rim_strength=4.0, rim_power=6.0, casts_shadow=False)
        sides = np.array([[(v, v, v, 255) for v in FACETS]], np.uint8)
        self.lime = Material("gem", base_color=(120, 255, 40), roughness=0.08, emissive=(255, 255, 255), casts_shadow=False,
                             emissive_tex=textures.Later(ctx, sides, nearest=True, bleed=False))
        self.splinter = Material("splinter", base_color=(230, 240, 255), alpha=0.35, roughness=0.05, alpha_mode="blend", rim=(255, 255, 255), rim_strength=1.4,
                                 rim_power=1.2, double_sided=True, casts_shadow=False)
        self.body, self.calm = None, False
        self.made = [*(m for parts in self.parts.values() for m in parts if m is not None), self.ball, self.bulb, self.gem, self.shard, self.bolt, self.lime.emissive_tex]
        self.begin()

    def release(self) -> None:
        for thing in self.made:
            thing.release()

    def begin(self) -> None:
        self.copies: dict[str, list] = {}
        self.solid: dict[str, list] = {}             # and where there is steel under the glass
        self.lamps: list[tuple] = []

    def add(self, key: str, matrices, colour, lit=1.0, flash: float = 0.0, steel: bool = True) -> None:
        """Copies of a shape with a gas of ``colour`` in it, ``lit`` (one or N) from 0, a dead grey tube, to 1 and more.
        ``flash`` (0-1) turns it white: it was hit. Without ``steel`` there is only its light."""
        n = len(matrices)
        lit = np.broadcast_to(np.asarray(lit, F32).reshape(-1, 1), (n, 1))
        white = np.full(3, 7.0, F32)
        core = (hot(colour) * (1 - flash) + white * flash)[None] * lit + DEAD
        skin = (tinted(colour) * (1 - flash) + white * 0.5 * flash)[None] * lit + 0.015
        self.copies.setdefault(key, []).append((matrices, core, skin))
        if steel:
            self.solid.setdefault(key, []).append(matrices)

    def balls(self, key: str, places, radius, light) -> None:
        """Bulbs: N places (metres), one radius and one light, or N."""
        p = np.asarray(places, F32).reshape(-1, 3)
        r = np.broadcast_to(np.asarray(radius, F32), (len(p),))
        m = np.zeros((len(p), 4, 4), F32)
        m[:, 0, 0] = m[:, 1, 1] = m[:, 2, 2] = r
        m[:, :3, 3], m[:, 3, 3] = p, 1.0
        self.copies.setdefault(key, []).append((m, np.broadcast_to(np.asarray(light, F32).reshape(-1, 3), (len(p), 3)), None))

    def shine(self, places, light, reach: float = 6.0) -> None:
        """What lights the floor: lamps at N places."""
        self.lamps.append((np.asarray(places, F32).reshape(-1, 3), np.asarray(light, F32), reach))

    # ---------------------------------------------------------------- the game's state, as copies
    def pose(self, game, t: float, body=None, calm: bool = False) -> None:
        """Everything on the field as the rules have it now. Only reads ``game``.

        ``body``: what the view knows about how things move, (``motion3d.Flight``, ``motion3d.Glass``). ``calm``: nothing flickers."""
        self.body, self.calm = body, calm
        self.begin()
        for e in game.enemies:
            if not e.dead:
                getattr(self, "_pose_" + e.kind)(e, t)
        for sp in game.spawns:
            self._pose_spawn(sp, t)
        if body is not None:
            self._pose_ghosts(body[1].ghosts)
        self._pose_shots(game.bullets)
        self._pose_gems(game.geoms, t)
        if game.alive:
            self._pose_ship(game, t)

    def _held(self, e, t: float) -> tuple:
        """How big a tube is, how a hit still tips it (forwards, sideways), and how well it burns."""
        rock = (0.0, 0.0) if self.body is None or self.calm else self.body[1].rock(e)
        return (min(1.0, 0.35 + e.born * 2.0) if self.calm else motion3d.swollen(e.born)), rock, (1.0 if self.calm else motion3d.dying(e, t))

    def _pose_ghosts(self, ghosts) -> None:
        """For a moment the gas keeps the shape of a tube that is gone."""
        for key, gx, gy, angle, age in ghosts:
            x, z = place(gx, gy)
            k = age / motion3d.GLOW
            for part in (key, "core") if key == "s" else (key,):
                self.add(part, placed(x, RIDE, z, angle, 1.0 + (0.0 if self.calm else 0.45 * k)), GAS[key], POWER[key] * 0.9 * (1.0 - k) ** 2, 0.7 * (1.0 - k), steel=False)

    def _lamp(self, kind: str, x, z, k: float = 1.0, high: float = RIDE) -> None:
        self.shine([(x, high, z)], _SPILL[kind] * k, 3.7)

    def _pose_c(self, e, t) -> None:
        x, z = place(e.x, e.y)
        self.add("c", placed(x, RIDE, z, e.ang, self._held(e, t)[0]), GAS["c"], POWER["c"], _hit(e))
        self._lamp("c", x, z)

    def _pose_w(self, e, t) -> None:
        x, z = place(e.x, e.y)
        self.add("w", placed(x, RIDE, z, e.ang, self._held(e, t)[0], 0.10 * math.sin(t * 2.0 + e.a), 0.10 * math.cos(t * 2.3 + e.a)), GAS["w"], POWER["w"], _hit(e))
        self._lamp("w", x, z)

    def _pose_s(self, e, t) -> None:
        x, z = place(e.x, e.y)
        size, (tip, roll), burns = self._held(e, t)
        size *= 1.0 + 0.06 * math.sin(t * 8 + e.a)
        if e.mini:
            self.add("m", placed(x, RIDE, z, e.ang, size), GAS["m"], POWER["m"], _hit(e))
            self._lamp("m", x, z, 0.6)
            return
        self.add("s", placed(x, RIDE, z, e.ang, size, tip, roll), GAS["s"], POWER["s"] * burns, _hit(e))
        self.add("core", placed(x, RIDE, z, -e.ang * 1.5, size), GAS["s"], POWER["s"] * 0.7 * burns, _hit(e))
        # a bulb for every hit it still takes, and a dark one for every hit it has had
        self.balls("bulb", [(x + (i - 1) * 0.15, RIDE + 0.12, z) for i in range(3)], 0.042,
                   [np.full(3, 14.0) if i < e.hp else np.full(3, 0.02) for i in range(3)])
        self._lamp("s", x, z, 1.3)

    def _pose_n(self, e, t) -> None:
        x, z = place(e.x, e.y)
        n = len(e.segs)
        size, (tip, roll), burns = self._held(e, t)
        self.add("n", placed(x, RIDE, z, e.ang, size, tip, roll), GAS["n"], POWER["n"] * burns, _hit(e))
        ca, sa = math.cos(e.ang), math.sin(e.ang)
        self.balls("bulb", [(x + ca * 0.14, RIDE + 0.07, z + sa * 0.14)], 0.085, np.full(3, 11.0))
        self.balls("bulb", [(x - ca * 0.10 - sa * (i - 1) * 0.12, RIDE + 0.06, z - sa * 0.10 + ca * (i - 1) * 0.12) for i in range(3)], 0.034,
                   [hot(GAS["n"], 1.2) if i < e.hp else np.full(3, 0.02) for i in range(3)])
        self._lamp("n", x, z, 1.2)
        if not n:
            return
        p = np.array([(e.x, e.y), *((s[0], s[1]) for s in e.segs)])
        way = p[:-1] - p[1:]
        k = 1.0 - np.arange(n) / (n + 2)
        sx, sz = place(p[1:, 0], p[1:, 1])
        self.add("link", placed(sx, RIDE - 0.02, sz, np.arctan2(way[:, 1], way[:, 0]), (4 + 3 * k) / 7), GAS["n"], 0.25 + 0.35 * k)
        self.shine(np.stack([sx, np.full(n, RIDE), sz], axis=1)[::3], _SPILL["n"] * 0.35, 3.0)

    def _pose_h(self, e, t) -> None:
        x, z = place(e.x, e.y)
        r = SIZE["h"]
        ending = e.life < 3.0
        _size, (tip, roll), burns = self._held(e, t)
        k = burns * ((0.7 + 0.3 * math.cos(t * 4.0) if self.calm else 0.25 if int(t * 8) % 2 else 1.0) if ending else 1.0)
        self.balls("hole", [(x, RIDE - 0.30, z)], r * 0.90, (1, 1, 1))
        self.add("h", placed(x, RIDE - 0.12, z, 0.0, 1.0, tip * 0.4, roll * 0.4), GAS["h"], POWER["h"] * k, _hit(e))
        fade = min(1.0, e.life / 3.0)
        for far, turn, tip in ((1.42, 1.5, 0.20), (1.95, -2.5, -0.13)):
            self.add("arc", placed(x, RIDE - 0.16, z, t * turn, r * far, tip * math.sin(t * 1.3), tip * math.cos(t * 1.1)), GAS["h"], 0.5 * fade)
        a = -math.pi / 2 + np.arange(WELL_HP) * math.tau / WELL_HP
        ring = r + 7.0 / METRE
        self.balls("bulb", np.stack([x + np.cos(a) * ring, np.full(WELL_HP, RIDE + 0.02), z + np.sin(a) * ring], axis=1), 0.05,
                   np.where((np.arange(WELL_HP) < e.hp)[:, None], np.float32(13.0), np.float32(0.02)).repeat(3, axis=1))
        self._lamp("h", x, z, 2.4 * k)

    def _pose_spawn(self, sp, t) -> None:
        """Where something is about to appear: the ring closes in, and its dead tube flickers until the gas catches."""
        kind, left, total = sp[2], sp[3], sp[4]
        x, z = place(sp[0], sp[1])
        k = 1.0 - left / total
        age = total - left
        catch = 0.6 * k * k if self.calm else k * k if math.sin(t * 47.0 + sp[0]) + math.sin(t * 31.0 + sp[1]) > 0.9 - 1.8 * k else 0.0
        if not self.calm and (age < 0.04 or 0.10 < age < 0.15 or 0.19 < age < 0.25):
            catch = 0.45                             # (the starter tries: it can be heard as well)
        self.add("arc", placed(x, 0.06, z, t * 5.0, (14 + 40 * (1 - k) ** 2) / METRE), GAS[kind], 0.3 + 0.6 * k)
        self.add(kind, placed(x, RIDE, z, sp[0], 0.5 + 0.5 * k), GAS[kind], catch * POWER[kind])
        self._lamp(kind, x, z, 0.35 * k + 0.6 * catch)

    def _pose_shots(self, bullets) -> None:
        if not bullets:
            return
        b = np.array([q[:4] for q in bullets])
        x, z = place(b[:, 0], b[:, 1])
        m = placed(x, RIDE, z, np.arctan2(b[:, 3], b[:, 2]))
        m[:, :3, 0] *= 0.42
        m[:, :3, 1:3] *= 0.036
        self.copies.setdefault("bolt", []).append((m, np.broadcast_to(lin(SHOT, 15.0), (len(b), 3)), None))
        self.shine(np.stack([x, np.full(len(b), RIDE), z], axis=1), lin(SHOT, 5.0), 3.0)

    def _pose_gems(self, geoms, t) -> None:
        live = [g for g in geoms if g[4] >= 1.6 or self.calm or int(t * 14) % 2]
        if not live:
            return
        g = np.array(live)
        x, z = place(g[:, 0], g[:, 1])
        beat = np.sin(t * 8 + g[:, 5])
        size = (1.0 + 0.12 * beat) * (np.clip(g[:, 4] / 1.6, 0.0, 1.0) if self.calm else 1.0)
        m = placed(x, RIDE + 0.04 * beat, z, t * 3.0 + g[:, 5], size)
        self.copies.setdefault("gem", []).append((m, np.broadcast_to(lin(GEM, 3.6), (len(g), 3)), None))
        self.shine(np.stack([x, np.full(len(g), RIDE), z], axis=1), lin(GEM, 2.2), 2.6)

    def _pose_ship(self, game, t) -> None:
        x, z = place(game.px, game.py)
        ca, sa = math.cos(game.aim), math.sin(game.aim)
        f = self.body[0] if self.body is not None else None
        if f is None:                                # it leans into where it is going
            tilt, roll = motion3d.NOD * (game.pvx * ca + game.pvy * sa) / 400.0, motion3d.BANK * (-game.pvx * sa + game.pvy * ca) / 400.0
            push = (ca, sa) if game.moving else (0.0, 0.0)
        else:
            tilt, roll, push = f.tilt, f.roll, f.push
            x, z = x - ca * f.back, z - sa * f.back
        safe = game.shield > 0 and (0.5 if self.calm else int(t * 12) % 2 == 0)
        gas = tuple(c + (d - c) * safe for c, d in zip(SHIP, (70, 200, 255), strict=True))
        self.add("ship", placed(x, RIDE + 0.04, z, game.aim, 1.0, tilt, roll), gas, 0.9)
        self.shine([(x, RIDE + 0.1, z)], lin(SHIP, 16.0), 5.0)
        strong = min(1.0, math.hypot(*push))
        if strong > 0.12:                            # its flame, away from where it is pushed
            way = math.atan2(push[1], push[0])
            cw, sw = math.cos(way), math.sin(way)
            long = 0.12 + strong * (0.30 + (0.0 if self.calm else 0.07 * math.sin(t * 40) + 0.04 * math.sin(t * 67)))
            self._bolt(x - cw * (0.20 + long * 0.5), z - sw * (0.20 + long * 0.5), way, long, 0.03 + 0.025 * strong, (255, 150, 60), 14.0)
            self._bolt(x - cw * (0.20 + long * 0.25), z - sw * (0.20 + long * 0.25), way, long * 0.5, 0.03, (190, 220, 255), 18.0)
            self.shine([(x - cw * 0.4, RIDE, z - sw * 0.4)], lin((255, 150, 60), 7.0 * strong), 3.0)
        if f is not None and f.flare > 0.0:          # and the flash of a shot at its nose
            k = f.flare / motion3d.FLARE
            nx, nz = x + ca * 0.52, z + sa * 0.52
            self._bolt(nx, nz, game.aim, 0.42, 0.13 * k, SHOT, 22.0 * k)
            self._bolt(nx - ca * 0.03, nz - sa * 0.03, game.aim + math.pi / 2, 0.36, 0.06 * k, SHOT, 16.0 * k)
            self.shine([(nx, RIDE, nz)], lin(SHOT, 14.0 * k), 3.4)

    def _bolt(self, x: float, z: float, way: float, long: float, wide: float, colour, strong: float) -> None:
        """One streak of light, lying along ``way``."""
        m = placed(x, RIDE + 0.02, z, way)
        m[:, :3, 0] *= long
        m[:, :3, 1:3] *= wide
        self.copies.setdefault("bolt", []).append((m, lin(colour, strong)[None], None))

    def draw(self, r, ground=None) -> None:
        """Hand this frame's copies to the renderer, and their light to the floor."""
        for key, rows in self.copies.items():
            m = np.concatenate([q[0] for q in rows])
            tint = np.ones((len(m), 4), F32)
            tint[:, :3] = np.concatenate([q[1] for q in rows])
            if key == "bulb":
                r.draw_instanced(self.bulb, self.gas, m, tint)
            elif key == "hole":
                r.draw_instanced(self.ball, self.black, m)
            elif key == "gem":
                r.draw_instanced(self.gem, self.lime, m, tint)
            elif key == "bolt":
                r.draw_instanced(self.bolt, self.gas, m, tint)
            elif key == "shard":
                r.draw_instanced(self.shard, self.splinter, m, tint)
            else:
                gas, skin, steel = self.parts[key]
                r.draw_instanced(gas, self.gas, m, tint)
                tint = tint.copy()
                tint[:, :3] = np.concatenate([q[2] for q in rows])
                r.draw_instanced(skin, self.skin, m, tint)
                if steel is not None and key in self.solid:
                    r.draw_instanced(steel, self.hull if key == "ship" else self.steel, np.concatenate(self.solid[key]))
        if ground is not None:
            for places, light, reach in self.lamps:
                ground.add(places, light, reach)
