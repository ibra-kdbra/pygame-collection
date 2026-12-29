"""The painted surfaces of Paddle Duel: lacquer with inlays of brass, veneer, parquet, marble, carpet, and a city at night.

Everything is painted when it is needed: there are no picture files. Nothing here uses OpenGL, so it can be painted on another
thread. Pictures are H x W x 4 uint8, top row first. The table's tops are drawn in metres, so every line lies where the rules say.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import procedural
from ...engine.painting import colour, mix, rgba, rough, step

F32 = np.float32
TOP = (2.8, 1.35)                                    # the table's top in metres: across, and from its far rail to the near one
TOP_PX = 912                                         # pixels to a metre of it
RING = 0.185                                         # the circle in its middle
SLOT = 1.29                                          # where the paddles run, from the middle


def surface(metal, roughness) -> np.ndarray:
    """How metallic and how rough each point is, as the picture a material wants (green: rough, blue: metal)."""
    metal, roughness = np.broadcast_arrays(np.asarray(metal, F32), np.asarray(roughness, F32))
    return rgba(np.stack([np.ones_like(metal), roughness, metal], axis=-1))


# ---------------------------------------------------------------------------- wood
def veneer(dark, light, seed: int = 0, size=(1024, 512), rings: float = 9.0, wild: float = 0.5) -> np.ndarray:
    """A sheet of wood, its grain running across the picture. It repeats both ways. ``wild``: how far its lines wander."""
    w, h = size
    v = np.arange(h, dtype=F32)[:, None] / h
    slow = procedural.fbm(w, h, 2, 3, seed=seed + 1)
    slow = slow.T if slow.shape != (h, w) else slow
    lines = (v * rings + slow * rings * wild) % 1.0
    band = np.where(lines < 0.82, lines / 0.82, (1 - lines) / 0.18)              # slow growth, then the dark edge of a year
    fibre = np.repeat(procedural.value_noise(max(w // 16, 8), h, 8, seed + 2), 16, axis=1)[:h, :w]
    fine = procedural.fbm(w, h, 64, 3, seed=seed + 3)
    k = 0.62 * (1 - band ** 2.2) + 0.2 * fibre + 0.18 * fine
    return mix(colour(dark) * np.ones((h, w, 3), F32), colour(light), 1 - np.clip(k, 0, 1))


def burl(dark, light, w: int, h: int, seed: int = 0) -> np.ndarray:
    """The figured wood of a root: eyes and swirls. It doesn't repeat."""
    a, b = rough(w, h, 5, 4, seed + 1), rough(w, h, 9, 4, seed + 2)
    swirl = 0.5 + 0.5 * np.sin((a * 9 + b * 5) * math.tau)
    eyes = rough(w, h, 24, 3, seed + 3, ridged=True)
    k = np.clip(0.55 * swirl + 0.35 * a + 0.3 * eyes - 0.15, 0, 1)
    return mix(colour(dark) * np.ones((h, w, 3), F32), colour(light), k)


def herringbone(dark, light, seed: int = 0, px: int = 1024, boards: int = 4, across: int = 2):
    """Parquet laid in a herringbone: (its colour 0-1, how rough it is). It repeats every ``2 * boards * across`` board widths."""
    n = boards
    unit = 2 * n * across
    y, x = np.mgrid[0:px, 0:px].astype(F32) / px * unit
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - i, y - j
    k = (i - j) % (2 * n)
    flat = k < n
    along = np.where(flat, k + fx, 2 * n - 1 - k + fy)                            # how far along its board a point lies
    side = np.where(flat, fy, fx)
    bi, bj = np.where(flat, i - k, i) % unit, np.where(flat, j, j - (2 * n - 1 - k)) % unit
    dice = np.random.default_rng(seed).random((3, unit, unit), dtype=F32)
    tone, slide, tilt = (d[bj, bi] for d in dice)
    grain = procedural.fbm(512, 512, 4, 4, seed=seed + 5)
    u, v = (along * 0.09 + slide * 7) % 1.0, (side * 0.45 + tilt * 5) % 1.0
    g = grain[(v * 511).astype(int), (u * 511).astype(int)]
    lines = 0.5 + 0.5 * np.sin((g * 5 + side * 2.2) * math.tau)
    c = mix(colour(dark) * np.ones((px, px, 3), F32), colour(light), np.clip(0.25 + 0.5 * tone + 0.3 * (lines - 0.5) * (0.4 + tone), 0, 1))
    gap = np.minimum(np.minimum(side, 1 - side), np.minimum(along, n - along))
    joint = step(0.0, 0.035, gap)
    return c * (0.35 + 0.65 * joint)[..., None], np.clip(0.26 + 0.3 * (1 - joint) + 0.1 * tone, 0, 1)


# ---------------------------------------------------------------------------- stone and cloth
def marble(base, vein, w: int, h: int, seed: int = 0, veins: float = 0.8) -> np.ndarray:
    """Polished marble with veins. It doesn't repeat."""
    cloudy = rough(w, h, 4, 4, seed + 1)
    lines = rough(w, h, 3, 5, seed + 2, ridged=True) ** 3 + 0.5 * rough(w, h, 7, 5, seed + 3, ridged=True) ** 4
    return mix(colour(base) * (0.9 + 0.1 * cloudy)[..., None], colour(vein), np.clip(lines * veins, 0, 1))


def chequers(light, dark, seed: int = 0, px: int = 1024, tiles: int = 4):
    """Marble tiles, two colours by turns: (colour, how rough). It repeats."""
    y, x = np.mgrid[0:px, 0:px].astype(F32) / px * tiles
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - i, y - j
    sheets = [_from_half(px * 2, px * 2, lambda a, b, c=c, v=v, n=n: marble(c, v, a, b, seed + n)) for n, (c, v) in enumerate((light, dark))]
    dice = np.random.default_rng(seed).integers(0, px, (2, tiles, tiles))
    ty, tx = (np.arange(px)[:, None] + dice[0][j, i]), (np.arange(px)[None] + dice[1][j, i])
    a, b = sheets[0][ty, tx], sheets[1][ty, tx]
    gap = np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy))
    joint = step(0.0, 0.014, gap)
    return np.where(((i + j) % 2 == 0)[..., None], a, b) * (0.45 + 0.55 * joint)[..., None], np.clip(0.16 + 0.4 * (1 - joint), 0, 1)


def paving(stops, seed: int = 0, px: int = 1024):
    """A terrace of sawn stone, warmed by the sun for years: (colour, height). It repeats."""
    c, height = procedural.stone_tiles(px, px, 3, 0.02, base=stops[1], seed=seed)
    grain = procedural.fbm(px, px, 24, 5, seed=seed + 1)
    c = c[..., :3].astype(F32) / 255
    return np.clip(c * (0.82 + 0.36 * grain)[..., None], 0, 1), height


def _fan(x, y, r: float):
    """Rows of overlapping scales, as on old Japanese cloth: for each point, how far it is from the middle of the scale it lies on (0-1)
    and which way."""
    out = np.full(x.shape, 2.0, F32)
    way = np.zeros(x.shape, F32)
    row0 = np.floor(y / (r / 2)).astype(int)
    for back in (3, 2, 1, 0, -1):                                                # the row in front covers those behind it
        row = row0 + back
        cx = (np.floor(x / (2 * r) - (row % 2) * 0.5) + 0.5 + (row % 2) * 0.5) * 2 * r
        dx, dy = x - cx, y - row * r / 2
        d = np.hypot(dx, dy) / r
        inside = (d < 1) & (dy <= r * 1.0)
        out, way = np.where(inside, d, out), np.where(inside, np.arctan2(dx, dy), way)
    return out, way


def carpet(ground, figure, line, seed: int = 0, px: int = 1024, across: int = 4) -> np.ndarray:
    """A carpet woven in fans. It repeats."""
    y, x = np.mgrid[0:px, 0:px].astype(F32) / px
    r = 0.5 / across
    d, way = _fan(x + 4, 4 - y, r)
    rays = (np.abs(((way / math.pi * 9) % 1.0) - 0.5) < 0.2) & (d > 0.3) & (d < 0.82)
    edge = np.clip((np.abs(d - 0.93) < 0.035) * 1.0 + (np.abs(d - 0.24) < 0.03) * 1.0, 0, 1)
    c = mix(colour(ground) * np.ones((px, px, 3), F32), colour(figure), rays * 0.8)
    c = mix(c, colour(line), edge * 0.9)
    pile = np.random.default_rng(seed).random((px, px), dtype=F32)
    weave = 0.9 + 0.1 * np.sin(x * px * math.pi / 2) * np.sin(y * px * math.pi / 2)
    return c * (weave * (0.78 + 0.3 * pile) * (0.9 + 0.2 * procedural.fbm(px, px, 5, 3, seed=seed + 1)))[..., None]


def leather(px: int = 512, seed: int = 0) -> np.ndarray:
    """The height of leather's grain, 0-1. It repeats."""
    return np.clip(0.6 * procedural.fbm(px, px, 28, 3, seed=seed) + 0.4 * (1 - np.abs(2 * procedural.fbm(px, px, 14, 3, seed=seed + 1) - 1)), 0, 1)


# ---------------------------------------------------------------------------- the table's tops
class _Sheet:
    """A top to lay inlays into: its points in metres, and what it is made of so far. ``part`` gives a piece of it to work on, so
    that a thin line costs what a thin line should."""

    def __init__(self, base, roughness: float):
        w, h = round(TOP[0] * TOP_PX), round(TOP[1] * TOP_PX)
        self.x = ((np.arange(w, dtype=F32) + 0.5) / TOP_PX - TOP[0] / 2)[None]
        self.z = ((np.arange(h, dtype=F32) + 0.5) / TOP_PX - TOP[1] / 2)[:, None]
        self.rgb = base(w, h) if callable(base) else np.ones((h, w, 3), F32) * colour(base)
        self.metal, self.rough = np.zeros((h, w), F32), np.full((h, w), roughness, F32)

    def part(self, x0: float, x1: float, z0: float, z1: float) -> _Sheet:
        """The piece between two places across it and two down it. What is laid into it is laid into the whole."""
        i, j = np.searchsorted(self.x[0], (x0, x1)), np.searchsorted(self.z[:, 0], (z0, z1))
        here = slice(*j), slice(*i)
        p = object.__new__(_Sheet)
        p.x, p.z, p.rgb, p.metal, p.rough = self.x[:, here[1]], self.z[here[0]], self.rgb[here], self.metal[here], self.rough[here]
        return p

    def lay(self, mask, tone, metal: float = 0.0, roughness: float | None = None) -> None:
        """Set something into it where ``mask`` is 1."""
        mask = np.broadcast_to(np.asarray(mask, F32), self.metal.shape)
        self.rgb += (colour(tone) - self.rgb) * mask[..., None]
        self.metal += (metal - self.metal) * mask
        if roughness is not None:
            self.rough += (roughness - self.rough) * mask

    @staticmethod
    def fill(d):
        """How much of each pixel lies inside, given how far outside each point is."""
        return np.clip(0.5 - d * TOP_PX, 0, 1)

    def line(self, d, wide: float, tone, metal: float = 1.0, roughness: float = 0.3, where=1.0) -> None:
        """A strip ``wide`` metres across wherever ``d`` is nothing."""
        self.lay(self.fill(np.abs(d) - wide / 2) * where, tone, metal, roughness)

    def dot(self, x: float, z: float, r: float, tone, metal: float = 1.0, roughness: float = 0.3) -> None:
        q = self.part(x - r - 0.003, x + r + 0.003, z - r - 0.003, z + r + 0.003)
        q.lay(q.fill(np.hypot(q.x - x, q.z - z) - r), tone, metal, roughness)

    def pictures(self):
        return rgba(self.rgb), surface(self.metal, self.rough)


def _from_half(w: int, h: int, paint) -> np.ndarray:
    """A soft picture painted at half its size, ``paint(w, h)``, and drawn out to the whole of it."""
    small = paint(w // 2 + 2, h // 2 + 2)
    wide = np.empty((small.shape[0], small.shape[1] * 2 - 2) + small.shape[2:], F32)
    wide[:, ::2], wide[:, 1::2] = small[:, :-1], (small[:, :-1] + small[:, 1:]) / 2
    tall = np.empty((small.shape[0] * 2 - 2,) + wide.shape[1:], F32)
    tall[::2], tall[1::2] = wide[:-1], (wide[:-1] + wide[1:]) / 2
    return tall[:h, :w]


def _court(s: _Sheet, metal, faint) -> None:
    """What every table has: the line across its middle with the circle, the slots the paddles run in, and a frame."""
    halfway, near, far = TOP[0] / 2, TOP[1] / 2, -TOP[1] / 2
    for z0, z1 in ((far, -RING), (RING, near)):
        q = s.part(-0.012, 0.012, z0, z1)
        for d in (q.x - 0.006, q.x + 0.006):
            q.line(d, 0.0035, metal)
    q = s.part(-RING - 0.01, RING + 0.01, -RING - 0.01, RING + 0.01)
    r = np.hypot(q.x, q.z)
    q.line(r - RING, 0.006, metal)
    q.line(r - RING + 0.014, 0.0025, metal)
    inset, cut = 0.030, 0.028                                                    # the frame, its corners cut in steps
    strip = inset + 2 * cut + 0.004
    for q in (s.part(-halfway, halfway, far, far + strip), s.part(-halfway, halfway, near - strip, near),
              s.part(-halfway, strip - halfway, far + strip, near - strip), s.part(halfway - strip, halfway, far + strip, near - strip)):
        dx, dz = np.abs(q.x) - (halfway - inset), np.abs(q.z) - (near - inset)
        d = np.maximum(dx, dz)
        for k in (1, 2):
            d = np.maximum(d, np.minimum(dx + cut * k, dz + cut * (3 - k)))
        q.line(d, 0.003, metal)
    for side in (-1, 1):
        q = s.part(side * SLOT - 0.013, side * SLOT + 0.013, far, near)
        q.lay(q.fill(np.abs(q.x - side * SLOT) - 0.0075), (6, 6, 8), 0.0, 0.8)
        for e in (-1, 1):
            q.line(q.x - side * SLOT - e * 0.0095, 0.003, metal)
    s.dot(0.0, 0.0, 0.009, metal, roughness=0.25)                                # where the ball is served
    for i in range(-4, 5):
        if i:
            for z in (-0.6, 0.6):
                s.dot(i * 0.28, z, 0.0035, faint)


def salon_top():
    """Walnut root with a sun of brass and rosewood in its middle."""
    brass, rose = (226, 172, 84), (30, 9, 6)
    s = _Sheet(lambda w, h: _from_half(w, h, lambda a, b: burl((40, 18, 10), (92, 46, 22), a, b, 3)), 0.17)
    q = s.part(-0.49, 0.49, -0.49, 0.49)
    r, a = np.hypot(q.x, q.z), np.arctan2(q.z, q.x)
    turn = a / math.tau * 32
    ray = np.abs((turn % 1.0) - 0.5) * math.tau / 32 * r                          # metres from the middle of a ray
    long = np.where(np.floor(turn) % 2 == 0, F32(0.47), F32(0.36))
    inside = q.fill(RING + 0.012 - r) * q.fill(r - long)
    q.lay(inside * q.fill(ray - (0.028 - 0.026 * np.clip((r - RING) / (long - RING), 0, 1))) * 0.75, rose, 0.0, 0.15)
    q.line(ray, 0.0018, brass, where=inside)
    q.lay(q.fill(r - RING + 0.02) * 0.85, (34, 10, 7), 0.0, 0.14)
    for sx in (-1, 1):                                                            # and a fan in every corner
        for sz in (-1, 1):
            q = s.part(*sorted((sx * 1.20, sx * 0.95)), *sorted((sz * 0.60, sz * 0.35)))
            r, b = np.hypot(q.x - sx * 1.20, q.z - sz * 0.60), np.arctan2(np.abs(q.z - sz * 0.60), np.abs(q.x - sx * 1.20))
            for k in (0.10, 0.17, 0.24):
                q.line(r - k, 0.0025, brass)
            q.line(np.abs(((b / math.tau * 28) % 1.0) - 0.5) * math.tau / 28 * r, 0.0016, brass, where=q.fill(r - 0.24) * q.fill(0.10 - r))
    _court(s, (232, 180, 92), (170, 124, 60))
    return s.pictures()


def garden_top():
    """Bottle-green lacquer, scaled like a fish, with ivory lines."""
    s = _Sheet((9, 50, 40), 0.15)
    h, w = s.metal.shape
    n = 82                                                                        # pixels from the middle of a scale to its edge: a whole number, so that one tile will do
    y, x = np.mgrid[0:n, 0:2 * n].astype(F32) / n
    d, _way = _fan(x + 8, 8 - y, 1.0)
    d = np.tile(d, (h // n + 1, w // (2 * n) + 1))[:h, :w]
    s.lay(step(0.2, 1.0, d) * 0.55, (20, 84, 64))
    s.line((d - 0.96) * 0.09, 0.0016, (120, 164, 120), 0.6, 0.3, where=0.55)
    s.line((d - 0.55) * 0.09, 0.0012, (84, 134, 104), 0.4, 0.3, where=0.4)
    q = s.part(-RING, RING, -RING, RING)
    r, a = np.hypot(q.x, q.z), np.arctan2(q.z, q.x)
    q.lay(q.fill(r - RING + 0.02), (6, 34, 28), 0.0, 0.14)
    petal = np.abs(((a / math.tau * 12) % 1.0) - 0.5) * math.tau / 12 * r         # a flower of twelve petals
    leaf = np.maximum(petal - 0.026 * np.sqrt(np.clip(1 - ((r - 0.085) / 0.062) ** 2, 0, 1)), np.abs(r - 0.085) - 0.062)
    q.lay(q.fill(leaf), (128, 142, 108), 0.0, 0.25)
    q.line(petal, 0.0014, (60, 84, 62), 0.6, 0.3, where=q.fill(np.abs(r - 0.085) - 0.04))
    _court(s, (240, 214, 150), (190, 180, 130))
    return s.pictures()


def midnight_top():
    """Lacquer as blue as midnight with towers of chrome, and a star over them."""
    s = _Sheet((24, 28, 54), 0.13)
    steel, blue = (206, 216, 236), (84, 112, 190)
    # a skyline stands up towards the middle from behind either player: (where, how tall, half its width at the foot)
    towers = [(0.0, 0.66, 0.062), (0.128, 0.44, 0.052), (0.235, 0.56, 0.044), (0.338, 0.36, 0.048), (0.440, 0.47, 0.042), (0.535, 0.27, 0.040)]
    for side in (-1, 1):
        for at, tall, half in towers:
            for z in sorted({at, -at}):
                q = s.part(*sorted((side * 1.20, side * (1.20 - tall - 0.01))), z - half - 0.004, z + half + 0.004)
                up, out = 1.20 - np.abs(q.x), np.abs(q.z - z)                      # how high up the tower, and how far from its middle
                body = np.minimum(np.minimum(np.maximum(out - half, up - tall * 0.52), np.maximum(out - half * 0.68, up - tall * 0.70)),
                                  np.maximum(out - half * 0.36, up - tall * 0.84))
                q.lay(q.fill(body) * (0.35 + 0.65 * np.clip(up / tall, 0, 1)), (44, 58, 112), 0.2, 0.18)
                for k in (0.0, 0.34, 0.66):                                         # the lines that run up it, as far as it goes
                    q.line(out - half * k, 0.0012, blue, where=q.fill(body + 0.004) * 0.8)
                q.line(body, 0.0020, steel, where=q.fill(0.004 - up))
                q.line(out, 0.0024, steel, where=q.fill(tall * 0.84 - up) * q.fill(up - tall))
    q = s.part(-RING, RING, -RING, RING)
    r, a = np.hypot(q.x, q.z), np.arctan2(q.z, q.x)
    q.lay(q.fill(r - RING + 0.02), (10, 12, 26), 0.0, 0.1)
    for n, long, wide, tone in ((8, 0.095, 0.016, (52, 70, 124)), (4, 0.158, 0.020, (128, 138, 162))):
        t = np.abs(((a / math.tau * n + 0.5) % 1.0) - 0.5) * math.tau / n
        q.lay(q.fill(np.maximum(r * np.sin(t) - wide * (1 - r / long), r - long)), tone, 1.0, 0.25)
    _court(s, (220, 228, 244), (120, 136, 180))
    return s.pictures()


def terrace_top():
    """Navy lacquer with the sea's waves, and a compass to sail by."""
    s = _Sheet((16, 50, 92), 0.14)
    for k in range(-9, 10):
        q = s.part(-TOP[0] / 2, TOP[0] / 2, k * 0.075 - 0.024, k * 0.075 + 0.024)
        d = q.z - k * 0.075 - 0.013 * np.sin(q.x * 26 + k * 2.1) - 0.006 * np.sin(q.x * 61 + k)
        q.line(d, 0.0019, (120, 172, 210), 0.5, 0.3, where=0.7)
    q = s.part(-RING, RING, -RING, RING)
    r, a = np.hypot(q.x, q.z), np.arctan2(q.z, q.x)
    q.lay(q.fill(r - RING + 0.02), (9, 26, 56), 0.0, 0.14)
    for n, long, tone in ((8, 0.10, (64, 84, 122)), (4, 0.155, (150, 138, 112))):
        t = np.abs(((a / math.tau * n + 0.5) % 1.0) - 0.5) * math.tau / n
        q.lay(q.fill(np.maximum(r * np.sin(t) - 0.024 * (1 - r / long), r - long)), tone, 0.8, 0.3)
    _court(s, (246, 214, 150), (190, 180, 150))
    return s.pictures()


TOPS = {"salon": salon_top, "garden": garden_top, "midnight": midnight_top, "terrace": terrace_top}


# ---------------------------------------------------------------------------- out of the window
def city(seed: int = 0, px: int = 512, floors: int = 32, bays: int = 16):
    """The side of an office tower at night: (its stone, the light in its windows). It repeats."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:px, 0:px].astype(F32) / px
    i, j = np.floor(x * bays).astype(int), np.floor(y * floors).astype(int)
    fx, fy = x * bays - i, y * floors - j
    pane = (np.abs(fx - 0.5) < 0.29) & (np.abs(fy - 0.5) < 0.31)
    on = rng.random((floors, bays)) < 0.33
    on |= rng.random((floors, 1)) < 0.10                                          # now and then a whole floor works late
    warm = np.array(((1.0, 0.74, 0.42), (1.0, 0.86, 0.62), (0.80, 0.90, 1.0)), F32)[rng.integers(0, 3, (floors, bays))]
    power = rng.uniform(0.35, 1.0, (floors, bays)).astype(F32) * on
    light = warm[j, i] * (power[j, i] * pane)[..., None]
    stone = np.where(pane, 0.05, 0.16 + 0.05 * (np.abs(fx - 0.5) > 0.42))
    return rgba(stone[..., None] * np.array((0.8, 0.86, 1.1), F32)), rgba(light)


def ripples(px: int = 512, seed: int = 0) -> np.ndarray:
    """The height of a calm sea, 0-1. It repeats."""
    return 0.6 * procedural.fbm(px, px, 8, 4, seed=seed) + 0.4 * (1 - np.abs(2 * procedural.fbm(px, px, 12, 4, seed=seed + 7) - 1))


def tabby(px: int = 256, seed: int = 0) -> np.ndarray:
    """A ginger cat's coat: stripes round the body, which runs across the picture."""
    y, x = np.mgrid[0:px, 0:px].astype(F32) / px
    wob = procedural.fbm(px, px, 4, 4, seed=seed)
    k = step(0.35, 0.75, 0.5 + 0.5 * np.sin((x * 9 + wob * 1.6) * math.tau))
    fur = procedural.fbm(px, px, 48, 2, seed=seed + 1)
    return mix(colour((244, 170, 92)) * np.ones((px, px, 3), F32), colour((186, 92, 34)), k * 0.8) * (0.8 + 0.4 * fur)[..., None]
