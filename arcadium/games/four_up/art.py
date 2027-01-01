"""Four Up sprites: discs with an engraved symbol, and the front plate with round holes."""

from __future__ import annotations

import math

import pygame

from ...gfx import draw, theme

# colour AND symbol identify a player: an oxblood disc with a cross, a pale green disc with a ring
COLORS = [(214, 48, 48), (172, 214, 190)]
SYMBOLS = ["cross", "ring"]
SS = 4


def _symbol(surf, kind, cx, cy, r, color):
    w = max(2, int(r * 0.2))
    if kind == "cross":
        k = r * 0.46
        for a, b in (((-k, -k), (k, k)), ((-k, k), (k, -k))):
            pygame.draw.line(surf, color, (cx + a[0], cy + a[1]), (cx + b[0], cy + b[1]), w)
            pygame.draw.circle(surf, color, (cx + a[0], cy + a[1]), w / 2)
            pygame.draw.circle(surf, color, (cx + b[0], cy + b[1]), w / 2)
    else:
        pygame.draw.circle(surf, color, (cx, cy), r * 0.46, w)


def _build_disc(player: int, radius: int) -> pygame.Surface:
    base = COLORS[player]
    pad = max(4, radius // 5)
    size = (radius + pad) * 2
    big = pygame.Surface((size * SS, size * SS), pygame.SRCALPHA)
    c = size * SS / 2
    r = radius * SS
    pygame.draw.circle(big, theme.shade(base, 0.55), (c, c), r)
    # a few shifted, shrinking, lighter discs fake a radial highlight toward the upper left
    steps = 9
    for i in range(steps):
        t = i / (steps - 1)
        col = theme.mix(theme.shade(base, 0.82), theme.mix(base, (255, 255, 255), 0.45), t)
        rr = r * (0.93 - 0.3 * t)
        off = r * 0.1 * t
        pygame.draw.circle(big, col, (c - off, c - off), rr)
    # engraved symbol: a light copy below-right, the darker copy on top
    if radius >= 8:                      # tiny discs (thumbnails) stay plain: the symbol would only be noise
        sym_c = c - r * 0.02
        _symbol(big, SYMBOLS[player], sym_c + r * 0.03, sym_c + r * 0.04, r, theme.mix(base, (255, 255, 255), 0.55))
        _symbol(big, SYMBOLS[player], sym_c, sym_c, r, theme.shade(base, 0.5))
    pygame.draw.circle(big, (255, 255, 255, 90), (c, c), r * 0.93, max(2, int(r * 0.04)))
    return pygame.transform.smoothscale(big, (size, size))


def disc_sprite(player: int, radius: int) -> pygame.Surface:
    return draw.cached(("fu_disc", player, radius), lambda: _build_disc(player, radius))


def ghost_sprite(player: int, radius: int, alpha: int) -> pygame.Surface:
    def make():
        s = disc_sprite(player, radius).copy()
        s.fill((255, 255, 255, alpha), special_flags=pygame.BLEND_RGBA_MULT)
        return s

    return draw.cached(("fu_ghost", player, radius, alpha), make)


def build_plate(cols: int, rows: int, cell: int, radius: int, pad: int) -> pygame.Surface:
    """Front plate: a blue rounded panel with a round hole for every cell (holes are truly transparent)."""
    w, h = cols * cell + pad * 2, rows * cell + pad * 2
    plate = pygame.Surface((w, h), pygame.SRCALPHA)
    corner = max(2, min(26, int(cell * 0.34)))
    plate.blit(draw.gradient_round_rect((w, h), corner, (62, 92, 214), (34, 50, 140)), (0, 0))
    if cell >= 24:
        plate.blit(draw.round_rect_surface((w, h), corner, (255, 255, 255, 0), 2, (150, 180, 255, 150)), (0, 0))
    rim_w = max(1, round(cell * 0.04))
    hole = radius + rim_w
    size = (hole + rim_w + 2) * 2
    mask_big = pygame.Surface((size * SS, size * SS), pygame.SRCALPHA)
    mask_big.fill((255, 255, 255, 255))
    pygame.draw.circle(mask_big, (255, 255, 255, 0), (size * SS / 2, size * SS / 2), hole * SS)
    mask = pygame.transform.smoothscale(mask_big, (size, size))
    # rim: a darker ring plus a light arc on the lower edge gives the holes depth
    rim = pygame.Surface((size * SS, size * SS), pygame.SRCALPHA)
    pygame.draw.circle(rim, (14, 22, 80, 255), (size * SS / 2, size * SS / 2), (hole + rim_w) * SS)
    pygame.draw.arc(rim, (170, 196, 255, 200), (size * SS / 2 - (hole + 2) * SS, size * SS / 2 - (hole + 2) * SS,
                                                 (hole + 2) * 2 * SS, (hole + 2) * 2 * SS), math.radians(200), math.radians(340),
                    2 * SS)
    rim = pygame.transform.smoothscale(rim, (size, size))
    for c in range(cols):
        for r in range(rows):
            x = pad + c * cell + cell // 2 - size // 2
            y = pad + r * cell + cell // 2 - size // 2
            plate.blit(rim, (x, y))
    for c in range(cols):
        for r in range(rows):
            x = pad + c * cell + cell // 2 - size // 2
            y = pad + r * cell + cell // 2 - size // 2
            plate.blit(mask, (x, y), special_flags=pygame.BLEND_RGBA_MIN)
    return plate
