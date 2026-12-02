"""Vector-style drawing helpers for Astro Drift: neon outlines, wrap ghosts, rock shapes."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...gfx import theme

BG = (6, 8, 18)
ROCK_COLORS = [(120, 205, 255), (140, 240, 200), (255, 220, 130)]   # large, medium, small
ROCK_RADIUS = [46.0, 26.0, 14.0]


def rock_shape(rnd: random.Random) -> list[tuple[float, float]]:
    """A jagged unit polygon: noisy radius, plus one deep bite for a distinct silhouette."""
    n = rnd.randint(9, 13)
    bite = rnd.randrange(n)
    pts = []
    for i in range(n):
        a = (i + rnd.uniform(-0.25, 0.25)) / n * math.tau
        r = rnd.uniform(0.74, 1.12)
        if i == bite:
            r = rnd.uniform(0.5, 0.62)
        pts.append((math.cos(a) * r, math.sin(a) * r))
    return pts


def ghosts(x: float, y: float, r: float):
    """Yield the positions to draw an object at: itself plus wrapped copies near the edges."""
    yield x, y
    dx = WIDTH if x < r else -WIDTH if x > WIDTH - r else 0
    dy = HEIGHT if y < r else -HEIGHT if y > HEIGHT - r else 0
    if dx:
        yield x + dx, y
    if dy:
        yield x, y + dy
    if dx and dy:
        yield x + dx, y + dy


def halo_color(color, k: float = 0.4):
    """Dim version of an outline colour used as a cheap bloom underlay."""
    return theme.mix(BG, color, k)


def neon_poly(surf, color, pts, width: int = 2, closed: bool = True, halo: bool = True):
    if halo:
        pygame.draw.lines(surf, halo_color(color), closed, pts, width + 4)
    pygame.draw.lines(surf, color, closed, pts, width)


def neon_line(surf, color, a, b, width: int = 2, halo: bool = True):
    if halo:
        pygame.draw.line(surf, halo_color(color), a, b, width + 4)
    pygame.draw.line(surf, color, a, b, width)


def xform(pts, x, y, ang, scale=1.0):
    ca, sa = math.cos(ang), math.sin(ang)
    return [(x + (px * ca - py * sa) * scale, y + (px * sa + py * ca) * scale) for px, py in pts]


SHIP_PTS = [(22, 0), (-15, 13), (-8, 0), (-15, -13)]
SAUCER_TOP = [(-16, 3), (-9, -4), (9, -4), (16, 3)]
SAUCER_BODY = [(-24, 3), (-16, 10), (16, 10), (24, 3)]


def wrapped_delta(a: float, b: float, size: float) -> float:
    """Shortest signed distance from a to b on a wrapping axis."""
    d = (b - a) % size
    return d - size if d > size / 2 else d
