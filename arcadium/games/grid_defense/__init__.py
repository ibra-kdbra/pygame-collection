"""Circuit Siege: tower defence on a circuit board."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo


def thumbnail(surf, t):
    """A glowing trace with towers firing at a stream of crawlers."""
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (14, 30, 40), (8, 14, 28)), (0, 0))
    u = min(w / 16, h / 10)                      # board unit, scales with any thumbnail size
    sx, sy = w / 16, h / 10                      # stretch the layout to any aspect ratio
    pts = [(-0.5, 2), (5, 2), (5, 7), (10, 7), (10, 3), (16.5, 3)]
    P = [(x * sx, y * sy) for x, y in pts]
    width = max(3, int(u * 1.5))
    pygame.draw.lines(surf, (46, 58, 96), False, P, width)
    pygame.draw.lines(surf, (92, 108, 170), False, P, max(1, width // 6))
    # path length for placing crawlers
    segs = [(a, b, math.hypot(b[0] - a[0], b[1] - a[1])) for a, b in zip(P, P[1:], strict=False)]
    total = sum(s[2] for s in segs)

    def at(d):
        d %= total
        for a, b, ln in segs:
            if d <= ln:
                k = d / ln
                return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
            d -= ln
        return P[-1]

    towers = [((3.2, 4.4), theme.CYAN, 2.4), ((7.6, 4.8), theme.ORANGE, 3.2), ((7.7, 1.2), theme.AMBER, 2.3),
              ((12.4, 5.4), theme.VIOLET, 3.6)]
    enemies = []
    for i in range(7):
        d = (t * u * 3.2 + i * total / 7)
        x, y = at(d)
        enemies.append((x, y, i))
    for (tx, ty), col, rng in towers:
        cx, cy = tx * sx, ty * sy
        draw.circle(surf, (*col, 38), (cx, cy), rng * u, 1)
        near = min(enemies, key=lambda e: (e[0] - cx) ** 2 + (e[1] - cy) ** 2)
        if (near[0] - cx) ** 2 + (near[1] - cy) ** 2 < (rng * u) ** 2 and int(t * 6 + tx) % 2 == 0:
            pygame.draw.line(surf, col, (cx, cy), (near[0], near[1]), max(1, int(u * 0.18)))
        pygame.draw.rect(surf, (28, 34, 60), (cx - u * 0.6, cy - u * 0.6, u * 1.2, u * 1.2), border_radius=max(2, int(u * 0.25)))
        pygame.draw.rect(surf, col, (cx - u * 0.6, cy - u * 0.6, u * 1.2, u * 1.2), max(1, int(u * 0.16)),
                         border_radius=max(2, int(u * 0.25)))
        pygame.draw.circle(surf, theme.WHITE, (cx, cy), max(1, u * 0.2))
    for x, y, i in enemies:
        col = theme.PINK if i % 3 else theme.LIME
        pygame.draw.circle(surf, col, (x, y), max(2, u * (0.42 if i % 3 else 0.3)))
    # core at the exit
    ex, ey = P[-1]
    draw.glow(surf, (ex - u, ey), int(u * 3), theme.GREEN, 0.5 + 0.2 * math.sin(t * 3))
    pygame.draw.circle(surf, theme.GREEN, (ex - u, ey), max(2, u * 0.5), max(1, int(u * 0.18)))


INFO = GameInfo(
    id="grid_defense",
    title="Circuit Siege",
    tagline="Hold the board against waves of hostile code.",
    description="Build five kinds of tower on a circuit board and stop twenty waves of crawlers, shields, healers and "
                "bosses from reaching the core. Upgrade through three tiers, retarget each tower, call waves early "
                "for bonus credits and earn up to three stars on six boards, or go Endless and see how long you last.",
    category="action",
    post_fx={'bloom': 0.8, 'spread': 1.2, 'threshold': 0.55},
    entry="game:CircuitSiege",
    controls=[("Click / Tap", "Pick a tower, then a tile"), ("1-5, Arrows, Enter", "Choose, move, build"),
              ("U / S / Tab", "Upgrade, sell, retarget"), ("N / F", "Next wave / double speed"),
              ("Esc / P", "Pause")],
    color=theme.GREEN,
    thumbnail=thumbnail,
    modes=["Campaign", "Endless"],
    score_label="Score",
    music="grid_defense",
    order=20,
    year_style="Tower defence",
    achievements=[
        Achievement("power_on", "Power on", "Build your first tower."),
        Achievement("full_tier", "Full tier", "Upgrade a tower to its top tier."),
        Achievement("core_held", "Core held", "Win a board in Campaign."),
        Achievement("spotless_board", "Spotless board", "Win a Campaign board with three stars."),
        Achievement("long_siege", "Long siege", "Clear wave 25 in Endless."),
    ],
)
