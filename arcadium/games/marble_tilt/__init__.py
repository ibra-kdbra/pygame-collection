"""Marble Garden: tilt a floating garden maze and roll the marble to the exit before time runs out."""

import math

import pygame

from ...gfx import covers, draw, theme
from ..base import Achievement, GameInfo

COVER = covers.path("marble_tilt")
_SKY = ((28, 66, 120), (150, 212, 222))
_FLOOR = ((126, 204, 98), (112, 190, 88))
_HEDGE_TOP = (72, 160, 88)
_HEDGE_SIDE = (38, 108, 64)
_FRAME = (176, 122, 78)
_SOIL = (118, 80, 56)
_BODY = (226, 56, 84)

_W, _H = 7, 5
_WALLS = {(3, 0), (3, 1), (1, 1), (1, 2), (5, 0), (5, 1), (4, 4), (2, 4)}
_HOLES = {(0, 3), (3, 3)}
_GEM = (2, 1)
_ROUTE = [(0.5, 0.5), (2.5, 0.5), (2.5, 2.5), (4.5, 2.5), (6.5, 2.5), (6.5, 1.5)]
_LEN = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(_ROUTE, _ROUTE[1:], strict=False)]
_TOTAL = sum(_LEN)
_RUN = 5.0           # seconds spent rolling
_CYCLE = _RUN + 1.2  # then sink into the exit and start again


def _format_result(value, mode):
    if mode == "Time Attack":
        ms = max(0, int(value))
        return f"{ms // 60000}:{ms % 60000 / 1000:04.1f}"
    return f"{int(value)}/36"


def _shade(c, k):
    return (min(255, int(c[0] * k)), min(255, int(c[1] * k)), min(255, int(c[2] * k)))


def _along(s):
    """Board position after travelling ``s`` cells along the route."""
    s = max(0.0, min(_TOTAL, s))
    for (a, b), n in zip(zip(_ROUTE, _ROUTE[1:], strict=False), _LEN, strict=False):
        if s <= n:
            k = s / n if n else 0.0
            return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
        s -= n
    return _ROUTE[-1]


def thumbnail(surf, t):
    """The cover: the marble almost home, rendered by the engine (``tools/marble_garden_shots.py --cover``)."""
    art = covers.scaled(COVER, surf.get_size())
    if art is None:
        return _drawn(surf, t)
    covers.drift(surf, art, t)


def _drawn(surf, t):
    """Without the cover's file: a hand-projected garden board that tilts while a marble rolls to the exit."""
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), _SKY[0], _SKY[1]), (0, 0))
    u = min(w * 0.86 / _W, h * 0.74 / (_H * 0.66 + 1.1))
    cx, cy = w * 0.5, h * 0.5 - 0.1 * u
    ph = t % _CYCLE
    run = min(1.0, ph / _RUN)
    ease = run * run * (3 - 2 * run) * 0.35 + run * 0.65
    s = ease * _TOTAL
    mx, mz = _along(s)
    ax, az = _along(s + 0.35)
    bx, bz = _along(max(0.0, s - 0.35))
    dx, dz = ax - bx, az - bz
    n = math.hypot(dx, dz) or 1.0
    moving = 0.0 < run < 1.0
    tx = dx / n * (0.14 if moving else 0.0)
    tz = dz / n * (0.12 if moving else 0.0)

    def P(x, y, z):
        """Board point (x right, y up, z towards the viewer) to the screen, with a little perspective and tilt."""
        f = 0.9 + 0.2 * (z / _H)
        sx = cx + (x - _W / 2) * u * f
        sy = cy + (z - _H / 2) * u * 0.66 - y * u + (x - _W / 2) * u * tx + (z - _H / 2) * u * tz * 0.6
        return (sx, sy)

    def quad(col, x0, z0, x1, z1, y=0.0):
        pygame.draw.polygon(surf, col, [P(x0, y, z0), P(x1, y, z0), P(x1, y, z1), P(x0, y, z1)])

    # floating rock and frame
    pad = 0.25
    pygame.draw.polygon(surf, _shade(_SOIL, 0.8), [P(-pad, -0.3, _H + pad), P(_W + pad, -0.3, _H + pad),
                                                     P(_W * 0.78, -1.5, _H * 0.8), P(_W * 0.22, -1.5, _H * 0.8)])
    pygame.draw.polygon(surf, _shade(_FRAME, 0.75), [P(-pad, 0, _H + pad), P(_W + pad, 0, _H + pad),
                                                       P(_W + pad, -0.3, _H + pad), P(-pad, -0.3, _H + pad)])
    quad(_FRAME, -pad, -pad, _W + pad, _H + pad)
    for z in range(_H):
        quad(_FLOOR[z % 2], 0, z, _W, z + 1)
    for hx, hz in _HOLES:
        quad((14, 10, 26), hx + 0.08, hz + 0.08, hx + 0.92, hz + 0.92)
    # exit ring
    ex, ez = _ROUTE[-1]
    for rad, col in ((0.46, (255, 214, 100)), (0.32, (26, 16, 44))):
        pygame.draw.polygon(surf, col, [P(ex + math.cos(a * math.tau / 10) * rad, 0, ez + math.sin(a * math.tau / 10) * rad)
                                        for a in range(10)])
    gem = _GEM if s < _TOTAL * 0.3 else None
    # shadow under the marble
    r = 0.3
    if ph < _RUN + 0.5:
        sh = [P(mx + math.cos(a * math.tau / 8) * r * 1.2, 0, mz + math.sin(a * math.tau / 8) * r * 0.9)
              for a in range(8)]
        xs = [p[0] for p in sh]
        ys = [p[1] for p in sh]
        tmp_rect = pygame.Rect(int(min(xs)) - 1, int(min(ys)) - 1, int(max(xs) - min(xs)) + 3, int(max(ys) - min(ys)) + 3)
        tmp = pygame.Surface(tmp_rect.size, pygame.SRCALPHA)
        pygame.draw.polygon(tmp, (8, 16, 30, 80), [(x - tmp_rect.x, y - tmp_rect.y) for x, y in sh])
        surf.blit(tmp, tmp_rect.topleft)
    # hedges and the marble, far to near
    items = [("wall", c) for c in _WALLS]
    items.append(("marble", (mx, mz)))
    if gem:
        items.append(("gem", gem))
    items.sort(key=lambda it: it[1][1] + (0.5 if it[0] != "marble" else 0.0))
    for kind, c in items:
        if kind == "wall":
            x, z = c
            hgt = 0.5
            pygame.draw.polygon(surf, _HEDGE_SIDE, [P(x, 0, z + 1), P(x + 1, 0, z + 1), P(x + 1, hgt, z + 1),
                                                      P(x, hgt, z + 1)])
            pygame.draw.polygon(surf, _shade(_HEDGE_SIDE, 0.8), [P(x + 1, 0, z), P(x + 1, 0, z + 1),
                                                                   P(x + 1, hgt, z + 1), P(x + 1, hgt, z)])
            pygame.draw.polygon(surf, _HEDGE_TOP, [P(x, hgt, z), P(x + 1, hgt, z), P(x + 1, hgt, z + 1),
                                                     P(x, hgt, z + 1)])
        elif kind == "gem":
            gx, gz = P(c[0] + 0.5, 0.4 + 0.05 * math.sin(t * 4), c[1] + 0.5)
            g = max(2.0, u * 0.2)
            pygame.draw.polygon(surf, (90, 226, 246), [(gx, gz - g), (gx + g * 0.75, gz), (gx, gz + g),
                                                       (gx - g * 0.75, gz)])
        else:
            sink = max(0.0, (ph - _RUN) / 0.5) if ph > _RUN else 0.0
            if sink >= 1.0:
                continue
            k = 1.0 - sink
            px, py = P(c[0], 0.3 * k, c[1])
            rad = max(2.0, u * 0.3 * k)
            pygame.draw.aacircle(surf, _shade(_BODY, 0.55), (px, py), rad)
            pygame.draw.aacircle(surf, _BODY, (px - rad * 0.06, py - rad * 0.08), rad * 0.92)
            pygame.draw.aacircle(surf, (255, 120, 132), (px - rad * 0.2, py - rad * 0.25), rad * 0.55)
            if rad > 4:
                pygame.draw.aacircle(surf, (255, 255, 255), (px - rad * 0.38, py - rad * 0.42), rad * 0.15)
    if ph > _RUN:
        a = max(0.0, 1.0 - (ph - _RUN) / 1.2)
        draw.glow(surf, P(ex, 0, ez), max(3, int(u * 1.1)), (255, 214, 100), 0.6 * a)


INFO = GameInfo(
    id="marble_tilt",
    title="Marble Garden",
    tagline="Tilt the garden, roll the marble home.",
    description="Tilt a floating garden maze to roll a glossy marble to the golden exit before the clock runs out. "
                "Gems add time, flags are checkpoints, holes cost four seconds, and bumpers, streams and speed pads "
                "keep the ride lively. Twelve handmade courses with star ratings and best times, plus a Time Attack "
                "mode that chains all twelve for a total time.",
    category="3d",
    post_fx={'bloom': 0.3, 'threshold': 0.9, 'white': 0.05, 'vignette': 0.18},
    entry="game:MarbleGarden",
    controls=[("Arrows / WASD", "Tilt the board"), ("Drag mouse or finger", "Tilt toward the drag"),
              ("Left stick", "Tilt (gamepad)"), ("R / View", "Restart course"), ("L / Y", "Course select"),
              ("Esc / P", "Pause")],
    color=theme.GREEN,
    thumbnail=thumbnail,
    modes=["Courses", "Time Attack"],
    score_label="Result",
    higher_is_better=True,
    # Courses scores total stars; Time Attack records the total time in milliseconds, lowest first.
    reverse_score_modes=("Time Attack",),
    format_mode_score=_format_result,
    music="marble_tilt",
    order=31,
    year_style="3D tilt maze",
    achievements=[
        Achievement("first_exit", "Home stretch", "Roll the marble to the golden exit."),
        Achievement("gem_hunter", "Gem hunter", "Collect every gem on a course."),
        Achievement("steady_hands", "Steady hands", "Earn 3 stars on a course without falling."),
        Achievement("all_courses", "Garden master", "Clear all 12 courses in Courses."),
        Achievement("time_attack", "Marathon roller", "Finish all 12 courses in Time Attack."),
    ],
)
