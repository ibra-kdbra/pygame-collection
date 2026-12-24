"""Tile Rush: hop across a grid, grab the star tiles and never look back."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo
from . import art

# A short route on a 6 x 4 board; the hopper walks it and every tile it leaves drops away.
_PATH = [(0, 3), (1, 3), (2, 3), (2, 2), (3, 2), (4, 2), (4, 1), (5, 1)]
_HOP = 0.42


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (14, 24, 40), theme.BG), (0, 0))
    cols, rows = 6, 4
    ts = max(6, int(min(w * 0.92 / cols, h * 0.88 / rows)))
    gap = max(1, ts // 14)
    size = ts - gap
    ox = (w - cols * ts) // 2
    oy = (h - rows * ts) // 2

    def centre(c):
        return ox + c[0] * ts + ts / 2, oy + c[1] * ts + ts / 2

    loop = (len(_PATH) - 1) * _HOP + 1.2
    u = t % loop
    idx = min(len(_PATH) - 1, int(u / _HOP))
    frac = min(1.0, (u - idx * _HOP) / (_HOP * 0.55)) if idx < len(_PATH) - 1 else 0.0
    left = set(_PATH[:idx])
    pivot = (3, 1)
    for gy in range(rows):
        for gx in range(cols):
            c = (gx, gy)
            x, y = ox + gx * ts + gap // 2, oy + gy * ts + gap // 2
            if c in left:
                surf.blit(art.hole(size), (x, y))
            elif c == pivot:
                surf.blit(art.block(size), (x, y))
            elif c == _PATH[-1]:
                surf.blit(art.target(size), (x, y))
            else:
                surf.blit(art.floor(size, (gx + gy) % 2 == 0), (x, y))
    # sweeper arm
    px, py = centre(pivot)
    ang = t * 1.4
    length = ts * 1.7
    tip = (px + math.cos(ang) * length, py + math.sin(ang) * length)
    pygame.draw.line(surf, theme.PINK, (px, py), tip, max(2, ts // 6))
    draw.glow(surf, tip, max(4, ts // 2), theme.PINK, 0.8)
    draw.circle(surf, theme.WHITE, tip, max(2, ts * 0.12))
    # hopper
    a = centre(_PATH[idx])
    b = centre(_PATH[min(len(_PATH) - 1, idx + 1)])
    f = frac * frac * (3 - 2 * frac)
    x, y = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f - math.sin(frac * math.pi) * ts * 0.35
    hs = max(5, int(ts * 0.62))
    sprite = art.hopper(hs)
    draw.glow(surf, (x, y), max(6, int(ts * 0.8)), theme.CYAN, 0.6)
    surf.blit(sprite, sprite.get_rect(center=(round(x), round(y))))


INFO = GameInfo(
    id="tile_rush",
    title="Tile Rush",
    tagline="Hop, grab, never look back.",
    description="Hop across a grid to the glowing star tile. Every tile you leave crumbles into a pit, so never double "
                "back. Spinning blades sweep the board and punish dawdlers. Each star rebuilds the floor.",
    category="arcade",
    daily=True,
    entry="game:TileRush",
    controls=[("Arrows / WASD", "Hop one tile"),
              ("Click / Tap a tile", "Hop there (finds a safe path)"),
              ("Esc / P", "Pause")],
    color=theme.TEAL,
    thumbnail=thumbnail,
    score_label="Score",
    music="tile_rush",
    order=30,
    replaces="HyperTile Dash",
    year_style="Hopping puzzle-arcade",
    achievements=[
        Achievement("first_star", "First star", "Hop onto a star tile."),
        Achievement("on_a_roll", "Star chain", "Grab 8 stars in a row with a time bonus."),
        Achievement("blade_dancer", "Blade dancer", "Reach level 5."),
        Achievement("score_400", "Star hoarder", "Score 400 in one run."),
    ],
)
