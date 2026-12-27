"""Brickstorm: a paddle-and-ball brick breaker with 20 stages, capsules and chain explosions."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

_COLORS = [theme.CYAN, theme.BLUE, theme.VIOLET, theme.PINK, theme.ORANGE]


def _tri(x):
    """Triangle wave 0..1..0 with period 1."""
    x %= 1.0
    return 1 - abs(2 * x - 1)


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (20, 30, 74), (8, 10, 24)), (0, 0))
    u = h / 112.0
    cols, rows = 7, 4
    bw = w * 0.86 / cols
    bh = max(3.0, 9 * u)
    x0 = (w - bw * cols) / 2
    y0 = 10 * u
    cycle = 11.0
    ph = t % cycle
    # the ball bounces on triangle waves; bricks vanish on a staggered schedule that loops
    bx = w * 0.12 + _tri(t * 0.23) * w * 0.76
    by = y0 + rows * bh + 4 * u + _tri(t * 0.37 + 0.2) * (h * 0.86 - (y0 + rows * bh + 12 * u))
    px = bx + math.sin(t * 1.3) * 6 * u
    for r in range(rows):
        for c in range(cols):
            idx = r * cols + c
            col = _COLORS[r % len(_COLORS)]
            rect = pygame.Rect(int(x0 + c * bw + 1), int(y0 + r * bh + 1), max(2, int(bw - 2)), max(2, int(bh - 2)))
            vanish = 1.0 + (idx * 37 % 23) / 23 * 8.0
            drop_in = clamp01((ph - idx * 0.012) / 0.5)
            if ph < vanish and drop_in > 0:
                rect.y -= int((1 - drop_in) * 14 * u)
                if r == 0 and c in (2, 4):
                    pygame.draw.rect(surf, (150, 160, 184), rect, border_radius=2)   # metal
                    pygame.draw.line(surf, (90, 98, 120), rect.bottomleft, rect.topright, 1)
                elif r == 1 and c == 3:
                    pygame.draw.rect(surf, (214, 150, 255), rect, border_radius=2)   # tough
                    if ph > vanish * 0.5:
                        pygame.draw.line(surf, (30, 20, 50), rect.midtop, rect.midbottom, 1)
                else:
                    pygame.draw.rect(surf, col, rect, border_radius=2)
                    pygame.draw.line(surf, theme.shade(col, 1.5), rect.topleft, (rect.right - 1, rect.y), 1)
            elif 0 <= ph - vanish < 0.3:
                k = (ph - vanish) / 0.3
                big = rect.inflate(int(8 * u * k), int(8 * u * k))
                pygame.draw.rect(surf, theme.mix(col, theme.BG, k), big, 1, border_radius=3)
    # a capsule drifting down from a broken brick
    ck = (t * 0.28) % 1.0
    cy = y0 + 2 * bh + ck * (h * 0.78 - y0 - 2 * bh)
    cx = w * (0.3 + 0.4 * _tri(t * 0.11))
    cap = pygame.Rect(0, 0, max(6, int(18 * u)), max(4, int(8 * u)))
    cap.center = (int(cx), int(cy))
    draw.glow(surf, cap.center, max(4, int(12 * u)), theme.LIME, 0.5)
    pygame.draw.rect(surf, theme.LIME, cap, border_radius=cap.h // 2)
    pygame.draw.rect(surf, theme.WHITE, cap, 1, border_radius=cap.h // 2)
    # paddle and ball
    pw = max(14, int(30 * u))
    prect = pygame.Rect(0, 0, pw, max(3, int(5 * u)))
    prect.center = (int(min(max(px, pw / 2 + 2), w - pw / 2 - 2)), int(h * 0.92))
    draw.glow(surf, prect.center, pw, theme.CYAN, 0.3)
    pygame.draw.rect(surf, theme.CYAN, prect, border_radius=prect.h // 2)
    pygame.draw.rect(surf, theme.WHITE, prect, 1, border_radius=prect.h // 2)
    for k in range(1, 4):
        pygame.draw.circle(surf, theme.mix(theme.BG, theme.WHITE, 0.15 * (4 - k) / 3), (bx - k * 2.2 * u, by + k * 2.4 * u),
                           max(1, 3 * u - k * 0.5 * u))
    draw.glow(surf, (bx, by), max(5, int(14 * u)), theme.CYAN, 0.6)
    pygame.draw.circle(surf, theme.WHITE, (bx, by), max(2, 3.6 * u))


def clamp01(v):
    return 0.0 if v < 0 else 1.0 if v > 1 else v


INFO = GameInfo(
    id="brickstorm",
    title="Brickstorm",
    tagline="Smash 20 stages of bricks and chain explosions.",
    description="Slide the paddle, angle each rebound by where the ball lands, and smash twenty handcrafted walls of normal, armoured, steel and explosive bricks. Catch capsules for lasers, multi-ball and more, and dodge the shrink hazard.",
    category="arcade",
    post_fx={'bloom': 0.65, 'threshold': 0.62},
    daily='Endless',
    entry="game:Brickstorm",
    controls=[("Mouse / touch", "Slide the paddle"), ("A D / Arrows", "Slide the paddle"),
              ("Space / Click", "Launch, fire, release"), ("Q / E", "Pick a stage"), ("Esc / P", "Pause")],
    color=theme.PINK,
    thumbnail=thumbnail,
    modes=["Campaign", "Endless"],
    score_label="Score",
    music="brickstorm",
    order=30,
    year_style="Paddle-and-ball brick breaker",
    achievements=[
        Achievement("first_crack", "First crack", "Break your first brick."),
        Achievement("wall_down", "Wall down", "Clear a stage."),
        Achievement("chain_reaction", "Chain reaction", "Set off an explosive brick with another blast."),
        Achievement("endless_8", "Endless wall", "Reach stage 8 in Endless."),
        Achievement("storm_breaker", "Storm breaker", "Clear all 20 stages in Campaign."),
    ],
)
