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
def arch_points(w: float, h: float, spring: float, n: int = 10) -> list:
    """The outline of a round-headed opening ``w`` wide and ``h`` high whose sides turn in at ``spring``, from the
    bottom left up and over to the bottom right."""
    pts = [(-w / 2, 0.0)]
    for i in range(n + 1):
        u = math.cos(math.pi * (1 - i / n))                       # even steps round the curve, so its shoulders are smooth
        pts.append((u * w / 2, spring + (h - spring) * math.sqrt(max(0.0, 1 - u * u))))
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


def tall_window(b: Build, x: float, y: float, z: float, w: float, h: float, glass: str, frame: str, bars: int = 3) -> None:
    """A tall round-headed window with a stone surround, a keystone, a mullion and transoms."""
    spring = h - w / 2
    out = arch_points(w, h, spring, 14)
    b.add(glass, fan(out, 0.0), m3.translate(x, y, z))
    b.add(frame, band(out, 0.2, -0.02, 0.18), m3.translate(x, y, z))
    b.box(frame, x - w / 2 - 0.3, x + w / 2 + 0.3, y - 0.18, y, z - 0.05, z + 0.3)
    b.box(frame, x - 0.13, x + 0.13, y + h - 0.06, y + h + 0.34, z, z + 0.24)
    b.box(frame, x - 0.04, x + 0.04, y, y + h * 0.99, z, z + 0.08)
    for k in range(1, bars + 1):
        yy = y + spring * k / bars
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


def turret(b: Build, x: float, z: float, w: float, h: float, top: float, mat: str = "far", lit: bool = False) -> None:
    """A round tower under a witch's hat of a roof, for skylines: a flared head, a pennant on its tip, and a window
    where somebody is still up."""
    r = w / 2
    b.tube(mat, [(0, r, r), (h + 6.8, r * 0.95, r * 0.95), (h + 7.5, r * 1.17, r * 1.17), (h + 8, r * 1.17, r * 1.17)], x, -8, z, 16)
    b.tube(mat, [(0, r * 1.42, r * 1.42), (top * 0.1, r * 1.16, r * 1.16), (top * 0.36, r * 0.68, r * 0.68),
                 (top * 0.7, r * 0.27, r * 0.27), (top, 0.05, 0.05)], x, h, z, 16)
    b.rod(mat, (x, h + top - 0.2, z), (x, h + top + w * 0.36, z), 0.05)
    tip = h + top + w * 0.34
    for flip in (1, -1):                                          # two sides of the same rag
        pts = [(x, tip, z), (x, tip - w * 0.17, z), (x + w * 0.42, tip - w * 0.11, z)]
        b.add(mat, mesh.MeshData(pts[::flip], None, [(0, 0), (0, 1), (1, 0)], [0, 1, 2]))
    if lit:
        window(b, x, h * 0.66, z + r + 0.03, w * 0.17, w * 0.32, "lit", mat)


def battlements(b: Build, x0: float, x1: float, y: float, z0: float, z1: float, mat: str = "far", step: float = 1.5) -> None:
    """The teeth along the top of a wall, seen from the front."""
    n = max(2, round((x1 - x0) / step))
    w = (x1 - x0) / (2 * n - 1)
    for k in range(n):
        b.box(mat, x0 + 2 * k * w, x0 + (2 * k + 1) * w, y, y + w * 1.1, z0, z1)


def rooftops(b: Build, z: float, base: float, rng, width=(6.0, 11.0), height=(3.0, 7.0), lit: float = 0.12, row=None, gap=None) -> None:
    """A far row of plain houses: walls, pitched roofs, chimneys and a few lit windows, in the haze's colour. ``row`` is
    how far it goes (from x, to x; all of it if not said) and ``gap`` where it stops for what stands behind it."""
    town, b = b, Build()
    x, end = row or (-PERIOD / 2, PERIOD / 2)
    while x < end - 2:
        w = min(rng.uniform(*width), end - x)
        h = rng.uniform(*height)
        b.box("far", x, x + w, base - 6, base + h, z - 6, z)
        b.roof("far", "far", x, x + w, base + h, z - 6, z, rng.uniform(2.0, 4.0), rng.random() < 0.5)
        cx = x + w * rng.uniform(0.2, 0.8)
        b.box("far", cx - 0.4, cx + 0.4, base + h, base + h + 4.0, z - 3.4, z - 2.6)
        for wy in np.arange(base + 0.6, base + h - 1.2, 2.2):
            for wx in np.arange(x + 1.0, x + w - 0.8, 1.7):
                if rng.random() < lit:
                    b.box("lit", wx, wx + 0.6, wy, wy + 0.9, z - 0.02, z + 0.03)
        if gap is None or x + w <= gap[0] or x >= gap[1]:
            for name, parts in b.parts.items():
                town.parts.setdefault(name, []).extend(parts)
        b = Build()
        x += w


def town() -> Build:
    """A street of leaning houses, and rooftops behind them (the town hall is a landmark, below)."""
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
    rooftops(b, -48, 2.0, rng, height=(8.0, 14.0), lit=0.08, gap=(-5.0, 10.0))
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
    elif kind == 1:                                           # a tall slab with square shoulders, and its lines of writing
        pts = [(-0.4, 0.0), (-0.4, 1.05), (-0.29, 1.05), (-0.29, 1.2), (-0.16, 1.34), (0.0, 1.39), (0.16, 1.34), (0.29, 1.2),
               (0.29, 1.05), (0.4, 1.05), (0.4, 0.0)]
        p.add("carved", fan(pts, 0.09))
        p.add("carved", band(pts, 0.0001, -0.09, 0.09))
        for k, half in enumerate((0.2, 0.26, 0.24, 0.15)):
            p.box("carved", -half, half, 0.94 - 0.13 * k, 0.975 - 0.13 * k, 0.08, 0.105)
        p.box("carved", -0.52, 0.52, 0, 0.18, -0.24, 0.24)
    elif kind == 2:                                           # a chest tomb
        p.box("carved", -0.9, 0.9, 0, 0.7, -0.42, 0.42)
        p.box("carved", -1.02, 1.02, 0.7, 0.86, -0.54, 0.54)
    else:                                                     # an obelisk
        p.box("carved", -0.42, 0.42, 0, 0.5, -0.42, 0.42)
        p.tube("carved", [(0, 0.38, 0.38), (1.7, 0.22, 0.22), (1.95, 0.02, 0.02)], 0, 0.5, 0, 4, turn=math.pi / 4)
    for k, d in p.meshes().items():
        b.add(k, d, lean, shade=lambda q: 0.45 + 0.55 * np.clip((q[:, 1] - y) / 0.8, 0, 1))


def barrow(b: Build, x: float, y: float, z: float, turn: float = 0.0) -> None:
    """The gravedigger's wheelbarrow, left where it stood, with the spade still in it."""
    p = Build()
    for s in (-1, 1):                                          # shafts and legs
        p.rod("beam", (-0.95, 0.52, s * 0.2), (0.62, 0.24, s * 0.09), 0.026)
        p.rod("beam", (-0.38, 0.42, s * 0.2), (-0.46, 0.0, s * 0.24), 0.024)
        p.quad("wood", *((q if s > 0 else p1) for q, p1 in zip(
            ((-0.5, 0.42, 0.2), (0.3, 0.32, 0.17), (0.5, 0.72, 0.27), (-0.62, 0.72, 0.3)),
            ((0.3, 0.32, -0.17), (-0.5, 0.42, -0.2), (-0.62, 0.72, -0.3), (0.5, 0.72, -0.27)), strict=True)))
    p.box("wood", -0.55, 0.36, 0.36, 0.42, -0.2, 0.2)
    p.box("wood", -0.6, -0.54, 0.4, 0.72, -0.26, 0.26, turn=0.2)
    p.box("wood", 0.36, 0.42, 0.34, 0.72, -0.24, 0.24, turn=-0.4)
    p.add("iron", mesh.torus(0.22, 0.03, 20, 6), m3.translate(0.68, 0.25, 0) @ m3.rotate_x(math.pi / 2))
    p.tube("wood", [(-0.05, 0.05, 0.05), (0.05, 0.05, 0.05)], 0.68, 0.25, 0, 8)
    p.tube("earth", [(0, 0.4, 0.2), (0.14, 0.3, 0.17), (0.26, 0.1, 0.08), (0.3, 0.02, 0.02)], -0.08, 0.6, 0, 9)   # a load of earth
    p.rod("wood", (-0.1, 0.75, 0.05), (-0.42, 1.52, 0.02), 0.022)                                                    # the spade
    p.rod("wood", (-0.5, 1.5, 0.02), (-0.35, 1.565, 0.02), 0.024)
    p.box("iron", -0.12, 0.06, 0.5, 0.82, 0.03, 0.055, turn=0.4)
    at = m3.translate(x, y, z) @ m3.rotate_y(turn)
    for k, d in p.meshes().items():
        b.add(k, d, at)


def graveyard() -> Build:
    """Rows of leaning stones under bare trees, and the gravedigger's cottage (the manor on its hill is a landmark, below)."""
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
    # the gravedigger's cottage: a low door, a window where a light is on, and a chimney that leans
    y = float(height(-9, -12)) - 0.2
    x0, x1, z = -12.0, -6.0, -11.2
    b.box("stone", x0 - 0.2, x1 + 0.2, y - 0.4, y + 0.25, -15.8, z + 0.2)
    b.box("stone", x0, x1, y + 0.2, y + 2.9, -15.6, z)
    b.roof("slates", "stone", x0, x1, y + 2.9, -15.6, z, 2.3, True, 0.45)
    b.box("beam", x0, x1, y + 2.72, y + 2.9, z - 0.05, z + 0.07)
    b.box("stone", -7.6, -6.8, y + 3.2, y + 6.1, -14.0, -13.2, turn=-0.04)
    b.box("carved", -7.62, -6.6, y + 6.0, y + 6.2, -14.1, -13.1, turn=-0.04)
    b.box("beam", -10.95, -9.65, y + 0.2, y + 2.4, z - 0.05, z + 0.08)                  # the door, on its two steps
    b.box("panel", -10.83, -9.77, y + 0.2, y + 2.28, z, z + 0.11)
    b.ball("brass", 0.05, -9.95, y + 1.2, z + 0.14, 8)
    b.box("carved", -11.1, -9.5, y - 0.2, y + 0.22, z, z + 0.7)
    window(b, -7.75, y + 1.05, z, 1.15, 1.15, "lit")
    b.rod("iron", (-9.25, y + 2.3, z), (-9.25, y + 2.38, z + 0.36), 0.02)                # and a lamp beside it
    b.tube("lamp", [(0, 0.07, 0.07), (0.22, 0.1, 0.1)], -9.25, y + 2.0, z + 0.36, 6)
    b.tube("iron", [(0, 0.13, 0.13), (0.1, 0.03, 0.03)], -9.25, y + 2.22, z + 0.36, 6)
    barrow(b, -4.6, float(height(-4.6, -10.6)), -10.6, 0.35)
    # pines on the hills
    for _ in range(46):
        x, z, h = rng.uniform(-PERIOD / 2, PERIOD / 2), rng.uniform(-58, -48), rng.uniform(7, 13)
        for k in range(3):
            cone(b, "far", x, 3.5 + h * 0.2 * k, z, h * (0.24 - 0.05 * k), h * 0.5, 6)
    return b


# ---------------------------------------------------------------------------- the manor
def gas_globe(b: Build, x, y, z, r: float = 0.17) -> None:
    """A gaslight: a big round globe of milk glass between a brass cup and a brass cap."""
    b.tube("brass", [(-0.1, 0.02, 0.02), (-0.02, 0.045, 0.045), (0.03, r * 0.8, r * 0.8), (0.05, r * 0.8, r * 0.8)], x, y, z, 8)
    b.ball("lamp", r, x, y + r * 0.85, z, 12)
    b.tube("brass", [(0, r * 0.5, r * 0.5), (0.03, r * 0.42, r * 0.42), (0.07, 0.02, 0.02)], x, y + r * 1.72, z, 8)


def chandelier(b: Build, x: float, y: float, z: float, top: float) -> None:
    """Gas globes on curling brass arms, eight below and five above, on a long pipe (``y`` is the lower ring)."""
    b.rod("brass", (x, y - 0.1, z), (x, top, z), 0.035)
    b.tube("brass", [(-0.3, 0.02, 0.02), (-0.2, 0.1, 0.1), (-0.05, 0.17, 0.17), (0.12, 0.08, 0.08), (0.62, 0.05, 0.05), (0.74, 0.13, 0.13),
                     (0.86, 0.05, 0.05)], x, y, z, 12)
    for r, dy, n in ((1.15, 0.0, 8), (0.62, 0.72, 5)):
        for k in range(n):
            a = (k + 0.5) * math.tau / n
            c, s = math.cos(a), math.sin(a)
            way = [(0.06, 0.0), (0.34 * r, -0.13), (0.7 * r, -0.12), (0.95 * r, 0.02), (r, 0.12)]          # out, down and up again
            for (r0, h0), (r1, h1) in zip(way, way[1:], strict=False):
                b.rod("brass", (x + r0 * c, y + dy + h0, z + r0 * s), (x + r1 * c, y + dy + h1, z + r1 * s), 0.02, sides=5)
            gas_globe(b, x + r * c, y + dy + 0.2, z + r * s)


def painting(b: Build, x: float, y: float, w: float, h: float, z: float, seed: int) -> None:
    """A gilt-framed portrait of somebody who owned the place: hair, a collar, sometimes a tall hat, and no face to speak of."""
    b.box("paper", x - w / 2, x + w / 2, y, y + h, z, z + 0.04, shade=lambda p: 0.42 - 0.24 * np.abs(p[:, 0] - x) / w)
    pts = [(-w / 2, 0), (-w / 2, h), (w / 2, h), (w / 2, 0), (-w / 2, 0)]
    for (ax, ay), (bx, by) in zip(pts, pts[1:], strict=False):
        lo, hi = (min(ax, bx) - 0.12, min(ay, by) - 0.12), (max(ax, bx) + 0.12, max(ay, by) + 0.12)
        b.box("gold", x + lo[0], x + hi[0], y + lo[1], y + hi[1], z, z + 0.12)
    rng = np.random.default_rng(seed)
    s = h * 0.13
    cy = y + h * 0.66
    at = x + rng.uniform(-0.05, 0.05) * w

    def flat(mat, dx, dy, rx, ry, dz, shade=None) -> None:
        b.add(mat, mesh.sphere(1.0, 14, 8), m3.translate(at + dx, cy + dy, z + dz) @ m3.scale(rx, ry, 0.012), shade)

    coat = [(-w * 0.4, 0), (w * 0.4, 0)] + [(w * 0.4 * math.cos(a), h * (0.24 + 0.24 * math.sin(a))) for a in np.linspace(0, math.pi, 11)]
    n = len(coat)
    b.add(("cloth", "earth")[seed % 3 == 1], mesh.MeshData([(x + px, y + py, z + 0.045) for px, py in coat], None, [(px, -py) for px, py in coat],
                                                          [k for i in range(1, n - 1) for k in (0, i, i + 1)]), shade=(0.45, 0.5, 0.2)[seed % 3])
    b.add("bone", mesh.MeshData([(at - s * 0.5, y + h * 0.5, z + 0.05), (at, y + h * 0.34, z + 0.05), (at + s * 0.5, y + h * 0.5, z + 0.05)],
                                None, [(0, 0), (0, 1), (1, 0)], [0, 1, 2]), shade=0.7)                             # the collar
    flat("bark", 0.0, s * 0.18, s * 0.98, s * 1.08, 0.05)                                                            # hair
    flat("bone", 0.0, 0.0, s * 0.74, s * 0.95, 0.062, 0.8)
    if seed % 2:
        b.box("iron", at - s * 1.3, at + s * 1.3, cy + s * 0.72, cy + s * 0.92, z + 0.06, z + 0.08)                  # the hat
        b.box("iron", at - s * 0.8, at + s * 0.8, cy + s * 0.9, cy + s * 2.0, z + 0.06, z + 0.08)
    else:
        flat("bark", 0.0, s * 1.2, s * 0.5, s * 0.42, 0.055)                                                         # or a bun


def manor() -> Build:
    """The great hall: panelled walls, tall moonlit windows between columns, portraits and gaslight."""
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
            tall_window(b, x, 2.3, z + 0.02, 2.5, 5.7, "glass", "carved", 4)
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
                b.rod("brass", (x + dx, 3.28, z + 0.1), (x + dx, 3.2, z + 0.26), 0.022)
                b.rod("brass", (x + dx, 3.2, z + 0.26), (x + dx, 3.32, z + 0.35), 0.022)
                gas_globe(b, x + dx, 3.42, z + 0.35)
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
        turret(b, x, z, sw, h, t, lit=True)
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
def strongbox(b: Build, x: float, z: float) -> None:
    """A great iron-bound chest that nobody has come back for, its lid not quite shut on what is in it."""
    b.box("wood", x - 1.15, x + 1.15, 0.08, 0.86, z - 0.6, z + 0.6)
    lid = [(math.cos(a) * 0.62, math.sin(a) * 0.42) for a in np.linspace(0, math.pi, 9)]
    at = m3.translate(x, 0.93, z - 0.6) @ m3.rotate_x(-0.16) @ m3.translate(0, 0, 0.6)
    rings = [[(e * 1.17, py, pz) for pz, py in lid] for e in (-1, 1)]
    b.add("wood", mesh.loft(rings), at)
    for e in (-0.95, 0.0, 0.95):
        b.box("iron", x + e - 0.08, x + e + 0.08, 0.05, 0.87, z - 0.63, z + 0.63)
        b.add("iron", mesh.loft([[(e + d, py * 1.06, pz * 1.04) for pz, py in lid] for d in (-0.08, 0.08)]), at)
    b.box("iron", x - 1.18, x + 1.18, 0.0, 0.12, z - 0.64, z + 0.64)
    b.box("gold", x - 1.05, x + 1.05, 0.84, 0.95, z - 0.5, z + 0.56)
    b.box("brass", x - 0.14, x + 0.14, 0.56, 0.84, z + 0.6, z + 0.68)
    b.ball("dark", 0.035, x, 0.72, z + 0.68, 6)


def vaults() -> Build:
    """The deep cellars: a blind arcade with skulls on its shelves, strongboxes in the dark, crystals and roots."""
    rng = np.random.default_rng(14)
    b = Build()
    z, half = WALL, PERIOD / 2
    b.box("street", -half, half, -0.3, -0.004, z - 2.4, BACK)
    b.box("stone", -half, half, 0, 11, z - 2.8, z - 2.4, shade=0.5)
    bay = PERIOD / 10
    for k in range(10):
        x = -half + (k + 0.5) * bay
        pts = arch_points(bay - 1.7, 4.9, 2.6, 14)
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
            strongbox(b, x, z - 1.35)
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
def knight(b: Build, x: float, y: float, z: float, h: float, mat: str, trim: str, plume: str) -> None:
    """A suit of armour ``h`` metres tall, standing easy: a halberd in one hand, the other on its shield."""
    p = Build()
    for s in (-1, 1):
        p.tube(mat, [(0, 0.1, 0.17), (0.07, 0.09, 0.14), (0.12, 0.075, 0.085)], s * 0.15, 0, 0.05, 9)            # feet and legs
        p.tube(mat, [(0, 0.075, 0.075), (0.2, 0.1, 0.1), (0.36, 0.075, 0.075), (0.42, 0.1, 0.105), (0.48, 0.085, 0.085),
                     (0.76, 0.125, 0.125)], s * 0.14, 0.1, 0, 9)
        p.tube(mat, [(0, 0.06, 0.06), (0.05, 0.15, 0.14), (0.14, 0.13, 0.13), (0.2, 0.03, 0.03)], s * 0.31, 1.32, 0, 10)   # shoulders
    p.tube(mat, [(0, 0.29, 0.2), (0.16, 0.2, 0.15), (0.22, 0.18, 0.14), (0.42, 0.26, 0.19), (0.6, 0.24, 0.17), (0.7, 0.1, 0.1)],
           0, 0.78, 0, 14)
    p.tube(trim, [(0, 0.2, 0.155), (0.05, 0.2, 0.155)], 0, 0.96, 0, 14)
    p.tube(mat, [(0, 0.1, 0.1), (0.06, 0.135, 0.145), (0.2, 0.14, 0.15), (0.3, 0.1, 0.11), (0.36, 0.02, 0.02)], 0, 1.46, 0, 12)
    p.box("dark", -0.095, 0.095, 1.6, 1.625, 0.1, 0.15)
    p.box(mat, -0.012, 0.012, 1.48, 1.82, 0.1, 0.165)
    p.tube(plume, [(0, 0.02, 0.03), (0.1, 0.035, 0.1), (0.22, 0.03, 0.12), (0.32, 0.01, 0.03)], 0, 1.8, -0.06, 8)
    for a, elbow, hand in (((-0.34, 1.38, 0), (-0.47, 1.12, 0.06), (-0.5, 1.02, 0.26)), ((0.34, 1.38, 0), (0.44, 1.1, 0.04), (0.33, 0.9, 0.27))):
        p.rod(mat, a, elbow, 0.07, 0.06, 8)
        p.rod(mat, elbow, hand, 0.062, 0.05, 8)
        p.ball(mat, 0.075, *elbow, 8)
        p.ball(mat, 0.07, *hand, 8)
    p.rod(trim, (-0.5, 0, 0.27), (-0.5, 2.0, 0.27), 0.022)                                                     # the halberd
    cone(p, mat, -0.5, 2.0, 0.27, 0.04, 0.34, 4, 0.004)
    axe = [(0.02, 0.1), (-0.1, 0.16), (-0.27, 0.24), (-0.3, 0.08), (-0.28, -0.08), (-0.1, 0.0), (0.02, 0.02)]
    p.add(mat, mesh.merge([fan(axe[::-1], 0.012), band(axe, 0.0001, -0.012, 0.012)]), m3.translate(-0.5, 1.8, 0.27))
    p.add(mat, mesh.tube([(0, 0.035, 0.012), (0.17, 0.003, 0.003)], 4), m3.translate(-0.48, 1.87, 0.27) @ m3.rotate_z(-math.pi / 2 - 0.3))
    shield = [(-0.25, 0.86), (0.0, 0.9), (0.25, 0.86), (0.25, 0.5), (0.18, 0.24), (0.0, 0.0), (-0.18, 0.24), (-0.25, 0.5), (-0.25, 0.86)]
    at = m3.translate(0.33, 0.02, 0.27) @ m3.rotate_x(-0.05)
    p.add(mat, fan(shield[:-1], 0.03), at)
    p.add(trim, band(shield, 0.03, -0.02, 0.05), at)
    place = m3.translate(x, y, z) @ m3.scale(h / 2.34)
    for k, d in p.meshes().items():
        b.add(k, d, place)


def statue(b: Build, x: float, y: float, z: float, h: float = 2.6, mat: str = "carved") -> None:
    """A stone knight on a plinth, still at its post."""
    b.box(mat, x - 0.5, x + 0.5, y, y + 0.7, z - 0.5, z + 0.5)
    b.box(mat, x - 0.58, x + 0.58, y + 0.7, y + 0.8, z - 0.58, z + 0.58)
    knight(b, x, y + 0.8, z, h - 0.8, mat, mat, mat)


def column(b: Build, x, y, z, h, r=0.42, mat="marble", broken=False) -> None:
    b.box(mat, x - r * 1.5, x + r * 1.5, y, y + 0.3, z - r * 1.5, z + r * 1.5)
    b.tube(mat, [(0, r * 1.25, r * 1.25), (0.15, r, r), (h * 0.5, r * 0.95, r * 0.95), (h - 0.3, r * 0.84, r * 0.84)],
           x, y + 0.3, z, 14)
    if broken:
        b.tube(mat, [(0, r * 0.84, r * 0.84), (0.3, r * 0.5, r * 0.6)], x, y + h, z, 7, turn=0.4)
    else:
        b.tube(mat, [(0, r * 0.84, r * 0.84), (0.3, r * 1.35, r * 1.35), (0.42, r * 1.35, r * 1.35)], x, y + h, z, 14)
        b.box(mat, x - r * 1.5, x + r * 1.5, y + h + 0.42, y + h + 0.6, z - r * 1.5, z + r * 1.5)


def castle(b: Build) -> None:
    """The Regent's castle across the gulf, awake: round towers, a wall with teeth, a hall with every window lit, and the
    long bridge that leads to it from both sides."""
    b.box("far", 6.5, 27.0, -20, 6.5, -44, -39.5)                                  # the wall between the towers
    b.box("far", 6.5, 27.0, 5.9, 6.5, -39.7, -39.1)
    battlements(b, 6.5, 27.0, 6.5, -39.9, -39.2)
    b.box("far", 10.5, 23.0, -20, 12.0, -50, -44)                                  # the hall behind it
    b.roof("far", "far", 10.5, 23.0, 12.0, -50, -44, 4.4, True)
    for k in range(5):
        x = 12.2 + 2.3 * k
        b.add("lit", fan(arch_points(1.0, 2.9, 2.4, 10), 0.0), m3.translate(x, 8.2, -43.96))
        b.box("far", x - 0.04, x + 0.04, 8.2, 11.1, -43.97, -43.9)
        b.box("far", x - 0.5, x + 0.5, 9.7, 9.78, -43.97, -43.9)
    b.tube("far", [(0, 3.3, 3.3), (37.0, 3.1, 3.1), (38.2, 3.9, 3.9), (39.0, 3.9, 3.9)], 14.0, -20, -52, 18)       # the great tower, flat on top
    for k in range(9):
        a = k * math.tau / 9
        b.box("far", 14.0 + 3.6 * math.sin(a) - 0.6, 14.0 + 3.6 * math.sin(a) + 0.6, 19.0, 20.3, -52 + 3.6 * math.cos(a) - 0.4,
              -52 + 3.6 * math.cos(a) + 0.4)
    window(b, 14.0, 15.2, -48.7, 0.8, 1.5, "lit", "far")
    turret(b, 6.6, -40.5, 5.2, 10.5, 9.5, lit=True)
    turret(b, 27.0, -40.5, 5.8, 13.0, 11.0, lit=True)
    turret(b, 21.5, -49, 4.0, 18.0, 9.0, lit=True)
    # the bridge: round arches on tall piers, right round to the next stretch of it
    span = (PERIOD - (24.4 - 9.2)) / 8
    for k in range(8):
        x = 24.4 + (k + 0.5) * span
        x -= PERIOD if x > PERIOD / 2 else 0.0
        pts = arch_points(span - 1.5, 1.0, -2.4, 12)[1:-1]
        lead = [(-span / 2, pts[0][1]), *pts, (span / 2, pts[-1][1])]
        for (ax, ay), (bx, by) in zip(lead, lead[1:], strict=False):
            b.quad("far", (x + ax, ay, -40), (x + bx, by, -40), (x + bx, 2.6, -40), (x + ax, 2.6, -40))
        b.box("far", x - span / 2 - 0.76, x - span / 2 + 0.76, -20, -2.3, -42.5, -39.6)
        b.box("far", x - span / 2, x + span / 2, 2.0, 2.6, -42.6, -39.7)
        battlements(b, x - span / 2 + 0.3, x + span / 2 - 0.3, 2.6, -40.2, -39.8)


def finale() -> Build:
    """A marble terrace above the clouds: a broken colonnade, stone knights, and the Regent's castle under a huge moon."""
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
    castle(b)
    for x, z, sw, h, t in ((-26, -52, 5, 9, 11), (-14, -60, 6, 15, 13), (-4, -56, 4.4, 9, 10)):               # and what it keeps watch with
        turret(b, x, z, sw, h, t, lit=True)
    for _ in range(7):                                                      # rocks adrift in the clouds
        x, y, z, s = rng.uniform(-half, half), rng.uniform(-3, 7), rng.uniform(-30, -16), rng.uniform(0.6, 1.7)
        b.tube("far", [(-s * 2.2, 0.05, 0.05), (-s, s * 0.7, s * 0.6), (0, s * 1.3, s), (0.2 * s, s * 1.2, s * 0.9)],
               x, y, z, 7)
    return b


# ---------------------------------------------------------------------------- landmarks
def town_hall() -> Build:
    """The town hall and its clock tower, over the roofs."""
    b = Build()
    # the town hall: a long slate roof with chimneys, and in its middle the tower with the clock, which is always lit
    b.box("far", -10, 15, 0, 12.5, -66, -56)
    b.roof("far", "far", -10, 15, 12.5, -66, -56, 4.5, True)
    for x in (-7.5, -4.0, 9.0, 12.5):
        b.box("far", x - 0.7, x + 0.7, 13, 19.5, -62, -60.6)
        b.box("far", x - 0.9, x + 0.9, 19.5, 20.0, -62.2, -60.4)
    x, y, z, face = 2.5, 20.6, -58, -54.7
    b.box("far", x - 3.3, x + 3.3, 0, 23.4, z - 3.3, z + 3.3)
    b.box("far", x - 3.9, x + 3.9, 23.4, 24.1, z - 3.9, z + 3.9)
    b.tube("far", [(0, 5.1, 5.1), (0.9, 4.3, 4.3), (3.3, 3.2, 3.2), (3.5, 3.5, 3.5), (3.7, 3.5, 3.5), (4.4, 1.6, 1.6), (5.0, 0.2, 0.2)], x,
           24.1, z, 4, turn=math.pi / 4)
    b.box("far", x - 0.8, x + 0.8, 24.5, 26.2, z, z + 3.3)                                # the watchman's dormer, a lamp in it
    b.roof("far", "far", x - 0.8, x + 0.8, 26.2, z, z + 3.3, 0.8, False, 0.12)
    b.box("lit", x - 0.45, x + 0.45, 24.8, 25.9, z + 3.3, z + 3.33)
    b.rod("far", (x, 29.0, z), (x, 31.0, z), 0.08)
    b.add("lit", mesh.cylinder(1.95, 0.2, 36), m3.translate(x, y, face) @ m3.rotate_x(math.pi / 2))
    b.add("far", mesh.torus(2.1, 0.22, 36, 6), m3.translate(x, y, face + 0.1) @ m3.rotate_x(math.pi / 2))
    for k in range(12):
        d = np.array([math.sin(k * math.tau / 12), math.cos(k * math.tau / 12), 0.0])
        b.beam("far", np.array([x, y, face + 0.14]) + d * 1.45, np.array([x, y, face + 0.14]) + d * 1.75, 0.2 if k % 3 == 0 else 0.1, 0.06)
    b.beam("far", (x - 0.1, y - 0.3, face + 0.2), (x + 0.48, y + 1.35, face + 0.2), 0.14, 0.1)
    b.beam("far", (x + 0.25, y - 0.1, face + 0.2), (x - 0.8, y + 0.5, face + 0.2), 0.2, 0.1)
    return b


def far_manor() -> Build:
    """The manor waiting on its hill behind the graves."""
    b = Build()
    # the manor on its hill, the next stage but nobody knows it yet: gables, crooked chimneys, a turret, three windows lit
    y = 3.4
    b.box("far", 7.5, 19.5, y - 4, y + 7.5, -47, -41)
    b.roof("far", "far", 7.5, 19.5, y + 7.5, -47, -41, 2.6, True)
    for x0, x1, h, rise in ((8.0, 12.4, 9.2, 5.0), (14.8, 17.8, 7.9, 4.2)):               # the gables that face you
        b.box("far", x0, x1, y - 4, y + h, -42, -40)
        b.roof("far", "far", x0, x1, y + h, -44, -40, rise, False)
    for x, h, lean in ((13.5, 5.6, 0.05), (18.9, 4.6, -0.09)):
        b.box("far", x - 0.45, x + 0.45, y + 8.5, y + 8.5 + h, -44.5, -43.6, turn=lean)
        b.box("far", x - 0.62 - lean * 2, x + 0.62 - lean * 2, y + 8.3 + h, y + 8.7 + h, -44.7, -43.4, turn=lean)
    turret(b, 21.0, -43, 4.6, y + 10.5, 9.0, lit=True)
    turret(b, 6.2, -44, 3.0, y + 8.0, 6.0)
    for x, wy, z in ((10.2, y + 9.0, -40), (16.3, y + 4.6, -40), (9.2, y + 3.4, -40)):
        window(b, x, wy, z + 0.03, 0.95, 1.7, "lit", "far")
    for x, wy, z in ((11.2, y + 3.4, -40), (13.6, y + 3.6, -41), (18.7, y + 3.6, -41), (16.3, y + 0.8, -40)):
        window(b, x, wy, z + 0.03, 0.95, 1.7, "dark", "far")
    return b


def town_gate() -> Build:
    """The old town gate, where the town hall is not: two round towers with witches' hats, a guardroom between them."""
    b = Build()
    rooftops(b, -48.2, 2.0, np.random.default_rng(3), width=(5.0, 7.0), height=(7.0, 10.0), lit=0.08, row=(-10.0, 14.0))
    b.box("far", -2.5, 7.5, 0, 17.0, -58, -54)
    battlements(b, -2.5, 7.5, 17.0, -58, -54)
    turret(b, -3.6, -56, 5.0, 19.5, 8.5, lit=True)
    turret(b, 8.6, -56, 5.0, 18.0, 8.0)
    for x in (0.4, 2.5, 4.6):
        b.box("lit", x - 0.4, x + 0.4, 13.6, 15.2, -54.0, -53.96)
    return b


def more_pines() -> Build:
    """The wood that stands where the manor does not."""
    b, rng = Build(), np.random.default_rng(4)
    for x in np.arange(4.0, 24.0, 1.7):
        x, z, h = x + rng.uniform(-0.8, 0.8), rng.uniform(-48, -41), rng.uniform(7, 12)
        for k in range(3):
            cone(b, "far", x, 2.6 + h * 0.2 * k, z, h * (0.24 - 0.05 * k), h * 0.5, 6)
    return b


# what there is only one of in sight at a time: one stands in the even stretches of a place, another (or a wood) in the odd ones
LANDMARKS = {"town": (town_gate, town_hall), "graveyard": (far_manor, more_pines)}
BACKDROPS = {"town": town, "graveyard": graveyard, "manor": manor, "roofs": roofs, "vaults": vaults, "finale": finale}
