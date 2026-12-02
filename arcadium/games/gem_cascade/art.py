"""Procedural gem sprites: six colours, six different cuts, faceted and lit from the top left."""

from __future__ import annotations

import math

import pygame

from ...gfx import draw, theme
from .board import BOMB, KINDS, LINE_H, LINE_V, PRISM

# (name, colour, shape) - every gem differs in BOTH colour and silhouette
GEMS = [
    ("Ruby", (255, 84, 150), "round"),
    ("Topaz", (84, 208, 255), "diamond"),
    ("Citrine", (255, 204, 64), "triangle"),
    ("Emerald", (70, 222, 128), "emerald"),
    ("Amethyst", (164, 112, 255), "hexagon"),
    ("Sunstone", (255, 132, 56), "star"),
]
COLORS = [g[1] for g in GEMS]
SS = 4                      # supersampling factor for smooth edges
LIGHT = math.radians(-125)  # light direction (screen angle), up and to the left


def _poly(shape: str):
    """Outline (unit radius) and the inner 'table' polygon for each cut."""
    if shape == "round":
        n = 14
        outer = [(math.cos(i * math.tau / n - math.pi / 2), math.sin(i * math.tau / n - math.pi / 2)) for i in range(n)]
        return outer, 0.56
    if shape == "diamond":
        return [(0, -1.04), (0.8, 0), (0, 1.04), (-0.8, 0)], 0.5
    if shape == "triangle":
        pts = [(0, -1.0), (1.0, 0.78), (-1.0, 0.78)]
        cy = sum(p[1] for p in pts) / 3
        return [(x, y - cy) for x, y in pts], 0.5
    if shape == "emerald":
        a, b, k = 0.84, 0.84, 0.42
        return [(-a + k, -b), (a - k, -b), (a, -b + k), (a, b - k), (a - k, b), (-a + k, b), (-a, b - k), (-a, -b + k)], 0.56
    if shape == "hexagon":
        n = 6
        return [(math.cos(i * math.tau / n), math.sin(i * math.tau / n)) for i in range(n)], 0.58
    # star
    pts = []
    for i in range(10):
        r = 1.08 if i % 2 == 0 else 0.56
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((math.cos(a) * r, math.sin(a) * r))
    return pts, 0.42


def _facet_color(base, ang):
    """Brightness from the facet's orientation relative to the light."""
    k = 0.5 + 0.5 * math.cos(ang - LIGHT)
    f = 0.5 + 0.95 * k
    return theme.shade(base, f) if f <= 1 else theme.mix(base, (255, 255, 255), min(0.75, (f - 1) * 0.8))


def _draw_faceted(surf, cx, cy, r, outer, table_k, base, rim=None):
    """Draw the cut: dark rim, one quad per edge, a bright table in the middle."""
    n = len(outer)
    pts = [(cx + x * r, cy + y * r) for x, y in outer]
    tab = [(cx + x * r * table_k, cy + y * r * table_k) for x, y in outer]
    pygame.draw.polygon(surf, rim or theme.shade(base, 0.45), pts)
    inset = [(cx + x * r * 0.93, cy + y * r * 0.93) for x, y in outer]
    for i in range(n):
        j = (i + 1) % n
        mx = (outer[i][0] + outer[j][0]) / 2
        my = (outer[i][1] + outer[j][1]) / 2
        ang = math.atan2(my, mx)
        col = _facet_color(base, ang)
        pygame.draw.polygon(surf, col, [inset[i], inset[j], tab[j], tab[i]])
        # a thin bright edge on lit facets gives the cut some sparkle
        if math.cos(ang - LIGHT) > 0.55:
            pygame.draw.line(surf, theme.mix(col, (255, 255, 255), 0.55), inset[i], inset[j], max(1, int(r * 0.035)))
    top = theme.mix(base, (255, 255, 255), 0.42)
    bottom = theme.mix(base, (255, 255, 255), 0.1)
    pygame.draw.polygon(surf, bottom, tab)
    # upper-left half of the table is brighter: clip a smaller polygon toward the light
    lit = [(cx + x * r * table_k * 0.72 - r * 0.05, cy + y * r * table_k * 0.72 - r * 0.06) for x, y in outer]
    pygame.draw.polygon(surf, top, lit)


def _sparkle(surf, x, y, r, alpha=235):
    pts = []
    for i in range(8):
        rr = r if i % 2 == 0 else r * 0.22
        a = -math.pi / 2 + i * math.pi / 4
        pts.append((x + math.cos(a) * rr, y + math.sin(a) * rr))
    layer = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    pygame.draw.polygon(layer, (255, 255, 255, alpha), pts)
    surf.blit(layer, (0, 0))


def _arrow(surf, cx, cy, r, direction, color):
    """Solid arrow triangle pointing along ``direction`` (dx, dy) from the centre."""
    dx, dy = direction
    tip = (cx + dx * r, cy + dy * r)
    px, py = -dy, dx
    base = (cx + dx * r * 0.35, cy + dy * r * 0.35)
    w = r * 0.42
    pygame.draw.polygon(surf, color, [tip, (base[0] + px * w, base[1] + py * w), (base[0] - px * w, base[1] - py * w)])


def _burst(surf, cx, cy, r, color):
    pts = []
    for i in range(16):
        rr = r if i % 2 == 0 else r * 0.45
        a = -math.pi / 2 + i * math.pi / 8
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    pygame.draw.polygon(surf, color, pts)


def pad_for(size: int) -> int:
    return max(4, size // 8)


def _build(kind: int, special: int, size: int, phase: int) -> pygame.Surface:
    pad = pad_for(size)
    total = size + pad * 2
    big = pygame.Surface((total * SS, total * SS), pygame.SRCALPHA)
    cx = cy = total * SS / 2
    r = size * SS / 2
    # soft contact shadow, drawn first so the gem sits on top of it
    shadow = pygame.Surface(big.get_size(), pygame.SRCALPHA)
    pygame.draw.ellipse(shadow, (0, 0, 0, 90), (cx - r * 0.86, cy + r * 0.52, r * 1.72, r * 0.62))
    big.blit(shadow, (0, 0))
    if special == PRISM:
        outer = [(math.cos(i * math.tau / 8 + math.pi / 8), math.sin(i * math.tau / 8 + math.pi / 8)) for i in range(8)]
        pts = [(cx + x * r, cy + y * r) for x, y in outer]
        pygame.draw.polygon(big, (240, 244, 255), pts)
        for i in range(8):
            j = (i + 1) % 8
            col = COLORS[(i + phase) % KINDS if i < 6 else (i + phase + 3) % KINDS]
            col = theme.mix(col, (255, 255, 255), 0.25)
            tip = (cx + outer[i][0] * r * 0.93, cy + outer[i][1] * r * 0.93)
            tip2 = (cx + outer[j][0] * r * 0.93, cy + outer[j][1] * r * 0.93)
            pygame.draw.polygon(big, col, [tip, tip2, (cx, cy)])
        pygame.draw.polygon(big, (255, 255, 255), [(cx + x * r * 0.44, cy + y * r * 0.44) for x, y in outer])
        pygame.draw.polygon(big, (255, 255, 255), pts, max(2, int(r * 0.07)))
        _sparkle(big, cx - r * 0.1, cy - r * 0.1, r * 0.5, 255)
    else:
        name, base, shape = GEMS[kind]
        outer, tk = _poly(shape)
        rim = theme.mix(base, (255, 255, 255), 0.7) if special else None
        _draw_faceted(big, cx, cy, r, outer, tk, base, rim)
        if special == LINE_H:
            for d in ((-1, 0), (1, 0)):
                _arrow(big, cx, cy, r * 0.62, d, (255, 255, 255))
        elif special == LINE_V:
            for d in ((0, -1), (0, 1)):
                _arrow(big, cx, cy, r * 0.62, d, (255, 255, 255))
        elif special == BOMB:
            pygame.draw.circle(big, theme.shade(base, 0.35), (cx, cy), r * 0.46)
            _burst(big, cx, cy, r * 0.5, (255, 255, 255))
            pygame.draw.circle(big, base, (cx, cy), r * 0.17)
        else:
            _sparkle(big, cx - r * 0.38, cy - r * 0.42, r * 0.26, 220)
            # a small glint on the opposite lower edge
            pygame.draw.circle(big, (255, 255, 255, 150), (cx + r * 0.42, cy + r * 0.38), r * 0.05)
    return pygame.transform.smoothscale(big, (total, total))


def gem_sprite(kind: int, special: int, size: int, phase: int = 0) -> pygame.Surface:
    """Cached gem sprite (size = gem diameter; the surface adds padding for the shadow)."""
    if special != PRISM:
        phase = 0
    else:
        kind = 0
    return draw.cached(("gem", kind, special, size, phase), lambda: _build(kind, special, size, phase))


def halo(color, radius: int, strength: float = 0.5) -> pygame.Surface:
    return draw.glow_surface(radius, color, strength)
