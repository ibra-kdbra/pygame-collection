"""The toy each game is on the shelf, for the games that have no 3D world of their own yet: a few painted shapes that play the
game's one idea over and over. A toy stands on a disc of radius 1, its foot at y = 0, facing +z."""

from __future__ import annotations

import math
from functools import cache

import numpy as np

from ..engine import math3d as m3
from ..engine import mesh
from ..engine.material import Material
from .worlds3d import World, _brick

TAU = math.tau
RED, PINK, ORANGE, SUN = (232, 58, 60), (244, 92, 150), (248, 132, 34), (255, 196, 44)
GREEN, LEAF, TEAL, SKY = (62, 186, 104), (38, 132, 74), (30, 184, 176), (70, 176, 244)
BLUE, VIOLET, WHITE, INK = (52, 104, 226), (136, 92, 232), (250, 246, 236), (34, 38, 64)
WOOD, STONE = (176, 116, 66), (140, 142, 156)


# ---------------------------------------------------------------------------- shapes
def _polar(points) -> list:
    return [(r * math.cos(a), r * math.sin(a)) for r, a in points]


OUTLINES = {
    "star": _polar((0.5 if i % 2 == 0 else 0.23, math.pi / 2 + i * math.pi / 5) for i in range(10)),
    "heart": [(0.031 * 16 * math.sin(t) ** 3, 0.031 * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))) for t in np.linspace(0, TAU, 40, endpoint=False)],
    "drop": [(0.0, 0.55), *_polar((0.34, a) for a in np.linspace(0.35, -math.pi - 0.35, 22))],
    "dart": [(0.0, 0.6), (0.42, -0.45), (0.0, -0.22), (-0.42, -0.45)],
    "triangle": _polar((0.5, math.pi / 2 + i * TAU / 3) for i in range(3)),
    "diamond": [(0.0, 0.5), (0.36, 0.0), (0.0, -0.5), (-0.36, 0.0)],
    "wing": [(0.0, 0.0), (0.18, 0.36), (0.5, 0.62), (0.72, 0.5), (0.7, 0.22), (0.42, 0.02)],
    "leaf": [(0.0, 0.0), (0.2, 0.2), (0.24, 0.5), (0.0, 0.9), (-0.24, 0.5), (-0.2, 0.2)],
}


@cache
def _shape(name: str) -> mesh.MeshData:
    if name == "ball":
        return mesh.sphere(0.5, 32, 20)
    if name == "rod":
        return mesh.revolve([(0.0, -0.5), (0.47, -0.5), (0.5, -0.47), (0.5, 0.47), (0.47, 0.5), (0.0, 0.5)], 36)
    if name == "cone":
        return mesh.revolve([(0.0, 0.0), (0.5, 0.0), (0.03, 1.0), (0.0, 1.0)], 32)
    if name == "gem":                                # a cut stone, its table to the front
        rows = [(0.0, 0.5), (0.3, 0.5), (0.5, 0.2), (0.02, -0.5)]
        ring = [[(r * math.cos(TAU * (i + 0.5 * (k % 2)) / 8), r * math.sin(TAU * (i + 0.5 * (k % 2)) / 8), z) for i in range(8)] for k, (r, z) in enumerate(rows)]
        tri = [p for k in range(3) for i in range(8) for p in ((ring[k][i], ring[k + 1][i], ring[k + 1][(i + 1) % 8]), (ring[k][i], ring[k + 1][(i + 1) % 8], ring[k][(i + 1) % 8]))]
        return _faceted(tri)
    if name == "rock":
        ball, rng = mesh.sphere(0.5, 9, 6), np.random.default_rng(3)
        spot = {tuple(np.round(p, 3)): 1 + rng.uniform(-0.17, 0.14) for p in ball.positions}
        p = np.array([q * spot[tuple(np.round(q, 3))] for q in ball.positions])
        return _faceted(p[ball.indices.reshape(-1, 3)])
    faces, edge = mesh.extrude(OUTLINES[name], 0.16, 0.03)
    return mesh.merge([faces, edge]).transformed(m3.translate(0, 0, -0.08))


def _faceted(tri) -> mesh.MeshData:
    tri = np.asarray(tri, np.float32).reshape(-1, 3, 3)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    size = np.linalg.norm(n, axis=1)
    tri, n = tri[size > 1e-9], n[size > 1e-9] / size[size > 1e-9, None]
    out = (n * tri.mean(axis=1)).sum(axis=1) < 0     # every face looks outwards
    tri[out], n[out] = tri[out][:, ::-1], -n[out]
    return mesh.MeshData(tri.reshape(-1, 3), np.repeat(n, 3, axis=0).astype(np.float32), np.zeros((len(tri) * 3, 2), np.float32), np.arange(len(tri) * 3, dtype=np.uint32))


class Pen:
    """Puts painted shapes down: ``pen("ball", RED, (x, y, z), size, turn)``, with ``turn`` in radians about x, y and z."""

    def __init__(self, ctx):
        self.ctx, self.meshes, self.paints = ctx, {}, {}
        self.r = self.m = None

    def _paint(self, colour, glow):
        if (colour, glow) not in self.paints:
            self.paints[colour, glow] = Material("toy", base_color=colour, roughness=0.34, emissive=colour, emissive_strength=glow)
        return self.paints[colour, glow]

    def _put(self, key, data, colour, at, size, turn, glow) -> None:
        if key not in self.meshes:
            self.meshes[key] = mesh.Mesh(self.ctx, data)
        size = (size,) * 3 if np.isscalar(size) else size
        q = m3.translate(*at)
        for spin, a in ((m3.rotate_y, turn[1]), (m3.rotate_x, turn[0]), (m3.rotate_z, turn[2])):
            if a:
                q = q @ spin(a)
        self.r.draw(self.meshes[key], self._paint(colour, glow), self.m @ q @ m3.scale(*size))

    def __call__(self, name, colour, at, size=1.0, turn=(0, 0, 0), glow=0.0) -> None:
        self._put(name, _shape(name), colour, at, size, turn, glow)

    def box(self, colour, at, w, h, d, turn=(0, 0, 0), soft=0.035, glow=0.0) -> None:
        self._put((w, h, d, soft), _brick(w, h, d, soft), colour, at, 1.0, turn, glow)

    def ring(self, colour, at, radius, tube, turn=(0, 0, 0), glow=0.0) -> None:
        key = ("ring", radius, tube)
        self._put(key, None if key in self.meshes else mesh.torus(radius, tube, 56, 16), colour, at, 1.0, turn, glow)

    def eyes(self, at, apart, size, look=0.0) -> None:
        for s in (-1, 1):
            self("ball", WHITE, (at[0] + s * apart, at[1], at[2]), size)
            self("ball", INK, (at[0] + s * apart + look * size * 0.2, at[1], at[2] + size * 0.36), size * 0.55)

    def under(self, m):
        """The same pen inside another place, for a part that moves as one."""
        other = Pen.__new__(Pen)
        other.__dict__.update(self.__dict__, m=self.m @ m)
        return other


def hop(k: float) -> float:
    """Up and down again while ``k`` goes from 0 to 1."""
    return 4 * k * (1 - k) if 0 < k < 1 else 0.0


def ease(k: float) -> float:
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


# ---------------------------------------------------------------------------- the toys
def astro_drift(p, t):
    for i, (x, y, s, c) in enumerate(((-0.52, 1.12, 0.74, SKY), (0.6, 1.36, 0.46, SUN), (0.62, 0.42, 0.58, GREEN))):
        p("rock", c, (x, y + 0.05 * math.sin(t + i), -0.1), s, (t * 0.5 + i, t * 0.4, 0))
    a = 0.55 + 0.3 * math.sin(t * 0.9)
    way = (-math.sin(a), math.cos(a))
    p("dart", WHITE, (0.05, 0.62, 0.3), (0.72, 0.8, 1.2), (0, 0, a))
    p("ball", ORANGE, (0.05 - way[0] * 0.3, 0.62 - way[1] * 0.3, 0.3), 0.17 + 0.05 * math.sin(t * 30), glow=2.5)
    for i in range(3):
        k = (t * 1.3 + i / 3) % 1
        p("ball", SUN, (0.05 + way[0] * (0.5 + k * 0.8), 0.62 + way[1] * (0.5 + k * 0.8), 0.3), 0.09 * (1 - k * 0.6), glow=3.0)


def bubble_pop(p, t):
    k = (t * 0.6) % 1
    colours = (PINK, SUN, SKY, GREEN, PINK, SKY, SUN, GREEN, SUN)
    n = 0
    for row, count in enumerate((4, 3, 2)):
        for i in range(count):
            p("ball", colours[n], ((i - (count - 1) / 2) * 0.41, 1.42 - row * 0.36, 0), 0.41)
            n += 1
    if k < 0.7:
        p("ball", PINK, (0.0, 0.42 + 0.33 * ease(k / 0.7), 0.05), 0.4)
    p("rod", INK, (0, 0.12, 0), (0.9, 0.2, 0.7))
    p("rod", ORANGE, (0, 0.28, 0), (0.42, 0.34, 0.42))


def depths(p, t):
    for i in range(4):
        p.box(STONE, (-0.48 + i * 0.32, 0.56 - i * 0.14, -0.1), 0.34, 1.12 - 0.28 * i, 0.9)
    q = p.under(m3.translate(0.42, 0.3 + 0.03 * math.sin(t * 2), 0.42) @ m3.rotate_z(-0.16))
    q("cone", WOOD, (0, 0.72, 0), (0.2, -0.72, 0.2))
    q("rod", SUN, (0, 0.74, 0), (0.3, 0.12, 0.3))
    f = 1 + 0.08 * math.sin(t * 13) + 0.05 * math.sin(t * 29)
    q("drop", ORANGE, (0, 1.06, 0), (0.62, 0.72 * f, 2.6), glow=1.5)
    q("drop", SUN, (0, 0.98, 0.12), (0.34, 0.42 * f, 2.0), glow=3.0)
    x = -0.46 + 0.05 * math.sin(t * 1.5)
    p("ball", GREEN, (x, 1.27, -0.05), (0.44, 0.36 + 0.03 * math.sin(t * 5), 0.42))
    p.eyes((x, 1.32, 0.13), 0.09, 0.12, 1.0)


def dots_boxes(p, t):
    q = p.under(m3.translate(0, 0.86, 0) @ m3.rotate_x(-0.28))
    q.box(VIOLET, (0, 0, -0.1), 1.62, 1.62, 0.14, soft=0.07)
    n = int(t * 1.6) % 10
    at = lambda i: (i - 1) * 0.54  # noqa: E731
    lines = [(0, 0, 1), (1, 0, 0), (0, 0, 0), (0, 1, 1), (1, 1, 0), (0, 1, 0), (1, 1, 1), (0, 2, 1), (1, 2, 0)]
    for i, (x, y, flat) in enumerate(lines[:n + 1]):
        c = SUN if i % 2 else SKY
        q.box(c, (at(x) + 0.27 * flat, at(y) + 0.27 * (1 - flat), 0.05), 0.44 if flat else 0.11, 0.11 if flat else 0.44, 0.1, soft=0.05)
    for need, x, y, c in ((3, 0, 0, SUN), (7, 0, 1, SKY)):
        if n >= need:
            q("star", c, (at(x) + 0.27, at(y) + 0.27, 0.04), 0.34)
    for i in range(3):
        for j in range(3):
            q("ball", WHITE, (at(i), at(j), 0.06), 0.2)


def flip_lane(p, t):
    for y, c in ((0.34, BLUE), (1.4, BLUE)):         # two lanes, and a pair that swaps them to meet its own colour
        p.box(c, (0, y - 0.06 if y < 1 else y + 0.06, 0), 1.96, 0.12, 0.6, soft=0.05)
        for i in range(5):
            x = ((i - t * 0.9) % 5) * 0.4 - 1.0
            p.box(WHITE, (max(-0.86, min(0.86, x)), y + (0.005 if y < 1 else -0.005), 0.0), 0.16, 0.03, 0.08, soft=0.01)
    beat = t * 0.9
    a = math.pi * (int(beat) + ease((beat % 1 - 0.55) / 0.3))
    q = p.under(m3.translate(-0.45, 0.87, 0.08))
    y, z = 0.27 * math.cos(a), 0.27 * math.sin(a)
    q("rod", SUN, (0, 0, 0), (0.12, 0.5, 0.12), (a, 0, 0))
    for s, c in ((1, SKY), (-1, PINK)):
        q("ball", c, (0, s * y, s * z), 0.5)
        q.eyes((0.08, s * y + 0.05, s * z + 0.19), 0.09, 0.14, 1.0)
    for i in range(2):
        x = 1.0 - ((beat + i) % 2) * 0.95
        s = min(1, max(0.0, (x + 0.9) * 5), (1.02 - x) * 5)
        if s > 0:
            up = (int((beat + i) // 2) + i) % 2
            p("star", SKY if up else PINK, (x, 1.14 if up else 0.6, 0.1), (0.52 * s, 0.52 * s, 1.4 * s), (0, 0.4 * math.sin(t * 3), 0), glow=0.5)


def flutter(p, t):
    for y, h in ((1.52, 0.5), (0.3, 0.6)):
        p.box(BLUE, (0.62, y, 0), 0.36, h, 0.36)
        p.box(SUN, (0.62, y + (-h / 2 if y > 1 else h / 2), 0), 0.5, 0.14, 0.5)
    y = 0.95 + 0.14 * math.sin(t * 5)
    q = p.under(m3.translate(-0.22, y, 0.1) @ m3.rotate_z(0.14 * math.cos(t * 5)) @ m3.rotate_y(-0.35))
    for i, (x, s, c) in enumerate(((-0.3, 0.42, SUN), (-0.12, 0.54, INK), (0.06, 0.58, SUN))):
        q("ball", c, (x, -0.02 * i, 0), (0.36, s, s), glow=1.0 if i == 0 else 0.0)
    q("ball", WHITE, (0.32, 0.06, 0), 0.46)
    for s in (-1, 1):
        q("ball", INK, (0.45, 0.1, s * 0.13 + 0.02), 0.13)
        q("rod", INK, (0.4, 0.34, s * 0.09), (0.03, 0.24, 0.03), (0, 0, -0.35))
        q("wing", SKY, (-0.02, 0.16, s * 0.1), (0.95, 1.0, 0.4), (s * (0.5 + 0.5 * math.sin(t * 32)), math.pi, 0))


def four_up(p, t):
    p.box(BLUE, (0, 0.92, 0), 1.72, 1.44, 0.24, soft=0.08)
    for s in (-1, 1):
        p.box(BLUE, (s * 0.8, 0.14, 0), 0.18, 0.3, 0.7, soft=0.06)
    held = {(0, 0): SUN, (1, 0): RED, (2, 0): SUN, (3, 0): RED, (1, 1): SUN, (2, 1): RED, (2, 2): SUN, (3, 1): SUN, (3, 2): RED}
    k = (t * 0.45) % 1
    for i in range(5):
        for j in range(4):
            c = held.get((i, j), INK)
            if (i, j) == (3, 3) and k > 0.35:
                c = SUN
            p("rod", c, ((i - 2) * 0.32, 0.41 + j * 0.34, 0.1 if c != INK else 0.085), (0.27, 0.1, 0.27), (math.pi / 2, 0, 0))
    if k <= 0.35:
        p("rod", SUN, (0.32, 1.98 - 0.55 * (k / 0.35) ** 2, 0.0), (0.28, 0.1, 0.28), (math.pi / 2, 0, 0))


def gem_cascade(p, t):
    some = ((PINK, "gem"), (SKY, "diamond"), (SUN, "triangle"), (GREEN, "gem"), (ORANGE, "star"), (VIOLET, "gem"), (SUN, "triangle"), (PINK, "gem"), (SKY, "diamond"))
    k = (t * 0.5) % 1
    for i, (c, name) in enumerate(some):
        x, y = i % 3, i // 3
        size = 0.58 if name == "gem" else 0.62
        beat = 1 + (0.16 * hop(k * 2) if y == 1 else 0)
        depth = 1 if name == "gem" else 1.7
        p(name, c, ((x - 1) * 0.6, 0.36 + y * 0.58, 0), (size * beat, size * beat, size * depth), (0.12 * math.sin(t * 1.4 + i), 0.3 * math.sin(t * 1.1 + i), 0), glow=0.12)


def grove_quest(p, t):
    p("rod", WOOD, (-0.42, 0.4, -0.25), (0.28, 0.8, 0.28))
    for x, y, z, s, c in ((-0.42, 1.12, -0.25, 0.95, LEAF), (-0.72, 0.95, -0.1, 0.6, GREEN), (-0.12, 0.98, -0.1, 0.6, GREEN), (-0.4, 1.5, -0.2, 0.62, GREEN)):
        p("ball", c, (x + 0.02 * math.sin(t * 1.5 + y), y, z), s)
    q = p.under(m3.translate(0.12, 0.06 * hop((t * 1.6) % 1), 0.5))
    q("cone", TEAL, (0, 0, 0), (0.52, 0.62, 0.44))
    q("ball", (250, 208, 170), (0, 0.66, 0), 0.42)
    q("ball", (112, 66, 38), (0, 0.75, -0.05), (0.47, 0.36, 0.44))
    for s in (-1, 1):
        q("ball", INK, (0.07 + s * 0.08, 0.64, 0.2), 0.06)
    q("leaf", GREEN, (0.34, 0.24, 0.12), (0.5, 0.62, 1), (0, 0, -0.3), glow=0.4)
    q2 = p.under(m3.translate(0.72, 0.26 + 0.05 * math.sin(t * 3), 0.1))
    q2("ball", VIOLET, (0, 0, 0), (0.5, 0.46 + 0.04 * math.sin(t * 6), 0.46))
    q2.eyes((-0.06, 0.05, 0.19), 0.1, 0.14, -1.0)


def hex_pulse(p, t):
    q = p.under(m3.translate(0, 0.94, 0))
    turn = t * 0.35
    for i in range(6):                               # the wall closing in, with one way out
        if i != 1:
            a = i * TAU / 6 + turn
            q.box(PINK, (0.76 * math.cos(a), 0.76 * math.sin(a), 0), 0.2, 0.92, 0.36, (0, 0, a), soft=0.05)
    beat = 1 + 0.12 * hop((t * 2) % 1)
    for i in range(3):                               # the beating hexagon
        q.box(SUN, (0, 0, -0.05), 0.42 * beat, 0.24 * beat, 0.3, (0, 0, i * TAU / 6 + turn), soft=0.04, glow=0.4)
    a = TAU / 6 + turn + 0.55 * math.sin(t * 1.7)    # you, circling to the way out
    x, y = 0.45 * math.cos(a), 0.45 * math.sin(a)
    q("triangle", BLUE, (x, y, 0.2), (0.62, 0.62, 2.0), (0, 0, a - math.pi / 2))
    q.eyes((x, y - 0.02, 0.38), 0.075, 0.14)


def jungle_leap(p, t):
    for s in (-1, 1):
        p.box(WOOD, (s * 0.66, 0.2, 0), 0.6, 0.4, 0.8, soft=0.06)
        p.box(GREEN, (s * 0.66, 0.44, 0), 0.68, 0.14, 0.88, soft=0.06)
        for i in range(4):
            a = i * TAU / 4 + 0.6
            p("leaf", LEAF, (s * 0.84, 0.5, -0.3), (0.6, 0.62, 1), (0.7, a, 0))
    k = (t * 0.55) % 1
    go = min(1, k / 0.7)
    x, y = -0.62 + 1.24 * go, 0.5 + 0.42 * hop(go)
    q = p.under(m3.translate(x, y, 0.12) @ m3.rotate_y(0.7))
    step = 0.6 if 0 < go < 1 else 0.0
    for s in (-1, 1):
        q.box(BLUE, (s * 0.09, 0.12, s * step * 0.12), 0.13, 0.28, 0.14, (s * step, 0, 0), soft=0.05)
        q.box(ORANGE, (s * 0.24, 0.5, 0), 0.11, 0.34, 0.12, (0, 0, s * (0.3 + step * 1.6)), soft=0.05)
    q.box(ORANGE, (0, 0.42, 0), 0.36, 0.38, 0.24, soft=0.08)
    q("ball", (250, 208, 170), (0, 0.76, 0), 0.38)
    q("rod", WOOD, (0, 0.9, 0), (0.6, 0.05, 0.6))
    q("rod", WOOD, (0, 0.99, 0), (0.34, 0.17, 0.34))
    for s in (-1, 1):
        q("ball", INK, (s * 0.07, 0.76, 0.18), 0.055)
    p("gem", TEAL, (0.0, 1.78 + 0.04 * math.sin(t * 2), 0.0), 0.34, (0, t, 0), glow=0.5)


def key_rush(p, t):
    beat = t * 2.2
    down = int(beat) * 3 % 5
    for i in range(5):
        k = hop(beat % 1) * 0.12 if i == down else 0.0
        p.box(WHITE, ((i - 2) * 0.35, 0.22 - k, 0.12), 0.33, 0.3, 1.4, soft=0.05)
    for i in (0, 1, 3):
        p.box(INK, ((i - 1.5) * 0.35, 0.42, -0.2), 0.2, 0.24, 0.8, soft=0.05)
    for i, c in enumerate((PINK, SKY, SUN)):
        col, k = (down + i * 3) % 5, (beat % 1 + i) / 3
        p.box(c, ((col - 2) * 0.35, 1.62 - k, 0.3), 0.3, 0.34, 0.14, soft=0.05, glow=0.4)


def neon_arena(p, t):
    q = p.under(m3.translate(0, 0.6, 0) @ m3.rotate_x(0.62))
    q.box(INK, (0, -0.06, 0), 1.8, 0.12, 1.5, soft=0.06)
    for i in range(5):
        q.box(SKY, ((i - 2) * 0.42, 0.01, 0), 0.03, 0.03, 1.42, soft=0.01, glow=1.2)
        if i < 4:
            q.box(SKY, (0, 0.01, (i - 1.5) * 0.45), 1.72, 0.03, 0.03, soft=0.01, glow=1.2)
    a = t * 0.8
    for i, c in enumerate((PINK, GREEN, ORANGE, PINK)):                         # they close in from every side
        b = i * TAU / 4 + 0.5
        far = 0.84 - 0.2 * ((t * 0.5 + i * 0.37) % 1)
        x, z = far * math.sin(b), 0.82 * far * math.cos(b)
        q("star", c, (x, 0.24, z), (0.62, 0.62, 1.6), (-0.9, 0, t + i), glow=0.4)
        q.eyes((x, 0.36, z + 0.06), 0.08, 0.13)
    for i in range(3):
        k = (t * 2 + i / 3) % 1
        q("ball", SUN, (-math.sin(a) * (0.34 + 0.5 * k), 0.26, -math.cos(a) * (0.34 + 0.5 * k)), 0.13, glow=3)
    q("dart", WHITE, (0, 0.24, 0), (0.72, 0.72, 2.0), (-math.pi / 2, a, 0))
    q("ball", SKY, (0, 0.38, 0), (0.18, 0.14, 0.18))


def noughts(p, t):
    q = p.under(m3.translate(0, 0.94, 0))
    for s in (-1, 1):
        q.box(WHITE, (s * 0.31, 0, -0.05), 0.12, 1.8, 0.16, soft=0.06)
        q.box(WHITE, (0, s * 0.31, -0.05), 1.8, 0.12, 0.16, soft=0.06)
    n = int(t * 1.1) % 7
    for i, (x, y, cross) in enumerate(((0, 0, 1), (1, 1, 0), (-1, 1, 1), (1, -1, 0), (1, 0, 1), (-1, -1, 0))):
        if i < max(n, 3):
            s = 1.0 if i != n - 1 else ease((t * 1.1 % 1) * 3)
            z = q.under(m3.translate(x * 0.62, y * 0.62, 0.02) @ m3.scale(max(0.01, s)))
            if cross:
                for a in (-1, 1):
                    z.box(SKY, (0, 0, 0), 0.13, 0.56, 0.18, (0, 0, a * math.pi / 4), soft=0.06)
            else:
                z.ring(PINK, (0, 0, 0), 0.18, 0.065, (math.pi / 2, 0, 0))


def orbit_dash(p, t):
    q = p.under(m3.translate(0, 0.88, 0) @ m3.rotate_x(0.62) @ m3.rotate_z(0.14))
    q("ball", SUN, (0, 0, 0), 0.42, glow=0.8)
    for i, (r, c) in enumerate(((0.42, VIOLET), (0.67, SKY), (0.92, VIOLET))):
        q.ring(c, (0, 0, 0), r, 0.022)
        for j in range(i + 1):
            a = t * (0.9 - 0.2 * i) * (1 if i % 2 else -1) + j * TAU / (i + 1)
            q("ball", PINK, (r * math.cos(a), 0, r * math.sin(a)), 0.2)
    k = ease((t * 0.5) % 1)
    q("ball", WHITE, (0.0, 0.0, 0.42 + 0.5 * k), 0.24, glow=0.6)


def paddle_duel(p, t):
    q = p.under(m3.translate(0, 0.42, 0) @ m3.rotate_x(0.36))
    q.box((28, 120, 96), (0, 0, 0), 1.9, 0.14, 1.3, soft=0.06)
    for i in range(5):
        q.box(WHITE, (0, 0.08, (i - 2) * 0.26), 0.05, 0.03, 0.14, soft=0.01)
    k = (t * 0.7) % 2
    x = -0.66 + 1.32 * (k if k < 1 else 2 - k)
    z = 0.36 * math.sin(t * 1.7)
    for s, c in ((-1, RED), (1, SKY)):
        near = 1 - min(1, abs(x - s * 0.66) / 1.0)
        q.box(c, (s * 0.82, 0.24, z * (0.35 + 0.65 * near)), 0.13, 0.34, 0.52, soft=0.06)
    q("ball", WHITE, (x, 0.24 + 0.26 * hop(k % 1), z), 0.23)


def pair_up(p, t):
    k = (t * 0.42) % 1
    for i in range(6):
        x, y = (i % 3 - 1) * 0.6, 0.48 + (i // 3) * 0.86
        turn = math.pi if i in (1, 5) and 0.15 < k < 0.9 else 0.0
        if i in (1, 5):
            turn = math.pi * (ease((k - 0.08 - 0.12 * (i == 5)) / 0.16) - ease((k - 0.84) / 0.14))
        q = p.under(m3.translate(x, y, 0) @ m3.rotate_y(turn))
        q.box(VIOLET, (0, 0, 0.022), 0.52, 0.76, 0.05, soft=0.025)
        q.box(WHITE, (0, 0, -0.022), 0.52, 0.76, 0.05, soft=0.025)
        q("diamond", SUN, (0, 0, 0.05), (0.3, 0.42, 0.3))
        if i in (1, 5):
            q("heart", PINK, (0, 0, -0.05), (0.38, 0.38, 0.4), (0, math.pi, 0))


def patience(p, t):
    for i in range(5):
        a = (i - 2) * (0.2 + 0.03 * math.sin(t * 1.3))
        up = 0.12 * hop((t * 0.5 - i * 0.12) % 1.4)
        q = p.under(m3.translate(0, -0.25, (i - 2) * 0.05) @ m3.rotate_z(-a) @ m3.translate(0, 1.16 + up, 0))
        q.box(WHITE, (0, 0, 0), 0.74, 1.06, 0.035, soft=0.017)
        name, c = (("heart", RED), ("diamond", RED), ("heart", RED), ("star", SUN), ("heart", RED))[i]
        if i % 2:
            name, c = "diamond", INK
        q(name, c, (0, 0, 0.02), (0.44, 0.44, 0.3))
        q(name, c, (-0.27, 0.41, 0.02), (0.13, 0.13, 0.3))


def pulse_runner(p, t):
    beat = t * 1.5
    for i in range(4):                               # the music behind it
        h = (0.9, 1.5, 1.15, 1.75)[i] * (0.78 + 0.22 * math.cos(beat * TAU + i * 1.4))
        q = p.under(m3.translate((i - 1.5) * 0.46, 0.0, -0.42) @ m3.scale(1, h, 1))
        q.box((VIOLET, BLUE)[i % 2], (0, 0.5, 0), 0.38, 1.0, 0.2, soft=0.05)
    p.box(SKY, (0, 0.1, 0.2), 1.96, 0.2, 0.6, soft=0.06, glow=0.3)
    for i in range(2):
        x = 1.1 - ((beat + i) % 2) * 1.1
        s = max(0.0, min(1.0, (1.0 - abs(x)) * 5))
        if s > 0:
            p("cone", PINK, (x, 0.2, 0.25), (0.42 * s, 0.5 * s, 0.42 * s))
    k = (beat - 0.05) % 1
    q = p.under(m3.translate(-0.05, 0.48 + 0.62 * hop(k), 0.25) @ m3.rotate_z(-math.pi / 2 * ease(k)))
    q.box(SUN, (0, 0, 0), 0.54, 0.54, 0.5, soft=0.09)
    p.eyes((0.0, 0.52 + 0.62 * hop(k), 0.5), 0.11, 0.17, 0.6)


def rebound(p, t):
    p.box(WOOD, (0, 0.14, 0), 1.8, 0.28, 0.8, soft=0.06)
    p.box(GREEN, (0, 0.31, 0), 1.86, 0.12, 0.86, soft=0.05)
    k = (t * 0.8) % 1
    p.ring(SUN, (0.42, 1.24, 0), 0.4, 0.07, (math.pi / 2, 0.9, 0), glow=0.2)
    for x in (-0.05, 0.16):
        p("cone", STONE, (x + 0.35, 0.36, 0.18), (0.2, 0.3, 0.2))
    y = 0.62 + 0.78 * hop(k)
    x = -0.4 + 0.12 * math.sin(t * 1.2)
    squash = 1 - 0.16 * max(0.0, 1 - min(k, 1 - k) * 12)
    q = p.under(m3.translate(x, y - 0.25 * (1 - squash), 0.12))
    q("ball", RED, (0, 0, 0), (0.56 / squash ** 0.5, 0.56 * squash, 0.56))
    q.eyes((0.04, 0.05, 0.2), 0.1, 0.16, 1.0)


def ring_drift(p, t):
    q = p.under(m3.translate(0, 0.98, 0))
    q.ring(VIOLET, (0, 0, 0), 0.74, 0.1, (math.pi / 2, 0, 0))
    q("star", SUN, (0, 0, 0), (0.86, 0.86, 1.8), (0, 0.5 * math.sin(t * 1.6), 0), glow=0.3)          # the shape to fetch
    a = -t * 1.3
    way = ((0.9 - a) % TAU) / TAU                    # it grows back after it was fetched
    s = 0.62 * ease((way - 0.06) * 8) if way < 0.9 else 0.62
    q("star", SUN, (0.74 * math.cos(0.9), 0.74 * math.sin(0.9), 0.14), (max(0.01, s), max(0.01, s), 1.8), (0, 0.4 * math.sin(t * 2), 0), glow=0.3)
    q("diamond", GREEN, (0.74 * math.cos(3.6), 0.74 * math.sin(3.6), 0.14), (0.66, 0.66, 1.8), (0, 0.4 * math.sin(t * 2 + 1), 0), glow=0.2)
    for i in range(1, 5):
        b = a + i * 0.2
        q("ball", WHITE, (0.74 * math.cos(b), 0.74 * math.sin(b), 0.1), 0.34 - 0.06 * i)
    x, y = 0.74 * math.cos(a), 0.74 * math.sin(a)
    q("ball", RED, (x, y, 0.2), 0.54)
    q.eyes((x, y + 0.05, 0.4), 0.105, 0.17)


def rps_duel(p, t):
    k = (t * 0.8) % 1
    shake = 0.12 * abs(math.sin(k * TAU * 1.5)) if k < 0.67 else 0.0
    q = p.under(m3.translate(-0.46, 0.72 + shake, 0) @ m3.rotate_z(0.1))        # a fist
    q.box(SUN, (0, 0, 0), 0.62, 0.62, 0.42, soft=0.16)
    for i in range(4):
        q.box(SUN, ((i - 1.5) * 0.155, 0.2, 0.14), 0.16, 0.34, 0.3, soft=0.08)
    q.box(SUN, (0.06, -0.1, 0.24), 0.5, 0.17, 0.2, (0, 0, 0.25), soft=0.085)
    q.box(RED, (0, -0.42, 0), 0.5, 0.22, 0.38, soft=0.06)
    q = p.under(m3.translate(0.46, 0.7 + shake, 0) @ m3.rotate_z(-0.12))        # an open hand
    q.box(WHITE, (0, 0, 0), 0.6, 0.6, 0.24, soft=0.12)
    for i, long in enumerate((0.44, 0.54, 0.52, 0.4)):
        q.box(WHITE, ((i - 1.5) * 0.155, 0.24 + long / 2, 0), 0.14, long, 0.18, (0, 0, (1.5 - i) * 0.07), soft=0.07)
    q.box(WHITE, (-0.38, 0.12, 0.02), 0.15, 0.44, 0.18, (0, 0, 0.75), soft=0.075)
    q.box(SKY, (0, -0.4, 0), 0.5, 0.22, 0.3, soft=0.06)


def _car(q, colour):
    q.box(colour, (0, 0.17, 0), 0.4, 0.2, 0.82, soft=0.08)
    q.box(WHITE, (0, 0.32, -0.04), 0.33, 0.19, 0.42, soft=0.07)
    q.box(INK, (0, 0.33, -0.04), 0.345, 0.11, 0.34, soft=0.04)
    for x in (-1, 1):
        q("ball", SUN, (x * 0.13, 0.19, 0.4), 0.09, glow=1.5)
        for z in (-0.25, 0.25):
            q("rod", INK, (x * 0.19, 0.1, z), (0.2, 0.09, 0.2), (0, 0, math.pi / 2))


def rush_hour(p, t):
    q = p.under(m3.translate(0, 0.49, 0) @ m3.rotate_x(0.5))
    q.box((74, 78, 96), (0, 0, 0), 1.7, 0.12, 1.86, soft=0.05)
    for s in (-1, 1):
        for i in range(4):
            z = ((i + t * 1.2) % 4) / 4 * 1.8 - 0.9
            q.box(WHITE, (s * 0.28, 0.07, max(-0.78, min(0.78, z))), 0.05, 0.03, 0.24, soft=0.01)
    weave = 0.55 * math.sin(t * 1.1)
    _car(q.under(m3.translate(weave, 0.06, 0.42) @ m3.rotate_y(math.pi + 0.5 * math.cos(t * 1.1) * 0.6)), SUN)
    for x, c, off in ((-0.55, RED, 0.0), (0.55, BLUE, 0.9)):
        z = -0.42 + 0.14 * math.sin(t * 0.9 + off)
        _car(q.under(m3.translate(x, 0.06, z - 0.1)), c)


def sky_ace(p, t):
    q = p.under(m3.translate(0.1 * math.sin(t), 0.78 + 0.05 * math.sin(t * 2), 0.15) @ m3.rotate_x(0.35) @ m3.rotate_z(-0.3 * math.cos(t)))
    q.box(WHITE, (0, 0, 0), 0.3, 0.3, 1.2, soft=0.14)
    q.box(RED, (0, 0.0, -0.08), 1.7, 0.08, 0.4, soft=0.04)
    q.box(RED, (0, 0.02, 0.5), 0.66, 0.06, 0.22, soft=0.03)
    q.box(RED, (0, 0.2, 0.5), 0.07, 0.34, 0.24, soft=0.03)
    q("ball", SKY, (0, 0.14, 0.02), (0.22, 0.24, 0.4))
    q("ball", SUN, (0, 0, -0.62), 0.22)
    q.box(INK, (0, 0, -0.72), 0.78, 0.08, 0.03, (0, 0, t * 24), soft=0.012)
    for x, y, z, s in ((-0.66, 0.22, 0.2, 0.42), (-0.42, 0.18, 0.3, 0.32), (0.62, 0.3, -0.3, 0.46), (0.86, 0.26, -0.2, 0.3)):
        p("ball", WHITE, (x, y, z), (s * 1.2, s * 0.8, s))
    for s in (-1, 1):
        p("dart", VIOLET, (s * 0.52, 1.5 + 0.06 * math.sin(t * 3 + s), -0.4), (0.44, 0.44, 1.4), (0, 0, math.pi + s * 0.2))


def spin_cycle(p, t):
    q = p.under(m3.translate(0, 0.98, 0))
    q.ring(GREEN, (0, 0, -0.1), 0.93, 0.06, (math.pi / 2, 0, 0))
    a = -t * 1.6
    for i, c in enumerate((SUN, PINK, SKY)):         # three sticks, cut in two as the blade comes round
        b = i * TAU / 3 + 0.6
        gone = ((b - a) % TAU) / TAU                 # how long ago it was here, in turns
        split = 0.16 * ease(gone * 14) * (1 - ease((gone - 0.6) * 5))
        for side in (-1, 1):
            r = 0.66 + side * (0.14 + split)
            q.box(c, (r * math.cos(b), r * math.sin(b), 0.0), 0.27, 0.24, 0.24, (0, 0, b + side * split * 2.2), soft=0.07, glow=0.15)
    q.box(WHITE, (0.33 * math.cos(a), 0.33 * math.sin(a), 0.16), 0.66, 0.15, 0.12, (0, 0, a), soft=0.06)
    q("rod", RED, (0, 0, 0.16), (0.32, 0.22, 0.32), (math.pi / 2, 0, 0))
    x, y = 0.66 * math.cos(a), 0.66 * math.sin(a)
    for i in range(3):                               # the blade
        q("star", (206, 214, 226), (x, y, 0.24), (0.64, 0.64, 0.5), (0, 0, t * 9 + i * TAU / 15))
    q("rod", RED, (x, y, 0.3), (0.16, 0.08, 0.16), (math.pi / 2, 0, 0))


def tile_rush(p, t):
    q = p.under(m3.translate(0, 0.62, 0) @ m3.rotate_x(0.7))
    path = [(0, 1), (1, 1), (1, 0), (2, 0), (2, 1), (1, 1), (1, 0), (0, 0)]
    beat = t * 1.4
    n = int(beat)
    a, b = path[n % 8], path[(n + 1) % 8]
    k = ease((beat % 1) / 0.7)
    for i in range(3):
        for j in range(2):
            fall = 0.0
            for ago in range(1, 3):                  # what it stood on breaks away behind it
                if (i, j) == path[(n - ago) % 8] and (i, j) not in (a, b):
                    f = (beat % 1 + ago - 1) / 1.9
                    fall = ease(f * 3) if f < 0.7 else 1 - ease((f - 0.7) / 0.3)
            if fall < 0.97:
                h = q.under(m3.translate((i - 1) * 0.64, -0.5 * fall, (j - 0.5) * 0.64) @ m3.rotate_z(0.7 * fall) @ m3.scale(1 - 0.9 * fall))
                h.box(TEAL if (i + j) % 2 else (20, 122, 126), (0, 0, 0), 0.6, 0.24, 0.6, soft=0.06)
    p("star", SUN, (0.62, 1.5 + 0.05 * math.sin(t * 3), -0.35), (0.8, 0.8, 1.8), (0, 0.5 * math.sin(t * 2), 0), glow=0.5)
    x, z = (a[0] + (b[0] - a[0]) * k - 1) * 0.64, (a[1] + (b[1] - a[1]) * k - 0.5) * 0.64
    h = q.under(m3.translate(x, 0.42 + 0.5 * hop(k), z) @ m3.rotate_x(-0.7))
    h.box(PINK, (0, 0, 0), 0.62, 0.62, 0.56, soft=0.17)
    h.eyes((0, 0.07, 0.26), 0.14, 0.21)


def tile_slide(p, t):
    p.box(WOOD, (0, 0.95, -0.1), 1.84, 1.84, 0.16, soft=0.07)
    k = (t * 0.5) % 2
    go = ease(k * 2.2) if k < 1 else 1 - ease((k - 1) * 2.2)
    rows = ((104, 74, 190), (226, 92, 150), (250, 146, 70))
    for i in range(3):
        for j in range(3):
            if (i, j) == (2, 1):
                continue
            x, y = (i - 1) * 0.56, 0.95 + (1 - j) * 0.56
            if (i, j) == (1, 1):
                x += 0.56 * go
            p.box(rows[j], (x, y, 0.04), 0.53, 0.53, 0.14, soft=0.05)
            if (i, j) == (1, 1):
                p("ball", SUN, (x, y, 0.1), (0.36, 0.36, 0.1), glow=0.5)
            elif j == 2:
                p("triangle", (92, 48, 128), (x, y - 0.04, 0.1), (0.44, 0.4, 0.6))
            elif j == 0:
                p("star", WHITE, (x + 0.06, y + 0.04, 0.1), (0.16, 0.16, 0.5), glow=0.4)


def wall_weaver(p, t):
    for s in (-1, 1):
        p("rod", TEAL, (s * 0.88, 0.95, 0), (0.14, 1.9, 0.14), glow=0.2)
    way = lambda u: 0.34 * math.sin(1.5 * u)  # noqa: E731    where it is at a moment
    for i in range(2):
        f = ((i + t * 0.5) % 2) / 2
        y = 1.8 - f * 1.7
        s = max(0.01, min(1.0, f * 8, (1 - f) * 8))
        gap = way(t + (y - 0.62) / 1.7 * 2 / 0.5)
        for side in (-1, 1):
            edge = gap + side * 0.38
            q = p.under(m3.translate((side * 0.84 + edge) / 2, y, 0) @ m3.scale(max(0.02, abs(side * 0.84 - edge)), s, s))
            q.box((ORANGE, VIOLET)[(i + int((i + t * 0.5) // 2)) % 2], (0, 0, 0), 1.0, 0.32, 0.42, soft=0.06)
    x = way(t)
    for i in range(1, 4):                            # the way it came
        p("ball", SKY, (way(t - i * 0.16), 0.62 - i * 0.15, 0.0), 0.36 - 0.07 * i, glow=0.4)
    p("ball", RED, (x, 0.62, 0.1), 0.56)
    p.eyes((x, 0.7, 0.3), 0.11, 0.18)


START = {"noughts": 3.8, "dots_boxes": 5.0, "pair_up": 1.2, "jungle_leap": 0.65, "rebound": 0.45, "pulse_runner": 0.3, "tile_rush": 0.25, "spin_cycle": 1.0, "hex_pulse": 0.3, "bubble_pop": 0.4}
PLAY = {f.__name__: f for f in (
    astro_drift, bubble_pop, depths, dots_boxes, flip_lane, flutter, four_up, gem_cascade, grove_quest, hex_pulse, jungle_leap, key_rush, neon_arena, noughts,
    orbit_dash, paddle_duel, pair_up, patience, pulse_runner, rebound, ring_drift, rps_duel, rush_hour, sky_ace, spin_cycle, tile_rush, tile_slide, wall_weaver)}


class Toy(World):
    """One of them, with the same face as the games' own worlds."""

    def __init__(self, ctx, game: str):
        self.id, self.start = game, START.get(game, 0.6)
        super().__init__(ctx)

    def build(self, ctx) -> None:
        self.pen = Pen(ctx)

    def live(self, r, m, t: float) -> None:
        self.pen.r, self.pen.m = r, np.asarray(m, np.float32)
        PLAY[self.id](self.pen, t)
