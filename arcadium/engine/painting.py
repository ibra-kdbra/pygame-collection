"""Painting with numbers: small helpers for pictures made in code, noise that never repeats, and clouds.

``procedural`` makes tiling textures; this is for one-off pictures. Values run from 0 to 1, pictures are H x W with
the top row first, and nothing here uses OpenGL, so it can run on another thread.
"""

from __future__ import annotations

import math

import numpy as np

from .kept import kept

F32 = np.float32


def rgba(rgb, alpha=None) -> np.ndarray:
    """A picture (values 0-1, grey or colour) as H x W x 4 uint8."""
    rgb = np.asarray(rgb)
    if rgb.ndim == 2:
        rgb = np.repeat(rgb[..., None], 3, axis=2)
    out = np.empty(rgb.shape[:2] + (4,), np.uint8)
    out[..., :3] = np.clip(rgb * 255 + 0.5, 0, 255)
    out[..., 3] = 255 if alpha is None else np.clip(np.asarray(alpha) * 255 + 0.5, 0, 255)
    return out


def colour(rgb) -> np.ndarray:
    """A colour from 0-255 to 0-1."""
    return np.asarray(rgb, F32) / 255


def step(lo: float, hi: float, x):
    """0 below ``lo``, 1 above ``hi``, and a soft change between them."""
    k = np.clip((x - lo) / (hi - lo), 0, 1)
    return k * k * (3 - 2 * k)


def mix(a, b, k):
    """Two pictures blended by a third (0: the first)."""
    k = np.asarray(k)[..., None]
    return a * (1 - k) + b * k


def in_strips(rows: int, paint, each: int = 64):
    """A big picture painted a few rows at a time: ``paint(first, last)`` gives the rows from one to before the other, as an array
    or as several. It is quicker, as each strip fits the processor's cache, and a game that runs meanwhile is never held up for long."""
    out = [paint(a, min(rows, a + each)) for a in range(0, rows, each)]
    if isinstance(out[0], tuple):
        return tuple(np.concatenate(part) for part in zip(*out, strict=True))
    return np.concatenate(out)


def rough(w: int, h: int, cells: float, octaves: int, seed: int, ridged: bool = False, gain: float = 0.5) -> np.ndarray:
    """Fractal noise (0..1) with each octave turned its own way, so that no grid shows. It doesn't repeat. ``ridged``
    folds it into sharp crests."""
    rng = np.random.default_rng(seed)
    lattice = [np.pad(rng.random((64, 64), dtype=F32), (0, 1), mode="wrap").ravel() for _ in range(octaves)]
    x = np.arange(w, dtype=F32)[None] / w
    total = sum(gain ** o for o in range(octaves))

    def paint(y0: int, y1: int) -> np.ndarray:
        y = np.arange(y0, y1, dtype=F32)[:, None] / w
        out = np.zeros((y1 - y0, w), F32)
        for o, g in enumerate(lattice):
            a = 0.6 + o * 1.13
            f = cells * 2.03 ** o
            u, v = (x * math.cos(a) - y * math.sin(a)) * f + 7.3, (x * math.sin(a) + y * math.cos(a)) * f + 3.1
            i, j = np.floor(u), np.floor(v)
            s, t = u - i, v - j
            s, t = s * s * (3 - 2 * s), t * t * (3 - 2 * t)
            k = (j.astype(np.int32) & 63) * 65 + (i.astype(np.int32) & 63)
            top, low = g.take(k), g.take(k + 65)
            top += (g.take(k + 1) - top) * s
            low += (g.take(k + 66) - low) * s
            n = top + (low - top) * t
            if ridged:
                n = (1 - np.abs(n * 2 - 1)) ** 2
            out += n * gain ** o
        return out

    out = in_strips(h, paint)
    out /= total
    lo, hi = float(out.min()), float(out.max())
    return (out - lo) / max(hi - lo, 1e-6)


@kept
def cloud(seed: int = 0, size=(320, 208, 96), light=(-0.62, -0.62, 0.48)):
    """A cumulus as it looks from above, lit by the sun: how lit each point is, and how solid (both 0..1). It is a real
    small volume of vapour, billows on billows: light is dimmed on its way in, so the far side of each falls into shade."""
    rng = np.random.default_rng(seed + 60)
    w, h, d = size
    unit = h / 2                                                  # voxels in the cloud's half height
    balls = []
    for i in range(9):
        a, far = rng.uniform(0, math.tau), rng.uniform(0.25, 1.0) if i else 0.0
        balls.append((math.cos(a) * far * 1.0, math.sin(a) * far * 0.4, rng.uniform(-0.08, 0.06), rng.uniform(0.28, 0.4) * (1.15 - 0.4 * far) if i else 0.48))
    for size_, count in ((0.44, 8), (0.46, 5)):                   # smaller ones sitting on them, twice over
        for x, y, z, r in list(balls):
            way = rng.normal(0, 1, (count, 3)) + (0, 0, 0.5)
            way /= np.linalg.norm(way, axis=1, keepdims=True)
            q = r * size_ * rng.uniform(0.7, 1.25, count)
            balls += [(x + a * r * 0.86, y + b * r * 0.86, z + c * r * 0.86, k) for (a, b, c), k in zip(way, q, strict=True)]
    solid = np.zeros((d, h, w), F32)
    for x, y, z, r in balls:
        cx, cy, cz, cr = x * unit + w / 2, y * unit + h / 2, z * unit + d / 2, r * unit
        lo = [max(0, int(c - cr)) for c in (cz, cy, cx)]
        hi = [min(n, int(c + cr) + 2) for n, c in ((d, cz), (h, cy), (w, cx))]
        if min(b - a for a, b in zip(lo, hi, strict=True)) <= 0:
            continue
        k, j, i = (np.arange(a, b, dtype=F32) for a, b in zip(lo, hi, strict=True))
        far = np.sqrt((k[:, None, None] - cz) ** 2 + (j[None, :, None] - cy) ** 2 + (i[None, None, :] - cx) ** 2)
        part = solid[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]]
        np.maximum(part, np.clip((cr - far) / (0.26 * unit * (0.25 + r)), 0, 1), out=part)
    wisp = rough(w, h, 8, 4, seed + 61)
    solid *= step(0.18, 0.5, wisp * 0.5 + 0.5 * solid)
    lx, ly, lz = light
    slide = np.array((ly / lz, lx / lz))
    shade, seen, lit = np.zeros((h, w), F32), np.ones((h, w), F32), np.zeros((h, w), F32)
    drift = np.zeros(2)
    for k in range(d - 1, -1, -1):                                # from the side seen, inwards
        drift += slide
        go = np.round(drift).astype(int)
        drift -= go
        if go.any():
            shade = np.roll(shade, (-go[0], -go[1]), axis=(0, 1))
        q = solid[k]
        here = 1 - np.exp(-q * 0.5)
        lit += seen * here * (0.78 * np.exp(-shade * 0.34) + 0.22 * np.exp(-shade * 0.05))
        seen *= 1 - here
        shade += q
    alpha = 1 - seen
    lit = np.clip(lit / np.maximum(alpha, 1e-3), 0, 1)
    # the air frays the edges of the billows
    y, x = np.mgrid[0:h, 0:w]
    dx, dy = (sum((rough(w, h, c, 3, seed + n + int(c)) - 0.5) * k for c, k in ((9, 13.0), (26, 9.0))) for n in (62, 95))
    j, i = np.clip(np.round(y + dy), 0, h - 1).astype(int), np.clip(np.round(x + dx), 0, w - 1).astype(int)
    lit, alpha = lit[j, i], alpha[j, i]
    for _ in range(2):
        alpha = (alpha * 2 + np.roll(alpha, 1, 0) + np.roll(alpha, -1, 0) + np.roll(alpha, 1, 1) + np.roll(alpha, -1, 1)) / 6
        lit = (lit * 2 + np.roll(lit, 1, 0) + np.roll(lit, -1, 0) + np.roll(lit, 1, 1) + np.roll(lit, -1, 1)) / 6
    return lit, alpha


def cloud_picture(lit, alpha, sunny, shady) -> np.ndarray:
    """A cloud as a picture: its sunny colour and its shady one."""
    k = step(0.05, 0.95, lit)
    return rgba(mix(np.broadcast_to(colour(shady), lit.shape + (3,)), colour(sunny), k), alpha)
