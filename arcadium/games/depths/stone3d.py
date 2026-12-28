"""What the Depths are cut from: floors, walls, the rock over them, columns and stairs, and the pictures on their stones.

Everything is made for one tile of the game, ``TILE`` metres square with its middle at (0, 0), y up. The stones are real blocks
with rounded edges, because the light comes from one lantern held low over them: every joint has to have its own shadow. Joints
always run along the borders of a tile, so the squares that the game is played on can be read off the floor.

A wall's piece stands on y = 0 with its face on z = 0, looking towards +z, and is ``HIGH`` metres tall. Nothing here is ever lower:
where a wall would hide the floor behind it, ``halls3d`` lets it down into the ground.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, procedural, textures
from ...engine.masonry import box_corners, course, courses, grain_along, hewn, parcel, prisms, rects, sheet, slabs

TILE = 1.5                     # metres to one tile of the game
HALF = TILE / 2
HIGH = 1.5                     # how tall the walls stand
LOW = 0.42                     # and what is left of one that would be in the way
SPAN = 3.0                     # metres one copy of a surface's picture covers
DEEP = 1.9                     # how far down a stairwell goes before it is only dark
F32 = np.float32
FLAT = m3.rotate_x(-math.pi / 2)     # lays a piece built upright, facing +z, on the ground


# ---------------------------------------------------------------------------- surfaces
def _pack(rgb) -> np.ndarray:
    out = np.empty(rgb.shape[:2] + (4,), np.uint8)
    out[..., :3] = np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
    out[..., 3] = 255
    return out


def _tone(k, lo, hi) -> np.ndarray:
    return np.asarray(lo, F32) + (np.asarray(hi, F32) - np.asarray(lo, F32)) * np.clip(k, 0, 1)[..., None]


def _veins(size: int, cells: int, seed: int, wide: float) -> np.ndarray:
    """Thin wandering lines (1 on the line, 0 away from it): where a noise crosses its middle."""
    n = procedural.fbm(size, size, cells, 4, 0.55, seed)
    slope = np.hypot(np.roll(n, -1, 1) - np.roll(n, 1, 1), np.roll(n, -1, 0) - np.roll(n, 1, 0)) * 0.5
    return np.clip(1.0 - np.abs(n - 0.5) / np.maximum(slope * wide, 1e-5), 0, 1)


def sandstone(size: int = 1024, seed: int = 5):
    """Pale stone, laid down in beds long ago: broad stains, worn hollows, a hair crack here and there. (Colour, normals.)"""
    fb = procedural.fbm
    broad, stain, grain = fb(size, size, 3, 5, 0.55, seed), fb(size, size, 6, 5, 0.6, seed + 1), fb(size, size, 60, 3, 0.65, seed + 2)
    crack = _veins(size, 4, seed + 3, 1.6) * np.clip(broad * 3.2 - 1.7, 0, 1)
    worn = np.clip((stain - 0.56) * 5, 0, 1)
    k = 0.56 + 0.42 * (broad - 0.5) + 0.34 * (grain - 0.5) - 0.10 * worn
    rgb = _tone(k, (0.60, 0.58, 0.57), (1.0, 0.98, 0.94)) * (1 - 0.6 * crack[..., None])
    rgb = rgb * (1 - 0.20 * np.clip(stain * 2.4 - 1.3, 0, 1)[..., None] * np.array([0.6, 0.8, 1.0], F32))
    return _pack(rgb), textures.normal_map_from_height(0.5 * broad + 0.3 * grain - 0.35 * worn - 0.5 * crack, 6.0)


def brick(size: int = 512, seed: int = 25):
    """Hard-fired clay with soot rubbed into it."""
    fb = procedural.fbm
    broad, grain = fb(size, size, 6, 4, 0.55, seed), fb(size, size, 44, 3, 0.65, seed + 1)
    soot = np.clip(fb(size, size, 4, 5, 0.55, seed + 2) * 2.4 - 1.25, 0, 1)
    rgb = _tone(0.5 + 0.6 * (broad - 0.5) + 0.45 * (grain - 0.5), (0.60, 0.55, 0.53), (1.0, 0.95, 0.92)) * (1 - 0.32 * soot[..., None])
    return _pack(rgb), textures.normal_map_from_height(0.4 * broad + 0.6 * grain, 5.5)


def basalt(size: int = 1024, seed: int = 45):
    """Black rock that was once molten: ropes and ripples of it, with a dull shine. (Colour, normals, roughness.)"""
    fb = procedural.fbm
    warp, grain = fb(size, size, 4, 4, 0.5, seed), fb(size, size, 52, 3, 0.6, seed + 1)
    yy, xx = np.mgrid[0:size, 0:size].astype(F32) / size
    ropes = 0.5 + 0.5 * np.sin((xx * 5 + yy * 9 + warp * 4.2) * math.tau)
    calm = np.clip(fb(size, size, 3, 3, 0.5, seed + 3) * 2.6 - 0.9, 0, 1)
    ropes = 0.5 + (ropes - 0.5) * calm
    k = 0.35 * warp + 0.3 * grain + 0.35 * ropes
    rgb = _tone(k, (0.50, 0.48, 0.51), (1.0, 0.97, 1.0))
    rough = np.zeros((size, size, 3), F32)
    rough[..., 1] = np.clip(0.5 + 0.7 * grain - 0.25 * ropes, 0.3, 1.0)
    rough[..., 2] = 1.0
    return _pack(rgb), textures.normal_map_from_height(0.35 * warp + 0.2 * grain + 0.45 * ropes, 6.0), _pack(rough)


def rock(size: int = 1024, seed: int = 65):
    """The living rock over everything: split and jagged."""
    fb = procedural.fbm
    broad, mid, grain = fb(size, size, 4, 5, 0.6, seed), fb(size, size, 11, 4, 0.6, seed + 1), fb(size, size, 50, 3, 0.6, seed + 2)
    facets = np.floor(broad * 9) / 9
    k = 0.45 * facets + 0.3 * mid + 0.3 * grain
    crack = _veins(size, 6, seed + 3, 2.2)
    rgb = _tone(k, (0.46, 0.45, 0.47), (1.0, 0.98, 0.96)) * (1 - 0.55 * crack[..., None])
    return _pack(rgb), textures.normal_map_from_height(0.8 * facets + 0.35 * mid + 0.15 * grain - 0.4 * crack, 8.0)


def moss(size: int = 512, seed: int = 85):
    """A cushion of short tufts."""
    fb = procedural.fbm
    broad, tufts = fb(size, size, 6, 4, 0.55, seed), fb(size, size, 52, 3, 0.7, seed + 1)
    rgb = _tone(0.3 * broad + 0.9 * tufts - 0.12, (0.18, 0.24, 0.13), (0.90, 1.0, 0.60)) * (0.7 + 0.6 * broad[..., None])
    return _pack(rgb), textures.normal_map_from_height(0.3 * broad + 0.8 * tufts, 10.0)


def wood(size: int = 512, seed: int = 105):
    """Old boards, the grain along v."""
    fb = procedural.fbm
    warp = fb(size, size, 3, 3, 0.5, seed)
    x = np.arange(size, dtype=F32)[None, :] / size
    rings = 0.5 + 0.5 * np.sin((x * 12 + warp * 1.7) * math.tau)
    fine = procedural.value_noise(size * 6, size, 500, seed + 1)[:, ::6] * 0.6 + 0.4 * procedural.value_noise(size, size, 90, seed + 2)[:1].repeat(size, 0)
    rgb = _tone(0.3 * rings + 0.7 * fine, (0.42, 0.36, 0.31), (1.0, 0.93, 0.83))
    return _pack(rgb), textures.normal_map_from_height(0.3 * rings + 0.6 * fine, 4.5)


def cloth(size: int = 256, seed: int = 125):
    """Rough homespun: over and under."""
    y, x = np.mgrid[0:size, 0:size].astype(F32) / size
    n = 32
    weave = np.maximum(np.abs(np.sin(x * n * math.pi)) * (np.sin(y * n * math.pi) > 0), np.abs(np.sin(y * n * math.pi)) * (np.sin(x * n * math.pi) > 0))
    fade = procedural.fbm(size, size, 4, 4, 0.55, seed)
    return _pack(_tone(0.35 + 0.3 * weave + 0.6 * (fade - 0.3), (0.55, 0.53, 0.52), (1.0, 1.0, 1.0))), textures.normal_map_from_height(0.5 * weave + 0.4 * fade, 2.2)


def ripples(size: int = 512, seed: int = 145) -> np.ndarray:
    """The skin of black water, hardly moving."""
    h = 0.65 * procedural.fbm(size, size, 5, 3, 0.45, seed) + 0.35 * procedural.fbm(size, size, 13, 2, 0.5, seed + 1)
    return textures.normal_map_from_height(h, 2.0)


def embers(size: int = 512, seed: int = 165) -> np.ndarray:
    """What lies under the last floors: rock on the point of melting, from dull red to orange."""
    fb = procedural.fbm
    k = np.clip(0.75 * fb(size, size, 5, 5, 0.55, seed) + 0.5 * fb(size, size, 22, 3, 0.6, seed + 1) - 0.25, 0, 1)
    rgb = _tone(k * 1.6, (0.30, 0.03, 0.01), (1.0, 0.34, 0.06)) + _tone(k * 2.4 - 1.5, (0, 0, 0), (0.1, 0.42, 0.2))
    return _pack(rgb)


# ---------------------------------------------------------------------------- floors
def flags(seed: int, small: float = 0.72, uneven: float = 0.010, level: float = 0.0, gap: float = 0.02, joint: float = 0.034, bevel: float = 0.026, tilt: float = 0.02, dry: float = 0.0) -> mesh.MeshData:
    """Flagstones over one tile, each lying a little its own way. The joints on the tile's border are the widest. ``dry``: how
    many of them have kept their heads over the water."""
    rng = np.random.default_rng(seed)
    cut: list = []
    parcel(rng, -HALF, -HALF, HALF, HALF, small, cut)
    b = np.array(cut)
    room = np.where(np.isclose(np.abs(b), HALF), joint, gap) / 2 * np.array([1, 1, -1, -1])
    n = len(b)
    front = level + rng.normal(0, uneven, n).clip(-2 * uneven, 1.3 * uneven)
    front = np.where(rng.random(n) < dry, 0.014, front)
    stones = slabs(rects(b + room), front, rng, bevel, rng.uniform(0.74, 1.06, n), back=level - 0.07, tilt=tilt, tile=SPAN)
    return mesh.merge([stones, sheet(-HALF, -HALF, HALF, HALF, level - 0.045, 0.22)]).transformed(FLAT)


def basket(seed: int, level: float = 0.0) -> mesh.MeshData:
    """Broad bricks laid two and two, over and under, inside a kerb of longer ones: a floor of a better house."""
    rng = np.random.default_rng(seed)
    e, w = 0.02, 0.17                                                # half the joint on the border, how wide the kerb is
    quads = []
    lo, hi = -HALF + e, HALF - e
    for a, b in zip(np.linspace(lo, hi - w, 4)[:-1], np.linspace(lo, hi - w, 4)[1:], strict=True):
        g = 0.006
        for x0, y0, x1, y1 in ((a, lo, b, lo + w), (-b, hi - w, -a, hi), (lo, -b, lo + w, -a), (hi - w, a, hi, b)):
            quads.append((x0 + g, y0 + g, x1 - g, y1 - g))
    inner = HALF - e - w
    cell = 2 * inner / 2
    for i in range(2):
        for j in range(2):
            x, y = -inner + i * cell, -inner + j * cell
            for k in range(2):
                t0, t1 = k * cell / 2 + 0.007, (k + 1) * cell / 2 - 0.007
                quads.append((x + 0.007, y + t0, x + cell - 0.007, y + t1) if (i + j) % 2 else (x + t0, y + 0.007, x + t1, y + cell - 0.007))
    n = len(quads)
    front = level + rng.normal(0, 0.005, n)
    front[rng.random(n) < 0.035] -= 0.03                             # one here and there has sunk
    dark = rng.uniform(0.78, 1.04, n) * np.where(np.arange(n) < 12, 0.8, 1.0)
    worn = slabs(rects(quads), front, rng, 0.014, dark, back=level - 0.06, tilt=0.03, tile=SPAN)
    return mesh.merge([worn, sheet(-HALF, -HALF, HALF, HALF, level - 0.034, 0.25)]).transformed(FLAT)


def _halve(poly, point, way) -> tuple:
    """A polygon cut in two along a line."""
    side = (poly - point) @ np.array([-way[1], way[0]])
    parts: tuple = ([], [])
    n = len(poly)
    for i in range(n):
        j = (i + 1) % n
        if side[i] >= 0:
            parts[0].append(poly[i])
        if side[i] <= 0:
            parts[1].append(poly[i])
        if side[i] * side[j] < 0:
            t = side[i] / (side[i] - side[j])
            at = poly[i] + (poly[j] - poly[i]) * t
            parts[0].append(at)
            parts[1].append(at)
    return np.array(parts[0]), np.array(parts[1])


def _area(p) -> float:
    q = np.roll(p, -1, 0)
    return float((p[:, 0] * q[:, 1] - q[:, 0] * p[:, 1]).sum() / 2)


def cracked(rng, half: float, pieces: int) -> list:
    """A square broken into ``pieces`` uneven plates (counter-clockwise outlines), the biggest broken again each time."""
    plates = [np.array([(-half, -half), (half, -half), (half, half), (-half, half)], np.float64)]
    while len(plates) < pieces:
        k = int(np.argmax([_area(p) for p in plates]))
        p = plates.pop(k)
        long = p - np.roll(p, 1, 0)
        along = long[int(np.argmax((long ** 2).sum(axis=1)))]
        a = math.atan2(along[1], along[0]) + math.pi / 2 + rng.normal(0, 0.38)
        a, b = _halve(p, p.mean(axis=0) + rng.normal(0, 0.12, 2) * half, np.array([math.cos(a), math.sin(a)]))
        plates += [q for q in (a, b) if len(q) > 2 and _area(q) > 1e-4]
    return plates


def plates(outlines, fronts, rng, gap: float = 0.03, bevel: float = 0.02, base: float = -0.12, shade=None) -> mesh.MeshData:
    """Thick plates of rock with the given outlines (in x and y, facing +z), drawn in by half the ``gap`` between them. Their
    sides are black: whatever glows, glows from under them."""
    parts = []
    shade = rng.uniform(0.7, 1.08, len(outlines)) if shade is None else shade
    for p, front, k in zip(outlines, fronts, shade, strict=True):
        e = np.roll(p, -1, 0) - p
        e /= np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-9)
        out = np.stack([e[:, 1], -e[:, 0]], axis=1)
        before = np.roll(out, 1, 0)
        mitre = (out + before) / np.maximum(1.0 + (out * before).sum(axis=1, keepdims=True), 0.35)
        rim, top = p - mitre * gap / 2, p - mitre * (gap / 2 + bevel)
        n = len(p)
        lean = rng.normal(0, 0.012, 2)
        z = lambda xy, f=front, m=p.mean(axis=0), s=lean: f + (xy - m) @ s  # noqa: E731
        up = np.array([-lean[0], -lean[1], 1.0])
        up /= np.linalg.norm(up)
        soft = np.concatenate([mitre * 0.7, np.full((n, 1), 0.7)], axis=1)
        side = np.concatenate([mitre, np.zeros((n, 1))], axis=1)
        rows = [(rim, np.full(n, base), side, 0.12), (rim, z(rim) - bevel, side, 0.55), (top, z(top), soft * 0.4 + up * 0.75, 1.0)]
        pos = np.concatenate([np.column_stack([xy, h]) for xy, h, _n, _k in rows])
        nor = np.concatenate([v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9) for _xy, _h, v, _k in rows])
        shift = rng.random(2) * 5
        uv = pos[:, :2] * (1, -1) / SPAN + shift + np.concatenate([np.zeros((2 * n, 1)), np.zeros((n, 1))])
        i = np.arange(n)
        j = (i + 1) % n
        idx = [np.stack([a + i, a + j, b + j, a + i, b + j, b + i], axis=1).reshape(-1) for a, b in ((0, n), (n, 2 * n))]
        idx.append(np.stack([np.full(n - 2, 2 * n), 2 * n + i[1:-1], 2 * n + i[2:]], axis=1).reshape(-1))
        d = mesh.MeshData(pos, nor, uv, np.concatenate(idx), grain_along(nor, (1, 0, 0)))
        parts.append(d.shaded(np.repeat([c * k for *_r, c in rows], n)))
    return mesh.merge(parts)


def crust(seed: int, pieces: int = 5, gap: float = 0.03, level: float = 0.0) -> mesh.MeshData:
    """The last floors: plates of black rock with cracks between them. What shows in the cracks is ``under``."""
    rng = np.random.default_rng(seed)
    cut = cracked(rng, HALF - 0.004, pieces)
    front = level + rng.normal(0, 0.014, len(cut)).clip(-0.03, 0.018)
    return plates(cut, front, rng, gap, 0.022, level - 0.12).transformed(FLAT)


def under(level: float = -0.10) -> mesh.MeshData:
    """A sheet lying under one tile's plates."""
    s = mesh.plane(TILE, TILE)
    return mesh.MeshData(s.positions + np.float32((0, level, 0)), s.normals, s.positions[:, [0, 2]] / TILE, s.indices, s.tangents)


def drifts(seed: int, amount: float = 0.0, thick: float = 0.05, cells: int = 14) -> mesh.MeshData:
    """Moss or ash lying over a tile in patches: a cushion whose thin places sink out of sight between the stones."""
    big = procedural.fbm(cells + 1, cells + 1, 3, 3, 0.6, seed)
    small = procedural.value_noise(cells + 1, cells + 1, 9, seed + 1)
    x, z = np.meshgrid(np.linspace(-HALF, HALF, cells + 1), np.linspace(-HALF, HALF, cells + 1))
    edge = np.clip((HALF - np.maximum(np.abs(x), np.abs(z))) / 0.14, 0, 1)       # thin at the border, so the joint still shows
    y = thick * np.clip((big * 0.85 + small * 0.35 - 0.72 + amount) * 3.0, -0.6, 1.0) * edge - 0.02 * (1 - edge) + 0.004
    pos = np.stack([x, y, z], axis=2).reshape(-1, 3).astype(F32)
    a = (np.arange(cells)[:, None] * (cells + 1) + np.arange(cells)[None, :]).reshape(-1)
    q = np.stack([a, a + cells + 1, a + cells + 2, a + 1], axis=1)
    q = q[y.reshape(-1)[q].max(axis=1) > -0.008]
    if not len(q):
        q = np.array([[0, cells + 1, cells + 2, 1]])
    used, idx = np.unique(q[:, [0, 1, 2, 0, 2, 3]].reshape(-1), return_inverse=True)
    return mesh.MeshData(pos[used], None, pos[used][:, [0, 2]] / 0.9, idx).shaded(lambda p: 0.55 + 0.45 * np.clip(p[:, 1] / thick, 0, 1))


def water() -> mesh.MeshData:
    """A sheet of water over one tile, its picture running on from tile to tile."""
    s = mesh.plane(TILE, TILE)
    return mesh.MeshData(s.positions, s.normals, s.uvs / 2.0, s.indices, s.tangents)


# ---------------------------------------------------------------------------- walls
CAP = 0.17                     # the coping's height
OVER = 0.055                   # how far it stands out over the wall


def ashlar(seed: int, lo: float = 0.26, hi: float = 0.42, rough: float = 1.0) -> mesh.MeshData:
    """Dressed blocks in courses on a plinth, as wide as a tile."""
    rng = np.random.default_rng(seed)
    gap = 0.011
    top = HIGH - CAP
    ys = courses(rng, top - 0.22, lo, hi) + 0.22
    quads = []
    for y0, y1 in zip(ys[:-1], ys[1:], strict=True):
        xs = course(rng, -HALF, HALF, 0.4, 0.8)
        quads += [(a + gap, y0 + gap, b - gap, y1 - gap) for a, b in zip(xs[:-1], xs[1:], strict=True)]
    n = len(quads)
    front = rng.uniform(0.0, 0.03, n) * rough
    front[rng.random(n) < 0.07 * rough] = -0.016
    stones = slabs(rects(quads), front, rng, 0.022, rng.uniform(0.70, 1.06, n), tile=SPAN)
    return mesh.merge([stones, sheet(-HALF, 0, HALF, HIGH, -0.03, 0.3), _plinth(rng, 0.22, 0.07)])


def _plinth(rng, high: float, deep: float) -> mesh.MeshData:
    xs = course(rng, -HALF, HALF, 0.55, 0.9)
    blocks = [box_corners(((a + b) / 2, high / 2 - 0.03, deep / 2 - 0.05), (b - a - 0.016, high + 0.05, deep + 0.1)) for a, b in zip(xs[:-1], xs[1:], strict=True)]
    return hewn(blocks, rng, 0.026, rng.uniform(0.62, 0.88, len(blocks)), tile=SPAN)


def brickwork(seed: int) -> mesh.MeshData:
    """Long thin bricks in running bond over a footing, with a course standing on end near the top."""
    rng = np.random.default_rng(seed)
    y0, top, stand = 0.18, HIGH - CAP, 0.2
    rows = 9
    h, w, gap = (top - stand - y0) / rows, TILE / 5, 0.008
    quads, front = [], []
    for r in range(rows):
        off = w / 2 if r % 2 else 0.0
        for i in range(-1, 6):
            a, b = max(-HALF, -HALF + i * w + off), min(HALF, -HALF + (i + 1) * w + off)
            if b - a > 0.05:
                quads.append((a + gap, y0 + r * h + gap, b - gap, y0 + (r + 1) * h - gap))
                k = rng.random()
                front.append(-0.026 if k < 0.03 else 0.022 if k > 0.97 else rng.uniform(0.0, 0.008))
    n = 12
    for i in range(n):
        quads.append((-HALF + i * TILE / n + gap * 0.8, top - stand + gap, -HALF + (i + 1) * TILE / n - gap * 0.8, top - gap))
        front.append(rng.uniform(0.022, 0.03))
    stones = slabs(rects(quads), np.array(front), rng, 0.011, rng.uniform(0.62, 1.1, len(quads)), back=-0.03, tilt=0.03, tile=SPAN)
    return mesh.merge([stones, sheet(-HALF, 0, HALF, HIGH, -0.022, 0.32), _plinth(rng, y0, 0.05)])


def organ(seed: int) -> mesh.MeshData:
    """A wall that nobody built: basalt columns standing in a row, some of them broken off."""
    rng = np.random.default_rng(seed)
    r = 0.15
    dx = r * math.sqrt(3)
    c, tops = [], []
    for row, z in ((0, -r * 0.62), (1, -r * 2.12)):
        for i in range(-4, 5):
            x = (i + 0.5 * row) * dx
            if abs(x) <= HALF + 0.02:
                c.append((x, -z))
                tops.append(HIGH + rng.uniform(-0.05, 0.10) if row or rng.random() < 0.62 else rng.uniform(0.35, HIGH - 0.1))
    up = m3.rotate_x(-math.pi / 2)
    flip = np.array(c) * (1, 1)
    stones = prisms(flip, r, tops, rng, base=-0.05, bevel=0.018, tile=SPAN).transformed(up)
    return mesh.merge([stones, sheet(-HALF, 0, HALF, HIGH, -0.3, 0.12)])


def growth(seed: int, amount: float = 0.0, thick: float = 0.06, cells: int = 16) -> mesh.MeshData:
    """Moss on a wall: it climbs from the damp foot and hangs down over the top in tongues."""
    rows = round(cells * HIGH / TILE)
    x, y = np.meshgrid(np.linspace(-HALF, HALF, cells + 1), np.linspace(0, HIGH - 0.02, rows + 1))
    big, small = procedural.fbm(cells + 1, rows + 1, 3, 3, 0.55, seed), procedural.value_noise(cells + 1, rows + 1, 9, seed + 1)
    tongues = procedural.value_noise(cells + 1, 4, 6, seed + 2)[1]
    k = big * 0.7 + small * 0.3 - 0.72 + amount + 0.6 * np.exp(-y / 0.26) + 0.95 * np.clip(tongues[None] - 0.4, 0, 1) * np.clip((y - 0.35) / (HIGH - 0.35), 0, 1) ** 1.4
    z = thick * np.clip(k * 2.6, -0.5, 1.0) * (0.7 + 0.6 * small)
    pos = np.stack([x, y, z + 0.012], axis=2).reshape(-1, 3).astype(F32)
    a = (np.arange(rows)[:, None] * (cells + 1) + np.arange(cells)[None, :]).reshape(-1)
    q = np.stack([a, a + 1, a + cells + 2, a + cells + 1], axis=1)
    q = q[z.reshape(-1)[q].max(axis=1) > -0.012]
    if not len(q):
        q = np.array([[0, 1, cells + 2, cells + 1]])
    used, idx = np.unique(q[:, [0, 1, 2, 0, 2, 3]].reshape(-1), return_inverse=True)
    return mesh.MeshData(pos[used], None, pos[used][:, :2] * (1, -1) / 0.9, idx).shaded(lambda p: 0.6 + 0.4 * np.clip(p[:, 2] / thick, 0, 1))


def coping(seed: int) -> mesh.MeshData:
    """The stones along the top of a wall, over its face: the line that says where the rock begins."""
    rng = np.random.default_rng(seed)
    xs = course(rng, -HALF, HALF, 0.42, 0.8)
    deep = 0.32
    blocks = [box_corners(((a + b) / 2, HIGH - CAP / 2 + rng.uniform(-0.008, 0.008), OVER - deep / 2 + rng.uniform(-0.008, 0.008)),
                          (b - a - 0.014, CAP, deep)) for a, b in zip(xs[:-1], xs[1:], strict=True)]
    return hewn(blocks, rng, 0.028, rng.uniform(0.80, 1.08, len(blocks)), tile=SPAN)


def corner(seed: int = 0) -> mesh.MeshData:
    """The block on a corner of the wall that sticks out into a room."""
    rng = np.random.default_rng(seed + 3)
    side = 0.36
    at = OVER - side / 2 + 0.008
    return hewn([box_corners((at, HIGH - CAP / 2 + 0.012, at), (side, CAP + 0.024, side))], rng, 0.032, 1.05, tile=SPAN)


def cut(seed: int, cells: int = 6, high: float = 0.09) -> mesh.MeshData:
    """The rock over a wall, where the picture cuts through it. It is dark, and lies a hand lower than the coping."""
    n = procedural.fbm(cells + 1, cells + 1, 3, 3, 0.6, seed)
    x, z = np.meshgrid(np.linspace(-HALF, HALF, cells + 1), np.linspace(-HALF, HALF, cells + 1))
    edge = np.clip((HALF - np.maximum(np.abs(x), np.abs(z))) / 0.25, 0, 1)
    y = HIGH - 0.05 + (n - 0.5) * high * edge
    pos = np.stack([x, y, z], axis=2).reshape(-1, 3).astype(F32)
    a = (np.arange(cells)[:, None] * (cells + 1) + np.arange(cells)[None, :]).reshape(-1)
    idx = np.stack([a, a + cells + 1, a + cells + 2, a, a + cells + 2, a + 1], axis=1).reshape(-1)
    pos = pos[idx]                                                    # every facet flat: it was broken, not dressed
    return mesh.MeshData(pos, None, pos[:, [0, 2]] / SPAN, np.arange(len(pos)))


def spires(seed: int) -> mesh.MeshData:
    """The same over the last floors: the heads of basalt columns, each at its own height."""
    rng = np.random.default_rng(seed)
    r = 0.24
    dx, dz = r * math.sqrt(3), r * 1.5
    c = [((i + 0.5 * (j % 2)) * dx, j * dz) for j in range(-2, 3) for i in range(-2, 3)]
    c = [(x, z) for x, z in c if abs(x) < HALF + 0.02 and abs(z) < HALF + 0.02]
    return prisms(c, r, HIGH - 0.05 + rng.uniform(-0.10, 0.12, len(c)), rng, base=HIGH - 0.6, bevel=0.022, tile=SPAN).transformed(FLAT)


# ---------------------------------------------------------------------------- columns
def _turned(profile, sides: int, rng, shade=(0.86, 1.05), turn: float = 0.0) -> mesh.MeshData:
    """A drum of stone, its picture laid round it in metres."""
    part = mesh.tube(profile, sides, turn=turn)
    r = max(p[1] for p in profile)
    uv = np.stack([part.uvs[:, 0] * math.tau * r / SPAN, -part.positions[:, 1] / SPAN], axis=1) + rng.random(2)
    return mesh.MeshData(part.positions, part.normals, uv, part.indices).shaded(rng.uniform(*shade))


def pillar(seed: int, sides: int = 20, square: bool = False) -> mesh.MeshData:
    """A column that stands alone and fills its tile: a square foot, two drums and a broken head. Nobody walks through it."""
    rng = np.random.default_rng(seed)
    foot = hewn([box_corners((0, 0.10, 0), (TILE - 0.12, 0.28, TILE - 0.12))], rng, 0.045, 0.86, tile=SPAN)
    step = hewn([box_corners((0, 0.30, 0), (1.12, 0.16, 1.12), 0.0)], rng, 0.035, 0.95, tile=SPAN)
    parts = [foot, step]
    r = 0.42
    if square:
        for y0, y1 in ((0.38, 0.80), (0.81, 1.22)):
            parts.append(hewn([box_corners((0, (y0 + y1) / 2, 0), (r * 1.72, y1 - y0, r * 1.72), rng.normal(0, 0.012))], rng, 0.05, rng.uniform(0.86, 1.05), tile=SPAN))
    else:
        parts.append(_turned([(0.37, r * 1.18, r * 1.18), (0.45, r * 1.2, r * 1.2), (0.50, r * 1.06, r * 1.06), (0.515, r, r)], sides, rng))
        for y0, y1 in ((0.515, 0.86), (0.865, 1.20)):
            parts.append(_turned([(y0, r * 0.95, r * 0.95), (y0 + 0.012, r, r), (y1 - 0.012, r * 0.985, r * 0.985), (y1, r * 0.93, r * 0.93)], sides, rng))
    a, k = rng.uniform(0, math.tau), rng.uniform(0.10, 0.2)
    ring = [mesh.ring(r * s, r * s, 0.0, sides if not square else 4, 0.0 if not square else math.pi / 4) for s in (0.97 * (1.2 if square else 1), 0.94 * (1.2 if square else 1), 0.5)]
    head = []
    for j, pts in enumerate(ring):
        row = []
        for x, _y, z in pts:
            up = 1.21 + (0 if j == 0 else 0.05 + k * max(0.0, x * math.cos(a) + z * math.sin(a)) / r + rng.uniform(0, 0.03))
            row.append((x, up, z))
        head.append(row)
    top = mesh.loft(head)
    tri = top.positions[top.indices]
    parts.append(mesh.MeshData(tri, None, tri[:, [0, 2]] / SPAN, np.arange(len(tri))).shaded(0.9))
    return mesh.merge(parts)


def stand(seed: int) -> mesh.MeshData:
    """The last floors' columns: a clump of basalt."""
    rng = np.random.default_rng(seed)
    r = 0.25
    d = r * math.sqrt(3)
    c = [(0.0, 0.0)] + [(math.cos(a) * d, math.sin(a) * d) for a in np.arange(6) / 6 * math.tau]
    tops = [rng.uniform(1.1, 1.3)] + list(rng.uniform(0.35, 1.05, 6))
    return prisms(c, r, tops, rng, base=-0.1, bevel=0.026, tile=SPAN).transformed(FLAT)


# ---------------------------------------------------------------------------- the ways down and up
STEPS = 7


def well(seed: int = 1) -> mesh.MeshData:
    """A stairwell: a kerb round a hole, and steps going down in it towards you until they are gone in the dark."""
    rng = np.random.default_rng(seed)
    parts = []
    w = 0.15                                                          # the kerb
    inner = HALF - 0.017 - w
    a = HALF - 0.017
    kerb = [((0, 0.02, -a + w / 2), (2 * a, 0.14, w)), ((0, 0.02, a - w / 2), (2 * a, 0.14, w)),
            ((-a + w / 2, 0.02, 0), (w, 0.14, 2 * inner - 0.014)), ((a - w / 2, 0.02, 0), (w, 0.14, 2 * inner - 0.014))]
    parts.append(hewn([box_corners(c, s) for c, s in kerb], rng, 0.022, rng.uniform(0.9, 1.08, 4), tile=SPAN))
    run, rise = 2 * inner / STEPS, DEEP / (STEPS + 1.5)
    treads = []
    for i in range(STEPS):
        y = -rise * (i + 0.55)
        treads.append(box_corners((0, y - rise * 0.75, -inner + run * (i + 0.5)), (2 * inner - 0.01, rise * 1.5, run + 0.012)))
    parts.append(hewn(treads, rng, 0.02, 1.0 - 0.085 * np.arange(STEPS), tile=SPAN))
    for turn, k in ((0.0, 1.0), (math.pi / 2, 0.9), (-math.pi / 2, 0.9), (math.pi, 0.5)):        # its four sides, looking in
        side = sheet(-inner, -DEEP, inner, -0.04, 0.0, 1.0).transformed(m3.rotate_y(turn) @ m3.translate(0, 0, -inner))
        parts.append(side.shaded(lambda p, k=k: k * np.clip(1.0 + p[:, 1] / DEEP, 0.0, 1.0) ** 1.2))
    return mesh.merge(parts)


def landing(seed: int = 2) -> mesh.MeshData:
    """Where you came in: one round stone with a ring cut into it, let into the corners of the tile."""
    rng = np.random.default_rng(seed)
    ring = mesh.revolve([(0.0, -0.06), (0.62, -0.06), (0.62, 0.022), (0.60, 0.042), (0.50, 0.042), (0.485, 0.024), (0.43, 0.024),
                         (0.415, 0.042), (0.10, 0.042), (0.085, 0.024), (0.0, 0.024)], 48)
    disc = mesh.MeshData(ring.positions, ring.normals, ring.positions[:, [0, 2]] / SPAN, ring.indices).shaded(1.0)
    e = HALF - 0.017
    a = np.linspace(0, math.pi / 2, 9)
    parts = [disc]
    for q in range(4):                                                # what is left of the square round it
        arc = [(math.cos(t) * 0.645, math.sin(t) * 0.645) for t in a[::-1]]
        p = np.array([(0.012, e), *arc[0:0], *[(max(x, 0.012), max(y, 0.012)) for x, y in arc], (e, 0.012), (e, e)])[::-1]
        faces, edge = mesh.extrude(p, 0.07, 0.012)
        stone = mesh.merge([faces, edge])
        stone = mesh.MeshData(stone.positions, stone.normals, stone.positions[:, :2] / SPAN + rng.random(2), stone.indices)
        parts.append(stone.shaded(rng.uniform(0.75, 1.0)).transformed(m3.rotate_y(math.pi / 2 * q) @ m3.translate(0, -0.065, 0) @ FLAT))
    parts.append(sheet(-HALF, -HALF, HALF, HALF, -0.04, 0.2).transformed(FLAT))
    return mesh.merge(parts)


def climb(seed: int = 3) -> mesh.MeshData:
    """The way out, at the very bottom: steps that go up again, broken off where the daylight comes in."""
    rng = np.random.default_rng(seed)
    n, wide = 5, 1.16
    run = (TILE - 0.12) / n
    blocks = [box_corners((rng.normal(0, 0.01), 0.10 * (i + 1) - 0.07, HALF - 0.06 - run * (i + 0.5)), (wide - 0.03 * i, 0.20 * (i + 1) + 0.0, run + 0.02), rng.normal(0, 0.012)) for i in range(n)]
    return mesh.merge([hewn(blocks, rng, 0.026, rng.uniform(0.86, 1.06, n), tile=SPAN), sheet(-HALF, -HALF, HALF, HALF, -0.01, 0.5).transformed(FLAT)])


def shaft(low: float = 0.50, high: float = 1.5, tall: float = 5.0, layers: int = 7, sides: int = 36) -> mesh.MeshData:
    """Light standing in the air over a way up: cones one in the other, so that it is thick in the middle and thin at the edge.
    It wears the picture ``beam``, which fades it out upwards."""
    cones = [mesh.tube([(y, (low + (high - low) * y / tall) * k, (low + (high - low) * y / tall) * k) for y in np.linspace(0.02, tall, 6)], sides, caps=False) for k in np.sqrt((np.arange(layers) + 0.5) / layers)]
    return mesh.merge([mesh.MeshData(c.positions, c.normals, np.stack([c.uvs[:, 0], c.positions[:, 1] / tall], axis=1), c.indices) for c in cones])


def beam(size: int = 64) -> tuple:
    """How daylight thins out with the way up it is seen at."""
    v = np.linspace(0, 1, size)[:, None].repeat(4, axis=1)
    a = np.clip(v / 0.06, 0, 1) * (1 - v) ** 1.6
    return np.stack([np.full_like(v, 255)] * 3 + [a * 255], axis=2).astype(np.uint8)


# ---------------------------------------------------------------------------- what the lantern's light stops at
def block() -> mesh.MeshData:
    """A plain box one metre each way, its foot on the ground, for ``halls3d`` to stretch into the shape of a wall."""
    return mesh.box(1.0, 1.0, 1.0).transformed(m3.translate(0, 0.5, 0))


def drum(radius: float = 0.40, tall: float = 4.0, sides: int = 14) -> mesh.MeshData:
    return mesh.merge([mesh.tube([(0.0, radius, radius), (tall, radius, radius)], sides), mesh.box(1.02, 0.36, 1.02).transformed(m3.translate(0, 0.18, 0))])


