"""Ember Depths: a small turn-based dungeon crawl lit by a failing lantern."""

import math

import pygame

from ...gfx import covers, draw, theme
from ..base import Achievement, GameInfo

COVER = covers.path("depths")


def thumbnail(surf, t):
    """The cover: the hero holds the lantern up, and four come up behind, rendered by the engine (``tools/ember_depths_shots.py --cover``)."""
    art = covers.scaled(COVER, surf.get_size())
    if art is None:
        return _drawn(surf, t)
    covers.drift(surf, art, t)


def _drawn(surf, t):
    """Without the cover's file, a preview drawn by hand: the glow reveals tiles, a hero and a lurking monster."""
    w, h = surf.get_size()
    surf.fill((6, 7, 14))
    cols, rows = 16, 10
    sx, sy = w / cols, h / rows
    cx, cy = w * 0.42, h * 0.58
    flick = 1 + 0.05 * math.sin(t * 9) + 0.03 * math.sin(t * 5.3)
    rad = min(w, h) * 0.78 * flick
    u = min(sx, sy)
    for gy in range(rows):
        for gx in range(cols):
            x, y = gx * sx, gy * sy
            d = math.hypot(x + sx / 2 - cx, y + sy / 2 - cy) / rad
            if d >= 1:
                continue
            k = (1 - d) ** 1.6
            wall = gy in (0, rows - 1) or gx in (0, cols - 1) or (gx == 9 and gy not in (5, 6)) or (gx == 4 and gy < 3)
            base = (84, 92, 140) if wall else ((60, 56, 76) if (gx + gy) % 2 else (52, 48, 68))
            col = tuple(int(c * k) for c in base)
            pygame.draw.rect(surf, col, (x + 1, y + 1, sx - 1, sy - 1))
            if wall:
                pygame.draw.rect(surf, tuple(int(c * k * 0.6) for c in base), (x + 1, y + sy * 0.62, sx - 1, sy * 0.38))
    glow = draw.glow_surface(int(rad * 0.9), (255, 190, 100), 0.4)
    surf.blit(glow, (cx - glow.get_width() / 2, cy - glow.get_height() / 2), special_flags=pygame.BLEND_ADD)
    # hero
    bob = math.sin(t * 4) * u * 0.05
    pygame.draw.ellipse(surf, (0, 0, 0), (cx - u * 0.45, cy + u * 0.45, u * 0.9, u * 0.25))
    pygame.draw.circle(surf, (236, 224, 200), (cx, cy - u * 0.25 + bob), max(2, u * 0.3))
    pygame.draw.rect(surf, (90, 130, 200), (cx - u * 0.3, cy - u * 0.02 + bob, u * 0.6, u * 0.55), border_radius=max(1, int(u * 0.2)))
    pygame.draw.circle(surf, (255, 214, 120), (cx + u * 0.5, cy + u * 0.15 + bob), max(2, u * 0.2))
    # lurking monster at the edge of the light
    mx, my = cx + sx * 3.2 + math.sin(t * 1.3) * sx * 0.4, cy - sy * 1.4
    d = math.hypot(mx - cx, my - cy) / rad
    k = max(0.15, 1 - d)
    pygame.draw.circle(surf, tuple(int(c * k) for c in (120, 200, 140)), (mx, my), max(2, u * 0.46))
    for ex in (-0.16, 0.16):
        pygame.draw.circle(surf, (255, 240, 200), (mx + ex * u * 1.4, my - u * 0.08), max(1, u * 0.09))
    # stairs
    sxp, syp = sx * 14, sy * 8
    dd = math.hypot(sxp + sx / 2 - cx, syp + sy / 2 - cy) / rad
    if dd < 1:
        pygame.draw.rect(surf, (255, 205, 100), (sxp + sx * 0.2, syp + sy * 0.2, sx * 0.6, sy * 0.6), max(1, int(u * 0.12)))


INFO = GameInfo(
    id="depths",
    title="Ember Depths",
    tagline="Ten floors down, one failing flame.",
    description="A turn-based dungeon crawl where nothing moves until you do. Your lantern burns with every step and "
                "the light shrinks; when the oil runs out, the dark starts taking your health. Learn the potions, "
                "outsmart eight creatures and two bosses, and escape alive. You can retreat up the stairs from a boss. "
                "Every floor and every boss is worth 1,000 points, a kill 50, and gold what it is. Daily mode shares one dungeon per day.",
    category="action",
    post_fx={'bloom': 0.55, 'threshold': 0.55, 'white': 0.25, 'vignette': 0.35},
    daily='Daily',
    entry="game:LanternDepths",
    controls=[("Arrows / WASD", "Move and attack"), ("Q E Z C", "Diagonals"), ("Space", "Wait a turn"),
              ("G", "Pick up"), ("I / 1-8", "Pack / use item"), ("M", "Map"), ("Click / Tap", "Walk or attack"),
              ("Gamepad", "Stick walk, A pick up or wait, X pack, Y map"), ("Esc / P", "Pause")],
    color=theme.AMBER,
    thumbnail=thumbnail,
    modes=["Normal", "Daily"],
    score_label="Score",
    music="depths",
    order=21,
    year_style="Dungeon crawl",
    achievements=[
        Achievement("going_down", "Going down", "Take the stairs to floor 2."),
        Achievement("halfway", "Deeper still", "Reach floor 5."),
        Achievement("warden_felled", "Warden felled", "Defeat the Warden of the Hollow."),
        Achievement("out_of_the_dark", "Out of the dark", "Escape the Depths alive."),
        Achievement("too_good", "Too good to be true", "Uncover a Mimic disguised as a treasure chest.", secret=True),
    ],
)
