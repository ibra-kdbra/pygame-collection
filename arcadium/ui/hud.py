"""Small drawing helpers for in-game chrome, shared by every game.

Style rules (see docs/AUTHORING.md, "Interface style"):

* text is drawn flat: no glows; light text on dark tiles
* sentence case for messages and titles ("Stage clear"); capitals only for
  tiny labels above values ("SCORE")
* tiles are :data:`theme.SURFACE` at ~90% opacity with :data:`theme.RADIUS_M`
  corners and no outline; :data:`theme.ACCENT` is for small highlights only
"""

from __future__ import annotations

import pygame

from ..gfx import draw, theme
from ..gfx.text import draw_text, draw_vtext, measure


def keycaps(surf, hints, pos, size: int = 10) -> int:
    """A row of ``(key, action)`` hints drawn as small key caps; returns the right edge."""
    x, y = pos
    for key, label in hints:
        kw = max(20, measure(key, size, 1.05) + 12)
        chip = pygame.Rect(x, y - 10, kw, 20)
        draw.round_rect(surf, chip, theme.SURFACE_2, 5)
        draw_vtext(surf, key, chip.center, size, theme.TEXT_DIM, anchor="center", weight=1.05)
        x = chip.right + 7
        lab = draw_text(surf, label, (x, y), 13, theme.TEXT_FAINT, anchor="midleft")
        x = lab.right + 18
    return x


def keycaps_width(hints, size: int = 10) -> int:
    return keycaps(pygame.Surface((1, 1)), hints, (0, 0), size) - 18


def tile(surf, rect, alpha: int = 228, color=theme.SURFACE) -> pygame.Rect:
    """The standard HUD tile behind stats and messages."""
    rect = pygame.Rect(rect)
    draw.round_rect(surf, rect, (*color[:3], alpha), theme.RADIUS_M)
    return rect


def stat(surf, rect, label: str, value=None, color=theme.TEXT, size: float = 22, fill=None) -> pygame.Rect:
    """A tile with a small caps label over a value (centred). ``fill`` gives an opaque tile colour."""
    from ..gfx.text import fit_vtext

    rect = tile(surf, rect) if fill is None else tile(surf, rect, 255, fill)
    draw_vtext(surf, str(label).upper(), (rect.centerx, rect.y + 18), 10, theme.TEXT_FAINT, anchor="center",
               weight=1.05)
    if value is not None:
        vtxt, vsize = fit_vtext(str(value), size, rect.w - 20, min_size=11, weight=1.15)
        draw_vtext(surf, vtxt, (rect.centerx, rect.y + rect.h * 0.62), vsize, color, anchor="center", weight=1.15)
    return rect


def banner(surf, text: str, center, size: float = 26, sub: str = "", color=theme.TEXT, alpha: int = 255
           ) -> pygame.Rect:
    """A centred message ("Stage clear", "Wave 3") on a soft tile, for use over gameplay."""
    w = max(measure(text, size, 1.2), measure(sub, 13) if sub else 0) + 64
    h = int(size * 2.1) + (26 if sub else 0)
    rect = pygame.Rect(0, 0, w, h)
    rect.center = (round(center[0]), round(center[1]))
    draw.round_rect(surf, rect, (*theme.BG, int(200 * alpha / 255)), theme.RADIUS_L)
    ty = rect.centery - (13 if sub else 0)
    draw_vtext(surf, text, (rect.centerx, ty), size, color, anchor="center", weight=1.2, alpha=alpha)
    if sub:
        draw_text(surf, sub, (rect.centerx, ty + size * 0.5 + 18), 14, theme.TEXT_DIM, anchor="center", alpha=alpha)
    return rect


def bar(surf, rect, frac: float, color=theme.ACCENT, back=theme.SURFACE_3) -> None:
    """A thin rounded progress bar."""
    rect = pygame.Rect(rect)
    draw.round_rect(surf, rect, back, rect.h // 2)
    frac = max(0.0, min(1.0, frac))
    if frac > 0.001:
        draw.round_rect(surf, (rect.x, rect.y, max(rect.h, int(rect.w * frac)), rect.h), color, rect.h // 2)
