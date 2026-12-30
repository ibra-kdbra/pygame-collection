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
def zellige(glazes, line, seed: int = 7, stars: int = 5, px: int = PX) -> Skin:
    """Stars and crosses of glazed clay, each cut by hand: no two have quite the same colour, nor lie quite level."""
    x, y = _grid(px)
    u, v = x * stars, y * stars
    fx, fy = (u % 1.0) - 0.5, (v % 1.0) - 0.5
    ax, ay = np.abs(fx), np.abs(fy)
    half = 0.355
    star = np.minimum(np.maximum(ax, ay) - half, (ax + ay) / math.sqrt(2) - half)        # two squares, one on its corner
    inner = np.minimum(np.maximum(ax, ay) - 0.17, (ax + ay) / math.sqrt(2) - 0.17)
    near = np.minimum(np.abs(star), np.where(star < 0, np.abs(inner), 1.0))
    cell = np.floor(u).astype(int) % stars + stars * (np.floor(v).astype(int) % stars)
    corner = np.floor(u + 0.5).astype(int) % stars + stars * (np.floor(v + 0.5).astype(int) % stars)
    rng = np.random.default_rng(seed)
    pick, light = rng.integers(0, len(glazes) - 2, stars * stars), rng.uniform(0.80, 1.22, (3, stars * stars)).astype(F32)
    tones = np.stack([colour(g) for g in glazes])
    body = star < 0
    rgb = np.where(body[..., None], tones[2 + pick[cell]], tones[0])
    rgb = np.where((body & (inner < 0))[..., None], tones[1], rgb)
    k = np.where(body, np.where(inner < 0, light[1][cell], light[0][cell]), light[2][corner])
    pool, grain = _noise(20, 4, seed), _noise(64, 3, seed + 1)
    rgb = rgb * (k * (0.86 + 0.30 * pool))[..., None]
    edge = step(0.010, 0.030, near)
    rgb = mix(colour(line), rgb, edge)
    # every piece leans a little its own way, and so catches the light at another moment
    lean = rng.uniform(-1, 1, (4, stars * stars)).astype(F32)
    tilt = np.where(body, lean[0][cell] * fx + lean[1][cell] * fy, lean[2][corner] * fx + lean[3][corner] * fy) * 0.55
    return _skin(rgb, 0.12 + 0.10 * grain + 0.6 * (1 - edge), edge * 0.6 + tilt + 0.05 * pool, depth=0.006)


def plaster(ground, shade, seed: int = 11, px: int = PX) -> Skin:
    """Carved plaster: a net of stars with leaves in its meshes, deep enough to throw shadows."""
    x, y = _grid(px)
    n = 5
    u, v = (x * n) % 1.0 - 0.5, (y * n) % 1.0 - 0.5
    r, a = np.hypot(u, v), np.arctan2(v, u)
    net = np.abs(np.sin((x + y) * n * math.pi * 2)) * np.abs(np.sin((x - y) * n * math.pi * 2))
    band = step(0.30, 0.12, net)
    petal = np.cos(a * 8) * 0.5 + 0.5
    leaf = step(0.0, 0.22, 0.12 + 0.22 * petal - r) + step(0.05, 0.0, np.abs(r - 0.40 - 0.03 * np.cos(a * 16)))
    fine = np.sin((x * 13) * math.tau) * np.sin((y * 13) * math.tau)
    up = np.clip(np.maximum(band, np.clip(leaf, 0, 1) * 0.85) + 0.10 * fine * (1 - band), 0, 1)
    grain = _noise(32, 4, seed)
    rgb = mix(colour(shade), colour(ground), (0.62 + 0.38 * up)) * (0.94 + 0.10 * grain)[..., None]
    return _skin(rgb, 0.80 + 0.1 * grain, up + 0.06 * grain, depth=0.012)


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


def reliefs(ground, gold, seed: int = 29, px: int = PX) -> Skin:
    """Basalt with bands of signs cut into it: suns, moons, waves and steps, and gold in some of them."""
    x, y = _grid(px)
    rows = 5
    v = y * rows
    row, fy = np.floor(v).astype(int), v % 1.0
    cols = np.array([6, 10, 5, 12, 8])[row % rows]
    u = x * cols
    fx = u % 1.0 - 0.5
    gy = fy - 0.5
    r, a = np.hypot(fx, gy * 1.0), np.arctan2(gy, fx)
    signs = [
        step(0.0, 0.03, 0.17 - r) + step(0.03, 0.0, np.abs(r - 0.30) - 0.02 - 0.05 * (np.cos(a * 12) > 0)),
        step(0.0, 0.03, 0.09 + 0.16 * np.sin((fx + 0.5) * math.tau) * 0.9 - np.abs(gy - 0.1 * np.sin((fx + 0.5) * math.tau))),
        step(0.0, 0.03, 0.30 - r) * step(0.0, 0.03, np.hypot(fx - 0.10, gy) - 0.24) + step(0.0, 0.02, 0.05 - np.hypot(fx - 0.2, gy)),
        step(0.0, 0.03, np.floor((fx + 0.5) * 4) * 0.13 - 0.16 - gy) * step(0.42, 0.40, np.abs(gy)),
        step(0.0, 0.03, 0.05 - np.abs(np.abs(fx) + np.abs(gy) - 0.32)) + step(0.0, 0.03, 0.10 - np.abs(fx) - np.abs(gy)),
    ]
    cut = np.zeros((px, px), F32)
    for i, s in enumerate(signs):
        cut = np.where(row % rows == i, np.clip(s, 0, 1), cut)
    band = step(0.05, 0.03, np.minimum(fy, 1 - fy))
    grain, cloud = _noise(48, 4, seed), _noise(5, 5, seed + 1)
    rng = np.random.default_rng(seed)
    lit = rng.random((rows, 12))[row % rows, np.floor(u).astype(int) % 12] > 0.55
    metal = cut * lit * step(0.30, 0.42, _noise(16, 4, seed + 2))
    rgb = colour(ground)[None, None] * (0.65 + 0.5 * cloud + 0.35 * grain)[..., None] * (1 - 0.35 * np.clip(cut + band, 0, 1))[..., None]
    rgb = mix(rgb, colour(gold), metal)
    return _skin(rgb, np.where(metal > 0.5, 0.32, 0.66 + 0.2 * (grain - 0.5)), 1 - 0.8 * np.clip(cut + band, 0, 1) + 0.12 * grain, metal, depth=0.012)


def ripples(seed: int = 31, px: int = 512, cells: int = 5) -> np.ndarray:
    """How old glass, or water that is nearly still, stands up: a normal map that repeats."""
    tall = np.pad(_noise(cells, 3, seed, px), 1, mode="wrap")
    return textures.normal_map_from_height(tall, px * 0.05)[1:-1, 1:-1]


# ---------------------------------------------------------------------------- which hall is made of what
@functools.lru_cache(maxsize=40)
def skin(name: str) -> Skin:
    return SKINS[name]()


SKINS = {
    # the chapel: pale stone from the mountain it stands on
    "dawn.wall": lambda: ashlar((116, 98, 88), (214, 196, 176), 1, 7),
    "dawn.trim": lambda: ashlar((150, 134, 120), (228, 214, 196), 2, 4, 0.25, 0.62),
    "dawn.floor": lambda: flags((94, 82, 78), (170, 154, 142), 3, 4, 0.34),
    # the bath: glazed tiles below, carved plaster above
    "noon.wall": lambda: plaster((238, 230, 212), (150, 134, 116), 4),
    "noon.low": lambda: zellige(((236, 230, 212), (244, 196, 84), (18, 104, 150), (14, 132, 128), (26, 70, 140), (196, 92, 40)), (206, 196, 176), 5),
    "noon.trim": lambda: marble((232, 226, 214), (160, 156, 154), 6, None, 0.22),
    "noon.floor": lambda: zellige(((224, 226, 216), (70, 170, 170), (22, 118, 150), (30, 150, 146), (18, 84, 134)), (190, 188, 176), 8, 4),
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
    # and the temple that was built for two minutes
    "eclipse.wall": lambda: reliefs((66, 54, 54), (236, 178, 84), 19),
    "eclipse.trim": lambda: ashlar((46, 38, 40), (104, 88, 84), 20, 5, 0.6, 0.7),
    "eclipse.floor": lambda: flags((20, 16, 20), (58, 46, 48), 21, 4, 0.16, inlay=(230, 172, 82)),
}
