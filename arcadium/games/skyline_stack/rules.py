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
GROW = 0.22            # slab regrowth after a long perfect chain
GROW_FROM = 3          # the chain it takes

HEIGHTS = {"street": 0, "rooftops": 8, "clouds": 18, "high": 30, "space": 46}      # from which floor each height of the climb begins
NAMES = {"street": "Street", "rooftops": "Rooftops", "clouds": "Clouds", "high": "High air", "space": "Edge of space"}
BEFORE, AFTER = 3.0, 1.0                                                           # the change to one starts so many floors before it, and ends so many after
ABOVE = 1.25           # how far above the roof the player looks
LIT_FROM, LIT_FOR = 1.5, 0.88          # when a run is over, light runs up the whole tower: so many seconds after, and for so long (engine window)


def tolerance(zen: bool = False) -> float:
    return ZEN_PERFECT if zen else PERFECT


def omega(floors: int, zen: bool = False) -> float:
    """How fast the slab swings (radians a second) above a tower of so many floors, not counting the ground floor."""
    return min(3.05, 1.45 + 0.045 * floors) * (0.62 if zen else 1.0)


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


def drop(centre, size, axis: int, at: float, chain: int, zen: bool = False) -> Drop:
    """Let a slab go at ``at`` along ``axis``, over a floor with this ``centre`` and ``size``, after ``chain`` perfect drops."""
    middle, long = centre[axis], size[axis]
    off = at - middle
    far = abs(off)
    d = Drop("cut", list(centre), list(size), axis, 1 if off >= 0 else -1)
    if far <= tolerance(zen):
        d.kind = "perfect"
        if chain + 1 >= GROW_FROM:
            for k in (0, 1):
                if d.size[k] < START_SIZE - 1e-6:
                    d.size[k] = min(START_SIZE, d.size[k] + GROW)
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
