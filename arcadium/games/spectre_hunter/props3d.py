"""Spectre Hunter's things: street lamps, checkpoint lanterns, the gate, set dressing, hearts and motes of light.

Each function returns a ``Build`` standing on y = 0 at the origin, at its classic size (a tile is a metre).
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from .art3d import Build
from .backdrops3d import arch_points, band, candle, column, cone, fan, fence, skull, statue, tomb, tree_data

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


def gate() -> Build:
    """The way out: a carved arch 2.4 m wide and 3.75 m high on two steps, open space inside it."""
    b = Build()
    b.box("carved", -1.5, 1.5, 0, 0.1, -0.7, 0.9)
    pts = arch_points(1.7, 3.0, 2.0, 14, 0.7)
    inner = [(x, y + 0.1) for x, y in pts]
    b.add("carved", band(inner, 0.38, -0.55, 0.3))
    b.add("brass", band(inner, 0.07, 0.3, 0.36))
    for s in (-1, 1):
        b.box("carved", s * 1.13 - 0.22, s * 1.13 + 0.22, 0, 2.15, -0.45, 0.42)
        b.box("carved", s * 1.13 - 0.27, s * 1.13 + 0.27, 2.0, 2.16, -0.5, 0.48)
        cone(b, "carved", s * 1.13, 2.16, 0, 0.26, 0.95, 4)
    cone(b, "carved", 0, 3.35, -0.1, 0.18, 0.5, 4)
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
    """One tile of the light that seals a boss's arena: strands from its foot to its top, a turning ring and the rune
    inside it. Stacked, they hang as one curtain from floor to ceiling; it takes its colour from the boss."""
    b = Build()
    for x, z, w in ((-0.34, 0.5, 0.03), (0.0, 0.2, 0.042), (0.34, 0.5, 0.03), (-0.17, -0.9, 0.024), (0.17, -0.9, 0.024)):
        b.tube("seal", [(0.0, w, w), (0.5, w * 1.5, w * 1.5), (1.0, w, w)], x, 0, z, 6)
    face = m3.rotate_x(math.pi / 2)
    b.add("rune", mesh.torus(0.27, 0.022, 28, 6).transformed(face), m3.translate(0, 0.5, 0.9))
    for k in range(3):
        a = math.pi / 2 + k * math.tau / 3
        p, q = (0.25 * math.cos(a), 0.5 + 0.25 * math.sin(a)), (0.25 * math.cos(a + math.tau / 3),
                                                              0.5 + 0.25 * math.sin(a + math.tau / 3))
        b.rod("rune", (*p, 0.9), (*q, 0.9), 0.016, sides=5)
    return b


def portal() -> mesh.MeshData:
    """The light standing in an open gate."""
    return fan([(x, y + 0.1) for x, y in arch_points(1.7, 3.0, 2.0, 14, 0.7)], -0.12)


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


def _candelabra(b: Build) -> None:
    b.tube("brass", [(0, 0.24, 0.24), (0.05, 0.2, 0.2), (0.12, 0.04, 0.04), (0.6, 0.03, 0.03), (0.66, 0.06, 0.06),
                     (0.72, 0.03, 0.03), (1.15, 0.03, 0.03)], sides=10)
    for x, y in ((-0.3, 1.1), (0.0, 1.2), (0.3, 1.1)):
        if x:
            b.rod("brass", (0, 0.86, 0), (x * 0.8, 0.9, 0), 0.02)
            b.rod("brass", (x * 0.8, 0.9, 0), (x, y, 0), 0.02)
        b.tube("brass", [(0, 0.02, 0.02), (0.05, 0.07, 0.07)], x, y - 0.03, 0, 8)
        candle(b, x, y + 0.02, 0)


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
    """A weathervane on a post."""
    b.tube("carved", [(0, 0.2, 0.2), (0.12, 0.09, 0.09), (0.9, 0.07, 0.07)], sides=8)
    b.rod("iron", (0, 0.9, 0), (0, 1.7, 0), 0.025)
    b.beam("iron", (-0.42, 1.45, 0), (0.42, 1.45, 0), 0.04, 0.03)
    b.add("iron", mesh.tube([(0, 0.09, 0.02), (0.22, 0.005, 0.005)], 4),
          m3.translate(0.4, 1.45, 0) @ m3.rotate_z(-math.pi / 2))
    b.box("iron", -0.5, -0.28, 1.36, 1.54, -0.01, 0.01)
    b.ball("brass", 0.06, 0, 1.72, 0, 8)


def decor(name: str) -> Build:
    """A piece of set dressing by its classic name (art.DECOR_BY_THEME)."""
    b = Build()
    rng = np.random.default_rng(6)
    if name == "tomb":
        tomb(b, 0, 0, 0, rng)
    elif name == "cross":
        tomb(b, 0, 0, 1, rng)
    elif name == "tree":
        b.add("bark", tree_data(4, 4.6))
    elif name == "column":
        column(b, 0, 0, 0, 2.0, 0.26, "carved", broken=True)
    elif name == "statue":
        statue(b, 0, 0, 0, 2.3)
    elif name == "fence":
        fence(b, -0.75, 0.75, 0, 1.1, 0.25)
    else:
        {"crate": _crate, "barrel": _barrel, "candelabra": _candelabra, "bones": _bones, "urn": _urn,
         "chimney": _chimney, "bush": _bush, "clockpost": _clockpost}[name](b)
    return b


DECOR = ("tomb", "cross", "tree", "crate", "barrel", "column", "bones", "candelabra", "statue", "chimney", "bush",
         "urn", "fence", "clockpost")


# ---------------------------------------------------------------------------- the walls
def torch() -> Build:
    """A wall torch: an iron bracket and basket with its flame at the origin, the wall behind it at z = -0.75."""
    b = Build()
    b.box("iron", -0.1, 0.1, -0.62, -0.2, -0.75, -0.7)
    b.rod("iron", (0, -0.5, -0.72), (0, -0.3, 0), 0.035)
    b.tube("iron", [(0, 0.04, 0.04), (0.12, 0.13, 0.13), (0.24, 0.17, 0.17), (0.27, 0.17, 0.17)], 0, -0.4, 0, 9)
    b.tube("flame", [(0, 0.1, 0.1), (0.1, 0.13, 0.13), (0.28, 0.07, 0.07), (0.46, 0.004, 0.004)], 0, -0.14, 0, 9)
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
    b.box("iron", -0.5, 0.5, 0.775, 0.825, 0.03, 0.07)
    b.box("iron", -0.025, 0.025, 0.3, 1.3, 0.03, 0.07)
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
    """The Regent's arms cut into the terrace: a crescent in a ring."""
    b = Build()
    b.add("carved", mesh.torus(0.78, 0.07, 36, 8), m3.translate(0, 1.0, 0.0) @ m3.rotate_x(math.pi / 2), shade=0.5)
    rings = []
    for k in range(15):
        a = math.radians(-125 + 250 * k / 14) + math.pi
        r = 0.015 + 0.13 * math.sin(math.pi * k / 14)
        rings.append([(math.cos(a) * (0.42 + r * math.cos(q)), 1.0 + math.sin(a) * (0.42 + r * math.cos(q)), 0.5 * r * math.sin(q))
                      for q in np.linspace(0, math.tau, 9)[:-1]])
    b.add("carved", mesh.loft(rings), shade=0.6)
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
    """What a poltergeist throws: a book, a bottle or a candlestick, about 0.5 m long, its middle at the origin."""
    b = Build()
    if kind % 3 == 0:
        b.box("cloth", -0.23, 0.23, 0.05, 0.085, -0.17, 0.17)
        b.box("cloth", -0.23, 0.23, -0.085, -0.05, -0.17, 0.17)
        b.box("cloth", -0.245, -0.2, -0.085, 0.085, -0.17, 0.17)
        b.box("wax", -0.2, 0.215, -0.05, 0.05, -0.155, 0.155)
    elif kind % 3 == 1:
        m = m3.rotate_z(-math.pi / 2) @ m3.translate(0, -0.25, 0)
        b.add("bottle", mesh.tube([(0, 0.1, 0.1), (0.26, 0.105, 0.105), (0.34, 0.04, 0.04), (0.5, 0.035, 0.035)], 12), m)
        b.add("wax", mesh.tube([(0.5, 0.03, 0.03), (0.55, 0.03, 0.03)], 8), m)
    else:
        m = m3.rotate_z(-math.pi / 2) @ m3.translate(0, -0.25, 0)
        b.add("brass", mesh.tube([(0, 0.13, 0.13), (0.04, 0.12, 0.12), (0.08, 0.03, 0.03), (0.24, 0.045, 0.045),
                                  (0.3, 0.025, 0.025), (0.36, 0.09, 0.09)], 12), m)
        b.add("wax", mesh.tube([(0.36, 0.035, 0.035), (0.5, 0.03, 0.03)], 8), m)
    return b
