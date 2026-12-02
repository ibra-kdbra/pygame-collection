"""Shared hexagon-world renderer, used by the game and by the launcher thumbnail.

Everything is expressed as sectors: the world has six, one per side of the
central hexagon. A wall row is ``(inner_apothem, thickness, solid_mask)`` where
bit ``k`` of the mask marks sector ``k`` as solid.
"""

from __future__ import annotations

import math

import pygame

from ...gfx import theme

SECTOR = math.pi / 3
C30 = math.cos(math.pi / 6)
HEX_A = 54.0          # apothem (centre to side) of the central hexagon
ORBIT = 92.0          # radius of the circle the player flies on


def corner_vectors(rot: float):
    """Unit vectors of the seven corner directions (the first one is repeated)."""
    return [(math.cos(rot + i * SECTOR), math.sin(rot + i * SECTOR)) for i in range(7)]


def draw_hexagon(surf, cx, cy, apothem, rot, fill=None, edge=None, width=3):
    r = apothem / C30
    pts = [(cx + math.cos(rot + i * SECTOR) * r, cy + math.sin(rot + i * SECTOR) * r) for i in range(6)]
    if fill is not None:
        pygame.draw.polygon(surf, fill, pts)
    if edge is not None:
        pygame.draw.polygon(surf, edge, pts, max(1, int(width)))


def draw_walls(surf, cx, cy, k, corners, rows, color, edge):
    """Draw hexagonal ring segments. ``k`` scales world units to pixels."""
    line_w = max(1, int(round(2.5 * min(1.0, k * 1.4))))
    for a, th, mask in rows:
        r_in = a * k / C30
        r_out = (a + th) * k / C30
        for s in range(6):
            if not (mask >> s) & 1:
                continue
            u0, u1 = corners[s], corners[s + 1]
            p0 = (cx + u0[0] * r_in, cy + u0[1] * r_in)
            p1 = (cx + u1[0] * r_in, cy + u1[1] * r_in)
            p2 = (cx + u1[0] * r_out, cy + u1[1] * r_out)
            p3 = (cx + u0[0] * r_out, cy + u0[1] * r_out)
            pygame.draw.polygon(surf, color, (p0, p1, p2, p3))
            pygame.draw.line(surf, edge, p0, p1, line_w)


def draw_player(surf, cx, cy, k, rot, angle, color, size=1.0):
    """The triangle, pointing away from the hexagon."""
    a = rot + angle
    dx, dy = math.cos(a), math.sin(a)
    px, py = cx + dx * ORBIT * k, cy + dy * ORBIT * k
    s = k * size
    tip = (px + dx * 12 * s, py + dy * 12 * s)
    bx, by = px - dx * 7 * s, py - dy * 7 * s
    left = (bx - dy * 9.5 * s, by + dx * 9.5 * s)
    right = (bx + dy * 9.5 * s, by - dx * 9.5 * s)
    pygame.draw.polygon(surf, color, (tip, left, right))
    pygame.draw.aalines(surf, color, True, (tip, left, right))
    return px, py


def mix(a, b, t):
    return theme.mix(a, b, max(0.0, min(1.0, t)))
