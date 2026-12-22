"""What stands behind each stage of Spectre Hunter: a town, a graveyard, a manor hall, rooftops round a clock tower,
vaults and a moonlit terrace.

Every backdrop is built in code as one ``PERIOD`` of it (64 m), drawn side by side along the stage, so its ends must
meet: whole houses, columns and windows fit the period. Heights are metres above the ground line you run on; depth
runs away from you (z = BACK is the back of the play space). Each returns a ``Build`` of pieces by material name.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from .art3d import BACK, WALL, Build

PERIOD = 64.0


# ---------------------------------------------------------------------------- shared pieces
def arch_points(w: float, h: float, spring: float, n: int = 10, pointed: float = 0.0) -> list:
    """The outline of an arched opening ``w`` wide and ``h`` high whose sides turn in at ``spring``, from the bottom
    left up and over to the bottom right. ``pointed`` 0 is a round arch, 1 a gothic one."""
    pts = [(-w / 2, 0.0)]
    for i in range(n + 1):
        u = -1 + 2 * i / n
        lift = math.sqrt(max(0.0, 1 - u * u)) * (1 - pointed) + (1 - abs(u) ** 1.7) * pointed
        pts.append((u * w / 2, spring + (h - spring) * lift))
    pts.append((w / 2, 0.0))
    return pts


def fan(pts, z: float) -> mesh.MeshData:
    """A flat filled outline facing you (convex enough to fan from its middle)."""
    p = [(x, y, z) for x, y in pts]
    cx, cy = np.mean([q[0] for q in p]), np.mean([q[1] for q in p])
    pos = [(cx, cy, z), *p]
    n = len(p)
    idx = []
    for i in range(n):
        idx += [0, 1 + (i + 1) % n, 1 + i]
    uv = [(q[0], -q[1]) for q in pos]
    return mesh.MeshData(pos, np.tile(np.float32((0, 0, 1)), (n + 1, 1)), uv, idx)


def band(pts, width: float, z0: float, z1: float) -> mesh.MeshData:
    """A raised border following an outline: an arch's stones, a picture frame."""
    p = np.array(pts, float)
    d = np.gradient(p, axis=0)
    nrm = np.stack([-d[:, 1], d[:, 0]], axis=1)
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
    out = p + nrm * width
    pos, uv, idx = [], [], []
    run = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    for i in range(len(p)):
        for (x, y), z, v in ((p[i], z0, 0.0), (p[i], z1, 0.1), (out[i], z1, 0.1 + width), (out[i], z0, 0.2 + width)):
            pos.append((x, y, z))
            uv.append((run[i], v))
    for i in range(len(p) - 1):
        for k in range(3):
            a, b, c, d2 = i * 4 + k, i * 4 + k + 1, i * 4 + 4 + k, i * 4 + 5 + k
            idx += [a, c, b, b, c, d2]
    data = mesh.MeshData(np.array(pos)[idx], None, np.array(uv)[idx], np.arange(len(idx)))
    front = data.normals[:, 2].sum()
    if front < 0:
        data = mesh.MeshData(np.array(pos)[idx[::-1]], None, np.array(uv)[idx[::-1]], np.arange(len(idx)))
    return data


def window(b: Build, x: float, y: float, z: float, w: float, h: float, glass: str, frame: str = "beam",
           bars: int = 2) -> None:
    """A square window with its frame, cross bars and sill, its glass on the plane z."""
    b.box(glass, x - w / 2, x + w / 2, y, y + h, z - 0.04, z + 0.01)
    t = 0.09
    b.box(frame, x - w / 2 - t, x - w / 2, y - t, y + h + t, z - 0.02, z + 0.09)
    b.box(frame, x + w / 2, x + w / 2 + t, y - t, y + h + t, z - 0.02, z + 0.09)
    b.box(frame, x - w / 2, x + w / 2, y + h, y + h + t, z - 0.02, z + 0.09)
    b.box(frame, x - w / 2 - 0.16, x + w / 2 + 0.16, y - t - 0.03, y, z - 0.02, z + 0.17)
    b.box(frame, x - 0.025, x + 0.025, y, y + h, z, z + 0.05)
    for k in range(1, bars):
        yy = y + h * k / bars
        b.box(frame, x - w / 2, x + w / 2, yy - 0.025, yy + 0.025, z, z + 0.05)


def gothic_window(b: Build, x: float, y: float, z: float, w: float, h: float, glass: str, frame: str,
                  pointed: float = 0.8, bars: int = 3) -> None:
    """A tall arched window with a stone surround, a mullion and transoms."""
    out = arch_points(w, h, h * 0.68, 12, pointed)
    b.add(glass, fan(out, 0.0), m3.translate(x, y, z))
    b.add(frame, band(out, 0.2, -0.02, 0.18), m3.translate(x, y, z))
    b.box(frame, x - w / 2 - 0.3, x + w / 2 + 0.3, y - 0.18, y, z - 0.05, z + 0.3)
    b.box(frame, x - 0.04, x + 0.04, y, y + h * 0.97, z, z + 0.08)
    for k in range(1, bars + 1):
        yy = y + h * 0.68 * k / bars
        b.box(frame, x - w / 2, x + w / 2, yy - 0.03, yy + 0.03, z, z + 0.07)


def cone(b: Build, mat: str, x, y, z, r, h, sides=8, r1=0.02) -> None:
    b.tube(mat, [(0, r, r), (h, r1, r1)], x, y, z, sides, turn=math.pi / sides)


def tree_data(seed: int, h: float = 6.0) -> mesh.MeshData:
    """A bare, crooked tree."""
    rng = np.random.default_rng(seed)
    b = Build()

    def grow(p, d, length, r, depth):
        steps = 3
        for _ in range(steps):
            d = d + rng.normal(0, 0.2, 3) * (0.8 if depth else 0.4)
            d[1] += 0.06
            d[2] *= 0.8
            d /= np.linalg.norm(d)
            q = p + d * length / steps
            b.rod("bark", p, q, r, r * 0.82, 6 if depth < 2 else 4)
            p, r = q, r * 0.82
        if depth < 4 and r > 0.012:
            for k in range(2 if depth else 3):
                side = rng.normal(0, 0.75, 3) + np.array([(-1) ** k * 0.55, 0.15, 0])
                nd = d + side
                grow(p, nd / np.linalg.norm(nd), length * rng.uniform(0.62, 0.8), r * 0.72, depth + 1)

    grow(np.array([0.0, -0.1, 0.0]), np.array([rng.uniform(-0.15, 0.15), 1.0, 0.0]), h * 0.36, h * 0.036, 0)
    b.tube("bark", [(-0.1, h * 0.07, h * 0.07), (0.1, h * 0.05, h * 0.05), (0.5, h * 0.036, h * 0.036)], sides=7)
    return b.meshes()["bark"]


def fence(b: Build, x0: float, x1: float, z: float, h: float = 1.5, step: float = 0.4) -> None:
    """Iron railings with spear points, between square posts."""
    for y in (0.2, h - 0.25):
        b.box("iron", x0, x1, y - 0.03, y + 0.03, z - 0.025, z + 0.025)
    for i, x in enumerate(np.arange(x0 + step / 2, x1, step)):
        b.box("iron", x - 0.018, x + 0.018, 0, h, z - 0.018, z + 0.018)
        cone(b, "iron", x, h, z, 0.05, 0.16, 4, 0.005)
        if i % 10 == 0:
            b.box("iron", x - 0.09, x + 0.09, 0, h + 0.15, z - 0.09, z + 0.09)
            b.ball("iron", 0.13, x, h + 0.26, z, 8)


# ---------------------------------------------------------------------------- the town
def house(b: Build, x: float, w: float, z: float, rng, storeys: int = 2, base: float = 0.0, detail: bool = True,
          lit: float = 0.45) -> float:
    """A half-timbered town house facing you with its front at depth ``z``; returns the height of its ridge."""
    depth = 6.0
    y = base
    x0, x1, front = x, x + w, z
    for s in range(storeys):
        h = 3.1 if s == 0 else 2.7
        if s:                                                   # each upper floor leans out over the street
            x0, x1, front = x0 - 0.12, x1 + 0.12, front + 0.3
            b.box("beam", x0 - 0.05, x1 + 0.05, y - 0.2, y + 0.06, front - 0.5, front + 0.07)
            if detail:
                for bx in np.arange(x0 + 0.25, x1, 0.75):
                    b.box("beam", bx - 0.07, bx + 0.07, y - 0.36, y - 0.2, front - 0.45, front + 0.03)
        fade = (lambda p, y=y: 0.5 + 0.5 * np.clip((p[:, 1] - y) / 1.4, 0, 1)) if s == 0 else None
        b.box("stone" if s == 0 else "wall", x0, x1, y, y + h, front - depth, front, shade=fade)
        if s:
            for bx in (x0 + 0.09, x1 - 0.09):
                b.box("beam", bx - 0.1, bx + 0.1, y, y + h, front - 0.05, front + 0.06)
            b.box("beam", x0, x1, y + h - 0.16, y + h, front - 0.05, front + 0.06)
            if detail:
                b.beam("beam", (x0 + 0.2, y + 0.1, front), (x0 + 0.95, y + h - 0.15, front), 0.13, 0.1)
                b.beam("beam", (x1 - 0.2, y + 0.1, front), (x1 - 0.95, y + h - 0.15, front), 0.13, 0.1)
        n = max(1, int((w - 0.8) / 1.7))
        door = int(rng.integers(0, n)) if s == 0 else -1
        for k in range(n):
            cx = x0 + (x1 - x0) * (k + 0.5) / n
            if k == door:
                b.box("beam", cx - 0.62, cx + 0.62, y, y + 2.25, front - 0.05, front + 0.08)
                b.box("panel", cx - 0.5, cx + 0.5, y, y + 2.12, front, front + 0.11)
                b.box("stone", cx - 0.8, cx + 0.8, y, y + 0.16, front, front + 0.7)
                b.ball("brass", 0.05, cx + 0.36, y + 1.05, front + 0.14, 8)
                continue
            glass = "lit" if rng.random() < lit else ("dim" if rng.random() < 0.3 else "dark")
            window(b, cx, y + 0.95, front, 0.78 if s else 0.95, 1.2, glass)
            if s and detail and rng.random() < 0.5:              # shutters
                for d in (-0.62, 0.62):
                    b.box("panel", cx + d - 0.17, cx + d + 0.17, y + 0.9, y + 2.2, front, front + 0.06)
        y += h
    h = rng.uniform(2.2, 3.2)
    along = rng.random() < 0.4
    b.roof("slates", "wall", x0, x1, y, front - depth, front, h, along)
    if not along:
        glass = "lit" if rng.random() < 0.5 else "dark"
        window(b, (x0 + x1) / 2, y + 0.55, front + 0.02, 0.6, 0.8, glass)
        b.beam("beam", (x0, y, front), ((x0 + x1) / 2, y + h, front), 0.18, 0.16)
        b.beam("beam", (x1, y, front), ((x0 + x1) / 2, y + h, front), 0.18, 0.16)
    cx = x0 + (x1 - x0) * rng.uniform(0.2, 0.8)
    cz = front - depth * 0.5
    b.box("stone", cx - 0.35, cx + 0.35, y + h * 0.3, y + h + 0.9, cz - 0.35, cz + 0.35)
    b.box("stone", cx - 0.44, cx + 0.44, y + h + 0.9, y + h + 1.05, cz - 0.44, cz + 0.44)
    b.tube("beam", [(0, 0.12, 0.12), (0.35, 0.1, 0.1)], cx, y + h + 1.05, cz, 6)
    return y + h


def spire(b: Build, x: float, z: float, w: float, h: float, top: float, mat: str = "far", lit: bool = False) -> None:
    """A square tower with a tall pointed roof, for skylines."""
    b.box(mat, x - w / 2, x + w / 2, -8, h, z - w / 2, z + w / 2)
    b.box(mat, x - w * 0.58, x + w * 0.58, h - 0.4, h, z - w * 0.58, z + w * 0.58)
    cone(b, mat, x, h, z, w * 0.72, top, 4, 0.03)
    if lit:
        gothic_window(b, x, h * 0.62, z + w / 2 + 0.02, w * 0.3, h * 0.2, "lit", mat)


def rooftops(b: Build, z: float, base: float, rng, width=(6.0, 11.0), height=(3.0, 7.0), lit: float = 0.12) -> None:
    """A far row of plain houses: walls, pitched roofs, chimneys and a few lit windows, in the haze's colour."""
    x = -PERIOD / 2
    while x < PERIOD / 2 - 2:
        w = min(rng.uniform(*width), PERIOD / 2 - x)
        h = rng.uniform(*height)
        b.box("far", x, x + w, base - 6, base + h, z - 6, z)
        b.roof("far", "far", x, x + w, base + h, z - 6, z, rng.uniform(2.0, 4.0), rng.random() < 0.5)
        cx = x + w * rng.uniform(0.2, 0.8)
        b.box("far", cx - 0.4, cx + 0.4, base + h, base + h + 4.0, z - 3.4, z - 2.6)
        for wy in np.arange(base + 0.6, base + h - 1.2, 2.2):
            for wx in np.arange(x + 1.0, x + w - 0.8, 1.7):
                if rng.random() < lit:
                    b.box("lit", wx, wx + 0.6, wy, wy + 0.9, z - 0.02, z + 0.03)
        x += w


def town() -> Build:
    """A street of leaning houses, rooftops behind them and a church over all."""
    rng = np.random.default_rng(5)
    b = Build()
    b.box("street", -PERIOD / 2, PERIOD / 2, -0.5, -0.004, -10.5, BACK)
    b.box("trim", -PERIOD / 2, PERIOD / 2, -0.1, 0.14, -9.4, -7.6)              # the pavement
    x = -PERIOD / 2
    widths = [6.5, 5.5, 7.5, 6.0, 5.0, 7.0, 6.0, 5.5, 7.5]                      # with one alley between them
    gaps = {3: 3.0, 7: PERIOD - sum(widths) - 3.0}
    for i, w in enumerate(widths):
        house(b, x + 0.05, w - 0.1, -9.2 - 0.4 * (i % 3), rng, 2 + (i % 4 == 2), base=0.1)
        x += w
        if i in gaps:                                         # an alley, its end lost in the dark
            b.box("stone", x, x + gaps[i], 0, 3.2, -15.5, -15.0)
            b.roof("slates", "stone", x, x + gaps[i], 3.2, -17, -15.0, 1.4, True)
            for k in range(3):
                b.tube("wood", [(0, 0.3, 0.3), (0.45, 0.36, 0.36), (0.9, 0.3, 0.3)], x + 0.6 + 0.8 * (k % 2),
                       0.12, -10.2 - 0.5 * k, 10)
            x += gaps[i]
    rooftops(b, -26, 0.5, rng, height=(6.0, 10.0), lit=0.16)
    rooftops(b, -48, 2.0, rng, height=(8.0, 14.0), lit=0.08)
    # the church, its clock lit
    b.box("far", -15, -1, 0, 13, -66, -54)
    b.roof("far", "far", -15, -1, 13, -66, -54, 6, True)
    spire(b, 2.5, -58, 6.5, 22, 15)
    b.add("lit", mesh.cylinder(1.7, 0.2, 28), m3.translate(2.5, 17.5, -54.7) @ m3.rotate_x(math.pi / 2))
    b.beam("far", (2.5, 17.5, -54.5), (2.5, 18.8, -54.5), 0.16, 0.1)
    b.beam("far", (2.5, 17.5, -54.5), (3.3, 17.0, -54.5), 0.2, 0.1)
    return b


# ---------------------------------------------------------------------------- the graveyard
def tomb(b: Build, x: float, z: float, kind: int, rng, y: float = 0.0) -> None:
    lean = m3.translate(x, y - 0.05, z) @ m3.rotate_z(rng.uniform(-0.12, 0.12)) @ m3.rotate_y(rng.uniform(-0.3, 0.3))
    p = Build()
    if kind == 0:                                             # a round-topped slab
        pts = arch_points(0.75, 1.15, 0.75, 8)
        p.add("carved", fan(pts, 0.1))
        p.add("carved", band(pts, 0.0001, -0.1, 0.1))
        p.add("carved", band(arch_points(0.52, 0.92, 0.6, 8), 0.05, 0.09, 0.125), m3.translate(0, 0.1, 0))
        p.box("carved", -0.5, 0.5, 0, 0.16, -0.24, 0.24)
    elif kind == 1:                                           # a cross
        p.box("carved", -0.1, 0.1, 0, 1.5, -0.08, 0.08)
        p.box("carved", -0.42, 0.42, 0.92, 1.12, -0.08, 0.08)
        p.add("carved", mesh.torus(0.27, 0.05, 20, 6).transformed(m3.rotate_x(math.pi / 2)), m3.translate(0, 1.02, 0))
        p.box("carved", -0.34, 0.34, 0, 0.24, -0.26, 0.26)
    elif kind == 2:                                           # a chest tomb
        p.box("carved", -0.9, 0.9, 0, 0.7, -0.42, 0.42)
        p.box("carved", -1.02, 1.02, 0.7, 0.86, -0.54, 0.54)
    else:                                                     # an obelisk
        p.box("carved", -0.42, 0.42, 0, 0.5, -0.42, 0.42)
        p.tube("carved", [(0, 0.38, 0.38), (1.7, 0.22, 0.22), (1.95, 0.02, 0.02)], 0, 0.5, 0, 4, turn=math.pi / 4)
    for k, d in p.meshes().items():
        b.add(k, d, lean, shade=lambda q: 0.45 + 0.55 * np.clip((q[:, 1] - y) / 0.8, 0, 1))


def graveyard() -> Build:
    """Rows of leaning stones under bare trees, a mausoleum, and a ruined chapel on the rise."""
    rng = np.random.default_rng(8)
    b = Build()
    xs, zs = np.linspace(-PERIOD / 2, PERIOD / 2, 65), np.concatenate([np.linspace(-60, -10, 18),
                                                                     np.linspace(-9, BACK, 12)])

    def height(x, z):
        far = np.clip((-z + BACK) / 40, 0, 1)
        w = np.sin(x / PERIOD * math.tau * 2 + z * 0.3) * 0.5 + np.sin(x / PERIOD * math.tau * 3 - z * 0.16 + 1) * 0.5
        return far ** 1.4 * 5.0 + w * np.clip((-z + BACK) / 8, 0, 1) * 0.35

    gx, gz = np.meshgrid(xs, zs)
    pos = np.stack([gx, height(gx, gz) - 0.004, gz], -1).reshape(-1, 3)
    uv = np.stack([gx, gz], -1).reshape(-1, 2)
    n = len(xs)
    idx = [k for j in range(len(zs) - 1) for i in range(n - 1)
           for k in (j * n + i, (j + 1) * n + i, j * n + i + 1, j * n + i + 1, (j + 1) * n + i, (j + 1) * n + i + 1)]
    b.add("street", mesh.MeshData(pos, None, uv, idx))
    for z, step in ((-4.4, 3.4), (-7.6, 3.0), (-11.5, 3.2), (-16.5, 4.2)):
        for x in np.arange(-PERIOD / 2 + step / 2, PERIOD / 2, step):
            if rng.random() < 0.8 and not (-13 < x < -5 and z < -8):
                xx = x + rng.uniform(-0.7, 0.7)
                tomb(b, xx, z, int(rng.choice([0, 0, 1, 1, 2, 3])), rng, float(height(xx, z)))
    fence(b, -PERIOD / 2, PERIOD / 2, -5.9)
    for i, (x, z, h) in enumerate(((-26, -7, 7.5), (-17, -13, 9), (3, -8.5, 8.5), (14, -14, 10), (25, -7.5, 7))):
        b.add("bark", tree_data(20 + i, h), m3.translate(x, float(height(x, z)), z))
    # the mausoleum
    y = float(height(-9, -12)) - 0.2
    b.box("stone", -12.2, -5.8, y, y + 0.5, -16, -10.6)
    b.box("stone", -11.6, -6.4, y + 0.5, y + 4.3, -15.6, -11.4)
    b.roof("slates", "carved", -11.9, -6.1, y + 4.6, -15.8, -10.8, 1.9, False)
    b.box("carved", -12.0, -6.0, y + 4.2, y + 4.65, -15.8, -10.8)
    for x in (-11.4, -9.95, -8.05, -6.6):
        b.tube("carved", [(0, 0.3, 0.3), (0.2, 0.22, 0.22), (3.4, 0.19, 0.19), (3.7, 0.3, 0.3)], x, y + 0.5, -11.1, 10)
    b.add("dim", fan(arch_points(1.2, 2.6, 1.9, 8), 0), m3.translate(-9, y + 0.5, -11.36))
    b.add("carved", band(arch_points(1.2, 2.6, 1.9, 8), 0.16, -0.02, 0.1), m3.translate(-9, y + 0.5, -11.36))
    for x in (-9.4, -9.2, -9.0, -8.8, -8.6):
        b.box("iron", x - 0.02, x + 0.02, y + 0.5, y + 2.9, -11.33, -11.29)
    # the chapel, half fallen, its great window empty to the sky
    y = 3.2
    b.box("far", 6, 9.2, y - 3, y + 13, -46, -40)
    b.box("far", 14.8, 18, y - 3, y + 9, -46, -40)
    b.box("far", 9.2, 14.8, y - 3, y + 3.5, -46, -40)
    b.add("far", band([(-2.8, 0.0), *arch_points(5.6, 9.0, 4.5, 12, 0.9)[1:-1], (2.8, 0.0)], 1.3, -2, 0),
          m3.translate(12, y + 3.5, -40.5))
    b.box("far", 11.8, 12.2, y + 3, y + 11.8, -41.2, -40.8)
    spire(b, 21, -44, 5, y + 13, 11)
    # pines on the hills
    for _ in range(46):
        x, z, h = rng.uniform(-PERIOD / 2, PERIOD / 2), rng.uniform(-58, -48), rng.uniform(7, 13)
        for k in range(3):
            cone(b, "far", x, 3.5 + h * 0.2 * k, z, h * (0.24 - 0.05 * k), h * 0.5, 6)
    return b


# ---------------------------------------------------------------------------- the manor
def candle(b: Build, x, y, z, h: float = 0.22, r: float = 0.035) -> None:
    b.tube("wax", [(0, r, r), (h, r * 0.9, r * 0.9)], x, y, z, 8)
    b.tube("flame", [(0, 0.008, 0.008), (0.035, 0.024, 0.024), (0.11, 0.002, 0.002)], x, y + h + 0.015, z, 6)


def chandelier(b: Build, x: float, y: float, z: float, top: float) -> None:
    """Two rings of candles on a chain (``y`` is the lower ring)."""
    b.rod("brass", (x, y, z), (x, top, z), 0.03)
    for r, dy, n in ((1.15, 0.0, 10), (0.62, 0.7, 6)):
        b.add("brass", mesh.torus(r, 0.045, 32, 6), m3.translate(x, y + dy, z))
        for k in range(n):
            a = k * math.tau / n
            px, pz = x + r * math.cos(a), z + r * math.sin(a)
            b.tube("brass", [(0, 0.02, 0.02), (0.07, 0.075, 0.075), (0.09, 0.075, 0.075)], px, y + dy, pz, 8)
            candle(b, px, y + dy + 0.09, pz)
            if k % 2 == 0:
                b.rod("brass", (px, y + dy, pz), (x, y + dy + 0.75, z), 0.015)
    b.ball("brass", 0.16, x, y - 0.12, z, 12)


def painting(b: Build, x: float, y: float, w: float, h: float, z: float, seed: int) -> None:
    """A gilt-framed portrait, its sitter a pale smear in the dark."""
    b.box("dark", x - w / 2, x + w / 2, y, y + h, z, z + 0.04)
    pts = [(-w / 2, 0), (-w / 2, h), (w / 2, h), (w / 2, 0), (-w / 2, 0)]
    for (ax, ay), (bx, by) in zip(pts, pts[1:], strict=False):
        lo, hi = (min(ax, bx) - 0.12, min(ay, by) - 0.12), (max(ax, bx) + 0.12, max(ay, by) + 0.12)
        b.box("gold", x + lo[0], x + hi[0], y + lo[1], y + hi[1], z, z + 0.12)
    rng = np.random.default_rng(seed)
    s = h * 0.13
    cy = y + h * 0.66
    b.add("bone", mesh.sphere(1.0, 14, 8), m3.translate(x + rng.uniform(-0.05, 0.05), cy, z + 0.03)
          @ m3.scale(s * 0.8, s, 0.03))
    robe = [(-w * 0.36, 0), (w * 0.36, 0)] + [(w * 0.36 * math.cos(a), h * (0.24 + 0.24 * math.sin(a)))
                                              for a in np.linspace(0, math.pi, 11)]
    n = len(robe)
    b.add("cloth", mesh.MeshData([(x + px, y + py, z + 0.05) for px, py in robe], None, [(px, -py) for px, py in robe],
                                 [k for i in range(1, n - 1) for k in (0, i, i + 1)]), shade=0.45)


def manor() -> Build:
    """The great hall: panelled walls, tall moonlit windows between columns, portraits and chandeliers."""
    b = Build()
    z = WALL
    half = PERIOD / 2
    b.box("street", -half, half, -0.3, -0.004, z, BACK)
    b.box("cloth", -half, half, -0.02, 0.022, -4.9, -2.7, shade=0.8)                    # the runner
    for zz in (-4.82, -2.78):
        b.box("gold", -half, half, 0.0, 0.026, zz - 0.05, zz + 0.05, shade=0.5)
    b.box("paper", -half, half, 1.6, 10.4, z - 0.4, z, shade=lambda p: 0.55 + 0.45 * np.clip(p[:, 1] / 6, 0, 1))
    b.box("panel", -half, half, 0, 1.6, z - 0.4, z + 0.06)
    b.box("wood", -half, half, 1.55, 1.72, z, z + 0.16)
    b.box("wood", -half, half, 0, 0.28, z, z + 0.14)
    b.box("wood", -half, half, 9.5, 9.9, z, z + 0.4)
    bay = PERIOD / 8
    for k in range(8):
        x = -half + (k + 0.5) * bay
        for dx in np.arange(-bay / 2 + 0.55, bay / 2, 1.38):                              # panelling
            b.box("wood", x + dx - 0.5, x + dx + 0.5, 0.42, 1.42, z + 0.05, z + 0.1)
        if k % 2 == 0:
            gothic_window(b, x, 2.3, z + 0.02, 2.5, 6.2, "glass", "carved", 0.75, 4)
            for d in (-1, 1):                                                               # drawn curtains
                for f in range(4):
                    b.tube("cloth", [(0, 0.15, 0.13), (3.2, 0.1, 0.09), (6.3, 0.14, 0.13)], x + d * (1.62 + 0.2 * f), 1.9,
                           z + 0.24 + 0.05 * (f % 2), 8)
            b.rod("brass", (x - 2.4, 8.35, z + 0.32), (x + 2.4, 8.35, z + 0.32), 0.05)
        else:
            painting(b, x, 3.0, 1.7, 2.4, z + 0.02, k)
            painting(b, x + (1.75 if k % 4 == 1 else -1.75), 3.4, 0.9, 1.2, z + 0.02, 20 + k)
            for dx in (-2.55, 2.55):
                b.box("brass", x + dx - 0.05, x + dx + 0.05, 3.1, 3.6, z, z + 0.12)
                b.rod("brass", (x + dx, 3.2, z + 0.1), (x + dx, 3.3, z + 0.35), 0.025)
                candle(b, x + dx, 3.32, z + 0.35)
        cx = -half + k * bay                                                              # columns
        b.box("carved", cx - 0.46, cx + 0.46, 0, 0.5, z, z + 0.92)
        b.tube("carved", [(0, 0.4, 0.4), (0.12, 0.33, 0.33), (4.4, 0.29, 0.29), (8.3, 0.26, 0.26), (8.6, 0.42, 0.42)],
               cx, 0.5, z + 0.46, 14)
        b.box("carved", cx - 0.5, cx + 0.5, 9.05, 9.5, z, z + 1.0)
    for x in (-half + bay, -half + 3 * bay, -half + 5 * bay, -half + 7 * bay):
        chandelier(b, x, 6.7, -3.9, 10.4)
    return b


# ---------------------------------------------------------------------------- the roofs
CLOCK = (2.0, 7.5, -19.0, 6.2)               # the great clock's middle (x, y, z) and its radius


def roofs() -> Build:
    """A sea of slate below the clock tower, whose lit face fills the sky."""
    rng = np.random.default_rng(12)
    b = Build()
    cx, cy, cz, r = CLOCK
    # the tower
    w = r + 1.6
    b.box("stone", cx - w, cx + w, -14, cy + r + 1.2, cz - 10, cz - 0.4)
    for s in (-1, 1):
        b.box("carved", cx + s * w - 0.9, cx + s * w + 0.9, -14, cy + r + 2.0, cz - 1.6, cz + 0.4)
        cone(b, "slates", cx + s * w, cy + r + 2.0, cz - 0.6, 1.5, 4.5, 4)
    b.box("carved", cx - w - 0.5, cx + w + 0.5, cy + r + 0.8, cy + r + 1.5, cz - 10, cz + 0.2)
    cone(b, "slates", cx, cy + r + 1.5, cz - 5, w * 1.25, 14, 4, 0.05)
    # the face: a lit disc, a carved ring, numerals as bars; the hands are drawn apart so they can turn
    disc = mesh.cylinder(r - 0.35, 0.1, 64).transformed(m3.rotate_x(math.pi / 2))
    b.add("face", disc, m3.translate(cx, cy, cz - 0.05))
    b.add("carved", mesh.torus(r, 0.42, 72, 8).transformed(m3.rotate_x(math.pi / 2)), m3.translate(cx, cy, cz))
    b.add("brass", mesh.torus(r * 0.72, 0.07, 64, 6).transformed(m3.rotate_x(math.pi / 2)),
          m3.translate(cx, cy, cz + 0.05))
    for k in range(12):
        a = k * math.tau / 12
        d = np.array([math.sin(a), math.cos(a), 0])
        p = np.array([cx, cy, cz + 0.08])
        b.beam("iron", p + d * r * 0.76, p + d * r * 0.9, 0.34 if k % 3 == 0 else 0.18, 0.12)
    # roofs at every height, falling away into the mist
    for z, lo, hi, lit in ((-6.5, -5.5, -3.2, 0.4), (-12, -5.5, -1.5, 0.35)):
        x = -PERIOD / 2
        while x < PERIOD / 2 - 1:
            wd = min(rng.uniform(5.0, 8.5), PERIOD / 2 - x)
            if PERIOD / 2 - x - wd < 3.0:
                wd = PERIOD / 2 - x
            y = rng.uniform(lo, hi)
            b.box("stone", x, x + wd, y - 9, y, z - 5, z, shade=0.7)
            b.roof("slates", "wall", x, x + wd, y, z - 5, z, rng.uniform(2.0, 3.4), rng.random() < 0.5)
            c = x + wd * rng.uniform(0.25, 0.75)
            b.box("stone", c - 0.4, c + 0.4, y + 0.5, y + rng.uniform(3.6, 4.8), z - 3, z - 2.2)
            if rng.random() < lit * 2:
                window(b, x + wd / 2, y - 1.8, z + 0.02, 0.7, 1.0, "lit" if rng.random() < 0.6 else "dark")
            x += wd
    rooftops(b, -34, -6.0, rng, height=(5.0, 11.0), lit=0.2)
    rooftops(b, -60, -5.0, rng, height=(8.0, 16.0), lit=0.12)
    for x, z, sw, h, t in ((-24, -30, 5, 9, 10), (-11, -44, 5, 13, 12), (20, -34, 4.5, 8, 11), (28, -50, 6, 14, 13)):
        spire(b, x, z, sw, h, t, lit=True)
    return b


def clock_hands(t: float) -> list:
    """The clock's two hands at time ``t`` (seconds; an hour passes in a minute), as (length, width, matrix)."""
    cx, cy, cz, r = CLOCK
    out = []
    for turn, length, width in ((t / 60 + 0.15, r * 0.84, 0.26), (t / 720 + 0.94, r * 0.56, 0.42)):
        a = -turn * math.tau
        out.append((length, width, m3.translate(cx, cy, cz + 0.3) @ m3.rotate_z(a) @ m3.translate(0, length * 0.42, 0)
                    @ m3.scale(width, length * 1.16, 0.1)))
    return out


# ---------------------------------------------------------------------------- the vaults
def vaults() -> Build:
    """Catacombs: a blind arcade with skulls in its niches, tombs in the dark, crystals and roots."""
    rng = np.random.default_rng(14)
    b = Build()
    z, half = WALL, PERIOD / 2
    b.box("street", -half, half, -0.3, -0.004, z - 2.4, BACK)
    b.box("stone", -half, half, 0, 11, z - 2.8, z - 2.4, shade=0.5)
    bay = PERIOD / 10
    for k in range(10):
        x = -half + (k + 0.5) * bay
        pts = arch_points(bay - 1.7, 4.9, 2.9, 12, 0.35)
        b.add("carved", band(pts, 0.42, -0.5, 0.12), m3.translate(x, 0, z))
        # the wall round the arch: two piers and the spandrel above it
        pier = np.array(pts)
        for (ax, ay), (bx, by) in zip(pier[1:-1], pier[2:-1], strict=False):
            b.quad("stone", (x + ax, ay, z), (x + bx, by, z), (x + bx, 11, z), (x + ax, 11, z),
                   [(x + ax, -ay), (x + bx, -by), (x + bx, -11), (x + ax, -11)],
                   shade=lambda p: 1.0 - 0.75 * np.clip((p[:, 1] - 4) / 7, 0, 1))
        for s in (-1, 1):
            e = x + s * (bay - 1.7) / 2
            lo, hi = (e, x + bay / 2) if s > 0 else (x - bay / 2, e)
            b.box("stone", lo, hi, 0, 11, z - 1.0, z, shade=lambda p: 1.0 - 0.75 * np.clip((p[:, 1] - 4) / 7, 0, 1))
            b.box("carved", lo - 0.08 * (s > 0), hi + 0.08 * (s < 0), 2.8, 3.05, z - 0.4, z + 0.18)
        # what waits in the bay
        if k % 3 == 0:
            b.box("carved", x - 1.5, x + 1.5, 0, 0.95, z - 2.0, z - 0.7)
            b.box("carved", x - 1.65, x + 1.65, 0.95, 1.15, z - 2.15, z - 0.55)
        elif k % 3 == 1:
            for r, y in enumerate((0.5, 1.4, 2.3)):
                b.box("wood", x - 1.9, x + 1.9, y - 0.1, y, z - 1.9, z - 1.2)
                for sx in np.arange(x - 1.6, x + 1.7, 0.46):
                    if rng.random() < 0.85:
                        skull(b, sx, y, z - 1.4 + 0.05 * r, 0.36, rng.uniform(-0.5, 0.5))
        else:
            for _ in range(9):
                h, tilt = rng.uniform(0.7, 2.2), rng.uniform(-0.5, 0.5)
                b.add("crystal", mesh.tube([(0, 0.12, 0.12), (h * 0.8, 0.16, 0.16), (h, 0.01, 0.01)], 6),
                      m3.translate(x + rng.uniform(-1.3, 1.3), -0.1, z - 1.2 + rng.uniform(-0.5, 0.5))
                      @ m3.rotate_z(tilt) @ m3.rotate_x(rng.uniform(-0.2, 0.3)))
        cx = -half + k * bay
        b.tube("carved", [(0, 0.5, 0.5), (0.3, 0.36, 0.36), (5.6, 0.32, 0.32), (6.1, 0.62, 0.62), (7.5, 1.1, 0.9)], cx, 0,
               z + 0.4, 10)
    for _ in range(26):                                               # roots through the vault
        x, zz = rng.uniform(-half, half), rng.uniform(z + 0.2, -2.6)
        p = np.array([x, 10.0, zz])
        for k in range(5):
            q = p + np.array([rng.uniform(-0.3, 0.3), -rng.uniform(0.5, 1.0), rng.uniform(-0.1, 0.1)])
            b.rod("bark", p, q, 0.06 - 0.01 * k, 0.05 - 0.01 * k, 5)
            p = q
    return b


def skull(b: Build, x: float, y: float, z: float, s: float = 0.36, turn: float = 0.0) -> None:
    m = m3.translate(x, y, z) @ m3.rotate_y(turn) @ m3.scale(s)
    b.add("bone", mesh.sphere(0.5, 12, 8), m @ m3.translate(0, 0.58, 0) @ m3.scale(0.86, 0.84, 1.0))
    b.add("bone", mesh.box(0.44, 0.3, 0.4), m @ m3.translate(0, 0.17, 0.22))
    for d in (-0.2, 0.2):
        b.add("dark", mesh.sphere(0.13, 8, 6), m @ m3.translate(d, 0.52, 0.4))
    b.add("dark", mesh.sphere(0.06, 6, 4), m @ m3.translate(0, 0.36, 0.46))


# ---------------------------------------------------------------------------- the finale
def statue(b: Build, x: float, y: float, z: float, h: float = 2.6, mat: str = "carved") -> None:
    """A veiled mourner on a plinth."""
    b.box(mat, x - 0.5, x + 0.5, y, y + 0.7, z - 0.5, z + 0.5)
    b.box(mat, x - 0.58, x + 0.58, y + 0.7, y + 0.8, z - 0.58, z + 0.58)
    s = h - 0.8
    b.tube(mat, [(0, 0.42, 0.36), (s * 0.3, 0.32, 0.28), (s * 0.55, 0.24, 0.2), (s * 0.72, 0.29, 0.2),
                 (s * 0.8, 0.14, 0.13), (s * 0.84, 0.15, 0.16), (s * 0.94, 0.17, 0.18), (s, 0.05, 0.05)], x, y + 0.8, z, 12)
    b.rod(mat, (x - 0.25, y + 0.8 + s * 0.68, z), (x + 0.02, y + 0.8 + s * 0.5, z + 0.28), 0.08, 0.06)
    b.rod(mat, (x + 0.25, y + 0.8 + s * 0.68, z), (x + 0.02, y + 0.8 + s * 0.5, z + 0.28), 0.08, 0.06)


def column(b: Build, x, y, z, h, r=0.42, mat="marble", broken=False) -> None:
    b.box(mat, x - r * 1.5, x + r * 1.5, y, y + 0.3, z - r * 1.5, z + r * 1.5)
    b.tube(mat, [(0, r * 1.25, r * 1.25), (0.15, r, r), (h * 0.5, r * 0.95, r * 0.95), (h - 0.3, r * 0.84, r * 0.84)],
           x, y + 0.3, z, 14)
    if broken:
        b.tube(mat, [(0, r * 0.84, r * 0.84), (0.3, r * 0.5, r * 0.6)], x, y + h, z, 7, turn=0.4)
    else:
        b.tube(mat, [(0, r * 0.84, r * 0.84), (0.3, r * 1.35, r * 1.35), (0.42, r * 1.35, r * 1.35)], x, y + h, z, 14)
        b.box(mat, x - r * 1.5, x + r * 1.5, y + h + 0.42, y + h + 0.6, z - r * 1.5, z + r * 1.5)


def finale() -> Build:
    """A marble terrace above the clouds: a broken colonnade, veiled statues, and spires under a huge moon."""
    rng = np.random.default_rng(17)
    b = Build()
    half = PERIOD / 2
    b.box("street", -half, half, -0.5, -0.004, -8.0, BACK)
    b.box("marble", -half, half, -3.0, 0.06, -8.5, -8.0)
    n = 40                                                               # the balustrade along the drop
    for k in range(n):
        x = -half + (k + 0.5) * PERIOD / n
        b.tube("marble", [(0, 0.12, 0.12), (0.25, 0.17, 0.17), (0.5, 0.07, 0.07), (0.8, 0.12, 0.12)], x, 0.2, -7.7, 8)
    b.box("marble", -half, half, 0.0, 0.2, -7.95, -7.45)
    b.box("marble", -half, half, 1.0, 1.18, -8.0, -7.4)
    tall = [7.2, 7.2, 7.2, 4.4, 7.2, 7.2, 2.6, 7.2]
    for k, h in enumerate(tall):
        x = -half + (k + 0.5) * 8.0
        column(b, x, 0, -6.4, h, 0.46, broken=h < 7)
    for a, c in ((0, 2), (4, 5)):                                          # what is left of the entablature
        x0, x1 = -half + (a + 0.5) * 8 - 0.9, -half + (c + 0.5) * 8 + 0.9
        b.box("marble", x0, x1, 7.8, 8.4, -7.0, -5.8)
        b.box("marble", x0 - 0.2, x1 + 0.2, 8.4, 8.75, -7.25, -5.55)
    for k in range(4):
        statue(b, -half + 12 + k * 16, 0, -5.2, 3.0)
    # a ruined cathedral across the gulf, its rose window full of moonlight
    b.box("far", 4, 10, -20, 19, -44, -36)
    b.box("far", 22, 28, -20, 14, -44, -36)
    b.box("far", 10, 22, -20, 4, -44, -36)
    b.add("far", band(arch_points(12, 15, 7, 16, 0.9), 2.0, -3, 0), m3.translate(16, 4, -37))
    ring = mesh.torus(3.6, 0.4, 40, 6).transformed(m3.rotate_x(math.pi / 2))
    b.add("far", ring, m3.translate(16, 10.5, -37.5))
    for k in range(6):
        a = k * math.pi / 6
        d = np.array([math.cos(a), math.sin(a), 0]) * 3.6
        b.beam("far", np.array([16, 10.5, -37.5]) - d, np.array([16, 10.5, -37.5]) + d, 0.22, 0.2)
    cone(b, "far", 7, 19, -40, 4.4, 13, 4)
    for x, z, sw, h, t in ((-27, -34, 5, 9, 12), (-17, -52, 6, 15, 16), (-6, -60, 5, 11, 13), (31, -56, 5, 13, 14)):
        spire(b, x, z, sw, h, t, lit=True)
    for _ in range(7):                                                      # rocks adrift in the clouds
        x, y, z, s = rng.uniform(-half, half), rng.uniform(-3, 7), rng.uniform(-30, -16), rng.uniform(0.6, 1.7)
        b.tube("far", [(-s * 2.2, 0.05, 0.05), (-s, s * 0.7, s * 0.6), (0, s * 1.3, s), (0.2 * s, s * 1.2, s * 0.9)],
               x, y, z, 7)
    return b


BACKDROPS = {"town": town, "graveyard": graveyard, "manor": manor, "roofs": roofs, "vaults": vaults, "finale": finale}
