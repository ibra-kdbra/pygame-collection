"""Hex Pulse's rules as small moving drawings: what a place asks, seen from above, over and over."""

from __future__ import annotations

import math

from ...shell import kit
from .render import C30, SECTOR

LOOP = 2.8                 # seconds one goes round
ORBIT = 0.36               # how far out the craft flies, of the drawing's size
UP = 4                     # the side at the top


def _ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def ring(c, x: float, y: float, r: float, sides, width: float, color, turn: float = 0.0) -> None:
    """Some sides of a hexagon whose sides are ``r`` from its middle; side 4 is at the top."""
    q = r / C30
    for s in sides:
        a, b = turn + s * SECTOR, turn + (s + 1) * SECTOR
        c.line(x + math.cos(a) * q, y + math.sin(a) * q, x + math.cos(b) * q, y + math.sin(b) * q, width, color)


def craft(c, x: float, y: float, size: float, way: float, color) -> None:
    """The craft, pointing ``way``."""
    p = [(x + math.cos(way + d) * size * k, y + math.sin(way + d) * size * k) for d, k in ((0.0, 1.0), (2.45, 0.85), (-2.45, 0.85))]
    for (x0, y0), (x1, y1) in zip(p, p[1:] + p[:1], strict=True):
        c.line(x0, y0, x1, y1, size * 0.42, color)


def rule(c, x: float, y: float, size: float, place: int, t: float, accent, a: float = 1.0, still: bool = False) -> None:
    """What ``place`` asks. With ``still`` it stands at the moment that explains most."""
    u = 0.34 if still else (t / LOOP) % 1.0
    show = a if still else a * min(1.0, u / 0.08, (1 - u) / 0.08)
    wall, thick = (*accent, int(255 * show)), size * 0.085
    far = lambda at: size * (ORBIT + 0.10 + (at - u) * 1.15)  # noqa: E731    where a wall is that arrives at ``at``
    ring(c, x, y, size, range(6), 1.6, (*kit.TEXT, int(60 * a)))
    ring(c, x, y, size * 0.13, range(6), size * 0.05, (*accent, int(255 * a)))

    def walls(at: float, gaps, turn: float = 0.0, k: float = 1.0) -> None:
        r = far(at)
        if size * 0.2 < r < size * 0.94:
            ring(c, x, y, r, [s for s in range(6) if s not in gaps], thick, (*accent, int(wall[3] * k)), turn)

    top = (UP + 0.5) * SECTOR
    way = top
    if place == 0:                                       # one gap: be there
        walls(0.62, (UP,))
        way = top - 2 * SECTOR * (1 - _ease((u - 0.12) / 0.34))
    elif place == 1:                                     # the ring turns one side on its way in
        k = _ease((u - 0.3) / 0.12)
        walls(0.7, (UP,), -SECTOR * (1 - k))
        way = top - SECTOR * (1 - _ease((u - 0.36) / 0.16))
    elif place == 2:                                     # the thin side breaks
        r, hit = far(0.55), u >= 0.55
        walls(0.55, (UP,))
        if not hit and r < size * 0.94:
            ring(c, x, y, r, (UP,), size * 0.03, (*kit.TEXT, int(230 * show)))
        elif hit:
            k = min(1.0, (u - 0.55) / 0.2)
            for i in range(5):
                q = top + (i - 2) * 0.16
                d = size * (ORBIT + 0.12 + 0.3 * k * (1 + 0.2 * (i % 2)))
                c.circle(x + math.cos(q) * d, y + math.sin(q) * d, size * 0.03, (*kit.TEXT, int(230 * show * (1 - k))))
    elif place == 3:                                     # a long wall, and the lane through it
        for i in range(6):
            walls(0.4 + i * 0.085, (UP,), k=1.0 if i == 0 else 0.55)
        way = top - 2 * SECTOR * (1 - _ease((u - 0.06) / 0.26))
    else:                                                # and then the way out is on the other side
        walls(0.36, (UP,))
        walls(0.9, (UP - 3,))
        way = top + 3 * SECTOR * _ease((u - 0.5) / 0.28)
    craft(c, x + math.cos(way) * size * ORBIT, y + math.sin(way) * size * ORBIT, size * 0.11, way, (*kit.TEXT, int(255 * a)))
