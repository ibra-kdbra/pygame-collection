"""Skyline Stack: drop sliding slabs onto a tower and shave off whatever overhangs."""

import colorsys
import math

import pygame

from ...gfx import covers, draw, theme
from ..base import Achievement, GameInfo

COVER = covers.path("skyline_stack")
_HUES: dict[int, tuple] = {}


def floor_color(n: int) -> tuple:
    """Slab colour for floor ``n``: a slow walk around the hue wheel (shared with the game)."""
    c = _HUES.get(n)
    if c is None:
        r, g, b = colorsys.hsv_to_rgb((0.5 + 0.024 * n) % 1.0, 0.6, 1.0)
        c = _HUES[n] = (int(r * 255), int(g * 255), int(b * 255))
    return c


def _shade(c, k):
    return (min(255, int(c[0] * k)), min(255, int(c[1] * k)), min(255, int(c[2] * k)))


def _iso_box(surf, ox, oy, u, x0, x1, y0, y1, z0, z1, color):
    """Draw one isometric box (top + two visible sides) with hand-rolled projection."""
    kx, ky = 0.87 * u, 0.5 * u

    def p(x, y, z):
        return (ox + (x - z) * kx, oy + (x + z) * ky - y * u)

    poly = pygame.draw.polygon
    poly(surf, _shade(color, 0.58), [p(x0, y0, z1), p(x1, y0, z1), p(x1, y1, z1), p(x0, y1, z1)])
    poly(surf, _shade(color, 0.8), [p(x1, y0, z1), p(x1, y0, z0), p(x1, y1, z0), p(x1, y1, z1)])
    poly(surf, color, [p(x0, y1, z0), p(x1, y1, z0), p(x1, y1, z1), p(x0, y1, z1)])


def thumbnail(surf, t):
    """The cover: a cut piece tumbling off the tower, rendered by the engine (``tools/skyline_stack_shots.py --cover``)."""
    art = covers.scaled(COVER, surf.get_size())
    if art is None:
        return _drawn(surf, t)
    covers.drift(surf, art, t)


def _drawn(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (26, 30, 78), (92, 70, 150)), (0, 0))
    u = min(w / 7.0, h / 4.4)
    period = 2.8
    n = int(t // period)
    p = (t % period) / period
    # the camera climbs one floor during the last part of each cycle
    lift = 0.0
    if p > 0.72:
        k = (p - 0.72) / 0.28
        lift = k * k * (3 - 2 * k)
    fh = 0.5
    ox, oy = w * 0.5, h * 0.68 + lift * fh * u
    draw.glow(surf, (w * 0.5, h * 0.5), int(u * 4.5), (150, 110, 230), 0.45)

    def span(f):
        # deterministic footprint of floor f (always about 2 wide, wobbling a little)
        return (-1.0 + 0.2 * math.sin(f * 1.7), 1.0 + 0.2 * math.sin(f * 1.1 + 1.0))

    top = n + 8
    for f in range(max(0, top - 8), top + 1):
        lo, hi = span(f)
        _iso_box(surf, ox, oy, u, lo, hi, f * fh - top * fh, (f + 1) * fh - top * fh, -1, 1, floor_color(2 * f + 14))
    # the sliding slab, then a sliver of overhang falls away after the drop
    lo, hi = span(top + 1)
    over = 0.42
    yb = (top + 1) * fh - top * fh
    if p < 0.6:
        k = (0.6 - p) / 0.6
        off = over + 2.6 * math.sin(k * 2.4 * math.pi) * k
        hover = 0.55 + 0.0
        _iso_box(surf, ox, oy, u, lo + off, hi + off, yb + hover, yb + hover + fh, -1, 1, floor_color(2 * top + 16))
    else:
        q = min(1.0, (p - 0.6) / 0.1)
        hover = 0.55 * (1 - q * q)
        squash = 1.0 - 0.18 * max(0.0, math.sin(min(1.0, (p - 0.7) / 0.12) * math.pi)) if p > 0.7 else 1.0
        c = floor_color(2 * top + 16)
        _iso_box(surf, ox, oy, u, lo, hi, yb + hover, yb + hover + fh * squash, -1, 1, c)
        if p > 0.68:
            fall = (p - 0.68) / 0.32
            col = theme.mix(c, (60, 60, 110), min(1.0, fall * 1.3))
            _iso_box(surf, ox, oy, u, hi, hi + over, yb - fall * fall * 3.2, yb - fall * fall * 3.2 + fh, -1, 1, col)


INFO = GameInfo(
    id="skyline_stack",
    title="Skyline Stack",
    tagline="Stack the slabs. Slice what overhangs.",
    description="A slab glides back and forth above your tower. Tap to drop it: anything hanging over the floor below "
                "is sliced off and tumbles away, so the tower narrows with every sloppy drop. Land dead centre to "
                "chain perfects, win slab size back and climb through a sky that darkens into space.",
    category="3d",
    post_fx={'bloom': 0.4, 'threshold': 0.78, 'white': 0.1},
    daily=True,
    entry="game:SkylineStack",
    controls=[("Space / Enter / Click / Tap / Pad A", "Drop the slab"), ("Esc / P", "Pause")],
    color=theme.CYAN,
    thumbnail=thumbnail,
    modes=["Classic", "Zen"],
    score_label="Floors",
    music="skyline_stack",
    order=10,
    year_style="One-tap stacking game",
    achievements=[
        Achievement("first_perfect", "Dead centre", "Land a perfect drop."),
        Achievement("stack_15", "Rising block", "Stack 15 floors in Classic."),
        Achievement("stack_35", "Cloud piercer", "Stack 35 floors in Classic."),
        Achievement("perfect_five", "Plumb line", "Land 5 perfect drops in a row in Classic."),
        Achievement("zen_summit", "Zen summit", "Reach floor 50 in Zen."),
    ],
)
