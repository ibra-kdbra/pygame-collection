"""Neon Arena: a twin-stick arena shooter on a warping grid."""

import math

import pygame

from ...gfx import covers, draw, theme
from ..base import Achievement, GameInfo

COVER = covers.path("neon_arena")
_C = {"c": (90, 170, 255), "w": (196, 124, 255), "s": (90, 238, 150), "n": (255, 164, 72), "h": (255, 96, 176)}
_BG = (6, 8, 20)


def _rot(pts, x, y, a, s):
    ca, sa = math.cos(a), math.sin(a)
    return [(x + (px * ca - py * sa) * s, y + (px * sa + py * ca) * s) for px, py in pts]


def _poly(surf, col, pts, w):
    pygame.draw.lines(surf, theme.mix(_BG, col, 0.4), True, pts, w + 3)
    pygame.draw.lines(surf, col, True, pts, w)


def _warp(x, y, sources):
    dx = dy = 0.0
    for sx, sy, k, rad in sources:
        ddx, ddy = x - sx, y - sy
        d = math.hypot(ddx, ddy)
        if 1 < d < rad:
            f = (1 - d / rad) ** 2 * k / d
            dx += ddx * f
            dy += ddy * f
    return x + dx, y + dy


def thumbnail(surf, t):
    """The cover: the first yard with its sign burning, rendered by the engine (``tools/neon_arena_shots.py --cover``)."""
    art = covers.scaled(COVER, surf.get_size())
    if art is None:
        return _drawn(surf, t)
    covers.drift(surf, art, t)


def _drawn(surf, t):
    """Without the cover's file, a preview drawn by hand: the ship firing round it on a net that bends."""
    w, h = surf.get_size()
    u = h / 112.0
    surf.blit(draw.vgradient((w, h), (14, 14, 38), _BG), (0, 0))
    hole = (w * (0.74 + 0.03 * math.sin(t * 0.7)), h * 0.36)
    ring_t = (t * 0.9) % 1.4
    ring = (w * 0.28, h * 0.62, 18 * u, ring_t)
    n = 7
    sp = h / (n - 1)
    cols = int(w / sp) + 2
    step = max(3, int(sp / 2.2))
    base = (28, 40, 100)
    for gx in range(cols):
        pts = []
        for y in range(0, h + step, step):
            x0 = gx * sp
            rx, ry = x0 - ring[0], y - ring[1]
            rd = math.hypot(rx, ry) or 1
            off = (rd - ring_t * 70 * u)
            push = 14 * u * math.exp(-(off / (16 * u)) ** 2) * max(0.0, 1 - ring_t / 1.4) / rd
            px, py = _warp(x0 + rx * push, y + ry * push, [(hole[0], hole[1], -30 * u, 52 * u)])
            pts.append((px, py))
        pygame.draw.lines(surf, base, False, pts, 1)
    for gy in range(n):
        pts = []
        for x in range(0, w + step, step):
            y0 = gy * sp
            rx, ry = x - ring[0], y0 - ring[1]
            rd = math.hypot(rx, ry) or 1
            off = (rd - ring_t * 70 * u)
            push = 14 * u * math.exp(-(off / (16 * u)) ** 2) * max(0.0, 1 - ring_t / 1.4) / rd
            px, py = _warp(x + rx * push, y0 + ry * push, [(hole[0], hole[1], -30 * u, 52 * u)])
            pts.append((px, py))
        pygame.draw.lines(surf, base, False, pts, 1)
    wid = max(1, int(1.5 * u))
    # black hole
    for i, r in enumerate((15 * u, 10 * u)):
        a = t * (1.5 + i) * (-1) ** i
        pygame.draw.arc(surf, _C["h"], pygame.Rect(hole[0] - r, hole[1] - r, r * 2, r * 2), a, a + 2.2, wid)
    pygame.draw.circle(surf, (2, 2, 8), hole, 6 * u)
    pygame.draw.circle(surf, _C["h"], hole, 6 * u, wid)
    # ship in the middle, aiming around
    sx = w * 0.5 + math.sin(t * 0.9) * w * 0.12
    sy = h * 0.55 + math.cos(t * 1.3) * h * 0.1
    aim = t * 1.6
    for k in range(3):
        d = (t * 2.2 + k / 3) % 1.0
        bx, by = sx + math.cos(aim) * (10 + d * 60) * u, sy + math.sin(aim) * (10 + d * 60) * u
        pygame.draw.line(surf, (255, 240, 170), (bx, by), (bx + math.cos(aim) * 5 * u, by + math.sin(aim) * 5 * u), wid + 1)
    draw.glow(surf, (sx, sy), int(16 * u) + 3, theme.WHITE, 0.25)
    _poly(surf, (240, 250, 255), _rot([(14, 0), (-9, 9), (-4, 0), (-9, -9)], sx, sy, aim, 0.6 * u), wid)
    # a mixed crowd
    cx, cy = w * 0.18, h * 0.3
    _poly(surf, _C["c"], _rot([(1.15, 0), (0, 0.78), (-1.15, 0), (0, -0.78)], cx + math.sin(t) * 6 * u, cy, t, 7 * u), wid)
    pin = []
    for k in range(4):
        a = k * math.pi / 2
        for r, da in ((0.22, 0.0), (1.0, 0.12), (0.72, 0.85)):
            pin.append((math.cos(a + da) * r, math.sin(a + da) * r))
    _poly(surf, _C["w"], _rot(pin, w * 0.42, h * 0.2, t * 3, 8 * u), wid)
    _poly(surf, _C["s"], _rot([(-1, -1), (1, -1), (1, 1), (-1, 1)], w * 0.86, h * 0.78, t * 1.5, 6 * u), wid)
    for i in range(7):
        sxp = w * 0.62 + i * 6 * u * math.cos(0.4 * math.sin(t * 2 + i * 0.5))
        syp = h * 0.86 + math.sin(t * 3 - i * 0.6) * 4 * u
        pygame.draw.circle(surf, _C["n"], (sxp, syp), max(1.5, (4.5 - i * 0.3) * u), 1 if i else 0)
    # spawn ring contracting
    k = (t * 0.8) % 1.0
    pygame.draw.circle(surf, theme.mix(_BG, _C["c"], 0.3 + 0.7 * k), (w * 0.12, h * 0.8), (4 + 12 * (1 - k)) * u, wid)
    pygame.draw.rect(surf, (70, 120, 255), pygame.Rect(1, 1, w - 2, h - 2), 1)


INFO = GameInfo(
    id="neon_arena",
    title="Neon Arena",
    tagline="Twin-stick shooter on a grid that bends.",
    description="Move and aim separately over a net of light that ripples with every blast, in a yard full of old neon signs. Diamonds, pinwheels, splitters, snakes and gravity wells arrive behind rings of light. Collect gems for a multiplier and save a smart bomb.",
    category="arcade",
    post_fx={'bloom': 1.1, 'spread': 1.35, 'threshold': 0.48, 'white': 0.3},
    daily=True,
    entry="game:NeonArena",
    controls=[("WASD / left stick", "Move"), ("Mouse or arrow keys", "Aim and fire"), ("Space / right click / A", "Smart bomb"),
              ("Touch: two thumbs", "Left stick moves, right stick aims"), ("Esc / P / Start", "Pause")],
    color=theme.BLUE,
    thumbnail=thumbnail,
    modes=["Survival", "Waves"],
    score_label="Score",
    music="neon_arena",
    order=32,
    year_style="Twin-stick arena shooter",
    achievements=[
        Achievement("first_blast", "First blast", "Destroy an enemy."),
        Achievement("well_breaker", "Well breaker", "Shoot down a gravity well."),
        Achievement("multiplier_x8", "Gem magnet", "Reach a x8 multiplier in one run."),
        Achievement("wave_ten", "Wave ten", "Clear wave 10 in Waves."),
        Achievement("long_stand", "Long stand", "Last five minutes in Survival."),
    ],
)
