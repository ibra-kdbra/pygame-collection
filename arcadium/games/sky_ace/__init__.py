"""Sky Ace: a vertical shoot-'em-up with waves, power-ups, bombs and a boss every fifth wave."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo


def _jet(surf, x, y, s, color, down=False):
    d = 1 if down else -1
    pts = [(x, y + d * s), (x + s * 0.8, y - d * s * 0.7), (x + s * 0.25, y - d * s * 0.4), (x, y - d * s * 0.75),
           (x - s * 0.25, y - d * s * 0.4), (x - s * 0.8, y - d * s * 0.7)]
    pygame.draw.polygon(surf, color, pts)
    pygame.draw.circle(surf, theme.WHITE if not down else theme.AMBER, (x, y - d * s * 0.1), max(1, s * 0.22))


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (14, 44, 88), (10, 30, 64)), (0, 0))
    u = h / 112.0
    # scrolling sea: wave dashes and an island drifting down
    off = (t * 36 * u) % h
    for i in range(9):
        x = (i * 53 % 97) / 97 * w
        y = (i * h / 9 + off) % h
        pygame.draw.line(surf, (36, 92, 140), (x, y), (x + 9 * u, y), max(1, int(u * 1.5)))
    iy = (off * 1.2 + h * 0.2) % (h * 1.4) - h * 0.2
    pygame.draw.circle(surf, (30, 92, 84), (w * 0.2, iy), 13 * u)
    pygame.draw.circle(surf, (118, 128, 112), (w * 0.2, iy), 13 * u, max(1, int(u * 2)))
    cx = w / 2
    span = min(w * 0.36, 70 * u)
    # a column of weaving enemies
    for i in range(4):
        ph = t * 2.2 - i * 0.55
        ex = cx + math.sin(ph) * span * 0.6
        ey = ((t * 0.4 - i * 0.11) % 1.1) * h * 0.55 - h * 0.05
        _jet(surf, ex, ey, 5.5 * u, theme.VIOLET, True)
    # player jet sweeps sideways while firing
    px = cx + math.sin(t * 1.1) * span
    py = h * 0.8
    for k in range(4):
        by = py - 8 * u - ((t * 3.0 + k * 0.25) % 1.0) * h * 0.6
        pygame.draw.rect(surf, theme.CYAN, (px - 1.2 * u - 3 * u, by, max(1, 1.6 * u), 5 * u))
        pygame.draw.rect(surf, theme.CYAN, (px - 1.2 * u + 3 * u, by, max(1, 1.6 * u), 5 * u))
    draw.glow(surf, (px, py + 9 * u), int(10 * u) + 4, theme.ORANGE, 0.7)
    _jet(surf, px, py, 8 * u, (214, 226, 246))
    # an enemy shot and a little explosion
    bx = cx + math.sin(t * 0.9 + 1) * span * 0.8
    by = ((t * 0.5) % 1.0) * h
    draw.glow(surf, (bx, by), int(6 * u) + 3, theme.PINK, 0.9)
    pygame.draw.circle(surf, (255, 120, 170), (bx, by), max(1, 2.2 * u))
    k = (t * 0.8) % 1.0
    if k < 0.45:
        ex, ey = cx - span * 0.5, h * 0.3
        r = (4 + 14 * k) * u
        draw.glow(surf, (ex, ey), int(r * 1.6) + 3, theme.AMBER, 0.9 * (1 - k * 2))
        pygame.draw.circle(surf, theme.ORANGE, (ex, ey), r, max(1, int(u * 1.5)))


INFO = GameInfo(
    id="sky_ace",
    title="Sky Ace",
    tagline="Shoot down waves and bosses.",
    description="Pilot a lone jet over the open sea. Cut through weavers, divers, formations and ground turrets, "
                "grab spread shot, rapid fire, shields and screen-clearing bombs, and keep your kill streak alive "
                "for a bigger multiplier. Every fifth wave a boss arrives with a health bar and three attack phases.",
    category="action",
    post_fx={'bloom': 0.75, 'spread': 1.2},
    daily=True,
    entry="game:SkyAce",
    controls=[("Arrows / WASD", "Fly"), ("Hold Space / Z", "Fire"), ("X / Shift / Right click", "Bomb"),
              ("Mouse / touch drag", "Fly and auto-fire"), ("Esc / P", "Pause")],
    color=theme.CYAN,
    thumbnail=thumbnail,
    modes=["Normal", "Hard"],
    score_label="Score",
    music="sky_ace",
    order=20,
    replaces="Aeroblasters",
    year_style="Vertical shoot-'em-up",
    achievements=[
        Achievement("first_kill", "Splash one", "Shoot down an enemy."),
        Achievement("hot_streak", "Ace streak", "Reach a x5 streak multiplier."),
        Achievement("boss_down", "Boss down", "Shoot down a boss."),
        Achievement("clean_kill", "Perfect form", "Defeat a boss in a wave where you were never hit."),
        Achievement("hard_ten", "Hard flier", "Clear wave 10 in Hard."),
    ],
)
