"""The painted surfaces of Paddle Duel: lacquer with inlays of brass, veneer, parquet, marble, carpet, and a city at night.

Everything is painted when it is needed: there are no picture files. Nothing here uses OpenGL, so it can be painted on another
thread. Pictures are H x W x 4 uint8, top row first. The table's tops are drawn in metres, so every line lies where the rules say.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import procedural, textures
from ...engine.painting import colour, in_strips, mix, rgba, rough, step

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
    slow = procedural.fbm(w, h, 1, 2, seed=seed + 1)
    years = (v * rings + slow * rings * wild) % 1.0
    band = np.where(years < 0.86, (years / 0.86) ** 2.6, (1 - years) / 0.14)                       # slow growth, then the dark edge of a year
    streaks = lambda cells, long, n: np.repeat(procedural.value_noise(max(w // long, 8), h, cells, seed + n), long, axis=1)[:h, :w]  # noqa: E731
    fibre = 0.55 * streaks(4, 64, 2) + 0.45 * streaks(8, 16, 3)
    fibre = np.clip((fibre - 0.5) * 1.9 + 0.5, 0, 1)
    pores = step(0.80, 0.93, streaks(16, 8, 4)) * (0.35 + 0.65 * band)                              # short dark strokes, thicker where the year ends
    cloud = procedural.fbm(w, h, 3, 3, seed=seed + 5)                                               # (and it shimmers, as the fibres lie this way and that)
    k = 0.16 + 0.40 * band + 0.34 * fibre + 0.24 * (cloud - 0.5)
    c = mix(colour(light) * np.ones((h, w, 3), F32), colour(dark), np.clip(k, 0, 1))
    return c * (1 - 0.45 * pores)[..., None]


def burl(dark, light, w: int, h: int, seed: int = 0, eyes: int = 46) -> np.ndarray:
    """The figured wood of a root: fine lines that flow round a great many eyes. It doesn't repeat."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:h, 0:w].astype(F32) / w
    field = rough(w, h, 3, 3, seed + 1) * 3.2 + rough(w, h, 11, 3, seed + 2) * 0.62
    dark_eye = np.zeros((h, w), F32)
    for ex, ey, r in zip(rng.random(eyes), rng.random(eyes) * h / w, rng.uniform(0.010, 0.034, eyes), strict=True):
        i, j = (slice(max(0, int((e - 3 * r) * w)), max(0, int((e + 3 * r) * w))) for e in (ey, ex))
        far = np.hypot(x[i, j] - ex, y[i, j] - ey) / r
        field[i, j] += 0.95 * np.exp(-far ** 2)
        dark_eye[i, j] = np.maximum(dark_eye[i, j], np.exp(-(far * 3.4) ** 2))
    lines = 0.5 + 0.5 * np.sin(field * 13 * math.tau)
    hair = 0.5 + 0.5 * np.sin((field * 41 + rough(w, h, 40, 2, seed + 4) * 1.6) * math.tau)
    cloud = rough(w, h, 6, 4, seed + 5)
    k = np.clip(0.10 + 0.80 * cloud + 0.20 * (lines - 0.5) + 0.16 * (hair - 0.5) - 0.55 * dark_eye, 0, 1)
    return mix(colour(dark) * np.ones((h, w, 3), F32), colour(light), k)


def guilloche(px: int = 256, waves: int = 9):
    """Lines a lathe has cut into metal, for clear enamel to lie on: (how bright each is, how high it stands), 0-1. It repeats."""
    y, x = np.mgrid[0:px, 0:px].astype(F32) / px
    k = 0.5 + 0.5 * np.sin((y * waves * 2 + 0.55 * np.sin(x * math.tau * waves)) * math.tau)
    m = 0.5 + 0.5 * np.sin((y * waves * 2 - 0.55 * np.sin(x * math.tau * waves)) * math.tau)
    up = np.maximum(k, m)
    return 0.55 + 0.45 * up, up


def matched(sheet: np.ndarray) -> np.ndarray:
    """Four leaves cut from one piece of wood and opened like a book: each is its neighbour's mirror image."""
    half = np.concatenate([sheet, sheet[:, ::-1]], axis=1)
    return np.concatenate([half, half[::-1]], axis=0)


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
    lines = 0.5 + 0.5 * np.sin((g * 11 + side * 3.2) * math.tau)
    c = mix(colour(dark) * np.ones((px, px, 3), F32), colour(light), np.clip(0.25 + 0.5 * tone + 0.3 * (lines - 0.5) * (0.4 + tone), 0, 1))
    gap = np.minimum(np.minimum(side, 1 - side), np.minimum(along, n - along))
    joint = step(0.0, 0.035, gap)
    return c * (0.35 + 0.65 * joint)[..., None], np.clip(0.24 + 0.4 * (1 - joint) + 0.14 * tone + 0.10 * (1 - lines), 0, 1)


# ---------------------------------------------------------------------------- stone and cloth
def marble(base, vein, w: int, h: int, seed: int = 0, veins: float = 0.8) -> np.ndarray:
    """Polished marble: clouds in its depth, broad soft veins, and hair-fine ones that cross them. It doesn't repeat."""
    cloudy = rough(w, h, 3, 5, seed + 1)
    broad = rough(w, h, 2.2, 5, seed + 2, ridged=True)
    fine = rough(w, h, 4.5, 5, seed + 3, ridged=True)
    where = 0.25 + 0.75 * rough(w, h, 2, 2, seed + 4)
    lines = 0.42 * broad ** 4 + step(0.80, 0.98, broad) * 0.75 + step(0.84, 0.97, fine) * 0.55 * where
    ground = colour(base) * (0.70 + 0.60 * cloudy)[..., None]
    return mix(ground, colour(vein), np.clip(lines * veins, 0, 1))


def chequers(light, dark, seed: int = 0, px: int = 1024, tiles: int = 4):
    """Marble tiles, two colours by turns: (colour, how rough). It repeats."""
    y, x = np.mgrid[0:px, 0:px].astype(F32) / px * tiles
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - i, y - j
    sheets = [marble(c, v, px + 2, px + 2, seed + n) for n, (c, v) in enumerate((light, dark))]           # (at half the size they are seen at)
    dice = np.random.default_rng(seed).integers(0, px, (2, tiles, tiles))
    side = px // tiles
    stone = np.empty((px, px, 3), F32)
    for k in range(tiles * tiles):                                                # each is cut from its sheet at a place of its own
        row, column = divmod(k, tiles)
        y0, x0 = row * side + int(dice[0][row, column]), column * side + int(dice[1][row, column])
        piece = _doubled(sheets[(row + column) % 2][y0 // 2:y0 // 2 + side // 2 + 2, x0 // 2:x0 // 2 + side // 2 + 2])
        stone[row * side:(row + 1) * side, column * side:(column + 1) * side] = piece[y0 % 2:y0 % 2 + side, x0 % 2:x0 % 2 + side]
    gap = np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy))
    joint = step(0.0, 0.014, gap)
    return stone * (0.45 + 0.55 * joint)[..., None], np.clip(0.09 + 0.05 * rough(px, px, 9, 3, seed + 9) + 0.5 * (1 - joint), 0, 1)


def paving(stops, seed: int = 0, px: int = 1024):
    """A terrace of sawn stone, warmed by the sun for years: (colour, height). It repeats."""
    c, height = procedural.stone_tiles(px, px, 3, 0.02, base=stops[1], seed=seed)
    grain = procedural.fbm(px, px, 24, 5, seed=seed + 1)
    c = c[..., :3].astype(F32) / 255
    return np.clip(c * (0.82 + 0.36 * grain)[..., None], 0, 1), height


def _scales(x, y, r: float):
    """Rows of overlapping scales, as on old Japanese cloth: for each point, how far it is from the middle of the scale it lies on (0-1),
    which way, and where that middle is."""
    out = np.full(x.shape, 2.0, F32)
    way, mx, my = (np.zeros(x.shape, F32) for _ in range(3))
    row0 = np.floor(y / (r / 2)).astype(int)
    for back in (3, 2, 1, 0, -1):                                                # the row in front covers those behind it
        row = row0 + back
        cx = (np.floor(x / (2 * r) - (row % 2) * 0.5) + 0.5 + (row % 2) * 0.5) * 2 * r
        dx, dy = x - cx, y - row * r / 2
        d = np.hypot(dx, dy) / r
        inside = (d < 1) & (dy <= r * 1.0)
        out, way = np.where(inside, d, out), np.where(inside, np.arctan2(dx, dy), way)
        mx, my = np.where(inside, cx, mx), np.where(inside, row * r / 2, my)
    return out, way, mx, my


def _fan(x, y, r: float):
    return _scales(x, y, r)[:2]


def carpet(ground, figure, line, seed: int = 0, px: int = 1024, across: int = 4):
    """A carpet woven in fans, and cut along their lines: (its colour, how high its pile stands, 0-1). It repeats. ``across``: how many
    fans it is wide. They are all alike, so that one is worked out and laid out side by side."""
    one = px // across
    y, x = np.mgrid[0:one, 0:one].astype(F32) / px
    r = 0.5 / across
    d, way = _fan(x + 4, 4 - y, r)
    rays = (np.abs(((way / math.pi * 9) % 1.0) - 0.5) < 0.2) & (d > 0.3) & (d < 0.82)
    edge = np.clip((np.abs(d - 0.93) < 0.035) * 1.0 + (np.abs(d - 0.24) < 0.03) * 1.0, 0, 1)
    tuft = 0.5 + 0.5 * np.sin(x * px * math.pi / 2) * np.sin(y * px * math.pi / 2)
    carved = np.clip(np.abs(d - 0.985) / 0.03, 0, 1) * np.clip(np.abs(d - 0.80) / 0.025, 0, 1)                      # (shears have cut a groove along every line)
    c = mix(colour(ground) * np.ones((one, one, 3), F32), colour(figure), rays * 0.8)
    c = mix(c, colour(line), edge * 0.9) * (0.86 + 0.24 * np.clip(1.2 - d, 0, 1))[..., None]
    up = np.tile(carved * 0.65 + 0.13 * tuft, (across, across)) + 0.22 * np.random.default_rng(seed).random((px, px), dtype=F32)
    shade = (0.42 + 0.72 * up) * (0.86 + 0.28 * procedural.fbm(px, px, 6, 4, seed=seed + 1))
    return np.tile(c, (across, across, 1)) * shade[..., None], up


def hide(tone, seed: int = 0, px: int = 512) -> np.ndarray:
    """Leather that has been sat on for years: darker in its folds, lighter where it is worn. It repeats."""
    cloud, grain = procedural.fbm(px, px, 3, 4, seed=seed), leather(px, seed)
    return np.clip(colour(tone) * (0.74 + 0.26 * cloud + 0.20 * grain)[..., None], 0, 1)


def weave(px: int = 256, threads: int = 32) -> np.ndarray:
    """The height of cloth, thread over thread, 0-1. It repeats."""
    y, x = np.mgrid[0:px, 0:px].astype(F32) / px * threads
    over = (np.floor(x) + np.floor(y)) % 2 == 0
    across, along = np.where(over, x % 1.0, y % 1.0), np.where(over, y % 1.0, x % 1.0)
    return np.sqrt(np.clip(1 - (across * 2 - 1) ** 2, 0, 1)) * (0.55 + 0.45 * np.sin(along * math.pi))


def cloth(px: int = 512, threads: int = 56, seed: int = 5) -> np.ndarray:
    """The height of a coat: thread over thread, and the soft folds of something that is worn, 0-1. It repeats."""
    folds = procedural.fbm(px, px, 3, 3, seed=seed)
    ridge = 1.0 - np.abs(2.0 * procedural.fbm(px, px, 4, 2, seed=seed + 1) - 1.0)
    return np.clip(0.10 * weave(px, threads) + 0.55 * folds + 0.35 * ridge ** 2, 0, 1)


def leather(px: int = 512, seed: int = 0) -> np.ndarray:
    """The height of leather's grain, 0-1. It repeats."""
    return np.clip(0.6 * procedural.fbm(px, px, 28, 3, seed=seed) + 0.4 * (1 - np.abs(2 * procedural.fbm(px, px, 14, 3, seed=seed + 1) - 1)), 0, 1)


# ---------------------------------------------------------------------------- the table's tops
class _Sheet:
    """A top to lay inlays into: its points in metres, and what it is made of so far. ``part`` gives a piece of it to work on, so
    that a thin line costs what a thin line should. ``up`` is how high each point stands, in metres: a hair's breadth, but the
    ball's light shows it as it rolls by."""

    def __init__(self, base, roughness: float):
        w, h = round(TOP[0] * TOP_PX), round(TOP[1] * TOP_PX)
        self.x = ((np.arange(w, dtype=F32) + 0.5) / TOP_PX - TOP[0] / 2)[None]
        self.z = ((np.arange(h, dtype=F32) + 0.5) / TOP_PX - TOP[1] / 2)[:, None]
        self.rgb = base(w, h) if callable(base) else np.ones((h, w, 3), F32) * colour(base)
        self.metal, self.rough, self.up = np.zeros((h, w), F32), np.full((h, w), roughness, F32), np.zeros((h, w), F32)

    def part(self, x0: float, x1: float, z0: float, z1: float) -> _Sheet:
        """The piece between two places across it and two down it. What is laid into it is laid into the whole."""
        i, j = np.searchsorted(self.x[0], (x0, x1)), np.searchsorted(self.z[:, 0], (z0, z1))
        here = slice(*j), slice(*i)
        p = object.__new__(_Sheet)
        p.x, p.z = self.x[:, here[1]], self.z[here[0]]
        p.rgb, p.metal, p.rough, p.up = (getattr(self, name)[here] for name in ("rgb", "metal", "rough", "up"))
        return p

    def lay(self, mask, tone, metal: float = 0.0, roughness: float | None = None) -> None:
        """Set something into it where ``mask`` is 1. ``tone``: one colour (0-255), or a picture of it (0-1)."""
        mask = np.broadcast_to(np.asarray(mask, F32), self.metal.shape)
        here = _only(mask)
        if here is not None:                                                      # next to nothing: only what there is
            k = mask[here]
            for sheet, to in ((self.metal, metal), (self.rough, roughness)):
                if to is not None:
                    was = sheet[here]
                    sheet[here] = was + (to - was) * k
            was = self.rgb[here]
            self.rgb[here] = was + ((np.broadcast_to(tone, self.rgb.shape)[here] if np.ndim(tone) == 3 else colour(tone)) - was) * k[:, None]
            return
        self.rgb += ((tone if np.ndim(tone) == 3 else colour(tone)) - self.rgb) * mask[..., None]
        self.metal += (metal - self.metal) * mask
        if roughness is not None:
            self.rough += (roughness - self.rough) * mask

    @staticmethod
    def fill(d):
        """How much of each pixel lies inside, given how far outside each point is."""
        return np.clip(0.5 - d * TOP_PX, 0, 1)

    def line(self, d, wide: float, tone, metal: float = 1.0, roughness: float = 0.3, where=1.0, proud: float = 0.3) -> None:
        """A strip ``wide`` metres across wherever ``d`` is nothing, its back as round as ``proud`` says (0: flat)."""
        there = self.fill(np.abs(d) - wide / 2) * where
        self.lay(there, tone, metal, roughness)
        here = _only(np.broadcast_to(there, self.up.shape)) if proud else None
        if here is not None:
            d, where = (np.broadcast_to(v, self.up.shape)[here] for v in (d, where))
            self.up[here] += np.sqrt(np.clip(1 - (d / (wide / 2 + 0.5 / TOP_PX)) ** 2, 0, 1)) * where * (proud * wide / 2)
        elif proud:
            self.up += np.broadcast_to(np.sqrt(np.clip(1 - (d / (wide / 2 + 0.5 / TOP_PX)) ** 2, 0, 1)) * where * (proud * wide / 2), self.up.shape)

    def dot(self, x: float, z: float, r: float, tone, metal: float = 1.0, roughness: float = 0.3) -> None:
        q = self.part(x - r - 0.003, x + r + 0.003, z - r - 0.003, z + r + 0.003)
        far = np.hypot(q.x - x, q.z - z)
        q.lay(q.fill(far - r), tone, metal, roughness)
        q.up += np.sqrt(np.clip(1 - (far / r) ** 2, 0, 1)) * r * 0.35

    def flakes(self, share: float, tones, seed: int, where=1.0, roughness: float = 0.34, lean: float = 0.0010) -> None:
        """Flakes of metal strewn into the lacquer, every one lying a little differently. ``share``: how much of it they cover."""
        rng = np.random.default_rng(seed)
        h, w = self.metal.shape
        small = rng.random((h // 2 + 1, w // 2 + 1), dtype=F32)
        dice = small.repeat(2, 0).repeat(2, 1)[:h, :w]
        y, x = np.nonzero(dice < share * np.asarray(where, F32))
        which, tilt = rng.integers(0, len(tones), small.shape), rng.random(small.shape, dtype=F32)
        self.rgb[y, x] = np.stack([colour(t) for t in tones])[which[y // 2, x // 2]]
        self.metal[y, x], self.rough[y, x] = 1.0, roughness
        self.up[y, x] += tilt[y // 2, x // 2] * lean

    def pictures(self):
        """Its colour, what it is made of, and how it stands up."""
        up = np.concatenate([self.up[-1:], self.up, self.up[:1]])                   # (each row needs its neighbours)
        return in_strips(len(self.up), lambda a, b: (rgba(self.rgb[a:b]), surface(self.metal[a:b], self.rough[a:b]), textures.normal_map_from_height(up[a:b + 2], TOP_PX)[1:-1]))


def _only(mask):
    """Which pixels a mask has anything to say about, or None if there are so many that it is quicker to do them all."""
    some = np.flatnonzero(mask > 0)
    return None if len(some) * 5 >= mask.size else np.divmod(some, mask.shape[1])


def _from_half(w: int, h: int, paint) -> np.ndarray:
    """A soft picture painted at half its size, ``paint(w, h)``, and drawn out to the whole of it."""
    return _doubled(paint(w // 2 + 2, h // 2 + 2))[:h, :w]


def _doubled(small: np.ndarray) -> np.ndarray:
    """A picture at twice its size, but for its last row and column."""
    wide = np.empty((small.shape[0], small.shape[1] * 2 - 2) + small.shape[2:], F32)
    wide[:, ::2], wide[:, 1::2] = small[:, :-1], (small[:, :-1] + small[:, 1:]) / 2
    tall = np.empty((small.shape[0] * 2 - 2,) + wide.shape[1:], F32)
    tall[::2], tall[1::2] = wide[:-1], (wide[:-1] + wide[1:]) / 2
    return tall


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
        q.line(d, 0.0034, metal)
        q.line(d + 0.0085, 0.0014, metal)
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


def _band(s: _Sheet, tones, seed: int, wide: float = 0.028) -> None:
    """A border of straight-grained wood round the top, its grain running outwards."""
    halfway, near = TOP[0] / 2, TOP[1] / 2
    wood = veneer(*tones, seed, (512, 512), 16, 0.12)
    for q in (s.part(-halfway, halfway, -near, wide - near), s.part(-halfway, halfway, near - wide, near), s.part(-halfway, wide - halfway, -near, near), s.part(halfway - wide, halfway, -near, near)):
        i, j = (q.z[:, 0] * 900).astype(int) % 512, (q.x[0] * 900).astype(int) % 512
        flat = q.metal.shape[1] > q.metal.shape[0]
        grain = wood[j][:, i].swapaxes(0, 1) if flat else wood[i][:, j]
        dx, dz = halfway - np.abs(q.x), near - np.abs(q.z)
        q.lay(((dz < dx) if flat else (dx <= dz)) * 1.0, grain, 0.0, 0.4)


def _pearl(q: _Sheet, seed: int, power: float = 0.62) -> np.ndarray:
    """Mother-of-pearl: pale, with every colour in it somewhere."""
    h, w = q.metal.shape
    k = rough(w, h, 5, 3, seed) * 2.4 + rough(w, h, 22, 2, seed + 1) * 0.7
    c = np.stack([0.5 + 0.5 * np.cos((k + o) * math.tau) for o in (0.0, 0.33, 0.62)], axis=-1)
    return (np.float32((0.74, 0.78, 0.74)) + (c - 0.5) * np.float32((0.34, 0.30, 0.36))) * power


def salon_top():
    """Four leaves of walnut root, with a sun of brass, rosewood and satinwood in their middle."""
    brass, rose, satin = (232, 178, 90), (40, 11, 7), (142, 88, 40)
    s = _Sheet(lambda w, h: matched(_from_half(w // 2, (h + 1) // 2, lambda a, b: burl((34, 13, 6), (134, 70, 30), a, b, 3)))[:h, :w], 0.42)
    _band(s, ((36, 10, 6), (104, 40, 20)), 4)
    q = s.part(-0.49, 0.49, -0.49, 0.49)
    r, a = np.hypot(q.x, q.z), np.arctan2(q.z, q.x)
    turn = a / math.tau * 32
    ray = np.abs((turn % 1.0) - 0.5) * math.tau / 32 * r                          # metres from the middle of a ray
    even = np.floor(turn) % 2 == 0
    long = np.where(even, F32(0.47), F32(0.36))
    inside = q.fill(RING + 0.012 - r) * q.fill(r - long)
    lines = 0.86 + 0.14 * np.sin(ray * 2600 + rough(*q.metal.shape[::-1], 9, 2, 5) * 5)                       # (its grain runs outwards)
    blade = q.fill(ray - (0.028 - 0.026 * np.clip((r - RING) / (long - RING), 0, 1)))
    wood = np.where(even[..., None], colour(satin), colour(rose)) * lines[..., None]
    q.lay(inside * blade, wood, 0.0, 0.36)
    q.line(ray, 0.0020, brass, where=inside)
    q.line(ray - (0.028 - 0.026 * np.clip((r - RING) / (long - RING), 0, 1)), 0.0014, brass, where=inside)
    disc = q.fill(r - RING + 0.02)
    q.lay(disc, colour((46, 13, 8)) * (0.8 + 0.4 * lines - 0.3 * (r / RING))[..., None], 0.0, 0.34)
    petal = np.abs(((a / math.tau * 16) % 1.0) - 0.5) * math.tau / 16 * r
    q.lay(q.fill(np.maximum(petal - 0.017 * np.sqrt(np.clip(1 - ((r - 0.088) / 0.060) ** 2, 0, 1)), np.abs(r - 0.088) - 0.060)), colour(satin) * 0.85 * lines[..., None], 0.0, 0.34)
    q.line(petal, 0.0014, brass, where=q.fill(np.abs(r - 0.088) - 0.056))
    for sx in (-1, 1):                                                            # and a fan in every corner
        for sz in (-1, 1):
            q = s.part(*sorted((sx * 1.20, sx * 0.95)), *sorted((sz * 0.60, sz * 0.35)))
            r, b = np.hypot(q.x - sx * 1.20, q.z - sz * 0.60), np.arctan2(np.abs(q.z - sz * 0.60), np.abs(q.x - sx * 1.20))
            leaf = np.floor(b / math.tau * 28 + 0.5) % 2
            q.lay(q.fill(r - 0.24) * q.fill(0.10 - r), np.where(leaf[..., None] > 0, colour(satin), colour(rose)), 0.0, 0.36)
            for k in (0.10, 0.17, 0.24):
                q.line(r - k, 0.0028, brass)
            q.line(np.abs(((b / math.tau * 28) % 1.0) - 0.5) * math.tau / 28 * r, 0.0018, brass, where=q.fill(r - 0.24) * q.fill(0.10 - r))
    _court(s, (238, 186, 98), (190, 142, 70))
    return s.pictures()


def garden_top():
    """Bottle-green lacquer, scaled like a fish: gold dust in every scale, and a flower of mother-of-pearl."""
    s = _Sheet((7, 44, 34), 0.40)
    h, w = s.metal.shape
    n = 82                                                                        # pixels from the middle of a scale to its edge: a whole number, so that one tile will do
    y, x = np.mgrid[0:n, 0:2 * n].astype(F32) / n
    d, _way, mx, my = _scales(x + 8, 8 - y, 1.0)
    down, over = h // n + 1, w // (2 * n) + 1
    dice = np.random.default_rng(6).random((down + 6, 2 * over + 6), dtype=F32)
    i = np.round((8 - my) * 2).astype(int)[None, :, None] + 2 * np.arange(down)[:, None, None, None].transpose(0, 2, 1, 3)
    j = np.round(mx - 8).astype(int)[None] + 2 * np.arange(over)[:, None, None]
    d = np.tile(d, (down, over))[:h, :w]
    i = np.broadcast_to(np.tile(i.reshape(-1, 2 * n), (1, over)), (down * n, over * 2 * n))[:h, :w]
    j = np.tile(np.concatenate(list(j), axis=1), (down, 1))[:h, :w]
    tone = dice[i % dice.shape[0], j % dice.shape[1]]                             # every scale has a green of its own
    s.lay(step(0.15, 1.0, d) * (0.45 + 0.4 * tone), (22, 104, 74))
    s.lay(step(0.5, 0.0, d) * 0.5, (4, 26, 22))
    s.up += (np.sqrt(np.clip(1.02 - d * d, 0, 1)) * 0.0042)                       # each a little domed, so that they catch the light one by one
    s.flakes(0.36, ((176, 140, 66), (206, 170, 92), (136, 112, 56)), 7, step(0.52, 1.0, d) ** 2.6 * (0.35 + 0.65 * tone), 0.40)
    s.line((d - 0.965) * 0.09, 0.0018, (164, 142, 80), 0.9, 0.34, where=0.75)
    s.line((d - 0.52) * 0.09, 0.0012, (120, 150, 96), 0.7, 0.34, where=0.5)
    q = s.part(-RING, RING, -RING, RING)
    r, a = np.hypot(q.x, q.z), np.arctan2(q.z, q.x)
    disc = q.fill(r - RING + 0.02)
    q.lay(disc, (5, 28, 24), 0.0, 0.34)
    q.up *= 1 - disc
    for count, middle, long, wide, half, dark in ((12, 0.108, 0.052, 0.024, 0.5, 0.62), (12, 0.080, 0.058, 0.021, 0.0, 1.0)):              # a flower: twelve petals over twelve more
        petal = np.abs(((a / math.tau * count + half) % 1.0) - 0.5) * math.tau / count * r
        round_ = np.sqrt(np.clip(1 - ((r - middle) / long) ** 2, 0, 1))
        leaf = np.maximum(petal - wide * round_, np.abs(r - middle) - long)
        there = q.fill(leaf)
        q.lay(there, _pearl(q, 31 + count, 0.72 * dark) * (0.72 + 0.28 * np.clip(petal / 0.018, 0, 1))[..., None], 0.35, 0.24)
        q.up += there * np.sqrt(np.clip(1 - (petal / (wide * round_ + 1e-4)) ** 2, 0, 1)) * 0.004
        q.line(leaf, 0.0020, (226, 190, 104))
        q.line(petal, 0.0011, (196, 170, 104), where=q.fill(np.abs(r - middle) - long * 0.7))
    s.dot(0.0, 0.0, 0.024, (226, 190, 104))
    _court(s, (244, 214, 140), (206, 186, 126))
    return s.pictures()


def midnight_top():
    """Lacquer as blue as midnight, strewn with flakes of steel, towers of chrome with light in their windows, and a star over them."""
    s = _Sheet(lambda w, h: _from_half(w, h, lambda a, b: colour((15, 19, 44)) * (0.72 + 0.56 * rough(a, b, 3, 4, 21))[..., None]), 0.36)
    steel, blue, gold = (212, 222, 242), (96, 126, 206), (255, 206, 124)
    s.flakes(0.026, ((150, 170, 220), (210, 220, 244), (120, 140, 210)), 8, 0.55 + 0.45 * rough(s.metal.shape[1], s.metal.shape[0], 5, 3, 22), 0.30, 0.0016)
    # a skyline stands up towards the middle from behind either player: (where, how tall, half its width at the foot)
    towers = [(0.0, 0.66, 0.062), (0.128, 0.44, 0.052), (0.235, 0.56, 0.044), (0.338, 0.36, 0.048), (0.440, 0.47, 0.042), (0.535, 0.27, 0.040)]
    lit = np.random.default_rng(9).random((len(towers), 64, 200)) < 0.30
    for side in (-1, 1):
        for (at, tall, half), rooms in zip(towers, lit, strict=True):
            for z in sorted({at, -at}):
                q = s.part(*sorted((side * 1.20, side * (1.20 - tall - 0.01))), z - half - 0.004, z + half + 0.004)
                up, out = 1.20 - np.abs(q.x), np.abs(q.z - z)                      # how high up the tower, and how far from its middle
                body = np.minimum(np.minimum(np.maximum(out - half, up - tall * 0.52), np.maximum(out - half * 0.68, up - tall * 0.70)),
                                  np.maximum(out - half * 0.36, up - tall * 0.84))
                there = q.fill(body)
                shade = (0.42 + 0.58 * np.clip(up / tall, 0, 1)) * (0.72 + 0.28 * np.sign(q.z - z + 1e-6))         # lit from one side
                q.lay(there, colour((52, 68, 132)) * np.broadcast_to(shade, there.shape)[..., None], 0.55, 0.34)
                for k in (0.0, 0.34, 0.66):                                         # the lines that run up it, as far as it goes
                    q.line(out - half * k, 0.0013, blue, where=q.fill(body + 0.004) * 0.8)
                storeys, bays = np.floor(up / 0.016).astype(int), np.floor((q.z - z) / 0.0095 + 100).astype(int)   # windows: some of them lit
                on = rooms[storeys.clip(0, 63), bays.clip(0, 199)]
                pane = q.fill(np.abs((up / 0.016) % 1.0 - 0.5) * 0.016 - 0.0040) * q.fill(np.abs(((q.z - z) / 0.0095) % 1.0 - 0.5) * 0.0095 - 0.0024)
                q.lay(pane * on * q.fill(body + 0.006) * q.fill(0.03 - up), gold, 1.0, 0.36)
                q.line(body, 0.0022, steel, where=q.fill(0.004 - up))
                q.line(out, 0.0026, steel, where=q.fill(tall * 0.84 - up) * q.fill(up - tall))
    q = s.part(-RING, RING, -RING, RING)
    r, a = np.hypot(q.x, q.z), np.arctan2(q.z, q.x)
    disc = q.fill(r - RING + 0.02)
    q.lay(disc, (8, 10, 24), 0.0, 0.3)
    q.up *= 1 - disc
    _rose(q, r, a, ((16, 0.082, 0.009, (70, 90, 150)), (8, 0.112, 0.017, (92, 116, 186)), (4, 0.158, 0.021, (196, 206, 230))))
    _court(s, (222, 230, 246), (140, 156, 200))
    return s.pictures()


def _rose(q: _Sheet, r, a, points, roughness: float = 0.32, steep: float = 0.35) -> None:
    """A star of many points, each folded along its middle: one half light, the other in its shadow. ``points``: (how many, how long, how wide, what colour)."""
    for n, long, wide, tone in points:
        turn = ((a / math.tau * n + 0.5) % 1.0) - 0.5
        t = np.abs(turn) * math.tau / n
        d = np.maximum(r * np.sin(t) - wide * (1 - r / long), r - long)
        there = q.fill(d)
        q.lay(there, colour(tone) * np.where(turn > 0, 1.0, 0.42).astype(F32)[..., None], 0.9, roughness)
        q.up *= 1 - there
        q.up += there * np.clip(wide * (1 - r / long) - r * np.sin(t), 0, 1) * steep                               # a ridge along its middle


def terrace_top():
    """Navy lacquer with the sea on it, wave behind wave with silver on their crests, and a compass to sail by."""
    s = _Sheet((9, 30, 66), 0.36)
    pitch, half = 0.075, TOP[1] / 2
    shape = lambda x, k: 0.015 * np.sin(x * 23 + k * 2.1) + 0.007 * np.sin(x * 51 + k * 1.3) + 0.004 * np.sin(x * 9.7 - k)  # noqa: E731
    for k in range(-10, 11):                                                      # from the far side to the near one, each before the last
        q = s.part(-TOP[0] / 2, TOP[0] / 2, max(k * pitch - 0.03, -half), min(k * pitch + pitch + 0.03, half))
        d = q.z - k * pitch - shape(q.x, k)                                       # metres below its crest
        body = q.fill(-d)
        deep = np.clip(d / pitch, 0, 1.4)
        q.lay(body, mix(colour((24, 76, 116)) * np.ones((*q.metal.shape, 3), F32), colour((6, 22, 56)), step(0.0, 0.8, deep)), 0.0, 0.36)
        q.up += body * (np.exp(-deep * 3.0) * 0.0052 - q.up)
        for at, wide, how in ((0.013, 0.0016, 0.55), (0.024, 0.0013, 0.34), (0.036, 0.0011, 0.2)):         # lines that follow it
            q.line(d - at - 0.003 * np.sin(q.x * 34 + k * 3), wide, (96, 146, 184), 0.7, 0.34, where=how)
        q.line(d, 0.0026, (184, 200, 214), 1.0, 0.30, where=0.8)
        foam = np.exp(-((d - 0.006) / 0.005) ** 2) * np.clip(np.sin(q.x * 23 + k * 2.1 + 1.9), 0, 1) ** 2
        q.flakes(0.5, ((236, 240, 244), (200, 220, 232)), 40 + k, foam, 0.36, 0.0008)
    q = s.part(-RING, RING, -RING, RING)
    r, a = np.hypot(q.x, q.z), np.arctan2(q.z, q.x)
    disc = q.fill(r - RING + 0.02)
    q.lay(disc, (8, 20, 46), 0.0, 0.32)
    q.up *= 1 - disc
    tick = np.abs(((a / math.tau * 72 + 0.5) % 1.0) - 0.5) * math.tau / 72 * r
    q.line(tick, 0.0014, (236, 202, 136), where=q.fill(0.150 - r) * q.fill(r - 0.160))
    q.line(r - 0.150, 0.0014, (236, 202, 136))
    _rose(q, r, a, ((16, 0.088, 0.010, (92, 120, 166)), (8, 0.118, 0.019, (128, 150, 186)), (4, 0.146, 0.026, (196, 158, 92))), 0.44, 0.20)
    _court(s, (248, 214, 146), (206, 190, 152))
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
