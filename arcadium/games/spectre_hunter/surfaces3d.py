"""Spectre Hunter's surfaces: seamless stone, wood, slate, grass, wallpaper and mist, painted with numpy.

Each returns a pale grey picture (the material's base colour tints it, so every stage can share it) and a height
field for its normal map. ``Surfaces`` paints each pair the first time a stage asks for it, on whatever thread that
is, and it goes up to the GPU when it is first drawn.
"""

from __future__ import annotations

import math
import threading

import numpy as np

from ...engine import procedural, textures

SIZE = 512
# metres of world each texture covers, across and down
SPAN = {"masonry": 2.0, "cobble": 2.0, "planks": 2.0, "slate": 2.0, "plaster": 4.0, "turf": 4.0, "flags": 4.0,
        "marble": 4.0, "damask": 2.0, "earth": 4.0, "bark": 1.0, "cloth": 1.0}


def _grid(n: int = SIZE):
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / n
    return x, y


def _noise(cells: int, octaves: int = 4, seed: int = 0, n: int = SIZE) -> np.ndarray:
    return procedural.fbm(n, n, cells=cells, octaves=octaves, seed=seed)


def _courses(rows: int, cols: int, gap: float, seed: int, jitter: float = 0.0):
    """Stones laid in courses, every other one shifted by half: (distance in from each stone's edge 0..1,
    a random tone per stone)."""
    rng = np.random.default_rng(seed)
    x, y = _grid()
    wob = (_noise(8, 3, seed + 40) - 0.5) * jitter
    fy = (y + wob * 0.5) * rows
    row = np.floor(fy).astype(int)
    fx = (x + wob) * cols + (row % 2) * 0.5
    col = np.floor(fx).astype(int)
    u, v = fx - col, fy - row
    aspect = rows / cols                                    # stones are wider than tall
    edge = np.minimum(np.minimum(u, 1 - u) * aspect, np.minimum(v, 1 - v)) / gap
    tone = rng.random((rows, cols))[row % rows, col % cols]
    return np.clip(edge, 0.0, 1.0), tone


def masonry():
    """Dressed stone in courses a third of a metre high, chipped and uneven."""
    edge, tone = _courses(6, 4, 0.09, 3, jitter=0.012)
    grain, wear = _noise(24, 4, 5), _noise(5, 4, 9)
    shade = (0.62 + 0.34 * tone) * (0.8 + 0.3 * grain) * (0.86 + 0.24 * wear)
    shade = shade * (0.34 + 0.66 * edge)
    return shade, edge ** 0.6 * (0.7 + 0.18 * tone) + 0.16 * grain


def cobble():
    """Round-topped street cobbles, polished on their crowns."""
    rng = np.random.default_rng(7)
    rows, cols = 10, 8
    x, y = _grid()
    wob, wob2 = (_noise(8, 3, 47) - 0.5) * 0.035, (_noise(8, 3, 48) - 0.5) * 0.03
    fy = (y + wob) * rows
    row = np.floor(fy).astype(int)
    fx = (x + wob2) * cols + (row % 2) * 0.5
    col = np.floor(fx).astype(int)
    u, v = np.abs(fx - col - 0.5) * 2, np.abs(fy - row - 0.5) * 2
    dome = np.clip(1.06 - (u ** 3 + v ** 3), 0.0, 1.0) ** 0.5       # a pillow: flat on top, round at the edges
    tone = rng.random((rows, cols))[row % rows, col % cols]
    grain = _noise(32, 3, 12)
    shade = (0.6 + 0.36 * tone) * (0.84 + 0.22 * grain) * (0.26 + 0.74 * dome)
    return shade, dome * (0.8 + 0.2 * tone) + 0.05 * grain


def planks(boards: int = 6):
    """Old boards running across, with grain, knots and nail heads."""
    rng = np.random.default_rng(21)
    x, y = _grid()
    fy = y * boards
    row = np.floor(fy).astype(int)
    v = fy - row
    tone = rng.random(boards)[row % boards]
    ends = rng.random(boards)[row % boards]
    seam = np.minimum(np.abs((x - ends + 0.5) % 1.0 - 0.5) * 80, 1.0)       # where two boards meet end to end
    edge = np.clip(np.minimum(v, 1 - v) / 0.06, 0, 1) * np.clip(seam, 0, 1)
    warp = procedural.fbm(SIZE, SIZE, cells=3, octaves=3, seed=22)
    lines = 0.5 + 0.5 * np.sin(math.tau * (y * boards * 5 + warp * 5.0 + tone * 7))
    fine = _noise(48, 2, 23)
    shade = (0.62 + 0.3 * tone) * (0.8 + 0.16 * lines + 0.12 * fine) * (0.3 + 0.7 * edge)
    return shade, edge ** 0.5 * 0.8 + 0.1 * lines + 0.06 * fine


def slate():
    """Overlapping roof slates, each lit along its lower edge."""
    rng = np.random.default_rng(31)
    rows, cols = 8, 8
    x, y = _grid()
    row = np.floor(y * rows).astype(int)
    v = y * rows - row                                      # 0 at the top of a slate, 1 at its lower edge
    fx = x * cols + (row % 2) * 0.5
    col = np.floor(fx).astype(int)
    u = fx - col
    tone = rng.random((rows, cols))[row % rows, col % cols]
    side = np.clip(np.minimum(u, 1 - u) / 0.05, 0, 1)
    lip = np.clip((1.0 - v) / 0.07, 0, 1)
    grain = _noise(32, 3, 33)
    shade = (0.58 + 0.38 * tone) * (0.84 + 0.2 * grain) * (0.45 + 0.55 * side) * (0.5 + 0.5 * lip) * (0.78 + 0.22 * v)
    return shade, (0.25 + 0.6 * v) * side * (0.6 + 0.4 * lip) + 0.1 * tone + 0.05 * grain


def plaster():
    blot, grain = _noise(4, 5, 41), _noise(40, 3, 42)
    return 0.74 + 0.2 * blot + 0.08 * grain, 0.6 * blot + 0.3 * grain


def turf():
    """Short grass and moss with bare patches."""
    blades, clumps, bare = _noise(96, 2, 51), _noise(14, 4, 52), _noise(5, 4, 53)
    shade = (0.46 + 0.4 * blades) * (0.66 + 0.5 * clumps) * (0.8 + 0.26 * bare)
    return shade, 0.6 * blades + 0.4 * clumps


def flags():
    """Big worn flagstones."""
    edge, tone = _courses(5, 4, 0.05, 61, jitter=0.01)
    wear, grain = _noise(6, 5, 62), _noise(48, 3, 63)
    shade = (0.64 + 0.26 * tone) * (0.74 + 0.34 * wear) * (0.9 + 0.14 * grain) * (0.32 + 0.68 * edge)
    return shade, edge ** 0.5 * (0.7 + 0.15 * wear) + 0.08 * grain


def marble():
    """Pale marble slabs with drifting veins."""
    edge, tone = _courses(4, 4, 0.02, 71)
    n = _noise(4, 5, 72)
    vein = np.exp(-np.abs(np.sin(math.tau * (n * 2.2 + _noise(3, 3, 73) * 0.8))) * 9.0)
    shade = (0.86 + 0.12 * tone) * (1.0 - 0.4 * vein) * (0.4 + 0.6 * edge)
    return shade, edge * 0.9 + 0.04 * n


def damask():
    """Wallpaper: a mirrored leaf pattern between stripes."""
    x, y = _grid()
    out = np.zeros((SIZE, SIZE), np.float32)
    for shift in (0.0, 0.5):
        u = ((x * 2 + shift) % 1.0) - 0.5
        v = ((y * 2 + shift) % 1.0) - 0.5
        r, a = np.hypot(u * 1.3, v), np.arctan2(v, np.abs(u))
        petal = 0.3 + 0.1 * np.cos(a * 6) + 0.04 * np.cos(a * 14)
        out = np.maximum(out, np.clip((petal - r) * 30, 0, 1) * np.clip((r - petal * 0.42) * 30, 0, 1))
        out = np.maximum(out, np.clip((0.07 - r) * 40, 0, 1))
    stripe = np.clip((np.abs((x * 2 % 1.0) - 0.5) - 0.475) * 80, 0, 1)
    fade = _noise(4, 4, 82)
    return (0.62 + 0.3 * np.maximum(out, stripe * 0.7)) * (0.84 + 0.22 * fade), 0.5 * out


def earth():
    """Packed soil with roots and stones."""
    clods, grain, stones = _noise(10, 5, 91), _noise(48, 3, 92), _noise(18, 2, 93)
    shade = (0.5 + 0.4 * clods) * (0.8 + 0.26 * grain) + 0.34 * np.clip((stones - 0.74) * 8, 0, 1)
    return shade, 0.6 * clods + 0.2 * grain + 0.5 * np.clip((stones - 0.74) * 8, 0, 1)


def bark():
    x, y = _grid()
    warp = _noise(4, 4, 95)
    ridges = 0.5 + 0.5 * np.sin(math.tau * (x * 7 + warp * 1.6))
    fine = _noise(32, 3, 96)
    return 0.5 + 0.34 * ridges + 0.16 * fine, ridges ** 0.7 + 0.2 * fine


def cloth():
    x, y = _grid()
    weave = 0.5 + 0.25 * (np.sin(math.tau * x * 48) + np.sin(math.tau * y * 48))
    fade = _noise(5, 4, 98)
    return 0.8 + 0.08 * weave + 0.12 * fade, 0.3 * weave + 0.4 * fade


MAKERS = {"masonry": masonry, "cobble": cobble, "planks": planks, "slate": slate, "plaster": plaster, "turf": turf,
          "flags": flags, "marble": marble, "damask": damask, "earth": earth, "bark": bark, "cloth": cloth}
BUMP = {"masonry": 9.0, "cobble": 14.0, "planks": 7.0, "slate": 9.0, "plaster": 3.0, "turf": 5.0, "flags": 7.0,
        "marble": 2.5, "damask": 1.0, "earth": 6.0, "bark": 6.0, "cloth": 1.5}


def grey_rgba(shade: np.ndarray) -> np.ndarray:
    img = np.empty(shade.shape + (4,), np.uint8)
    img[..., :3] = (np.clip(shade, 0.0, 1.0) * 255).astype(np.uint8)[..., None]
    img[..., 3] = 255
    return img


# ---------------------------------------------------------------------------- soft cards (alpha pictures)
def mist_array(w: int = 512, h: int = 256, seed: int = 7) -> np.ndarray:
    """A bank of mist: white, its alpha drifting noise that fades out at the top, the bottom and the ends."""
    n = procedural.fbm(w, h, cells=5, octaves=5, seed=seed)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    v, u = y / (h - 1), x / (w - 1)
    body = np.maximum(np.sin(v * math.pi), 0.0) ** 1.3 * np.maximum(np.sin(u * math.pi), 0.0) ** 0.7
    a = np.clip(body * (0.25 + 1.0 * n) - 0.12, 0.0, 1.0)
    img = np.full((h, w, 4), 255, np.uint8)
    img[..., 3] = (a * 255).astype(np.uint8)
    return img


def shaft_array(n: int = 256) -> np.ndarray:
    """A shaft of light: soft at both sides, fading as it falls, with faint streaks along it."""
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / (n - 1)
    streaks = 0.75 + 0.25 * np.sin(x * 23.0) * np.sin(x * 9.0 + 1.0)
    a = np.maximum(np.sin(x * math.pi), 0.0) ** 1.2 * (1.0 - y) ** 1.1 * np.clip(y * 14, 0, 1) * streaks
    img = np.full((n, n, 4), 255, np.uint8)
    img[..., 3] = (np.clip(a, 0, 1) * 255).astype(np.uint8)
    return img


def halo_array(n: int = 128) -> np.ndarray:
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    r = np.hypot(x - n / 2 + 0.5, y - n / 2 + 0.5) / (n / 2)
    img = np.full((n, n, 4), 255, np.uint8)
    img[..., 3] = (np.clip(1.0 - r, 0.0, 1.0) ** 2.4 * 255).astype(np.uint8)
    return img


def puff_array(n: int = 128, seed: int = 8) -> np.ndarray:
    """A puff of smoke: a soft ball with billows eaten into it."""
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    r = np.hypot(x - n / 2 + 0.5, y - n / 2 + 0.5) / (n / 2)
    billow = procedural.fbm(n, n, cells=4, octaves=4, seed=seed)
    a = np.clip((1.0 - r) * 1.7 - 0.75 * (1.0 - billow) - 0.1, 0.0, 1.0) * np.clip((1.0 - r) * 5.0, 0.0, 1.0)
    img = np.empty((n, n, 4), np.uint8)
    img[..., :3] = (np.clip(0.62 + 0.55 * billow, 0.0, 1.0) * 255).astype(np.uint8)[..., None]
    img[..., 3] = (np.clip(a * 1.35, 0.0, 1.0) * 255).astype(np.uint8)
    return img


def streak_array(n: int = 64) -> np.ndarray:
    """A bar of light: bright down its middle, soft to both sides (across u), the same all along (v)."""
    x = np.abs(np.arange(n) + 0.5 - n / 2) / (n / 2)
    img = np.full((8, n, 4), 255, np.uint8)
    img[..., 3] = ((1.0 - x) ** 2.2 * 255).astype(np.uint8)
    return img


def moon_array(n: int = 512, seed: int = 21) -> np.ndarray:
    """The moon's face, wrapped round a sphere: pale highlands, darker seas and a scatter of craters."""
    w, h = n * 2, n
    seas = procedural.fbm(w, h, cells=4, octaves=5, seed=seed)
    tone = 0.62 + 0.38 * np.clip((seas - 0.3) * 2.6, 0.0, 1.0)
    rng = np.random.default_rng(seed)
    x = np.arange(w, dtype=np.float32)
    for _ in range(46):
        cx, cy, r = rng.uniform(0, w), rng.uniform(h * 0.15, h * 0.85), n * 0.012 * rng.uniform(0.6, 4.0) ** 1.2
        rows = slice(max(0, int(cy - 1.6 * r)), min(h, int(cy + 1.6 * r) + 2))
        dx = (x - cx + w / 2) % w - w / 2
        d = np.sqrt(dx[None, :] ** 2 + (np.arange(rows.start, rows.stop)[:, None] - cy) ** 2) / r
        tone[rows] += np.where(d < 1.6, 0.1 * np.exp(-((d - 1.0) ** 2) * 30) - 0.12 * (d < 0.9), 0.0)
    return grey_rgba(tone)


def hem_array(n: int = 256, seed: int = 4) -> np.ndarray:
    """A robe seen as cloth turning to vapour: solid at the top (v = 0), torn and clear at the hem (v = 1)."""
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / (n - 1)
    # torn strips: the hem's height varies round the robe, and must meet itself at the seam
    torn = procedural.fbm(n, n, cells=10, octaves=3, seed=seed)[n // 2]
    folds = 0.5 + 0.5 * np.sin(x * math.tau * 9 + 0.6 * np.sin(x * math.tau * 3))
    reach = 0.8 + 0.2 * torn[None, :]
    a = np.clip((reach - y) / 0.26, 0.0, 1.0)
    img = np.empty((n, n, 4), np.uint8)
    img[..., :3] = (np.clip(0.58 + 0.42 * folds, 0, 1) * 255).astype(np.uint8)[..., None]
    img[..., 3] = (a * a * (3 - 2 * a) * 255).astype(np.uint8)
    return img


CARDS = {"mist": mist_array, "shaft": shaft_array, "halo": halo_array, "puff": puff_array, "streak": streak_array, "moon": moon_array,
         "hem": hem_array}


class Surfaces:
    """The textures, painted once each and shared by every stage and figure."""

    def __init__(self, ctx):
        self.ctx = ctx
        self._lock = threading.RLock()                  # the stages being made ahead ask for them too
        self._pairs: dict = {}
        self._cards: dict = {}

    def pair(self, name: str):
        """(albedo, normal map) of a tiled surface."""
        with self._lock:
            if name not in self._pairs:
                shade, height = MAKERS[name]()
                self._pairs[name] = (
                    textures.Later(self.ctx, grey_rgba(shade), repeat=True, bleed=False, name=name),
                    textures.Later(self.ctx, textures.normal_map_from_height(height, BUMP[name]), srgb=False,
                                   repeat=True, bleed=False, name=name + "_n"))
            return self._pairs[name]

    def card(self, name: str):
        """A soft picture: mist, shaft, halo, puff, streak, moon or hem."""
        with self._lock:
            if name not in self._cards:
                self._cards[name] = textures.Later(self.ctx, CARDS[name](), bleed=False, repeat=name in ("moon", "hem"),
                                                   name=name)
            return self._cards[name]

    def paint(self) -> Surfaces:
        """Paint every one of them now."""
        for name in MAKERS:
            self.pair(name)
        for name in CARDS:
            self.card(name)
        return self

    def all(self) -> list:
        """Every texture painted so far."""
        with self._lock:
            return [*(t for pair in self._pairs.values() for t in pair), *self._cards.values()]

    def release(self) -> None:
        for t in self.all():
            t.release()
        self._pairs.clear()
        self._cards.clear()
