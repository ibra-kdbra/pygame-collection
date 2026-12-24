"""The ground of Marble Garden's courses in 3D: a slab of earth floating in the sky, cut out of the game's own grid.

The lawn, the holes and the water are one flat surface whose outlines are drawn from the course's cells and rounded
off, so a single hole comes out round and a row of them as one long gap. A hole goes right through: what shows in it
is the sky far below. Nothing here moves the edges the game plays with by more than a few centimetres.

Everything is built for a board in its own frame: one cell is one metre, x is right, y up, z towards the player, and
the origin is the middle of the board, on the lawn. No OpenGL is used, so gardens can be built on another thread.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import mesh

F32 = np.float32
FINE = 10                      # outline samples along a cell
RIM = 0.095                    # the stone edge round a hole
SHORE = 0.07                   # and round the water
KERB = 0.27                    # the low wall round the board: how wide, and how high
KERB_H = 0.21
MARGIN = 1.15                  # the wild border outside it, at its widest
THICK = 0.4                    # how thick the slab is at a hole
HEDGE_H = 0.56                 # as high as the classic game's
CUP_R = 0.345                  # the golden hole's mouth
WATER_Y = -0.035
BED_Y = -0.1


# ---------------------------------------------------------------------------- outlines
def _probit(f) -> np.ndarray:
    """How far, in widths of the blur, a point is from the edge of what was blurred to ``f``."""
    x = np.clip(2.0 * np.asarray(f, np.float64) - 1.0, -0.99999, 0.99999)
    ln = np.log(1 - x * x)
    a = 0.147
    k = 2 / (math.pi * a) + ln / 2
    return np.sign(x) * np.sqrt(np.maximum(np.sqrt(k * k - ln / a) - k, 0.0)) * math.sqrt(2)


def _blur(img, sigma: float) -> np.ndarray:
    r = int(math.ceil(sigma * 3.5))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    pad = np.pad(img, r, mode="edge")
    pad = np.apply_along_axis(np.convolve, 0, pad, k, "valid")
    return np.apply_along_axis(np.convolve, 1, pad, k, "valid")


class Plan:
    """The outlines of a course, sampled ``FINE`` times along a cell: how far each point is from the nearest hole, the
    water, the cup and the island's edge. Positive is dry land."""

    def __init__(self, course, seed: int = 0):
        self.course = c = course
        self.W, self.H = c.w, c.h
        m = self.border = MARGIN + 0.25
        self.nx, self.nz = round((c.w + 2 * m) * FINE) + 1, round((c.h + 2 * m) * FINE) + 1
        self.x = np.linspace(-c.w / 2 - m, c.w / 2 + m, self.nx)
        self.z = np.linspace(-c.h / 2 - m, c.h / 2 + m, self.nz)
        self.gx, self.gz = np.meshgrid(self.x, self.z)
        self.hole = self._from_cells(c.holes, 0.22) + 0.085   # as wide as the fall, with its stone edge inside the cell
        self.water = self._from_cells(c.ramps, 0.1) + 0.06
        ex, ez = self.at(c.exit)
        self.cup = np.hypot(self.gx - ex, self.gz - ez) - CUP_R
        # the island's edge: the board and its kerb, then a border that comes and goes
        rng = np.random.default_rng(seed + 11)
        qx, qz = np.abs(self.gx) - (c.w / 2 + 0.2), np.abs(self.gz) - (c.h / 2 + 0.2)
        r = 0.5
        out = np.hypot(np.maximum(qx + r, 0), np.maximum(qz + r, 0)) + np.minimum(np.maximum(qx, qz) + r, 0) - r
        turn = np.arctan2(self.gz * c.w / c.h, self.gx)
        wave = sum(np.sin(turn * n + rng.uniform(0, math.tau)) * a for n, a in ((3, 0.12), (7, 0.1), (13, 0.07), (23, 0.05), (41, 0.03)))
        self.edge = MARGIN - 0.42 + wave * 0.9 - out
        self.grad = {k: np.gradient(getattr(self, k), self.z, self.x) for k in ("hole", "water", "edge")}

    def at(self, cell) -> tuple[float, float]:
        """The middle of a cell, in the board's own frame."""
        return cell[0] + 0.5 - self.W / 2, cell[1] + 0.5 - self.H / 2

    def _from_cells(self, cells, soft: float) -> np.ndarray:
        """Distance to the nearest of ``cells`` (negative inside), their corners rounded by ``soft``."""
        if not cells:
            return np.full((self.nz, self.nx), 9.0)
        over = 4
        sx = (np.arange((self.nx - 1) * over) + 0.5) / (FINE * over) - self.border
        sz = (np.arange((self.nz - 1) * over) + 0.5) / (FINE * over) - self.border
        mask = np.zeros((self.H + 2, self.W + 2))
        for i, j in cells:
            mask[j + 1, i + 1] = 1.0
        full = mask[np.clip(np.floor(sz).astype(int) + 1, 0, self.H + 1)][:, np.clip(np.floor(sx).astype(int) + 1, 0, self.W + 1)]
        # averaged down to one sample a grid step, then read at the grid's own points, half a step off
        small = full.reshape(self.nz - 1, over, self.nx - 1, over).mean(axis=(1, 3))
        soft_ = np.pad(_blur(small, soft * FINE), 1, mode="edge")
        f = 0.25 * (soft_[:-1, :-1] + soft_[1:, :-1] + soft_[:-1, 1:] + soft_[1:, 1:])
        return -_probit(f) * soft

    def sample(self, name: str, x, z) -> np.ndarray:
        """One of the distances anywhere on the island."""
        g = getattr(self, name)
        u = np.clip((np.asarray(x) - self.x[0]) * FINE, 0, self.nx - 1.001)
        v = np.clip((np.asarray(z) - self.z[0]) * FINE, 0, self.nz - 1.001)
        i, j = u.astype(int), v.astype(int)
        fu, fv = u - i, v - j
        return ((g[j, i] * (1 - fu) + g[j, i + 1] * fu) * (1 - fv) + (g[j + 1, i] * (1 - fu) + g[j + 1, i + 1] * fu) * fv)


# ---------------------------------------------------------------------------- cutting a surface along an outline
def _clip(tri, f):
    """The part of the triangles (T x 3 x K) where ``f`` (T x 3) is above 0, and the edges cut along it (S x 2 x K)."""
    n = (f > 0).sum(axis=1)
    out, cut = [tri[n == 3]], []
    for count in (1, 2):
        pick = n == count
        t, g = tri[pick], f[pick]
        if not len(t):
            continue
        lone = (g > 0) if count == 1 else (g <= 0)               # the corner on its own side goes first
        k = lone.argmax(axis=1)
        order = (k[:, None] + np.arange(3)) % 3
        rows = np.arange(len(t))[:, None]
        t, g = t[rows, order], g[rows, order]
        ab = t[:, 0] + (t[:, 1] - t[:, 0]) * (g[:, 0] / (g[:, 0] - g[:, 1]))[:, None]
        ac = t[:, 0] + (t[:, 2] - t[:, 0]) * (g[:, 0] / (g[:, 0] - g[:, 2]))[:, None]
        if count == 1:
            out.append(np.stack([t[:, 0], ab, ac], axis=1))
            cut.append(np.stack([ab, ac], axis=1))
        else:
            out += [np.stack([ab, t[:, 1], t[:, 2]], axis=1), np.stack([ab, t[:, 2], ac], axis=1)]
            cut.append(np.stack([ac, ab], axis=1))
    return np.concatenate(out), np.concatenate(cut) if cut else np.zeros((0, 2, tri.shape[2]))


def region(plan: Plan, *fields):
    """The triangles (T x 3 x 2: x, z) of the island where every one of ``fields`` (grids) is above 0, wound to face
    up, and the lines along which each of them cut it."""
    P = np.stack([plan.gx, plan.gz, *fields], axis=-1)
    low = np.minimum.reduce(fields)
    some = np.maximum.reduce([low[:-1, :-1], low[1:, :-1], low[:-1, 1:], low[1:, 1:]]) > -0.15
    a, b, c, d = P[:-1, :-1][some], P[:-1, 1:][some], P[1:, :-1][some], P[1:, 1:][some]
    tri = np.concatenate([np.stack([a, c, b], axis=1), np.stack([b, c, d], axis=1)])
    cuts = []
    for k in range(len(fields)):
        tri, cut = _clip(tri, tri[:, :, 2 + k])
        cuts.append(cut)
        for j in range(k):                                        # later cuts shorten the lines of the earlier ones
            cuts[j] = _shorten(cuts[j], 2 + k)
    return tri[:, :, :2], [q[:, :, :2] for q in cuts]


def _shorten(lines, k: int) -> np.ndarray:
    f = lines[:, :, k]
    keep = (f > 0).any(axis=1)
    p, f = lines[keep].copy(), f[keep]
    for i in (0, 1):
        out = f[:, i] <= 0
        t = (f[out, i] / (f[out, i] - f[out, 1 - i]))[:, None]
        p[out, i] = p[out, i] + (p[out, 1 - i] - p[out, i]) * t
    return p


def flat(tri, y=0.0, normals=None, tile: float = 1.0) -> mesh.MeshData:
    """A level surface out of triangles (T x 3 x 2), its picture laid straight down on it."""
    p = tri.reshape(-1, 2)
    y = np.broadcast_to(np.asarray(y, np.float64), (len(p),))
    if normals is None:
        normals = np.tile(np.array([[0.0, 1.0, 0.0]]), (len(p), 1))
    # the same corners meet in several triangles: keep each once
    key = np.round(np.column_stack([p, y]) * 4096).astype(np.int64)
    _, first, back = np.unique(key, axis=0, return_index=True, return_inverse=True)
    n = np.asarray(normals)[first]
    q = p[first]
    tan = np.tile(np.array([[1.0, 0.0, 0.0, 1.0]]), (len(first), 1))
    return mesh.MeshData(np.column_stack([q[:, 0], y[first], q[:, 1]]), n, q / tile, back.reshape(-1).astype(np.uint32), tan)


def _slope(plan: Plan, name: str, p):
    """Which way the ground lies from an outline: the unit vector that leads away from it, at each point (N x 2)."""
    dz, dx = plan.grad[name]
    keep = plan.__dict__
    u = {}
    for k, g in (("_gx", dx), ("_gz", dz)):
        keep[k] = g
        u[k] = plan.sample(k, p[:, 0], p[:, 1])
        del keep[k]
    d = np.column_stack([u["_gx"], u["_gz"]])
    return d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)


# ---------------------------------------------------------------------------- the pieces of the ground
def lawn(plan: Plan) -> mesh.MeshData:
    """The turf, on the board and in the border round it, rolling over at the island's edge."""
    tri, _ = region(plan, plan.hole - RIM, plan.water - SHORE, plan.cup - 0.02, plan.edge)
    p = tri.reshape(-1, 2)
    d = np.clip(plan.sample("edge", p[:, 0], p[:, 1]) / 0.3, 0, 1)
    away = _slope(plan, "edge", p)
    fall = 2 * 0.13 / 0.3 * (1 - d)
    n = np.column_stack([-away[:, 0] * fall, np.ones(len(p)), -away[:, 1] * fall])
    return flat(tri, -0.13 * (1 - d) ** 2, n / np.linalg.norm(n, axis=1, keepdims=True))


def edging(plan: Plan) -> mesh.MeshData | None:
    """The stone edge round every hole and along the water, a finger's breadth proud of the grass."""
    parts = []
    for name, wide, others in (("hole", RIM, (plan.water,)), ("water", SHORE, (plan.hole - RIM,))):
        d = getattr(plan, name)
        if d.min() > 0:
            continue
        # two thin slopes and a flat top
        bevel = 0.018
        for lo, hi, y0, y1 in ((0.0, bevel, 0.0, 0.022), (bevel, wide - bevel, 0.022, 0.022), (wide - bevel, wide, 0.022, -0.004)):
            tri, _ = region(plan, d - lo, hi - d, *others, plan.edge)
            if not len(tri):
                continue
            p = tri.reshape(-1, 2)
            k = np.clip((plan.sample(name, p[:, 0], p[:, 1]) - lo) / (hi - lo), 0, 1)
            away = _slope(plan, name, p)
            up = (y1 - y0) / (hi - lo)
            n = np.column_stack([-away[:, 0] * up, np.ones(len(p)), -away[:, 1] * up])
            parts.append(flat(tri, y0 + (y1 - y0) * k, n / np.linalg.norm(n, axis=1, keepdims=True), 0.8))
    return mesh.merge(parts) if parts else None


def _drop(plan: Plan, name: str, lines, top: float, bottom, tile: float = 1.0) -> mesh.MeshData:
    """A wall straight down from an outline, facing away from the land: ``bottom`` is a height or a function of (x, z)."""
    p = lines.reshape(-1, 2)
    n2 = -_slope(plan, name, p)
    low = bottom(p[:, 0], p[:, 1]) if callable(bottom) else np.full(len(p), bottom)
    u = p[:, 0] * np.abs(n2[:, 1]) + p[:, 1] * np.abs(n2[:, 0])
    pos = np.concatenate([np.column_stack([p[:, 0], np.full(len(p), top), p[:, 1]]), np.column_stack([p[:, 0], low, p[:, 1]])])
    nor = np.tile(np.column_stack([n2[:, 0], np.zeros(len(p)), n2[:, 1]]), (2, 1))
    uv = np.concatenate([np.column_stack([u, np.full(len(p), -top)]), np.column_stack([u, -low])]) / tile
    i = np.arange(0, len(p), 2)
    a, b, c, d = i, i + 1, i + len(p), i + len(p) + 1
    idx = np.stack([a, c, b, b, c, d], axis=1).reshape(-1)
    # the cut runs with the land on its left or its right: turn each piece to face the open side
    face = np.cross(pos[c] - pos[a], pos[b] - pos[a])
    wrong = (face * nor[a]).sum(axis=1) < 0
    q = idx.reshape(-1, 6)
    q[wrong] = q[wrong][:, [0, 2, 1, 3, 5, 4]]
    return mesh.MeshData(pos, nor, uv, q.reshape(-1).astype(np.uint32))


def _ragged(seed: int, deep: float, wild: float):
    rng = np.random.default_rng(seed)
    w = rng.uniform(2, 9, (6, 2)) * rng.choice((-1, 1), (6, 2))
    ph = rng.uniform(0, math.tau, 6)
    return lambda x, z: -deep - wild * np.abs(sum(np.sin(x * a + z * b + p) for (a, b), p in zip(w, ph, strict=True))) / 3


def shafts(plan: Plan) -> mesh.MeshData | None:
    """The cut sides of the slab that show inside the holes."""
    if plan.hole.min() > 0:
        return None
    _, (cut, *_rest) = region(plan, plan.hole, plan.edge)
    return _drop(plan, "hole", cut, 0.0, _ragged(5, THICK, 0.16))


def cliff(plan: Plan, seed: int = 0) -> mesh.MeshData:
    """The island's earth and rock below the border: a rough drop of a metre, then away and in under it.

    It stays under the border, and below a metre it never swells out again: either would show through a hole at the
    edge of the board."""
    _, (cut, *_rest) = region(plan, plan.edge)
    p = cut.reshape(-1, 2)
    away = _slope(plan, "edge", p)
    rng = np.random.default_rng(seed + 3)
    turn = np.arctan2(p[:, 1] * plan.W / plan.H, p[:, 0])
    down = np.array([0.13, 0.22, 0.42, 0.7, 1.05, 1.4])
    waves = [(rng.integers(4, 60), rng.uniform(0, 5), rng.uniform(0, math.tau)) for _ in range(9)]
    along = p[:, 0] * np.abs(away[:, 1]) + p[:, 1] * np.abs(away[:, 0])
    rings, inward = [], 0.0
    for k, y in enumerate(down):
        bump = sum(np.abs(np.sin(turn * n * 0.5 + y * f + a)) / (1 + 0.05 * n) for n, f, a in waves) / 4
        last, inward = inward, 0.4 * max(0.0, y - 1.0) + (0.34 * bump - 0.16) * (min(1.0, y / 0.5) if k else 0.0)
        if y > 1.0:
            inward = np.maximum(inward, last)
        q = p + away * np.broadcast_to(inward, (len(p),))[:, None]
        rings.append(np.column_stack([q[:, 0], np.full(len(p), -y), q[:, 1], along, np.full(len(p), y)]))
    tris = []
    for hi, lo in zip(rings, rings[1:], strict=False):
        a, b, c, d = hi[0::2], hi[1::2], lo[0::2], lo[1::2]
        wrong = (np.cross(c[:, :3] - a[:, :3], b[:, :3] - a[:, :3])[:, [0, 2]] * -away[0::2]).sum(axis=1) < 0
        t = np.concatenate([np.stack([a, c, b], axis=1), np.stack([b, c, d], axis=1)])
        wrong = np.concatenate([wrong, wrong])
        t[wrong] = t[wrong][:, [0, 2, 1]]
        tris.append(t)
    v = np.concatenate(tris).reshape(-1, 5)
    idx = np.arange(len(v), dtype=np.uint32)
    return mesh.MeshData(v[:, :3], mesh.flat_normals(v[:, :3], idx), v[:, 3:], idx)


def bed(plan: Plan) -> mesh.MeshData | None:
    """The bottom and the sides of the water."""
    if plan.water.min() > 0:
        return None
    tri, _ = region(plan, -plan.water)
    _, (cut, *_rest) = region(plan, plan.water)
    return mesh.merge([flat(tri, BED_Y), _drop(plan, "water", cut, 0.0, BED_Y)])


# ---------------------------------------------------------------------------- blocks and leaves
def block(w: float, h: float, d: float, bevel: float = 0.02) -> mesh.MeshData:
    """A block of stone standing on y = 0 with its top edges taken off."""
    x, z, b = w / 2, d / 2, bevel
    rings = [np.array([(-x, y, z), (x, y, z), (x, y, -z), (-x, y, -z)]) for y in (0.0, h - b)]
    top = np.array([(-x + b, h, z - b), (x - b, h, z - b), (x - b, h, -z + b), (-x + b, h, -z + b)])
    pos, idx = [], []

    def quad(a, b_, c, e):
        k = len(pos)
        pos.extend((a, b_, c, e))
        idx.extend((k, k + 1, k + 2, k, k + 2, k + 3))

    for lo, hi in ((rings[0], rings[1]), (rings[1], top)):
        for i in range(4):
            j = (i + 1) % 4
            quad(lo[i], lo[j], hi[j], hi[i])
    quad(*top)
    pos = np.array(pos)
    n = mesh.flat_normals(pos, idx)
    side = np.abs(n[:, 1]) < 0.9
    uv = np.where(side[:, None], np.column_stack([pos[:, 0] + pos[:, 2], -pos[:, 1]]), pos[:, [0, 2]])
    return mesh.MeshData(pos, n, uv, np.array(idx, np.uint32))


def kerb(plan: Plan, seed: int = 0) -> mesh.MeshData:
    """The low wall of cut stones round the board: what stops the marble at its edge."""
    from ...engine import math3d as m3

    rng = np.random.default_rng(seed + 21)
    parts = []
    w, h = plan.W, plan.H
    corner = KERB + 0.05
    for x in (-1, 1):
        for z in (-1, 1):
            parts.append(block(corner, KERB_H + 0.05, corner, 0.03).transformed(m3.translate(x * (w / 2 + corner / 2), 0, z * (h / 2 + corner / 2))))
    for long, off, turned in ((w, h, False), (h, w, True)):
        for s in (-1, 1):
            n = max(2, round(long / 0.86))
            cuts = np.linspace(0, long, n + 1)
            cuts[1:-1] += rng.uniform(-0.1, 0.1, n - 1)
            for a, b in zip(cuts, cuts[1:], strict=False):
                size = b - a - 0.012
                stone = block(size, KERB_H + rng.uniform(-0.012, 0.012), KERB + rng.uniform(-0.012, 0.012), 0.026)
                stone = stone.shaded(float(rng.uniform(0.86, 1.06)))
                stone.uvs += rng.uniform(0, 4, 2).astype(F32)
                at = (a + b) / 2 - long / 2
                m = m3.translate(s * (off / 2 + KERB / 2), 0, at) @ m3.rotate_y(math.pi / 2) if turned else m3.translate(at, 0, s * (off / 2 + KERB / 2))
                parts.append(stone.transformed(m @ m3.rotate_y(rng.uniform(-0.012, 0.012))))
    return mesh.merge(parts)


def hedge_cells(course) -> list:
    """The hedges as rectangles of cells (x0, z0, x1, z1), as few as a simple sweep finds."""
    left = set(course.walls)
    out = []
    for z in range(course.h):
        for x in range(course.w):
            if (x, z) not in left:
                continue
            x1 = x
            while (x1 + 1, z) in left:
                x1 += 1
            z1 = z
            while all((i, z1 + 1) in left for i in range(x, x1 + 1)):
                z1 += 1
            left -= {(i, j) for i in range(x, x1 + 1) for j in range(z, z1 + 1)}
            out.append((x, z, x1 + 1, z1 + 1))
    return out


def hedge_body(plan: Plan) -> mesh.MeshData | None:
    """What fills the hedges behind their leaves, and casts their shadow."""
    from ...engine import math3d as m3

    c, parts = plan.course, []
    sink = 0.05
    for x0, z0, x1, z1 in hedge_cells(c):
        # a side is drawn in where it is free, and runs on where another hedge carries on
        joined = [all((i, j) in c.walls for i, j in side) for side in (
            [(x0 - 1, j) for j in range(z0, z1)], [(x1, j) for j in range(z0, z1)],
            [(i, z0 - 1) for i in range(x0, x1)], [(i, z1) for i in range(x0, x1)])]
        a, b = x0 + (0 if joined[0] else sink), x1 - (0 if joined[1] else sink)
        d, e = z0 + (0 if joined[2] else sink), z1 - (0 if joined[3] else sink)
        parts.append(block(b - a, HEDGE_H - 0.035, e - d, 0.05).transformed(m3.translate((a + b) / 2 - plan.W / 2, 0, (d + e) / 2 - plan.H / 2)))
    return mesh.merge(parts) if parts else None


def hedge_skin(plan: Plan, per_metre: int, rng):
    """Places all over the hedges' outsides, evenly spread: positions and the way out of the hedge there (N x 3 each)."""
    walls = plan.course.walls
    pos, nor = [], []
    for i, j in sorted(walls):
        ox, oz = i - plan.W / 2, j - plan.H / 2
        free = [(i + dx, j + dz) not in walls for dx, dz in ((-1, 0), (1, 0), (0, -1), (0, 1))]
        n = per_metre
        u, v = rng.random(n), rng.random(n)
        # the clipped top, rounded off towards its free sides
        near = np.minimum.reduce([np.where(free[0], u, 9), np.where(free[1], 1 - u, 9), np.where(free[2], v, 9), np.where(free[3], 1 - v, 9)])
        k = np.clip(1 - near / 0.1, 0, 1)
        pos.append(np.column_stack([ox + u, HEDGE_H - 0.05 * k * k, oz + v]))
        lean = np.column_stack([np.where(free[1] & (1 - u < 0.1), 1, 0) - np.where(free[0] & (u < 0.1), 1, 0), np.zeros(n),
                                np.where(free[3] & (1 - v < 0.1), 1, 0) - np.where(free[2] & (v < 0.1), 1, 0)]) * k[:, None]
        nor.append(np.array([[0.0, 1.0, 0.0]]) + lean)
        m = int(per_metre * HEDGE_H)
        for f, (dx, dz) in zip(free, ((-1, 0), (1, 0), (0, -1), (0, 1)), strict=True):
            if not f:
                continue
            s, h = rng.random(m), rng.random(m) * (HEDGE_H - 0.02)
            x = np.full(m, 0.0 if dx < 0 else 1.0) if dx else s
            z = np.full(m, 0.0 if dz < 0 else 1.0) if dz else s
            pos.append(np.column_stack([ox + x - dx * 0.025, h, oz + z - dz * 0.025]))
            nor.append(np.tile([[dx, 0.15, dz]], (m, 1)).astype(np.float64))
    if not pos:
        return np.zeros((0, 3)), np.zeros((0, 3))
    nor = np.concatenate(nor)
    return np.concatenate(pos), nor / np.linalg.norm(nor, axis=1, keepdims=True)


def _towards(p, idx, way) -> np.ndarray:
    """The same triangles, each wound so that it is seen from the side ``way`` points to (one vector, or one each)."""
    q = np.asarray(idx).reshape(-1, 3)
    a = p[q[:, 0]]
    wrong = (np.cross(p[q[:, 1]] - a, p[q[:, 2]] - a) * way).sum(axis=1) < 0
    q[wrong] = q[wrong][:, [0, 2, 1]]
    return q.reshape(-1).astype(np.uint32)


VIEW = np.array((0.0, 0.84, 0.54))          # towards the camera, which never turns: blades of grass face it


def _unit(v) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def leaves(pos, out, rng, size=(0.075, 0.046), wild: float = 0.55, stand: float = 0.02, pick=None, shade=None) -> mesh.MeshData:
    """Small leaves lying on a surface: each a folded pair of triangles, its colour picked from a palette (u) that goes
    from the stalk to the tip (v)."""
    n = len(pos)
    nor = _unit(out + rng.normal(0, wild, (n, 3)) * 0.6)
    way = _unit(np.cross(nor, rng.normal(0, 1, (n, 3))))
    side = np.cross(nor, way)
    k = rng.uniform(0.72, 1.25, (n, 1))
    ln, wd = size[0] * k, size[1] * k
    c = pos + out * (rng.uniform(-0.6, 1.0, (n, 1)) * stand)
    base, tip = c - way * ln * 0.5, c + way * ln * 0.5 - nor * ln * 0.1
    left, right = c + side * wd * 0.5 - way * ln * 0.06 - nor * wd * 0.12, c - side * wd * 0.5 - way * ln * 0.06 - nor * wd * 0.12
    p = np.stack([base, right, tip, left], axis=1).reshape(-1, 3)
    # lit as part of the surface it lies on, with a little of its own mind
    lit = _unit(out + (nor - out) * 0.55)
    u = (rng.random(n) if pick is None else pick)
    uv = np.stack([np.column_stack([u, np.full(n, v)]) for v in (0.95, 0.5, 0.05, 0.5)], axis=1).reshape(-1, 2)
    i = np.arange(n)[:, None] * 4
    idx = (i + np.array([[0, 1, 2, 0, 2, 3]])).reshape(-1)
    tan = np.repeat(np.column_stack([side, np.ones(n)]), 4, axis=0)
    if shade is not None:
        tan[:, 3] *= np.repeat(shade, 4)
    return mesh.MeshData(p, np.repeat(lit, 4, axis=0), uv, _towards(p, idx, np.repeat(lit, 2, axis=0)), tan)


def blades(pos, rng, tall, lean, wide: float = 0.017, wild: float = 0.35, pick=None, shade=None, bend: bool = False) -> mesh.MeshData:
    """Blades of grass: one triangle each (or two, bent), rooted at ``pos`` and leaning ``lean`` (N x 2) of their height."""
    n = len(pos)
    tall = np.broadcast_to(np.asarray(tall, np.float64), (n,)) * rng.uniform(0.7, 1.2, n)
    a = rng.uniform(0, math.pi, n)
    across = np.column_stack([np.cos(a), np.zeros(n), np.sin(a) * 0.4]) * (wide * 0.5 * rng.uniform(0.7, 1.3, n))[:, None]
    push = np.asarray(lean, np.float64) + rng.normal(0, wild, (n, 2))
    tip = pos + np.column_stack([push[:, 0] * tall, tall, push[:, 1] * tall])
    u = rng.random(n) if pick is None else pick
    corners = [pos - across, pos + across]
    vs = [1.0, 1.0]
    tri = [(0, 1, 2)]
    if bend:
        mid = pos + np.column_stack([push[:, 0] * tall * 0.28, tall * 0.6, push[:, 1] * tall * 0.28])
        corners += [mid + across * 0.8, mid - across * 0.8, tip]
        vs += [0.45, 0.45, 0.0]
        tri = [(0, 1, 2), (0, 2, 3), (3, 2, 4)]
    else:
        corners.append(tip)
        vs.append(0.0)
    m = len(corners)
    p = np.stack(corners, axis=1).reshape(-1, 3)
    uv = np.stack([np.column_stack([u, np.full(n, np.clip(v, 0.03, 0.97))]) for v in vs], axis=1).reshape(-1, 2)
    # grass is lit as the lawn it stands in: its own faces would only flicker
    nor = _unit(np.column_stack([push[:, 0] * 0.5, np.ones(n), push[:, 1] * 0.5]))
    idx = (np.arange(n)[:, None] * m + np.array(tri).reshape(1, -1)).reshape(-1)
    tan = np.repeat(np.column_stack([np.ones(n), np.zeros((n, 2)), np.ones(n)]), m, axis=0)
    if shade is not None:
        tan[:, 3] *= np.repeat(shade, m)
    return mesh.MeshData(p, np.repeat(nor, m, axis=0), uv, _towards(p, idx, VIEW), tan)


def grass_places(plan: Plan, per_metre: int, rng, keep_off=()):
    """Where the lawn's grass grows (N x 2) and how far each blade is from the island's edge: not in the hedges, on the
    kerb, on stone, or too near a hole. ``keep_off`` lists discs (x, z, radius) and squares (x, z, half, None)."""
    c = plan.course
    area = (c.w + 2 * MARGIN) * (c.h + 2 * MARGIN)
    n = int(area * per_metre)
    x, z = rng.uniform(-c.w / 2 - MARGIN, c.w / 2 + MARGIN, n), rng.uniform(-c.h / 2 - MARGIN, c.h / 2 + MARGIN, n)
    edge = plan.sample("edge", x, z)
    ok = (plan.sample("hole", x, z) > RIM + 0.012) & (plan.sample("water", x, z) > SHORE + 0.012) & (plan.sample("cup", x, z) > 0.14) & (edge > 0.02)
    i, j = np.floor(x + c.w / 2).astype(int), np.floor(z + c.h / 2).astype(int)
    wall = np.zeros((c.h + 2, c.w + 2), bool)
    for a, b in c.walls:
        wall[b + 1, a + 1] = True
    ok &= ~wall[np.clip(j + 1, 0, c.h + 1), np.clip(i + 1, 0, c.w + 1)]
    ax, az = np.abs(x) - c.w / 2, np.abs(z) - c.h / 2
    out = np.maximum(ax, az)
    ok &= (out < 0) | (out > KERB + 0.01)
    for px, pz, r, *square in keep_off:
        near = np.maximum(np.abs(x - px), np.abs(z - pz)) if square else np.hypot(x - px, z - pz)
        ok &= near > r
    return np.column_stack([x, z])[ok], edge[ok], (out > 0)[ok]
