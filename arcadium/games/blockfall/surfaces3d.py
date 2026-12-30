"""What the halls of the House of Hours are built of: every picture is painted here, with numbers, and nothing uses OpenGL.

A painter returns a ``Skin``: the colour, what is metal and how smooth it is, and how it stands up, each as H x W x 4 bytes. All of
them repeat after ``span`` metres in both directions, and ``boxed`` lays them over any shape as if it had been cut from one block.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass

import numpy as np

from ...engine import mesh, textures
from ...engine.painting import colour, mix, rgba, step
from ...engine.procedural import fbm

F32 = np.float32
SPAN = 2.0                                           # metres that a picture covers
PX = 1024


@dataclass(frozen=True)
class Skin:
    colour: np.ndarray
    surface: np.ndarray
    normal: np.ndarray
    span: float = SPAN


def boxed(data: mesh.MeshData, span: float = SPAN, turn: bool = False) -> mesh.MeshData:
    """The same shape with a picture laid over it from the front, the sides and above, ``span`` metres of it to a repeat.
    ``turn``: the picture's rows run up it."""
    p, n = np.asarray(data.positions, F32), np.asarray(data.normals, F32)
    a = np.abs(n)
    side = (a[:, 0] > a[:, 1]) & (a[:, 0] > a[:, 2])
    flat = (a[:, 1] >= a[:, 0]) & (a[:, 1] > a[:, 2])
    u = np.where(side, p[:, 2] * np.sign(n[:, 0]) * -1, p[:, 0])
    v = np.where(flat, p[:, 2], -p[:, 1])
    uv = np.stack([v, u] if turn else [u, v], axis=1) / span
    return mesh.MeshData(p, n, uv, data.indices)


def _noise(cells: int, octaves: int, seed: int, px: int = PX) -> np.ndarray:
    """Noise that tiles, 0 to 1."""
    f = fbm(px, px, cells, octaves, 0.52, seed).astype(F32)
    lo, hi = float(f.min()), float(f.max())
    return (f - lo) / max(hi - lo, 1e-6)


def _grid(px: int = PX):
    """Where every pixel is, 0 to 1 across and down."""
    a = (np.arange(px, dtype=F32) + 0.5) / px
    return a[None, :], a[:, None]


def _skin(rgb, rough, up, metal=0.0, depth: float = 0.012, span: float = SPAN) -> Skin:
    """``up`` is the relief from 0 to 1, ``depth`` metres deep."""
    px = rgb.shape[0]
    full = np.broadcast_to
    mr = np.zeros((px, px, 3), F32)
    mr[..., 1], mr[..., 2] = full(np.clip(rough, 0.04, 1), (px, px)), full(metal, (px, px))
    tall = np.pad(np.asarray(full(up, (px, px)), F32), 1, mode="wrap")
    normal = textures.normal_map_from_height(tall, depth * px / span)[1:-1, 1:-1]
    return Skin(rgba(np.clip(rgb, 0, 1)), rgba(mr), normal, span)


# ---------------------------------------------------------------------------- stone
def _courses(rows: int, seed: int, px: int, joint: float, least: float = 0.16, most: float = 0.34):
    """Blocks laid in rows that repeat: for every pixel how far it is from the next joint (as a share of the picture) and which
    block it belongs to."""
    rng = np.random.default_rng(seed)
    x, y = _grid(px)
    cuts = np.cumsum(rng.uniform(0.8, 1.25, rows))
    cuts = np.concatenate([[0.0], cuts / cuts[-1]])
    far, block = np.empty((px, px), F32), np.empty((px, px), np.int32)
    count = 0
    for r in range(rows):
        j0, j1 = int(round(cuts[r] * px)), int(round(cuts[r + 1] * px))
        wide = []
        while sum(wide) < 1.0 - least * 0.6:
            wide.append(rng.uniform(least, most))
        ends = np.cumsum(wide) / sum(wide)
        at = (x[0] + rng.random()) % 1.0
        i = np.searchsorted(ends, at, side="right") % len(ends)
        start = np.concatenate([[0.0], ends[:-1]])[i]
        dx = np.minimum(at - start, ends[i] - at)
        dy = np.minimum(y[j0:j1] - cuts[r], cuts[r + 1] - y[j0:j1])
        far[j0:j1] = np.minimum(dx[None], dy) - joint
        block[j0:j1] = (count + i)[None]
        count += len(ends)
    return far, block, count


def ashlar(dark, light, seed: int = 1, rows: int = 7, wear: float = 0.5, smooth: float = 0.72, px: int = PX) -> Skin:
    """Dressed stone in courses, worn at its edges, with the weather of a few hundred years on it."""
    far, block, count = _courses(rows, seed, px, 0.0022)
    rng = np.random.default_rng(seed + 9)
    tone = rng.uniform(0, 1, count).astype(F32)[block]
    warm = rng.uniform(-1, 1, count).astype(F32)[block]
    cloud, grain, pits = _noise(4, 5, seed), _noise(48, 4, seed + 1), _noise(24, 5, seed + 2)
    edge = step(0.0, 0.010 + 0.006 * wear, far + (grain - 0.5) * 0.007 * wear)
    k = np.clip(0.30 + 0.34 * tone + 0.42 * (cloud - 0.5) + 0.30 * (grain - 0.5), 0, 1)
    rgb = mix(colour(dark), colour(light), k)
    rgb = rgb * (1 + warm[..., None] * np.float32((0.035, 0.0, -0.04)))
    rgb = rgb * (0.52 + 0.48 * edge)[..., None]
    hole = step(0.70, 0.86, pits)
    rgb = rgb * (1 - 0.26 * hole)[..., None]
    up = edge * (0.80 + 0.14 * tone) + 0.10 * grain + 0.10 * cloud - 0.22 * hole
    return _skin(rgb, smooth + 0.16 * (1 - edge) + 0.10 * (grain - 0.5), up, depth=0.010)


def flags(dark, light, seed: int = 3, tiles: int = 4, smooth: float = 0.30, px: int = PX, inlay=None) -> Skin:
    """A floor of big square slabs that feet have polished; ``inlay``: a metal let into the joints."""
    x, y = _grid(px)
    fx, fy = x * tiles % 1.0, y * tiles % 1.0
    far = np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy)) / tiles
    which = (np.floor(x * tiles) + tiles * np.floor(y * tiles)).astype(int)
    rng = np.random.default_rng(seed)
    tone = rng.uniform(0, 1, tiles * tiles).astype(F32)[which]
    cloud, vein = _noise(5, 6, seed), np.abs(_noise(6, 5, seed + 4) - 0.5) * 2
    edge = step(0.0018, 0.0052, far)
    k = np.clip(0.25 + 0.40 * tone + 0.5 * (cloud - 0.5) + 0.12 * (1 - step(0.0, 0.10, vein)), 0, 1)
    rgb = mix(colour(dark), colour(light), k)
    metal = np.zeros((px, px), F32)
    if inlay is not None:
        metal = 1 - edge
        rgb = mix(rgb, colour(inlay), metal)
    else:
        rgb = rgb * (0.45 + 0.55 * edge)[..., None]
    return _skin(rgb, np.where(metal > 0.5, 0.28, smooth + 0.20 * (cloud - 0.5) + 0.3 * (1 - edge)), edge * 0.8 + 0.12 * cloud, metal, depth=0.004)


def marble(ground, veins, seed: int = 5, gold=None, smooth: float = 0.12, px: int = PX) -> Skin:
    """Polished marble; ``gold``: the finest veins are metal."""
    x, y = _grid(px)
    warp = _noise(3, 3, seed) * 1.7 + _noise(9, 2, seed + 1) * 0.22
    a = np.abs(np.sin((x * 2 + y + warp) * math.tau))                     # (whole waves, so that it repeats)
    b = np.abs(np.sin((x - 2 * y + warp * 1.4 + 0.3) * math.tau))
    wide, fine = step(0.22, 0.0, a), step(0.045, 0.0, b)
    cloud = _noise(4, 5, seed + 2)
    rgb = colour(ground)[None, None] * (0.84 + 0.30 * cloud)[..., None]
    rgb = mix(rgb, colour(veins), (wide * 0.34 * cloud + 0.10 * cloud ** 3))
    metal = np.zeros((px, px), F32)
    if gold is not None:
        metal = fine * step(0.42, 0.62, _noise(5, 3, seed + 3))
        rgb = mix(rgb, colour(gold), metal)
    else:
        rgb = mix(rgb, colour(veins), (fine * 0.6))
    return _skin(rgb, smooth + 0.05 * cloud + 0.14 * metal, 0.5 + 0.0 * cloud + 0.4 * metal, metal, depth=0.0012)


# ---------------------------------------------------------------------------- tiles, brick and plaster
def _glazed(tones, which, far, bed, lean, line, seed: int, joint, px: int) -> Skin:
    """Glazed clay: ``which`` tile a point belongs to, how ``far`` it is inside of it, and how much each leans its own way."""
    rng = np.random.default_rng(seed)
    n = int(which.max()) + 1
    light = rng.uniform(0.80, 1.20, n).astype(F32)[which]
    pool, grain = _noise(20, 4, seed), _noise(64, 3, seed + 1)
    rgb = np.stack([colour(t) for t in tones])[bed] * (light * (0.84 + 0.32 * pool))[..., None]
    edge = step(joint, joint * 3.2, far)
    lx, ly = rng.uniform(-1, 1, (2, n)).astype(F32)[:, which]
    return _skin(mix(colour(line), rgb, edge), 0.12 + 0.10 * grain + 0.6 * (1 - edge), edge * 0.6 + (lx * lean[0] + ly * lean[1]) * 0.5 + 0.05 * pool, depth=0.006)


def scales(glazes, line, seed: int = 7, across: int = 10, px: int = PX) -> Skin:
    """Tiles like a fish's scales, each row over the one below it."""
    x, y = _grid(px)
    rows = across * 2                                                      # (a row shows half of what it is wide)
    row = np.floor(y * rows).astype(int)
    dy = (y * rows - row) / 2                                              # in tiles' widths, from here on

    def tile(row):
        shift = (row % 2) * 0.5
        col = np.floor(x * across + shift)
        return x * across + shift - col - 0.5, col.astype(int) % across + across * (row % rows)

    dx, here = tile(row)
    under, below = tile(row + 1)                                           # what the round ends of a row leave free is the next one
    inside = 0.5 - np.hypot(dx, dy)
    mine = inside > 0
    far = np.where(mine, inside, np.minimum(-inside, 0.5 - np.abs(under))) / across
    which = np.where(mine, here, below)
    pick = np.random.default_rng(seed + 5).choice(len(glazes), across * rows, p=np.array([w for _g, w in glazes]) / sum(w for _g, w in glazes))
    lean = np.where(mine, dx, under), np.where(mine, dy, dy - 0.5)
    return _glazed([g for g, _w in glazes], which, far, pick[which], lean, line, seed, 0.0014, px)


def hexagons(glazes, line, seed: int = 8, across: int = 12, px: int = PX) -> Skin:
    """Six-sided tiles."""
    x, y = _grid(px)
    rows = 2 * round(across / math.sqrt(3))                               # (an even number of rows, so that it repeats: they are a little off six equal sides)
    u, v = x * across, y * rows
    found = np.full((px, px), 1e9, F32)
    which, dx_, dy_ = np.zeros((px, px), np.int64), np.zeros((px, px), F32), np.zeros((px, px), F32)
    second = np.full((px, px), 1e9, F32)
    base = np.floor(v)
    for j in (-1, 0, 1, 2):
        row = base + j
        shift = (row % 2) * 0.5
        near = np.round(u - shift)
        for i in (-1, 0, 1):
            col = near + i
            dx, dy = u - col - shift, (v - row) * math.sqrt(3) / 2
            d = dx * dx + dy * dy
            closer = d < found
            second = np.where(closer, found, np.minimum(second, d))
            for keep, value in ((which, (col.astype(int) % across) + across * (row.astype(int) % rows)), (dx_, dx), (dy_, dy)):
                keep[...] = np.where(closer, value, keep)
            found = np.where(closer, d, found)
    far = (second - found) / 2 / across
    pick = np.random.default_rng(seed + 5).choice(len(glazes), across * rows, p=np.array([w for _g, w in glazes]) / sum(w for _g, w in glazes))
    return _glazed([g for g, _w in glazes], which, far.astype(F32), pick[which], (dx_, dy_), line, seed, 0.0012, px)


def plaster(ground, shade, seed: int = 11, px: int = PX) -> Skin:
    """Lime plaster, laid on by hand: broad strokes of the trowel, and hardly two spots of quite the same colour."""
    x, y = _grid(px)
    cloud, sway, grain = _noise(3, 4, seed), _noise(5, 3, seed + 1), _noise(64, 3, seed + 2)
    stroke = 0.5 + 0.5 * np.sin((x * 3 + y * 2 + sway * 2.4) * math.tau) * np.sin((x * 2 - y * 5 + cloud * 2.0) * math.tau)
    ridge = step(0.05, 0.0, np.abs(stroke - 0.62)) * step(0.35, 0.65, sway)
    k = np.clip(0.42 + 0.50 * cloud + 0.22 * (stroke - 0.5) + 0.16 * (grain - 0.5), 0, 1)
    return _skin(mix(colour(shade), colour(ground), k), 0.70 + 0.20 * grain - 0.10 * stroke, 0.5 * stroke + 0.30 * ridge + 0.14 * grain, depth=0.005)


def bricks(dark, light, mortar, seed: int = 13, rows: int = 24, cols: int = 8, glazed: float = 0.0, px: int = PX) -> Skin:
    """Brick, bare or glazed."""
    x, y = _grid(px)
    row = np.floor(y * rows).astype(int)
    u = x * cols + (row % 2) * 0.5
    col = np.floor(u).astype(int) % cols
    fu, fv = u % 1.0, y * rows % 1.0
    far = np.minimum(np.minimum(fu, 1 - fu) / cols, np.minimum(fv, 1 - fv) / rows)
    rng = np.random.default_rng(seed)
    tone = rng.uniform(0, 1, (rows, cols)).astype(F32)[row, col]
    lean = rng.uniform(-1, 1, (2, rows, cols)).astype(F32)[:, row, col]
    grain, soot = _noise(48, 4, seed), _noise(3, 4, seed + 1)
    edge = step(0.0018, 0.0046, far + (grain - 0.5) * 0.0015 * (1 - glazed))
    rgb = mix(colour(dark), colour(light), np.clip(0.55 * tone + 0.45 * grain, 0, 1))
    rgb = mix(colour(mortar), rgb, edge) * (0.66 + 0.5 * soot)[..., None]
    rough = (0.86 - 0.70 * glazed) + 0.1 * grain + 0.6 * glazed * (1 - edge)
    return _skin(rgb, rough, edge * 0.8 + (lean[0] * (fu - 0.5) + lean[1] * (fv - 0.5)) * 0.2 * (0.3 + glazed) + 0.10 * grain * (1 - glazed), depth=0.008)


def iron(ground, worn, seed: int = 17, px: int = PX) -> Skin:
    """Cast iron under many coats of paint, worn through to the metal here and there."""
    lumps, chips = _noise(20, 4, seed), _noise(12, 6, seed + 1)
    bare = step(0.72, 0.78, chips)
    rgb = mix(colour(ground) * (0.82 + 0.3 * lumps)[..., None], colour(worn), bare)
    return _skin(rgb, 0.42 + 0.16 * lumps - 0.05 * bare, 0.5 + 0.35 * lumps - 0.3 * bare, bare * 0.8, depth=0.003)


# ---------------------------------------------------------------------------- ice, night and basalt
def ice(deep, pale, seed: int = 19, px: int = PX) -> Skin:
    """Old ice: blue in its depth, white where it has cracked, and polished by the wind in shallow hollows."""
    hollow, cloud = _noise(7, 3, seed), _noise(4, 5, seed + 1)
    crack = np.abs(_noise(5, 6, seed + 2) - 0.5)
    fine = np.abs(_noise(11, 5, seed + 3) - 0.5)
    line = np.maximum(step(0.022, 0.0, crack), 0.55 * step(0.014, 0.0, fine))
    k = np.clip(0.18 + 0.5 * cloud + 0.7 * line, 0, 1)
    rgb = mix(colour(deep), colour(pale), k)
    return _skin(rgb, 0.10 + 0.14 * cloud + 0.40 * line, hollow * 0.9 + 0.2 * line, depth=0.030)


def night(ground, gold, seed: int = 23, px: int = PX) -> Skin:
    """Black stone with a map of the sky let into it: circles, and stars with lines between them."""
    x, y = _grid(px)
    base = marble(ground, (92, 96, 140), seed, None, 0.10, px)
    rng = np.random.default_rng(seed)
    r = np.hypot(x - 0.5, y - 0.5)
    lines = np.zeros((px, px), F32)
    for far in (0.16, 0.28, 0.40, 0.485):
        lines = np.maximum(lines, step(0.0026, 0.0012, np.abs(r - far)))
    a = np.arctan2(y - 0.5, x - 0.5)
    ticks = step(0.5, 0.42, np.abs((a / math.tau * 72) % 1.0 - 0.5) * 2 + 0.35) * step(0.012, 0.010, np.abs(r - 0.442))
    lines = np.maximum(lines, ticks)
    last = None
    for i in range(26):
        turn, far = rng.uniform(0, math.tau), math.sqrt(rng.uniform(0.01, 0.20))
        px_, py_ = 0.5 + far * math.cos(turn), 0.5 + far * math.sin(turn)
        d = np.hypot(x - px_, y - py_)
        spark = np.minimum(np.abs(x - px_) * np.abs(y - py_) * 9000 + d * 60, 9)
        lines = np.maximum(lines, step(1.0, 0.7, spark))
        if last is not None and i % 5:
            (ax, ay), (bx, by) = last, (px_, py_)
            k = np.clip(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / max((bx - ax) ** 2 + (by - ay) ** 2, 1e-6), 0, 1)
            lines = np.maximum(lines, 0.8 * step(0.0016, 0.0008, np.hypot(x - ax - k * (bx - ax), y - ay - k * (by - ay))))
        last = (px_, py_)
    rgb = mix(base.colour[..., :3].astype(F32) / 255, colour(gold), lines)
    return _skin(rgb, 0.10 + 0.16 * lines, 0.5 - 0.4 * lines, lines, depth=0.0015)


def layers(tones, seed: int = 29, courses: int = 9, px: int = PX) -> Skin:
    """Rammed earth: one tread of coloured sand upon the other, as wide as a hand, and none of them quite level."""
    x, y = _grid(px)
    slow, fine, grain, pits = _noise(3, 3, seed), _noise(14, 4, seed + 1), _noise(80, 3, seed + 2), _noise(30, 4, seed + 3)
    v = (y + 0.030 * (slow - 0.5) + 0.010 * (fine - 0.5)) * courses
    row, f = np.floor(v).astype(int) % courses, v % 1.0
    rng = np.random.default_rng(seed)
    pick, dark = rng.permutation(np.arange(courses) % len(tones)), rng.uniform(0.84, 1.14, courses).astype(F32)
    rgb = np.stack([colour(t) for t in tones])[pick[row]] * dark[row][..., None]
    rgb = rgb * (0.80 + 0.20 * f + 0.34 * (grain - 0.5) + 0.20 * (fine - 0.5))[..., None]
    seam = step(0.09, 0.0, np.minimum(f, 1 - f)) * (0.4 + 0.6 * fine)
    hole = step(0.68, 0.84, pits)
    rgb = rgb * (1 - 0.34 * seam - 0.22 * hole)[..., None]
    return _skin(rgb, 0.80 + 0.14 * grain, 0.7 + 0.24 * f - 0.5 * seam - 0.35 * hole + 0.22 * grain, depth=0.010)


def _grain(seed: int, px: int = PX) -> np.ndarray:
    """Wood that runs up the picture, and goes on where it ends: 0 to 1."""
    x, _y = _grid(px)
    slow = fbm(px, px, 2, 3, 0.5, seed).astype(F32)[:, (np.arange(px) * 3) % px]     # (three times as long as it is wide)
    rings = 0.5 + 0.5 * np.sin((x * 12 + (slow - 0.5) * 5.0) * math.tau)
    pores = np.repeat(np.random.default_rng(seed).random((px // 32, px), F32), 32, axis=0)       # thin, long and dark
    pores = (pores + np.roll(pores, 16, 0) + np.roll(pores, 1, 1)) / 3
    return np.clip(0.55 * rings + 0.45 * pores, 0, 1)


def panels(dark, light, seed: int = 41, px: int = PX) -> Skin:
    """Panelled walnut, 1.62 m high from the floor and four panels to the picture's 2 m."""
    x, y = _grid(px)
    high = (1 - y) * SPAN                                                 # (metres over the floor)
    u = (x * 4) % 1.0 * SPAN / 4
    side = np.minimum(u, SPAN / 4 - u) - 0.050
    foot, head = high - 0.24, 1.44 - high
    far = np.minimum(side, np.minimum(foot, head))                        # how far inside a panel
    wood = _grain(seed, px)
    turned = np.roll(_grain(seed + 1, px).T, 37, 1)                    # the rails lie, the posts and the panels stand
    lies = (far < 0) & (side > 0)
    k = np.where(lies, turned, wood)
    tone = np.random.default_rng(seed).uniform(0.86, 1.14, 4).astype(F32)[np.floor(x * 4).astype(int) % 4]
    rgb = mix(colour(dark), colour(light), np.clip(0.18 + 0.72 * k, 0, 1)) * np.where(far > 0, tone, 1.0)[..., None]
    bead = step(0.0, 0.012, far) - step(0.012, 0.030, far)
    field = step(0.034, 0.064, far)
    skirt = step(0.150, 0.142, high)
    line = np.maximum(step(0.006, 0.0, np.abs(far)), step(0.006, 0.0, np.abs(high - 0.146)))
    rgb = rgb * (1 - 0.62 * line)[..., None]
    up = np.where(far > 0, 0.10 + 0.42 * bead + 0.62 * field, 0.72) + 0.24 * skirt - 0.4 * line + 0.02 * k
    return _skin(rgb, 0.34 + 0.16 * (1 - k), up, depth=0.014)


def boards(dark, light, seed: int = 43, px: int = PX) -> Skin:
    """Plain polished wood, for frames and shelves."""
    k, cloud = _grain(seed, px), _noise(4, 3, seed + 5)
    return _skin(mix(colour(dark), colour(light), np.clip(0.12 + 0.70 * k + 0.24 * (cloud - 0.5), 0, 1)), 0.32 + 0.14 * (1 - k), 0.5 + 0.10 * k, depth=0.002)


def parquet(dark, light, seed: int = 45, px: int = PX) -> Skin:
    """Oak blocks laid in herringbone and polished: 50 by 12.5 cm."""
    x, y = _grid(px)
    n = 16                                                                # blocks' widths to the picture; each is four of them long
    i, j = np.floor(x * n).astype(int), np.floor(y * n).astype(int)
    fx, fy = x * n % 1.0, y * n % 1.0
    k = (i - j) % 8                                                       # which of the eight steps of the pattern this is
    lies = k < 4
    along = np.where(lies, k + fx, (7 - k) + fy)
    across = np.where(lies, fy, fx)
    a, b = np.where(lies, i - k, i) % n, np.where(lies, j, j - (7 - k)) % n
    far = np.minimum(np.minimum(across, 1 - across), np.minimum(along, 4 - along))
    rng = np.random.default_rng(seed)
    tone, shift = rng.uniform(0, 1, (n, n)).astype(F32)[b, a], rng.integers(0, px, (n, n))[b, a]
    up_, down = _grain(seed, px), _noise(40, 3, seed + 3)
    row, col = np.mgrid[0:px, 0:px]
    wood = np.where(lies, up_[(col + shift) % px, (row + shift) % px], up_[(row + shift) % px, (col + shift) % px])
    rgb = mix(colour(dark), colour(light), np.clip(0.10 + 0.46 * tone + 0.42 * wood + 0.10 * (down - 0.5), 0, 1))
    edge = step(0.010, 0.050, far)
    lean = rng.uniform(-1, 1, (2, n, n)).astype(F32)[:, b, a]
    return _skin(rgb * (0.42 + 0.58 * edge)[..., None], 0.20 + 0.10 * (1 - wood) + 0.3 * (1 - edge), edge * 0.8 + 0.10 * (lean[0] * (across - 0.5) + lean[1] * (along / 4 - 0.5)) + 0.03 * wood, depth=0.003)


# ---------------------------------------------------------------------------- books and a globe
BOOKS = (16, 4)                                      # how many backs of books there are in the picture, across and down


def spines(seed: int = 47, px: int = PX) -> Skin:
    """The backs of 64 books: leather and cloth, raised bands, and titles in gold that nobody can read from here."""
    cols, rows = BOOKS
    rng = np.random.default_rng(seed)
    x, y = _grid(px)
    c, r = np.floor(x * cols).astype(int), np.floor(y * rows).astype(int)
    u, v = x * cols % 1.0, y * rows % 1.0
    which = c + r * cols
    n = cols * rows
    dyes = np.stack([colour(t) for t in ((112, 38, 32), (38, 66, 58), (34, 48, 84), (126, 84, 44), (72, 44, 32), (172, 142, 96), (58, 30, 46), (44, 44, 50))])
    dye = dyes[rng.integers(0, len(dyes), n)][which] * rng.uniform(0.78, 1.25, n).astype(F32)[which][..., None]
    hide = _noise(40, 4, seed + 1)
    bands = np.zeros((px, px), F32)
    gold = np.zeros((px, px), F32)
    count, wide = rng.integers(0, 6, n), rng.uniform(0.012, 0.022, n)
    for b in range(n):
        x0, y0 = b % cols * px // cols, b // cols * px // rows
        at = slice(y0, y0 + px // rows), slice(x0, x0 + px // cols)
        vv, uu = v[at[0], :], u[:, at[1]]
        for k in range(count[b]):
            d = np.abs(vv - (k + 1) / (count[b] + 1))
            bands[at] = np.maximum(bands[at], step(wide[b], wide[b] * 0.4, d))
            gold[at] = np.maximum(gold[at], step(0.004, 0.002, np.abs(d - wide[b] * 1.5)))
        if rng.random() < 0.72:                      # a title: a few words on a label
            t0 = rng.uniform(0.18, 0.34)
            for k in range(int(rng.integers(2, 5))):
                half = rng.uniform(0.14, 0.32)
                letters = (np.sin(uu * 70 + k * 9.0 + b) > -0.3) * (np.abs(uu - 0.5) < half)
                gold[at] = np.maximum(gold[at], (np.abs(vv - t0 - k * 0.030) < 0.008) * letters)
    gold = gold * step(0.10, 0.18, np.minimum(u, 1 - u)) * step(0.30, 0.42, _noise(30, 3, seed + 2))
    round_ = np.sqrt(np.clip(1 - (u * 2 - 1) ** 2 * 0.9, 0, 1))
    rgb = dye * ((0.42 + 0.58 * round_) * (0.80 + 0.36 * hide) * (1 + 0.25 * bands))[..., None]
    rgb = rgb * (1 - 0.5 * step(0.03, 0.0, np.minimum(v, 1 - v)))[..., None]
    rgb = mix(rgb, colour((236, 190, 110)), gold)
    return _skin(rgb, np.where(gold > 0.5, 0.30, 0.46 + 0.26 * hide), 0.75 * round_ + 0.20 * bands + 0.06 * hide, gold, depth=0.012, span=SPAN)


def globe(seed: int = 51, px: int = 512) -> np.ndarray:
    """A map for a globe, as an old workshop would have printed it, of a world that nobody has been to."""
    x, y = _grid(px)
    land = _noise(3, 6, seed, px) + 0.10 * np.sin(y * math.pi) - 0.05
    dry = step(0.54, 0.56, land)
    shore = step(0.030, 0.0, np.abs(land - 0.55))
    age = _noise(6, 5, seed + 1, px)
    rgb = mix(np.broadcast_to(colour((74, 122, 128)), (px, px, 3)), mix(colour((206, 176, 116)), colour((150, 120, 70)), step(0.58, 0.78, land)), dry)
    rgb = rgb * (1 - 0.35 * shore * (1 - dry))[..., None]
    lines = np.minimum(np.abs((x * 24 + 0.5) % 1.0 - 0.5) / 24 * np.sin(np.clip(y, 0.02, 0.98) * math.pi), np.abs((y * 12 + 0.5) % 1.0 - 0.5) / 12)
    rgb = rgb * (1 - 0.35 * step(0.0022, 0.0010, lines))[..., None]
    return rgba(np.clip(rgb * (0.82 + 0.30 * age)[..., None], 0, 1))


def ripples(seed: int = 31, px: int = 512, cells: int = 5) -> np.ndarray:
    """How old glass, or water that is nearly still, stands up: a normal map that repeats."""
    tall = np.pad(_noise(cells, 3, seed, px), 1, mode="wrap")
    return textures.normal_map_from_height(tall, px * 0.05)[1:-1, 1:-1]


# ---------------------------------------------------------------------------- which hall is made of what
@functools.lru_cache(maxsize=40)
def skin(name: str) -> Skin:
    return SKINS[name]()


SKINS = {
    # the library: walnut below, warm plaster above, and oak to walk on
    "dawn.wall": lambda: plaster((226, 200, 164), (180, 146, 112), 1),
    "dawn.low": lambda: panels((52, 27, 16), (134, 78, 44), 2),
    "dawn.trim": lambda: boards((60, 32, 18), (146, 88, 50), 3),
    "dawn.floor": lambda: parquet((82, 46, 24), (186, 124, 70), 4),
    # the bath: glazed tiles below, white plaster above
    "noon.wall": lambda: plaster((242, 238, 226), (206, 200, 186), 4),
    "noon.low": lambda: scales((((18, 104, 150), 5), ((14, 132, 128), 5), ((26, 70, 140), 4), ((112, 190, 196), 3), ((232, 228, 212), 2), ((236, 170, 66), 1)), (206, 196, 176), 5),
    "noon.trim": lambda: marble((232, 226, 214), (160, 156, 154), 6, None, 0.22),
    "noon.floor": lambda: hexagons((((224, 226, 216), 7), ((150, 204, 204), 4), ((48, 150, 160), 2), ((22, 106, 142), 1)), (178, 178, 168), 8),
    # the station: brick, glazed tiles and painted iron
    "dusk.wall": lambda: bricks((96, 44, 32), (170, 88, 58), (70, 62, 58), 9),
    "dusk.low": lambda: bricks((10, 62, 52), (24, 116, 92), (34, 40, 38), 10, 20, 10, 1.0),
    "dusk.trim": lambda: iron((26, 52, 50), (150, 146, 140), 11),
    "dusk.floor": lambda: flags((44, 36, 36), (120, 100, 88), 12, 8, 0.20),
    # the ice hall
    "aurora.wall": lambda: ice((34, 92, 140), (196, 228, 244), 13),
    "aurora.trim": lambda: ice((70, 140, 186), (226, 242, 250), 14),
    "aurora.floor": lambda: ice((20, 62, 104), (150, 204, 232), 15),
    # the observatory: black stone and brass
    "stars.wall": lambda: marble((15, 15, 26), (84, 88, 130), 16, (236, 192, 110), 0.42),
    "stars.trim": lambda: marble((30, 28, 46), (120, 116, 160), 17, (236, 192, 110), 0.34),
    "stars.floor": lambda: night((14, 14, 26), (240, 200, 120), 18),
    # and the lookout in the desert: earth, dark stone and brass
    "eclipse.wall": lambda: layers(((126, 76, 56), (92, 58, 50), (150, 98, 68), (74, 50, 50), (112, 66, 48)), 19),
    "eclipse.trim": lambda: ashlar((46, 38, 40), (104, 88, 84), 20, 5, 0.3, 0.6),
    "eclipse.floor": lambda: flags((20, 16, 20), (58, 46, 48), 21, 4, 0.16, inlay=(230, 172, 82)),
}
