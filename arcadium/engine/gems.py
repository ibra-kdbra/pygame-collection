"""Cut stones: how a jeweller's facets lie, and the solid they enclose.

A ``Cut`` is a handful of flat planes, as a real stone is. They make its mesh, and the renderer follows the light between the very
same planes on its way through (``Material.cut``), so a stone sparkles as it turns: what you see in it is what its facets throw
back and forth, not a picture.

    cut = gems.round_brilliant()
    mesh = Mesh(ctx, cut.mesh())
    ruby = Material("ruby", base_color=(224, 24, 60), cut=cut, refraction=1.76, thickness=0.5)

Every cut fills a square of 1 by 1 but for a narrow rim, so stones can lie side by side. It faces +z: the table towards whoever
looks at it, the point away. Nothing here uses OpenGL.
"""

from __future__ import annotations

import math

import numpy as np

from .mesh import MeshData

MOST = 72                                            # as many facets as a stone may have
GIRDLE = 0.462                                       # half as wide as a stone is, where it is widest
FULL = math.tau


class Cut:
    """A solid with flat faces, given by its planes: N x 4, a unit normal pointing out and how far out the plane lies."""

    def __init__(self, planes, name: str = ""):
        p = np.asarray(planes, np.float64).reshape(-1, 4)
        size = np.linalg.norm(p[:, :3], axis=1, keepdims=True)
        p = p / size
        faces = [face(p, i) for i in range(len(p))]
        real = [i for i, f in enumerate(faces) if f is not None]       # a plane that touches nothing is no facet
        if len(real) < 4:
            raise ValueError(f"these planes enclose nothing: {name or 'a cut'}")
        if len(real) > MOST:
            raise ValueError(f"{name or 'a cut'} has {len(real)} facets, and the renderer follows at most {MOST}")
        self.name = name
        self.planes = p[real].astype(np.float32)
        self.faces = [faces[i] for i in real]

    def mesh(self) -> MeshData:
        """Its faces, flat and sharp: a corner belongs to one of them only."""
        points, normals, uvs, tris = [], [], [], []
        at = 0
        for n, f in zip(self.planes[:, :3].astype(np.float64), self.faces, strict=True):
            points.append(f)
            normals.append(np.repeat(n[None], len(f), axis=0))
            uvs.append(f[:, :2] + 0.5)
            k = np.arange(1, len(f) - 1)
            tris.append(np.stack([np.zeros_like(k), k, k + 1], axis=1) + at)
            at += len(f)
        return MeshData(np.concatenate(points), np.concatenate(normals), np.concatenate(uvs), np.concatenate(tris).reshape(-1))


def face(planes: np.ndarray, i: int):
    """The polygon that one plane of a solid adds to its skin, counter-clockwise seen from outside, or None if it is hidden."""
    n, d = planes[i, :3], planes[i, 3]
    side = np.cross(n, (0.0, 1.0, 0.0) if abs(n[1]) < 0.9 else (1.0, 0.0, 0.0))
    side /= np.linalg.norm(side)
    up = np.cross(n, side)
    poly = [n * d + (side * a + up * b) * 8.0 for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for j, (*m, e) in enumerate(planes):
        if j == i:
            continue
        m = np.array(m)
        far = [float(m @ p) - e for p in poly]
        cut = []
        for k, p in enumerate(poly):
            q, a, b = poly[(k + 1) % len(poly)], far[k], far[(k + 1) % len(poly)]
            if a <= 1e-9:
                cut.append(p)
            if (a < -1e-9 and b > 1e-9) or (a > 1e-9 and b < -1e-9):
                cut.append(p + (q - p) * (a / (a - b)))
        poly = cut
        if len(poly) < 3:
            return None
    f = np.array(poly)
    keep = np.linalg.norm(f - np.roll(f, 1, axis=0), axis=1) > 1e-6
    f = f[keep]
    if len(f) < 3:
        return None
    area = np.linalg.norm(np.cross(f[1:-1] - f[0], f[2:] - f[0]).sum(axis=0)) * 0.5
    return f if area > 2e-5 else None


# ---------------------------------------------------------------------------- how facets are laid
def rounded(turn, half: float = GIRDLE, square: float = 4.0) -> np.ndarray:
    """How far out a facet lies that faces ``turn`` (radians), on an outline between a circle (``square`` 2) and a square
    (much more)."""
    c, s = np.abs(np.cos(turn)), np.abs(np.sin(turn))
    q = square / (square - 1.0)                      # (the outline's own power, turned into that of its tangents)
    return half * (c ** q + s ** q) ** (1.0 / q)


def ring(turns, lean: float, half, height: float) -> list:
    """One row of facets: each faces ``turns`` and leans back by ``lean`` degrees from upright (0) towards the table (90), through
    the points ``half`` far out and ``height`` high. A row with a negative ``height`` leans the other way, to the point behind."""
    a = math.radians(lean)
    turns = np.atleast_1d(np.asarray(turns, np.float64))
    half = np.broadcast_to(half, turns.shape)
    way = -1.0 if height < 0 else 1.0
    return [(math.cos(t) * math.cos(a), math.sin(t) * math.cos(a), way * math.sin(a), h * math.cos(a) + abs(height) * math.sin(a))
            for t, h in zip(turns, half, strict=True)]


def flat(height: float) -> list:
    """The table, or with a negative height the little face at the other end."""
    return [(0.0, 0.0, 1.0 if height > 0 else -1.0, abs(height))]


def around(n: int, off: float = 0.0) -> np.ndarray:
    """``n`` directions round the stone, the first of them ``off`` steps on."""
    return (np.arange(n) + off) * FULL / n


EDGE = 0.02                                          # half as thick as the girdle is: enough to be seen from the side
SKIN = 1e-6


def _girdle(turns, half) -> list:
    return ring(turns, 0.0, half, SKIN)


# ---------------------------------------------------------------------------- the cuts
def step_cut() -> Cut:
    """An emerald cut: long steps along its sides and an oblong table."""
    sides, corners = around(4), around(4, 0.5)
    chop = GIRDLE * 1.17
    far = np.where(np.arange(4) % 2 == 0, 1.0, 0.0)          # the steps at its ends are steeper: that leaves the table oblong
    rows = _girdle(sides, GIRDLE) + _girdle(corners, chop)
    for lean, height, drawn in ((42, EDGE, 0.0), (57, 0.075, 0.040), (70, 0.115, 0.100)):
        rows += [p for t, f in zip(sides, far, strict=True) for p in ring(t, lean + 4 * (1 - f), GIRDLE - drawn - 0.05 * (1 - f) * (drawn > 0), height)]
        rows += ring(corners, lean, chop - drawn * 1.1, height)
    for lean, height, drawn in ((48, EDGE, 0.0), (60, 0.105, 0.090), (72, 0.165, 0.190)):
        rows += ring(sides, lean, GIRDLE - drawn, -height) + ring(corners, lean, chop - drawn * 1.1, -height)
    return Cut(rows + flat(0.142) + flat(-0.235), "step")


def round_brilliant() -> Cut:
    """The cut everyone knows: a round stone with an eight-sided table."""
    rows = _girdle(around(16, 0.5), GIRDLE)
    rows += ring(around(16, 0.5), 48, GIRDLE, EDGE) + ring(around(8), 56, GIRDLE * 0.985, 0.030) + ring(around(8, 0.5), 68, GIRDLE * 0.80, 0.118)
    rows += ring(around(12), 52, GIRDLE, -EDGE) + ring(around(8, 0.5), 62, GIRDLE * 0.80, -0.115)       # (flat enough for light from behind)
    return Cut(rows + flat(0.158), "brilliant")


def cushion() -> Cut:
    """A brilliant on a rounded square."""
    t16, t8, s8 = around(16, 0.5), around(8), around(8, 0.5)
    rows = _girdle(around(20), rounded(around(20)))
    rows += ring(t16, 46, rounded(t16), EDGE) + ring(t8, 58, rounded(t8) * 0.975, 0.034) + ring(s8, 70, rounded(s8) * 0.74, 0.118)
    rows += ring(s8, 52, rounded(s8), -EDGE) + ring(t8, 62, rounded(t8) * 0.80, -0.105)
    return Cut(rows + flat(0.150) + flat(-0.255), "cushion")


def princess() -> Cut:
    """A sharp square with a table that stands on its corner, and chevrons behind it."""
    sides, corners = around(4), around(4, 0.5)
    rows = _girdle(sides, GIRDLE) + _girdle(corners, GIRDLE * 1.36)
    rows += ring(sides, 50, GIRDLE, EDGE) + ring(corners, 63, GIRDLE * 1.12, 0.052) + ring(sides, 72, GIRDLE * 0.82, 0.110)
    for lean, height, drawn, off in ((50, EDGE, 0.0, 0.16), (58, 0.085, 0.075, 0.20), (66, 0.145, 0.175, 0.25)):
        for way in (-off, off):
            rows += ring(sides + way, lean, (GIRDLE - drawn) * 1.0, -height)
    return Cut(rows + flat(0.142), "princess")


def hexagon() -> Cut:
    """A table with six sides on a square with cut corners."""
    t6, s6 = around(6), around(6, 0.5)
    rows = _girdle(around(4), GIRDLE) + _girdle(around(4, 0.5), GIRDLE * 1.14)
    rows += ring(around(4), 44, GIRDLE, EDGE) + ring(around(4, 0.5), 46, GIRDLE * 1.14, EDGE)
    rows += ring(s6, 60, GIRDLE * 0.93, 0.056) + ring(t6, 71, GIRDLE * 0.80, 0.106)
    rows += ring(around(12, 0.5), 52, rounded(around(12, 0.5), square=5.0), -EDGE) + ring(t6, 64, GIRDLE * 0.72, -0.13)
    return Cut(rows + flat(0.146) + flat(-0.245), "hexagon")


def trillion() -> Cut:
    """Three sides to everything but its outline."""
    up, down = math.pi / 2, -math.pi / 2             # the table's point is at the top, so its sides face down and to either side
    main, between = around(3) + down, around(3) + up
    t12 = around(12)
    rows = _girdle(around(16), rounded(around(16), square=3.4)) + ring(t12, 45, rounded(t12, square=3.4), EDGE)
    rows += ring(main, 66, GIRDLE * 0.74, 0.088) + ring(between, 58, GIRDLE * 0.98, 0.060)
    rows += ring(main - 0.42, 60, GIRDLE * 0.93, 0.055) + ring(main + 0.42, 60, GIRDLE * 0.93, 0.055)
    rows += ring(around(12, 0.5), 53, rounded(around(12, 0.5), square=3.4), -EDGE) + ring(between, 60, GIRDLE * 0.80, -0.115)
    return Cut(rows + flat(0.150) + flat(-0.255), "trillion")


def rose() -> Cut:
    """No table at all: a low dome of triangles that meet in a point, as stones were cut before there were saws for them."""
    t6, t12 = around(6, 0.5), around(12)
    rows = _girdle(around(16, 0.5), rounded(around(16, 0.5), square=3.0))
    rows += ring(t12, 46, rounded(t12, square=3.0), EDGE) + ring(around(12, 0.5), 60, rounded(around(12, 0.5), square=3.0) * 0.86, 0.082)
    rows += ring(t6, 76, 0.0, 0.176)
    rows += ring(around(8), 58, rounded(around(8), square=3.0), -EDGE)
    return Cut(rows + flat(-0.150), "rose")


CUTS = {"step": step_cut, "brilliant": round_brilliant, "cushion": cushion, "princess": princess, "hexagon": hexagon, "trillion": trillion,
        "rose": rose}
