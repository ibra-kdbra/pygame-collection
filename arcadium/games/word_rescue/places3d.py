"""The six places in Word Rescue's pop-up book, one for each kind of word, cut from paper.

A place is a printed back page, a printed floor, and layers of card standing between them. The middle stays open: the
explorer hangs there, so the scenery keeps to the sides and low down, and the sky behind the balloons is calm.

Page coordinates: x from -2.15 to 2.15 across, y up from the floor (the back page is 5.1 tall), z towards the reader
with the explorer at 0. The back page stands at z = -2.2 and the floor's front edge lies at 0.8.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ...engine import procedural
from . import paper3d as pp
from .paper3d import (Cutter, Ink, Inks, Layer, blob, cloud, ellipse, grass, grained, ground, move, ridge, rrect, smooth,
                      star, stroke)

HALF, TALL = 2.15, 5.1         # half a page's width, and the back page's height
BACK, FRONT = -2.2, 0.8        # the depths of the back page and of the floor's front edge
BACK_PX, FLOOR_PX = (1024, 1216), (1024, 716)


@dataclass(frozen=True)
class Place:
    """A page: its light, its inks and how to cut and print it."""

    name: str                       # the word list it belongs to
    title: str
    inks: dict
    cut: object                     # cut(Cutter)
    back: object                    # back() -> the back page's picture
    floor: Ink                      # the floor's paper
    lamp: tuple = (255, 214, 168)   # the desk lamp's light on this page, and how strong
    power: float = 1.0
    glow: tuple = ()                # lights inside the page: (x, y, z, colour, intensity, range)
    post: dict = field(default_factory=dict)


@dataclass
class Page:
    """A page cut and printed, ready for the GPU."""

    place: Place
    layers: list[Layer]
    picture: np.ndarray             # the inks
    back: np.ndarray
    floor: np.ndarray


def build(name: str) -> Page:
    """Cut and print a place. Uses no OpenGL, so it can run on any thread."""
    pl = PLACES[name]
    inks = Inks(pl.inks)
    c = Cutter(inks)
    pl.cut(c)
    w, h = FLOOR_PX
    floor = pp.paint_cell(pl.floor, 1024)[:h, :w]
    return Page(pl, c.done(), inks.paint(), _rgba(pl.back()), _rgba(floor))


def _rgba(img: np.ndarray) -> np.ndarray:
    out = np.full((*img.shape[:2], 4), 255, np.uint8)
    out[..., :3] = np.clip(img, 0, 255)
    return out


# ---------------------------------------------------------------------------- printing the back page
class Print:
    """A picture in page units (x -2.15..2.15, y 0..5.1), printed in flat colours like an old picture book."""

    def __init__(self, stops):
        w, h = BACK_PX
        v = np.linspace(TALL, 0.0, h)
        stops = sorted(stops)
        ys = [s[0] for s in stops]
        self.img = np.stack([np.interp(v, ys, [s[1][k] for s in stops]) for k in range(3)], axis=1)[:, None, :]
        self.img = np.broadcast_to(self.img, (h, w, 3)).astype(np.float32).copy()
        self.x, self.y = np.meshgrid(np.linspace(-HALF, HALF, w), v)
        self.x, self.y = self.x.astype(np.float32), self.y.astype(np.float32)
        self.px = w / (2 * HALF)

    def mix(self, k: np.ndarray, colour) -> Print:
        self.img += (np.array(colour, np.float32) - self.img) * np.clip(k, 0, 1)[..., None]
        return self

    def disc(self, x, y, r, colour, alpha: float = 1.0, soft: float = 0.0) -> Print:
        d = np.hypot(self.x - x, self.y - y)
        return self.mix(alpha * np.clip((r - d) * (1.0 / soft if soft else self.px), 0, 1), colour)

    def ring(self, x, y, r, width, colour, alpha: float = 1.0) -> Print:
        d = np.abs(np.hypot(self.x - x, self.y - y) - r)
        return self.mix(alpha * np.clip((width / 2 - d) * self.px, 0, 1), colour)

    def rays(self, x, y, count: int, colour, alpha: float, start: float = 0.0, end: float = 9.0) -> Print:
        a, d = np.arctan2(self.y - y, self.x - x), np.hypot(self.x - x, self.y - y)
        k = np.clip(np.cos(a * count) * d * self.px / count + 0.5, 0, 1)
        return self.mix(k * alpha * np.clip((d - start) * self.px, 0, 1) * np.clip(1 - d / end, 0, 1), colour)

    def stars(self, count: int, seed: int, colour, low: float = 1.0, big: float = 0.022) -> Print:
        rng = np.random.default_rng(seed)
        w, h = BACK_PX
        for _ in range(count):
            x, y, r = rng.uniform(-HALF, HALF), rng.uniform(low, TALL), rng.uniform(0.35, 1.0) ** 2 * big
            cx, cy = int((x + HALF) * self.px), int((TALL - y) * h / TALL)
            n = int(r * self.px) + 3
            rows, cols = slice(max(0, cy - n), min(h, cy + n)), slice(max(0, cx - n), min(w, cx + n))
            d = np.hypot(self.x[rows, cols] - x, self.y[rows, cols] - y)
            k = (np.clip((r - d) * self.px, 0, 1) * rng.uniform(0.5, 1.0))[..., None]
            self.img[rows, cols] += (np.array(colour, np.float32) - self.img[rows, cols]) * k
        return self

    def mottle(self, amount: float, seed: int = 3) -> Print:
        """Washes of colour, as if painted by hand."""
        w, h = BACK_PX
        n = procedural.fbm(1024, 1024, cells=4, octaves=4, seed=seed)
        n = np.concatenate([n, n[: h - 1024]])[:h, :w]
        self.img *= (1.0 + amount * (n - 0.5))[..., None]
        return self

    def done(self) -> np.ndarray:
        # a printed margin round the picture
        d = np.minimum(HALF - np.abs(self.x), np.minimum(TALL - self.y, self.y + 1.0))
        self.mix(np.clip((0.085 - d) * self.px, 0, 1), pp.CARD)
        return grained(self.img)


# ---------------------------------------------------------------------------- shared cut-outs
def pine(c: Cutter, x, y, h, ink: str, trunk: str = "bark", tiers: int = 4, lift: float = 0.0) -> None:
    c.put(rrect(x - h * 0.035, y - 0.03, h * 0.07, h * 0.3, 0.02), trunk, lift)
    for k in range(tiers):
        t = k / tiers
        w, y0 = h * 0.27 * (1 - 0.7 * t), y + h * (0.14 + 0.66 * t)
        top = y + h * (0.14 + 0.66 * (t + 1.35 / tiers)) if k < tiers - 1 else y + h
        n = 6
        hem = [(x - w + 2 * w * j / n, y0 + (0.0 if j % 2 else h * 0.03)) for j in range(n + 1)]
        c.put([*hem, (x, top)], ink, lift + 0.012 + 0.02 * k, 0.024)


def tuft(c: Cutter, x, w, h, ink: str, seed: int, lift: float = 0.0, y: float = -0.02) -> None:
    c.put(grass(x - w / 2, x + w / 2, y, h, max(5, int(w * 13)), seed), ink, lift, 0.022)


def hung_cloud(c: Cutter, x, y, w, h, seed: int, ink: str = "cloud", under: str = "cloud2") -> None:
    c.put(cloud(x + w * 0.07, y - h * 0.12, w * 0.9, h * 0.8, seed + 40), under, 0.0)
    c.put(cloud(x, y, w, h, seed), ink, BOARD_GAP)


BOARD_GAP = 0.055              # between two sheets glued on spacers: enough for a soft shadow


# ---------------------------------------------------------------------------- animals: the savannah at sundown
def _animals_back():
    p = Print([(5.1, (54, 118, 138)), (3.6, (150, 176, 150)), (2.3, (250, 198, 116)), (1.2, (252, 150, 84)), (0.0, (232, 110, 70))])
    p.rays(1.15, 1.75, 14, (255, 236, 170), 0.22, 0.75, 6.0)
    for r, col in ((1.02, (255, 190, 96)), (0.86, (255, 212, 118)), (0.7, (255, 236, 168))):
        p.disc(1.15, 1.75, r, col)
    return p.mottle(0.12).done()


def _giraffe(c: Cutter, x, y, k, flip=False):
    def put(pts, ink, lift):
        c.put(move(pts, x, y, k, flip=flip), ink, lift, 0.028)

    for lx, w in ((-0.36, 0.1), (-0.2, 0.09)):
        put(stroke([(lx, 1.0), (lx - 0.02, 0.5), (lx, 0.0)], w * 1.5, w * 0.75), "hide2", 0.0)
    for lx, w in ((0.3, 0.1), (0.14, 0.09)):
        put(stroke([(lx, 1.0), (lx + 0.02, 0.5), (lx + 0.02, 0.0)], w * 1.5, w * 0.75), "hide2", 0.0)
    put(stroke([(-0.46, 1.2), (-0.58, 1.0), (-0.6, 0.72)], 0.05, 0.03), "hide2", 0.0)
    put(blob(-0.6, 0.66, 0.05, 0.08, 5, 0.2, 2), "mane", 0.02)
    put(smooth([(-0.5, 1.02), (-0.42, 1.32), (0.0, 1.38), (0.3, 1.56), (0.46, 1.3), (0.4, 1.0), (0.1, 0.9), (-0.3, 0.9)]), "hide", 0.02)
    put(stroke([(0.28, 1.3), (0.5, 1.9), (0.66, 2.55)], 0.34, 0.17), "hide", 0.025)
    put(stroke([(0.13, 1.5), (0.36, 2.0), (0.545, 2.6)], 0.05, 0.05), "mane", 0.035)
    put(smooth([(0.54, 2.72), (0.7, 2.76), (0.98, 2.56), (1.0, 2.46), (0.9, 2.42), (0.66, 2.48), (0.54, 2.56)]), "hide", 0.045)
    put(smooth([(0.88, 2.56), (1.0, 2.55), (1.02, 2.46), (0.92, 2.42), (0.84, 2.46)]), "muzzle", 0.075)
    put(stroke([(0.62, 2.72), (0.59, 2.87)], 0.035, 0.035, curve=False), "hide2", 0.03)
    put(stroke([(0.69, 2.74), (0.68, 2.89)], 0.035, 0.035, curve=False), "hide2", 0.05)
    put(ellipse(0.585, 2.89, 0.032, n=12), "mane", 0.035)
    put(ellipse(0.675, 2.91, 0.032, n=12), "mane", 0.055)
    put(smooth([(0.55, 2.7), (0.4, 2.74), (0.36, 2.66), (0.5, 2.62)]), "hide2", 0.05)
    put(ellipse(0.765, 2.63, 0.026, n=12), "ink", 0.078)
    rng = np.random.default_rng(4)
    for sx, sy, r in ((-0.36, 1.2, 0.08), (-0.2, 1.27, 0.09), (-0.3, 1.02, 0.08), (-0.08, 1.1, 0.1), (0.12, 1.26, 0.1), (0.1, 1.02, 0.07),
                      (0.3, 1.12, 0.08), (0.3, 1.36, 0.08), (0.36, 1.56, 0.075), (0.42, 1.76, 0.07), (0.5, 1.95, 0.065), (0.53, 2.14, 0.055),
                      (0.6, 2.32, 0.05)):
        a = rng.uniform(0, 6)
        put([(sx + r * rng.uniform(0.8, 1.1) * math.cos(a + k * math.tau / 5), sy + r * rng.uniform(0.8, 1.1) * math.sin(a + k * math.tau / 5))
             for k in range(5)], "patch", 0.052)


def _elephant(c: Cutter, x, y, k, flip=False, lift=0.0):
    def put(pts, ink, up):
        c.put(move(pts, x, y, k, flip=flip), ink, lift + up, 0.028)

    for lx in (-0.5, 0.18):
        put(rrect(lx, 0, 0.24, 0.6, 0.07), "eleph2", 0.0)
    put(stroke([(-0.78, 0.95), (-0.9, 0.7), (-0.88, 0.5)], 0.05, 0.03), "eleph2", 0.0)
    put(smooth([(-0.82, 0.75), (-0.7, 1.12), (-0.2, 1.24), (0.35, 1.2), (0.62, 0.9), (0.5, 0.5), (0.1, 0.42), (-0.4, 0.42), (-0.74, 0.5)]),
        "eleph", 0.02)
    for lx in (-0.68, 0.32):
        put(rrect(lx, 0, 0.25, 0.62, 0.07), "eleph", 0.025)
        for t in (0.04, 0.11, 0.18):
            put(ellipse(lx + t + 0.01, 0.035, 0.028, 0.03, 10), "tusk", 0.055)
    put(stroke([(0.98, 0.95), (1.2, 0.72), (1.2, 0.38), (1.32, 0.22), (1.46, 0.3)], 0.27, 0.1), "eleph", 0.04)
    put(ellipse(0.78, 1.04, 0.38, 0.36), "eleph", 0.05)
    put(smooth([(0.98, 0.76), (1.14, 0.62), (1.36, 0.66), (1.2, 0.72), (1.06, 0.86)]), "tusk", 0.06)
    put(smooth([(0.62, 1.34), (0.36, 1.36), (0.16, 1.1), (0.24, 0.74), (0.48, 0.66), (0.66, 0.86)]), "eleph2", 0.085)
    put(smooth([(0.58, 1.26), (0.4, 1.27), (0.26, 1.08), (0.32, 0.82), (0.47, 0.76), (0.59, 0.92)]), "ear", 0.115)
    put(ellipse(0.93, 1.12, 0.032, n=12), "ink", 0.08)


def _acacia(c: Cutter, x, y, h, w, ink: str, seed: int, lift=0.0):
    c.put(stroke([(x, y), (x + 0.04, y + h * 0.45), (x - 0.04, y + h * 0.8)], h * 0.075, h * 0.04), "bark", lift)
    c.put(stroke([(x + 0.03, y + h * 0.45), (x + w * 0.2, y + h * 0.68), (x + w * 0.27, y + h * 0.84)], h * 0.04, h * 0.02), "bark", lift)
    c.put(stroke([(x + 0.03, y + h * 0.5), (x - w * 0.2, y + h * 0.72), (x - w * 0.26, y + h * 0.84)], h * 0.036, h * 0.02), "bark", lift)
    for dx, dy, ww, hh, ik in ((0.24, 0.8, 0.52, 0.16, ink + "2"), (-0.24, 0.8, 0.5, 0.15, ink + "2"), (0.0, 0.86, 0.72, 0.18, ink)):
        c.put(cloud(x + dx * w, y + h * dy, w * ww, h * hh, seed, 6), ik, lift + (0.03 if ik == ink else 0.012), 0.024)
        seed += 1


def _cut_animals(c: Cutter):
    c.layer("hills", -1.95)
    _acacia(c, -0.75, 0.8, 0.95, 1.0, "leafy", 3)
    _acacia(c, 0.55, 0.8, 0.7, 0.7, "leafy", 5)
    c.put(ground([(-2.1, 0.95), (-1.5, 1.25), (-0.7, 0.95), (0.2, 1.05), (1.1, 0.85), (2.1, 1.2)]), "far", 0.06)
    c.layer("trees", -1.5)
    _acacia(c, 1.45, 0.45, 2.6, 1.55, "leaf", 8)
    c.put(ground([(-2.1, 0.75), (-1.2, 0.6), (-0.2, 0.7), (0.8, 0.52), (2.1, 0.8)]), "mid", 0.06)
    c.layer("herd", -1.0).put(ground([(-2.1, 0.42), (-1.0, 0.5), (0.2, 0.34), (1.2, 0.44), (2.1, 0.36)]), "near")
    _giraffe(c, -1.45, 0.28, 1.02)
    c.layer("elephants", -0.64)
    _elephant(c, 1.42, 0.0, 0.62, flip=True)
    _elephant(c, 0.7, 0.0, 0.3, flip=True, lift=0.06)
    for x, w, h, sd in ((-1.75, 0.7, 0.42, 1), (-0.9, 0.5, 0.26, 2), (1.95, 0.4, 0.34, 3)):
        tuft(c, x, w, h, "grass", sd, 0.05)
    c.layer("reeds", 0.56)
    for x, w, h, sd, ik in ((-1.78, 0.72, 0.62, 4, "grass2"), (-1.35, 0.5, 0.4, 5, "grass"), (1.62, 0.95, 0.5, 6, "grass2"),
                            (1.95, 0.36, 0.7, 7, "grass")):
        tuft(c, x, w, h, ik, sd, 0.03 * (sd % 2))
    c.layer("birds", -1.9, hung=True)
    for x, y, k in ((-1.5, 4.25, 0.24), (-1.08, 4.45, 0.17), (1.7, 3.9, 0.2)):
        c.put(move(smooth([(-1, 0.5, 1), (-0.5, 0.62), (0, 0.12, 1), (0.5, 0.62), (1, 0.5, 1), (0.45, 0.3), (0, -0.25), (-0.45, 0.3)]), x, y, k),
              "bird", 0.0, 0.02)


# ---------------------------------------------------------------------------- space: on the moon
def _space_back():
    p = Print([(5.1, (18, 16, 58)), (3.0, (40, 30, 104)), (1.6, (92, 54, 142)), (0.6, (176, 90, 150)), (0.0, (214, 122, 150))])
    d = p.y - 2.7 - 0.5 * p.x                               # a milky way across the page
    p.mix(0.34 * np.exp(-(d / 0.75) ** 2), (150, 110, 214))
    p.stars(260, 4, (255, 246, 222), 0.9)
    return p.mottle(0.16, 5).done()


def _cut_space(c: Cutter):
    c.layer("planets", -2.02, hung=True)
    # a ringed planet, and home
    px, py, r = -1.25, 4.0, 0.52
    ring = ellipse(px, py, 0.98, 0.24, 48, 0.32)
    c.put(ring, "ring", 0.0, 0.02)
    c.put(ellipse(px, py, 0.8, 0.17, 48, 0.32), "ring2", 0.022, 0.012)
    c.put(ellipse(px, py, r), "planet", 0.05)
    for dy, w, ik in ((0.2, 0.09, "band"), (-0.03, 0.12, "band2"), (-0.27, 0.08, "band")):
        half = math.sqrt(r * r - (abs(dy) + w / 2) ** 2) * 0.985
        cs, sn = math.cos(0.32), math.sin(0.32)
        box = rrect(-half, dy - w / 2, 2 * half, w, w / 2)
        c.put([(px + a * cs - b * sn, py + a * sn + b * cs) for a, b in box], ik, 0.085, 0.012)
    front = [(px + a * math.cos(0.32) - b * math.sin(0.32), py + a * math.sin(0.32) + b * math.cos(0.32))
             for a, b in [*((0.98 * math.cos(t), 0.24 * math.sin(t)) for t in np.linspace(math.pi, math.tau, 26)),
                          *((0.76 * math.cos(t), 0.15 * math.sin(t)) for t in np.linspace(math.tau, math.pi, 26))]]
    c.put(front, "ring", 0.1, 0.02)
    c.put(ellipse(1.62, 4.2, 0.3), "sea", 0.02)
    for pts in ([(-0.2, 0.1), (-0.05, 0.22), (0.08, 0.12), (0.0, -0.02), (-0.1, -0.02)], [(0.02, -0.08), (0.16, -0.04), (0.12, -0.2), (0.02, -0.18)]):
        c.put(move(smooth(pts), 1.62, 4.2), "land", 0.052, 0.014)
    for x, y, r, n in ((-0.72, 4.72, 0.1, 5), (0.75, 4.78, 0.08, 5), (1.0, 3.35, 0.1, 4), (-1.75, 2.9, 0.09, 4), (1.9, 3.1, 0.065, 5), (-1.9, 4.75, 0.07, 4)):
        c.put(star(x, y, r, 0.42 if n == 5 else 0.3, n), "star", 0.03, 0.022)
    c.layer("ridge", -1.9).put(ground([(-2.1, 1.05), (-1.6, 1.32), (-1.1, 0.9), (-0.5, 1.08), (0.1, 0.8), (0.9, 1.0), (1.5, 1.35), (2.1, 1.1)]), "far")
    c.layer("dunes", -1.4).put(ground([(-2.1, 0.7), (-1.2, 0.82), (-0.4, 0.5), (0.5, 0.62), (1.4, 0.5), (2.1, 0.85)]), "mid")
    for x, y, w in ((-1.55, 0.55, 0.3), (0.3, 0.36, 0.2), (-0.55, 0.3, 0.14)):
        c.put(ellipse(x, y, w, w * 0.3), "crater", 0.034, 0.012)
        c.put(ellipse(x, y - w * 0.05, w * 0.8, w * 0.2), "pit", 0.044, 0.01)
    # the rocket, on its legs
    c.layer("rocket", -0.95)
    x = 1.5
    for s in (-1, 1):
        c.put([(x + s * 0.2, 1.05), (x + s * 0.62, 0.42), (x + s * 0.62, 0.12), (x + s * 0.5, 0.12), (x + s * 0.46, 0.4), (x + s * 0.16, 0.7)], "fin", 0.0)
    c.put([(x - 0.16, 0.62), (x + 0.16, 0.62), (x + 0.24, 0.36), (x - 0.24, 0.36)], "steel", 0.0)
    c.put(smooth([(x - 0.24, 0.6, 1), (x + 0.24, 0.6, 1), (x + 0.36, 1.2), (x + 0.33, 1.9), (x, 2.75, 1), (x - 0.33, 1.9), (x - 0.36, 1.2)], 8), "hull", 0.03)
    c.put(smooth([(x - 0.285, 2.05, 1), (x + 0.285, 2.05, 1), (x + 0.17, 2.42), (x, 2.75, 1), (x - 0.17, 2.42)], 8), "nose", 0.065, 0.02)
    c.put(rrect(x - 0.355, 0.98, 0.71, 0.11, 0.02), "nose", 0.065, 0.02)
    c.put(ellipse(x, 1.6, 0.19), "steel", 0.065, 0.03)
    c.put(ellipse(x, 1.6, 0.14), "window", 0.095, 0.016)
    c.put(smooth([(x - 0.055, 0.3, 1), (x + 0.055, 0.3, 1), (x + 0.055, 1.04), (x, 1.14, 1), (x - 0.055, 1.04)]), "fin", 0.085, 0.03)
    c.put(ground([(-2.1, 0.3), (-1.2, 0.2), (0.0, 0.16), (1.0, 0.28), (2.1, 0.2)]), "near", 0.12)
    # a lander, and a flag
    c.layer("lander", -0.7)
    x = -1.5
    for s in (-1, 1):
        c.put(stroke([(x + s * 0.24, 0.5), (x + s * 0.5, 0.06)], 0.05, 0.04, curve=False), "steel", 0.0, 0.03)
        c.put(rrect(x + s * 0.5 - 0.11, 0.0, 0.22, 0.05, 0.02), "steel", 0.02, 0.03)
    c.put([(x - 0.36, 0.4), (x + 0.36, 0.4), (x + 0.42, 0.56), (x + 0.36, 0.72), (x - 0.36, 0.72), (x - 0.42, 0.56)], "foil", 0.03)
    c.put([(x - 0.3, 0.72), (x + 0.3, 0.72), (x + 0.34, 0.98), (x + 0.16, 1.2), (x - 0.16, 1.2), (x - 0.34, 0.98)], "hull", 0.05)
    c.put(rrect(x - 0.2, 0.84, 0.17, 0.2, 0.04), "window", 0.088, 0.014)
    c.put(rrect(x + 0.05, 0.84, 0.17, 0.2, 0.04), "window", 0.088, 0.014)
    c.put(stroke([(x + 0.1, 1.18), (x + 0.14, 1.42)], 0.025, 0.025, curve=False), "steel", 0.03, 0.02)
    c.put(ellipse(x + 0.16, 1.48, 0.12, 0.055, 24, -0.6), "steel", 0.05, 0.02)
    c.put(stroke([(-0.86, 0.0), (-0.86, 0.94)], 0.028, 0.028, curve=False), "steel", 0.02, 0.02)
    c.put(smooth([(-0.86, 0.92, 1), (-0.62, 0.95), (-0.4, 0.9, 1), (-0.4, 0.64, 1), (-0.62, 0.68), (-0.86, 0.64, 1)]), "nose", 0.035, 0.02)
    c.put(star(-0.63, 0.795, 0.08), "hull", 0.058, 0.012)
    c.layer("rocks", 0.56)
    for x, w, h, sd in ((-1.7, 0.5, 0.3, 2), (-1.28, 0.26, 0.17, 3), (1.45, 0.34, 0.2, 5), (1.86, 0.44, 0.36, 4)):
        rng = np.random.default_rng(sd)
        top = [(x - w / 2 + w * k / 5, h * rng.uniform(0.7, 1.0) * math.sin(math.pi * (0.12 + 0.76 * k / 5))) for k in range(6)]
        c.put([(x - w / 2 - 0.02, -0.02), (x + w / 2 + 0.02, -0.02), *top[::-1]], "rock", 0.0)
        c.put([(x - w * 0.1, h * 0.12), (x + w * 0.4, 0.0), (x + w * 0.34, h * 0.42), (x + w * 0.05, h * 0.66)], "rock2", 0.036, 0.012)


# ---------------------------------------------------------------------------- food: the picnic
def _food_back():
    p = Print([(5.1, (104, 190, 206)), (3.4, (170, 220, 214)), (1.9, (255, 226, 200)), (0.0, (255, 190, 170))])
    p.rays(-1.3, 4.1, 12, (255, 250, 226), 0.28, 0.0, 7.0)
    return p.mottle(0.08, 7).done()


def _cut_food(c: Cutter):
    c.layer("sky", -2.0, hung=True)
    # a doughnut for a sun
    x, y = -1.3, 4.1
    c.put(ellipse(x, y, 0.5), "dough", 0.0, 0.05)
    c.put(blob(x, y, 0.45, 0.45, 9, 0.1, 3), "icing", 0.05, 0.03)
    c.put(ellipse(x, y, 0.155), "dough", 0.08, 0.012)
    c.put(ellipse(x, y, 0.115), "hole", 0.092, 0.01)
    rng = np.random.default_rng(6)
    for k in range(22):
        a, r = k * 2.4, rng.uniform(0.22, 0.39)
        q = move(rrect(-0.036, -0.012, 0.072, 0.024, 0.012, 3), x + r * math.cos(a), y + r * math.sin(a), 1.0, rng.uniform(0, 3))
        c.put(q, ("sprinkle", "mint", "lemon", "cream")[k % 4], 0.08, 0.014)
    hung_cloud(c, 1.35, 4.25, 1.1, 0.42, 3)
    c.layer("hills", -1.9).put(ground([(-2.1, 1.2), (-1.4, 1.5), (-0.7, 1.05), (0.0, 1.25), (0.8, 1.0), (1.5, 1.35), (2.1, 1.1)]), "cream2")
    c.layer("cake", -1.45)
    # a layer cake on its stand
    x = -1.42
    c.put(rrect(x - 0.09, 0.0, 0.18, 0.5, 0.03), "china", 0.0)
    c.put(rrect(x - 0.72, 0.44, 1.44, 0.09, 0.04), "china", 0.02, 0.05)
    for k, (w, y0, h) in enumerate(((0.58, 0.53, 0.5), (0.44, 1.03, 0.44), (0.3, 1.47, 0.38))):
        c.put(rrect(x - w, y0, 2 * w, h, 0.04), "sponge", 0.03 + 0.004 * k, 0.03)
        c.put(rrect(x - w, y0 + h * 0.36, 2 * w, h * 0.13, 0.01), "jam", 0.064, 0.01)
        n = 5 - k
        drip = [(x - w - 0.02, y0 + h + 0.02), (x - w - 0.02, y0 + h * 0.7)]
        for j in range(n * 2 + 1):
            drip.append((x - w + 2 * w * (j + 0.5) / (2 * n + 1), y0 + h * (0.52 if j % 2 else 0.8) - (0.05 * ((j * 7) % 3) if j % 2 else 0)))
        drip += [(x + w + 0.02, y0 + h * 0.7), (x + w + 0.02, y0 + h + 0.02)]
        c.put(smooth([(a, b, 1) if j in (0, 1, len(drip) - 2, len(drip) - 1) else (a, b) for j, (a, b) in enumerate(drip)], 5), "icing", 0.075, 0.026)
    for dx in (-0.16, 0.0, 0.16):
        c.put(rrect(x + dx - 0.02, 1.84, 0.04, 0.2, 0.01), "mint", 0.05, 0.02)
        c.put(smooth([(x + dx, 2.18, 1), (x + dx + 0.035, 2.09), (x + dx, 2.045), (x + dx - 0.035, 2.09)]), "flame", 0.055, 0.014)
    c.layer("cones", -0.95)
    # an ice-cream tree
    x = 1.52
    c.put([(x - 0.3, 1.36), (x + 0.3, 1.36), (x + 0.05, 0.0), (x - 0.05, 0.0)], "wafer", 0.0)
    c.put(blob(x - 0.24, 1.62, 0.33, 0.31, 9, 0.1, 5), "mint", 0.02)
    c.put(blob(x + 0.25, 1.64, 0.33, 0.31, 9, 0.1, 6), "icing", 0.04)
    c.put(blob(x, 2.02, 0.36, 0.33, 9, 0.1, 7), "vanilla", 0.075)
    c.put(blob(x, 1.42, 0.38, 0.1, 10, 0.2, 8), "cream", 0.1, 0.03)
    c.put(ellipse(x + 0.03, 2.42, 0.1), "cherry", 0.09, 0.05)
    c.put(stroke([(x + 0.04, 2.5), (x + 0.1, 2.62), (x + 0.22, 2.68)], 0.022, 0.016), "stem", 0.09, 0.02)
    c.put(ellipse(x, 2.45, 0.022, 0.03, 10, 0.5), "cream", 0.142, 0.01)
    # cupcakes in front
    c.layer("cupcakes", -0.6)
    for x, k, top, sd in ((1.02, 0.62, "vanilla", 4), (-0.98, 0.52, "mint", 5), (-1.72, 0.78, "icing", 6)):
        cup = [(-0.3, 0.42), (0.3, 0.42), (0.22, 0.0), (-0.22, 0.0)]
        c.put(move(cup, x, 0.0, k), "cup", 0.0)
        for j in range(5):
            u = -0.8 + 0.4 * j
            c.put(move([(u * 0.3 - 0.02, 0.41), (u * 0.3 + 0.02, 0.41), (u * 0.22 + 0.014, 0.01), (u * 0.22 - 0.014, 0.01)], x, 0, k), "cream", 0.036, 0.008)
        for j, (w, y0) in enumerate(((0.38, 0.5), (0.3, 0.68), (0.19, 0.85))):
            c.put(blob(x, y0 * k, w * k, 0.15 * k, 8, 0.14, sd + j), top, 0.04 + 0.026 * j, 0.03)
        c.put(ellipse(x, 1.02 * k, 0.085 * k), "cherry", 0.11, 0.035)
    c.layer("fruit", 0.56)
    # strawberries and a slice of melon in the grass of the cloth
    for x, k, a in ((-1.72, 0.44, 0.25), (-1.38, 0.32, -0.3)):
        berry = smooth([(0, -0.52, 1), (0.34, -0.05), (0.36, 0.32), (0.0, 0.42), (-0.36, 0.32), (-0.34, -0.05)])
        c.put(move(berry, x, 0.52 * k, k, a), "berry", 0.0)
        for j in range(9):
            sx, sy = -0.2 + 0.2 * (j % 3) + (0.1 if (j // 3) % 2 else 0), 0.2 - 0.2 * (j // 3)
            c.put(move(ellipse(sx * (1 - 0.3 * (j // 3)), sy, 0.022, 0.034, 8), x, 0.52 * k, k, a), "lemon", 0.036, 0.006)
        c.put(move(star(0, 0.4, 0.3, 0.4, 6), x, 0.52 * k, k, a), "leaf", 0.036, 0.02)
    half = [(0.42 * math.cos(t), 0.42 * math.sin(t)) for t in np.linspace(0, math.pi, 26)]
    c.put(move(half, 1.62, 0.0), "rind", 0.0)
    c.put(move([(a * 0.88, b * 0.88) for a, b in half], 1.62, 0.0), "melon", 0.036, 0.014)
    for a, r in ((0.5, 0.24), (1.1, 0.27), (1.6, 0.22), (2.1, 0.28), (2.7, 0.23)):
        c.put(ellipse(1.62 + r * math.cos(a), r * math.sin(a), 0.018, 0.028, 8, a - 1.57), "ink", 0.05, 0.008)


# ---------------------------------------------------------------------------- nature: the wood in the mountains
def _nature_back():
    p = Print([(5.1, (74, 146, 190)), (3.4, (138, 200, 214)), (2.0, (214, 234, 206)), (0.0, (250, 232, 180))])
    p.disc(1.35, 4.05, 1.0, (255, 246, 206), 0.3, 0.9).disc(1.35, 4.05, 0.42, (255, 244, 196))
    p.ring(1.35, 4.05, 0.56, 0.03, (255, 244, 196), 0.8)
    return p.mottle(0.1, 9).done()


def _cut_nature(c: Cutter):
    c.layer("clouds", -2.02, hung=True)
    hung_cloud(c, -1.25, 4.15, 1.25, 0.46, 5)
    hung_cloud(c, 1.75, 3.45, 0.8, 0.28, 8)
    c.layer("peaks", -1.9)
    c.put(ridge([(-2.1, 1.3), (-1.55, 2.45), (-1.2, 1.8), (-0.85, 2.15), (-0.2, 1.1), (0.4, 1.6), (0.85, 1.25), (1.5, 2.7), (2.1, 1.5)]), "far")
    for px, py, s in ((-1.55, 2.45, 0.3), (1.5, 2.7, 0.36), (-0.85, 2.15, 0.17)):
        c.put([(px, py), (px + s * 0.62, py - s * 1.15), (px + s * 0.3, py - s * 0.85), (px + s * 0.08, py - s * 1.3), (px - s * 0.18, py - s * 0.9),
               (px - s * 0.46, py - s * 1.25)], "snow", 0.036, 0.014)
    c.layer("falls", -1.55)
    pine(c, -0.75, 0.75, 0.8, "pine2")
    pine(c, -0.35, 0.7, 0.65, "pine2")
    c.put(ground([(-2.1, 1.1), (-1.4, 0.85), (-0.6, 0.98), (0.1, 0.72), (0.75, 1.0), (1.4, 0.92), (2.1, 1.15)]), "mid", 0.12)
    c.put(smooth([(0.62, 0.99, 1), (0.92, 0.99, 1), (0.95, 0.5), (1.1, 0.0, 1), (0.5, 0.0, 1), (0.6, 0.5)]), "water", 0.156, 0.018)
    for dx in (0.7, 0.79, 0.87):
        c.put(stroke([(dx, 0.94), (dx + (dx - 0.78) * 0.4, 0.5), (dx + (dx - 0.78) * 1.4, 0.04)], 0.014, 0.024), "snow", 0.174, 0.008)
    c.layer("wood", -1.05)
    pine(c, -1.72, 0.3, 2.6, "pine", tiers=5)
    pine(c, -1.12, 0.25, 1.7, "pine2", lift=0.06)
    pine(c, 1.76, 0.3, 2.2, "pine", tiers=5)
    pine(c, 1.28, 0.2, 1.35, "pine2", lift=0.06)
    c.put(ground([(-2.1, 0.55), (-1.3, 0.48), (-0.6, 0.26), (0.3, 0.12), (1.0, 0.3), (2.1, 0.55)]), "near", 0.2)
    c.layer("fox", -0.62)
    _fox(c, -1.45, 0.0, 0.62)
    for x, w, h, sd in ((-1.95, 0.4, 0.24, 1), (-0.85, 0.5, 0.2, 2), (1.1, 0.5, 0.22, 3), (1.9, 0.5, 0.32, 9)):
        tuft(c, x, w, h, "grass", sd, 0.06)
    c.layer("mushrooms", 0.56)
    for x, h, w in ((1.42, 0.42, 0.3), (1.78, 0.62, 0.42), (-1.86, 0.4, 0.3)):
        c.put(smooth([(x - w * 0.2, 0, 1), (x + w * 0.2, 0, 1), (x + w * 0.14, h * 0.4), (x + w * 0.16, h * 0.75, 1), (x - w * 0.16, h * 0.75, 1),
                      (x - w * 0.14, h * 0.4)]), "stalk", 0.0)
        cap = smooth([(x - w * 0.62, h * 0.6, 1), (x + w * 0.62, h * 0.6, 1), (x + w * 0.5, h * 0.9), (x, h * 1.16), (x - w * 0.5, h * 0.9)])
        c.put(cap, "toad", 0.04)
        for dx, dy, r in ((-0.3, 0.8, 0.065), (0.02, 0.96, 0.08), (0.3, 0.76, 0.06), (0.0, 0.7, 0.045)):
            c.put(ellipse(x + dx * w, h * dy, r * w * 1.5, r * w * 1.2, 12), "snow", 0.076, 0.012)
    tuft(c, -1.5, 0.75, 0.3, "grass2", 5, 0.03)
    tuft(c, 1.6, 0.9, 0.2, "grass2", 6, 0.095)


def _fox(c: Cutter, x, y, k, flip=False, lift=0.0):
    def put(pts, ink, up, thick=0.026):
        c.put(move(pts, x, y, k, flip=flip), ink, lift + up, thick)

    # sitting, tail curled round
    put(smooth([(-0.3, 0.02, 1), (-0.85, 0.08), (-1.02, 0.42), (-0.86, 0.78), (-0.78, 0.5), (-0.55, 0.32)]), "fox", 0.0)
    put(smooth([(-1.0, 0.5), (-0.86, 0.8, 1), (-0.8, 0.56), (-0.9, 0.44)]), "snow", 0.028, 0.014)
    put(smooth([(-0.42, 0.0, 1), (0.3, 0.0, 1), (0.34, 0.4), (0.24, 0.86), (-0.02, 0.96), (-0.34, 0.5)]), "fox", 0.03)
    put(smooth([(0.1, 0.0, 1), (0.32, 0.0, 1), (0.34, 0.4), (0.24, 0.8), (0.12, 0.5)]), "snow", 0.058, 0.014)
    put([(-0.12, 1.16), (-0.1, 1.55), (0.12, 1.34)], "fox2", 0.05)
    put([(0.16, 1.34), (0.36, 1.55), (0.38, 1.14)], "fox2", 0.05)
    put(smooth([(-0.2, 1.1), (0.0, 1.34), (0.26, 1.34), (0.46, 1.1), (0.22, 0.78, 1), (0.02, 0.86)]), "fox", 0.07)
    put(smooth([(-0.2, 1.08), (0.04, 1.02), (0.22, 0.78, 1), (0.02, 0.85)]), "snow", 0.098, 0.012)
    put(smooth([(0.46, 1.08), (0.26, 1.02), (0.22, 0.78, 1), (0.36, 0.88)]), "snow", 0.098, 0.012)
    put(ellipse(0.22, 0.8, 0.045, n=12), "ink", 0.112, 0.016)
    for ex in (0.04, 0.32):
        put(ellipse(ex, 1.1, 0.032, 0.042, 12), "ink", 0.1, 0.012)


# ---------------------------------------------------------------------------- home: a room by the fire
def _home_back():
    p = Print([(5.1, (62, 82, 112)), (2.4, (74, 98, 124)), (0.0, (86, 110, 130))])
    # striped and sprigged wallpaper over panelling
    k = np.clip((0.25 - np.abs((p.x * 2.4) % 1 - 0.5)) * p.px / 2.4, 0, 1)
    p.mix(0.3 * k, (120, 146, 164))
    row = np.floor(p.y * 2.4)
    u, v = (p.x * 2.4 + 0.5 * (row % 2)) % 1 - 0.5, (p.y * 2.4) % 1 - 0.5
    for a in range(5):
        cx, cy = 0.13 * math.cos(a * math.tau / 5 + 1.57), 0.13 * math.sin(a * math.tau / 5 + 1.57)
        p.mix(0.55 * np.clip((0.085 - np.hypot(u - cx, v - cy)) * 100, 0, 1), (206, 200, 176))
    p.mix(0.75 * np.clip((0.06 - np.hypot(u, v)) * 100, 0, 1), (232, 170, 110))
    p.mix(p.y < 1.3, (222, 208, 184))
    p.mix(np.abs(p.y - 1.3) < 0.05, (240, 230, 208))
    p.mix((np.abs((p.x * 1.6) % 1 - 0.5) > 0.47) & (p.y < 1.2), (178, 160, 136))
    return p.mottle(0.1, 11).done()


def _cut_home(c: Cutter):
    c.layer("window", -2.08, hung=True)
    # a window on the night, with curtains
    x, y, w, h = -1.32, 2.0, 1.1, 1.75
    c.put(rrect(x - w / 2 - 0.1, y - 0.1, w + 0.2, h + 0.2, 0.04), "frame", 0.0)
    c.put(rrect(x - w / 2, y, w, h, 0.02), "night", 0.036, 0.01)
    c.put(ellipse(x + 0.2, y + 1.25, 0.17), "moon", 0.047, 0.01)
    for sx, sy in ((-0.3, 1.45), (-0.12, 0.95), (0.36, 0.7), (-0.36, 0.45), (0.05, 1.58)):
        c.put(star(x + sx, y + sy, 0.035, 0.4, 4), "moon", 0.047, 0.008)
    c.put(rrect(x - 0.025, y, 0.05, h, 0.01), "frame", 0.05, 0.03)
    c.put(rrect(x - w / 2, y + h * 0.5 - 0.025, w, 0.05, 0.01), "frame", 0.05, 0.03)
    for s in (-1, 1):
        cur = [(x + s * 0.12, y + h + 0.12, 1), (x + s * 0.72, y + h + 0.12, 1), (x + s * 0.74, y - 0.3, 1), (x + s * 0.5, y - 0.3, 1),
               (x + s * 0.54, y + 0.5), (x + s * 0.42, y + 1.05)]
        c.put(smooth(cur), "curtain", 0.09)
        for j in range(3):
            c.put(stroke([(x + s * (0.3 + 0.15 * j), y + h + 0.06), (x + s * (0.5 + 0.075 * j), y + 0.9), (x + s * (0.56 + 0.06 * j), y - 0.26)],
                         0.02, 0.03), "curtain2", 0.126, 0.01)
    c.put(rrect(x - 0.86, y + h + 0.08, 1.72, 0.07, 0.035), "brass", 0.13, 0.03)
    # pictures
    for px, py, pw, ph, ink, pic in ((1.42, 3.45, 0.66, 0.82, "frame2", "sea"), (0.72, 4.25, 0.42, 0.42, "brass", "pic"), (1.95, 4.45, 0.3, 0.4, "brass", "pic")):
        c.put(rrect(px - pw / 2, py - ph / 2, pw, ph, 0.03), ink, 0.0, 0.05)
        c.put(rrect(px - pw / 2 + 0.06, py - ph / 2 + 0.06, pw - 0.12, ph - 0.12, 0.01), "card", 0.05, 0.01)
        c.put(rrect(px - pw / 2 + 0.1, py - ph / 2 + 0.1, pw - 0.2, ph - 0.2, 0.01), pic, 0.06, 0.01)
    c.put([(1.22, 3.2), (1.62, 3.2), (1.56, 3.3), (1.28, 3.3)], "frame2", 0.07, 0.012)
    c.put([(1.41, 3.34), (1.41, 3.72), (1.62, 3.34)], "card", 0.07, 0.012)
    c.put([(1.38, 3.34), (1.38, 3.62), (1.24, 3.34)], "curtain", 0.07, 0.012)
    c.layer("hearth", -1.6)
    # the fireplace
    x = 1.4
    c.put(rrect(x - 0.72, 0.0, 1.44, 1.75, 0.03), "bricks", 0.0, 0.05)
    c.put(rrect(x - 0.84, 1.68, 1.68, 0.14, 0.03), "frame2", 0.04, 0.09)
    for s in (-1, 1):
        c.put(rrect(x + s * 0.64 - 0.12, 0.0, 0.24, 1.7, 0.02), "stone", 0.05, 0.04)
    arch = smooth([(x - 0.44, 0.05, 1), (x + 0.44, 0.05, 1), (x + 0.44, 0.85, 1), (x + 0.3, 1.1), (x, 1.2), (x - 0.3, 1.1), (x - 0.44, 0.85, 1)])
    c.put(arch, "soot", 0.05, 0.012)
    for dx, h2, ik, up in ((0.0, 0.78, "fire", 0.0), (-0.18, 0.55, "fire", 0.012), (0.19, 0.5, "fire", 0.012), (0.03, 0.5, "fire2", 0.03),
                           (-0.1, 0.34, "fire2", 0.03)):
        f = [(-0.17, 0.14), (0.17, 0.14), (0.2, 0.3), (0.1, 0.55), (0.03, 1.0, 1), (-0.08, 0.6), (-0.2, 0.34)]
        c.put(smooth([(x + dx + q[0] * (h2 / 0.78), 0.1 + q[1] * h2, *q[2:]) for q in f]), ik, 0.064 + up, 0.012)
    for a, dx in ((0.18, -0.02), (-0.2, 0.04)):
        c.put(move(rrect(-0.32, -0.05, 0.64, 0.1, 0.05), x + dx, 0.16, 1.0, a), "log", 0.105, 0.03)
    # on the mantel: a clock and candles
    c.put(ellipse(x, 2.02, 0.2), "frame2", 0.06, 0.05)
    c.put(ellipse(x, 2.02, 0.15), "card", 0.11, 0.01)
    c.put(stroke([(x, 2.02), (x, 2.13)], 0.018, 0.014, curve=False), "ink", 0.12, 0.008)
    c.put(stroke([(x, 2.02), (x + 0.075, 1.99)], 0.018, 0.014, curve=False), "ink", 0.12, 0.008)
    for dx, h2 in ((-0.55, 0.3), (0.52, 0.24), (0.68, 0.34)):
        c.put(rrect(x + dx - 0.035, 1.82, 0.07, h2, 0.01), "card", 0.07, 0.03)
        c.put(smooth([(x + dx, 1.99 + h2, 1), (x + dx + 0.03, 1.89 + h2), (x + dx, 1.84 + h2), (x + dx - 0.03, 1.89 + h2)]), "fire2", 0.08, 0.012)
    c.layer("chair", -1.0)
    # an armchair and a standard lamp
    x = -1.28
    c.put(stroke([(-1.98, 0.02), (-1.98, 2.2)], 0.045, 0.04, curve=False), "brass", 0.0, 0.03)
    c.put(rrect(-2.12, 0.0, 0.3, 0.06, 0.02), "brass", 0.01, 0.04)
    c.put([(-2.14, 1.95), (-1.7, 1.95), (-1.8, 2.42), (-2.1, 2.42)], "shade", 0.036, 0.03)
    c.put(smooth([(x - 0.42, 0.3, 1), (x + 0.42, 0.3, 1), (x + 0.44, 1.1), (x + 0.3, 1.46), (x, 1.54), (x - 0.3, 1.46), (x - 0.44, 1.1)]), "velvet", 0.0, 0.05)
    c.put(smooth([(x - 0.3, 0.6, 1), (x + 0.3, 0.6, 1), (x + 0.3, 1.12), (x + 0.18, 1.34), (x - 0.18, 1.34), (x - 0.3, 1.12)]), "velvet2", 0.05, 0.018)
    c.put(rrect(x - 0.38, 0.38, 0.76, 0.26, 0.09), "velvet2", 0.07, 0.05)
    for s in (-1, 1):
        c.put(rrect(x + s * 0.5 - 0.13, 0.16, 0.26, 0.68, 0.12), "velvet", 0.09, 0.06)
        c.put(rrect(x + s * 0.48 - 0.035, 0.0, 0.07, 0.18, 0.02), "log", 0.06, 0.04)
    c.put(rrect(x - 0.42, 0.14, 0.84, 0.26, 0.05), "velvet", 0.08, 0.04)
    c.put(move(rrect(-0.19, -0.19, 0.38, 0.38, 0.07), x + 0.12, 0.84, 1.0, 0.3), "cushion", 0.12, 0.04)
    c.layer("cat", 0.52)
    _cat(c, 1.55, 0.0, 0.62)
    # a ball of wool, unrolling
    c.put(ellipse(-1.62, 0.17, 0.17), "curtain", 0.0, 0.05)
    for a in (-0.5, 0.0, 0.5):
        c.put(stroke([(-1.62 - 0.14 * math.cos(a), 0.17 - 0.14 * math.sin(a)), (-1.62 + 0.03, 0.17 + 0.05), (-1.62 + 0.14 * math.cos(a), 0.17 + 0.14 * math.sin(a))],
                     0.018, 0.018), "curtain2", 0.05, 0.01)
    c.put(stroke([(-1.5, 0.05), (-1.3, 0.02), (-1.15, 0.05), (-1.02, 0.02)], 0.02, 0.018), "curtain", 0.0, 0.02)


def _cat(c: Cutter, x, y, k):
    def put(pts, ink, up, thick=0.03):
        c.put(move(pts, x, y, k), ink, up, thick)

    # curled up asleep
    put(smooth([(-0.62, 0.0, 1), (0.52, 0.0, 1), (0.66, 0.22), (0.4, 0.5), (0.0, 0.58), (-0.4, 0.48), (-0.66, 0.24)]), "cat", 0.0)
    for a in (-0.1, 0.12, 0.34):
        put(stroke([(a, 0.56 - abs(a) * 0.2), (a + 0.03, 0.42), (a + 0.0, 0.3)], 0.05, 0.02), "cat2", 0.032, 0.01)
    put([(-0.72, 0.42), (-0.7, 0.68), (-0.5, 0.52)], "cat", 0.036)
    put([(-0.4, 0.54), (-0.24, 0.68), (-0.22, 0.42)], "cat", 0.036)
    put(ellipse(-0.47, 0.32, 0.29, 0.24), "cat", 0.05)
    put(ellipse(-0.47, 0.22, 0.12, 0.09, 16), "card", 0.082, 0.012)
    put(ellipse(-0.47, 0.27, 0.03, 0.022, 10), "curtain", 0.096, 0.012)
    for s in (-1, 1):
        put(stroke([(-0.47 + s * 0.08, 0.35), (-0.47 + s * 0.13, 0.325), (-0.47 + s * 0.18, 0.355)], 0.02, 0.02), "ink", 0.082, 0.01)
    put(stroke([(0.58, 0.14), (0.3, 0.05), (-0.1, 0.07), (-0.24, 0.1)], 0.13, 0.1), "cat2", 0.05)


# ---------------------------------------------------------------------------- travel: the harbour
def _travel_back():
    p = Print([(5.1, (36, 104, 160)), (3.2, (96, 176, 200)), (1.9, (206, 228, 214)), (1.0, (255, 224, 178)), (0.0, (255, 206, 160))])
    p.disc(-0.2, 1.35, 0.5, (255, 246, 214))
    p.rays(-0.2, 1.35, 16, (255, 248, 224), 0.2, 0.55, 5.0)
    return p.mottle(0.08, 13).done()


def _sea(profile_y, seed, n=9, h=0.09):
    """A strip of waves with curling crests."""
    rng = np.random.default_rng(seed)
    out = [(-2.12, -0.02), (2.12, -0.02)]
    w = 4.24 / n
    off = rng.uniform(0, 1)
    pts = [(2.12, profile_y, 1)]
    for k in range(n + 1, -2, -1):
        x = -2.12 + (k + off) * w
        for dx, dy in ((0.5, 0.0), (0.12, h), (-0.12, h * 0.9)):
            if -2.12 < x + dx * w < 2.12:
                pts.append((x + dx * w, profile_y + dy))
    pts.append((-2.12, profile_y, 1))
    return out + smooth(pts, 4, closed=False)


def _cut_travel(c: Cutter):
    c.layer("clouds", -2.02, hung=True)
    hung_cloud(c, -1.45, 3.05, 0.95, 0.34, 11)
    hung_cloud(c, 1.55, 2.75, 1.0, 0.3, 12)
    # an aeroplane and its trail
    x, y = -1.2, 4.35
    c.put(stroke([(x + 0.85, y - 0.42), (x + 0.45, y - 0.2), (x + 0.1, y - 0.04)], 0.02, 0.07), "cloud", 0.0, 0.02)
    a = 2.72
    c.put(move([(0.0, 0.02), (0.2, 0.4), (0.32, 0.4), (0.24, 0.02)], x, y, 1.0, a), "steel2", 0.02, 0.02)
    c.put(move(stroke([(-0.42, 0.02), (0.1, 0.0), (0.46, -0.02)], 0.1, 0.17), x, y, 1.0, a), "hull", 0.035)
    c.put(move([(-0.42, 0.0), (-0.52, -0.22), (-0.42, -0.22), (-0.26, -0.02)], x, y, 1.0, a), "red", 0.04, 0.03)
    c.put(move([(0.0, 0.0), (-0.2, 0.46), (-0.06, 0.46), (0.26, 0.0)], x, y, 1.0, a), "steel2", 0.075, 0.02)
    for k in range(5):
        c.put(move(ellipse(-0.2 + 0.12 * k, -0.035, 0.022, n=10), x, y, 1.0, a), "sea2", 0.072, 0.008)
    c.layer("isles", -1.9)
    c.put(ridge([(-2.1, 1.2), (-1.7, 1.75), (-1.35, 1.4), (-1.0, 1.7), (-0.5, 0.9), (0.9, 0.85), (1.3, 1.45), (1.6, 1.2), (1.85, 1.5), (2.1, 1.3)]), "far")
    c.put(_sea(0.82, 1, 13, 0.05), "sea3", 0.036)
    c.layer("ship", -1.35).put(_sea(0.55, 2, 11, 0.07), "sea2", 0.09)
    # a tall ship
    x = -1.35
    hull = smooth([(x - 0.78, 0.95, 1), (x + 0.86, 1.02, 1), (x + 0.6, 0.62), (x + 0.45, 0.42, 1), (x - 0.55, 0.42, 1), (x - 0.7, 0.66)])
    c.put(hull, "wood", 0.0, 0.05)
    c.put([(x - 0.77, 0.86), (x + 0.77, 0.9), (x + 0.72, 0.82), (x - 0.76, 0.78)], "red", 0.05, 0.012)
    c.put(rrect(x - 0.76, 0.93, 0.36, 0.16, 0.02), "wood", 0.0, 0.05)
    c.put(stroke([(x + 0.8, 0.98), (x + 1.12, 1.2)], 0.035, 0.02, curve=False), "mast", 0.0, 0.02)
    for mx, top in ((-0.32, 2.45), (0.26, 2.75)):
        c.put(stroke([(x + mx, 0.95), (x + mx, top)], 0.05, 0.03, curve=False), "mast", 0.0, 0.03)
        for y0, y1, w in ((1.14, 1.72, 0.29), (1.78, 2.22, 0.23), (2.27, 2.55, 0.16)):
            if y1 > top - 0.05:
                continue
            sail = smooth([(x + mx - w, y0, 1), (x + mx, y0 + 0.07), (x + mx + w, y0, 1), (x + mx + w * 0.92, (y0 + y1) / 2), (x + mx + w * 0.86, y1, 1),
                           (x + mx - w * 0.86, y1, 1), (x + mx - w * 0.8, (y0 + y1) / 2)])
            c.put(sail, "sail", 0.04, 0.024)
        c.put([(x + mx, top), (x + mx, top + 0.16), (x + mx - 0.24, top + 0.09)], "red", 0.01, 0.02)
    c.put([(x + 0.34, 1.12), (x + 1.08, 1.2), (x + 0.32, 2.3)], "sail", 0.02, 0.02)
    c.layer("light", -0.95).put(_sea(0.32, 3, 9, 0.08), "sea", 0.12)
    # the lighthouse on its rock
    x = 1.48
    rock = [(x - 0.72, 0.0), (x + 0.64, 0.0), (x + 0.6, 0.35), (x + 0.36, 0.62), (x + 0.1, 0.72), (x - 0.25, 0.7), (x - 0.5, 0.44)]
    c.put(rock, "rock", 0.0, 0.05)
    c.put([(x - 0.2, 0.0), (x + 0.64, 0.0), (x + 0.58, 0.33), (x + 0.2, 0.5)], "rock2", 0.05, 0.014)

    def wall(y0, y1):
        a0, a1 = 0.3 - 0.11 * (y0 - 0.66) / 1.6, 0.3 - 0.11 * (y1 - 0.66) / 1.6
        return [(x - a0, y0), (x + a0, y0), (x + a1, y1), (x - a1, y1)]

    c.put(wall(0.66, 2.26), "hull", 0.02, 0.05)
    for y0 in (0.98, 1.62):
        c.put(wall(y0, y0 + 0.32), "red", 0.07, 0.012)
    c.put(smooth([(x - 0.08, 0.68, 1), (x + 0.08, 0.68, 1), (x + 0.08, 0.9), (x, 0.97), (x - 0.08, 0.9)]), "wood", 0.085, 0.012)
    for wy in (1.38, 2.05):
        c.put(rrect(x - 0.045, wy, 0.09, 0.13, 0.04), "wood", 0.085, 0.01)
    c.put(rrect(x - 0.28, 2.24, 0.56, 0.07, 0.02), "wood", 0.08, 0.03)
    c.put(rrect(x - 0.15, 2.31, 0.3, 0.32, 0.02), "lamp", 0.03, 0.03)
    c.put(rrect(x - 0.015, 2.31, 0.03, 0.32, 0.0), "wood", 0.06, 0.014)
    c.put(smooth([(x - 0.22, 2.62, 1), (x + 0.22, 2.62, 1), (x + 0.12, 2.8), (x, 2.88), (x - 0.12, 2.8)]), "red", 0.07, 0.02)
    c.put(ellipse(x, 2.91, 0.035, n=12), "wood", 0.07, 0.02)
    c.layer("quay", 0.56)
    # a trunk, ready to go, and a coil of rope
    x = 1.6
    c.put(rrect(x - 0.42, 0.0, 0.84, 0.5, 0.05), "case", 0.0, 0.05)
    c.put(rrect(x - 0.12, 0.47, 0.24, 0.1, 0.04), "wood", 0.0, 0.03)
    for dx in (-0.27, 0.2):
        c.put(rrect(x + dx, 0.0, 0.07, 0.5, 0.01), "strap", 0.05, 0.014)
        c.put(rrect(x + dx - 0.01, 0.28, 0.09, 0.07, 0.01), "brass", 0.064, 0.012)
    c.put(move(rrect(-0.09, -0.06, 0.18, 0.12, 0.01), x - 0.05, 0.36, 1.0, 0.2), "sail", 0.05, 0.008)
    c.put(ellipse(x + 0.02, 0.17, 0.08), "red", 0.05, 0.008)
    for x, r in ((-1.72, 0.27), (-1.72, 0.19), (-1.72, 0.11)):
        c.put(ellipse(x, 0.27, r), "rope" if r != 0.19 else "rope2", 0.0 + (0.27 - r) * 0.25, 0.03)
    c.put(stroke([(-1.48, 0.12), (-1.3, 0.03), (-1.12, 0.05)], 0.06, 0.05), "rope", 0.0, 0.03)


# ---------------------------------------------------------------------------- the six
_INKED = {"ink": Ink((38, 30, 44)), "cloud": Ink((255, 252, 244), (236, 232, 230)), "cloud2": Ink((214, 222, 230), (190, 204, 220))}

PLACES: dict[str, Place] = {p.name: p for p in (
    Place("Animals", "The savannah", {
        **_INKED, "far": Ink((214, 128, 78), (176, 88, 66)), "leafy": Ink((166, 104, 62)), "leafy2": Ink((146, 88, 58)),
        "mid": Ink((226, 158, 74), (190, 112, 56)), "leaf": Ink((92, 122, 62), (58, 90, 58)), "leaf2": Ink((66, 98, 60), (46, 76, 56)),
        "bark": Ink((112, 70, 52), (84, 52, 44)), "near": Ink((236, 184, 88), (206, 142, 62)),
        "hide": Ink((250, 206, 118), (240, 180, 88)), "hide2": Ink((232, 176, 90), (206, 142, 70)), "patch": Ink((176, 94, 48)),
        "mane": Ink((122, 66, 42)), "muzzle": Ink((214, 164, 118)), "eleph": Ink((142, 150, 172), (112, 118, 146)),
        "eleph2": Ink((116, 122, 148), (92, 98, 126)), "ear": Ink((214, 158, 160), (190, 132, 142)), "tusk": Ink((255, 248, 228)),
        "grass": Ink((206, 176, 74), (140, 118, 54)), "grass2": Ink((160, 150, 66), (96, 98, 50)), "bird": Ink((58, 70, 84))},
        _cut_animals, _animals_back, Ink((224, 168, 78), (198, 130, 58), "speckle", (170, 106, 48), 24), lamp=(255, 206, 150)),
    Place("Space", "The moon", {
        **_INKED, "ring": Ink((255, 206, 140), (240, 160, 110)), "ring2": Ink((214, 128, 110)), "planet": Ink((255, 150, 110), (214, 84, 110)),
        "band": Ink((255, 188, 140)), "band2": Ink((234, 112, 104)), "sea": Ink((70, 160, 220), (40, 100, 180)), "land": Ink((130, 210, 130)),
        "star": Ink((255, 236, 170), glow=1.0), "far": Ink((122, 98, 170), (86, 66, 134)), "mid": Ink((168, 146, 204), (124, 102, 170)),
        "near": Ink((214, 200, 230), (176, 158, 206)), "crater": Ink((142, 120, 184)), "pit": Ink((92, 74, 138)),
        "hull": Ink((250, 246, 240), (222, 218, 226)), "nose": Ink((238, 84, 74), (206, 54, 66)), "fin": Ink((226, 72, 70), (186, 46, 62)),
        "steel": Ink((176, 186, 208), (128, 138, 168)), "window": Ink((150, 230, 255), (90, 180, 240), glow=0.7),
        "foil": Ink((255, 200, 90), (222, 150, 54), "stripes", (255, 224, 140), 14), "rock": Ink((186, 170, 214), (140, 122, 176)),
        "rock2": Ink((150, 132, 186))},
        _cut_space, _space_back, Ink((196, 180, 218), (166, 148, 200), "speckle", (132, 112, 172), 30), lamp=(255, 218, 190), power=0.62,
        glow=((1.5, 1.6, 0.0, (140, 210, 255), 1.1, 3.0),)),
    Place("Food", "The picnic", {
        **_INKED, "dough": Ink((244, 192, 120), (222, 158, 88)), "icing": Ink((255, 142, 170), (240, 104, 146)), "hole": Ink((150, 206, 212)),
        "sprinkle": Ink((92, 120, 220)), "mint": Ink((150, 226, 196), (104, 196, 168)), "lemon": Ink((255, 224, 96)),
        "cream": Ink((255, 250, 238), (244, 232, 214)), "cream2": Ink((255, 236, 214), (250, 204, 186)), "china": Ink((236, 244, 250), (190, 210, 226)),
        "sponge": Ink((250, 214, 142), (232, 184, 108)), "jam": Ink((214, 50, 74)), "flame": Ink((255, 226, 130), (255, 160, 60), glow=1.6),
        "wafer": Ink((236, 176, 98), (208, 140, 70), "check", (190, 118, 56), 12), "vanilla": Ink((255, 240, 196), (248, 218, 158)),
        "cherry": Ink((226, 44, 62), (176, 24, 50)), "stem": Ink((92, 120, 60)), "cup": Ink((92, 176, 206), (62, 140, 180)),
        "berry": Ink((240, 66, 70), (206, 34, 58)), "leaf": Ink((104, 178, 84), (72, 146, 76)), "rind": Ink((74, 158, 92), (50, 124, 80)),
        "melon": Ink((255, 116, 116), (244, 84, 100))},
        _cut_food, _food_back, Ink((255, 250, 242), None, "check", (232, 84, 88), 10), lamp=(255, 224, 190), power=1.0),
    Place("Nature", "The mountain wood", {
        **_INKED, "far": Ink((132, 168, 188), (112, 150, 166)), "snow": Ink((252, 252, 250), (228, 238, 244)), "mid": Ink((122, 172, 122), (90, 142, 106)),
        "water": Ink((150, 220, 236), (84, 172, 212)), "pine": Ink((40, 122, 98), (22, 86, 78)), "pine2": Ink((74, 152, 104), (46, 120, 92)),
        "bark": Ink((126, 84, 58), (96, 62, 48)), "near": Ink((112, 178, 88), (72, 136, 72)), "fox": Ink((244, 134, 58), (222, 98, 44)),
        "fox2": Ink((186, 78, 42)), "grass": Ink((132, 196, 84), (72, 140, 66)), "grass2": Ink((84, 160, 78), (44, 108, 62)),
        "stalk": Ink((250, 240, 222), (226, 208, 182)), "toad": Ink((236, 66, 58), (196, 36, 50))},
        _cut_nature, _nature_back, Ink((120, 184, 92), (86, 152, 76), "speckle", (164, 214, 110), 34), lamp=(255, 226, 184)),
    Place("Home", "The fireside", {
        **_INKED, "frame": Ink((246, 240, 226), (226, 216, 198)), "night": Ink((26, 34, 88), (66, 66, 140)), "moon": Ink((255, 244, 206), glow=0.9),
        "curtain": Ink((206, 74, 72), (166, 44, 58)), "curtain2": Ink((150, 36, 52)), "brass": Ink((226, 176, 92), (186, 132, 62)),
        "frame2": Ink((132, 80, 54), (96, 54, 42)), "sea": Ink((160, 210, 220), (70, 140, 170)), "pic": Ink((250, 206, 130), (226, 124, 96)),
        "bricks": Ink((190, 98, 76), (150, 68, 60), "bricks", (222, 176, 150), 14), "stone": Ink((236, 224, 204), (206, 190, 168)),
        "soot": Ink((58, 30, 34), (112, 40, 28)), "fire": Ink((255, 176, 60), (255, 96, 30), glow=1.9), "fire2": Ink((255, 240, 160), (255, 196, 80), glow=2.6),
        "log": Ink((124, 78, 52), (90, 52, 40)), "shade": Ink((255, 226, 160), (255, 190, 110), glow=1.0), "velvet": Ink((46, 140, 128), (26, 100, 100)),
        "velvet2": Ink((66, 164, 146), (40, 124, 116)), "cushion": Ink((250, 196, 90), (238, 160, 70), "dots", (255, 240, 210), 10),
        "cat": Ink((240, 158, 82), (224, 128, 62)), "cat2": Ink((196, 98, 48))},
        _cut_home, _home_back, Ink((166, 104, 66), (140, 82, 54), "planks", (98, 54, 40), 9), lamp=(255, 202, 150), power=0.6,
        glow=((1.35, 0.6, -0.9, (255, 140, 50), 3.2, 3.6), (-1.85, 1.9, -0.7, (255, 196, 120), 1.6, 2.6))),
    Place("Travel", "The harbour", {
        **_INKED, "far": Ink((118, 150, 184), (152, 176, 196)), "sea": Ink((36, 134, 164), (20, 96, 136)), "sea2": Ink((62, 160, 184), (36, 124, 160)),
        "sea3": Ink((112, 190, 200), (74, 158, 182)), "hull": Ink((252, 248, 240), (226, 224, 226)), "red": Ink((230, 76, 66), (198, 48, 58)),
        "steel2": Ink((190, 202, 218), (150, 166, 190)), "wood": Ink((134, 80, 52), (92, 50, 40)), "mast": Ink((176, 122, 76), (138, 88, 58)),
        "sail": Ink((255, 248, 230), (240, 222, 190)), "rock": Ink((140, 132, 140), (96, 92, 108)), "rock2": Ink((112, 106, 122)),
        "lamp": Ink((255, 244, 180), (255, 214, 110), glow=2.2), "case": Ink((206, 132, 74), (170, 98, 56)), "strap": Ink((96, 56, 42)),
        "brass": Ink((250, 206, 110)), "rope": Ink((232, 200, 146), (206, 168, 112)), "rope2": Ink((196, 156, 104))},
        _cut_travel, _travel_back, Ink((206, 164, 112), (178, 132, 86), "planks", (128, 88, 58), 8), lamp=(255, 226, 190),
        glow=((1.48, 2.45, -0.4, (255, 226, 150), 1.8, 2.8),)),
)}
