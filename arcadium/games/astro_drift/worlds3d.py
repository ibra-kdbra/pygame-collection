"""The worlds under Astro Drift's field, painted with numbers.

Every picture is worked out on the ball itself, from noise in space, so it has no seam and no pinched poles. ``paint`` gives
(colour, light it gives off itself or None) as pictures to lay round a ``mesh.sphere``. Nothing here uses OpenGL, so a world can be
painted on another thread while the last one is still being played.
"""

from __future__ import annotations

import functools
import math
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ...engine import painting as pt
from ...engine.procedural import noise3

F32 = np.float32


@functools.lru_cache(maxsize=1)
def ball(w: int, h: int) -> np.ndarray:
    """The point of the unit ball that each pixel is laid on."""
    th = (np.arange(h, dtype=F32) + 0.5)[:, None] / h * F32(math.pi)
    ph = (np.arange(w, dtype=F32) + 0.5)[None] / w * F32(math.tau)
    out = np.stack([np.sin(th) * np.cos(ph), np.broadcast_to(np.cos(th), (h, w)), -np.sin(th) * np.sin(ph)], axis=-1).astype(F32)
    out.setflags(write=False)
    return out


def point(lon: float, lat: float) -> np.ndarray:
    """Degrees east and north as a point of the unit ball."""
    a, b = math.radians(lon), math.radians(lat)
    return np.array((math.cos(b) * math.cos(a), math.sin(b), -math.cos(b) * math.sin(a)), F32)


def _ramp(v, stops) -> np.ndarray:
    ts = np.array([t for t, _c in stops], F32)
    cs = np.array([c for _t, c in stops], F32) / 255
    return np.stack([np.interp(v, ts, cs[:, k]) for k in range(3)], axis=-1).astype(F32)


def giant(q, stops, seed: int, bands: float = 9.0, wild: float = 1.0, storms=()) -> np.ndarray:
    """A ball of gas: belts of cloud, torn where they rub against each other, with storms rolling between them.
    ``storms``: (degrees east, north, size in radians, colour)."""
    q = q.copy()
    marks = []
    for lon, lat, wide, colour in storms:                    # the belts are wound round each storm
        c = point(lon, lat)
        east = np.array((c[2], 0.0, -c[0]), F32) / max(math.hypot(c[0], c[2]), 1e-3)
        north = np.cross(c, east) * -1
        u, v = q @ east, (q @ north)
        d2 = np.where(q @ c > 0, ((u / 1.55) ** 2 + v ** 2) / wide ** 2, 99).astype(F32)       # (not on the far side as well)
        near = np.exp(-d2 * 0.75)
        turn = near * 3.6
        ca, sa = np.cos(turn), np.sin(turn)
        q += ((u * ca - v * 1.55 * sa) - u)[..., None] * east + ((u / 1.55 * sa + v * ca) - v)[..., None] * north
        marks.append((d2, near, colour))
    slow = noise3(q * np.array((1.6, 5.0, 1.6), F32), 3, seed=seed) - 0.5
    curl = noise3(q * np.array((5.0, 15.0, 5.0), F32) + slow[..., None] * 2.5, 4, 0.6, seed=seed + 1) - 0.5
    rng = np.random.default_rng(seed)
    n = int(bands * 4)
    table = np.interp(np.linspace(0, n - 1, 512), np.arange(n), rng.random(n))
    lat = np.clip(q[..., 1] + wild * (0.075 * slow + 0.055 * curl), -1, 1)
    belt = np.interp((lat + 1) / 2, np.linspace(0, 1, 512), table).astype(F32)
    streak = noise3(q * np.array((4.0, 60.0, 4.0), F32) + curl[..., None] * 3, 2, seed=seed + 2) - 0.5
    tone = np.clip(0.12 + 0.76 * belt + 0.40 * curl + 0.30 * streak, 0, 1)
    out = _ramp(tone, stops)
    for d2, near, colour in marks:
        eye = np.clip(1.25 - d2 * 1.5, 0, 1)
        out = pt.mix(out, pt.colour(colour) * (0.78 + 0.5 * (curl + 0.5))[..., None], eye * 0.85)
        out *= (1 + 0.35 * np.exp(-((d2 - 1.15) / 0.3) ** 2) * (near > 0.01))[..., None]          # a bright rim of cloud round it
    pole = pt.step(0.72, 1.0, np.abs(q[..., 1]))
    return np.clip(out * (1 - 0.45 * pole)[..., None], 0, 1)


def frozen(q, stops, seed: int, crack=(150, 92, 74)) -> np.ndarray:
    """A moon under ice: smooth, cracked from side to side as often as the tide has pulled at it."""
    low = noise3(q * 1.7, 5, 0.55, seed=seed)
    fine = noise3(q * 9.0, 4, 0.6, seed=seed + 1)
    out = _ramp(np.clip(0.62 * low + 0.5 * fine - 0.05, 0, 1), stops)
    bend = np.stack([noise3(q * 1.4 + k * 7, 2, seed=seed + 5 + k) - 0.5 for k in range(3)], axis=-1)
    p = q + bend * 0.34
    rng = np.random.default_rng(seed)
    dark = np.zeros(q.shape[:-1], F32)
    for i in range(90):                                      # each crack a circle round the ball, bent, and only part of it open
        n = rng.normal(size=3).astype(F32)
        n /= np.linalg.norm(n)
        off, wide = rng.uniform(-0.8, 0.8), rng.uniform(0.0010, 0.0032) * (2.6 if i < 8 else 1.0)
        d = np.abs(p @ n - F32(off))
        k = np.clip(1.6 - d / wide, 0, 1)
        if i < 8:
            k -= 0.55 * np.clip(1.6 - d / (wide * 0.38), 0, 1)             # the old ones are double, with a pale ridge between
        side = np.array((n[1], n[2], n[0]), F32)
        k *= pt.step(0.0, 0.35, np.sin((q @ side) * rng.uniform(2, 5) + rng.uniform(0, 6)) + 0.45)
        dark = np.maximum(dark, k * rng.uniform(0.25, 0.85))
    out = pt.mix(out, pt.colour(crack), dark * 0.62)
    blocks = noise3(q * 22.0, 3, 0.7, seed=seed + 3)         # and rubble where it broke and froze again
    out *= (1 - 0.20 * pt.step(0.45, 0.7, blocks) * pt.step(0.45, 0.65, low))[..., None]
    return np.clip(out, 0, 1)


def molten(q, stops, seed: int) -> tuple:
    """A moon of black rock, afloat on what is under it: (colour, glow)."""
    bend = np.stack([noise3(q * 3.1 + k * 5, 3, seed=seed + k) - 0.5 for k in range(3)], axis=-1)
    p = q + bend * 0.38
    seam = noise3(p * 2.6, 3, 0.5, seed=seed + 9, ridged=True)
    small = noise3(p * 8.5, 3, 0.55, seed=seed + 10, ridged=True)
    heat = noise3(q * 1.5, 3, seed=seed + 11)
    lake = pt.step(0.70, 0.78, noise3(q * 3.6, 4, 0.5, seed=seed + 12))
    out = _ramp(np.clip(noise3(q * 6.0, 5, 0.6, seed=seed + 13) * 1.3 - 0.15, 0, 1), stops)
    open_ = pt.step(0.66, 0.92, seam) * pt.step(0.30, 0.55, heat) + 0.6 * pt.step(0.70, 0.93, small) * pt.step(0.38, 0.60, heat) + lake * 0.8
    open_ = np.clip(open_, 0, 1)
    glow = _ramp(open_, [(0, (0, 0, 0)), (0.25, (60, 4, 0)), (0.6, (190, 26, 2)), (1, (255, 96, 14))])
    return np.clip(out * (1 - 0.7 * open_)[..., None], 0, 1), glow


def living(q, seed: int) -> tuple:
    """Home: seas, land and weather, and the lights of towns on the night side: (colour, glow)."""
    land = noise3(q * 1.55, 7, 0.55, seed=seed)
    high = noise3(q * 4.5, 5, 0.55, seed=seed + 1)
    shore = pt.step(0.505, 0.518, land)
    lat = np.abs(q[..., 1])
    sea = _ramp(pt.step(0.38, 0.51, land), [(0, (10, 44, 104)), (0.7, (16, 74, 142)), (1, (44, 134, 160))])
    wet = noise3(q * 2.3, 3, seed=seed + 2) - 0.55 * pt.step(0.15, 0.45, lat) * pt.step(0.7, 0.45, lat)
    ground = _ramp(np.clip(wet * 1.25 + 0.1 * high, 0, 1), [(0.0, (186, 158, 112)), (0.25, (140, 130, 84)), (0.42, (84, 110, 58)), (1.0, (34, 82, 46))])
    ground = pt.mix(ground, pt.colour((122, 104, 88)), pt.step(0.58, 0.8, high) * 0.7)
    out = pt.mix(sea, ground * (0.7 + 0.6 * high)[..., None], shore)
    out = pt.mix(out, np.float32((0.92, 0.95, 1.0)), pt.step(0.925, 0.965, lat + 0.16 * (high - 0.5)))
    swirl = np.stack([noise3(q * np.array((2.0, 3.6, 2.0), F32) + k * 9, 3, seed=seed + 20 + k) - 0.5 for k in range(3)], axis=-1)
    veil = noise3(q * np.array((2.6, 5.2, 2.6), F32) + swirl * 2.8, 6, 0.58, seed=seed + 30)
    cloud = pt.step(0.52, 0.72, veil)
    out = pt.mix(out, np.float32((0.95, 0.97, 1.0)), cloud * 0.92)
    towns = pt.step(0.70, 0.88, noise3(q * 120.0, 2, seed=seed + 40)) * pt.step(0.5, 0.62, noise3(q * 6.0, 2, seed=seed + 41)) * shore * (1 - cloud * 0.8)
    glow = towns[..., None] * np.float32((1.0, 0.72, 0.36))
    return np.clip(out, 0, 1), np.clip(glow, 0, 1)


def nebula(w: int, h: int, colours, seed: int, strength: float = 1.0) -> np.ndarray:
    """A cloud of gas far behind everything, on black: light only, so it is laid on by adding."""
    y, x = np.mgrid[0:h, 0:w].astype(F32)
    p = np.stack([x / w * 3.2, y / w * 3.2, np.zeros_like(x)], axis=-1)
    bend = np.stack([noise3(p * 1.3 + k * 11, 4, seed=seed + k) - 0.5 for k in range(3)], axis=-1)
    a = noise3(p * 1.1 + bend * 1.9, 6, 0.55, seed=seed + 5)
    b = noise3(p * 1.4 + bend * 2.4 + 5, 6, 0.55, seed=seed + 6)
    veins = noise3(p * 2.6 + bend * 2.6, 5, 0.55, seed=seed + 7, ridged=True)
    out = np.zeros((h, w, 3), F32)
    out += pt.step(0.46, 0.74, a)[..., None] * pt.colour(colours[0])
    out += pt.step(0.50, 0.78, b)[..., None] * pt.colour(colours[1])
    out += (pt.step(0.45, 0.85, veins) * pt.step(0.45, 0.7, a))[..., None] * pt.colour(colours[2]) * 0.6
    u, v = x / w * 2 - 1, y / h * 2 - 1
    edge = np.clip(1 - np.maximum(np.abs(u), np.abs(v)), 0, 1)
    return np.clip(out * (pt.step(0.0, 0.45, edge) * strength)[..., None], 0, 1)


def ring_picture(colour, seed: int, n: int = 1024) -> np.ndarray:
    """A ring's cross-section, from its inner edge to its outer: a thousand ringlets and a few gaps, as an n x 4 picture (0-1)."""
    x = np.linspace(0, 1, n, dtype=F32)
    line = np.stack([x * 1.0, np.zeros(n, F32), np.zeros(n, F32)], axis=-1)
    thick = 0.55 * noise3(line * 14, 3, 0.6, seed=seed) + 0.45 * noise3(line * 90, 3, 0.75, seed=seed + 1)
    thick = np.clip((thick - 0.28) * 2.1, 0.0, 1.0)
    for at, wide in ((0.10, 0.012), (0.43, 0.035), (0.71, 0.009), (0.93, 0.006)):
        thick *= pt.step(wide * 0.6, wide, np.abs(x - at))
    thick *= pt.step(0, 0.05, x) * pt.step(1, 0.97, x)
    tone = 0.62 + 0.55 * (noise3(line * 30, 3, 0.6, seed=seed + 2) - 0.5) * 2
    out = np.empty((n, 4), F32)
    out[:, :3] = np.clip(pt.colour(colour) * tone[:, None], 0, 1)
    out[:, 3] = thick
    return out


GIANT = [(0.0, (116, 58, 34)), (0.3, (178, 104, 58)), (0.55, (222, 168, 108)), (0.8, (244, 218, 170)), (1.0, (255, 244, 214))]
ICE = [(0.0, (74, 122, 146)), (0.4, (134, 176, 190)), (0.7, (196, 216, 218)), (1.0, (240, 244, 240))]
CINDER = [(0.0, (22, 18, 20)), (0.5, (62, 50, 50)), (1.0, (118, 96, 90))]
EMERALD = [(0.0, (10, 56, 62)), (0.35, (22, 108, 96)), (0.6, (70, 168, 124)), (0.82, (170, 214, 146)), (1.0, (236, 246, 196))]
WORLDS = {
    "ringed": lambda q: giant(q, GIANT, 5, bands=8, storms=((28, -17, 0.20, (196, 82, 44)), (95, -31, 0.08, (246, 226, 190)), (118, -33, 0.06, (246, 226, 190)),
                                                            (300, 22, 0.10, (170, 78, 48)), (205, -20, 0.13, (188, 84, 50)))),
    "frozen": lambda q: frozen(q, ICE, 12),
    "molten": lambda q: molten(q, CINDER, 23),
    "green": lambda q: giant(q, EMERALD, 41, bands=6, wild=2.2, storms=((52, 14, 0.24, (26, 92, 96)), (15, -12, 0.12, (214, 236, 170)), (110, 30, 0.12, (30, 96, 100)),
                                                                         (250, -20, 0.2, (26, 92, 96)))),
    "living": lambda q: living(q, 64),
}


class Stopped(Exception):
    """Nobody wants the painting any more."""


def paint(kind: str, w: int = 3072, h: int = 1536, hands: int | None = None, stop=None) -> tuple:
    """(colour, glow or None) of one of the game's worlds. Strips of it are painted at the same time, on ``hands`` threads, or as
    many as there are processors for. It ends with ``Stopped`` soon after ``stop()`` is true."""
    if kind not in WORLDS:
        raise ValueError(f"no such world: {kind!r}")
    q, paint_ = ball(w, h), WORLDS[kind]

    def strip(i: int):
        if stop is not None and stop():
            raise Stopped
        return paint_(q[i:i + 96])

    with ThreadPoolExecutor(hands or max(1, min(8, (os.cpu_count() or 2) - 1))) as pool:
        parts = list(pool.map(strip, range(0, h, 96)))
    if isinstance(parts[0], tuple):
        return tuple(np.concatenate([p[k] for p in parts]) for k in (0, 1))
    return np.concatenate(parts), None
