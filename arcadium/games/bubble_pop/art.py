"""Bubble sprites: glossy spheres with a symbol inside, plus bomb, rainbow and stone variants."""

from __future__ import annotations

import math

import pygame

from ...gfx import draw, icons, theme

COLORS = {
    1: (82, 214, 255),
    2: (255, 96, 176),
    3: (255, 208, 70),
    4: (84, 226, 128),
    5: (168, 124, 255),
    6: (255, 128, 72),
}
BOMB, RAINBOW, STONE = 7, 8, 9
SYMBOLS = {1: "ring", 2: "diamond", 3: "triangle", 4: "square", 5: "star", 6: "cross"}


def _symbol(surf, kind, cx, cy, u, color):
    if kind == "ring":
        draw.circle(surf, color, (cx, cy), u * 1.05, max(2, int(u * 0.5)))
    elif kind == "diamond":
        draw.polygon(surf, color, [(cx, cy - u * 1.25), (cx + u, cy), (cx, cy + u * 1.25), (cx - u, cy)])
    elif kind == "triangle":
        draw.polygon(surf, color, [(cx, cy - u * 1.15), (cx + u * 1.1, cy + u * 0.85), (cx - u * 1.1, cy + u * 0.85)])
    elif kind == "square":
        r = pygame.Rect(0, 0, u * 1.8, u * 1.8)
        r.center = (cx, cy)
        pygame.draw.rect(surf, color, r, border_radius=max(1, int(u * 0.3)))
    elif kind == "star":
        draw.polygon(surf, color, draw.star_points((cx, cy + u * 0.08), u * 1.3, u * 0.58))
    elif kind == "cross":
        w = max(2, int(u * 0.75))
        draw.line(surf, color, (cx - u, cy), (cx + u, cy), w)
        draw.line(surf, color, (cx, cy - u), (cx, cy + u), w)


def _sphere(s, c, r, color):
    """Rim, body and a lighter core nudged toward the light to fake a gloss."""
    dark = theme.shade(color, 0.55)
    draw.circle(s, dark, (c, c), r)
    draw.circle(s, theme.mix(color, dark, 0.25), (c, c), r - 1.5)
    steps = 6
    for i in range(steps):
        k = i / steps
        rad = (r - 2.5) * (1 - k * 0.78)
        col = theme.mix(color, theme.WHITE, 0.05 + 0.32 * k)
        draw.circle(s, col, (c - r * 0.12 * k, c - r * 0.16 * k), rad)


def _gloss(s, c, r):
    hl = pygame.Surface((int(r * 1.2), int(r * 0.7)), pygame.SRCALPHA)
    pygame.draw.ellipse(hl, (255, 255, 255, 120), hl.get_rect())
    s.blit(hl, (c - r * 0.62, c - r * 0.84))
    draw.circle(s, (255, 255, 255, 150), (c + r * 0.32, c + r * 0.4), max(1.0, r * 0.07))


def sprite(v: int, r: int, phase: int = 0) -> pygame.Surface:
    """Cached bubble image of value ``v`` (1-6 colour, 7 bomb, 8 rainbow, 9 stone) with radius ``r``."""
    def make():
        size = r * 2 + 4
        c = size / 2
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        if v in COLORS:
            col = COLORS[v]
            _sphere(s, c, r, col)
            u = r * 0.34
            _symbol(s, SYMBOLS[v], c + 0.8, c + 1.2, u, (0, 0, 0, 70))
            _symbol(s, SYMBOLS[v], c, c, u, (255, 255, 255, 235))
            _gloss(s, c, r)
        elif v == BOMB:
            _sphere(s, c, r, (46, 52, 86))
            draw.circle(s, theme.ORANGE, (c, c), r - 0.5, 2)
            icons.draw_icon(s, "bomb", (c, c + 1), int(r * 1.25), theme.WHITE, 2.4)
            _gloss(s, c, r)
        elif v == RAINBOW:
            draw.circle(s, (40, 40, 60), (c, c), r)
            slices = list(COLORS.values())
            body = pygame.Surface((size, size), pygame.SRCALPHA)
            for i, col in enumerate(slices):
                a0 = phase * math.tau / 24 + i * math.tau / 6
                pts = [(c, c)] + [(c + math.cos(a0 + math.tau / 6 * k / 4) * (r - 1.5),
                                   c + math.sin(a0 + math.tau / 6 * k / 4) * (r - 1.5)) for k in range(5)]
                pygame.draw.polygon(body, col, pts)
            mask = pygame.Surface((size, size), pygame.SRCALPHA)
            pygame.draw.circle(mask, (255, 255, 255, 255), (c, c), r - 1.5)
            body.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            s.blit(body, (0, 0))
            draw.circle(s, (255, 255, 255, 235), (c, c), r * 0.5)
            draw.polygon(s, (110, 110, 150), draw.star_points((c, c + 0.5), r * 0.4, r * 0.18))
            _gloss(s, c, r)
        else:  # stone
            _sphere(s, c, r, (122, 128, 154))
            dk = (62, 66, 92)
            pts = [(c - r * 0.5, c - r * 0.3), (c - r * 0.1, c - r * 0.05), (c - r * 0.25, c + r * 0.35), (c + r * 0.15, c + r * 0.5)]
            draw.polyline(s, dk, pts, max(2, r * 0.12))
            draw.polyline(s, dk, [(c + r * 0.1, c - r * 0.55), (c + r * 0.3, c - r * 0.2), (c + r * 0.12, c + r * 0.05)],
                          max(2, r * 0.1))
            for ang in (0.8, 2.4, 4.0, 5.5):
                draw.circle(s, dk, (c + math.cos(ang) * r * 0.72, c + math.sin(ang) * r * 0.72), max(1.5, r * 0.08))
            _gloss(s, c, r)
        return s

    return draw.cached(("bp_sprite", v, r, phase), make)


def small(v: int, r: int) -> pygame.Surface:
    return sprite(v, r)
