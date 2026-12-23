"""Cut paper for Word Rescue's pop-up book: outlines, printed inks, and pages that fold.

A page is a stack of ``Layer``s: sheets of board standing one behind another, each cut from outlines and glued up in
layers, so every shape throws a small shadow on the one behind it. Every ink of a page (a colour that shades from
top to bottom, perhaps with a printed pattern, on paper grain) is one cell of a single picture, so a whole page is
one material and a handful of draws.

Everything is made with numpy and without OpenGL, so pages can be cut ahead of time on another thread.
Units are the book's: 1 is 100 pixels of the classic window, and a page is 4.3 wide.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from ...engine import mesh, procedural, textures

CELL = 256                     # pixels of one ink in a page's picture
SPAN = 2.6                     # how much paper a cell covers across; wider shapes stretch it
BOARD = 0.035                  # how thick the card is
CARD = (246, 240, 228)         # the cut edge: white card


# ---------------------------------------------------------------------------- outlines
def ellipse(cx, cy, rx, ry=None, n: int = 40, turn: float = 0.0) -> list:
    ry = rx if ry is None else ry
    c, s = math.cos(turn), math.sin(turn)
    out = []
    for k in range(n):
        a = math.tau * k / n
        x, y = rx * math.cos(a), ry * math.sin(a)
        out.append((cx + x * c - y * s, cy + x * s + y * c))
    return out


def rrect(x, y, w, h, r: float = 0.05, n: int = 5) -> list:
    """A box from its lower left corner, with round corners."""
    r = min(r, w / 2, h / 2)
    out = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def smooth(points, steps: int = 6, closed: bool = True) -> list:
    """A curve through the points. A point with a third value (any) is a sharp corner."""
    pts = [(float(p[0]), float(p[1])) for p in points]
    sharp = [len(p) > 2 for p in points]
    n = len(pts)

    def tangent(i):
        if sharp[i % n] or (not closed and i in (0, n - 1)):
            return (0.0, 0.0)
        a, b = pts[(i - 1) % n], pts[(i + 1) % n]
        return ((b[0] - a[0]) / 2, (b[1] - a[1]) / 2)

    out = []
    for i in range(n if closed else n - 1):
        p, q = pts[i], pts[(i + 1) % n]
        s, t = tangent(i), tangent((i + 1) % n if closed else i + 1)
        if sharp[i] and sharp[(i + 1) % n]:                  # a straight side between two corners
            out.append(p)
            continue
        for k in range(steps):
            u = k / steps
            u2, u3 = u * u, u * u * u
            a, b, c, d = 2 * u3 - 3 * u2 + 1, u3 - 2 * u2 + u, 3 * u2 - 2 * u3, u3 - u2
            out.append((a * p[0] + b * s[0] + c * q[0] + d * t[0], a * p[1] + b * s[1] + c * q[1] + d * t[1]))
    if not closed:
        out.append(pts[-1])
    return out


def stroke(points, w0: float, w1: float | None = None, steps: int = 6, curve: bool = True) -> list:
    """A line with round ends, ``w0`` wide at its start and ``w1`` at its end: trunks, necks, tails, rainbows."""
    w1 = w0 if w1 is None else w1
    path = np.array(smooth(points, steps, closed=False) if curve else points, np.float64)
    d = np.gradient(path, axis=0)
    d /= np.maximum(np.sqrt((d * d).sum(axis=1, keepdims=True)), 1e-9)
    nrm = np.stack([-d[:, 1], d[:, 0]], axis=1)
    r = np.linspace(w0, w1, len(path))[:, None] / 2
    left, right = path + nrm * r, path - nrm * r

    def cap(c, rad, a0):
        return [(c[0] + rad * math.cos(a0 - math.pi * k / 6), c[1] + rad * math.sin(a0 - math.pi * k / 6)) for k in range(1, 6)]

    end = math.atan2(nrm[-1, 1], nrm[-1, 0])
    start = math.atan2(-nrm[0, 1], -nrm[0, 0])
    return [*map(tuple, left), *cap(path[-1], w1 / 2, end), *map(tuple, right[::-1]), *cap(path[0], w0 / 2, start)]


def blob(cx, cy, rx, ry, lobes: int = 9, puff: float = 0.12, seed: int = 0, n: int = 6) -> list:
    """A scalloped round: treetops, bushes, smoke, cream."""
    rng = np.random.default_rng(seed)
    off = rng.uniform(0, math.tau)
    size = rng.uniform(0.75, 1.25, lobes)
    out = []
    for k in range(lobes):
        a0 = off + math.tau * k / lobes
        for j in range(n):
            u = j / n
            a = a0 + u * math.tau / lobes
            r = 1.0 - puff + puff * 1.5 * size[k] * math.sin(math.pi * u) ** 0.7
            out.append((cx + rx * r * math.cos(a), cy + ry * r * math.sin(a)))
    return out


def cloud(cx, y, w, h, seed: int = 0, puffs: int = 5) -> list:
    """A flat-bottomed cloud ``w`` wide and about ``h`` tall, standing on ``y``."""
    rng = np.random.default_rng(seed)
    xs = np.linspace(-0.5, 0.5, puffs + 2)[1:-1]
    rad = (1 - (2 * xs) ** 2) * 0.5 + 0.35 + rng.uniform(-0.12, 0.12, puffs)
    x = np.linspace(-w / 2, w / 2, 56)
    top = np.zeros_like(x)
    for c, r in zip(xs * w, rad, strict=True):
        rx, ry = w * 0.62 / puffs * (0.8 + r), h * r
        top = np.maximum(top, ry * np.sqrt(np.clip(1 - ((x - c) / rx) ** 2, 0, 1)) + (np.abs(x - c) < rx) * h * 0.12)
    top = np.maximum(top, h * 0.1)
    return [(cx - w / 2, y), (cx + w / 2, y), *((cx + a, y + b) for a, b in zip(x[::-1], top[::-1], strict=True))]


def star(cx, cy, r, inner: float = 0.45, points: int = 5, turn: float = math.pi / 2) -> list:
    return [(cx + r * (inner if k % 2 else 1.0) * math.cos(turn + math.pi * k / points),
             cy + r * (inner if k % 2 else 1.0) * math.sin(turn + math.pi * k / points)) for k in range(2 * points)]


def ground(profile, floor: float = -0.02, steps: int = 6) -> list:
    """A hill: a smooth skyline through ``profile`` (left to right) down to the floor."""
    line = smooth(profile, steps, closed=False)
    return [(line[0][0], floor), (line[-1][0], floor), *line[::-1]]


def ridge(profile, floor: float = -0.02) -> list:
    """Straight-edged peaks through ``profile``, down to the floor."""
    return [(profile[0][0], floor), (profile[-1][0], floor), *profile[::-1]]


def grass(x0, x1, y, h, blades: int = 14, seed: int = 0, lean: float = 0.25) -> list:
    """A tuft: blades of uneven height along a base."""
    rng = np.random.default_rng(seed)
    w = (x1 - x0) / blades
    out = [(x0, y), (x1, y)]
    for k in reversed(range(blades)):
        c = x0 + (k + 0.5) * w
        edge = 1.0 - abs((k + 0.5) / blades * 2 - 1) ** 3 * 0.6
        tip = h * rng.uniform(0.55, 1.0) * edge
        out += [(c + w * 0.5, y + h * 0.08), (c + rng.uniform(-lean, lean) * h, y + tip)]
    out.append((x0, y + h * 0.08))
    return out


def move(points, dx: float = 0.0, dy: float = 0.0, k: float = 1.0, turn: float = 0.0, flip: bool = False) -> list:
    """The outline scaled, mirrored, turned about its origin, then moved."""
    c, s = math.cos(turn) * k, math.sin(turn) * k
    f = -1.0 if flip else 1.0
    return [(dx + p[0] * f * c - p[1] * s, dy + p[0] * f * s + p[1] * c) for p in points]


# ---------------------------------------------------------------------------- inks
@dataclass(frozen=True)
class Ink:
    """A printed paper: a colour at the top shading to one at the bottom, perhaps with a pattern in a third."""

    top: tuple
    bottom: tuple | None = None
    pattern: str = ""             # "", dots, stripes, bands, check, waves, scales, planks, bricks, speckle
    print: tuple = (255, 255, 255)
    size: float = 8.0             # how many of the pattern fit across a cell
    glow: float = 0.0             # light it gives off itself: lit windows, stars, a fire


@lru_cache(maxsize=1)
def _grain() -> np.ndarray:
    """The paper itself: soft clouds, fine tooth and a few long fibres (1 on average)."""
    n = CELL
    tooth = np.random.default_rng(5).normal(0, 1, (n, n)).astype(np.float32)
    tooth = (tooth + np.roll(tooth, 1, 0) + np.roll(tooth, 1, 1) + np.roll(tooth, (1, 1), (0, 1))) / 4
    soft = procedural.fbm(n, n, cells=5, octaves=4, seed=6)
    return (1.0 + 0.022 * tooth + 0.075 * (soft - 0.5)).astype(np.float32)


@lru_cache(maxsize=1)
def fibre_normals() -> np.ndarray:
    """The paper's tooth as a normal map, shared by every page."""
    n = 1024
    rng = np.random.default_rng(8)
    fine = rng.normal(0, 1, (n, n)).astype(np.float32)
    fine = (fine + np.roll(fine, 1, 0) + np.roll(fine, 1, 1) + np.roll(fine, -1, 0)) / 4
    felt = procedural.fbm(n, n, cells=60, octaves=3, seed=9)
    return textures.normal_map_from_height(0.5 + 0.09 * fine + 0.5 * (felt - 0.5), 1.4)


def _print(ink: Ink, n: int = CELL) -> np.ndarray:
    """Where the pattern's colour lies in a cell (0..1)."""
    y, x = (np.mgrid[0:n, 0:n].astype(np.float32) + 0.5) / n
    s = ink.size
    if ink.pattern == "dots":
        row = np.floor(y * s)
        u, v = (x * s + 0.5 * (row % 2)) % 1 - 0.5, (y * s) % 1 - 0.5
        return np.clip((0.23 - np.hypot(u, v)) * n / s * 0.7, 0, 1)
    if ink.pattern == "stripes":
        return np.clip((0.25 - np.abs((x * s) % 1 - 0.5)) * n / s, 0, 1)
    if ink.pattern == "bands":
        return np.clip((0.25 - np.abs((y * s) % 1 - 0.5)) * n / s, 0, 1)
    if ink.pattern == "check":
        a = np.clip((0.25 - np.abs((x * s) % 1 - 0.5)) * n / s + 0.5, 0, 1)
        b = np.clip((0.25 - np.abs((y * s) % 1 - 0.5)) * n / s + 0.5, 0, 1)
        return 0.5 * (a + b)
    if ink.pattern == "waves":
        d = np.abs((y * s + 0.18 * np.sin(x * s * math.tau * 0.5)) % 1 - 0.5)
        return np.clip((0.09 - d) * n / s, 0, 1)
    if ink.pattern == "scales":
        out = np.zeros_like(x)
        row = np.floor(y * s)
        for k in (0, 1):
            r = row - k
            u, v = (x * s + 0.5 * (r % 2)) % 1 - 0.5, y * s - r
            d = np.abs(np.hypot(u, v * 0.8) - 0.52)
            out = np.maximum(out, np.clip((0.05 - d) * n / s, 0, 1) * (v * 0.8 > 0))
        return out
    if ink.pattern == "planks":
        row = np.floor(y * s)
        v = np.abs((y * s) % 1 - 0.5)
        ends = np.abs((x * 2 + 0.37 * row) % 1 - 0.5)
        line = np.maximum(np.clip((v - 0.455) * n / s, 0, 1), np.clip((0.006 - ends) * n * 0.5, 0, 1))
        warp = procedural.fbm(n, n, cells=4, octaves=3, seed=12)
        return np.maximum(line, 0.22 * (np.sin((y * s * 5 + warp * 5 + row * 1.7) * math.tau) > 0.55))
    if ink.pattern == "bricks":
        row = np.floor(y * s)
        u, v = np.abs((x * s * 0.5 + 0.5 * (row % 2)) % 1 - 0.5), np.abs((y * s) % 1 - 0.5)
        return np.maximum(np.clip((v - 0.43) * n / s, 0, 1), np.clip((u - 0.465) * n / s * 2, 0, 1))
    if ink.pattern == "speckle":
        rng = np.random.default_rng(int(s * 10))
        out = np.zeros_like(x)
        for cx, cy, r in zip(rng.random(int(s * 6)), rng.random(int(s * 6)), rng.uniform(0.004, 0.011, int(s * 6)), strict=True):
            m = r * n + 2                                                 # only the few pixels round this speck
            at = (slice(max(0, int(cy * n - m)), int(cy * n + m) + 1), slice(max(0, int(cx * n - m)), int(cx * n + m) + 1))
            out[at] = np.maximum(out[at], np.clip((r - np.hypot(x[at] - cx, y[at] - cy)) * n, 0, 1))
        return out
    return np.zeros_like(x)


def grained(img: np.ndarray) -> np.ndarray:
    """A picture (H x W x 3) printed on the paper."""
    h, w = img.shape[:2]
    g = np.tile(_grain(), (math.ceil(h / CELL), math.ceil(w / CELL)))[:h, :w]
    return np.clip(img * g[..., None], 0, 255)


def paint_cell(ink: Ink, n: int = CELL) -> np.ndarray:
    """One ink on paper (n x n x 3, 0..255); ``n`` a multiple of CELL."""
    top, bot = np.array(ink.top, np.float32), np.array(ink.bottom or ink.top, np.float32)
    v = ((np.arange(n, dtype=np.float32) + 0.5) / n)[:, None, None]
    img = np.broadcast_to(top + (bot - top) * v, (n, n, 3)).copy()
    if ink.pattern:
        k = _print(ink, n)[..., None]
        img += (np.array(ink.print, np.float32) - img) * k
    return grained(img)


class Inks:
    """A page's papers, as the cells of one picture. ``card`` (the white of a cut edge) is always there."""

    def __init__(self, inks: dict[str, Ink]):
        self.inks = {"card": Ink(CARD), **inks}
        self.names = list(self.inks)
        self.cols = math.ceil(math.sqrt(len(self.names)))

    def paint(self) -> np.ndarray:
        n = self.cols * CELL
        img = np.full((n, n, 4), 255, np.uint8)
        for i, name in enumerate(self.names):
            r, c = divmod(i, self.cols)
            img[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL, :3] = paint_cell(self.inks[name])
        return img

    def uv(self, name: str, uv: np.ndarray, width: float) -> np.ndarray:
        """An outline's own UVs (its box) moved into an ink's cell."""
        r, c = divmod(self.names.index(name), self.cols)
        u = 0.5 + (uv[:, 0] - 0.5) * min(width / SPAN, 1.0)
        out = np.stack([u, uv[:, 1]], axis=1)
        return ((np.array([c, r]) + 0.03 + 0.94 * out) / self.cols).astype(np.float32)


# ---------------------------------------------------------------------------- pages
@dataclass
class Layer:
    """One sheet of a page: board standing at depth ``z``, folding about its foot (or hung on the back page)."""

    name: str
    z: float
    hung: bool
    data: mesh.MeshData | None = None
    glow: mesh.MeshData | None = None


class Cutter:
    """Cuts a page's layers. ``layer`` starts one; ``put`` glues an outline on it, ``lift`` above its face."""

    def __init__(self, inks: Inks):
        self.inks = inks
        self.layers: list[Layer] = []
        self._parts: list[tuple[list, list]] = []

    def layer(self, name: str, z: float, hung: bool = False) -> Cutter:
        self.layers.append(Layer(name, z, hung))
        self._parts.append(([], []))
        return self

    def put(self, outline, ink: str, lift: float = 0.0, thick: float = BOARD, edge: str = "card") -> Cutter:
        plain, lit = self._parts[-1]
        pts = np.asarray([(p[0], p[1]) for p in outline], np.float64)
        faces, side = mesh.extrude(pts, thick, min(0.008, thick * 0.35))
        width = float(np.ptp(pts[:, 0]))
        at = np.array([0.0, 0.0, lift], np.float32)
        glows = self.inks.inks[ink].glow > 0
        (lit if glows else plain).append(mesh.MeshData(faces.positions + at, faces.normals, self.inks.uv(ink, faces.uvs, width),
                                                       faces.indices, faces.tangents))
        mid = np.full((side.vertex_count, 2), 0.5, np.float32)
        plain.append(mesh.MeshData(side.positions + at, side.normals, self.inks.uv(edge, mid, 0.0), side.indices, side.tangents))
        return self

    def done(self) -> list[Layer]:
        for layer, (plain, lit) in zip(self.layers, self._parts, strict=True):
            layer.data = mesh.merge(plain) if plain else None
            layer.glow = mesh.merge(lit) if lit else None
        return self.layers
