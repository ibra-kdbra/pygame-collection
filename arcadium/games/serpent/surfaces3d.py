"""What the Glasshouse and everybody in it are made of: every picture is painted here, with numbers, and nothing uses OpenGL.

A painter returns a ``Skin``: the colour, what is metal and how smooth it is, how it stands up, and what shines by itself, each as
H x W x 4 bytes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ...engine import textures
from ...engine.painting import colour, mix, rgba, step
from ...engine.procedural import fbm

F32 = np.float32


@dataclass(frozen=True)
class Skin:
    colour: np.ndarray
    surface: np.ndarray
    normal: np.ndarray
    glow: np.ndarray | None = None


def noise(cells: int, octaves: int, seed: int, px: int, gain: float = 0.52) -> np.ndarray:
    """Noise that tiles, 0 to 1."""
    f = fbm(px, px, cells, octaves, gain, seed).astype(F32)
    lo, hi = float(f.min()), float(f.max())
    return (f - lo) / max(hi - lo, 1e-6)


def grid(w: int, h: int | None = None):
    """Where every pixel is, 0 to 1 across and down."""
    h = h or w
    return ((np.arange(w, dtype=F32) + 0.5) / w)[None, :], ((np.arange(h, dtype=F32) + 0.5) / h)[:, None]


def skin(rgb, rough, up, slope: float, metal=0.0, glow=None, alpha=None, wrap: bool = True) -> Skin:
    """``up`` is the relief from 0 to 1, and ``slope`` how many pixels deep that is."""
    h, w = rgb.shape[:2]
    mr = np.zeros((h, w, 3), F32)
    mr[..., 1], mr[..., 2] = np.clip(rough, 0.04, 1), metal
    tall = np.pad(np.asarray(np.broadcast_to(up, (h, w)), F32), 1, mode="wrap" if wrap else "edge")
    normal = textures.normal_map_from_height(tall, slope)[1:-1, 1:-1]
    return Skin(rgba(np.clip(rgb, 0, 1), alpha), rgba(mr), normal, None if glow is None else rgba(np.clip(glow, 0, 1)))


# ---------------------------------------------------------------------------- the serpent
AROUND, ALONG = 16, 16                               # scales round it, and to a repeat of its pattern


def scales(coat, px: int = 768, seed: int = 4) -> Skin:
    """A skin of scales that lie over each other like tiles, every one of a single colour. Across: once round it, from the middle of its
    belly over its back. Down: towards its tail."""
    x, y = grid(px)
    x, y = np.broadcast_to(x, (px, px)), np.broadcast_to(y, (px, px))
    gx, gy = x * AROUND, y * ALONG
    row = np.floor(gy)
    best = np.full((px, px), -1.0, F32)
    si, sj = np.zeros((px, px), np.int32), np.zeros((px, px), np.int32)
    rise, across = np.zeros((px, px), F32), np.zeros((px, px), F32)
    for back in (2, 1, 0, -1):                       # those nearer to the head lie on top: the last one that covers a point is seen
        j = row - back
        shift = 0.5 * (np.mod(j, 2))
        i = np.floor(gx - shift + 0.5)
        dx, dy = gx - shift - i, gy - j + 0.35       # from the middle of its root
        shape = 1.0 - (np.abs(dx) / 0.62) ** 2.4 - np.clip((dy - 0.55) / 1.05, 0, 9) ** 2
        cover = (shape > 0) & (dy > -0.2)
        k = back <= 1                                # (the row of its own is the first that can lie on top)
        take = cover & ((best < 0) | k)
        # nearer to the head is over: rows are gone through from the head's side, so whoever is there already stays
        take &= best < 0
        best = np.where(take, shape, best)
        si, sj = np.where(take, i, si).astype(np.int32), np.where(take, j, sj).astype(np.int32)
        rise, across = np.where(take, dy / 1.6, rise), np.where(take, dx, across)
    rng = np.random.default_rng(seed)
    tone = rng.uniform(-1, 1, (ALONG, AROUND)).astype(F32)[sj % ALONG, si % AROUND]
    # where the middle of each scale is: round it (0 at the belly, 1 on the back) and along it
    turn = np.mod((si + 0.5 * np.mod(sj, 2)) / AROUND, 1.0)
    high = 1.0 - np.abs(turn - 0.5) * 2
    off = np.abs(turn - 0.5) * AROUND                # scales from the middle of its back
    along = np.mod((sj + 0.5) / ALONG, 1.0)
    far = np.abs(along - 0.5) * ALONG
    diamond = off * 1.5 + far * 1.0                  # 0 in the middle of a diamond
    rgb = np.broadcast_to(colour(coat.base), (px, px, 3)).copy()
    frame = (diamond >= 5.4) & (diamond < 7.1) & (off < 4.6)
    inside = diamond < 5.4
    heart = diamond < 1.8
    side = (np.abs(off - 5.0) < 0.8) & (far > 6.2)
    rgb = np.where(inside[..., None], colour(coat.back), rgb)
    rgb = np.where(heart[..., None], mix(colour(coat.back), colour(coat.base), 0.75), rgb)
    rgb = np.where((frame | side)[..., None], colour(coat.edge), rgb)
    under = step(0.30, 0.16, high)
    rgb = mix(rgb, colour(coat.belly), under)
    edge = np.clip(best, 0, 1)
    rgb = rgb * (1 + 0.13 * tone[..., None]) * (0.34 + 0.66 * step(0.0, 0.22, edge))[..., None] * (0.80 + 0.30 * np.clip(rise, 0, 1))[..., None]
    keel = np.exp(-(across / 0.10) ** 2) * 0.12
    up = 0.25 + 0.75 * np.clip(rise, 0, 1) - 0.30 * np.abs(across) ** 1.6 + keel - 0.5 * (1 - step(0.0, 0.16, edge))
    glow = np.where((frame | side)[..., None], colour(coat.glow), 0.0) * step(0.05, 0.3, edge)[..., None] if coat.power else None
    return skin(rgb, 0.30 + 0.12 * tone * 0.5 + 0.4 * (1 - step(0.0, 0.25, edge)), up, 7.0, 0.0, glow)


def head_skin(coat, px: int = 512, seed: int = 8) -> Skin:
    """Its head: plates instead of scales, a dark band through each eye, and lips. Across: once round it from under its chin. Down: from
    the neck to the tip of its nose."""
    rng = np.random.default_rng(seed)
    x, y = grid(px)
    x, y = np.broadcast_to(x, (px, px)), np.broadcast_to(y, (px, px))
    # plates: the cells round points that get fewer towards the nose
    pts = [((i + 0.5 * (j % 2)) / n, (j + 0.5) / 9) for j, n in enumerate((16, 14, 14, 12, 10, 10, 8, 8, 6)) for i in range(n)]
    pts = np.float32(pts) + rng.uniform(-0.012, 0.012, (len(pts), 2)).astype(F32)
    pts[:, 0] = 0.5 + (np.abs(pts[:, 0] - 0.5)) * np.sign(pts[:, 0] - 0.5)
    d1, d2, who = np.full((px, px), 9.0, F32), np.full((px, px), 9.0, F32), np.zeros((px, px), np.int32)
    for k, (a, b) in enumerate(pts):
        dx = np.abs(x - a)
        d = np.hypot(np.minimum(dx, 1 - dx) * 1.5, (y - b) * 1.0)
        nearer = d < d1
        d2 = np.where(nearer, d1, np.minimum(d2, d))
        who = np.where(nearer, k, who)
        d1 = np.where(nearer, d, d1)
    seam = step(0.0, 0.012, d2 - d1)
    cx, cy = pts[who, 0], pts[who, 1]
    off = np.abs(cx - 0.5) * 2                       # 0 on top, 1 under the chin
    tone = rng.uniform(-1, 1, len(pts)).astype(F32)[who]
    rgb = np.broadcast_to(colour(coat.base), (px, px, 3)).copy()
    arrow = np.abs(off - (0.10 + 0.30 * (1 - cy))) < 0.055
    crown = off < 0.10 + 0.30 * (1 - cy)
    rgb = np.where((crown & (cy < 0.62))[..., None], mix(colour(coat.back), colour(coat.base), 0.35), rgb)
    rgb = np.where((arrow & (cy < 0.72))[..., None], colour(coat.edge), rgb)
    lip = step(0.60, 0.72, np.abs(x - 0.5) * 2)
    rgb = mix(rgb, colour(coat.belly), lip)
    mouth = np.exp(-((np.abs(x - 0.5) * 2 - 0.665) / 0.012) ** 2) * step(0.12, 0.35, y)
    nose = np.exp(-(((np.abs(x - 0.5) * 2 - 0.17) / 0.030) ** 2 + ((y - 0.90) / 0.018) ** 2))
    dark = np.clip(np.maximum(mouth, nose), 0, 1)
    rgb = rgb * (1 + 0.09 * tone[..., None]) * (0.55 + 0.45 * seam)[..., None] * (1 - 0.86 * dark)[..., None]
    glow = np.where((arrow & (cy < 0.72))[..., None], colour(coat.glow), 0.0) * seam[..., None] if coat.power else None
    return skin(rgb, 0.30 + 0.3 * (1 - seam) + 0.3 * dark, 0.6 + 0.4 * seam + 0.05 * tone - 0.6 * dark, 5.0, 0.0, glow, wrap=False)


def band(px: int = 64) -> np.ndarray:
    """Light that is brightest half way along, and soft at both ends."""
    v = np.exp(-(np.linspace(-2.6, 2.6, px) ** 2)) * 255
    return np.repeat(np.repeat(v[:, None, None], 4, axis=1), 4, axis=2).astype(np.uint8)


def carp(px: int = 64, seed: int = 4) -> np.ndarray:
    """White, with patches of orange that have wandered over it, and a few black specks."""
    rng = np.random.default_rng(seed)
    x, y = grid(px)
    lumps = sum(np.cos(math.tau * (a * x + b * y) + c) for a, b, c in zip(rng.integers(-2, 3, 7), rng.integers(1, 4, 7), rng.uniform(0, math.tau, 7), strict=True))
    k = np.clip((lumps - 0.2) * 1.6, 0, 1)[..., None]
    pic = np.array((250, 244, 236)) * (1 - k) + np.array((255, 92, 24)) * k
    return np.where((rng.random((px, px)) > 0.985)[..., None], (40, 34, 40), pic).astype(np.uint8)


def glow(px: int = 48) -> np.ndarray:
    """A small light in the dark: a bright middle, and a little of the air round it."""
    x, y = grid(px)
    r = np.hypot((x - 0.5) * 2, (y - 0.5) * 2)
    v = np.clip(np.exp(-((r / 0.16) ** 2)) + 0.22 * np.clip(1 - r, 0, 1) ** 2.2, 0, 1) * 255
    return np.repeat(v[..., None], 4, axis=2).astype(np.uint8)


def splat(px: int = 128, seed: int = 5) -> np.ndarray:
    """A drop of juice that has burst on a tile, and a few crumbs of it round about."""
    rng = np.random.default_rng(seed)
    x, y = grid(px)
    dx, dy = (x - 0.5) * 2, (y - 0.5) * 2
    a, r = np.arctan2(dy, dx), np.hypot(dx, dy)
    edge = 0.44 + sum(k * np.sin(n * a + rng.uniform(0, math.tau)) for n, k in ((3, 0.06), (5, 0.07), (8, 0.045), (13, 0.03)))
    out = np.clip((edge - r) / 0.05, 0, 1)
    for _ in range(9):
        b, far, size = rng.uniform(0, math.tau), rng.uniform(0.55, 0.90), rng.uniform(0.03, 0.075)
        out = np.maximum(out, np.clip((size - np.hypot(dx - far * np.cos(b), dy - far * np.sin(b))) / 0.03, 0, 1))
    pic = np.full((px, px, 4), 255, np.uint8)
    pic[..., 3] = out * 255
    return pic


def eye(coat, px: int = 256) -> np.ndarray:
    """An eyeball with its pupil in the middle of the picture: a slit in amber."""
    x, y = grid(px)
    dx, dy = (x - 0.5) * 2 * 2.0, (y - 0.5) * 2 * 1.0           # (a sphere's picture is twice as wide as it is high)
    r = np.hypot(dx, dy)
    a = np.arctan2(dy, dx)
    rays = 0.5 + 0.5 * np.sin(a * 38 + 3 * np.sin(a * 7))
    iris = mix(colour(coat.eye) * 0.62, np.minimum(colour(coat.eye) * 1.25 + 0.06, 1), rays * step(0.10, 0.42, r))
    iris = mix(iris, colour((18, 12, 10)), step(0.50, 0.58, r))
    slit = step(0.085, 0.055, np.abs(dx) / np.maximum(np.sqrt(np.clip(1 - (dy / 0.50) ** 2, 0, 1)), 1e-3)) * (np.abs(dy) < 0.50)
    return rgba(np.clip(mix(iris, colour((6, 5, 8)), slit), 0, 1))


# ---------------------------------------------------------------------------- floors
def tiles(light, dark, grout, seed: int = 2, n: int = 8, px: int = 2048, wear: float = 0.5, leaf: float = 0.09) -> Skin:
    """Cement tiles, two colours like a chess board, ``n`` of them across. Each has a leaf in it that is hardly another tone, and each has
    been walked on in its own way."""
    x, y = grid(px)
    x, y = np.broadcast_to(x * n, (px, px)), np.broadcast_to(y * n, (px, px))
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - i, y - j
    odd = (i + j) % 2
    rng = np.random.default_rng(seed)
    tone, lean = (rng.uniform(-1, 1, (n, n)).astype(F32)[j, i] for _ in range(2))
    far = np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy))
    edge = step(0.010, 0.030, far)
    # a leaf from corner to corner, with its veins; row by row it leans the other way
    a = np.where(j % 2 == 0, fx, 1 - fx)
    along, off = (a + fy) - 1.0, (a - fy)
    wide = 0.30 * np.clip(1 - (along / 0.74) ** 2, 0, 1) ** 0.8
    inside = step(0.0, 0.03, wide - np.abs(off))
    veins = np.minimum(step(0.012, 0.030, np.abs(off)), step(0.10, 0.24, np.abs(((along * 1.0 - np.abs(off) * 0.9) * 7.0) % 1.0 - 0.5) * 2))
    figure = inside * (0.45 + 0.55 * veins)
    cloud, grain, spots = noise(5, 6, seed, px), noise(64, 3, seed + 1, px), noise(20, 5, seed + 2, px)
    rgb = np.where(odd[..., None] == 1, colour(dark), colour(light))
    rgb = rgb * (1 + (leaf * figure * np.where(odd == 1, 1, -1))[..., None])
    rgb = rgb * (1 + 0.055 * tone + 0.16 * wear * (cloud - 0.5) + 0.05 * (grain - 0.5))[..., None]
    chip = step(0.74, 0.86, spots) * wear
    rgb = rgb * (1 - 0.22 * chip)[..., None]
    rgb = mix(colour(grout), rgb, edge)
    rough = 0.30 + 0.10 * tone + 0.26 * wear * (cloud - 0.3) + 0.4 * (1 - edge) + 0.3 * chip
    up = edge * (0.86 + 0.06 * tone + 0.05 * lean) - 0.10 * chip + 0.02 * grain
    return skin(rgb, rough, up, 9.0)


# ---------------------------------------------------------------------------- leaves
# Every leaf's picture runs from its tip (above) to its stalk (below), with its middle rib down the middle.
def _leaf(px: int):
    x, y = grid(px)
    x, y = np.broadcast_to((x - 0.5) * 2, (px, px)), np.broadcast_to(1 - y, (px, px))
    return x, y                                      # -1 to 1 across, and 0 at the stalk to 1 at the tip


def _finish(rgb, alpha, up, rough, slope: float = 4.0) -> Skin:
    """Leaves shine a little, and what is cut away has the leaf's own colour, so that no edge gets a dark line."""
    return skin(rgb, rough, up, slope, 0.0, None, alpha, wrap=False)


def monstera(px: int = 512, seed: int = 3) -> Skin:
    """A great heart-shaped leaf, slit from its edge almost to its rib, with holes along it."""
    rng = np.random.default_rng(seed)
    x, y = _leaf(px)
    wide = 0.96 * np.clip(1 - np.abs((y - 0.40) / 0.60) ** 2.3, 0, 1) ** 0.62
    notch = np.where(y < 0.16, np.clip(np.abs(x) - (0.16 - y) * 1.6, 0, 1) > 0, True)
    r = np.abs(x)
    veins = [0.13, 0.25, 0.37, 0.49, 0.61, 0.73, 0.84]
    slit, hole, vein = np.zeros((px, px), bool), np.zeros((px, px), bool), np.full((px, px), 9.0, F32)
    for side in (-1, 1):
        here = x * side >= 0
        for i, v in enumerate(veins):
            rise = v + r * (0.30 + 0.10 * v)         # the side veins climb as they go out
            vein = np.where(here, np.minimum(vein, np.abs(y - rise)), vein)
            at = v + 0.062 + rng.uniform(-0.008, 0.008) + r * (0.30 + 0.10 * v)
            deep = rng.uniform(0.40, 0.52)
            gap = 0.010 + 0.040 * np.clip((r - deep) / 0.5, 0, 1)
            slit |= here & (r > deep) & (np.abs(y - at) < gap) & (i < len(veins) - 1)
            cx = rng.uniform(0.20, 0.27)
            hole |= here & (((r - cx) / 0.075) ** 2 + ((y - (v + 0.062 + cx * 0.36)) / 0.020) ** 2 < 1) & (0 < i < len(veins) - 1)
    alpha = (r < wide) & notch & ~slit & ~hole
    cloud, fine = noise(4, 5, seed, px), noise(40, 3, seed + 1, px)
    rib = np.exp(-(x / 0.018) ** 2)
    line = np.exp(-(vein / 0.0045) ** 2)
    k = np.clip(0.42 + 0.5 * (cloud - 0.5) + 0.35 * step(0.0, 0.05, vein) * 0.5, 0, 1)
    rgb = mix(colour((14, 62, 34)), colour((46, 128, 58)), k)
    rgb = mix(rgb, colour((150, 196, 112)), np.clip(rib + 0.55 * line, 0, 1)) * (0.94 + 0.12 * fine)[..., None]
    up = 0.5 + 0.35 * step(0.0, 0.06, vein) - 0.35 * rib + 0.05 * fine
    return _finish(rgb, alpha.astype(F32), up, 0.30 + 0.12 * fine)


def banana(px: int = 512, seed: int = 5) -> Skin:
    """A long paddle of a leaf, torn by the wind along its veins."""
    rng = np.random.default_rng(seed)
    x, y = _leaf(px)
    r = np.abs(x)
    wide = 0.94 * np.clip(1 - np.abs((y - 0.52) / 0.50) ** 3.0, 0, 1) ** 0.55
    slit = np.zeros((px, px), bool)
    for side in (-1, 1):
        for v in rng.uniform(0.10, 0.88, 7):
            deep = rng.uniform(0.25, 0.75)
            slit |= (x * side > 0) & (r > deep) & (np.abs(y - v - r * 0.10) < 0.016 * (r - deep) / 0.4)
    alpha = (r < wide) & ~slit
    lines = 0.5 + 0.5 * np.cos((y - r * 0.10) * math.tau * 34)
    cloud, fine = noise(3, 5, seed, px), noise(48, 3, seed + 1, px)
    rib = np.exp(-(x / 0.035) ** 2)
    k = np.clip(0.45 + 0.55 * (cloud - 0.5) + 0.14 * (lines - 0.5) + 0.25 * r, 0, 1)
    rgb = mix(colour((34, 96, 30)), colour((110, 170, 58)), k)
    rgb = mix(rgb, colour((196, 214, 130)), rib)
    old = step(0.90, 1.0, r / np.maximum(wide, 0.05)) * step(0.45, 0.7, cloud)
    rgb = mix(rgb, colour((150, 116, 52)), old * 0.8) * (0.95 + 0.1 * fine)[..., None]
    return _finish(rgb, alpha.astype(F32), 0.5 + 0.22 * lines - 0.3 * rib, 0.36 + 0.1 * fine)


def striped(px: int = 256, seed: int = 7, dark=(20, 70, 48), light=(168, 206, 150), under=(120, 38, 70)) -> Skin:
    """An oval leaf with pale brush strokes along its veins."""
    x, y = _leaf(px)
    r = np.abs(x)
    wide = 0.94 * np.clip(1 - np.abs((y - 0.46) / 0.54) ** 2.2, 0, 1) ** 0.60
    alpha = r < wide
    s = np.abs(((y - r * 0.34) * 9.0) % 1.0 - 0.5) * 2
    stroke = step(0.50, 0.72, s + 0.15 * (noise(20, 3, seed, px) - 0.5)) * step(0.06, 0.16, r) * step(1.0, 0.80, r / np.maximum(wide, 0.05))
    rib = np.exp(-(x / 0.030) ** 2)
    rgb = mix(colour(dark), colour(light), np.clip(0.8 * stroke + 0.7 * rib, 0, 1))
    rgb = mix(rgb, colour(under), 0.65 * step(0.88, 0.99, r / np.maximum(wide, 0.05)))
    return _finish(rgb, alpha.astype(F32), 0.5 + 0.2 * s - 0.3 * rib, 0.34 + 0.2 * (1 - stroke) * 0.3)


def fern(px: int = 512, seed: int = 9) -> Skin:
    """A whole frond: leaflets to both sides of its rib, each one cut again."""
    x, y = _leaf(px)
    r = np.abs(x)
    n = 26
    long = 0.94 * np.clip(np.minimum(y / 0.16, 1), 0, 1) ** 0.6 * np.clip((1 - y) / 0.92, 0, 1) ** 0.75
    q = y * n - r * 5.0 - 0.5 * (x > 0)
    f = np.abs(q - np.floor(q) - 0.5) * 2            # 0 in the middle of a leaflet
    w = 0.86 * np.clip(1 - (r / np.maximum(long, 0.02)), 0, 1) ** 0.45
    saw = 0.16 * np.abs(((r * 60) % 1.0) - 0.5)
    rib = r < 0.014 * (1.2 - y)
    alpha = ((f < w - saw) & (r < long)) | (rib & (y < 0.985))
    cloud = noise(4, 4, seed, px)
    k = np.clip(0.5 + 0.5 * (cloud - 0.5) + 0.3 * (1 - f) * 0.5 + 0.25 * y, 0, 1)
    rgb = mix(colour((26, 84, 30)), colour((112, 176, 66)), k)
    rgb = mix(rgb, colour((116, 92, 48)), rib.astype(F32) * 0.8) * (0.72 + 0.28 * step(0.0, 0.3, f))[..., None]
    return _finish(rgb, alpha.astype(F32), 0.4 + 0.5 * (1 - f), 0.55)


def blade(px: int = 128, seed: int = 11, dark=(30, 92, 34), light=(126, 178, 74)) -> Skin:
    """One leaflet of a palm: long, pointed and folded along its middle."""
    x, y = _leaf(px)
    r = np.abs(x)
    wide = 0.92 * np.clip(np.minimum(y / 0.12, 1), 0, 1) ** 0.5 * np.clip((1 - y) / 0.75, 0, 1) ** 0.62
    lines = 0.5 + 0.5 * np.cos(x * math.tau * 7)
    k = np.clip(0.35 + 0.45 * y + 0.18 * (lines - 0.5) + 0.3 * (noise(4, 3, seed, px) - 0.5), 0, 1)
    rgb = mix(colour(dark), colour(light), k)
    rgb = mix(rgb, colour((206, 214, 140)), np.exp(-(x / 0.10) ** 2) * 0.6)
    return _finish(rgb, (r < wide).astype(F32), 0.5 + 0.2 * lines + 0.3 * r, 0.40)


def petal(px: int = 256, seed: int = 13, deep=(150, 8, 44), light=(255, 92, 96), rim=(255, 206, 190)) -> Skin:
    """A petal that is dark where it is held and frilled at its edge."""
    x, y = _leaf(px)
    r = np.abs(x)
    frill = 0.03 * np.sin(y * 34 + 2 * np.sign(x)) * step(0.4, 0.9, y)
    wide = 0.90 * np.clip(1 - np.abs((y - 0.62) / 0.63) ** 2.1, 0, 1) ** 0.62 + frill
    lines = 0.5 + 0.5 * np.cos(x / np.maximum(0.25 + y, 0.1) * math.tau * 5)
    rgb = mix(colour(deep), colour(light), step(0.05, 0.75, y) * (0.80 + 0.20 * lines))
    rgb = mix(rgb, colour(rim), step(0.74, 1.0, r / np.maximum(wide, 0.05)) * 0.55)
    return _finish(rgb, (r < wide).astype(F32), 0.5 + 0.3 * lines, 0.5)


def pad(px: int = 512, seed: int = 15) -> Skin:
    """The leaf of a giant water plant, from above: round, with a slit, and ribs that fork on their way out."""
    x, y = grid(px)
    x, y = np.broadcast_to((x - 0.5) * 2, (px, px)), np.broadcast_to((y - 0.5) * 2, (px, px))
    r, a = np.hypot(x, y), np.arctan2(y, x)
    alpha = (r < 0.985) & ~((np.abs(a) < 0.055) & (r > 0.12))
    one = np.abs(np.mod(a * 13 / math.tau, 1.0) - 0.5) * 2
    two = np.abs(np.mod(a * 26 / math.tau + 0.5, 1.0) - 0.5) * 2
    rib = np.maximum(step(0.90, 0.985, one), step(0.90, 0.98, two) * step(0.38, 0.50, r))
    ring = step(0.80, 0.97, np.abs(np.mod(r * 6.5, 1.0) - 0.5) * 2) * 0.35
    a_, b = noise(4, 5, seed, px), noise(34, 3, seed + 1, px)
    rgb = mix(colour((30, 104, 48)), colour((110, 166, 62)), np.clip(0.35 + 0.6 * (a_ - 0.5) + 0.3 * b, 0, 1))
    rgb = mix(rgb, colour((170, 200, 104)), np.clip(rib * 0.6 + ring * 0.6, 0, 1))
    rgb = mix(rgb, colour((150, 62, 58)), step(0.93, 0.975, r))
    return _finish(rgb, alpha.astype(F32), 0.5 + 0.3 * rib + 0.2 * ring + 0.05 * b, 0.34 + 0.1 * b, 3.0)


def shining(s: Skin, rgb, where) -> Skin:
    """The same with a light of its own: ``where`` is how much of it, 0 to 1."""
    return Skin(s.colour, s.surface, s.normal, rgba(np.clip(colour(rgb) * np.asarray(where)[..., None], 0, 1)))


def night_leaf(px: int = 256, seed: int = 17, dark=(12, 42, 58), light=(60, 230, 220)) -> Skin:
    """A leaf whose veins shine."""
    s = striped(px, seed, dark, (30, 96, 110), (52, 24, 84))
    x, y = _leaf(px)
    r = np.abs(x)
    line = np.exp(-((np.abs(((y - r * 0.34) * 9.0) % 1.0 - 0.5) * 2) / 0.16) ** 2) * step(0.95, 0.5, r) + 1.4 * np.exp(-(x / 0.035) ** 2)
    return shining(s, light, np.clip(line, 0, 1) * step(0.0, 0.2, y))


def night_petal(px: int = 256, deep=(60, 14, 120), light=(196, 120, 255), glow=(200, 110, 255)) -> Skin:
    s = petal(px, 13, deep, light, (240, 220, 255))
    x, y = _leaf(px)
    return shining(s, glow, step(0.75, 0.0, y) * 0.9 + 0.25)


def glaze(rgb, dark, seed: int = 43, px: int = 256) -> Skin:
    """Glazed clay, with the thick runs that it gets in the kiln."""
    a, b = noise(4, 5, seed, px), noise(18, 4, seed + 1, px)
    _x, y = grid(px)
    k = np.clip(0.35 + 0.8 * (a - 0.5) + 0.4 * (b - 0.5) + 0.25 * np.broadcast_to(y, (px, px)), 0, 1)
    return skin(mix(colour(rgb), colour(dark), k), 0.16 + 0.12 * b, 0.5 + 0.4 * a + 0.1 * b, 2.0)


# ---------------------------------------------------------------------------- what the houses are built of
def mosaic(light, dark, grout, seed: int = 51, n: int = 8, each: int = 6, px: int = 2048) -> Skin:
    """The bottom of the basin: small glass tiles, ``each`` along one of the rules' cells, and the cells like a chess board."""
    x, y = grid(px)
    x, y = np.broadcast_to(x * n, (px, px)), np.broadcast_to(y * n, (px, px))
    odd = (np.floor(x) + np.floor(y)) % 2
    i, j = np.floor(x * each).astype(int), np.floor(y * each).astype(int)
    fx, fy = x * each - i, y * each - j
    rng = np.random.default_rng(seed)
    m = n * each
    tone, warm = (rng.uniform(-1, 1, (m, m)).astype(F32)[j % m, i % m] for _ in range(2))
    edge = step(0.03, 0.12, np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy)))
    cell = step(0.0, 0.035, np.minimum(np.minimum(x % 1.0, 1 - x % 1.0), np.minimum(y % 1.0, 1 - y % 1.0)))
    rgb = np.where(odd[..., None] == 1, colour(dark), colour(light))
    rgb = rgb * (1 + 0.17 * tone[..., None] + warm[..., None] * np.float32((0.05, 0.0, -0.05)))
    rgb = mix(colour(grout), rgb, edge) * (0.72 + 0.28 * cell)[..., None]
    return skin(rgb, 0.24 + 0.5 * (1 - edge) + 0.08 * tone, edge * (0.8 + 0.1 * tone), 4.0)


def ripples(px: int = 512, seed: int = 53) -> np.ndarray:
    """The skin of quiet water: normals."""
    up = 0.6 * noise(6, 3, seed, px, 0.45) + 0.32 * noise(21, 2, seed + 1, px)
    return textures.normal_map_from_height(np.pad(up, 1, mode="wrap"), 2.6 * px / 512)[1:-1, 1:-1]


def caustics(px: int = 512, seed: int = 55) -> np.ndarray:
    """The net of light that water throws on what lies under it, on black."""
    a, b = noise(7, 2, seed, px, 0.45), noise(9, 2, seed + 1, px, 0.45)
    return rgba(np.clip(((1 - np.abs(a * 2 - 1)) ** 9 + 0.8 * (1 - np.abs(b * 2 - 1)) ** 9) * 0.8, 0, 1))


def stone(dark, light, seed: int = 21, px: int = 512, moss: float = 0.0, damp: float = 0.0) -> Skin:
    """Cut stone, a little worn, with moss in what is hollow."""
    a, b, c = noise(4, 6, seed, px), noise(32, 4, seed + 1, px), noise(9, 5, seed + 2, px)
    k = np.clip(0.5 + 0.7 * (a - 0.5) + 0.35 * (b - 0.5), 0, 1)
    rgb = mix(colour(dark), colour(light), k)
    pit = step(0.68, 0.84, c)
    rgb = rgb * (1 - 0.25 * pit)[..., None]
    if moss:
        grown = step(0.62 - 0.35 * moss, 0.80 - 0.25 * moss, 0.65 * c + 0.35 * b)
        rgb = mix(rgb, mix(colour((44, 78, 26)), colour((110, 140, 52)), b), grown * 0.9)
        pit = pit * (1 - grown)
    return skin(rgb, 0.72 - 0.4 * damp * a + 0.1 * (b - 0.5), 0.6 + 0.3 * b + 0.2 * a - 0.5 * pit, 5.0)


def soil(seed: int = 25, px: int = 512, dark=(20, 16, 13), light=(56, 43, 33), moss: float = 0.7) -> Skin:
    """Earth with bark on it, and moss over most of that."""
    a, b, c = noise(7, 5, seed, px), noise(44, 4, seed + 1, px), noise(22, 3, seed + 2, px)
    chips = step(0.55, 0.62, c) * (0.5 + 0.5 * b)
    rgb = mix(colour(dark), colour(light), np.clip(0.4 * a + 0.6 * b, 0, 1))
    rgb = mix(rgb, colour((78, 56, 40)), chips * 0.6)
    grown = step(0.72 - 0.5 * moss, 0.86 - 0.42 * moss, 0.7 * noise(5, 5, seed + 3, px) + 0.3 * b) * min(1.0, moss * 2)
    rgb = mix(rgb, mix(colour((26, 48, 18)), colour((78, 110, 40)), 0.7 * b + 0.3 * a), grown)
    return skin(rgb, 0.92, 0.4 * a + 0.4 * b + 0.4 * chips + 0.5 * grown * b, 8.0)


# ---------------------------------------------------------------------------- what it eats
# A fruit's picture goes once round it, from its stalk (above) to its other end (below).
def mandarin(px: int = 256, seed: int = 31) -> Skin:
    a, b = noise(5, 4, seed, px), noise(40, 2, seed + 1, px)
    _x, y = grid(px)
    rgb = mix(colour((255, 112, 8)), colour((255, 158, 30)), np.clip(0.4 * a + 0.5 * b, 0, 1))
    rgb = mix(rgb, colour((170, 150, 40)), np.broadcast_to(step(0.10, 0.02, y), (px, px)))
    pore = step(0.62, 0.80, b)
    return skin(rgb, 0.36 + 0.1 * a, 0.6 - 0.5 * pore, 2.6)


def strawberry(px: int = 256, seed: int = 33) -> Skin:
    """Red, with a seed in every dimple."""
    x, y = grid(px)
    x, y = np.broadcast_to(x, (px, px)), np.broadcast_to(y, (px, px))
    j = np.floor(y * 11)
    gx = x * 14 + 0.5 * np.mod(j, 2)
    dx, dy = gx - np.floor(gx) - 0.5, y * 11 - j - 0.5
    d = np.hypot(dx * 1.0, dy * 0.75)
    seed_ = step(0.17, 0.10, np.hypot(dx * 1.5, dy * 0.75))
    a = noise(4, 4, seed, px)
    rgb = mix(colour((196, 8, 22)), colour((250, 40, 40)), np.clip(a, 0, 1))
    rgb = mix(rgb, colour((250, 170, 140)), step(0.16, 0.02, y) * 0.7)
    rgb = mix(rgb, colour((248, 208, 96)), seed_)
    return skin(rgb, 0.26 + 0.2 * seed_, step(0.0, 0.36, d) + 0.5 * seed_, 4.0)


def plum(px: int = 256, seed: int = 35) -> Skin:
    """Nearly black, with the pale bloom that fingers rub off."""
    a, b = noise(4, 5, seed, px), noise(30, 3, seed + 1, px)
    x, _y = grid(px)
    bloom = step(0.40, 0.78, 0.8 * a + 0.2 * b)
    crease = np.broadcast_to(np.exp(-((x - 0.5) / 0.012) ** 2), (px, px))
    rgb = mix(colour((74, 14, 84)), colour((150, 40, 120)), b * 0.6 + 0.2)
    rgb = mix(rgb, colour((132, 124, 206)), bloom * 0.62) * (1 - 0.5 * crease)[..., None]
    return skin(rgb, 0.24 + 0.40 * bloom, 0.6 - 0.5 * crease + 0.03 * b, 5.0)


def dragon(px: int = 256, seed: int = 37) -> Skin:
    a, b = noise(4, 5, seed, px), noise(26, 3, seed + 1, px)
    return skin(mix(colour((206, 14, 98)), colour((255, 66, 132)), np.clip(0.6 * a + 0.4 * b, 0, 1)), 0.42 + 0.1 * b, 0.4 + 0.3 * b, 3.0)


def flap(px: int = 128) -> Skin:
    """What stands off a dragon fruit: pink where it grows, green at its tip."""
    x, y = _leaf(px)
    wide = 0.94 * np.clip((1 - y) / 0.95, 0, 1) ** 0.75
    rgb = mix(colour((236, 34, 112)), colour((150, 214, 70)), step(0.30, 0.90, y))
    return _finish(rgb, (np.abs(x) < wide).astype(F32), 0.5 + 0.2 * np.cos(x * 20), 0.4)


def star(px: int = 256, seed: int = 39) -> Skin:
    """Gold that is nearly clear along its edges, for a fruit that is a star when it is cut."""
    x, _y = grid(px)
    edge = np.abs(((x * 5) % 1.0) - 0.5) * 2         # 1 along each of its five edges
    a, b = noise(5, 4, seed, px), noise(36, 3, seed + 1, px)
    rgb = mix(colour((255, 168, 12)), colour((255, 226, 92)), np.clip(edge ** 2 * 0.9 + 0.2 * (a - 0.5), 0, 1))
    return skin(rgb, 0.22 + 0.08 * b, 0.5 + 0.1 * b, 1.5)


def shell(px: int = 256, seed: int = 41) -> Skin:
    """A snail's house: its picture runs along the spiral (down) and round it (across)."""
    x, y = grid(px)
    x, y = np.broadcast_to(x, (px, px)), np.broadcast_to(y, (px, px))
    grow = 0.5 + 0.5 * np.cos(y * math.tau * 26 + 3 * np.sin(x * math.tau))
    band = step(0.09, 0.05, np.abs(x - 0.36)) + step(0.06, 0.03, np.abs(x - 0.62))
    a = noise(5, 4, seed, px)
    rgb = mix(colour((22, 150, 190)), colour((120, 236, 236)), np.clip(0.3 + 0.35 * grow + 0.5 * (a - 0.5), 0, 1))
    rgb = mix(rgb, colour((14, 46, 104)), np.clip(band, 0, 1) * 0.85)
    return skin(rgb, 0.24 + 0.1 * a, 0.5 + 0.3 * grow, 3.0)
