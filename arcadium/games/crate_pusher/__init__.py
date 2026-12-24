"""Crate Courier: push every crate onto a goal pad in a tidy little warehouse."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

# Looping story for the thumbnail: the courier pushes one crate along a row and onto a pad, then another down a column.
_CYCLE = 7.0


def _cell(surf, x, y, c, color, r):
    pygame.draw.rect(surf, color, (x, y, c, c), border_radius=r)


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (30, 26, 44), theme.BG), (0, 0))
    cols, rows = 8, 5
    c = int(min(w * 0.9 / cols, h * 0.86 / rows))
    x0, y0 = (w - c * cols) // 2, (h - c * rows) // 2
    r = max(1, c // 6)
    for cy in range(rows):
        for cx in range(cols):
            wall = cy in (0, rows - 1) or cx in (0, cols - 1) or (cx == 4 and cy == 2)
            col = (84, 96, 140) if wall else ((30, 37, 62) if (cx + cy) % 2 else (35, 43, 70))
            _cell(surf, x0 + cx * c, y0 + cy * c, c - 1, col, r)
    for gx, gy in ((6, 1), (6, 3)):
        px, py = x0 + gx * c + c / 2, y0 + gy * c + c / 2
        pts = [(px, py - c * 0.32), (px + c * 0.32, py), (px, py + c * 0.32), (px - c * 0.32, py)]
        pygame.draw.polygon(surf, theme.GREEN, pts, max(1, c // 10))
    k = (t % _CYCLE) / _CYCLE

    def ease(v):
        return v * v * (3 - 2 * v)

    # 0-0.38 push crate A along the top row, then walk round, 0.46-0.8 push crate B, then walk back
    a = min(1.0, k / 0.38)
    b = min(1.0, max(0.0, (k - 0.46) / 0.34))
    ax, bx = 2 + 4 * ease(a), 2 + 4 * ease(b)
    if k < 0.38:
        rx, ry = ax - 1, 1
    elif k < 0.46:
        mv = ease((k - 0.38) / 0.08)
        rx, ry = 5 - 4 * mv, 1 + 2 * mv
    elif k < 0.8:
        rx, ry = bx - 1, 3
    else:
        mv = ease(min(1.0, (k - 0.8) / 0.2))
        rx, ry = 5 - 4 * mv, 3 - 2 * mv
    scale = min(1.0, k / 0.06, (1 - k) / 0.06)
    for (x, y, lit) in ((ax, 1, a >= 1), (bx, 3, b >= 1)):
        cs = c * scale
        px, py = x0 + x * c + (c - cs) / 2, y0 + y * c + (c - cs) / 2
        base = (96, 236, 150) if lit else (232, 148, 62)
        if lit:
            draw.glow(surf, (px + cs / 2, py + cs / 2), int(c * 1.2), theme.GREEN, 0.45 * scale)
        pygame.draw.rect(surf, theme.mix(base, (20, 24, 40), 0.5), (px + 1, py + 1, cs - 2, cs - 2), border_radius=r)
        pygame.draw.rect(surf, base, (px + 1 + cs * 0.1, py + 1 + cs * 0.1, cs - 2 - cs * 0.2, cs - 2 - cs * 0.2), border_radius=r)
        if c >= 12:
            dark = theme.mix(base, (20, 24, 40), 0.4)
            pygame.draw.line(surf, dark, (px + cs * 0.28, py + cs * 0.28), (px + cs * 0.72, py + cs * 0.72), 1)
            pygame.draw.line(surf, dark, (px + cs * 0.72, py + cs * 0.28), (px + cs * 0.28, py + cs * 0.72), 1)
    # courier: rounded body, visor and antenna
    bx_, by_ = x0 + rx * c, y0 + ry * c + math.sin(t * 9) * c * 0.03
    pygame.draw.rect(surf, theme.CYAN, (bx_ + c * 0.14, by_ + c * 0.2, c * 0.72, c * 0.68), border_radius=max(2, c // 4))
    pygame.draw.rect(surf, (16, 22, 44), (bx_ + c * 0.24, by_ + c * 0.34, c * 0.52, c * 0.26), border_radius=max(1, c // 8))
    for ex in (0.36, 0.6):
        pygame.draw.circle(surf, theme.AMBER, (bx_ + c * ex, by_ + c * 0.47), max(1, c * 0.06))
    pygame.draw.circle(surf, theme.PINK, (bx_ + c * 0.64, by_ + c * 0.14), max(1, c * 0.07))


INFO = GameInfo(
    id="crate_pusher",
    title="Crate Courier",
    tagline="Push every crate onto its pad. Think first.",
    description="Guide a friendly courier robot around a warehouse and shove each crate onto a glowing goal pad. "
                "You can only push, never pull, so plan your routes and avoid corners. Thirty hand-picked levels in "
                "three chapters, unlimited undo, par moves for three stars, and a hint that finds a way out when you are stuck.",
    category="puzzle",
    entry="game:CrateCourier",
    controls=[("Arrows / WASD", "Move and push"), ("Tap / Click", "Walk to a tile or push a crate"),
              ("U / Z / Backspace", "Undo"), ("R", "Restart the level"), ("H", "Hint"), ("L / Tab", "Level select"),
              ("Esc / P", "Pause")],
    color=theme.AMBER,
    thumbnail=thumbnail,
    modes=[],
    score_label="Stars",
    higher_is_better=True,
    music="crate_pusher",
    order=30,
    replaces=None,
    year_style="Warehouse push puzzle",
    achievements=[
        Achievement("first_level", "First delivery", "Clear your first level."),
        Achievement("dock_cleared", "Dock cleared", "Clear all 10 Loading Dock levels."),
        Achievement("gold_10", "Three-star haul", "Earn 3 stars on 10 different levels."),
        Achievement("hub_clean", "Straight shooter", "Clear a Sorting Hub level without undo or hints."),
        Achievement("all_cleared", "Warehouse master", "Clear all 30 levels."),
    ],
)
