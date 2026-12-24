"""Flip Lane: two tethered orbs swap lanes while coloured squares and bars rush in."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

_COLS = (theme.CYAN, theme.PINK)
# Column pattern for the preview: which side the pair needs, and what rushes in.
_SIDES = (0, 1, 1, 0)
_KINDS = ("harvest", "gate", "harvest", "double")
_CUM_FLIPS = (0, 1, 1, 2)


def _flips_total(k):
    return 2 * (k // 4) + _CUM_FLIPS[k % 4]


def _ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def _sprite(kind, col, w, h):
    """Cached mini item: solid square for pickups, striped bar for hazards."""
    key = ("fl_thumb", kind, col, int(w), int(h))

    def make():
        s = pygame.Surface((int(w), int(h)), pygame.SRCALPHA)
        c = _COLS[col]
        r = max(1, int(h * 0.25))
        if kind == "sq":
            pygame.draw.rect(s, c, s.get_rect(), border_radius=r)
        else:
            pygame.draw.rect(s, theme.shade(c, 0.35), s.get_rect(), border_radius=r)
            pygame.draw.rect(s, c, s.get_rect(), max(1, int(h * 0.14)), border_radius=r)
        return s

    return draw.cached(key, make)


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (22, 16, 46), theme.BG), (0, 0))
    lane = (h * 0.3, h * 0.7)
    ox = w * 0.24
    rad = h * 0.2
    speed = w * 0.34
    period = 1.5
    for y in lane:
        pygame.draw.line(surf, (60, 66, 110), (0, y), (w, y), max(1, int(h / 90)))
    jmax = math.floor((t + 0.55 * period) / period) - 1
    ts = (jmax + 1) * period - 0.55 * period
    prev = _flips_total(jmax - 1)
    angle = math.pi * (prev + (_flips_total(jmax) - prev) * _ease((t - ts) / 0.3))
    isz = max(3.0, h * 0.11)
    for k in range(jmax - 1, jmax + 5):
        x = ox + ((k + 1) * period - t) * speed
        if x < -w * 0.2 or x > w * 1.2:
            continue
        s, kind = _SIDES[k % 4], _KINDS[k % 4]
        lane_of = (s, 1 - s)
        if kind == "harvest":
            for col in (0, 1):
                surf.blit(_sprite("sq", col, isz, isz), (x - isz / 2, lane[lane_of[col]] - isz / 2))
        else:
            bw = isz * 3
            for col in ((0,) if kind == "gate" else (0, 1)):
                surf.blit(_sprite("bar", col, bw, isz), (x - bw / 2, lane[1 - lane_of[col]] - isz / 2))
            if kind == "gate":
                surf.blit(_sprite("sq", 0, isz, isz), (x - isz / 2, lane[lane_of[0]] - isz / 2))
    pos = []
    for i in (0, 1):
        a = -math.pi / 2 + angle + i * math.pi
        pos.append((ox + math.cos(a) * rad * 0.55, h / 2 + math.sin(a) * rad))
    pygame.draw.line(surf, (200, 210, 255), pos[0], pos[1], max(1, int(h / 40)))
    for i, p in enumerate(pos):
        draw.glow(surf, p, max(4, int(h * 0.2)), _COLS[i], 0.8)
        draw.circle(surf, _COLS[i], p, max(2.0, h * 0.075))
        draw.circle(surf, theme.WHITE, p, max(1.0, h * 0.03))


INFO = GameInfo(
    id="flip_lane",
    title="Flip Lane",
    tagline="Swap two tethered orbs between lanes.",
    description="A cyan orb and a pink orb ride glowing rails, joined by a tether. Tap to swap their lanes: squares "
                "are collected only by the orb of the same colour, while striped bars hurt only the orb of the "
                "same colour. A bar snaps the tether at once; a missed column cracks one of your links. The rails "
                "keep speeding up and start throwing quick swap chains, so read ahead and keep your combo alive.",
    category="arcade",
    daily=True,
    entry="game:FlipLane",
    controls=[("Space / Click / Tap", "Swap lanes (also Up / Down / Enter)"), ("Esc / P", "Pause")],
    color=theme.CYAN,
    thumbnail=thumbnail,
    modes=["Easy", "Hard"],
    music="flip_lane",
    order=20,
    replaces="Connected",
    year_style="One-tap lane swapper",
    achievements=[
        Achievement("first_pickup", "Colour match", "Collect a square with the orb of its colour."),
        Achievement("gate_runner", "Gate runner", "Clear 10 gates in one run."),
        Achievement("full_multiplier", "Full multiplier", "Reach the x5 combo multiplier."),
        Achievement("hard_150", "Hard lanes", "Score 150 in Hard."),
    ],
)
