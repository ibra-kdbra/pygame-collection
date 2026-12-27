"""Wall Weaver: zig-zag through sliding walls and collect glowing orbs."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo


def _gap(k):
    """Deterministic gap centre (0..1) for wall number k in the preview."""
    return 0.5 + 0.27 * math.sin(k * 2.3 + 1.0) + 0.1 * math.sin(k * 0.9)


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (14, 24, 50), theme.BG), (0, 0))
    fw = min(w * 0.62, h * 0.86)
    fx = (w - fw) / 2
    pygame.draw.rect(surf, (18, 24, 46), (fx, 0, fw, h))
    edge = max(1, int(h / 70))
    for x in (fx, fx + fw):
        pygame.draw.line(surf, theme.TEAL, (x, 0), (x, h), edge)
    spacing = h * 0.55
    speed = h * 0.42
    by = h * 0.8
    gw = fw * 0.34
    thick = max(3.0, h * 0.075)
    r = max(2.0, h * 0.045)
    prog = t * speed / spacing
    kf = math.floor(prog)
    frac = prog - kf
    k0 = math.floor((t * speed - 1.1 * h + by) / spacing)
    for k in range(k0, k0 + 4):
        y = by + t * speed - k * spacing
        if y < -thick or y > h + thick:
            continue
        gx = fx + fw * min(0.8, max(0.2, _gap(k)))
        left = pygame.Rect(fx, y - thick / 2, gx - gw / 2 - fx, thick)
        right = pygame.Rect(gx + gw / 2, y - thick / 2, fx + fw - gx - gw / 2, thick)
        for rc in (left, right):
            pygame.draw.rect(surf, (62, 70, 128), rc, border_radius=max(1, int(thick / 3)))
        # an orb floats between this wall and the next
        ox = fx + fw * min(0.8, max(0.2, (_gap(k) + _gap(k + 1)) / 2))
        oy = y - spacing / 2
        if 0 < oy < h:
            draw.glow(surf, (ox, oy), max(4, int(r * 3)), theme.WHITE, 0.6)
            draw.circle(surf, theme.WHITE, (ox, oy), r * 0.7)
    s = min(1.0, max(0.0, (frac - 0.15) / 0.6))
    s = s * s * (3 - 2 * s)
    bx = fx + fw * (min(0.8, max(0.2, _gap(kf))) * (1 - s) + min(0.8, max(0.2, _gap(kf + 1))) * s)
    draw.glow(surf, (bx, by), max(6, int(r * 4)), theme.TEAL, 0.9)
    draw.circle(surf, theme.WHITE, (bx, by), r)


INFO = GameInfo(
    id="wall_weaver",
    title="Wall Weaver",
    tagline="Weave through sliding walls.",
    description="Your ball glides sideways and bounces off the edges; tap to reverse it. Walls slide in from both "
                "sides and leave a gap, so weave through each one, grab the glowing orbs in between and chain them "
                "for a multiplier. The walls fall faster and the gaps shrink the longer you survive.",
    category="arcade",
    daily=True,
    entry="game:WallWeaver",
    controls=[("Space / Click / Tap", "Reverse direction"), ("Left / Right", "Set direction"),
              ("Esc / P", "Pause")],
    color=theme.TEAL,
    thumbnail=thumbnail,
    modes=["Normal", "Hard"],
    music="wall_weaver",
    order=21,
    replaces="Dodgy Walls",
    year_style="One-tap weaving",
    achievements=[
        Achievement("first_gap", "Through the gap", "Pass your first wall."),
        Achievement("orb_chain", "Orb chain", "Collect 5 orbs in a row."),
        Achievement("wall_runner", "Wall runner", "Pass 30 walls in one run."),
        Achievement("hard_250", "Needle and thread", "Score 250 in Hard."),
    ],
)
