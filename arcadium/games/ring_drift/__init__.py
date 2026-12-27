"""Ring Drift: ride a glowing ring, grab dots in colour order and dodge sweeping hazards."""

import math

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

_DOTS = ((0.5, 0), (1.55, 1), (2.45, 2), (3.35, 0), (4.3, 1), (5.2, 2))
_COLS = (theme.CYAN, theme.PINK, theme.AMBER)


def _shape(surf, kind, x, y, r, col):
    if kind == 0:
        draw.circle(surf, col, (x, y), r)
    elif kind == 1:
        draw.polygon(surf, col, [(x, y - r * 1.25), (x + r * 1.05, y), (x, y + r * 1.25), (x - r * 1.05, y)])
    else:
        draw.polygon(surf, col, [(x, y - r * 1.2), (x + r * 1.15, y + r * 0.85), (x - r * 1.15, y + r * 0.85)])


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (30, 16, 46), theme.BG), (0, 0))
    cx, cy = w / 2, h / 2
    radius = min(w, h) * 0.36
    dot = max(2.0, radius * 0.1)
    band = max(2, int(radius * 0.12))
    draw.glow(surf, (cx, cy), int(radius * 1.7), theme.VIOLET, 0.22)
    draw.circle(surf, (58, 64, 112), (cx, cy), radius, band)
    # a hazard arc sweeps the ring
    sa = t * 0.8
    pts = []
    for i in range(7):
        a = sa + i * 0.1
        pts.append((cx + math.cos(a) * (radius + band), cy + math.sin(a) * (radius + band)))
    for i in range(6, -1, -1):
        a = sa + i * 0.1
        pts.append((cx + math.cos(a) * (radius - band), cy + math.sin(a) * (radius - band)))
    draw.polygon(surf, theme.RED, pts)
    for a, k in _DOTS:
        pulse = 1 + 0.15 * math.sin(t * 4 + a)
        px, py = cx + math.cos(a) * radius, cy + math.sin(a) * radius
        draw.glow(surf, (px, py), max(4, int(dot * 3.2)), _COLS[k], 0.5)
        _shape(surf, k, px, py, dot * pulse, _COLS[k])
    # the rider swings back and forth: it keeps flipping direction
    pa = 2.3 * math.sin(t * 0.9) + 0.6
    px, py = cx + math.cos(pa) * radius, cy + math.sin(pa) * radius
    dirn = math.cos(t * 0.9)
    for i in range(1, 5):
        a = pa - math.copysign(0.09 * i, dirn)
        draw.circle(surf, theme.mix(theme.BG, theme.CYAN, 0.7 - i * 0.15),
                    (cx + math.cos(a) * radius, cy + math.sin(a) * radius), dot * (1.1 - i * 0.15))
    draw.glow(surf, (px, py), max(5, int(dot * 4)), theme.CYAN, 0.9)
    draw.circle(surf, theme.WHITE, (px, py), dot * 1.2)


INFO = GameInfo(
    id="ring_drift",
    title="Ring Drift",
    tagline="Ride the ring, match the shapes.",
    description="Glide around a glowing ring and tap to reverse direction. The shape shown under the score is the "
                "dot to grab next: take it and the cycle moves on, touch a wrong one and the combo breaks and a "
                "hazard arc lights on the spot. Sweeping arcs cost lives, dots start to drift, a fourth shape joins "
                "the cycle and wide and twin sweepers follow. Chase golden stars and keep the chain alive.",
    category="arcade",
    daily=True,
    entry="game:RingDrift",
    controls=[("Space / Click / Tap", "Reverse direction (also Up / Down)"), ("Esc / P", "Pause")],
    color=theme.VIOLET,
    thumbnail=thumbnail,
    modes=["Normal", "Hard"],
    music="ring_drift",
    order=22,
    replaces="Qircle Rush",
    year_style="Orbital colour chaser",
    achievements=[
        Achievement("first_match", "Colour matched", "Collect a dot that matches your shape."),
        Achievement("star_catcher", "Star catcher", "Collect a golden star."),
        Achievement("full_chain", "Six-fold drift", "Reach the x6 multiplier."),
        Achievement("fourth_shape", "Square one", "Collect a square dot once the fourth shape joins."),
        Achievement("hard_300", "Hard drift", "Score 100 in Hard."),
    ],
)
