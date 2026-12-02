"""Twofold tile art: a colour AND a small pip pattern for every value.

Colour alone never says which number a tile is. Every doubling also changes the
band at the bottom of the tile: one shape for odd steps, two for even steps, and
a new shape family every two doublings (circle, triangle, square, diamond, star,
hexagon, plus, ring), so 2, 4, 8 and 16 look different even in greyscale.
"""

from __future__ import annotations

import math

import pygame

from ...gfx import draw, theme
from ...gfx.text import draw_vtext, fit_vtext

# colour per exponent (2 = exponent 1); steps are spaced in hue and in brightness
PALETTE = [
    (112, 132, 184),   # 2
    (84, 170, 255),    # 4
    (46, 206, 188),    # 8
    (72, 222, 128),    # 16
    (192, 232, 72),    # 32
    (255, 208, 64),    # 64
    (255, 150, 60),    # 128
    (255, 96, 96),     # 256
    (255, 92, 172),    # 512
    (200, 112, 255),   # 1024
    (255, 232, 140),   # 2048
    (126, 250, 226),   # 4096
    (236, 240, 255),   # 8192 and beyond
]
FAMILIES = ["circle", "triangle", "square", "diamond", "star", "hexagon", "plus", "ring"]
SS = 4


def exponent(value: int) -> int:
    return max(1, value.bit_length() - 1)


def tile_color(value: int):
    return PALETTE[min(exponent(value), len(PALETTE)) - 1]


def is_light(color) -> bool:
    return (color[0] * 0.299 + color[1] * 0.587 + color[2] * 0.114) > 150


def text_color(value: int):
    return theme.TEXT_DARK if is_light(tile_color(value)) else (255, 255, 255)


def pip_family(value: int) -> tuple[str, int]:
    e = exponent(value)
    return FAMILIES[((e - 1) // 2) % len(FAMILIES)], 1 if e % 2 == 1 else 2


def _pip_points(family: str, cx: float, cy: float, r: float):
    if family == "triangle":
        return [(cx, cy - r * 1.1), (cx + r * 1.05, cy + r * 0.8), (cx - r * 1.05, cy + r * 0.8)]
    if family == "square":
        return [(cx - r * 0.9, cy - r * 0.9), (cx + r * 0.9, cy - r * 0.9), (cx + r * 0.9, cy + r * 0.9),
                (cx - r * 0.9, cy + r * 0.9)]
    if family == "diamond":
        return [(cx, cy - r * 1.2), (cx + r * 0.95, cy), (cx, cy + r * 1.2), (cx - r * 0.95, cy)]
    if family == "star":
        return draw.star_points((cx, cy), r * 1.25, r * 0.55, 5)
    if family == "hexagon":
        return draw.regular_polygon((cx, cy), r * 1.1, 6, math.pi / 6)
    if family == "plus":
        a, b = r * 1.1, r * 0.4
        return [(cx - b, cy - a), (cx + b, cy - a), (cx + b, cy - b), (cx + a, cy - b), (cx + a, cy + b),
                (cx + b, cy + b), (cx + b, cy + a), (cx - b, cy + a), (cx - b, cy + b), (cx - a, cy + b),
                (cx - a, cy - b), (cx - b, cy - b)]
    return []


def draw_pips(surf, value: int, cx: float, cy: float, unit: float, color):
    """Draw the pip pattern for ``value`` centred at (cx, cy), anti-aliased through supersampling."""
    family, count = pip_family(value)
    gap = unit * 2.9
    w = int(gap * 2 + unit * 3)
    h = int(unit * 3.6)
    big = pygame.Surface((w * SS, h * SS), pygame.SRCALPHA)
    col = (*color[:3], 255)
    for i in range(count):
        px = (w / 2 + (i - (count - 1) / 2) * gap) * SS
        py = h / 2 * SS
        if family == "circle":
            pygame.draw.circle(big, col, (px, py), unit * 1.0 * SS)
        elif family == "ring":
            pygame.draw.circle(big, col, (px, py), unit * 1.05 * SS, max(2, int(unit * 0.5 * SS)))
        else:
            pygame.draw.polygon(big, col, _pip_points(family, px, py, unit * SS))
    small = pygame.transform.smoothscale(big, (w, h))
    surf.blit(small, small.get_rect(center=(round(cx), round(cy))))


def _build(value: int, size: int) -> pygame.Surface:
    base = tile_color(value)
    radius = max(6, int(size * 0.14))
    top = theme.mix(base, (255, 255, 255), 0.22)
    bottom = theme.shade(base, 0.74)
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    surf.blit(draw.gradient_round_rect((size, size), radius, top, bottom), (0, 0))
    # soft gloss on the upper half and a crisp inner edge keep the tile from looking flat
    gloss = pygame.Surface((size, size), pygame.SRCALPHA)
    for y in range(int(size * 0.5)):
        pygame.draw.line(gloss, (255, 255, 255, int(40 * (1 - y / (size * 0.5)))), (0, y), (size, y))
    mask = draw.round_rect_surface((size, size), radius, (255, 255, 255, 255))
    gloss.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    surf.blit(gloss, (0, 0))
    surf.blit(draw.round_rect_surface((size, size), radius, (255, 255, 255, 0), 2, (255, 255, 255, 70)), (0, 0))
    ink = text_color(value)
    label, cap = fit_vtext(str(value), size * 0.34, int(size * 0.78), min_size=10, weight=1.1)
    draw_vtext(surf, label, (size / 2, size * 0.43), cap, ink, anchor="center", weight=1.1)
    # pip band
    band = pygame.Rect(0, 0, int(size * 0.62), max(10, int(size * 0.2)))
    band.center = (size // 2, int(size * 0.79))
    shade = (0, 0, 0, 46) if is_light(base) else (0, 0, 0, 60)
    draw.round_rect(surf, band, shade, band.h // 2)
    draw_pips(surf, value, band.centerx, band.centery, max(2.5, size * 0.056), ink)
    if exponent(value) >= 11:
        pygame.draw.rect(surf, (255, 255, 255, 190), surf.get_rect(), 3, border_radius=radius)
    return surf


def tile_sprite(value: int, size: int) -> pygame.Surface:
    return draw.cached(("tf_tile", value, size), lambda: _build(value, size))
