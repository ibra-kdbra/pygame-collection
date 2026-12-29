"""Astro Drift's rocks in 3D: a dull crust on the outside, and something that shines within.

A large rock is all crust, with a crystal or two looking out where it was struck. Shot, it breaks into two that have lost a side and
show what they are made of. Those break into chips that are nothing but heart: the smaller, the brighter and the faster. How large
one is can so be told by its colour as well, as it always could.

Every rock is a ball of even triangles pushed into shape: planes cut its sides, craters dent it, and noise in space roughens it.
``SHAPES`` of each size are made once per place, and a rock keeps the shape and the way it tumbles for as long as it lives. All
are one metre in radius, give or take what the classic outlines gave and took.
"""

from __future__ import annotations

import functools
import math

import numpy as np

from ...engine import mesh, textures
from ...engine import procedural as pr
from ...engine.material import Material
from .field3d import METRE
from .shapes import ROCK_RADIUS

SHAPES = (5, 6, 5)                                   # different ones of each size
GRAIN = 0.8                                          # metres that one picture of the crust covers
OUTLINE = 0.95                                       # how far out a rock's outline is, on average, in radii (the classic ones: 0.93)


# ---------------------------------------------------------------------------- shaping
def _directions(rng, n: int, apart: float = 0.0) -> np.ndarray:
    """Unit vectors anywhere, at least ``apart`` radians from each other as far as that can be had."""
    out: list = []
    while len(out) < n:
        tries = rng.normal(size=(24, 3))
        tries /= np.linalg.norm(tries, axis=1, keepdims=True)
        if out:
            near = np.arccos(np.clip(tries @ np.array(out).T, -1, 1)).min(axis=1)
            good = np.nonzero(near > apart)[0]
            out.append(tries[good[0] if len(good) else int(near.argmax())])
        else:
            out.append(tries[0])
    return np.array(out)


def _outline(points, turns: int = 14, sides: int = 30) -> float:
    """How far out the points reach on average, all round, seen from many sides."""
    rng = np.random.default_rng(1)
    total = 0.0
    for d in _directions(rng, turns, 0.4):
        a = np.cross(d, (0.0, 1.0, 0.0) if abs(d[1]) < 0.9 else (1.0, 0.0, 0.0))
        a /= np.linalg.norm(a)
        u, v = points @ a, points @ np.cross(d, a)
        far = np.zeros(sides)
        np.maximum.at(far, ((np.arctan2(v, u) / math.tau + 0.5) * sides).astype(int) % sides, np.hypot(u, v))
        total += far.mean()
    return total / turns


def _cut(p, r, planes, reach, soft: float = 0.0) -> tuple:
    """The ball ``r`` cut by planes at ``reach``: (radii, which plane cut each point, -1 for none). ``soft`` wears the edges round."""
    along = p @ planes.T
    far = np.where(along > 0.02, reach[None] / np.maximum(along, 0.02), 99.0)
    if soft > 0:
        every = np.concatenate([r[:, None], far], axis=1)
        low = every.min(axis=1, keepdims=True)
        out = low[:, 0] - soft * np.log(np.exp(-(every - low) / soft).sum(axis=1))
        return out, np.full(len(p), -1)
    k = far.argmin(axis=1)
    low = far[np.arange(len(p)), k]
    return np.minimum(r, low), np.where(low < r, k, -1)


def _to_the_line(p, tri, over, may) -> tuple:
    """Pull the points of a ball that are nearest to where ``over`` changes its sign onto that line, or what parts there would have an
    edge like a saw: (the ball, which of them moved). Only between points that ``may``."""
    a, b = np.concatenate([tri[:, (0, 1)], tri[:, (1, 2)], tri[:, (2, 0)]]).T
    here = (over[a] > 0) & (over[b] <= 0) & may[a] & may[b]
    a, b = a[here], b[here]
    t = over[a] / np.maximum(over[a] - over[b], 1e-9)          # how far along from the one that is over it to the one that isn't
    who, other, far = np.where(t < 0.5, a, b), np.where(t < 0.5, b, a), np.minimum(t, 1 - t)
    order = np.argsort(-far, kind="stable")                    # (the nearest crossing is the one that stays)
    q, went = p.copy(), np.zeros(len(p), bool)
    q[who[order]] = p[who[order]] * (1 - far[order, None]) + p[other[order]] * far[order, None]
    went[who] = True
    return q / np.linalg.norm(q, axis=1, keepdims=True), went


def _crystal(at, way, length: float, radius: float, turn: float, hue: float = 0.5, low_: float = 0.12) -> tuple:
    """A six-sided prism with a point, its sides flat: (points, normals, where in ``heart_picture`` each point is): dark at its root,
    bright at its tip, every side a little different."""
    way = way / np.linalg.norm(way)
    a = np.cross(way, (0.0, 1.0, 0.0) if abs(way[1]) < 0.9 else (1.0, 0.0, 0.0))
    a /= np.linalg.norm(a)
    b = np.cross(way, a)
    t = turn + np.arange(6) * math.tau / 6
    ring = np.cos(t)[:, None] * a + np.sin(t)[:, None] * b
    lopsided = 1.0 + 0.22 * np.array((0.6, -0.2, -0.9, -0.5, 0.3, 0.9))[:, None]                    # (its sides are never all as wide)
    shoulder = 1.0 - min(0.5, 1.7 * radius / length)
    low, high, tip = at + ring * radius * 0.86, at + way * length * shoulder + ring * radius * lopsided, at + way * length + ring[1] * radius * 0.25
    nxt = np.roll(np.arange(6), -1)
    tri = np.concatenate([np.stack([low, low[nxt], high[nxt]], axis=1), np.stack([low, high[nxt], high], axis=1),
                          np.stack([high, high[nxt], np.broadcast_to(tip, (6, 3))], axis=1)])
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    side = np.tile((0.02, 0.16, -0.12, 0.08, -0.17, -0.03), 3)[:, None]
    v = np.concatenate([np.tile((low_, low_, 0.62), (6, 1)), np.tile((low_, 0.62, 0.62), (6, 1)), np.tile((0.70, 0.70, 0.96), (6, 1))]) + side
    return tri.reshape(-1, 3), np.repeat(n, 3, axis=0), np.stack([np.full(54, hue), np.clip(v, 0.02, 0.98).reshape(-1)], axis=1)


def _cluster(rng, normal, reach: float, wide: float, n: int, long: tuple, thick: tuple, ceiling: float) -> list:
    """Crystals grown on a cut: the longest in the middle, all leaning outwards."""
    a = np.cross(normal, (0.0, 1.0, 0.0) if abs(normal[1]) < 0.9 else (1.0, 0.0, 0.0))
    a /= np.linalg.norm(a)
    b = np.cross(normal, a)
    out = []
    for i in range(n):
        k = math.sqrt((i + 0.35) / n)
        turn = i * 2.39996 + rng.uniform(-0.3, 0.3)
        side = math.cos(turn) * a + math.sin(turn) * b
        length = (long[1] + (long[0] - long[1]) * k) * rng.uniform(0.75, 1.15)
        length = min(length, max(ceiling - reach, 0.04) * (1.12 - 0.35 * k))
        out.append(_crystal(normal * (reach - 0.04) + side * wide * k, normal + side * k * rng.uniform(0.25, 0.8), length + 0.04, rng.uniform(*thick) * (1.25 - 0.5 * k), rng.uniform(0, 1), rng.uniform(0.05, 0.95)))
    return out


def _boxed(points, normals, tri, scale: float, shade=None) -> mesh.MeshData:
    """A mesh whose pictures are laid on from six sides, each triangle taking the side it faces most."""
    flat = np.cross(points[tri[:, 1]] - points[tri[:, 0]], points[tri[:, 2]] - points[tri[:, 0]])
    axis = np.abs(flat).argmax(axis=1)
    key = tri + axis[:, None] * len(points)
    used, idx = np.unique(key.reshape(-1), return_inverse=True)
    v, ax = used % len(points), used // len(points)
    p = points[v]
    uv = np.where(ax[:, None] == 0, p[:, [2, 1]], np.where(ax[:, None] == 1, p[:, [0, 2]], p[:, [0, 1]])) * scale + ax[:, None] * 0.37
    data = mesh.MeshData(p, normals[v], uv, idx)
    return data if shade is None else data.shaded(shade[v])


def _faceted(parts) -> mesh.MeshData:
    """One mesh of loose triangles with a normal for each corner."""
    return mesh.MeshData(*(np.concatenate([q[i] for q in parts]) for i in range(3)))


def _gem(planes, reach, rng, low: float, high: float) -> tuple:
    """A solid with flat sides, cut by ``planes`` at ``reach``, as a cut stone is: (points, normals, places in ``heart_picture``, which
    side) of each corner of its triangles."""
    n = len(planes)
    a, b, c = (np.array(v) for v in zip(*((i, j, k) for i in range(n) for j in range(i) for k in range(j)), strict=True))
    m = np.stack([planes[a], planes[b], planes[c]], axis=1)
    good = np.abs(np.linalg.det(m)) > 1e-6
    a, b, c = a[good], b[good], c[good]
    p = np.linalg.solve(m[good], np.stack([reach[a], reach[b], reach[c]], axis=1)[..., None])[..., 0]
    inside = (p @ planes.T <= reach + 1e-9).all(axis=1)
    p, on = p[inside], np.stack([a, b, c], axis=1)[inside]
    out: list = []
    for i in range(n):
        v = p[(on == i).any(axis=1)]
        if len(v) < 3:
            continue
        mid = v.mean(axis=0)
        side = np.cross(planes[i], (0.0, 1.0, 0.0) if abs(planes[i][1]) < 0.9 else (1.0, 0.0, 0.0))
        v = v[np.argsort(np.arctan2((v - mid) @ np.cross(planes[i], side), (v - mid) @ side))]
        shade = rng.uniform(low, high)
        glow = np.clip(shade + rng.uniform(-0.16, 0.16, len(v)), 0.05, 0.95)                # light wanders about in it
        for j in range(1, len(v) - 1):
            out.append((v[[0, j, j + 1]], glow[[0, j, j + 1]], i))
    points = np.concatenate([q for q, _g, _i in out])
    which = np.repeat([i for _q, _g, i in out], 3)
    return points, planes[which], np.stack([np.full(len(points), 0.5), np.concatenate([g for _q, g, _i in out])], axis=1), which


def _floor(corners, normals, middles, wide: float) -> tuple:
    """Where it broke: dull stone, lit from between the crystals that stand on it: (points, normals, places in ``heart_picture``)."""
    points = corners.reshape(-1, 3)
    near = np.exp(-(np.linalg.norm(points[:, None] - middles[None], axis=2).min(axis=1) / wide) ** 2)
    return points, np.repeat(normals, 3, axis=0), np.stack([np.full(len(points), 0.5), 0.03 + 0.20 * near], axis=1)


@functools.lru_cache(maxsize=64)
def rock(size: int, which: int) -> tuple:
    """(crust, heart) of one rock, a metre in radius. ``size``: 0 large, 1 one that has lost its sides, 2 a chip."""
    rng = np.random.default_rng(100 * size + which + 7)
    p, tri = mesh.icosphere(4)
    r = 1.0 + 0.42 * (pr.noise3(p * 1.15, 2, seed=int(rng.integers(1 << 30))) - 0.5)
    planes = _directions(rng, (15, 13, 14)[size], (0.55, 0.55, 0.62)[size])
    # the first planes are where it broke: the heart lies open there
    open_ = (2, 2, 0)[size]
    reach = rng.uniform(*((0.80, 1.0), (0.80, 1.0), (0.80, 0.95))[size], len(planes))
    reach[:open_] = rng.uniform(*((0.64, 0.72), (0.34, 0.46), (1, 1))[size], open_)
    if size == 1:                                    # not back to back, or it would be a slice
        planes[1] = planes[1] - planes[0] * max(0.0, float(planes[1] @ planes[0])) - planes[0] * 0.45
        planes[1] /= np.linalg.norm(planes[1])
        reach[1] += 0.16
    if size == 2:
        while True:
            points, n, uv, side = _gem(planes, reach, np.random.default_rng(which), 0.26, 0.92)
            far = np.linalg.norm(points, axis=1)
            if far.max() < 1.10:
                break
            tip = points[far.argmax()] / far.max()   # too sharp a corner: another side takes it off
            planes, reach = np.concatenate([planes, tip[None]]), np.append(reach, 1.0)
        tri = points.reshape(-1, 3, 3)
        k = 0.97 / _outline(np.concatenate([tri[:, i] * (1 - t) + tri[:, (i + 1) % 3] * t for i in range(3) for t in np.arange(8) / 8]))
        skin = np.isin(side, (0, 1))                 # two sides still wear their crust
        heart = _faceted([(points[~skin] * k, n[~skin], uv[~skin])])
        rest = points[skin] * k
        return _boxed(rest, n[skin], np.arange(len(rest)).reshape(-1, 3), ROCK_RADIUS[2] / METRE / GRAIN), heart
    r, _c = _cut(p, r, planes[open_:], reach[open_:], soft=0.045)
    dent = np.zeros(len(p))
    for c in _directions(rng, (7, 4)[size], 0.75):
        wide, deep = rng.uniform(0.22, 0.52), rng.uniform(0.05, 0.12)
        q = np.arccos(np.clip(p @ c, -1, 1)) / wide
        dent += np.where(q < 1, -deep * (1 - q * q), 0) + deep * 0.42 * np.exp(-((q - 1.05) / 0.2) ** 2)
    fine = 0.085 * (pr.noise3(p * 4.6, 3, seed=int(rng.integers(1 << 30))) - 0.5)
    r = r + dent + fine
    def far(q):                                      # how far out each plane is that broke it
        return reach[None, :open_] / np.maximum(q @ planes[:open_].T, 0.02)

    over = r - far(p).min(axis=1)                    # how much came off at each point
    p, lip = _to_the_line(p, tri, over, np.ones(len(p), bool))
    over = np.where(lip, 0.0, over)
    p, _ridge = _to_the_line(p, tri, far(p)[:, 0] - far(p)[:, 1], over > 0)
    r = np.where(lip | (over > 0), far(p).min(axis=1), r)
    squeeze = rng.uniform(0.88, 1.08, 3)
    points = p * r[:, None]
    grown = []
    for i in range(open_):
        wide = math.sqrt(max(0.05, 1 - reach[i] ** 2)) * (0.60 if size == 0 else 0.66)
        grown += _cluster(rng, planes[i], reach[i], wide, (17, 30)[size], ((0.12, 0.40), (0.16, 0.62))[size], ((0.030, 0.062), (0.044, 0.096))[size], (1.03, 0.97)[size])
    k = OUTLINE / _outline(np.concatenate([points] + [c[0] for c in grown]) * squeeze)
    points = points * squeeze * k
    broken = over[tri].sum(axis=1) > 0
    normals = mesh.flat_normals(points, tri[~broken])
    shade = np.clip(0.80 + 3.2 * (dent + fine), 0.35, 1.12)
    crust = _boxed(points, normals, tri[~broken], ROCK_RADIUS[size] / METRE / GRAIN, shade)
    floor = points[tri[broken]]
    n = np.cross(floor[:, 1] - floor[:, 0], floor[:, 2] - floor[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    parts = [_floor(floor, n, planes[:open_] * reach[:open_, None] * squeeze * k, 0.42)]
    for q, m, uv in grown:
        m = m / squeeze
        parts.append((q * squeeze * k, m / np.linalg.norm(m, axis=1, keepdims=True), uv))
    return crust, _faceted(parts)


@functools.lru_cache(maxsize=8)
def boulder(which: int) -> mesh.MeshData:
    """A rock of few triangles, a metre in radius, for where it is only ever seen small."""
    rng = np.random.default_rng(900 + which)
    p, tri = mesh.icosphere(2)
    r = 1.0 + 0.5 * (pr.noise3(p * 1.3, 2, seed=int(rng.integers(1 << 30))) - 0.5)
    r, _cut_by = _cut(p, r, _directions(rng, 10, 0.6), rng.uniform(0.62, 0.95, 10), soft=0.05)
    points = p * r[:, None] * rng.uniform(0.7, 1.15, 3)
    points = points / _outline(points)
    return _boxed(points, mesh.flat_normals(points, tri), tri, 0.9)


# ---------------------------------------------------------------------------- surfaces
@functools.lru_cache(maxsize=8)
def crust_pictures(kind: str, stops: tuple, size: int = 512) -> tuple:
    """(colour, normals, roughness) of a crust that tiles. ``kind``: stone, ice, basalt or iron."""
    seed = {"stone": 3, "ice": 11, "basalt": 19, "iron": 27, "moss": 35}[kind]
    low, mid, fine = pr.fbm(size, size, 4, 6, 0.55, seed), pr.fbm(size, size, 12, 4, 0.6, seed + 1), pr.fbm(size, size, 64, 3, 0.7, seed + 2)
    ridge = 1 - np.abs(pr.fbm(size, size, 7, 5, 0.55, seed + 3) * 2 - 1)
    pits = np.clip((pr.fbm(size, size, 22, 2, 0.5, seed + 4) - 0.62) * 5, 0, 1)
    tone = 0.45 * low + 0.35 * mid + 0.2 * fine
    height = 0.5 * mid + 0.35 * fine + 0.3 * low - 0.35 * pits
    if kind == "ice":                                # smooth, with cracks running through it
        crack = np.clip((ridge - 0.93) * 14, 0, 1)
        tone = 0.65 * low + 0.35 * mid - 0.45 * crack
        height = 0.35 * low + 0.12 * fine - 0.35 * crack
    elif kind == "basalt":                           # blistered
        height = 0.4 * mid + 0.25 * fine - 0.65 * pits
        tone -= 0.25 * pits
    elif kind == "iron":                             # thumbed by the fire, and lined
        height = 0.7 * mid + 0.08 * fine - 0.3 * pits
    elif kind == "moss":
        height = 0.45 * fine + 0.4 * mid
    tone = np.clip((tone - tone.mean()) / (tone.std() * 4) + 0.5, 0, 1)
    colour = pr.colorize(tone, [(t, c) for t, c in stops])
    rough = np.clip({"stone": 0.92, "ice": 0.42, "basalt": 0.86, "iron": 0.46, "moss": 0.95}[kind] + (fine - 0.5) * 0.35, 0.1, 1.0)
    mr = np.zeros((size, size, 4), np.uint8)
    mr[..., 1] = rough * 255
    mr[..., 2] = 255
    mr[..., 3] = 255
    return colour, textures.normal_map_from_height(height, 9.0), mr


def heart_picture(colours, size: int = 64) -> np.ndarray:
    """What the hearts are painted from: from the root of a crystal at the top, deep and dark, to its tip at the bottom, where the light
    gathers; and across, crystals of slightly different colours. ``colours``: root, middle, tip."""
    v = np.linspace(0, 1, size, dtype=np.float32)[:, None]
    u = np.linspace(-1, 1, size, dtype=np.float32)[None]
    a, b, c = (np.array(q, np.float32) / 255 for q in colours)
    k = v + 0.07 * u
    out = np.stack([np.interp(k, (0.0, 0.12, 0.34, 0.62, 0.82, 1.0), (a[i] * 0.16, a[i] * 0.6, a[i] * 0.55 + b[i] * 0.22, b[i] * 0.62, b[i], c[i])) for i in range(3)], axis=-1)
    out *= (1 + 0.12 * u)[..., None]
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)


def heart_gloss(size: int = 64) -> np.ndarray:
    """How rough each part of ``heart_picture`` is: where it broke it is dull stone, and only the crystals catch the sun."""
    out = np.zeros((size, size, 4), np.uint8)
    out[..., 1] = (np.interp(np.linspace(0, 1, size), (0.0, 0.14, 0.24, 1.0), (0.95, 0.85, 0.24, 0.16)) * 255).astype(np.uint8)[:, None]
    out[..., 2:] = 255
    return out


class Rocks:
    """One place's rocks, ready to draw. Making them uses no OpenGL."""

    def __init__(self, ctx, look):
        def tex(a, srgb, repeat=True):
            return None if ctx is None else textures.Later(ctx, a, srgb=srgb, repeat=repeat)

        colour, bumps, mr = crust_pictures(look.crust, look.stops)
        shine, gloss = tex(heart_picture(look.heart[0]), True, False), tex(heart_gloss(), False, False)
        self.pictures = [tex(colour, True), tex(bumps, False), tex(mr, False), shine, gloss]
        self.crust = Material("crust", base_color=(255, 255, 255), roughness=1.0, metallic=0.6 if look.crust == "iron" else 0.0, base_color_tex=self.pictures[0],
                              normal_tex=self.pictures[1], metal_rough_tex=self.pictures[2], rim=look.rim, rim_strength=look.edge, rim_power=2.6, fog=0.0)
        colours, glow = look.heart
        self.heart = Material("heart", base_color=(150, 150, 150), base_color_tex=shine, roughness=1.0, metal_rough_tex=gloss, emissive=(255, 255, 255), emissive_tex=shine, emissive_strength=glow,
                              rim=colours[2], rim_strength=0.45, rim_power=2.2, fog=0.0)

        def up(data):
            return data if ctx is None or not len(data.indices) else mesh.Mesh(ctx, data)

        self.shapes = [[tuple(up(d) for d in rock(size, i)) for i in range(n)] for size, n in enumerate(SHAPES)]
        self.made = [] if ctx is None else self.pictures + [p for shapes in self.shapes for parts in shapes for p in parts if isinstance(p, mesh.Mesh)]

    def draw(self, r, posed) -> None:
        """``posed``: {(size, shape): (matrices, tints of the crust, tints of the heart)}."""
        for (size, i), (mats, *both) in posed.items():
            for part, mat, tints in zip(self.shapes[size][i], (self.crust, self.heart), both, strict=True):
                if not isinstance(part, mesh.MeshData) or len(part.indices):
                    r.draw_instanced(part, mat, mats, tints)

    def release(self) -> None:
        for thing in self.made:
            thing.release()


# ---------------------------------------------------------------------------- how they lie
def character(rock_) -> tuple:
    """A rock's own shape and way of tumbling, from its classic outline: (which shape, axis, how it lay at first as a quaternion)."""
    a, b, c = rock_.pts[0], rock_.pts[1], rock_.pts[2]
    k = [abs(math.sin(v * 127.1)) * 9973.7 % 1.0 for v in (*a, *b, *c)]
    up, turn = 0.35 + 0.65 * k[0], k[1] * math.tau           # mostly about an upright axis, as its outline turned
    flat = math.sqrt(1 - up * up)
    axis = np.array((flat * math.cos(turn), up, flat * math.sin(turn)))
    q = np.array([v - 0.5 for v in k[2:]])
    q /= max(float(np.linalg.norm(q)), 1e-6)
    return int(k[0] * 7919) % SHAPES[rock_.size], axis, q
