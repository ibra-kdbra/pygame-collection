"""Neon Arena drawing: enemy silhouettes, spawn telegraphs, player ship, touch sticks."""

from __future__ import annotations

import math

import pygame

from ...gfx import draw, theme

BG = (6, 8, 20)
COLORS = {
    "c": (90, 170, 255),     # chaser: diamond
    "w": (196, 124, 255),    # wanderer: pinwheel
    "s": (90, 238, 150),     # splitter: square
    "n": (255, 164, 72),     # snake: segmented
    "h": (255, 96, 176),     # black hole
}
BULLET = (255, 240, 170)
GEOM = (186, 255, 96)
PLAYER = (240, 250, 255)

_PINWHEEL = []
for _k in range(4):
    _a = _k * math.pi / 2
    for _r, _da in ((0.22, 0.0), (1.0, 0.12), (0.72, 0.85)):
        _PINWHEEL.append((math.cos(_a + _da) * _r, math.sin(_a + _da) * _r))
_DIAMOND = [(1.15, 0), (0, 0.78), (-1.15, 0), (0, -0.78)]
_SQUARE = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
PLAYER_SHAPE = [(14, 0), (-9, 9), (-4, 0), (-9, -9)]
_CLAW = [[(10, 4), (16, 7), (10, 10)], [(10, -4), (16, -7), (10, -10)]]


def halo(color, k=0.4):
    return theme.mix(BG, color, k)


def poly(surf, color, pts, width=2, closed=True, with_halo=True):
    if with_halo:
        pygame.draw.lines(surf, halo(color), closed, pts, width + 4)
    pygame.draw.lines(surf, color, closed, pts, width)


def xform(pts, x, y, ang, scale):
    ca, sa = math.cos(ang), math.sin(ang)
    return [(x + (px * ca - py * sa) * scale, y + (px * sa + py * ca) * scale) for px, py in pts]


def draw_enemy(surf, e, ox, oy, t):
    """Dispatch on enemy kind. ``e.born`` < 1 scales the shape in as it appears."""
    k = e.kind
    col = COLORS[k]
    if e.flash > 0:
        col = theme.mix(col, theme.WHITE, min(1.0, e.flash * 4))
    s = min(1.0, 0.35 + e.born * 2.0) if e.born < 0.33 else 1.0
    x, y = e.x + ox, e.y + oy
    if k == "c":
        poly(surf, col, xform(_DIAMOND, x, y, e.ang, e.r * 0.95 * s), 2)
        pygame.draw.lines(surf, col, True, xform(_DIAMOND, x, y, e.ang, e.r * 0.42 * s), 1)
    elif k == "w":
        poly(surf, col, xform(_PINWHEEL, x, y, e.ang, e.r * s), 2)
    elif k == "s":
        r = e.r * s * (1.0 + 0.06 * math.sin(t * 8 + e.a))
        poly(surf, col, xform(_SQUARE, x, y, e.ang, r * 0.8), 2 if e.r < 12 else 3)
        if e.r >= 12:
            pygame.draw.lines(surf, col, True, xform(_SQUARE, x, y, -e.ang * 1.5, r * 0.4), 1)
            # hp pips: a non-colour cue for how many hits remain
            for i in range(e.hp):
                pygame.draw.circle(surf, col, (x + (i - (e.hp - 1) / 2) * 6, y), 1.6)
    elif k == "n":
        _draw_snake(surf, e, col, ox, oy, s)
    elif k == "h":
        _draw_hole(surf, e, ox, oy, t)


def _draw_snake(surf, e, col, ox, oy, s):
    n = len(e.segs)
    prev = (e.x + ox, e.y + oy)
    for i, (sx, sy) in enumerate(e.segs):
        cur = (sx + ox, sy + oy)
        k = 1.0 - i / (n + 2)
        pygame.draw.line(surf, halo(col, 0.5), prev, cur, 5)
        pygame.draw.circle(surf, theme.mix(BG, col, 0.35 + 0.4 * k), cur, 4 + 3 * k)
        pygame.draw.circle(surf, col, cur, 4 + 3 * k, 1)
        prev = cur
    # the head is the only vulnerable part: a bigger, brighter hex with an eye
    hx, hy = e.x + ox, e.y + oy
    pts = [(hx + math.cos(e.ang + k * math.pi / 3) * e.r * s, hy + math.sin(e.ang + k * math.pi / 3) * e.r * s)
           for k in range(6)]
    pygame.draw.polygon(surf, halo(col, 0.55), pts)
    poly(surf, col, pts, 2)
    ex, ey = hx + math.cos(e.ang) * e.r * 0.4, hy + math.sin(e.ang) * e.r * 0.4
    pygame.draw.circle(surf, theme.WHITE, (ex, ey), 3)
    for i in range(e.hp):
        pygame.draw.circle(surf, col, (hx - math.cos(e.ang) * 3 + (i - (e.hp - 1) / 2) * 5, hy - math.sin(e.ang) * 3), 1.5)


def _draw_hole(surf, e, ox, oy, t):
    x, y = e.x + ox, e.y + oy
    fade = min(1.0, e.life / 3.0) if e.life < 3.0 else 1.0
    blink = e.life < 3.0 and int(t * 8) % 2 == 0
    col = COLORS["h"]
    for i, rad in enumerate((e.r * 2.6, e.r * 1.9, e.r * 1.35)):
        a = t * (1.5 + i) * (1 if i % 2 else -1)
        for q in range(3):
            draw.arc(surf, theme.mix(BG, col, (0.25 + 0.2 * i) * fade), (x, y), rad, a + q * 2.1, a + q * 2.1 + 1.1, 2, 7)
    pygame.draw.circle(surf, (2, 2, 8), (x, y), e.r)
    pygame.draw.circle(surf, theme.WHITE if blink or e.flash > 0 else col, (x, y), e.r, 3)
    # hp ring doubles as a readable "how hurt is it" cue
    frac = max(0.0, e.hp / e.b)
    draw.arc(surf, theme.WHITE, (x, y), e.r + 7, -math.pi / 2, -math.pi / 2 + math.tau * frac, 2, 18)


def draw_spawn(surf, sp, ox, oy, t):
    """Spawn telegraph: a shrinking ring, spinning ticks and a ghost of the incoming shape."""
    kind, x, y, left, total = sp[2], sp[0] + ox, sp[1] + oy, sp[3], sp[4]
    col = COLORS[kind]
    k = 1.0 - left / total
    rad = 14 + 40 * (1 - k) ** 2
    flick = 0.55 + 0.45 * math.sin(t * 22)
    c = theme.mix(BG, col, 0.35 + 0.65 * k)
    pygame.draw.circle(surf, halo(col, 0.3 * k + 0.1), (x, y), rad + 1, 6)
    pygame.draw.circle(surf, c, (x, y), rad, 2)
    a = t * 5
    for q in range(4):
        aa = a + q * math.pi / 2
        pygame.draw.line(surf, c, (x + math.cos(aa) * (rad + 3), y + math.sin(aa) * (rad + 3)),
                         (x + math.cos(aa) * (rad + 9), y + math.sin(aa) * (rad + 9)), 2)
    ghost = theme.mix(BG, col, 0.5 * flick * k + 0.1)
    if kind == "c":
        pygame.draw.lines(surf, ghost, True, xform(_DIAMOND, x, y, a, 12), 1)
    elif kind == "w":
        pygame.draw.lines(surf, ghost, True, xform(_PINWHEEL, x, y, a, 13), 1)
    elif kind == "s":
        pygame.draw.lines(surf, ghost, True, xform(_SQUARE, x, y, a, 13), 1)
    elif kind == "n":
        for q in range(4):
            pygame.draw.circle(surf, ghost, (x - q * 8 + 8, y), 4 - q * 0.6, 1)
    else:
        pygame.draw.circle(surf, ghost, (x, y), 9, 2)


def draw_player(surf, x, y, ang, ox, oy, blink, moving, t):
    px, py = x + ox, y + oy
    draw.glow(surf, (px, py), 34, theme.WHITE, 0.22)
    col = theme.CYAN if blink else PLAYER
    poly(surf, col, xform(PLAYER_SHAPE, px, py, ang, 1.5), 2)
    for claw in _CLAW:
        pygame.draw.lines(surf, col, False, xform(claw, px, py, ang, 1.5), 2)
    if moving:
        f = 7 + 4 * math.sin(t * 40)
        a = xform([(-5, 0), (-5 - f, 0)], px, py, ang, 1.5)
        pygame.draw.line(surf, (255, 190, 110), a[0], a[1], 2)


def draw_geom(surf, g, ox, oy, t):
    x, y, life = g[0] + ox, g[1] + oy, g[4]
    if life < 1.6 and int(t * 14) % 2 == 0:
        return
    s = 4.5 + 0.8 * math.sin(t * 8 + g[5])
    pts = [(x, y - s * 1.3), (x + s, y), (x, y + s * 1.3), (x - s, y)]
    pygame.draw.polygon(surf, GEOM, pts)
    pygame.draw.polygon(surf, (235, 255, 190), pts, 1)


def draw_bullet(surf, b, ox, oy):
    x, y = b[0] + ox, b[1] + oy
    sp = math.hypot(b[2], b[3]) or 1
    dx, dy = b[2] / sp * 8, b[3] / sp * 8
    pygame.draw.line(surf, halo(BULLET, 0.45), (x - dx, y - dy), (x + dx, y + dy), 5)
    pygame.draw.line(surf, BULLET, (x - dx, y - dy), (x + dx, y + dy), 2)


def draw_stick(surf, st, label, hint_pos, active_color):
    """Virtual stick: floating base + knob while held, a quiet hint ring when idle."""
    if st is None:
        draw.circle(surf, (*theme.SURFACE, 120), hint_pos, 62)
        draw.circle(surf, (*theme.BORDER, 150), hint_pos, 62, 2)
        from ...gfx.text import draw_vtext

        draw_vtext(surf, label, hint_pos, 12, theme.TEXT_FAINT, anchor="center")
        return
    ox, oy = st[1]
    cx, cy = st[2]
    dx, dy = cx - ox, cy - oy
    d = math.hypot(dx, dy)
    if d > 70:
        dx, dy = dx / d * 70, dy / d * 70
    draw.circle(surf, (*theme.SURFACE, 150), (ox, oy), 74)
    draw.circle(surf, (*active_color, 200), (ox, oy), 74, 2)
    draw.circle(surf, (*active_color, 230), (ox + dx, oy + dy), 26)
    draw.circle(surf, (255, 255, 255, 230), (ox + dx, oy + dy), 26, 2)


def make_background(size):
    from ...config import HEIGHT, WIDTH

    s = pygame.Surface(size or (WIDTH, HEIGHT))
    s.blit(draw.vgradient(s.get_size(), (14, 14, 38), BG), (0, 0))
    draw.glow(s, (260, 120), 520, (60, 40, 150), 0.22)
    draw.glow(s, (1040, 620), 560, (20, 70, 130), 0.2)
    return s
