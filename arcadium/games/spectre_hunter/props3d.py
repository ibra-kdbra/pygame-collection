"""Spectre Hunter's things: street lamps, checkpoint lanterns, the gate, set dressing, hearts and motes of light.

Each function returns a ``Build`` standing on y = 0 at the origin, at its classic size (a tile is a metre).
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from .art3d import Build
from .backdrops3d import arch_points, band, barrow, column, fan, fence, knight, skull, statue, tomb, tree_data

LAMP_Y = 3.25                  # where a street lamp's light hangs, as in the classic game
LANTERN_Y = 1.0                # and the light of a checkpoint lantern
PROP_Z = -1.55                 # set dressing stands behind the play line


def lamp() -> Build:
    """A cast-iron street lamp, 3.7 m tall."""
    b = Build()
    b.box("iron", -0.24, 0.24, 0, 0.16, -0.24, 0.24)
    b.tube("iron", [(0, 0.17, 0.17), (0.3, 0.12, 0.12), (0.5, 0.15, 0.15), (0.6, 0.06, 0.06), (2.7, 0.045, 0.045),
                    (2.78, 0.09, 0.09), (2.9, 0.045, 0.045)], 0, 0.14, 0, 10)
    b.rod("iron", (-0.3, 2.72, 0), (0.3, 2.72, 0), 0.028)
    b.tube("lamp", [(0, 0.13, 0.13), (0.42, 0.2, 0.2)], 0, 3.04, 0, 6)
    for k in range(6):
        a = k * math.tau / 6
        c, s = math.cos(a), math.sin(a)
        b.rod("iron", (0.135 * c, 3.03, 0.135 * s), (0.21 * c, 3.47, 0.21 * s), 0.014, sides=4)
    b.tube("iron", [(0, 0.27, 0.27), (0.07, 0.24, 0.24), (0.24, 0.05, 0.05), (0.34, 0.03, 0.03)], 0, 3.46, 0, 6)
    b.ball("iron", 0.045, 0, 3.84, 0, 8)
    return b


def lantern() -> Build:
    """A checkpoint: a great brass lantern on a stone foot. Its glass is the "glass" piece, dark or burning."""
    b = Build()
    b.box("carved", -0.42, 0.42, 0, 0.14, -0.36, 0.36)
    b.box("carved", -0.32, 0.32, 0.14, 0.46, -0.28, 0.28)
    b.tube("brass", [(0, 0.27, 0.27), (0.07, 0.3, 0.3), (0.12, 0.24, 0.24)], 0, 0.46, 0, 8)
    b.tube("glass", [(0, 0.19, 0.19), (0.3, 0.22, 0.22), (0.62, 0.17, 0.17)], 0, 0.58, 0, 8)
    for k in range(4):
        a = k * math.tau / 4 + math.pi / 4
        c, s = math.cos(a), math.sin(a)
        for (y0, r0), (y1, r1) in (((0.58, 0.22), (0.9, 0.25)), ((0.9, 0.25), (1.21, 0.2))):
            b.rod("brass", (r0 * c, y0, r0 * s), (r1 * c, y1, r1 * s), 0.022, sides=5)
    b.tube("brass", [(0, 0.3, 0.3), (0.06, 0.28, 0.28), (0.2, 0.12, 0.12), (0.3, 0.09, 0.09), (0.36, 0.13, 0.13),
                     (0.42, 0.03, 0.03)], 0, 1.2, 0, 8)
    b.add("brass", mesh.torus(0.1, 0.02, 20, 6).transformed(m3.rotate_x(math.pi / 2)), m3.translate(0, 1.72, 0))
    return b


GATEWAY = tuple(arch_points(1.7, 2.85, 2.0, 16))        # the opening of the gate, standing on y = 0


def gate() -> Build:
    """The way out: a carved arch 2.4 m wide and 3.75 m high on two steps, open space inside it."""
    b = Build()
    b.box("carved", -1.5, 1.5, 0, 0.1, -0.7, 0.9)
    inner = [(x, y + 0.1) for x, y in GATEWAY]
    b.add("carved", band(inner, 0.38, -0.55, 0.3))
    b.add("brass", band(inner, 0.07, 0.3, 0.36))
    for s in (-1, 1):
        b.box("carved", s * 1.13 - 0.22, s * 1.13 + 0.22, 0, 2.15, -0.45, 0.42)
        b.box("carved", s * 1.13 - 0.27, s * 1.13 + 0.27, 2.0, 2.16, -0.5, 0.48)
    b.box("carved", -0.17, 0.17, 2.98, 3.62, -0.6, 0.4)                       # the keystone
    b.box("carved", -0.24, 0.24, 3.6, 3.72, -0.6, 0.44)
    return b


def gate_bars() -> Build:
    """What bars the gate until a boss is beaten."""
    b = Build()
    for x in np.linspace(-0.68, 0.68, 7):
        b.box("iron", x - 0.035, x + 0.035, 0.1, 2.95 - 0.9 * abs(x) ** 2, -0.12, -0.05)
    for y in (0.7, 1.7):
        b.box("iron", -0.84, 0.84, y - 0.05, y + 0.05, -0.14, -0.03)
    return b


def seal() -> Build:
    """One tile of the light that seals a boss's arena: strands from its foot to its top, a turning ring and the keyhole
    inside it. Stacked, they hang as one curtain from floor to ceiling; it takes its colour from the boss."""
    b = Build()
    for x, z, w in ((-0.34, 0.5, 0.03), (0.0, 0.2, 0.042), (0.34, 0.5, 0.03), (-0.17, -0.9, 0.024), (0.17, -0.9, 0.024)):
        b.tube("seal", [(0.0, w, w), (0.5, w * 1.5, w * 1.5), (1.0, w, w)], x, 0, z, 6)
    face = m3.rotate_x(math.pi / 2)
    b.add("rune", mesh.torus(0.27, 0.022, 28, 6).transformed(face), m3.translate(0, 0.5, 0.9))
    b.add("rune", mesh.cylinder(0.075, 0.03, 20).transformed(face), m3.translate(0, 0.565, 0.9))
    b.tube("rune", [(0, 0.075, 0.015), (0.2, 0.026, 0.015)], 0, 0.36, 0.9, 4, turn=math.pi / 4)
    return b


def portal() -> mesh.MeshData:
    """The light standing in an open gate."""
    return fan([(x, y + 0.1) for x, y in GATEWAY], -0.12)


def _crate(b: Build) -> None:
    b.box("wood", -0.42, 0.42, 0, 0.84, -0.42, 0.42)
    for y0, y1 in ((0, 0.12), (0.72, 0.84)):
        b.box("beam", -0.46, 0.46, y0, y1, -0.46, 0.46)
    for x in (-0.4, 0.4):
        b.box("beam", x - 0.06, x + 0.06, 0.1, 0.74, 0.4, 0.46)
    b.beam("beam", (-0.34, 0.14, 0.43), (0.34, 0.7, 0.43), 0.1, 0.06)


def _barrel(b: Build) -> None:
    b.tube("wood", [(0, 0.29, 0.29), (0.22, 0.36, 0.36), (0.45, 0.38, 0.38), (0.68, 0.36, 0.36), (0.9, 0.29, 0.29)],
           sides=14)
    for y, r in ((0.14, 0.345), (0.3, 0.378), (0.6, 0.378), (0.76, 0.345)):
        b.tube("iron", [(0, r, r), (0.05, r + 0.002, r + 0.002)], y=y - 0.025, sides=14)


def _oil_lamp(b: Build) -> None:
    """A standing lamp: a round brass foot, a tank of oil with its wheel, and a wide shade that glows."""
    b.tube("brass", [(0, 0.25, 0.25), (0.04, 0.24, 0.24), (0.09, 0.09, 0.09), (0.16, 0.035, 0.035), (0.5, 0.03, 0.03), (0.55, 0.06, 0.06),
                     (0.6, 0.03, 0.03), (0.88, 0.03, 0.03), (0.94, 0.1, 0.1), (1.02, 0.17, 0.17), (1.1, 0.16, 0.16), (1.16, 0.07, 0.07),
                     (1.2, 0.1, 0.1)], sides=16)
    b.rod("brass", (0.06, 1.17, 0), (0.17, 1.17, 0), 0.01)
    b.tube("brass", [(-0.012, 0.035, 0.035), (0.012, 0.035, 0.035)], 0.18, 1.17, 0, 8)
    b.tube("lamp", [(0, 0.06, 0.06), (0.1, 0.1, 0.1), (0.2, 0.06, 0.06)], 0, 1.2, 0, 10)
    b.tube("lit", [(0, 0.37, 0.37), (0.08, 0.35, 0.35), (0.2, 0.27, 0.27), (0.34, 0.17, 0.17)], 0, 1.24, 0, 18)
    b.add("brass", mesh.torus(0.37, 0.016, 24, 6), m3.translate(0, 1.24, 0))
    b.add("brass", mesh.torus(0.17, 0.014, 18, 6), m3.translate(0, 1.58, 0))
    b.tube("brass", [(0, 0.03, 0.03), (0.04, 0.045, 0.045), (0.09, 0.012, 0.012)], 0, 1.58, 0, 8)


def _armour(b: Build) -> None:
    """One of the manor's suits of armour, on its wooden stand. You could swear it was facing the other way before."""
    b.box("panel", -0.6, 0.6, 0, 0.16, -0.42, 0.44)
    b.box("beam", -0.54, 0.54, 0.16, 0.24, -0.37, 0.39)
    knight(b, 0, 0.24, 0, 2.1, "steel", "brass", "cloth")


def _bones(b: Build) -> None:
    skull(b, -0.15, 0, 0, 0.44, 0.4)
    for y, turn, tilt in ((0.06, 0.4, 0.05), (0.13, -0.5, 0.12)):
        m = m3.translate(0.4, y, 0) @ m3.rotate_y(turn) @ m3.rotate_z(tilt)
        b.add("bone", mesh.tube([(-0.32, 0.03, 0.03), (0.32, 0.03, 0.03)], 6), m @ m3.rotate_z(math.pi / 2))
        for e in (-0.32, 0.32):
            for d in (-0.035, 0.035):
                b.add("bone", mesh.sphere(0.05, 8, 6), m @ m3.translate(e, 0, d))


def _urn(b: Build) -> None:
    b.tube("carved", [(0, 0.2, 0.2), (0.06, 0.2, 0.2), (0.1, 0.09, 0.09), (0.34, 0.29, 0.29), (0.6, 0.27, 0.27),
                      (0.76, 0.14, 0.14), (0.84, 0.21, 0.21), (0.9, 0.21, 0.21)], sides=14)


def _chimney(b: Build) -> None:
    b.box("stone", -0.42, 0.42, 0, 1.4, -0.4, 0.4)
    b.box("carved", -0.52, 0.52, 1.36, 1.54, -0.5, 0.5)
    for x in (-0.2, 0.2):
        b.tube("beam", [(0, 0.12, 0.12), (0.32, 0.1, 0.1)], x, 1.54, 0, 8)


def _bush(b: Build) -> None:
    """A low hedge: clumps of leaves, lighter towards the sky."""
    rng = np.random.default_rng(3)
    for x, y, r in ((-0.42, 0.24, 0.3), (0.0, 0.34, 0.4), (0.42, 0.22, 0.28), (-0.16, 0.58, 0.24), (0.2, 0.52, 0.22)):
        for _ in range(int(150 * r)):
            up, turn = rng.uniform(-0.2, 1.0), rng.uniform(0, math.tau)
            side = math.sqrt(max(0.0, 1 - up * up))
            n = np.array([side * math.cos(turn), up, side * math.sin(turn)])
            p, w = np.array([x, max(y, 0.05), 0]) + n * r * rng.uniform(0.72, 1.0), rng.uniform(0.07, 0.12)
            if p[1] < 0.03:
                continue
            a = np.cross(n, rng.normal(size=3))
            a *= w / max(np.linalg.norm(a), 1e-6)
            c = np.cross(n, a) * 0.6
            leaf = [p - a, p - c + n * 0.03, p + a, p + c + n * 0.03]
            if np.dot(np.cross(leaf[1] - leaf[0], leaf[2] - leaf[1]), n) < 0:
                leaf.reverse()
            b.add("blade", mesh.MeshData(leaf, np.tile(np.float32(n), (4, 1)), np.zeros((4, 2)), [0, 1, 2, 0, 2, 3]),
                  shade=lambda q: 0.35 + 0.65 * np.clip(q[:, 1] / 0.75, 0, 1))
        b.add("leaf", mesh.sphere(r * 0.8, 10, 7), m3.translate(x, y, 0), shade=lambda p: 0.3 + 0 * p[:, 1])


def _clockpost(b: Build) -> None:
    """A weathervane on a post: a gilded cockerel with his tail to the wind."""
    b.tube("carved", [(0, 0.2, 0.2), (0.12, 0.09, 0.09), (0.9, 0.07, 0.07)], sides=8)
    b.rod("iron", (0, 0.9, 0), (0, 1.32, 0), 0.025)
    b.ball("brass", 0.05, 0, 1.12, 0, 8)
    b.add("brass", mesh.sphere(1.0, 14, 8), m3.translate(0, 1.44, 0) @ m3.rotate_z(0.25) @ m3.scale(0.24, 0.15, 0.06))      # his breast
    b.beam("brass", (0.13, 1.48, 0), (0.25, 1.74, 0), 0.13, 0.05)                                                            # neck and head
    b.add("brass", mesh.sphere(1.0, 12, 8), m3.translate(0.27, 1.77, 0) @ m3.scale(0.09, 0.08, 0.05))
    b.add("brass", mesh.tube([(0, 0.035, 0.02), (0.1, 0.004, 0.004)], 4), m3.translate(0.34, 1.77, 0) @ m3.rotate_z(-math.pi / 2 - 0.15))
    for dx, h in ((0.21, 0.07), (0.265, 0.1), (0.32, 0.07)):                                                                 # his comb
        b.add("brass", mesh.sphere(1.0, 8, 6), m3.translate(dx, 1.85, 0) @ m3.scale(0.03, h, 0.02))
    for k in range(4):                                                                                                       # and his tail
        way = [(-0.16, 1.46), (-0.33 - 0.02 * k, 1.5 + 0.09 * k), (-0.47 - 0.01 * k, 1.5 + 0.12 * k), (-0.55, 1.4 + 0.12 * k)]
        for p, q in zip(way, way[1:], strict=False):
            b.beam("brass", (*p, 0), (*q, 0), 0.07, 0.03)


def decor(name: str) -> Build:
    """A piece of set dressing by its classic name (art.DECOR_BY_THEME)."""
    b = Build()
    rng = np.random.default_rng(6)
    if name == "tomb":
        tomb(b, 0, 0, 0, rng)
    elif name == "barrow":
        barrow(b, 0, 0, 0, 0.25)
    elif name == "tree":
        b.add("bark", tree_data(4, 4.6))
    elif name == "column":
        column(b, 0, 0, 0, 2.0, 0.26, "carved", broken=True)
    elif name == "statue":
        statue(b, 0, 0, 0, 2.3)
    elif name == "fence":
        fence(b, -0.75, 0.75, 0, 1.1, 0.25)
    else:
        {"crate": _crate, "barrel": _barrel, "oil_lamp": _oil_lamp, "armour": _armour, "bones": _bones, "urn": _urn,
         "chimney": _chimney, "bush": _bush, "clockpost": _clockpost}[name](b)
    return b


DECOR = ("tomb", "barrow", "tree", "crate", "barrel", "column", "bones", "oil_lamp", "armour", "statue", "chimney", "bush",
         "urn", "fence", "clockpost")


# ---------------------------------------------------------------------------- the walls
def wall_lantern() -> Build:
    """A six-sided iron lantern hanging from a bracket, its light at the origin, the wall behind it at z = -0.75."""
    b = Build()
    b.box("iron", -0.08, 0.08, 0.16, 0.74, -0.75, -0.7)
    b.rod("iron", (0, 0.6, -0.72), (0, 0.6, 0.08), 0.035)
    b.rod("iron", (0, 0.24, -0.72), (0, 0.6, -0.3), 0.025)
    b.rod("iron", (0, 0.4, 0), (0, 0.6, 0), 0.016)
    b.tube("iron", [(0, 0.27, 0.27), (0.04, 0.27, 0.27), (0.16, 0.08, 0.08), (0.2, 0.03, 0.03)], 0, 0.22, 0, 6)
    b.tube("flame", [(0, 0.15, 0.15), (0.44, 0.21, 0.21)], 0, -0.22, 0, 6)
    b.tube("iron", [(0, 0.04, 0.04), (0.05, 0.17, 0.17), (0.09, 0.18, 0.18)], 0, -0.3, 0, 6)
    for k in range(6):
        a = k * math.tau / 6
        c, s = math.cos(a), math.sin(a)
        b.rod("iron", (0.16 * c, -0.22, 0.16 * s), (0.22 * c, 0.23, 0.22 * s), 0.014, sides=5)
    return b


def _barred_arch(glass: str) -> Build:
    b = Build()
    pts = arch_points(1.5, 1.5, 0.85, 12)
    b.add(glass, fan(pts, 0.015), shade=0.5)
    b.add("carved", band(pts, 0.24, 0.0, 0.12), shade=0.55)
    b.box("carved", -1.05, 1.05, -0.16, 0.0, 0.0, 0.16, shade=0.55)
    for x in np.linspace(-0.55, 0.55, 5):
        b.box("iron", x - 0.03, x + 0.03, 0, 1.46 - 0.62 * abs(x) ** 2.2, 0.04, 0.1)
    b.box("iron", -0.75, 0.75, 0.66, 0.72, 0.05, 0.11)
    return b


def _coffin(seed: int) -> Build:
    """A coffin seen where the earth is cut away, and who is in it."""
    rng = np.random.default_rng(seed)
    b = Build()
    b.box("pit", -1.02, 1.02, 0.05, 0.56, 0.0, 0.015, shade=0.16)
    for y0, y1, dx in ((0.0, 0.08, 0.0), (0.54, 0.64, 0.07)):
        b.box("wood", -1.08 - dx, 1.08 + dx, y0, y1, 0.0, 0.2)
    for s in (-1, 1):
        b.box("wood", s * 1.05 - 0.05, s * 1.05 + 0.05, 0.05, 0.56, 0.0, 0.18)
    skull(b, -0.74, 0.08, 0.1, 0.3, 0.7)
    for x0, x1, y in ((-0.5, 0.0, 0.2), (0.08, 0.46, 0.16), (0.5, 0.9, 0.15), (-0.36, 0.06, 0.12)):
        b.rod("bone", (x0, y, 0.09), (x1, y + rng.uniform(-0.03, 0.03), 0.09), 0.026)
    for k in range(5):                                      # ribs
        x = -0.46 + 0.1 * k
        b.rod("bone", (x, 0.12, 0.09), (x + 0.04, 0.33 - 0.02 * abs(k - 2), 0.12), 0.016)
    return b


def _roots(seed: int) -> Build:
    rng = np.random.default_rng(seed)
    b = Build()
    for k in range(6):
        p = np.array([rng.uniform(-0.5, 0.5), 2.2, 0.03])
        for j in range(5):
            q = p + np.array([rng.uniform(-0.3, 0.3) + 0.12 * (k - 2.5) * 0.6, -rng.uniform(0.2, 0.45), 0.0])
            b.rod("bark", p, q, 0.055 - 0.009 * j, 0.047 - 0.009 * j, 5)
            p = q
    return b


def _casks() -> Build:
    """The manor's cellar: a vaulted recess with its wine casks."""
    b = Build()
    pts = arch_points(2.5, 1.75, 0.8, 14)
    b.add("pit", fan(pts, 0.012), shade=0.2)
    b.add("carved", band(pts, 0.2, 0.0, 0.1), shade=0.4)
    for x, y in ((-0.68, 0.36), (0.0, 0.36), (0.68, 0.36), (-0.34, 0.94), (0.34, 0.94)):
        at = m3.translate(x, y, 0.0) @ m3.rotate_x(math.pi / 2)
        b.add("wood", mesh.tube([(0, 0.33, 0.33), (0.12, 0.3, 0.3), (0.121, 0.27, 0.27), (0.1, 0.02, 0.02)], 18), at, shade=0.7)
        b.add("iron", mesh.torus(0.31, 0.022, 20, 6), at @ m3.translate(0, 0.1, 0))
    return b


def _round_window() -> Build:
    b = Build()
    b.add("lit", mesh.cylinder(0.5, 0.02, 26), m3.rotate_x(math.pi / 2) @ m3.translate(0, 0.01, -0.8), shade=0.6)
    b.add("carved", mesh.torus(0.56, 0.1, 30, 8), m3.translate(0, 0.8, 0.04) @ m3.rotate_x(math.pi / 2), shade=0.7)
    for d in (-0.17, 0.17):                                                                # a lattice of small panes
        b.box("iron", -0.47, 0.47, 0.78 + d, 0.82 + d, 0.03, 0.07)
        b.box("iron", d - 0.02, d + 0.02, 0.33, 1.27, 0.03, 0.07)
    return b


def _niches() -> Build:
    b = Build()
    for k in range(3):
        pts = arch_points(0.62, 0.86, 0.5, 8)
        at = m3.translate((k - 1) * 0.98, 0.3, 0)
        b.add("pit", fan(pts, 0.012), at, shade=0.12)
        b.add("carved", band(pts, 0.1, 0.0, 0.08), at, shade=0.45)
        skull(b, (k - 1) * 0.98, 0.31, 0.09, 0.36, (k - 1) * 0.25 + 0.1)
    b.box("carved", -1.5, 1.5, 0.18, 0.3, 0.0, 0.14, shade=0.45)
    return b


def _medallion() -> Build:
    """The Regent's arms cut into the terrace: a crown on a shield."""
    b = Build()
    half = [(0.0, 0.18), (0.36, 0.42), (0.6, 0.8), (0.68, 1.2), (0.68, 1.72), (0.34, 1.8), (0.0, 1.74)]
    shield = [*half, *((-x, y) for x, y in half[-2:0:-1]), half[0]]
    b.add("carved", band(shield[::-1], 0.09, 0.0, 0.1), shade=0.6)
    crown = [(-0.36, 0.74), (-0.46, 1.34), (-0.22, 1.1), (0.0, 1.44), (0.22, 1.1), (0.46, 1.34), (0.36, 0.74), (-0.36, 0.74)]
    b.add("carved", mesh.merge([fan(crown[:-1], 0.06), band(crown, 0.0001, 0.0, 0.06)]), shade=0.62)
    for x, y in ((-0.46, 1.4), (0.0, 1.5), (0.46, 1.4)):
        b.ball("carved", 0.055, x, y, 0.03, 8)
    b.box("carved", -0.38, 0.38, 0.62, 0.7, 0.0, 0.08, shade=0.62)
    for s in (-1, 1):
        b.box("carved", s * 1.35 - 0.16, s * 1.35 + 0.16, 0.0, 2.0, 0.0, 0.08, shade=0.45)
    return b


def cutaways(theme: str) -> list:
    """What the ground is hiding: things set into its cut face, each up to 3 m wide and 2.2 m tall, back at z = 0."""
    return {"town": lambda: [_barred_arch("pit"), _barred_arch("dim")], "graveyard": lambda: [_coffin(1), _roots(2), _coffin(3)],
            "manor": lambda: [_casks(), _barred_arch("pit")], "roofs": lambda: [_round_window(), _barred_arch("dim")],
            "vaults": lambda: [_niches(), _barred_arch("pit")], "finale": lambda: [_medallion()]}[theme]()


# ---------------------------------------------------------------------------- pickups
def heart_data(size: float = 0.36) -> mesh.MeshData:
    """A plump glass heart, ``size`` metres from its middle to its sides."""
    s = mesh.sphere(1.0, 28, 18)
    p = s.positions.copy()
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    pos = np.stack([x * (0.98 + 0.14 * y), 0.86 * y + 0.72 * np.abs(x) ** 0.85 * np.sqrt(np.clip(1.25 - np.abs(x), 0, 1))
                    - 0.2, z * 0.56], 1)
    return mesh.MeshData(pos * size, None, s.uvs, s.indices)


def mote_data() -> mesh.MeshData:
    """A mote of light: a long eight-sided spark, 0.36 m tall."""
    return mesh.tube([(-0.18, 0.004, 0.004), (0.0, 0.085, 0.085), (0.18, 0.004, 0.004)], 4, caps=False)


def thrown(kind: int) -> Build:
    """What a poltergeist throws: a book, a bottle or a kettle, about 0.5 m long, its middle at the origin."""
    b = Build()
    if kind % 3 == 0:
        b.box("cloth", -0.23, 0.23, 0.05, 0.085, -0.17, 0.17)
        b.box("cloth", -0.23, 0.23, -0.085, -0.05, -0.17, 0.17)
        b.box("cloth", -0.245, -0.2, -0.085, 0.085, -0.17, 0.17)
        b.box("pages", -0.2, 0.215, -0.05, 0.05, -0.155, 0.155)
    elif kind % 3 == 1:
        m = m3.rotate_z(-math.pi / 2) @ m3.translate(0, -0.25, 0)
        b.add("bottle", mesh.tube([(0, 0.1, 0.1), (0.26, 0.105, 0.105), (0.34, 0.04, 0.04), (0.5, 0.035, 0.035)], 12), m)
        b.add("pages", mesh.tube([(0.5, 0.03, 0.03), (0.55, 0.03, 0.03)], 8), m)
    else:
        b.tube("brass", [(0, 0.12, 0.12), (0.03, 0.165, 0.165), (0.13, 0.17, 0.17), (0.22, 0.12, 0.12), (0.24, 0.07, 0.07),
                         (0.265, 0.07, 0.07), (0.28, 0.018, 0.018), (0.31, 0.03, 0.03), (0.33, 0.01, 0.01)], y=-0.17, sides=16)
        b.rod("brass", (0.13, -0.08, 0), (0.22, 0.0, 0), 0.045, 0.03, 8)                        # the spout
        b.rod("brass", (0.22, 0.0, 0), (0.29, 0.07, 0), 0.03, 0.022, 8)
        hoop = [(0.15 * math.cos(a), 0.03 + 0.2 * math.sin(a), 0) for a in np.linspace(0.25, math.pi - 0.25, 8)]
        for p, q in zip(hoop, hoop[1:], strict=False):                                          # and the handle over it
            b.rod("dark", p, q, 0.016, sides=6)
    return b
