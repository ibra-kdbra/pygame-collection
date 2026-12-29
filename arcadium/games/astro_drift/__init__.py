"""Astro Drift: an inertia ship in a wrap-around field, shooting rocks that split into smaller rocks."""

import math
import random

import pygame

from ...gfx import covers, draw, theme
from ..base import Achievement, GameInfo

COVER = covers.path("astro_drift")
_SHIP = [(19, 0), (-13, 11.5), (-7, 0), (-13, -11.5)]
_ROCKS = []
_rnd = random.Random(4)
for _i in range(5):
    _n = _rnd.randint(9, 12)
    _ROCKS.append([(math.cos(a / _n * math.tau) * _rnd.uniform(0.74, 1.1), math.sin(a / _n * math.tau) * _rnd.uniform(0.74, 1.1))
                   for a in range(_n)])


def _poly(surf, color, pts, width, halo=True):
    if halo:
        pygame.draw.lines(surf, theme.mix((6, 8, 18), color, 0.32), True, pts, width + 3)
    pygame.draw.lines(surf, color, True, pts, width)


def thumbnail(surf, t):
    """The cover: your tug at the Rings, rendered by the engine (``tools/astro_drift_shots.py --cover``)."""
    art = covers.scaled(COVER, surf.get_size())
    if art is None:
        return _drawn(surf, t)
    covers.drift(surf, art, t)


def _drawn(surf, t):
    """Without the cover's file, a preview drawn by hand: the ship among rocks of light."""
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (14, 14, 38), (6, 8, 18)), (0, 0))
    u = h / 112.0
    draw.glow(surf, (w * 0.3, h * 0.3), int(h * 0.9), (60, 40, 140), 0.3)
    wid = max(1, int(1.6 * u))
    rnd = random.Random(2)
    for _ in range(26):
        x, y = rnd.random() * w, rnd.random() * h
        c = rnd.randint(70, 200)
        surf.set_at((int(x), int(y)), (c, c, c + 20))
    # drifting rocks wrap around the frame
    specs = [(0.2, 0.3, 0.035, 0.02, 21, 0, (120, 205, 255)), (0.75, 0.6, -0.03, 0.025, 15, 1, (140, 240, 200)),
             (0.55, 0.15, 0.02, -0.03, 9, 2, (255, 220, 130)), (0.9, 0.2, -0.025, 0.02, 11, 3, (255, 220, 130)),
             (0.35, 0.85, 0.03, -0.02, 13, 4, (140, 240, 200))]
    for bx, by, vx, vy, rad, idx, col in specs:
        x = ((bx + vx * t) % 1.0) * w
        y = ((by + vy * t) % 1.0) * h
        r = rad * u
        ang = t * (0.5 + idx * 0.2)
        ca, sa = math.cos(ang), math.sin(ang)
        pts = [(x + (px * ca - py * sa) * r, y + (px * sa + py * ca) * r) for px, py in _ROCKS[idx]]
        _poly(surf, col, pts, wid)
    # ship circles the centre and fires
    ang = t * 0.9
    sx = w / 2 + math.cos(ang) * w * 0.2
    sy = h / 2 + math.sin(ang) * h * 0.22
    head = ang + math.pi / 2
    ca, sa = math.cos(head), math.sin(head)
    for k in range(3):
        d = ((t * 1.6 + k / 3) % 1.0)
        bx, by = sx + ca * (14 + d * 50) * u, sy + sa * (14 + d * 50) * u
        draw.glow(surf, (bx, by), max(3, int(6 * u)), theme.CYAN, 0.8)
        pygame.draw.circle(surf, theme.WHITE, (bx, by), max(1, 1.4 * u))
    s = 0.62 * u
    pts = [(sx + (px * ca - py * sa) * s, sy + (px * sa + py * ca) * s) for px, py in _SHIP]
    draw.glow(surf, (sx, sy), int(18 * u) + 3, theme.CYAN, 0.25)
    fl = (sx - ca * 11 * s, sy - sa * 11 * s), (sx - ca * (16 + 5 * math.sin(t * 30)) * s, sy - sa * (16 + 5 * math.sin(t * 30)) * s)
    pygame.draw.line(surf, (255, 170, 80), fl[0], fl[1], wid + 1)
    _poly(surf, (230, 245, 255), pts, wid)
    # a saucer slides across
    ux = ((t * 0.12) % 1.4 - 0.2) * w
    uy = h * (0.12 + 0.05 * math.sin(t * 2))
    k = 0.4 * u
    pygame.draw.lines(surf, (255, 100, 140), True, [(ux - 24 * k, uy + 3 * k), (ux - 16 * k, uy + 10 * k), (ux + 16 * k, uy + 10 * k),
                                                   (ux + 24 * k, uy + 3 * k)], wid)
    pygame.draw.lines(surf, (255, 100, 140), False, [(ux - 16 * k, uy + 3 * k), (ux - 9 * k, uy - 4 * k), (ux + 9 * k, uy - 4 * k),
                                                    (ux + 16 * k, uy + 3 * k)], wid)


INFO = GameInfo(
    id="astro_drift",
    title="Astro Drift",
    tagline="Glide, turn and shoot rocks that split apart.",
    description="Fly a small tug past five worlds and break the rocks that drift by: large ones into halves, halves into bright splinters. What leaves the sky on one side comes back on the other. Beware careless large saucers and small ones that aim, and jump when nothing else helps. Zen is three quiet minutes over home, until the sun is up.",
    category="arcade",
    post_fx={'bloom': 1.05, 'spread': 1.35, 'threshold': 0.45, 'white': 0.4, 'vignette': 0.35},
    daily=True,
    entry="game:AstroDrift",
    controls=[("Left and right / A, D / left stick", "Turn"), ("Up and down / W, S", "Thrust and brake"), ("Space / J / gamepad A", "Fire"),
              ("K / Shift / gamepad X", "Jump somewhere else (it can go wrong)"), ("Mouse", "Aim. Left button: thrust and fire. Right button: fire"),
              ("Touch", "The ship flies to your finger and fires"), ("Esc / P / Start", "Pause")],
    color=theme.CYAN,
    thumbnail=thumbnail,
    modes=["Classic", "Zen"],
    score_label="Score",
    music="astro_drift",
    order=31,
    year_style="Inertia rock-shooter",
    achievements=[
        Achievement("first_crack", "Rock splitter", "Shoot a rock and watch it split."),
        Achievement("small_target", "Small target", "Shoot down a small saucer in Classic."),
        Achievement("clean_sweep", "Rock steady", "Clear wave 6 or later without losing a ship in Classic."),
        Achievement("full_multiplier", "Zen gunner", "Reach the x5.0 multiplier in Zen."),
    ],
)
