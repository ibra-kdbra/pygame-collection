"""Procedural gem sprites for Blockfall (rounded, glossy, faceted)."""

from __future__ import annotations

import pygame

from ...gfx import draw, theme

# Jewel palette, one colour per shape letter.
PALETTE = {
    "I": (64, 220, 236),    # aqua
    "O": (255, 206, 74),    # topaz
    "T": (176, 112, 255),   # amethyst
    "S": (104, 232, 124),   # peridot
    "Z": (255, 92, 112),    # ruby
    "J": (84, 128, 255),    # sapphire
    "L": (255, 148, 70),    # amber
}
GRAY = (88, 94, 120)


def _gradient(size, top, bottom):
    w, h = size
    s = pygame.Surface(size, pygame.SRCALPHA)
    for y in range(h):
        t = y / max(1, h - 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        pygame.draw.line(s, c, (0, y), (w, y))
    return s


def _rounded_mask(size, radius):
    m = pygame.Surface(size, pygame.SRCALPHA)
    pygame.draw.rect(m, (255, 255, 255, 255), m.get_rect(), border_radius=radius)
    return m


def _make_gem(color, size: int) -> pygame.Surface:
    ss = 4
    big = size * ss
    s = pygame.Surface((big, big), pygame.SRCALPHA)
    gap = max(1, round(size * 0.05)) * ss
    body = pygame.Rect(gap, gap, big - 2 * gap, big - 2 * gap)
    radius = int(size * 0.27 * ss)
    # dark rim doubles as the bottom bevel
    pygame.draw.rect(s, theme.shade(color, 0.42), body, border_radius=radius)
    # main face, nudged up so the rim shows more at the bottom
    inset = int(size * 0.075 * ss)
    face = pygame.Rect(body.x + inset, body.y + int(inset * 0.55), body.w - 2 * inset, body.h - int(inset * 1.9))
    img = _gradient(face.size, theme.shade(color, 1.32), theme.shade(color, 0.78))
    img.blit(_rounded_mask(face.size, int(radius * 0.8)), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    s.blit(img, face.topleft)
    # inner table: reads as a cut facet because its gradient runs the other way
    ti = int(size * 0.2 * ss)
    table = face.inflate(-2 * ti, -2 * ti)
    img = _gradient(table.size, theme.shade(color, 0.86), theme.shade(color, 1.12))
    img.blit(_rounded_mask(table.size, int(radius * 0.45)), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    s.blit(img, table.topleft)
    # gloss streak and a small glint
    gloss = pygame.Surface((big, big), pygame.SRCALPHA)
    gx, gy = face.x + int(face.w * 0.12), face.y + int(face.h * 0.08)
    pygame.draw.ellipse(gloss, (255, 255, 255, 150), (gx, gy, int(face.w * 0.56), int(face.h * 0.17)))
    pygame.draw.circle(gloss, (255, 255, 255, 190), (face.x + int(face.w * 0.17), face.y + int(face.h * 0.42)),
                       max(2, int(big * 0.035)))
    pygame.draw.circle(gloss, (255, 255, 255, 60), (face.right - int(face.w * 0.2), face.bottom - int(face.h * 0.16)),
                       max(2, int(big * 0.04)))
    s.blit(gloss, (0, 0))
    return pygame.transform.smoothscale(s, (size, size))


def _make_ghost(color, size: int) -> pygame.Surface:
    ss = 3
    big = size * ss
    s = pygame.Surface((big, big), pygame.SRCALPHA)
    gap = max(1, round(size * 0.05)) * ss
    r = pygame.Rect(gap, gap, big - 2 * gap, big - 2 * gap)
    rad = int(size * 0.27 * ss)
    pygame.draw.rect(s, (*color, 34), r, border_radius=rad)
    pygame.draw.rect(s, (*color, 170), r, width=max(2, int(size * 0.07 * ss)), border_radius=rad)
    return pygame.transform.smoothscale(s, (size, size))


def gem(kind: str, size: int, variant: str = "") -> pygame.Surface:
    """Cached sprite. Variants: "" normal, "gray" (defeat), "white" (clear flash), "ghost"."""
    def make():
        base = PALETTE[kind]
        if variant == "gray":
            return _make_gem(theme.mix(GRAY, base, 0.18), size)
        if variant == "white":
            return _make_gem(theme.mix(base, theme.WHITE, 0.78), size)
        if variant == "ghost":
            return _make_ghost(base, size)
        return _make_gem(base, size)

    return draw.cached(("bf_gem", kind, size, variant), make)


def gem_index(idx: int, size: int, variant: str = "") -> pygame.Surface:
    return gem("IOTSZJL"[idx - 1], size, variant)
