"""Hex Pulse: orbit a pulsing hexagon and slip through the gaps of shrinking walls."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo
from .render import HEX_A, ORBIT, SECTOR, corner_vectors, draw_hexagon, draw_player, draw_walls, mix

_SPACING = 118.0   # world units between rows in the preview
_SPEED = 1.15      # rows per second in the preview


def _gap(n: int) -> int:
    return (n * 5 + n // 2) % 6


def _smooth(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def thumbnail(surf, t):
    w, h = surf.get_size()
    cx, cy = w / 2, h / 2
    k = min(w, h) * 0.5 / 320.0
    accent = theme.PINK
    pulse = max(0.0, 1.0 - ((t * 2.0) % 1.0) * 2.2)
    rot = t * 0.45
    corners = corner_vectors(rot)
    far = math.hypot(w, h)
    surf.fill(mix(theme.BG, accent, 0.05))
    light = mix(theme.BG, accent, 0.11 + 0.05 * pulse)
    for i in range(0, 6, 2):
        u0, u1 = corners[i], corners[i + 1]
        pygame.draw.polygon(surf, light, [(cx, cy), (cx + u0[0] * far, cy + u0[1] * far),
                                          (cx + u1[0] * far, cy + u1[1] * far)])
    draw.glow(surf, (cx, cy), int(min(w, h) * 0.6), accent, 0.22 + 0.12 * pulse)

    q = t * _SPEED
    rows = []
    for n in range(int(q) - 1, int(q) + 5):
        a = ORBIT + (n - q) * _SPACING
        if a + 30 < HEX_A or a > 330:
            continue
        rows.append((a, 30.0, 63 & ~(1 << _gap(n))))
    draw_walls(surf, cx, cy, k, corners, rows, accent, mix(accent, theme.WHITE, 0.55))

    nxt = math.ceil(q)
    d = nxt - q
    a0 = (_gap(nxt - 1) + 0.5) * SECTOR
    a1 = (_gap(nxt) + 0.5) * SECTOR
    diff = (a1 - a0 + math.pi) % math.tau - math.pi
    angle = a0 + diff * _smooth(1.0 - d / 0.6)
    s = 1.0 + 0.14 * pulse
    draw_hexagon(surf, cx, cy, HEX_A * k * s * 1.15, rot, theme.SURFACE, mix(accent, theme.WHITE, 0.35),
                 max(1, 4 * k))
    px, py = draw_player(surf, cx, cy, k, rot, angle, theme.WHITE, 1.25)
    draw.glow(surf, (px, py), max(6, int(26 * k)), theme.CYAN, 0.9)


INFO = GameInfo(
    id="hex_pulse",
    title="Hex Pulse",
    tagline="Five places, one beat. Be in the gap.",
    description="Fly round the core and be in the gap when each wall lands, always on the beat. Every sixteen seconds you "
                "fall through the core into another place with a rule of its own: rings that turn, thin ice, long lanes "
                "of hot iron, ways out on the far side.",
    category="3d",
    post_fx={'bloom': 0.95, 'spread': 1.3},
    daily=True,
    entry="game:HexPulse",
    controls=[("Left / Right  ·  A / D", "Rotate around the hexagon"),
              ("Hold left / right side", "Mouse or touch steering"),
              ("Up / Down", "Before the start: begin in a place you have reached"),
              ("Esc / P", "Pause")],
    color=theme.PINK,
    thumbnail=thumbnail,
    modes=["Normal", "Hard", "Hyper"],
    score_label="Time",
    higher_is_better=True,
    format_score=lambda v: f"{v:.1f} sec",
    music=None,                               # the places are heard instead (sound.py)
    order=20,
    replaces="Hex Dash",
    year_style="Rhythmic survival",
    achievements=[
        Achievement("first_beats", "Finding the beat", "Survive 15 seconds in any mode."),
        Achievement("hairline", "Hairline", "Make 8 close calls in one run."),
        Achievement("full_minute", "Full minute", "Survive 60 seconds in Normal."),
        Achievement("all_the_way", "Above the clouds", "Fall all the way to the fifth place."),
        Achievement("hyper_30", "Hyper nerve", "Survive 30 seconds in Hyper."),
    ],
)
