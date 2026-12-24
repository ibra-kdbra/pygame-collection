"""Jungle Leap: a vine-and-ruins platformer with a level builder."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo


def thumbnail(surf, t):
    """A tiny explorer hopping across grassy ledges under a canopy of leaves and fireflies."""
    w, h = surf.get_size()
    u = h / 112.0
    surf.blit(draw.vgradient((w, h), (70, 170, 150), (210, 236, 160)), (0, 0))
    # far hills
    for hx, hr, col in ((0.2, 0.5, (56, 128, 112)), (0.72, 0.62, (48, 112, 100))):
        pygame.draw.circle(surf, col, (int(w * hx), int(h * 0.95)), int(h * hr))
    # ground scrolls left while the explorer runs in place
    scroll = (t * 52 * u) % (60 * u)
    gy = int(h * 0.76)
    pygame.draw.rect(surf, (104, 74, 52), (0, gy, w, h - gy))
    pygame.draw.rect(surf, (94, 190, 84), (0, gy, w, max(2, int(6 * u))))
    for k in range(-1, int(w / (60 * u)) + 2):
        x = k * 60 * u - scroll
        pygame.draw.circle(surf, (66, 150, 70), (int(x + 20 * u), gy), max(2, int(7 * u)))
        # fruit hanging above the ground
        fy = gy - 34 * u - math.sin(t * 3 + k) * 3 * u
        pygame.draw.circle(surf, (255, 176, 60), (int(x + 40 * u), int(fy)), max(2, int(5 * u)))
    # hopping explorer
    ph = (t * 1.6) % 1.0
    hop = math.sin(ph * math.pi) * 30 * u
    ex, ey = w * 0.34, gy - hop
    body = max(5, int(11 * u))
    pygame.draw.ellipse(surf, (0, 0, 0), (ex - body * 0.9, gy - 2 * u, body * 1.8, max(2, 4 * u)))
    pygame.draw.rect(surf, (232, 146, 70), (ex - body * 0.6, ey - body * 2.0, body * 1.2, body * 1.5), border_radius=3)
    pygame.draw.circle(surf, (246, 206, 168), (int(ex), int(ey - body * 2.3)), int(body * 0.7))
    pygame.draw.rect(surf, (120, 84, 50), (ex - body * 0.85, ey - body * 2.95, body * 1.7, body * 0.55),
                     border_radius=3)
    # hanging leaves frame the top
    for i in range(7):
        lx = (i + 0.5) / 7 * w
        ly = 4 * u + math.sin(t * 1.3 + i) * 2 * u
        pygame.draw.ellipse(surf, (34, 120, 72), (lx - 14 * u, ly - 10 * u, 28 * u, 16 * u))
    # fireflies
    for i in range(5):
        fx = (math.sin(t * 0.7 + i * 1.9) * 0.4 + 0.5) * w
        fy = (math.sin(t * 0.9 + i * 2.7) * 0.2 + 0.4) * h
        draw.glow(surf, (fx, fy), max(4, int(10 * u)), (255, 240, 150), 0.5 + 0.4 * math.sin(t * 4 + i))


INFO = GameInfo(
    id="jungle_leap",
    title="Jungle Leap",
    tagline="Vault gaps, swing up vines and find the hidden gems.",
    description="Run and leap through eight jungle and ruin levels: stomp beetles, ride drifting platforms, swim "
                "ponds, climb vines and wall-jump up shafts. Collect fruit, find each level's hidden gem and reach "
                "the idol portal with your three hearts. Then build your own levels in Create and play them in "
                "My Levels.",
    category="action",
    post_fx={'bloom': 0.25, 'threshold': 0.92, 'white': 0.05, 'vignette': 0.15},
    entry="game:JungleLeap",
    controls=[("Left / Right  or  A / D", "Run"), ("Space / Up / W", "Jump (hold for height)"),
              ("Up / Down at vines", "Climb"), ("Down + Jump", "Drop through planks"),
              ("Jump on a wall", "Wall jump"), ("Backspace", "Level select"), ("Touch / mouse", "On-screen buttons")],
    color=theme.LIME,
    thumbnail=thumbnail,
    modes=["Adventure", "Create", "My Levels"],
    score_label="Score",
    music="jungle_leap",
    order=20,
    replaces="Jungle Dash",
    year_style="Jungle platformer",
    achievements=[
        Achievement("first_stomp", "Bounce back", "Stomp an enemy in Adventure."),
        Achievement("untouched", "Not a scratch", "Clear Adventure level 4 or later without a hit."),
        Achievement("temple_cleared", "Temple cleared", "Clear the final level in Adventure."),
        Achievement("gem_collector", "Gem collector", "Find the hidden gem in all eight Adventure levels."),
        Achievement("home_grown", "Home grown", "Clear a level you built yourself."),
    ],
)
