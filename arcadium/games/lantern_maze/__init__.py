"""Lantern Maze: first-person maze explorer lit only by a dwindling lantern."""

import math

import pygame

from ...gfx import covers, draw, theme
from ..base import Achievement, GameInfo

COVER = covers.path("lantern_maze")
_WALL = (96, 106, 140)
_WARM = (255, 190, 96)


def _tint(base, k, warm=0.14):
    """Darken with distance and add a hint of lantern warmth to nearby surfaces."""
    return (int(base[0] * k * (1 + warm * k)), int(base[1] * k), int(base[2] * k * (1 - warm * 0.5 * k)))


def thumbnail(surf, t):
    """The cover: the portal in its halls, rendered by the engine (``tools/lantern_maze_shots.py --cover``)."""
    art = covers.scaled(COVER, surf.get_size())
    if art is None:
        return _drawn(surf, t)
    covers.drift(surf, art, t)


def _drawn(surf, t):
    """Without the cover's file: a corridor streaming towards the viewer, lit by a flickering lantern."""
    w, h = surf.get_size()
    cx, cy = w * 0.5, h * 0.5
    surf.fill((8, 10, 20))
    s = t * 0.8
    base = int(s)
    ph = s - base
    near = 0.62
    step = 0.5
    zs = [near + (k - ph) * step for k in range(9)]
    flick = 0.92 + 0.08 * math.sin(t * 9) + 0.03 * math.sin(t * 23)
    fw, fh = w * 0.3, h * 0.36
    for k in range(7, -1, -1):
        za, zb = max(zs[k], 0.3), zs[k + 1]
        ax, ay = fw / za, fh / za
        bx, by = fw / zb, fh / zb
        light = max(0.0, 1 - zb / 4.4) ** 1.5 * flick
        alt = 0.86 if (base + k) % 2 else 1.0
        pygame.draw.polygon(surf, _tint(_WALL, light * alt), [(cx - ax, cy - ay), (cx - bx, cy - by),
                                                             (cx - bx, cy + by), (cx - ax, cy + ay)])
        pygame.draw.polygon(surf, _tint(_WALL, light * 0.82 * alt), [(cx + ax, cy - ay), (cx + bx, cy - by),
                                                                    (cx + bx, cy + by), (cx + ax, cy + ay)])
        pygame.draw.polygon(surf, _tint((90, 80, 96), light * 0.8 * alt, 0.1),
                            [(cx - ax, cy + ay), (cx - bx, cy + by), (cx + bx, cy + by), (cx + ax, cy + ay)])
        pygame.draw.polygon(surf, _tint((56, 62, 100), light * 0.6 * alt, 0.0),
                            [(cx - ax, cy - ay), (cx - bx, cy - by), (cx + bx, cy - by), (cx + ax, cy - ay)])
    # a portal glimmers at the end of the hall
    pr = max(2.0, h * 0.075)
    pygame.draw.ellipse(surf, (150, 210, 255), (cx - pr * 0.6, cy - pr * 0.4, pr * 1.2, pr * 1.6))
    draw.glow(surf, (cx, cy + pr * 0.4), int(h * 0.3), (70, 130, 220), 0.7)
    # a crystal bobs beside the path
    gx, gy = cx + w * 0.12 * math.sin(t * 0.8 + 1), cy + h * 0.14 + math.sin(t * 2.4) * h * 0.02
    gr = max(2.0, h * 0.07)
    draw.glow(surf, (gx, gy), int(gr * 3.4), (70, 214, 255), 0.8)
    pygame.draw.polygon(surf, (150, 235, 255), [(gx, gy - gr * 1.4), (gx + gr * 0.8, gy), (gx, gy + gr * 1.4),
                                                (gx - gr * 0.8, gy)])
    # warm light from the lantern held low in front
    draw.glow(surf, (w * 0.5, h * 0.88), int(w * 0.62), _WARM, 0.5 * flick)


INFO = GameInfo(
    id="lantern_maze",
    title="Lantern Maze",
    tagline="Walk the dark halls before your lantern dies.",
    description="Explore a fresh maze on every floor in first person, lit only by your lantern. The light shrinks "
                "as the oil burns, faster the deeper you go: walk into glowing crystals to refuel and follow the portal's hum to the exit. "
                "Mazes grow, then gain loops, pillared halls and dark floors. Hardcore burns oil 20% faster, "
                "gives 10% less from crystals, and removes the map and the portal glow.",
    category="3d",
    post_fx={'bloom': 0.7, 'threshold': 0.5, 'white': 0.3, 'vignette': 0.45, 'contrast': 1.06},
    daily=True,
    entry="game:LanternMaze",
    controls=[("W / S / Up / Down", "Walk"), ("A / D", "Strafe"), ("Left / Right / Q / E", "Turn"),
              ("Space / X", "Turn around"), ("Hold mouse or touch", "Walk; drag sideways to steer"),
              ("Screen edges", "Turn"), ("Right mouse drag", "Look around"), ("Tab / M / Pad Y", "Open or close the map"),
              ("Esc / P", "Pause")],
    color=theme.AMBER,
    thumbnail=thumbnail,
    modes=["Explorer", "Hardcore"],
    score_label="Score",
    music="lantern_maze",
    order=10,
    year_style="First-person maze crawl",
    achievements=[
        Achievement("first_crystal", "Spark of light", "Pick up your first crystal."),
        Achievement("crystal_chain", "Magpie", "Collect 3 crystals, each within 4 seconds of the last."),
        Achievement("deep_delver", "Deep delver", "Reach floor 10 in Explorer."),
        Achievement("hardcore_dive", "Blind descent", "Reach floor 6 in Hardcore."),
        Achievement("close_call", "Last flicker", "Step into a portal with the lantern almost out.", secret=True),
    ],
)
