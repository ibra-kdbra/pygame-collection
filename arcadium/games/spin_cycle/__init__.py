"""Spin Cycle: a breathing arm spins round the arena; cut the lines, dodge the balls."""

import math

from ...gfx import draw, theme
from ..base import Achievement, GameInfo


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (20, 30, 24), theme.BG), (0, 0))
    cx, cy = w / 2, h / 2
    radius = min(w, h) * 0.42
    draw.glow(surf, (cx, cy), int(radius * 1.5), theme.LIME, 0.14)
    draw.circle(surf, (44, 66, 54), (cx, cy), radius, max(1, int(radius / 40)))
    # target lines fade in and out around the arena
    for i, (ang, rr) in enumerate(((0.5, 0.55), (2.4, 0.7), (4.1, 0.45), (5.4, 0.75))):
        k = ((t * 0.45 + i * 0.27) % 1.0)
        a = min(1.0, k * 6) * min(1.0, (1 - k) * 4)
        if a < 0.05:
            continue
        px, py = cx + math.cos(ang) * radius * rr, cy + math.sin(ang) * radius * rr
        tx, ty = -math.sin(ang), math.cos(ang)
        hl = radius * 0.2 * a
        col = theme.AMBER if i % 3 == 0 else theme.CYAN
        draw.glow(surf, (px, py), max(4, int(radius * 0.25)), col, 0.5 * a)
        draw.line(surf, col, (px - tx * hl, py - ty * hl), (px + tx * hl, py + ty * hl), max(2, int(radius * 0.07)))
    # a ball roams the arena
    bx = cx + math.cos(t * 1.1 + 0.6) * radius * 0.62
    by = cy + math.sin(t * 1.7) * radius * 0.55
    draw.glow(surf, (bx, by), max(4, int(radius * 0.3)), theme.RED, 0.6)
    draw.circle(surf, theme.RED, (bx, by), max(2.0, radius * 0.09))
    # the arm swings both ways and its length breathes
    ang = 3.0 * math.sin(t * 0.8)
    length = radius * (0.58 + 0.3 * math.sin(t * 1.3))
    tip = (cx + math.cos(ang) * length, cy + math.sin(ang) * length)
    for i in range(1, 6):
        a = ang - math.copysign(0.08 * i, math.cos(t * 0.8))
        l2 = radius * (0.58 + 0.3 * math.sin(t * 1.3 - 0.06 * i))
        draw.circle(surf, theme.mix(theme.BG, theme.LIME, 0.6 - i * 0.1), (cx + math.cos(a) * l2, cy + math.sin(a) * l2),
                    max(1.0, radius * (0.075 - i * 0.01)))
    draw.line(surf, theme.mix(theme.BG, theme.LIME, 0.7), (cx, cy), tip, max(1, int(radius / 28)))
    draw.glow(surf, tip, max(5, int(radius * 0.36)), theme.LIME, 0.9)
    draw.circle(surf, theme.WHITE, tip, max(2.0, radius * 0.08))
    draw.circle(surf, theme.SURFACE_2, (cx, cy), max(2.0, radius * 0.08))


INFO = GameInfo(
    id="spin_cycle",
    title="Spin Cycle",
    tagline="Steer the spinning tip through the lines.",
    description="A glowing arm spins around the arena while its length breathes in and out, and only its tip cuts. "
                "Tap to reverse the spin and steer the tip through lines that flash into view, following the dotted "
                "guides. Holding one direction builds a multiplier up to x5 and every reversal resets it, so choose "
                "your turns. Bouncing balls end the run if they touch the tip.",
    category="arcade",
    daily=True,
    entry="game:SpinCycle",
    controls=[("Space / Click / Tap", "Reverse spin (also Up / Down)"), ("Esc / P", "Pause")],
    color=theme.LIME,
    thumbnail=thumbnail,
    modes=["Normal", "Hard"],
    music="spin_cycle",
    order=23,
    replaces="Rotate Dash",
    year_style="One-tap spinner",
    achievements=[
        Achievement("first_cut", "First cut", "Cut a line with the tip of the arm."),
        Achievement("gold_line", "Gold standard", "Cut a golden line."),
        Achievement("full_spin", "Full spin", "Reach the x5 spin multiplier."),
        Achievement("clean_sweep", "Tip of the blade", "Cut 8 lines in a row without letting one run out.", secret=True),
        Achievement("hard_120", "Hard spin", "Score 150 in Hard."),
    ],
)
