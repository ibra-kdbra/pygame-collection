"""Skyline Stack's rules: how the slab slides, and what is left of it when it is dropped.

Plain numbers, no drawing: the classic window, the engine window and the tools all play by these. A place is ``(x, z)``, and
``axis`` 0 slides along x, 1 along z. Heights are in the same units: a floor is ``SLAB_H`` tall and the first one ``START_SIZE`` wide.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

SLAB_H = 0.62          # height of one floor
START_SIZE = 4.0       # footprint of the first slab (and the cap when slabs grow back)
AMP = 3.4              # how far the sliding slab swings either side of the tower
HOVER = 0.5            # gap between the sliding slab and the tower top
MIN_OVERLAP = 0.14     # less overlap than this counts as a miss
PERFECT = 0.14         # nearer to the middle than this is perfect
ZEN_PERFECT = 0.24
ZEN_FLOORS = 50
ZEN_MIN = 1.3          # in Zen a slab never gets thinner than this
GROW = 0.22            # how much a floor grows back after a chain of perfect landings,
GROW_HIGH = 0.2        # and what is left of that far above the edge of space,
WANES = 104            # so many floors further up
GROW_FROM = 3          # the chain it takes
START = math.pi / 2 - 0.55             # where in its swing a slab comes in, on either side
QUICK, FASTEST = 3.05, 4.6             # how fast it swings at floor 36 (radians a second), and in the end

HEIGHTS = {"street": 0, "rooftops": 8, "clouds": 18, "high": 30, "space": 46}      # from which floor each height of the climb begins
NAMES = {"street": "Street", "rooftops": "Rooftops", "clouds": "Clouds", "high": "High air", "space": "Edge of space"}
BEFORE, AFTER = 3.0, 1.0                                                           # the change to one starts so many floors before it, and ends so many after
ABOVE = 1.25           # how far above the roof the player looks
LIT_FROM, LIT_FOR = 1.5, 0.88          # when a run is over, light runs up the whole tower: so many seconds after, and for so long (engine window)


def tolerance(zen: bool = False) -> float:
    return ZEN_PERFECT if zen else PERFECT


def omega(floors: int, zen: bool = False) -> float:
    """How fast the slab swings (radians a second) above a tower of so many floors, not counting the ground floor: soon faster up
    to floor 36, and slowly from there on, for whoever gets that far."""
    quick = min(QUICK, 1.45 + 0.045 * floors)
    return quick * 0.62 if zen else min(FASTEST, quick + 0.015 * max(0, floors - 36))


def grow(floors: int) -> float:
    """How much a floor grows back, on a tower of so many: less and less above the edge of space, so that a run ends for the
    steadiest hands too."""
    return GROW * (1.0 - (1.0 - GROW_HIGH) * min(1.0, max(0, floors - HEIGHTS["space"]) / WANES))


def axis_of(floors: int) -> int:
    """Floor 1 slides along x, floor 2 along z, and so on."""
    return floors % 2


def swing(middle: float, phase: float) -> float:
    return middle + AMP * math.sin(phase)


def share(size) -> float:
    """How much of a full floor there is (0-1)."""
    return size[0] * size[1] / START_SIZE ** 2


def place(floors: int) -> str:
    """The height a tower of so many floors has reached."""
    return [k for k, first in HEIGHTS.items() if first <= max(0, floors)][-1]


def aside(phase: float, speed: float) -> tuple[float, bool]:
    """How many seconds a swinging slab is from the middle, and whether it has been there already (or is still on its way)."""
    s, c = math.sin(phase), math.cos(phase)
    return math.asin(min(1.0, abs(s))) / speed, s * c > 0


def climb(aim: float) -> float:
    """How many floors up the player's eye is, by the height it looks at."""
    return (aim - ABOVE) / SLAB_H - 1.0


def between(climb: float) -> tuple:
    """Where in the five heights a climb of so many floors is: the height it leaves, the next one, and how far the way between
    them has come (0-1, smoothly)."""
    names = list(HEIGHTS)
    for a, b in zip(names, names[1:], strict=False):
        if climb < HEIGHTS[b] + AFTER:
            x = min(1.0, max(0.0, (climb - HEIGHTS[b] + BEFORE) / (BEFORE + AFTER)))
            return a, b, x * x * (3 - 2 * x)
    return names[-1], names[-1], 0.0


@dataclass
class Drop:
    """What a dropped slab comes to. ``centre``/``size`` are the new floor's (as before, after a miss), and the rest is about the
    piece that falls: where it is along the axis and how long, or None when nothing falls."""

    kind: str                       # "perfect", "cut" or "miss"
    centre: list
    size: list
    axis: int
    side: int                       # which way it hung over: 1 or -1
    piece_at: float | None = None
    piece: float = 0.0
    share: float = 0.0              # how much of the slab was lost
    grew: bool = False


def drop(centre, size, axis: int, at: float, chain: int, zen: bool = False, floors: int = 0) -> Drop:
    """Let a slab go at ``at`` along ``axis``, over a floor with this ``centre`` and ``size``, after ``chain`` perfect drops, on a
    tower of so many ``floors``."""
    middle, long = centre[axis], size[axis]
    off = at - middle
    far = abs(off)
    d = Drop("cut", list(centre), list(size), axis, 1 if off >= 0 else -1)
    if far <= tolerance(zen):
        d.kind = "perfect"
        if chain + 1 >= GROW_FROM:
            for k in (0, 1):
                if d.size[k] < START_SIZE - 1e-6:
                    d.size[k] = min(START_SIZE, d.size[k] + (GROW if zen else grow(floors)))
                    d.grew = True
    elif far >= long - MIN_OVERLAP:
        d.kind = "miss"
        d.piece_at, d.piece = at, long
    else:
        d.size[axis] = long - far
        d.centre[axis] = middle + off / 2
        if zen and d.size[axis] < ZEN_MIN:
            d.size[axis] = ZEN_MIN
        d.piece_at, d.piece = middle + d.side * long / 2 + off / 2, far
        d.share = far / long
    return d
