"""Track construction and stage palettes for Neon Highway.

A stage is a list of road segments. Each segment stores its curvature and the
elevation where it starts, which is all the projector needs. Stages are
assembled from curve and hill pieces and always start and end flat and
straight, so the next stage can be swapped in without a visible seam.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

SEG = 200            # world units per segment
ROAD = 2000          # road half width in world units
LANES = 3
RUMBLE = 3           # segments per rumble stripe colour
LEAD = 50            # flat straight at the start of a stage
TAIL = 160           # flat straight after the last gate
SECTION = 760        # base number of segments between checkpoints
SECTIONS = 4         # checkpoints per stage (the last one is the stage finish)

HILL_LOW, HILL_MED, HILL_HIGH = 18, 34, 52   # rise in segments' worth of height


def ease_in(a, b, t):
    return a + (b - a) * t * t


def ease_out(a, b, t):
    return a + (b - a) * (1 - (1 - t) * (1 - t))


def ease_in_out(a, b, t):
    return a + (b - a) * (-math.cos(t * math.pi) / 2 + 0.5)


@dataclass(frozen=True)
class Palette:
    name: str
    sky: tuple            # (top, mid, horizon)
    sun: tuple            # (top, bottom)
    mountain: tuple       # (fill, rim)
    city: tuple           # (fill, window a, window b)
    ground: tuple         # (a, b)
    road: tuple           # (a, b)
    rumble: tuple         # (a, b)
    lane: tuple
    haze: tuple           # colour distant things fade into
    accent: tuple         # (a, b) neon colours for props


PALETTES = [
    Palette("Sunset Strip",
            sky=((14, 6, 44), (104, 26, 118), (255, 108, 96)), sun=((255, 238, 130), (255, 64, 156)),
            mountain=((58, 18, 96), (255, 96, 206)), city=((26, 10, 56), (255, 204, 96), (96, 226, 255)),
            ground=((30, 10, 56), (38, 14, 68)), road=((46, 42, 76), (52, 48, 84)),
            rumble=((255, 72, 164), (236, 238, 255)), lane=(214, 240, 255), haze=(120, 34, 118),
            accent=((255, 80, 190), (90, 230, 255))),
    Palette("Teal Night",
            sky=((4, 10, 32), (10, 72, 116), (70, 232, 214)), sun=((255, 250, 190), (255, 160, 84)),
            mountain=((6, 40, 84), (64, 232, 232)), city=((8, 26, 52), (255, 222, 124), (255, 120, 204)),
            ground=((6, 26, 46), (8, 34, 58)), road=((30, 42, 66), (36, 50, 76)),
            rumble=((60, 232, 222), (240, 255, 255)), lane=(255, 240, 160), haze=(14, 84, 110),
            accent=((70, 240, 220), (255, 130, 210))),
    Palette("Violet Dusk",
            sky=((20, 8, 56), (128, 44, 164), (255, 176, 112)), sun=((255, 246, 176), (255, 112, 92)),
            mountain=((52, 22, 94), (255, 146, 226)), city=((24, 10, 58), (255, 190, 90), (150, 220, 255)),
            ground=((30, 12, 62), (38, 16, 74)), road=((48, 40, 80), (54, 46, 90)),
            rumble=((255, 174, 62), (255, 255, 255)), lane=(255, 230, 190), haze=(130, 52, 130),
            accent=((255, 170, 70), (170, 120, 255))),
    Palette("Crimson Run",
            sky=((26, 4, 22), (124, 18, 62), (255, 94, 44)), sun=((255, 232, 144), (255, 72, 44)),
            mountain=((52, 8, 42), (255, 74, 96)), city=((30, 6, 30), (255, 190, 80), (255, 120, 120)),
            ground=((36, 8, 30), (44, 12, 36)), road=((52, 36, 56), (60, 42, 64)),
            rumble=((255, 62, 62), (255, 232, 204)), lane=(255, 224, 130), haze=(120, 24, 52),
            accent=((255, 84, 70), (255, 200, 90))),
    Palette("Aurora Mile",
            sky=((4, 12, 36), (22, 96, 110), (160, 255, 178)), sun=((232, 255, 206), (84, 232, 176)),
            mountain=((8, 46, 64), (126, 255, 206)), city=((8, 30, 48), (255, 232, 140), (160, 190, 255)),
            ground=((6, 30, 42), (10, 38, 52)), road=((32, 46, 62), (38, 54, 72)),
            rumble=((130, 255, 176), (255, 255, 255)), lane=(230, 255, 210), haze=(30, 110, 110),
            accent=((130, 255, 190), (255, 140, 220))),
]


class Track:
    """One stage worth of road plus roadside props and checkpoint gates."""

    def __init__(self, stage: int, rng: random.Random | None = None):
        self.rng = rng or random.Random(random.getrandbits(32))
        self.stage = stage
        self.palette = PALETTES[(stage - 1) % len(PALETTES)]
        self.curve: list[float] = []
        self.y: list[float] = []             # y[i] = elevation at the start of segment i; y[n] closes the loop
        self.cur_y = 0.0                     # elevation where the next segment will start
        self.gates: list[int] = []
        self.section_len: list[int] = []
        self.props: dict[int, list] = {}
        self._build()
        self.n = len(self.curve)
        self.length = self.n * SEG

    # ------------------------------------------------------------------ pieces
    def _add(self, c: float, y: float) -> None:
        self.curve.append(c)
        self.y.append(y)

    def _road(self, enter: int, hold: int, leave: int, curve: float, hill: float) -> None:
        """Ease into a curve/hill, hold it, then ease back out (the building block of every stage)."""
        start = self.cur_y
        end = start + hill * SEG
        total = enter + hold + leave
        for k in range(enter):
            self._add(ease_in(0, curve, k / enter), ease_in_out(start, end, k / total))
        for k in range(hold):
            self._add(curve, ease_in_out(start, end, (enter + k) / total))
        for k in range(leave):
            self._add(ease_in_out(curve, 0, k / leave), ease_in_out(start, end, (enter + hold + k) / total))
        self.cur_y = end

    def _straight(self, n: int) -> None:
        self._road(n // 3, n - 2 * (n // 3), n // 3, 0, 0)

    def _random_piece(self, hard: float) -> None:
        rng = self.rng
        sign = rng.choice((-1, 1))
        mag = rng.choice((2, 2, 3, 4)) if hard < 0.35 else rng.choice((2, 3, 4, 4, 5, 6)) if hard < 0.75 else \
            rng.choice((3, 4, 5, 6, 6))
        n = rng.randint(24, 52)
        kind = rng.choices(("curve", "scurve", "hill", "hillcurve", "rolling", "straight"),
                           (30, 14 + 10 * hard, 18, 16, 12, 10))[0]
        if kind == "curve":
            self._road(n, n, n, sign * mag, 0)
        elif kind == "scurve":
            self._road(n, n, n, sign * mag, 0)
            self._road(n, n, n, -sign * max(2, mag - 1), 0)
        elif kind == "hill":
            h = rng.choice((HILL_LOW, HILL_MED, HILL_MED, HILL_HIGH))
            self._road(n, n, n, 0, h)
            self._road(n, n // 2, n, 0, -h)
        elif kind == "hillcurve":
            h = rng.choice((HILL_LOW, HILL_MED))
            self._road(n, n, n, sign * mag, h)
            self._road(n, n // 2, n, -sign * max(2, mag - 1), -h)
        elif kind == "rolling":
            for _ in range(rng.randint(2, 3)):
                self._road(n // 2, n // 2, n // 2, 0, rng.choice((HILL_LOW, HILL_LOW, HILL_MED)))
                self._road(n // 2, n // 2, n // 2, 0, -rng.choice((HILL_LOW, HILL_MED)))
        else:
            self._straight(n)

    def _build(self) -> None:
        hard = min(1.0, (self.stage - 1) / 6)
        self._straight(LEAD)
        scale = 1.0 + 0.06 * min(self.stage - 1, 5)
        for _ in range(SECTIONS):
            start = len(self.curve)
            target = int(SECTION * scale) - 40
            if self.stage == 1 and not self.gates:
                # stage 1 opens with a sharp bend so the lift-off warning has something to teach
                self._straight(30)
                self._road(36, 30, 36, self.rng.choice((-1, 1)) * 4, 0)
            while len(self.curve) - start < target:
                self._random_piece(hard)
            # settle to level ground so each gate is on a flat straight
            drop = self.cur_y / SEG
            self._road(18, 14, 18, 0, -drop)
            self._straight(24)
            self.gates.append(len(self.curve) - 10)
            self.section_len.append(len(self.curve) - start)
        self._road(40, 40, 40, 0, -self.cur_y / SEG)
        self._straight(TAIL - 120)
        # close the loop: the elevation after the last segment equals the first (0)
        self.y.append(0.0)
        self._place_props()

    # ------------------------------------------------------------------ scenery
    def _place_props(self) -> None:
        rng = self.rng
        n = len(self.curve)
        props = self.props

        def put(i, key, off, solid=True):
            props.setdefault(i, []).append((key, off, solid))

        i = LEAD + 8
        side = 1
        while i < n - TAIL + 60:
            put(i, rng.choice(("palm", "palm", "post")), side * rng.uniform(1.7, 2.1))
            if rng.random() < 0.55:
                put(i + rng.randint(2, 5), "pylon", -side * rng.uniform(1.3, 1.45), False)
            side = -side
            i += rng.randint(8, 15)
        # billboards further out, nearly always on a straight so they are readable
        i = LEAD + 40
        while i < n - TAIL:
            put(i, "sign", rng.choice((-1, 1)) * rng.uniform(2.5, 3.1), True)
            i += rng.randint(55, 100)
        # chevrons warn about the sharp bends
        for i in range(LEAD, n - TAIL, 4):
            c = self.curve[i]
            if abs(c) >= 3.4 and i % 8 == 0:
                put(i, "chev_r" if c > 0 else "chev_l", -math.copysign(1.45, c), False)
        for g in self.gates:
            put(g, "gate", 0.0, False)
            put(g, "pylon", 1.3, False)
            put(g, "pylon", -1.3, False)
