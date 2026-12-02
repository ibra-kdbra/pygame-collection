"""Procedural tile art for Tile Rush (cached once per size).

Every tile state has its own silhouette or icon so the board never relies on
colour alone: floor is a raised bevel, a hole is a dark pit with a cross, the
target carries a star, cracks are drawn lines, and hubs carry a gear.
"""

from __future__ import annotations

import pygame

from ...gfx import draw, icons, theme

FLOOR_TOP = theme.mix(theme.SURFACE_3, theme.TEAL, 0.10)
FLOOR_TOP_ALT = theme.mix(theme.SURFACE_3, theme.TEAL, 0.18)
FLOOR_BOTTOM = theme.mix(theme.SURFACE_2, theme.BG, 0.2)
EDGE = theme.mix(theme.BORDER, theme.TEAL, 0.25)
PIT = (6, 7, 16)


def _radius(size: int) -> int:
    return max(3, size // 6)


def floor(size: int, alt: bool = False) -> pygame.Surface:
    def make():
        r = _radius(size)
        s = draw.round_rect_surface((size, size), r, EDGE).copy()
        inner = draw.gradient_round_rect((size - 4, size - 4), r - 1, FLOOR_TOP_ALT if alt else FLOOR_TOP, FLOOR_BOTTOM)
        s.blit(inner, (2, 2))
        if size - 2 * r - 4 > 0:
            hl = pygame.Surface((size - 2 * r - 4, 1), pygame.SRCALPHA)
            hl.fill((255, 255, 255, 34))
            s.blit(hl, (r + 2, 4))
        return s

    return draw.cached(("tr_floor", size, alt), make)


def hole(size: int) -> pygame.Surface:
    def make():
        r = _radius(size)
        s = draw.round_rect_surface((size, size), r, (70, 36, 56)).copy()
        s.blit(draw.gradient_round_rect((size - 4, size - 4), r - 1, (2, 3, 8), PIT), (2, 2))
        c = size / 2
        d = size * 0.17
        for a, b in (((c - d, c - d), (c + d, c + d)), ((c - d, c + d), (c + d, c - d))):
            draw.line(s, (255, 82, 98, 210), a, b, max(2, size // 22))
        return s

    return draw.cached(("tr_hole", size), make)


def ghost(size: int) -> pygame.Surface:
    """Outline shown while a hole is about to grow back."""
    def make():
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        s.blit(hole(size), (0, 0))
        r = _radius(size)
        draw.outline_rect(s, s.get_rect(), theme.TEAL, r, 2)
        return s

    return draw.cached(("tr_ghost", size), make)


def target(size: int) -> pygame.Surface:
    def make():
        s = floor(size, True).copy()
        c = (size / 2, size / 2)
        draw.circle(s, (*theme.AMBER, 255), c, size * 0.33, max(2, size // 24))
        icons.draw_icon(s, "star", c, size * 0.42, theme.AMBER, 2.6)
        r = _radius(size)
        draw.outline_rect(s, s.get_rect(), theme.AMBER, r, 2)
        return s

    return draw.cached(("tr_target", size), make)


def block(size: int) -> pygame.Surface:
    """Hub tile carrying a sweeper: solid, with a gear."""
    def make():
        s = floor(size).copy()
        c = (size / 2, size / 2)
        draw.circle(s, theme.mix(theme.BG, theme.RED, 0.25), c, size * 0.36)
        draw.circle(s, theme.mix(theme.PINK, theme.WHITE, 0.2), c, size * 0.36, 2)
        icons.draw_icon(s, "settings", c, size * 0.42, theme.mix(theme.PINK, theme.WHITE, 0.45), 2.4)
        return s

    return draw.cached(("tr_block", size), make)


_CRACKS = [
    [(0.50, 0.08), (0.44, 0.30), (0.56, 0.46), (0.48, 0.70), (0.55, 0.92)],
    [(0.10, 0.52), (0.32, 0.46), (0.42, 0.56), (0.66, 0.50), (0.92, 0.60)],
    [(0.18, 0.12), (0.34, 0.28), (0.40, 0.44)],
    [(0.86, 0.14), (0.70, 0.32), (0.62, 0.46)],
]


def cracks(size: int, stage: int) -> pygame.Surface:
    """Crack lines: stage 1 is a single split, stage 2 breaks the tile apart."""
    def make():
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        for i, pts in enumerate(_CRACKS[: 2 if stage < 2 else 4]):
            scaled = [(x * size, y * size) for x, y in pts]
            pygame.draw.lines(s, (255, 255, 255, 70), False, [(x + 1, y + 1) for x, y in scaled], 2)
            pygame.draw.lines(s, (4, 5, 12, 235), False, scaled, 3 if i < 2 else 2)
        return s

    return draw.cached(("tr_crack", size, stage), make)


def hopper(size: int) -> pygame.Surface:
    """The player: a glossy rounded cube (eyes are drawn live so they can look around)."""
    def make():
        pad = 6
        s = pygame.Surface((size + pad * 2, size + pad * 2), pygame.SRCALPHA)
        body = draw.gradient_round_rect((size, size), size // 3, theme.mix(theme.CYAN, theme.WHITE, 0.35),
                                        theme.mix(theme.BLUE, theme.CYAN, 0.35))
        rim = draw.round_rect_surface((size, size), size // 3, (255, 255, 255, 0), 2, (255, 255, 255, 120))
        s.blit(body, (pad, pad))
        s.blit(rim, (pad, pad))
        if size >= 20:
            gloss = pygame.Surface((size - 12, size // 3), pygame.SRCALPHA)
            pygame.draw.ellipse(gloss, (255, 255, 255, 70), gloss.get_rect())
            s.blit(gloss, (pad + 6, pad + 4))
        return s

    return draw.cached(("tr_hopper", size), make)


def shadow(width: int) -> pygame.Surface:
    """Soft ellipse that sits under the hopper."""
    def make():
        s = pygame.Surface((width, max(3, width // 3)), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (0, 0, 0, 95), s.get_rect())
        return s

    return draw.cached(("tr_shadow", width), make)
