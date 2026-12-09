"""Orbit Dash: dash from the hub to the target while hazards circle on the rings."""

import math

from ...gfx import draw, theme
from ..base import Achievement, GameInfo


def thumbnail(surf, t):
    w, h = surf.get_size()
    cx, cy = w / 2, h / 2
    surf.blit(draw.vgradient((w, h), (26, 14, 44), theme.BG), (0, 0))
    unit = min(w, h) / 2 * 0.86
    draw.glow(surf, (cx, cy), int(unit * 1.2), theme.PINK, 0.18)
    for i in range(1, 5):
        draw.circle(surf, (90, 70, 140), (cx, cy), unit * i / 4, max(1, int(unit / 60)))
    for i, speed in enumerate((1.4, -1.0, 0.7)):
        r = unit * (i + 1) / 4
        for k in range(2 + i % 2):
            a = t * speed + k * math.tau / (2 + i % 2) + i
            draw.glow(surf, (cx + math.cos(a) * r, cy + math.sin(a) * r), int(unit * 0.12), theme.PINK, 0.6)
            draw.circle(surf, theme.PINK, (cx + math.cos(a) * r, cy + math.sin(a) * r), max(2, unit * 0.055))
    tx, ty = cx + unit, cy
    draw.glow(surf, (tx, ty), int(unit * 0.16), theme.AMBER, 0.9)
    draw.circle(surf, theme.AMBER, (tx, ty), max(2, unit * 0.05))
    p = (math.sin(t * 2) * 0.5 + 0.5) * unit
    draw.glow(surf, (cx + p, cy), int(unit * 0.14), theme.CYAN, 0.9)
    draw.circle(surf, theme.WHITE, (cx + p, cy), max(2, unit * 0.06))


INFO = GameInfo(
    id="orbit_dash",
    title="Orbit Dash",
    tagline="Thread the needle between orbiting hazards.",
    description="Dash from the hub to the glowing target on the outer ring, then snap back. Hazards circle on every "
                "ring and some of them reverse each time you tap. Time it right, chain near misses, and keep the "
                "streak alive as the rings speed up.",
    category="arcade",
    daily=True,
    entry="game:OrbitDash",
    controls=[("Space / Click / Tap", "Dash to the target"), ("Esc / P", "Pause")],
    color=theme.PINK,
    thumbnail=thumbnail,
    modes=["Normal", "Hard"],
    music="arcade",
    order=10,
    replaces="Arc Dash",
    year_style="One-tap timing game",
    achievements=[
        Achievement("first_contact", "First contact", "Reach the outer target once."),
        Achievement("close_call", "Close call", "Graze a hazard without hitting it."),
        Achievement("in_rhythm", "In rhythm", "Collect 10 targets in a row."),
        Achievement("hard_nerves", "Nerves of steel", "Score 40 in Hard."),
    ],
)
