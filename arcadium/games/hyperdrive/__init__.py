"""Hyperdrive: an endless low-poly dodger over a neon grid."""

import math

import pygame

from ...gfx import covers, draw, theme
from ..base import Achievement, GameInfo

_OBS = ((70, 200, 255), (255, 90, 190), (150, 110, 255))
_HORIZON = (170, 44, 130)
_GROUND = (12, 7, 30)


def _shade(c, k):
    return (min(255, int(c[0] * k)), min(255, int(c[1] * k)), min(255, int(c[2] * k)))


COVER = covers.path("hyperdrive")


def thumbnail(surf, t):
    """The cover art drifting slowly, with lines of light streaming past; the drawing below if it is missing
    (``tools/hyperdrive_shots.py --cover`` renders it)."""
    art = covers.scaled(COVER, surf.get_size())
    if art is None:
        return _drawn(surf, t)
    covers.drift(surf, art, t)
    covers.speed_lines(surf, t, vanish=(0.5, 0.42), tint=(30, 0, 40))


def _drawn(surf, t):
    """Hand-projected preview: sun, grid, three rushing blocks and a banking ship."""
    w, h = surf.get_size()
    cx = w / 2
    hy = h * 0.42
    surf.blit(draw.vgradient((w, int(hy) + 1), (20, 8, 52), _HORIZON), (0, 0))
    r = h * 0.22
    pygame.draw.circle(surf, (255, 170, 90), (cx, hy - r * 0.15), r)
    pygame.draw.circle(surf, (255, 96, 150), (cx, hy + r * 0.2), r * 0.78)
    pygame.draw.rect(surf, _GROUND, (0, hy, w, h - hy))
    surf.fill(theme.mix(_GROUND, _HORIZON, 0.4), (0, hy, w, max(1, h * 0.02)))
    span = h - hy
    # grid: lateral lines rush towards the viewer, longitudinal lines converge on the horizon
    for i in range(-6, 7):
        x2 = cx + i * w * 0.2
        pygame.draw.line(surf, theme.mix(_GROUND, (255, 84, 190), 0.55), (cx + i * w * 0.012, hy), (x2, h),
                         max(1, int(h / 90)))
    n = 9
    for i in range(n):
        p = ((i + (t * 1.1) % 1) / n)
        y = hy + span * p ** 2.2
        pygame.draw.line(surf, theme.mix(_GROUND, (255, 84, 190), 0.25 + 0.7 * p), (0, y), (w, y), max(1, int(h / 90)))
    # blocks coming at the ship
    for k in range(3):
        p = (t * 0.32 + k / 3) % 1.0
        z = p ** 2.2
        y = hy + span * z
        size = (0.05 + 0.5 * z) * h * 0.5
        lane = ((k * 2 + 1) % 3 - 1) * 0.55
        x = cx + lane * w * 0.5 * (0.15 + z * 1.1)
        col = theme.mix(_HORIZON, _OBS[k], min(1.0, p * 1.6))
        pts = [(x - size / 2, y), (x + size / 2, y), (x + size / 2, y - size), (x - size / 2, y - size)]
        pygame.draw.polygon(surf, _shade(col, 0.55), pts)
        pygame.draw.polygon(surf, _shade(col, 1.0), [(x - size / 2, y - size), (x + size / 2, y - size),
                                                       (x + size * 0.36, y - size * 1.22),
                                                       (x - size * 0.36, y - size * 1.22)])
        pygame.draw.lines(surf, _shade(col, 1.25), True, pts, max(1, int(h / 110)))
    # the ship weaves left and right and banks into each turn
    sx = cx + math.sin(t * 1.3) * w * 0.2
    bank = math.cos(t * 1.3) * 0.5
    sy = h * 0.8
    u = h * 0.11
    wing = u * 1.5
    tilt = u * 0.35 * bank
    hull = [(sx, sy - u * 1.1), (sx + u * 0.38, sy + u * 0.5), (sx - u * 0.38, sy + u * 0.5)]
    pygame.draw.polygon(surf, (90, 220, 255), [(sx, sy - u * 0.2), (sx + wing, sy + u * 0.7 - tilt),
                                               (sx + u * 0.3, sy + u * 0.55)])
    pygame.draw.polygon(surf, (90, 220, 255), [(sx, sy - u * 0.2), (sx - wing, sy + u * 0.7 + tilt),
                                               (sx - u * 0.3, sy + u * 0.55)])
    pygame.draw.polygon(surf, (232, 238, 255), hull)
    draw.glow(surf, (sx, sy + u * 0.6), max(4, int(u * 1.1)), (90, 220, 255), 0.9)


INFO = GameInfo(
    id="hyperdrive",
    title="Hyperdrive",
    tagline="Race a neon grid and weave through the fog.",
    description="Pilot a low-poly ship down an endless grid at ever-rising speed. Steer through fields of cubes, "
                "pillars, corridors and moving gates, graze obstacles for near-miss bonuses and grab glowing orbs "
                "for a burst of boost. Every thirty seconds the sector changes colour and brings a new pattern.",
    category="3d",
    post_fx={'bloom': 0.75, 'spread': 1.25, 'threshold': 0.6, 'white': 0.12, 'saturation': 1.06},
    daily=True,
    entry="game:Hyperdrive",
    controls=[("← → / A D", "Steer"), ("Mouse", "Move to steer"), ("Touch", "Hold left or right half"),
              ("Esc / P", "Pause")],
    color=theme.PINK,
    thumbnail=thumbnail,
    modes=["Normal", "Insane"],
    score_label="Score",
    music="hyperdrive",
    order=20,
    year_style="Endless 3D dodger",
    achievements=[
        Achievement("first_orb", "Charged up", "Collect a glowing orb."),
        Achievement("close_shave", "Close shave", "Graze an obstacle for a near-miss bonus."),
        Achievement("near_chain", "Knife edge", "Chain 5 near misses in a row."),
        Achievement("sector_5", "Deep space", "Reach sector 5 in Normal."),
        Achievement("insane_3", "Past the limit", "Reach sector 3 in Insane."),
    ],
)
