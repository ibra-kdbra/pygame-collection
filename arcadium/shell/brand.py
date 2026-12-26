"""The name, the mark, and the lettering and boards made with them."""

from __future__ import annotations

import math

import numpy as np

from ..engine import mesh
from ..engine.text import font_data

F32 = np.float32
INK, CREAM = (16, 62, 50), (250, 240, 220)


# ---------------------------------------------------------------------------- the name and the mark
def draw_mark(c, x: float, y: float, size: float, ink, sun=(244, 164, 40)) -> None:
    """The mark: a stage arch that is an A, with the sun inside. ``x``, ``y`` is its top left corner."""
    w, t = size * 0.78, max(2.2, size * 0.17)
    r, cx = w / 2, x + w / 2
    c.arc(cx, y + r, r, t, math.pi, math.tau, ink)
    for s in (-1, 1):
        c.rect(cx + s * (r - t / 2) - t / 2, y + r, t, size - r, ink)
    c.rect(x, y + size * 0.68, w, t, ink)
    c.circle(cx, y + size * 0.42, size * 0.13, sun)


# each letter: how wide it is, its uprights and bars (x, y, w, h) and its bends (cx, cy, radius, from, to), in units of its height
# with a stroke of T. Angles run clockwise from the right, y runs down.
T = 0.225
_PI = math.pi


def _letter(ch: str) -> tuple:
    a = 0.39
    if ch == "A":
        return 0.78, [(0, a, T, 1 - a), (0.78 - T, a, T, 1 - a), (0, 0.6, 0.78, T)], [(a, a, a, _PI, 2 * _PI)]
    if ch == "R":
        return 0.72, [(0, 0, T, 1), (0, 0, 0.42, T), (0, 0.5, 0.42, T)], [(0.4, 0.32, 0.32, -_PI / 2, _PI / 2)]
    if ch == "C":
        return 0.82, [], [(0.5, 0.5, 0.5, 0.29 * _PI, 1.71 * _PI)]
    if ch == "D":
        return 0.8, [(0, 0, T, 1), (0, 0, 0.32, T), (0, 1 - T, 0.32, T)], [(0.3, 0.5, 0.5, -_PI / 2, _PI / 2)]
    if ch == "I":
        return T, [(0, 0.36, T, 0.64)], []
    if ch == "U":
        return 0.78, [(0, 0, T, 1 - a), (0.78 - T, 0, T, 1 - a)], [(a, 1 - a, a, 0, _PI)]
    b = 0.36
    return 4 * b - T, [(k * (2 * b - T), b, T, 1 - b) for k in range(3)], [(b + k * (2 * b - T), b, b, _PI, 2 * _PI) for k in (0, 1)]


GAP = 0.13


def word_width(size: float) -> float:
    return (sum(_letter(ch)[0] for ch in "ARCADIUM") + 7 * GAP) * size


def _bulbs(ch: str) -> list:
    """Where a letter's bulbs sit: along the middle of its strokes, evenly."""
    a, h = 0.39, T / 2
    arc = lambda cx, cy, r, a0, a1: [(cx + (r - h) * math.cos(v), cy + (r - h) * math.sin(v)) for v in np.linspace(a0, a1, 24)]  # noqa: E731
    b = 0.36
    lines = {
        "A": [[(h, 1 - h), (h, a), *arc(a, a, a, _PI, 2 * _PI), (0.78 - h, 1 - h)], [(h, 0.6 + h), (0.78 - h, 0.6 + h)]],
        "R": [[(h, 1 - h), (h, h), (0.4, h), *arc(0.4, 0.32, 0.32, -_PI / 2, _PI / 2), (h, 0.64 - h)], [(0.36, 0.6), (0.58, 0.89)]],
        "C": [arc(0.5, 0.5, 0.5, 0.29 * _PI, 1.71 * _PI)],
        "D": [[(h, 1 - h), (h, h), (0.3, h), *arc(0.3, 0.5, 0.5, -_PI / 2, _PI / 2), (h, 1 - h)]],
        "I": [[(h, 0.36 + h), (h, 1 - h)]],
        "U": [[(h, h), (h, 1 - a), *arc(a, 1 - a, a, _PI, 0), (0.78 - h, h)]],
        "M": [[(h, 1 - h), (h, b), *arc(b, b, b, _PI, 2 * _PI), (2 * b - h, 1 - h)], [(2 * b - h, b), *arc(3 * b - T, b, b, _PI, 2 * _PI), (4 * b - T - h, 1 - h)]],
    }[ch]
    out = []
    for line in lines:
        p = np.array(line)
        far = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        for d in np.linspace(0, far[-1], max(2, round(far[-1] / 0.2) + 1)):
            at = np.interp(d, far, p[:, 0]), np.interp(d, far, p[:, 1])
            if all(math.hypot(at[0] - q[0], at[1] - q[1]) > 0.13 for q in out):
                out.append(at)
    return out


BULBS = {ch: _bulbs(ch) for ch in "ARCDIUM"}


def draw_word(c, x: float, base: float, size: float, ink, sun=(244, 150, 30), lit=None) -> None:
    """ARCADIUM, every letter made from the arch and the upright the house is made from, the sun over its I."""
    top = base - size
    for ch in "ARCADIUM":
        wide, bars, bends = _letter(ch)
        for bx, by, bw, bh in bars:
            c.rect(x + bx * size, top + by * size, bw * size, bh * size, ink)
        for cx, cy, r, a0, a1 in bends:
            c.arc(x + cx * size, top + cy * size, r * size, T * size, a0, a1, ink)
        if ch == "R":
            c.line(x + 0.36 * size, top + 0.6 * size, x + 0.58 * size, top + 0.89 * size, T * size, ink)
        if ch == "I":
            c.circle(x + T / 2 * size, top + 0.15 * size, 0.15 * size, sun)
        if lit is not None:                          # a marquee: the light runs along the name
            for bx, by in BULBS[ch]:
                on = 0.5 + 0.5 * math.sin((x + bx * size) / size * 1.7 - lit * 3.2)
                c.circle(x + bx * size, top + by * size, 0.055 * size, tuple(round(150 + (v - 150) * (0.45 + 0.55 * on)) for v in sun[:3]))
        x += (wide + GAP) * size


def _rgba(rgb) -> np.ndarray:
    out = np.full(rgb.shape[:2] + (4,), 255, np.uint8)
    out[..., :3] = np.clip(rgb, 0, 255)
    return out


def lettering(wide: float, high: float, lines, px: int = 420, back=None) -> np.ndarray:
    """A sheet of lettering, ``wide`` by ``high`` metres: ``lines`` of (text, size, weight, x, height of its baseline, colour, and
    where x is on it: 0 its left end, 0.5 its middle, 1 its right end). Cut out, or painted on the colour ``back``."""
    w, h = round(wide * px), round(high * px)
    cover, rgb = np.zeros((h, w), F32), np.zeros((h, w, 3), F32) + INK
    for text, size, weight, x, base, colour, hold in lines:
        f = font_data(weight)
        ink = f.paint(text, size * px)
        left = round(x * px - ink.shape[1] * hold)
        top = round(h - base * px - f.line_ascent * size * px / f.upm - 2)
        x0, y0 = max(0, left), max(0, top)
        part = ink[y0 - top:h - top, x0 - left:w - left]
        spot = (slice(y0, y0 + part.shape[0]), slice(x0, x0 + part.shape[1]))
        rgb[spot] = np.where(part[..., None] > 0.02, np.asarray(colour, F32), rgb[spot])
        cover[spot] = np.maximum(cover[spot], part)
    if back is not None:
        return _rgba(rgb * cover[..., None] + np.asarray(back, F32) * (1 - cover[..., None]))
    return np.dstack([rgb, cover * 255]).astype(np.uint8)


def slab(w: float, h: float, r: float, depth: float, bevel: float = 0.0):
    """A board with round corners, standing on its middle and facing +z, its back at z = 0."""
    a = np.linspace(0, math.pi / 2, 8)
    pts = [(sx * (w / 2 - r) + r * math.cos(t + q), sy * (h / 2 - r) + r * math.sin(t + q))
           for q, (sx, sy) in zip((0, math.pi / 2, math.pi, 1.5 * math.pi), ((1, 1), (-1, 1), (-1, -1), (1, -1)), strict=True) for t in a]
    return mesh.merge(mesh.extrude(pts, depth, bevel))


def _card(w: float, h: float):
    x, y = w / 2, h / 2
    return mesh.MeshData(F32([(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)]), F32([(0, 0, 1)] * 4), F32([(0, 1), (1, 1), (1, 0), (0, 0)]), np.uint32([0, 1, 2, 0, 2, 3]))
