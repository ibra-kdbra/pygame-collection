"""The painted surfaces of Marble Garden: turf, stone, earth, water, clouds, and the country far below.

Everything is painted with noise when it is needed: there are no picture files. Nothing here uses OpenGL, so gardens
can be painted on another thread. Pictures are H x W x 4 (or x 3) uint8, top row first; repeating ones wrap round.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import procedural, textures
from ...engine.kept import kept
from ...engine.painting import cloud, cloud_picture  # noqa: F401 - part of this module's pictures
from ...engine.painting import colour as _c
from ...engine.painting import mix as _mix
from ...engine.painting import rgba as _rgba
from ...engine.painting import rough as _rough
from ...engine.painting import step as _step

F32 = np.float32


# ---------------------------------------------------------------------------- the garden's own surfaces
@kept
def turf(size: int = 512):
    """Short grass from above, as light and dark only: its colour comes from the material. (colour, normals)"""
    fine = procedural.fbm(size, size, 64, 3, 0.7, 3)
    tuft = procedural.fbm(size, size, 14, 4, 0.6, 4)
    broad = procedural.fbm(size, size, 3, 3, 0.5, 5)
    k = 0.72 + 0.26 * fine + 0.2 * (tuft - 0.5) + 0.12 * (broad - 0.5)
    return _rgba(k), textures.normal_map_from_height(fine * 0.7 + tuft * 0.3, 2.2)


@kept
def limestone(size: int = 512):
    """Pale cut stone with worn hollows and a few dark pits. (colour, normals)"""
    tone = procedural.fbm(size, size, 4, 5, 0.55, 21)
    grain = procedural.fbm(size, size, 48, 3, 0.6, 22)
    pits = _step(0.7, 0.86, procedural.fbm(size, size, 26, 2, 0.5, 23))
    stain = _step(0.5, 0.9, procedural.fbm(size, size, 5, 4, 0.6, 24))
    k = 0.8 + 0.22 * (tone - 0.5) + 0.16 * (grain - 0.5) - 0.12 * pits
    rgb = _mix(np.stack([k, k * 0.985, k * 0.955], axis=-1), np.stack([k * 0.8, k * 0.83, k * 0.72], axis=-1), stain * 0.5)
    return _rgba(rgb), textures.normal_map_from_height(0.5 * grain + 0.6 * tone - 0.7 * pits, 2.4)


@kept
def earth(size: int = 512, colours=((58, 42, 30), (112, 78, 50), (150, 112, 72)), span: float = 1.0):
    """A cut through the ground, ``span`` metres deep from its top row: dark soil with roots, then clay with stones.
    (colour, normals)"""
    y, _x = np.mgrid[0:size, 0:size] / size
    wave = procedural.fbm(size, size, 5, 4, 0.55, 31)
    grain = procedural.fbm(size, size, 40, 4, 0.65, 32)
    depth = (y + 0.1 * (wave - 0.5)) * span
    dark, mid, pale = (_c(c) for c in colours)
    rgb = _mix(np.broadcast_to(dark, (size, size, 3)), mid, _step(0.06, 0.2, depth))
    band = 0.5 + 0.5 * np.sin(depth * 38 + 6 * wave)
    rgb = _mix(rgb, pale, _step(0.22, 0.42, depth) * (0.35 + 0.5 * band))
    # pebbles: the peaks of a coarse noise
    bump = procedural.fbm(size, size, 22, 2, 0.4, 33)
    stone = _step(0.74, 0.82, bump) * _step(0.05, 0.12, depth)
    rgb = _mix(rgb, _c((176, 160, 138)), stone * 0.75)
    root = _step(0.965, 0.99, 1 - np.abs(procedural.fbm(size, size, 7, 4, 0.5, 34) * 2 - 1)) * (1 - _step(0.1, 0.34, depth))
    rgb = _mix(rgb, _c((140, 104, 66)), root * 0.7)
    rgb = rgb * (0.7 + 0.6 * grain)[..., None]
    return _rgba(rgb), textures.normal_map_from_height(0.5 * grain + 0.8 * stone * bump + 0.3 * root + 0.25 * band, 3.0)


@kept
def rock(size: int = 512, colours=((158, 140, 118), (198, 178, 150), (128, 114, 104))):
    """Layered rock under the soil, 3.5 metres from its top row to its last. (colour, normals)"""
    y, _x = np.mgrid[0:size, 0:size] / size
    wave = procedural.fbm(size, size, 3, 5, 0.55, 41)
    grain = procedural.fbm(size, size, 32, 4, 0.65, 42)
    at = y + 0.12 * (wave - 0.5)
    layer = 0.5 + 0.5 * np.sin(at * 95 + 9 * wave)
    layer = 0.5 * layer + 0.5 * (0.5 + 0.5 * np.sin(at * 41 + 2))
    low, high, deep = (_c(c) for c in colours)
    rgb = _mix(_mix(np.broadcast_to(low, (size, size, 3)), high, layer), deep, _step(0.4, 1.0, y) * 0.7)
    soil = 1 - _step(0.05, 0.13, y + 0.1 * (wave - 0.5))
    rgb = _mix(rgb, _c((116, 80, 50)), soil)
    rgb = rgb * (0.66 + 0.66 * grain)[..., None]
    return _rgba(rgb), textures.normal_map_from_height(0.6 * layer + 0.5 * grain, 4.0)


def shades(colours, seed: int = 0, wide: int = 64, root: float = 0.5, tip: float = 1.12) -> np.ndarray:
    """A chart of colours for leaves or grass: a colour of its own in each column, dark at the root (the last row) and
    light at the tip. ``colours`` is a list of (colour, how common)."""
    rng = np.random.default_rng(seed)
    names = [_c(c) for c, _n in colours]
    share = np.array([n for _c_, n in colours], np.float64)
    pick = rng.choice(len(names), wide, p=share / share.sum())
    row = np.stack([names[i] for i in pick]) * rng.uniform(0.86, 1.14, (wide, 1))
    k = np.linspace(tip, root, 16)[:, None, None]
    return _rgba(np.clip(row[None] * k, 0, 1))


def ripples(size: int = 256) -> np.ndarray:
    """The surface of quick shallow water, running along its columns: normals."""
    long = procedural.value_noise(size, size, 16, 51)
    wide = procedural.fbm(size, size, 7, 4, 0.6, 52)
    return textures.normal_map_from_height(0.4 * long + wide, 3.4)


@kept
def foam(size: int = 256) -> np.ndarray:
    """What shows the way the water runs: threads of foam, and one bright arrowhead of ripples a metre, both pointing
    up the picture. It repeats, and slides along with the current."""
    y, x = (np.mgrid[0:size, 0:size] + 0.5) / size
    a = procedural.fbm(size, size, 14, 3, 0.6, 53)
    drawn = np.stack([np.roll(a, k * 2, axis=0) for k in range(24)]).mean(axis=0)
    drawn = (drawn - drawn.mean()) / drawn.std()
    thread = np.exp(-(((drawn - 0.9) / 0.32) ** 2)) * _step(0.35, 0.7, procedural.fbm(size, size, 4, 3, 0.5, 54)) * 0.5
    wobble = 0.05 * (procedural.fbm(size, size, 9, 3, 0.55, 55) - 0.5)
    fold = np.abs(x - 0.5)
    head = np.zeros((size, size), F32)
    for at, wide, much in ((0.34, 0.032, 1.0), (0.47, 0.022, 0.6)):         # two folds of a wake
        d = y - (at + fold * 0.8 + wobble)
        head = np.maximum(head, np.exp(-((d / wide) ** 2)) * much)
    head *= _step(0.4, 0.3, fold) * (0.72 + 0.4 * procedural.fbm(size, size, 30, 2, 0.6, 56))
    return _rgba(np.ones((size, size, 3), F32), np.clip(thread + head, 0, 1))


def halo(size: int = 128) -> np.ndarray:
    """A soft round glow."""
    y, x = (np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1
    d = np.hypot(x, y)
    a = np.clip(1 - d, 0, 1)
    return _rgba(np.ones((size, size, 3), F32), 0.65 * a ** 2.2 + 0.35 * a ** 6)


def caustic(size: int = 128) -> np.ndarray:
    """The light a glass ball lets into its own shadow: its colour all over, gathered to a bright spot."""
    y, x = (np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1
    d = np.hypot(x, y)
    k = 0.34 * _step(1.0, 0.55, d) + 0.5 * np.exp(-((d / 0.34) ** 2)) + 0.5 * np.exp(-((d / 0.14) ** 2))
    return _rgba(np.ones((size, size, 3), F32), np.clip(k, 0, 1) * _step(1.0, 0.8, d))


# ---------------------------------------------------------------------------- the land below
LAND = (1024, 768)


def _sunlit(height, slope: float, light=(-0.6, -0.5, 0.62)) -> np.ndarray:
    dy, dx = np.gradient(height)
    n = np.stack([-dx * slope, -dy * slope, np.ones_like(height)], axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return np.clip(n @ np.asarray(light, F32), 0, 1)


def _patches(w, h, count, seed):
    """Fields: which patch each point is in, and how near its edge it is (0 on the edge)."""
    rng = np.random.default_rng(seed)
    py, px = rng.uniform(0, h, count), rng.uniform(0, w, count)
    y, x = np.mgrid[0:h:2, 0:w:2].astype(F32)
    y = y + 16 * (procedural.value_noise(w // 2, h // 2, 9, seed + 1) - 0.5)
    x = x + 16 * (procedural.value_noise(w // 2, h // 2, 9, seed + 2) - 0.5)
    best, second = np.full(x.shape, 1e9, F32), np.full(x.shape, 1e9, F32)
    which = np.zeros(x.shape, int)
    turn = rng.uniform(0, math.pi)
    c, s = math.cos(turn), math.sin(turn)
    reach = int(2.1 * math.sqrt(w * h / count)) + 8                  # (in half pixels) each only near itself: the two nearest are never further off
    for i in range(count):
        at = (slice(max(0, int(py[i] / 2) - reach), int(py[i] / 2) + reach), slice(max(0, int(px[i] / 2) - reach), int(px[i] / 2) + reach))
        a, b, one, two, who = x[at] - px[i], y[at] - py[i], best[at], second[at], which[at]
        d = np.maximum(np.abs(a * c + b * s), np.abs(b * c - a * s) * 1.5)
        near = d < one
        two[:] = np.where(near, one, np.minimum(two, d))
        who[near] = i
        np.minimum(one, d, out=one)
    edge = np.repeat(np.repeat(second - best, 2, axis=0), 2, axis=1)
    for _ in range(3):
        edge = (edge * 2 + np.roll(edge, 1, 0) + np.roll(edge, -1, 0) + np.roll(edge, 1, 1) + np.roll(edge, -1, 1)) / 6
    return np.repeat(np.repeat(which, 2, axis=0), 2, axis=1), edge


def _river(w, h, seed, wide):
    """How far each point is from a river winding across the land, in river widths."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:h, 0:w].astype(F32)
    t = x / w * math.tau
    path = h * (0.5 + sum(rng.uniform(0.5, 1) * a * np.sin(t * n + rng.uniform(0, math.tau)) for n, a in ((1, 0.17), (2, 0.09), (5, 0.035), (9, 0.016))))
    return np.abs(y - path) / wide


@kept
def valley(seed: int = 1) -> np.ndarray:
    """A green country of fields, copses and a river, on a clear morning."""
    w, h = LAND
    rng = np.random.default_rng(seed)
    hill = _rough(w, h, 5, 5, seed + 1)
    which, edge = _patches(w, h, 340, seed + 2)
    tones = np.array([_c(c) for c in ((108, 156, 70), (128, 174, 82), (88, 138, 66), (168, 186, 92), (204, 190, 104), (146, 176, 96), (116, 150, 88), (222, 208, 92))])
    rgb = tones[rng.choice(len(tones), 340, p=(0.2, 0.2, 0.17, 0.12, 0.08, 0.12, 0.08, 0.03))][which]
    rows = 0.5 + 0.5 * np.sin(np.mgrid[0:h, 0:w][0] * 0.6 + np.mgrid[0:h, 0:w][1] * 0.35)
    rgb = rgb * (0.95 + 0.07 * rows)[..., None]
    rgb = _mix(rgb, _c((58, 92, 48)), _step(4.2, 1.2, edge) * 0.8)
    wood = _step(0.6, 0.66, _rough(w, h, 9, 4, seed + 3))
    crowns = procedural.fbm(w, h, 110, 2, 0.6, seed + 4)
    rgb = _mix(rgb, _mix(np.broadcast_to(_c((44, 84, 42)), (h, w, 3)), _c((92, 134, 62)), crowns), wood)
    river = _river(w, h, seed + 5, 9)
    rgb = _mix(rgb, _c((214, 200, 150)), _step(1.4, 1.05, river))
    rgb = _mix(rgb, _mix(np.broadcast_to(_c((66, 128, 176)), (h, w, 3)), _c((178, 222, 238)), procedural.fbm(w, h, 6, 4, 0.5, seed + 6)), _step(1.06, 0.94, river))
    light = 0.5 + 0.8 * _sunlit(hill + 0.03 * crowns * wood, 130 * 0.62)
    return _rgba(rgb * light[..., None])


@kept
def coast(seed: int = 2) -> np.ndarray:
    """The sea at sunset with the light on it, and a dark shore."""
    w, h = LAND
    y, x = np.mgrid[0:h, 0:w].astype(F32)
    swell = _rough(w, h, 46, 4, seed + 1, gain=0.65)
    long = procedural.value_noise(w, h, 90, seed + 2) * 0.5 + procedural.value_noise(w, h, 24, seed + 3) * 0.5
    rgb = _mix(np.broadcast_to(_c((30, 58, 112)), (h, w, 3)), _c((84, 108, 164)), _rough(w, h, 3, 4, seed + 4))
    glow = np.exp(-(((x / w - 0.44) / 0.24) ** 2)) * (0.5 + 0.5 * _step(h, 0, y))
    rgb = _mix(rgb, _c((255, 146, 96)), np.clip(glow * (0.42 + 1.1 * (swell - 0.4)), 0, 1))
    glint = _step(0.6, 0.82, swell * 0.55 + long * 0.45) * glow
    rgb = rgb + glint[..., None] * _c((255, 214, 160)) * 0.9
    ground = _rough(w, h, 4, 6, seed + 5) + 0.5 * _step(0.62, 1.0, x / w) + 0.35 * _step(0.7, 1.0, y / h) - 0.12
    shore = ground - 0.74
    rgb = _mix(rgb, _c((255, 216, 200)), np.exp(-((shore / 0.012 + 1) ** 2)) * 0.7)
    dark = _mix(np.broadcast_to(_c((58, 46, 74)), (h, w, 3)), _c((178, 106, 100)), _sunlit(ground, 60) ** 1.5)
    rgb = _mix(rgb, dark, _step(-0.004, 0.004, shore))
    return _rgba(rgb)


@kept
def woods(seed: int = 3) -> np.ndarray:
    """Hills under autumn woods, a river between them, with a little mist in the hollows."""
    w, h = LAND
    hill = _rough(w, h, 4, 5, seed + 1)
    crowns = _rough(w, h, 96, 2, seed + 2, gain=0.5)
    hue = _rough(w, h, 70, 2, seed + 3) * 0.5 + _rough(w, h, 7, 3, seed + 4) * 0.5
    stops = np.array([_c(c) for c in ((52, 82, 48), (86, 104, 48), (184, 148, 46), (222, 122, 38), (190, 66, 36), (128, 42, 38))])
    rgb = np.stack([np.interp(hue, (0.1, 0.34, 0.46, 0.58, 0.74, 0.95), v) for v in stops.T], axis=-1)
    light = (0.34 + 1.0 * _sunlit(hill + 0.03 * crowns, 95)) * (0.5 + 0.9 * crowns)
    rgb = rgb * light[..., None]
    field = _step(0.62, 0.66, _rough(w, h, 8, 3, seed + 7))
    rgb = _mix(rgb, _c((206, 178, 96)) * (0.7 + 0.5 * _sunlit(hill, 95))[..., None], field * 0.85)
    river = _river(w, h, seed + 6, 10)
    rgb = _mix(rgb, _mix(np.broadcast_to(_c((60, 92, 116)), (h, w, 3)), _c((196, 206, 206)), procedural.fbm(w, h, 7, 4, 0.5, seed + 8)), _step(1.25, 0.8, river))
    mist = _step(0.4, 0.12, hill) * (0.4 + 0.6 * _rough(w, h, 6, 4, seed + 5))
    return _rgba(_mix(rgb, _c((250, 230, 204)), np.clip(mist, 0, 1) * 0.6))


@kept
def lake(seed: int = 4) -> np.ndarray:
    """A lake by moonlight, with the lamps of villages along its shore."""
    w, h = LAND
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:h, 0:w].astype(F32)
    ground = _rough(w, h, 4, 6, seed + 1)
    shore = ground - 0.52
    swell = _rough(w, h, 70, 3, seed + 2, gain=0.7)
    path = np.exp(-(((x / w - 0.36) / 0.13) ** 2)) * _step(0.45, 0.8, swell)
    water = _mix(np.broadcast_to(_c((16, 28, 66)), (h, w, 3)), _c((30, 52, 104)), swell) + path[..., None] * _c((150, 180, 230)) * 0.6
    land = _mix(np.broadcast_to(_c((10, 16, 34)), (h, w, 3)), _c((44, 66, 96)), _sunlit(ground, 80) ** 1.6)
    rgb = _mix(water, land, _step(-0.004, 0.006, shore))
    lamps = np.zeros((h, w), F32)
    near = np.argwhere((shore > 0.008) & (shore < 0.05))
    for _ in range(15):
        cy, cx = near[rng.integers(len(near))]
        spot = np.round(rng.normal((cy, cx), (13, 20), (rng.integers(16, 46), 2))).astype(int)
        for py, px in spot:
            if 2 < py < h - 3 and 2 < px < w - 3 and shore[py, px] > 0.004:
                lamps[py - 1:py + 2, px - 1:px + 2] += np.array([[0.2, 0.5, 0.2], [0.5, 1.0, 0.5], [0.2, 0.5, 0.2]]) * rng.uniform(0.4, 1.0)
    blur = lamps
    for step in (1, 2, 4, 6):
        blur = (blur + np.roll(blur, step, 0) + np.roll(blur, -step, 0) + np.roll(blur, step, 1) + np.roll(blur, -step, 1)) / 5
    return _rgba(rgb + np.clip(lamps, 0, 1)[..., None] * _c((255, 206, 130)) + np.clip(blur * 2.6, 0, 1)[..., None] * _c((255, 150, 70)) * 0.8)


@kept
def peaks(seed: int = 5) -> np.ndarray:
    """Snowy mountains under green light."""
    w, h = LAND
    high = _rough(w, h, 4, 7, seed + 1, ridged=True) * 0.8 + _rough(w, h, 3, 3, seed + 2) * 0.4
    light = _sunlit(high, 95)
    snow = _step(0.3, 0.52, high + 0.1 * procedural.fbm(w, h, 40, 3, 0.6, seed + 3))
    cold = _mix(np.broadcast_to(_c((34, 48, 104)), (h, w, 3)), _c((196, 214, 244)), light ** 1.3)
    wood = _mix(np.broadcast_to(_c((8, 22, 40)), (h, w, 3)), _c((34, 70, 84)), light * procedural.fbm(w, h, 110, 2, 0.6, seed + 4))
    rgb = _mix(wood, cold, snow)
    ice = _step(1.1, 0.9, _river(w, h, seed + 7, 12))
    rgb = _mix(rgb, _c((110, 186, 192)), ice * 0.8)
    # the lights in the sky, lying on the snow in long bands
    y, x = np.mgrid[0:h, 0:w].astype(F32) / w
    band = 0.5 + 0.5 * np.sin((x * 0.8 + y * 1.5) * 11 + 3 * _rough(w, h, 2, 3, seed + 5))
    green, violet = _step(0.55, 1.0, band), _step(0.55, 1.0, 1 - band)
    glow = green[..., None] * _c((60, 255, 170)) + violet[..., None] * _c((170, 90, 255)) * 0.8
    return _rgba(rgb * 0.82 + glow * (0.08 + 0.36 * light)[..., None])
