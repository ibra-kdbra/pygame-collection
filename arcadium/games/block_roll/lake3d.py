"""What lies round the pillars of Tumble Block: the bed of the lake, its isles and banks, and what stands and grows there.

The camera looks steeply down, so the lake is all there is behind the floors: no horizon ever shows. It can be turned a
quarter at a time, so whatever stands here has to keep below the floors from every side; ``ceiling`` says how high anything
may reach. Everything is laid out from the level and its number: the same level always has the same lake, and the game's own
chance is left alone. Nothing here uses OpenGL, so a lake can be made on another thread.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, procedural
from .pillars3d import SUNK, WATER, laid_on, place

F32 = np.float32
SPREAD = 46.0                                        # metres from the middle to where the lake is no longer made
STEP = 0.5                                           # metres between the points of its ground
OPEN = 1.6                                           # the water next to the pillars is kept clear for this far


def ceiling(away):
    """How high anything may reach, ``away`` metres from the nearest floor: a floor is never hidden, nor a bridge that waits."""
    return np.minimum(-SUNK - 0.35 + np.maximum(np.asarray(away) - 2.0, 0.0) * 0.12, -0.9)


class Plan:
    """The ground round one level: its height at every point of a grid, and how far each point is from the nearest floor."""

    def __init__(self, level, seed: int, isles: float = 0.56, banks: float = 1.0, deep: float = 1.7):
        """``isles``: how rare land is near the floors (0-1); ``banks``: how high the far shore is; ``deep``: metres of water."""
        self.level, self.seed = level, seed
        self.cells = np.array([place(level, c)[::2] for c in level.tiles])
        lo, hi = self.cells.min(axis=0), self.cells.max(axis=0)
        self.middle = (lo + hi) / 2
        n = self.n = int(2 * SPREAD / STEP) + 1
        axis = np.linspace(-SPREAD, SPREAD, n)
        self.x, self.z = np.meshgrid(axis + self.middle[0], axis + self.middle[1])
        self.away = self.distance(self.x.reshape(-1), self.z.reshape(-1)).reshape(n, n)
        fb = procedural.fbm
        lump = fb(n, n, 9, 4, 0.5, seed)
        fine = fb(n, n, 34, 3, 0.55, seed + 1)
        out = np.clip((self.away - OPEN) / 9.0, 0, 1)                                      # no land near the pillars, more and more farther off
        shore = np.clip((self.away - 8.0) / 16.0, 0, 1) * 0.26 * banks
        land = lump + 0.12 * (fine - 0.5) + shore - isles - 0.4 * (1 - out) ** 2
        rise = _smooth(-0.045, 0.02, land)
        ground = -deep + 0.7 * (fine - 0.5) + 0.8 * (lump - 0.5)
        top = 0.28 + 2.6 * np.clip(land, 0, 0.5) + 0.22 * (fine - 0.5)
        h = ground * (1 - rise) + top * rise
        for _ in range(2):                           # worn round: a grid as coarse as this one would show every step
            h = (h + np.roll(h, 1, 0) + np.roll(h, -1, 0) + np.roll(h, 1, 1) + np.roll(h, -1, 1)) / 5
        self.h = np.minimum(WATER + h, ceiling(self.away) - 0.15)
        self.lump, self.fine = lump, fine

    def distance(self, x, z) -> np.ndarray:
        """How far points are from the nearest edge of a floor."""
        out = np.full(len(x), 1e9)
        for cx, cz in self.cells:
            dx, dz = np.maximum(np.abs(x - cx) - 0.5, 0), np.maximum(np.abs(z - cz) - 0.5, 0)
            np.minimum(out, dx * dx + dz * dz, out=out)
        return np.sqrt(out)

    def height(self, x, z) -> np.ndarray:
        """The ground under any point."""
        u = np.clip((np.asarray(x) - self.middle[0] + SPREAD) / STEP, 0, self.n - 1.001)
        v = np.clip((np.asarray(z) - self.middle[1] + SPREAD) / STEP, 0, self.n - 1.001)
        i, j = u.astype(int), v.astype(int)
        a, b = u - i, v - j
        return (self.h[j, i] * (1 - a) + self.h[j, i + 1] * a) * (1 - b) + (self.h[j + 1, i] * (1 - a) + self.h[j + 1, i + 1] * a) * b

    def slope(self, x, z) -> np.ndarray:
        x, z = np.asarray(x, float), np.asarray(z, float)
        return np.hypot(self.height(x + 0.3, z) - self.height(x - 0.3, z), self.height(x, z + 0.3) - self.height(x, z - 0.3)) / 0.6

    def scatter(self, rng, tries: int, low: float, high: float, near: float = OPEN, far: float = SPREAD * 0.8, steep: float = 0.6, clump: float = 0.0, apart: float = 0.0, sink: float = 0.0):
        """Places on the ground between two heights over the water: (x, y, z) and how far from a floor. ``clump``: only where a slow
        noise is above it; ``apart``: metres between any two."""
        r = far * np.sqrt(rng.random(tries))
        a = rng.random(tries) * math.tau
        x, z = self.middle[0] + r * np.cos(a), self.middle[1] + r * np.sin(a)
        away = self.distance(x, z)
        y = self.height(x, z)
        ok = (away > near) & (y - WATER > low) & (y - WATER < high) & (self.slope(x, z) < steep)
        if clump:
            k = procedural.fbm(64, 64, 9, 3, 0.5, self.seed + 77)
            ok &= k[((z * 0.7).astype(int)) % 64, ((x * 0.7).astype(int)) % 64] > clump
        p, away = np.stack([x, y - sink, z], axis=1)[ok], away[ok]
        if apart and len(p):
            keep: list = []
            for i in range(len(p)):
                if all((p[i, 0] - p[j, 0]) ** 2 + (p[i, 2] - p[j, 2]) ** 2 > apart * apart for j in keep):
                    keep.append(i)
            p, away = p[keep], away[keep]
        return p, away


def _smooth(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def ground(plan: Plan, tile: float = 4.0, thick: float = 0.09) -> dict:
    """The land as three meshes: ``rock`` (whatever is steep or dry), and two skins ``thick`` metres deep that lie on its flat parts
    and dip under it where it gets steep: ``bed`` under the water, darker the deeper it lies, and ``turf`` where it is dry."""
    n = plan.n
    dx, dz = np.gradient(plan.h, STEP, axis=1), np.gradient(plan.h, STEP, axis=0)
    steep = np.hypot(dx, dz)
    dry = np.clip((plan.h - WATER - 0.2) * 4, -1, 1)
    level = np.clip((0.66 - steep) * 2.2, -1, 1)
    skins = {"bed": np.minimum(level, -dry), "turf": np.minimum(level, dry)}
    a = (np.arange(n - 1)[:, None] * n + np.arange(n - 1)[None, :]).reshape(-1)
    quads = np.stack([a, a + n, a + n + 1, a + 1], axis=1)
    reach = np.hypot(plan.x - plan.middle[0], plan.z - plan.middle[1]).reshape(-1)[quads[:, 0]] < SPREAD - 1
    wear = np.interp(plan.h - WATER, (-2.4, -1.0, -0.1, 0.05, 0.3, 2.5), (0.5, 0.78, 1.0, 0.62, 0.95, 1.08))
    shade = (wear * (0.86 + 0.28 * plan.fine)).reshape(-1)
    out = {}
    for kind in ("rock", "bed", "turf"):
        if kind == "rock":
            h, pick = plan.h, (np.minimum(skins["bed"], 9).reshape(-1)[quads].min(axis=1) < 0.3) & (skins["turf"].reshape(-1)[quads].min(axis=1) < 0.3)
        else:
            h = plan.h + thick * skins[kind] + 0.04 * (plan.fine - 0.5)
            pick = (skins[kind].reshape(-1)[quads] > -0.4).any(axis=1)
        q = quads[pick & reach]
        if not len(q):
            continue
        gx, gz = np.gradient(h, STEP, axis=1), np.gradient(h, STEP, axis=0)
        nor = _unit(np.stack([-gx, np.ones_like(gx), -gz], axis=2).reshape(-1, 3))
        pos = np.stack([plan.x, h, plan.z], axis=2).reshape(-1, 3)
        side = np.argmax(np.abs(nor[q].mean(axis=1)) * (1.0, 1.15, 1.0), axis=1) if kind == "rock" else np.ones(len(q), int)
        parts = []
        for way in range(3):                         # rock has its picture laid on from the side it looks to
            mine = q[side == way]
            if len(mine):
                used, idx = np.unique(mine[:, [0, 1, 2, 0, 2, 3]].reshape(-1), return_inverse=True)
                uv, tan = laid_on(pos[used], np.tile(np.eye(3)[way], (len(used), 1)), 1.7 if kind == "rock" else tile)
                parts.append(mesh.MeshData(pos[used], nor[used], uv, idx, tan).shaded(F32(shade[used])))
        out[kind] = mesh.merge(parts)
    return out


def turned(p, size, turn, lean=None, tall=None) -> np.ndarray:
    """Matrices that stand things at ``p`` (N x 3), so big and turned so far; ``tall``: stretched upwards by so much."""
    n = len(p)
    size, turn = np.broadcast_to(np.asarray(size, float), (n,)), np.broadcast_to(np.asarray(turn, float), (n,))
    c, s = np.cos(turn) * size, np.sin(turn) * size
    m = np.zeros((n, 4, 4), F32)
    m[:, 0, 0], m[:, 0, 2], m[:, 2, 0], m[:, 2, 2], m[:, 1, 1], m[:, 3, 3] = c, s, -s, c, size * (1 if tall is None else tall), 1
    if lean is not None:
        m[:, 0, 1], m[:, 2, 1] = lean[:, 0] * size, lean[:, 1] * size
    m[:, :3, 3] = p
    return m


# ---------------------------------------------------------------------------- stones
def boulder(seed: int, flatness: float = 0.68, rows: int = 9, seg: int = 14) -> mesh.MeshData:
    """A rock, about one metre across, with broad broken faces."""
    rng = np.random.default_rng(seed)
    a, b = np.meshgrid(np.arange(seg) / seg * math.tau, np.linspace(0.12, math.pi - 0.12, rows))
    d = np.stack([np.cos(a) * np.sin(b), np.cos(b), np.sin(a) * np.sin(b)], axis=2).reshape(-1, 3)
    r = np.full(len(d), 0.62)
    for _ in range(11):                              # cut flat by planes
        way = rng.normal(0, 1, 3)
        way /= np.linalg.norm(way)
        k = d @ way
        r = np.where(k > 0.05, np.minimum(r, rng.uniform(0.36, 0.52) / np.maximum(k, 0.05)), r)
    p = (d * r[:, None] * (1, flatness, 1)).reshape(rows, seg, 3)
    tri = []
    for j in range(rows - 1):
        for i in range(seg):
            q = (p[j, i], p[j, (i + 1) % seg], p[j + 1, (i + 1) % seg], p[j + 1, i])
            tri += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    cap = p[0].mean(axis=0) + (0, 0.01, 0)
    tri += [(cap, p[0, (i + 1) % seg], p[0, i]) for i in range(seg)]
    return faceted(np.array(tri), soft=0.55)


def faceted(tri, soft: float = 0.0, tile: float = 1.4) -> mesh.MeshData:
    """Triangles (N x 3 x 3) with a face of their own each; ``soft`` bends their light towards a rounder shape."""
    tri = np.asarray(tri, np.float64)
    nor = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    size = np.linalg.norm(nor, axis=1)
    keep = size > 1e-9
    tri, nor = tri[keep], nor[keep] / size[keep][:, None]
    mid = tri.reshape(-1, 3).mean(axis=0)
    inward = (nor * (tri.mean(axis=1) - mid)).sum(axis=1) < 0
    tri[inward], nor[inward] = tri[inward][:, ::-1], -nor[inward]
    p = tri.reshape(-1, 3)
    n = np.repeat(nor, 3, axis=0)
    if soft:
        out = (p - mid) / np.maximum(np.linalg.norm(p - mid, axis=1, keepdims=True), 1e-9)
        n = n * (1 - soft) + out * soft
        n /= np.linalg.norm(n, axis=1, keepdims=True)
    uv = np.stack([p[:, 0] + p[:, 2] * 0.6, -p[:, 1] + p[:, 2] * 0.4], axis=1) / tile
    return mesh.MeshData(p, n, uv, np.arange(len(p)), np.tile((1.0, 0.0, 0.0, 1.0), (len(p), 1)))


def snowcap(seed: int) -> mesh.MeshData:
    """The snow lying on ``boulder(seed)``: its upper faces again, thicker."""
    rock = boulder(seed)
    p, n = rock.positions.reshape(-1, 3, 3).astype(np.float64), rock.normals.reshape(-1, 3, 3)
    top = (p[:, :, 1].mean(axis=1) > 0.1) & (n[:, :, 1].mean(axis=1) > 0.42)
    q = p[top] * (1.05, 1.0, 1.05) + (0, 0.055, 0)
    skirt = p[top] * (1.0, 1.0, 1.0) + (0, 0.0, 0)
    return faceted(np.concatenate([q, skirt]), soft=0.8)


def shards(seed: int, count: int = 7, tall: float = 1.0, spread: float = 0.34) -> mesh.MeshData:
    """A cluster of six-sided crystals growing out of one spot, ``tall`` metres high."""
    rng = np.random.default_rng(seed)
    out = []
    for k in range(count):
        lean = 0.0 if k == 0 else rng.uniform(0.22, 0.75)
        a = k * 2.4 + rng.uniform(-0.4, 0.4)
        h = tall * (1.0 if k == 0 else rng.uniform(0.35, 0.75))
        r = 0.09 * tall * (1.25 if k == 0 else rng.uniform(0.6, 1.1))
        ring = [(math.cos(i * math.tau / 6), math.sin(i * math.tau / 6)) for i in range(6)]
        off = 0.0 if k == 0 else spread * 0.4 * rng.random()
        foot, neck, tip = -0.12 * tall, h * rng.uniform(0.7, 0.84), h
        tri = []
        for i in range(6):
            (x0, z0), (x1, z1) = ring[i], ring[(i + 1) % 6]
            p = [(x0 * r * 0.8, foot, z0 * r * 0.8), (x1 * r * 0.8, foot, z1 * r * 0.8), (x1 * r, neck, z1 * r), (x0 * r, neck, z0 * r)]
            tri += [(p[0], p[1], p[2]), (p[0], p[2], p[3]), (p[3], p[2], (r * 0.25, tip, 0.0))]
        one = faceted(np.array(tri), soft=0.12)
        turn = m3.rotate_y(a) @ m3.translate(off, 0, 0) @ m3.rotate_z(-lean)
        v = one.positions[:, 1]
        one = mesh.MeshData(one.positions, one.normals, np.stack([np.full(len(v), rng.random()), 1 - np.clip(v / h, 0, 1)], axis=1), one.indices, one.tangents)
        out.append(one.transformed(turn))
    return mesh.merge(out)


# ---------------------------------------------------------------------------- what grows
def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def leaves(pos, out, rng, long, wide, wild: float = 0.5, shade=None) -> mesh.MeshData:
    """Folded leaves lying on a surface whose outward direction at each is ``out``. Their colour comes from a chart of shades."""
    n = len(pos)
    nor = _unit(out + rng.normal(0, wild, (n, 3)) * 0.6)
    way = _unit(np.cross(nor, rng.normal(0, 1, (n, 3))))
    side = np.cross(nor, way)
    k = rng.uniform(0.72, 1.25, (n, 1))
    ln, wd = long * k, wide * k
    base, tip = pos - way * ln * 0.5, pos + way * ln * 0.5 - nor * ln * 0.12
    left, right = (pos + s * side * wd * 0.5 - nor * wd * 0.14 for s in (1, -1))
    p = np.stack([base, right, tip, left], axis=1).reshape(-1, 3)
    lit = np.repeat(_unit(out + (nor - out) * 0.5), 4, axis=0)
    u = np.repeat(rng.random(n), 4)
    uv = np.stack([u, np.tile((0.95, 0.5, 0.05, 0.5), n)], axis=1)
    idx = (np.arange(n)[:, None] * 4 + np.array([[0, 1, 2, 0, 2, 3]])).reshape(-1)
    data = mesh.MeshData(p, lit, uv, idx, np.tile((1.0, 0.0, 0.0, 1.0), (4 * n, 1)))
    return data if shade is None else data.shaded(F32(np.repeat(shade, 4)))


def crown(seed: int, puffs: int = 7, leaf: float = 0.17, count: int = 620) -> mesh.MeshData:
    """The leaves of a small broad tree, about two metres across, its middle at y = 0: light above, dark below."""
    rng = np.random.default_rng(seed)
    pos, out, shade = [], [], []
    for k in range(puffs):
        a, r = k * 2.4, 0.52 * math.sqrt(k / puffs) + 0.06 * (k > 0)
        c = np.array((r * math.cos(a), 0.22 - 0.4 * r + rng.uniform(-0.06, 0.1), r * math.sin(a)))
        size = rng.uniform(0.36, 0.5)
        d = _unit(rng.normal(0, 1, (count // puffs, 3)) + (0, 0.35, 0))
        pos.append(c + d * size * rng.uniform(0.82, 1.0, (len(d), 1)) * (1, 0.8, 1))
        out.append(d)
        shade.append(np.clip(0.62 + 0.42 * d[:, 1] + 0.35 * (pos[-1][:, 1]), 0.35, 1.15))
    return leaves(np.concatenate(pos), np.concatenate(out), rng, leaf, leaf * 0.72, 0.5, np.concatenate(shade))


def trunk(seed: int, tall: float = 1.0) -> mesh.MeshData:
    rng = np.random.default_rng(seed)
    p = [(0.0, -0.1, 0.0)]
    for k in range(4):
        p.append((p[-1][0] + rng.uniform(-0.09, 0.09), tall * (k + 1) / 4, p[-1][2] + rng.uniform(-0.09, 0.09)))
    return mesh.sweep(p, [0.1, 0.075, 0.06, 0.05, 0.035], 7)


def tuft(seed: int, blades: int = 16, tall: float = 0.3, spread: float = 0.1, lean: float = 0.4, wide: float = 0.022) -> mesh.MeshData:
    """Blades of grass or reed from one root: bent strips, dark at the foot."""
    rng = np.random.default_rng(seed)
    a = rng.uniform(0, math.tau, blades)
    foot = np.stack([np.cos(a), np.zeros(blades), np.sin(a)], axis=1) * (spread * np.sqrt(rng.random(blades)))[:, None]
    h = tall * rng.uniform(0.6, 1.1, blades)
    way = np.stack([np.cos(a), np.zeros(blades), np.sin(a)], axis=1) * (lean * h * rng.uniform(0.4, 1.3, blades))[:, None]
    turn = rng.uniform(0, math.pi, blades)
    across = np.stack([np.cos(turn), np.zeros(blades), np.sin(turn)], axis=1) * wide / 2
    up = np.zeros((blades, 3))
    up[:, 1] = 1
    mid, tip = foot + way * 0.3 + up * (h * 0.6)[:, None], foot + way + up * h[:, None]
    p = np.stack([foot - across, foot + across, mid + across * 0.8, mid - across * 0.8, tip], axis=1).reshape(-1, 3)
    nor = np.repeat(_unit(up + way * 0.8), 5, axis=0)
    uv = np.stack([np.repeat(rng.random(blades), 5), np.tile((0.98, 0.98, 0.45, 0.45, 0.02), blades)], axis=1)
    idx = (np.arange(blades)[:, None] * 5 + np.array([[0, 1, 2, 0, 2, 3, 3, 2, 4]])).reshape(-1)
    return mesh.MeshData(p, nor, uv, idx, np.tile((1.0, 0.0, 0.0, 1.0), (len(p), 1)))


def ivy(seed: int, count: int = 90, drop: float = 1.5) -> mesh.MeshData:
    """Ivy hanging over one side of a floor (the side towards +z), from its edge down the pillar."""
    rng = np.random.default_rng(seed)
    pos, out, shade = [], [], []
    for _ in range(3):                               # three strands
        x, run = rng.uniform(-0.36, 0.36), drop * rng.uniform(0.45, 1.0)
        n = int(count / 3 * run / drop) + 4
        t = rng.random(n) ** 1.2
        w = 0.15 * (1 - t * 0.6)
        y = -0.03 - t * run
        z = np.where(y > -0.34, 0.5, 0.455) + rng.uniform(0, 0.03, n)
        pos.append(np.stack([np.clip(x + rng.normal(0, 1, n) * w * 0.7 + 0.08 * np.sin(t * 7), -0.46, 0.46), y, z], axis=1))
        out.append(np.tile((0.0, 0.35, 1.0), (n, 1)))
        shade.append(1.05 - 0.4 * t)
    return leaves(np.concatenate(pos), _unit(np.concatenate(out)), rng, 0.105, 0.088, 0.55, np.concatenate(shade))


def fringe(seed: int, blades: int = 26, tall: float = 0.075) -> mesh.MeshData:
    """Grass that has found a hold in the seam along one side of a floor (towards +z): too low to hide anything."""
    rng = np.random.default_rng(seed)
    n = blades
    x = np.concatenate([rng.normal(c, 0.07, n // 2) for c in rng.uniform(-0.34, 0.34, 2)])
    n = len(x)
    foot = np.stack([np.clip(x, -0.46, 0.46), np.full(n, -0.03), rng.uniform(0.47, 0.5, n)], axis=1)
    h = tall * rng.uniform(0.5, 1.0, n) + 0.03
    tip = foot + np.stack([rng.normal(0, 0.04, n), h, rng.uniform(-0.02, 0.09, n)], axis=1)
    across = np.stack([np.full(n, 0.011), np.zeros(n), rng.uniform(-0.006, 0.006, n)], axis=1)
    p = np.stack([foot - across, foot + across, tip], axis=1).reshape(-1, 3)
    uv = np.stack([np.repeat(rng.random(n), 3), np.tile((0.95, 0.95, 0.05), n)], axis=1)
    return mesh.MeshData(p, np.tile((0.0, 0.94, 0.34), (3 * n, 1)), uv, np.arange(3 * n), np.tile((1.0, 0.0, 0.0, 1.0), (3 * n, 1)))


def card(size: float = 1.0, y: float = 0.0) -> mesh.MeshData:
    """A flat square facing up."""
    return mesh.plane(size, size).transformed(m3.translate(0, y, 0))


def bloom(petals: int = 5, open_: float = 0.8) -> mesh.MeshData:
    """A small water flower wide open, about one metre across: a ring of round petals, and a button in the middle."""
    p, n, uv, idx = [], [], [], []
    for k in range(petals):
        a = k * math.tau / petals
        c, s = math.cos(a), math.sin(a)
        wide = 0.46 * math.sin(math.pi / petals)
        shape = [(0.03, 0.0, 0.0), (0.24, wide * 0.62, 0.05), (0.40, wide * 0.80, 0.10), (0.50, wide * 0.42, 0.13), (0.50, -wide * 0.42, 0.13), (0.40, -wide * 0.80, 0.10), (0.24, -wide * 0.62, 0.05)]
        b = len(p)
        p += [(r * (0.2 + open_) * c - w * s, y + 0.03 + 0.004 * k, r * (0.2 + open_) * s + w * c) for r, w, y in shape]
        n += [_unit(np.array((c * -0.25, 1.0, s * -0.25)))] * len(shape)
        uv += [((k + 0.5) / petals, v) for v in (0.95, 0.6, 0.3, 0.04, 0.04, 0.3, 0.6)]
        idx += [q for i in range(1, len(shape) - 1) for q in (b, b + i + 1, b + i)]
    b, ring = len(p), 8
    p += [(0.0, 0.12, 0.0)] + [(0.10 * math.cos(i * math.tau / ring), 0.075, 0.10 * math.sin(i * math.tau / ring)) for i in range(ring)]
    n += [(0.0, 1.0, 0.0)] + [_unit(np.array((math.cos(i * math.tau / ring), 1.2, math.sin(i * math.tau / ring)))) for i in range(ring)]
    uv += [(0.5, 0.95)] * (ring + 1)
    idx += [q for i in range(ring) for q in (b, b + 1 + (i + 1) % ring, b + 1 + i)]
    return mesh.MeshData(p, n, uv, idx, np.tile((1.0, 0.0, 0.0, 1.0), (len(p), 1)))


def fir(seed: int = 0, tiers: int = 6, sides: int = 11) -> dict:
    """A fir two metres tall under snow: the green below, the snow lying on its boughs."""
    rng = np.random.default_rng(seed)
    green, white = [], []
    for k in range(tiers):
        t = k / tiers
        r, y, h = 0.62 * (1 - t) ** 0.9 + 0.07, 0.24 + 1.5 * t, 0.52 - 0.2 * t
        rim = [(a, r * (1.0 if i % 2 else 0.72) * rng.uniform(0.9, 1.1)) for i, a in enumerate(np.linspace(0, math.tau, sides * 2, endpoint=False) + rng.random())]
        low = [(q * math.cos(a), y - 0.08 * (q / r), q * math.sin(a)) for a, q in rim]
        top = (0.0, y + h, 0.0)
        green += [(low[i], top, low[(i + 1) % len(low)]) for i in range(len(low))]
        up = [(x * 0.8, yy + (top[1] - yy) * 0.2 + 0.035, z * 0.8) for x, yy, z in low]
        white += [(up[i], (0.0, top[1] + 0.03, 0.0), up[(i + 1) % len(up)]) for i in range(len(up))]
    return {"needles": faceted(np.array(green), 0.3), "snow": faceted(np.array(white), 0.35)}


def icicles(seed: int, count: int = 7) -> mesh.MeshData:
    """Icicles along one side of a floor (towards +z)."""
    rng = np.random.default_rng(seed)
    out = []
    for x in np.sort(rng.uniform(-0.42, 0.42, count)):
        long, r = rng.uniform(0.12, 0.42), rng.uniform(0.014, 0.028)
        out.append(mesh.tube([(-long, 0.002, 0.002), (-long * 0.45, r * 0.6, r * 0.6), (0.0, r, r)], 6).transformed(m3.translate(x, -0.325, 0.462)))
    return mesh.merge(out)


def drift(seed: int) -> mesh.MeshData:
    """Snow that has stayed along one side of a floor (towards +z): a low soft ridge."""
    rng = np.random.default_rng(seed)
    n, rows = 13, 5
    x = np.linspace(-0.47, 0.47, n)
    thick = 0.4 + 0.6 * np.abs(np.sin(x * 5 + rng.uniform(0, 6))) * rng.uniform(0.7, 1.1)
    ends = np.clip((0.49 - np.abs(x)) / 0.1, 0, 1)
    p = np.zeros((rows, n, 3))
    for j, (dz, y) in enumerate(((0.03, -0.07), (0.028, -0.01), (0.0, 0.034), (-0.055, 0.026), (-0.11, -0.002))):
        p[j] = np.stack([x, y * np.where(y > 0, thick * ends, 1.0), 0.478 + np.where(dz < 0, dz * thick * ends, dz * 0.5)], axis=1)
    idx = []
    for j in range(rows - 1):
        for i in range(n - 1):
            a, b, c, d = j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i
            idx += [a, b, c, a, c, d]
    pos = p.reshape(-1, 3)
    return mesh.MeshData(pos, mesh.flat_normals(F32(pos), np.array(idx)), pos[:, [0, 2]], idx, np.tile((1.0, 0.0, 0.0, 1.0), (len(pos), 1)))


def glass_float() -> dict:
    """A fisherman's glass float adrift on the lake, with a lamp in it and a net of rope round it. About half a metre."""
    r, y = 0.215, 0.13
    glass = mesh.sphere(r, 22, 14).transformed(m3.translate(0, y, 0))
    lines = []
    for k in range(6):
        for way in (-1, 1):
            e = np.linspace(1.35, -0.75, 9)
            a = k * math.tau / 6 + way * np.linspace(0, 1.5, 9)
            lines.append(mesh.sweep(np.stack([np.cos(a) * np.cos(e), np.sin(e), np.sin(a) * np.cos(e)], axis=1) * (r + 0.004) + (0, y, 0), 0.0075, 5))
    top = mesh.tube([(0.0, 0.052, 0.052), (0.035, 0.050, 0.050), (0.05, 0.030, 0.030)], 10).transformed(m3.translate(0, y + r - 0.012, 0))
    return {"glass": glass, "rope": mesh.merge([*lines, top])}


def moth() -> mesh.MeshData:
    """Two wings, each a pair of folded leaves, a quarter of a metre across; u is 0 on the left wing and 1 on the right."""
    p, uv, idx = [], [], []
    for s in (-1, 1):
        for shape in (((0.0, -0.02), (0.05, 0.075), (0.125, 0.085), (0.1, 0.0)), ((0.0, 0.02), (0.08, -0.005), (0.085, -0.075), (0.025, -0.06))):
            b = len(p)
            p += [(s * x, 0.0, -z) for x, z in shape]
            uv += [((s + 1) / 2, abs(x) * 7) for x, _z in shape]
            idx += [b, b + 1, b + 2, b, b + 2, b + 3] if s < 0 else [b, b + 2, b + 1, b, b + 3, b + 2]
    return mesh.MeshData(p, np.tile((0.0, 1.0, 0.0), (len(p), 1)), uv, idx, np.tile((1.0, 0.0, 0.0, 1.0), (len(p), 1)))


# ---------------------------------------------------------------------------- what stands where
def dress(plan: Plan, key: str) -> dict:
    """Everything round the pillars: for each thing (and which of its kinds) its places, as matrices, and how each is tinted."""
    rng = np.random.default_rng(plan.seed * 97 + 13)
    out: dict = {}

    def put(name, kinds: int, p, size, tint=None, lean=None, tall=None, turn=None):
        """Share the places out among the kinds of a thing."""
        n = len(p)
        if not n:
            return
        size = rng.uniform(*size, n) if isinstance(size, tuple) else size
        m = turned(p, size, rng.uniform(0, math.tau, n) if turn is None else turn, lean, tall)
        which = rng.integers(0, kinds, n)
        for k in range(kinds):
            if (which == k).any():
                out[name, k] = (m[which == k], None if tint is None else tint[which == k])

    def grey(n, lo=0.8, hi=1.1):
        k = rng.uniform(lo, hi, n)
        return F32(np.stack([k, k, k, np.ones(n)], axis=1))

    # rocks along the shores, and some that stand in the water
    p, away = plan.scatter(rng, 1500, -0.9, 0.5, steep=9.0, clump=0.44, apart=0.7, sink=0.12)
    size = np.minimum(rng.uniform(0.35, 1.25, len(p)) * np.clip(away / 6, 0.5, 1.2), (ceiling(away) - p[:, 1]) / 0.4)
    put("boulder", 3, p, size, grey(len(p)))
    ruins(plan, rng, out, grey)
    if key == "meadow":
        p, _ = plan.scatter(rng, 9000, 0.12, 9, clump=0.4)
        put("tuft", 3, p, (0.8, 1.5), grey(len(p), 0.85, 1.15))
        p, _ = plan.scatter(rng, 2600, 0.2, 9, clump=0.55)
        put("flower", 1, p + (0, 0.16, 0), (0.1, 0.2), _pick(rng, len(p), ((1.0, 0.98, 0.94), (1.0, 0.78, 0.2), (0.95, 0.45, 0.66), (0.62, 0.5, 0.98))))
        p, away = plan.scatter(rng, 900, 0.25, 9, near=3.0, apart=1.6)
        _trees(plan, rng, put, p, away)
        _lilies(plan, rng, put, ((1.0, 0.80, 0.22), (1.0, 0.92, 0.50)))
        p, _ = plan.scatter(rng, 2500, -0.35, 0.12, clump=0.47, steep=2.0)
        put("reed", 2, p, (0.9, 1.5), grey(len(p)))
    elif key == "dusk":
        p, _ = plan.scatter(rng, 7000, 0.12, 9, clump=0.44)
        put("tuft", 3, p, (0.8, 1.6), grey(len(p), 0.8, 1.15))
        p, _ = plan.scatter(rng, 4200, -0.45, 0.16, clump=0.42, steep=2.0)
        put("reed", 2, p, (1.0, 1.9), grey(len(p)))
        p, away = plan.scatter(rng, 700, 0.25, 9, near=3.5, apart=2.4)
        _trees(plan, rng, put, p, away)
        _lilies(plan, rng, put, ((1.0, 0.72, 0.34),), share=0.6)
        p, _ = plan.scatter(rng, 260, -9, -0.5, near=1.0, far=17.0, steep=9.0, apart=1.5)
        p[:, 1] = WATER
        put("lantern", 1, p, (0.9, 1.15), turn=rng.uniform(0, 1.5, len(p)))
        q = np.repeat(p[: len(p) // 2], 2, axis=0)
        put("moth", 1, q + np.stack([rng.uniform(-0.7, 0.7, len(q)), rng.uniform(0.5, 1.3, len(q)), rng.uniform(-0.7, 0.7, len(q))], axis=1), (0.8, 1.2))
    elif key == "frost":
        p, away = plan.scatter(rng, 700, 0.15, 9, near=3.0, apart=1.3)
        size = np.minimum(rng.uniform(0.7, 1.35, len(p)), (ceiling(away) - p[:, 1]) / 1.95)
        put("fir", 2, p[size > 0.4], size[size > 0.4], grey(int((size > 0.4).sum()), 0.85, 1.1))
        p, away = plan.scatter(rng, 700, -2.0, 0.3, near=2.2, steep=9.0, clump=0.52, apart=1.5)
        p[:, 1] = np.maximum(p[:, 1], WATER)
        put("shard", 3, p, np.minimum(rng.uniform(0.6, 1.7, len(p)), (ceiling(away) - p[:, 1]) / 1.05), grey(len(p), 0.9, 1.1))
    else:
        p, away = plan.scatter(rng, 1500, -1.5, 9, near=2.0, steep=9.0, clump=0.43, apart=1.3)
        p[:, 1] = np.maximum(p[:, 1], WATER)
        put("shard", 3, p, np.minimum(rng.uniform(0.5, 1.9, len(p)), (ceiling(away) - p[:, 1]) / 1.05), _pick(rng, len(p), NEON, 0.6))
        _lilies(plan, rng, put, NEON, share=0.8)
        p, _ = plan.scatter(rng, 5000, 0.12, 9, clump=0.5)
        put("tuft", 3, p, (0.8, 1.5), _pick(rng, len(p), NEON, 0.5))
    if key in ("dusk", "neon"):                      # banks of mist lying on the water
        p, away = plan.scatter(rng, 70, -9, 0.6, near=1.5, far=26.0, steep=9.0, apart=5.0)
        p[:, 1] = WATER + rng.uniform(0.35, 0.9, len(p))
        put("mist", 1, p, (9.0, 15.0))
    return out


NEON = ((0.10, 0.85, 1.0), (1.0, 0.22, 0.72), (0.52, 0.3, 1.0))


def _pick(rng, n: int, colours, spread: float = 0.0):
    c = np.array(colours)[rng.integers(0, len(colours), n)] * rng.uniform(1 - spread, 1 + spread * 0.3, (n, 1))
    return F32(np.column_stack([c, np.ones(n)]))


def _trees(plan: Plan, rng, put, p, away) -> None:
    """Small broad trees, as tall as they may be."""
    room = ceiling(away) - p[:, 1]
    size = np.minimum(rng.uniform(0.85, 1.5, len(p)), room / 1.75)
    ok = size > 0.5
    p, size = p[ok], size[ok]
    stem = size * rng.uniform(0.85, 1.05, len(p))
    k = rng.uniform(0.82, 1.12, len(p))
    put("trunk", 1, p, size, None, tall=stem / size)
    put("crown", 3, p + np.stack([np.zeros(len(p)), stem, np.zeros(len(p))], axis=1), size * 1.1, F32(np.stack([k, k, k, np.ones(len(p))], axis=1)))


def _lilies(plan: Plan, rng, put, colours, share: float = 1.0) -> None:
    """Lily pads in patches on quiet water, and flowers among them."""
    p, _ = plan.scatter(rng, int(9000 * share), -9, -0.3, near=0.7, steep=9.0, clump=0.585, apart=0.4)
    p[:, 1] = WATER + 0.012 + 0.006 * rng.random(len(p))
    k = rng.uniform(0.75, 1.1, len(p))
    put("pad", 1, p, (0.3, 0.72), F32(np.stack([k, k, k, np.ones(len(p))], axis=1)))
    q = p[rng.random(len(p)) < 0.2] + (0.0, 0.02, 0.0)
    put("bloom", 1, q, (0.26, 0.40), _pick(rng, len(q), colours, 0.12))


def ruins(plan: Plan, rng, out: dict, grey) -> None:
    """What else is left of it: stumps on the same grid as the floors, lower than any bridge that waits, and blocks that fell."""
    lv = plan.level
    spots = []
    for x in range(-9, lv.width + 9):
        for z in range(-9, lv.height + 9):
            c = place(lv, (x, z))
            away = float(plan.distance(np.array([c[0]]), np.array([c[2]]))[0])
            if 1.9 < away < 9.0 and rng.random() < 0.15 * (1.15 - away / 9.0):
                spots.append((c[0], WATER + rng.uniform(0.05, 0.95), c[2]))
    if spots:
        p = np.array(spots)
        p[:, 1] = np.minimum(p[:, 1], -SUNK - 0.5)
        m = turned(p, 1.0, rng.integers(0, 4, len(p)) * math.pi / 2)
        which = rng.integers(0, 3, len(p))
        for k in range(3):
            if (which == k).any():
                out["stump", k] = (m[which == k], grey(int((which == k).sum()), 0.72, 0.95))
    p, _ = plan.scatter(rng, 90, -2.4, 0.2, near=0.9, far=13.0, steep=9.0, apart=1.3)
    if len(p):
        m = turned(p + (0, 0.12, 0), rng.uniform(0.7, 1.0, len(p)), rng.uniform(0, math.tau, len(p)), rng.normal(0, 0.35, (len(p), 2)))
        out["fallen", 0] = (m, grey(len(p), 0.7, 0.95))
