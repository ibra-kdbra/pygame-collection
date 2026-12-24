"""Skyline Stack's tower in 3D: a floor of any size, cut anywhere, the lifters that carry it and the gardens on its ledges.

A floor is the game's slab exactly: as wide, as deep and ``rules.SLAB_H`` tall, with nothing standing out past its edge.
Its windows sit on a grid that belongs to the floor as it was first carried in, so a cut goes through them where it falls,
and shows what was behind.

The game's z runs away from the player, the engine's towards them: ``place`` turns one into the other. Nothing here
reaches OpenGL until it is first drawn, so floors can be made on another thread.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from . import surfaces3d as sf
from .rules import SLAB_H

F32 = np.float32
LEDGE = 0.115                                        # how tall the coloured band is that a floor ends in, at the top
FOOT = 0.045                                         # the slab it stands on
SET_BACK = 0.045                                     # how far the glass stands behind the edge
BORDER = 0.075                                       # the coloured edge of its roof
STRIP = 0.03                                         # the strip of light under the band
SIDES = {"+x": (0, 1), "-x": (0, -1), "+z": (1, 1), "-z": (1, -1)}
PARTS = ("glass", "band", "frame", "light", "deck", "open")


def place(centre, y: float = 0.0) -> tuple:
    """Where a place of the game's (x, z) is in the engine's world."""
    return (centre[0], y, -centre[1])


def side_of(axis: int, side: int) -> str:
    """The wall that faces along one of the game's axes, by the name it has here."""
    return ("+x" if side > 0 else "-x") if axis == 0 else ("-z" if side > 0 else "+z")


@dataclass(frozen=True)
class Plan:
    """What a floor looks like from above: its size, how far its middle is from the middle of the floor it was cut from, and
    which of its walls are cuts."""

    w: float
    d: float
    dx: float = 0.0
    dz: float = 0.0
    cuts: tuple = ()
    seed: int = 0


def _quad(corners, uv, normal) -> mesh.MeshData:
    """Four corners, counter-clockwise as seen from outside, beginning at the lower left."""
    return mesh.MeshData(F32(corners), np.tile(F32([normal]), (4, 1)), F32(uv), np.uint32([0, 1, 2, 0, 2, 3]))


def _wall(side: str, w: float, d: float, back: float, u0: float, u1: float, y0: float, y1: float):
    """The corners of a piece of one wall: ``u`` runs along it from its left end as seen from outside, in units."""
    axis, sign = SIDES[side]
    at = (w if axis == 0 else d) / 2 - back
    long = (d if axis == 0 else w) / 2
    if axis == 0:
        p = lambda u, y: (sign * at, y, sign * (long - u))  # noqa: E731
        n = (sign, 0, 0)
    else:
        p = lambda u, y: (sign * (u - long), y, sign * at)  # noqa: E731
        n = (0, 0, sign)
    return [p(u0, y0), p(u1, y0), p(u1, y1), p(u0, y1)], n


def _slab(q: Quads, w: float, d: float, y0: float, y1: float, sides=tuple(SIDES), under: bool = True) -> None:
    """The four sides and the underside of a flat block."""
    for s in sides:
        long = d if SIDES[s][0] == 0 else w
        c, n = _wall(s, w, d, 0.0, 0.0, long, y0, y1)
        q.add(c, n, [(0, 1), (long, 1), (long, 0), (0, 0)])
    if under:
        q.add([(-w / 2, y0, -d / 2), (w / 2, y0, -d / 2), (w / 2, y0, d / 2), (-w / 2, y0, d / 2)], (0, -1, 0), [(0, 0), (w, 0), (w, d), (0, d)])


def _border(q: Quads, w: float, d: float, y: float, wide: float) -> None:
    """The border round a roof, seen from above."""
    x, z, i, j = w / 2, d / 2, max(w / 2 - wide, 0.0), max(d / 2 - wide, 0.0)
    q.add([[(a, y, e), (c, y, e), (c, y, b), (a, y, b)] for a, b, c, e in ((-x, j, x, z), (-x, -z, x, -j), (-x, -j, -i, j), (i, -j, x, j))], (0, 1, 0))


class Quads:
    """Flat four-cornered pieces, gathered and then joined in one go: a floor is made while the game runs."""

    FLAT = F32([(0, 1), (1, 1), (1, 0), (0, 0)])

    def __init__(self):
        self.corners, self.uvs, self.normals = [], [], []

    def add(self, corners, normal, uv=FLAT) -> None:
        """One quad (4 x 3) or many (N x 4 x 3) that face the same way, or each its own way (N x 3)."""
        c = np.asarray(corners, F32).reshape(-1, 4, 3)
        self.corners.append(c)
        self.uvs.append(np.broadcast_to(np.asarray(uv, F32), (len(c), 4, 2)))
        self.normals.append(np.broadcast_to(np.asarray(normal, F32).reshape(-1, 1, 3), (len(c), 4, 3)))

    def block(self, w: float, h: float, d: float, at) -> None:
        """An upright post round ``at``: its four sides."""
        x, y, z = w / 2, h / 2, d / 2
        self.add(F32([[(x, -y, z), (x, -y, -z), (x, y, -z), (x, y, z)], [(-x, -y, -z), (-x, -y, z), (-x, y, z), (-x, y, -z)],
                      [(-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)], [(x, -y, -z), (-x, -y, -z), (-x, y, -z), (x, y, -z)]]) + F32(at),
                 [(1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1)])

    def mesh(self):
        if not self.corners:
            return None
        pos = np.concatenate(self.corners).reshape(-1, 3)
        idx = np.arange(0, len(pos), 4, dtype=np.uint32)[:, None] + np.uint32([0, 1, 2, 0, 2, 3])
        return mesh.MeshData(pos, np.concatenate(self.normals).reshape(-1, 3), np.concatenate(self.uvs).reshape(-1, 2), idx)


def storey(plan: Plan) -> dict:
    """The meshes of one floor (``PARTS``), standing on y = 0 round its own middle."""
    w, d = plan.w, plan.d
    out = {k: Quads() for k in PARTS}
    top = SLAB_H - LEDGE
    rng = np.random.default_rng(plan.seed)
    row, shift = int(rng.integers(sf.ROOMS[1])), int(rng.integers(sf.ROOMS[0]))
    closed = [s for s in SIDES if s not in plan.cuts]
    wide = 2 * sf.BAY * sf.ROOMS[0]                                      # how much wall the picture of the rooms covers
    for s in closed:
        axis, sign = SIDES[s]
        long = d if axis == 0 else w
        # where the left end of this wall lies on the grid of windows it was made with
        middle = (-plan.dz if axis == 0 else plan.dx) * sign
        start = middle - long / 2 + shift * 2 * sf.BAY + (4 if axis else 0) * sf.BAY
        c, n = _wall(s, w, d, SET_BACK, SET_BACK, long - SET_BACK, FOOT, top)
        a, b = (start + SET_BACK) / wide, (start + long - SET_BACK) / wide
        if s in ("+x", "-x"):                                            # its right-hand end is the far one: the rooms are mirrored
            a, b = 1 - a, 1 - b
        r = (row + (3 if axis else 0)) % sf.ROOMS[1]
        v0, v1 = (r + 1 - 0.004) / sf.ROOMS[1], (r + 0.004) / sf.ROOMS[1]
        out["glass"].add(c, n, [(a, v0), (b, v0), (b, v1), (a, v1)])
        # the bars between the windows, out to the edge, and a sturdier one at each corner
        k = np.arange(math.ceil((start + 0.07) / sf.BAY), math.floor((start + long - 0.07) / sf.BAY) + 1)
        if len(k):
            _bars(out["frame"], s, w, d, k * sf.BAY - start, np.where(k % 2, 0.016, 0.026), FOOT, top - STRIP, SET_BACK, 0.008)
        c, n = _wall(s, w, d, 0.004, 0.004, long - 0.004, top - STRIP, top)
        out["light"].add(c, n)
        c, n = _wall(s, w, d, SET_BACK, SET_BACK, long - SET_BACK, FOOT + 0.16, FOOT + 0.168)     # a rail across the glass
        out["frame"].add(np.asarray(c) + np.asarray(n) * 0.006, n)
    for sx in (-1, 1):
        for sz in (-1, 1):
            out["frame"].block(0.05, top - STRIP - FOOT, 0.05, (sx * (w / 2 - 0.026), (top - STRIP + FOOT) / 2, sz * (d / 2 - 0.026)))
    _slab(out["frame"], w, d, 0.0, FOOT, closed)
    _slab(out["band"], w, d, top, SLAB_H, closed)
    _border(out["band"], w, d, SLAB_H, BORDER)
    i, j = max(w / 2 - BORDER, 0.0), max(d / 2 - BORDER, 0.0)
    if i and j:
        at = lambda x, z: ((x + plan.dx) / 2, (z + plan.dz) / 2)  # noqa: E731
        out["deck"].add([(-i, SLAB_H, j), (i, SLAB_H, j), (i, SLAB_H, -j), (-i, SLAB_H, -j)], (0, 1, 0), [at(-i, j), at(i, j), at(i, -j), at(-i, -j)])
    for s in plan.cuts:                                                  # a cut runs from the foot to the roof
        axis, sign = SIDES[s]
        long = d if axis == 0 else w
        start = (-plan.dz if axis == 0 else plan.dx) * sign - long / 2 + 2
        c, n = _wall(s, w, d, 0.0, 0.0, long, 0.0, SLAB_H)
        a, b = start / 4, (start + long) / 4
        if s in ("+x", "-x"):
            a, b = 1 - a, 1 - b
        out["open"].add(c, n, [(a, 1), (b, 1), (b, 0), (a, 0)])
    return {k: q.mesh() for k, q in out.items() if q.corners}


def _bars(q: Quads, side: str, w: float, d: float, u, thick, y0: float, y1: float, deep: float, gap: float) -> None:
    """Upright bars on a wall, one at each ``u``: their fronts and their two sides, ``gap`` short of the edge."""
    one = np.zeros_like(u)
    c, n = _wall(side, w, d, gap, u - thick / 2, u + thick / 2, y0, y1)
    c = np.stack([np.stack([np.broadcast_to(v, u.shape) for v in p], axis=-1) for p in c], axis=1).astype(F32)
    n = np.asarray(n, F32)
    along = (c[:, 1] - c[:, 0]) / F32(thick + one)[:, None]
    inner = c - n * (deep - gap)
    q.add(c, n)
    q.add(np.stack([inner[:, 0], c[:, 0], c[:, 3], inner[:, 3]], axis=1), -along)
    q.add(np.stack([c[:, 1], inner[:, 1], inner[:, 2], c[:, 2]], axis=1), along)


# ---------------------------------------------------------------------------- what carries a floor in
LIFT_AT = 0.36                                       # how far in from each corner a lifter holds on
LIFT_UP = 0.3                                        # and how high above the roof it hangs


def lifter() -> dict:
    """One of the four machines that carry a floor: a hub with a fan in a ring on either side, and a leg down to the roof."""
    body, trim, lamp = [], [], []
    hub = [(-0.05, 0.03, 0.03), (-0.035, 0.07, 0.07), (0.03, 0.075, 0.075), (0.055, 0.045, 0.045), (0.06, 0.012, 0.012)]
    body.append(mesh.tube(hub, 16))
    for s in (-1, 1):
        body.append(mesh.torus(0.115, 0.017, 32, 8).transformed(m3.translate(s * 0.17, 0.012, 0)))
        trim.append(mesh.box(0.1, 0.018, 0.03).transformed(m3.translate(s * 0.08, 0.01, 0)))
        trim.append(mesh.tube([(-0.012, 0.022, 0.022), (0.026, 0.018, 0.018), (0.034, 0.006, 0.006)], 10).transformed(m3.translate(s * 0.17, 0.012, 0)))
        trim.append(mesh.box(0.2, 0.01, 0.014).transformed(m3.translate(s * 0.17, -0.006, 0)))
        lamp.append(mesh.sphere(0.014, 8, 6).transformed(m3.translate(s * 0.296, 0.012, 0)))
    trim.append(mesh.tube([(-LIFT_UP, 0.05, 0.05), (-LIFT_UP + 0.02, 0.05, 0.05), (-LIFT_UP + 0.03, 0.016, 0.016), (-0.04, 0.013, 0.013)], 10))
    lamp.append(mesh.tube([(-0.066, 0.024, 0.024), (-0.05, 0.03, 0.03)], 12))
    return {"body": mesh.merge(body), "trim": mesh.merge(trim), "lamp": mesh.merge(lamp)}


def fan() -> mesh.MeshData:
    """The two spinning discs of a lifter, seen from above."""
    out = []
    for s in (-1, 1):
        x = s * 0.17
        out.append(_quad([(x - 0.11, 0.022, 0.11), (x + 0.11, 0.022, 0.11), (x + 0.11, 0.022, -0.11), (x - 0.11, 0.022, -0.11)], [(0, 1), (1, 1), (1, 0), (0, 0)], (0, 1, 0)))
    return mesh.merge(out)


def lifters(w: float, d: float) -> list:
    """Where the four lifters of a floor of this size hold it, from the middle of its foot: (x, y, z, turn)."""
    x, z = max(w / 2 - LIFT_AT, w * 0.25), max(d / 2 - LIFT_AT, d * 0.25)
    return [(sx * x, SLAB_H + LIFT_UP, sz * z, math.pi / 4 * (1 if sx * sz > 0 else -1)) for sx in (-1, 1) for sz in (-1, 1)]


# ---------------------------------------------------------------------------- the gardens
def shrub(seed: int = 0, leaves: int = 110, tall: float = 1.0, leaf: float = 0.13) -> mesh.MeshData:
    """A round little bush of single leaves, one unit across: darker inside and below. ``leaf``: how long each is."""
    rng = np.random.default_rng(seed)
    way = rng.normal(0, 1, (leaves, 3))
    way[:, 1] = np.abs(way[:, 1]) * 0.9 - 0.12
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    lump = 0.8 + 0.2 * np.sin(way[:, 0] * 5 + seed) * np.cos(way[:, 2] * 4)
    at = way * (rng.uniform(0.72, 1.0, leaves) * lump * 0.42)[:, None] * (1, tall, 1) + (0, 0.16, 0)
    side = np.cross(way, rng.normal(0, 1, (leaves, 3)))
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    tip = np.cross(side, way) + way * 0.5
    tip /= np.linalg.norm(tip, axis=1, keepdims=True)
    s = leaf * rng.uniform(0.75, 1.3, leaves)[:, None]
    pos = np.stack([at - tip * s, at + side * s * 0.62, at + tip * s, at - side * s * 0.62], axis=1).reshape(-1, 3)
    normal = np.repeat(way * 0.8 + (0, 0.35, 0), 4, axis=0)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    base = np.arange(leaves)[:, None] * 4
    idx = np.concatenate([base + (0, 1, 2), base + (0, 2, 3)], axis=1)
    kind = np.repeat(rng.random(leaves), 4)
    uv = np.stack([kind, np.tile([1.0, 0.5, 0.0, 0.5], leaves)], axis=1)
    shade = np.repeat(0.6 + 0.7 * np.clip(at[:, 1] / (0.5 * tall), 0, 1), 4)
    return mesh.MeshData(F32(pos), F32(normal), F32(uv), np.uint32(idx)).shaded(F32(shade))


def ledges(below, above) -> list:
    """The strips of a floor's roof that the next floor leaves open: (x0, z0, x1, z1) in the engine's world. Each floor is
    (centre, size) as the game has it."""
    (c, s), (e, t) = below, above
    x0, x1, z0, z1 = c[0] - s[0] / 2, c[0] + s[0] / 2, -c[1] - s[1] / 2, -c[1] + s[1] / 2
    a0, a1, b0, b1 = e[0] - t[0] / 2, e[0] + t[0] / 2, -e[1] - t[1] / 2, -e[1] + t[1] / 2
    out = [(x0, z0, a0, z1), (a1, z0, x1, z1), (max(x0, a0), z0, min(x1, a1), b0), (max(x0, a0), b1, min(x1, a1), z1)]
    return [r for r in out if r[2] - r[0] > 0.09 and r[3] - r[1] > 0.09]


def garden(strips, y: float, seed: int = 0) -> list:
    """Bushes for the ledges of one floor: (x, y, z, size, turn, which kind), so placed that nothing hangs over an edge."""
    rng = np.random.default_rng(seed)
    out = []
    for x0, z0, x1, z1 in strips:
        across = min(x1 - x0, z1 - z0)
        size = min(0.3, (across - BORDER * 0.6) * 1.0)
        if size < 0.06:
            continue
        long_x = x1 - x0 > z1 - z0
        a, b = (x0, x1) if long_x else (z0, z1)
        n = max(1, int((b - a - 0.1) / (size * 0.62)))
        rows = max(1, int(across / (size * 0.95)))
        for row in range(rows):
            middle = ((row + 0.5) / rows - 0.5) * (across - 0.04)
            for u in np.linspace(a + size / 2 + 0.03, b - size / 2 - 0.03, n) if n > 1 else [(a + b) / 2]:
                if rng.random() < 0.12 + 0.25 * (row > 0):
                    continue
                k = size * rng.uniform(0.68, 1.0)
                off = float(np.clip(middle + rng.uniform(-0.06, 0.06), -(across - k) / 2 + 0.01, (across - k) / 2 - 0.01))
                x, z = (u, (z0 + z1) / 2 + off) if long_x else ((x0 + x1) / 2 + off, u)
                out.append((float(x), y, float(z), float(k), float(rng.uniform(0, math.tau)), int(rng.integers(3))))
    return out
