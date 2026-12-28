"""Procedural textures: tileable noise, bricks and stone, made with numpy.

Every generator is deterministic for a given seed and returns arrays ready for
``textures.from_array``: colour as H x W x 4 uint8 (sRGB) and heights as
H x W float32 in 0..1 (turn them into normal maps with
``textures.normal_map_from_height``). All of them tile seamlessly.
"""

from __future__ import annotations

import numpy as np


def _smooth(t: np.ndarray) -> np.ndarray:
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def value_noise(w: int, h: int, cells: int, seed: int = 0) -> np.ndarray:
    """One octave of tileable value noise with ``cells`` lattice cells across the width."""
    rng = np.random.default_rng(seed)
    cx = max(1, int(cells))
    cy = max(1, round(cells * h / w))
    grid = rng.random((cy, cx), dtype=np.float32)
    x = np.arange(w, dtype=np.float32) * cx / w
    y = np.arange(h, dtype=np.float32) * cy / h
    x0 = np.floor(x).astype(int)
    y0 = np.floor(y).astype(int)
    fx = _smooth(x - x0)[None, :]
    fy = _smooth(y - y0)[:, None]
    x0 %= cx
    y0 %= cy
    x1 = (x0 + 1) % cx
    y1 = (y0 + 1) % cy
    rows = grid[y0] * (1 - fy) + grid[y1] * fy              # down first: only the lattice's columns wide
    out, gx = np.empty((h, w), np.float32), 1 - fx
    for a in range(0, h, 64):                               # then across, in strips that fit the processor's cache
        left, right = rows[a:a + 64].take(x0, axis=1), rows[a:a + 64].take(x1, axis=1)
        left *= gx
        right *= fx
        np.add(left, right, out=out[a:a + 64])
    return out


def fbm(w: int, h: int, cells: int = 4, octaves: int = 5, gain: float = 0.5, seed: int = 0) -> np.ndarray:
    """Fractal noise (several octaves), normalised to 0..1, tileable."""
    out = np.zeros((h, w), np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        out += value_noise(w, h, cells * (2 ** o), seed + o * 101) * amp
        total += amp
        amp *= gain
    out /= total
    lo, hi = float(out.min()), float(out.max())
    return (out - lo) / max(hi - lo, 1e-6)


def noise3(points, octaves: int = 1, gain: float = 0.5, seed: int = 0, ridged: bool = False) -> np.ndarray:
    """Fractal noise in space (about 0..1, the first octave one bump a unit) at each of ``points`` (... x 3): for boulders and planets,
    whose skin has neither seams nor poles in it. ``ridged`` folds it into sharp crests."""
    p = np.asarray(points, np.float32)
    shape = p.shape[:-1]
    p = p.reshape(-1, 3)
    rng = np.random.default_rng(seed)
    out = np.empty(len(p), np.float32)
    lattices = [rng.random(32 ** 3, dtype=np.float32) for _ in range(octaves)]
    shifts = rng.uniform(0, 32, (octaves, 3)).astype(np.float32)
    total = sum(gain ** o for o in range(octaves))
    for a in range(0, len(p), 32768):                       # (in parts that fit the processor's cache)
        q = p[a:a + 32768]
        acc = np.zeros(len(q), np.float32)
        for o, grid in enumerate(lattices):
            v = q * np.float32(2.03 ** o) + shifts[o]
            cell = np.floor(v)
            f = v - cell
            f *= f * (3 - 2 * f)
            i = cell.astype(np.int32) & 31
            j = (i + 1) & 31
            x0, x1, y0, y1, z0, z1 = i[:, 0], j[:, 0], i[:, 1] << 5, j[:, 1] << 5, i[:, 2] << 10, j[:, 2] << 10
            fx, fy, fz = f[:, 0], f[:, 1], f[:, 2]
            layers = []
            for z in (z0, z1):
                rows = []
                for y in (y0, y1):
                    left = grid.take(z + y + x0)
                    left += (grid.take(z + y + x1) - left) * fx
                    rows.append(left)
                rows[0] += (rows[1] - rows[0]) * fy
                layers.append(rows[0])
            layers[0] += (layers[1] - layers[0]) * fz
            n = layers[0]
            if ridged:
                n = (1 - np.abs(n * 2 - 1)) ** 2
            acc += n * np.float32(gain ** o)
        out[a:a + 32768] = acc
    out /= total
    return out.reshape(shape)


def colorize(values: np.ndarray, stops) -> np.ndarray:
    """Map 0..1 values through colour stops [(t, (r, g, b)), ...] to H x W x 4 uint8."""
    ts = np.array([s[0] for s in stops], np.float32)
    cols = np.array([s[1] for s in stops], np.float32)
    out = np.empty(values.shape + (4,), np.uint8)
    for ch in range(3):
        out[..., ch] = np.clip(np.interp(values, ts, cols[:, ch]) + 0.5, 0, 255).astype(np.uint8)
    out[..., 3] = 255
    return out


def bricks(w: int = 512, h: int = 512, rows: int = 8, cols: int = 4, mortar: float = 0.06,
           base=(150, 78, 58), mortar_color=(70, 64, 60), seed: int = 0):
    """Running-bond brick wall. Returns (colour H x W x 4, height H x W)."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    bh = h / rows
    bw = w / cols
    row = np.floor(yy / bh).astype(int)
    shift = (row % 2) * 0.5 * bw
    bx = (xx + shift) % w
    col = np.floor(bx / bw).astype(int)
    fx = (bx - col * bw) / bw
    fy = (yy - row * bh) / bh
    mx, my = mortar * bh / bw, mortar
    edge = np.minimum(np.minimum(fx, 1 - fx) / max(mx, 1e-4), np.minimum(fy, 1 - fy) / max(my, 1e-4))
    brick = np.clip(edge, 0.0, 1.0)
    bevel = np.clip(edge * 0.5, 0.0, 1.0) ** 0.5
    tone = rng.uniform(0.78, 1.18, size=(rows, cols))[row % rows, col % cols]
    grain = fbm(w, h, cells=16, octaves=4, seed=seed + 7)
    chips = fbm(w, h, cells=6, octaves=3, seed=seed + 13)
    height = bevel * (0.75 + 0.25 * grain) * (brick > 0.02)
    height = np.where(chips > 0.82, height * 0.6, height)
    color = np.empty((h, w, 4), np.uint8)
    b = np.array(base, np.float32)
    m = np.array(mortar_color, np.float32)
    shade = (tone * (0.82 + 0.3 * grain))[..., None]
    rgb = b * shade * brick[..., None] + m * (0.85 + 0.3 * grain[..., None]) * (1 - brick[..., None])
    color[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    color[..., 3] = 255
    return color, height.astype(np.float32)


def stone_tiles(w: int = 512, h: int = 512, tiles: int = 4, gap: float = 0.035,
                base=(96, 98, 104), seed: int = 0):
    """Large worn stone floor tiles. Returns (colour, height)."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ts = w / tiles
    tx = np.floor(xx / ts).astype(int)
    ty = np.floor(yy / (h / tiles)).astype(int)
    fx = xx / ts - tx
    fy = yy / (h / tiles) - ty
    edge = np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy)) / gap
    tile = np.clip(edge, 0.0, 1.0)
    worn = fbm(w, h, cells=5, octaves=5, seed=seed + 3)
    fine = fbm(w, h, cells=32, octaves=3, seed=seed + 5)
    tone = rng.uniform(0.85, 1.12, size=(tiles, tiles))[ty % tiles, tx % tiles]
    height = (np.clip(edge * 0.6, 0, 1) ** 0.6) * (0.65 + 0.25 * worn + 0.1 * fine)
    b = np.array(base, np.float32)
    shade = (tone * (0.72 + 0.4 * worn) * (0.92 + 0.12 * fine))[..., None]
    rgb = b * shade * (0.35 + 0.65 * tile[..., None])
    color = np.empty((h, w, 4), np.uint8)
    color[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    color[..., 3] = 255
    return color, height.astype(np.float32)
