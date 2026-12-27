"""Bubble Pop: aim, bank a shot off the walls and clear the hex-packed ceiling cluster."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

_COLORS = [(82, 214, 255), (255, 96, 176), (255, 208, 70), (84, 226, 128)]
_CYCLE = 6.0


def _ball(surf, cx, cy, r, col, alpha=255):
    """Cheap glossy disc: dark rim, body, highlight. Cached per size and colour."""
    ri = max(2, int(r))

    def make():
        s = pygame.Surface((ri * 2 + 2, ri * 2 + 2), pygame.SRCALPHA)
        c = ri + 1
        pygame.draw.circle(s, theme.shade(col, 0.55), (c, c), ri)
        pygame.draw.circle(s, col, (c, c), max(1, ri - max(1, ri // 8)))
        pygame.draw.circle(s, theme.mix(col, theme.WHITE, 0.5), (c - ri * 0.28, c - ri * 0.3), max(1, ri * 0.3))
        return s

    img = draw.cached(("bp_thumb_ball", ri, col), make)
    if alpha < 255:
        img = img.copy()
        img.set_alpha(alpha)
    surf.blit(img, (cx - img.get_width() / 2, cy - img.get_height() / 2))


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (34, 22, 56), theme.BG), (0, 0))
    r = max(3.0, min(w / 11.5, h / 8.0) / 1.0)
    cols = 7
    dy = r * 1.73
    x0 = w / 2 - cols * r
    pygame.draw.rect(surf, (60, 66, 104), (x0 - r * 0.4, 0, cols * 2 * r + r * 0.8, max(2, r * 0.45)))
    k = (t % _CYCLE) / _CYCLE
    # the shot flies in 0..0.35, the group pops 0.35..0.5, hanging bubbles fall 0.5..0.85
    shot_k = min(1.0, k / 0.35)
    layout = [
        [0, 1, 0, 1, 2, 2, 3],
        [1, 1, 0, 2, 3, 3],
        [3, 0, 0, 1, 2, 2, 3],
        [3, 2, 2, 1, 0, 3],
    ]
    # the cluster the shot will hit sits at row 2, columns 3 and 4 (the "1" cells) plus the shot itself
    hit = {(2, 3), (3, 3), (3, 4)}
    for rr, row in enumerate(layout):
        for c, ci in enumerate(row):
            x = x0 + r + c * 2 * r + (r if rr % 2 else 0)
            y = r * 0.45 + r + rr * dy
            col = _COLORS[ci]
            if (rr, c) in hit:
                col = _COLORS[1]
            if k >= 0.35 and (rr, c) in hit:
                pk = (k - 0.35) / 0.12
                if pk < 1:
                    _ball(surf, x, y, r * (1 + 0.5 * pk), col, int(255 * (1 - pk)))
                continue
            if k > 0.5 and rr >= 3 and (rr, c) not in hit and c >= 4:
                fk = (k - 0.5) / 0.35
                _ball(surf, x + fk * r, y + fk * fk * h * 0.9, r, col)
                continue
            _ball(surf, x, y, r, col)
    # the shot, banking once off the right wall
    sx0, sy0 = w / 2, h - r * 1.3
    tx, ty = x0 + r + 3 * 2 * r + r * 2 * 0 + r, r * 0.45 + r + 3 * dy + dy * 0 + r * 0.2
    if k < 0.35:
        wall_x = x0 + cols * 2 * r - r * 0.2
        if shot_k < 0.5:
            u = shot_k / 0.5
            sx, sy = sx0 + (wall_x - sx0) * u, sy0 + (ty + dy * 1.0 - sy0) * u * 0.55
        else:
            u = (shot_k - 0.5) / 0.5
            bx, by = wall_x, sy0 + (ty + dy * 1.0 - sy0) * 0.55
            sx, sy = bx + (tx - bx) * u, by + (ty - by) * u
        _ball(surf, sx, sy, r, _COLORS[1])
    elif k < 0.47:
        pass
    # launcher
    a = -math.pi / 2 + math.sin(t * 1.3) * 0.35
    pygame.draw.circle(surf, (60, 68, 110), (sx0, sy0 + r * 0.9), r * 1.5)
    pygame.draw.line(surf, theme.PINK, (sx0, sy0 + r * 0.9), (sx0 + math.cos(a) * r * 2.3, sy0 + r * 0.9 + math.sin(a) * r * 2.3),
                     max(2, int(r * 0.7)))
    if k >= 0.47 or k < 0.0:
        _ball(surf, sx0, sy0, r, _COLORS[(int(t / _CYCLE) + 2) % 4])


INFO = GameInfo(
    id="bubble_pop",
    title="Bubble Pop",
    tagline="Bank shots and pop the hanging clusters.",
    description="Aim the launcher and shoot glossy bubbles at the cluster hanging from the ceiling. Three or more of "
                "the same colour and symbol pop, and anything left dangling falls for bonus points. Bounce shots off "
                "the walls, swap with the next bubble, and watch for bombs, rainbow wilds and stubborn stones. Clear 15 "
                "handcrafted boards in Puzzle or hold out as long as you can in Arcade.",
    category="puzzle",
    daily='Arcade',
    entry="game:BubblePop",
    controls=[("Mouse / Touch", "Aim, release to fire"), ("Left / Right", "Rotate the aim"), ("Space / Enter", "Fire"),
              ("Shift / X / Right-click", "Swap with next bubble"), ("G", "Guide: full or short"),
              ("Q / E", "Pick a board (before shooting)"), ("Esc / P", "Pause")],
    color=theme.PINK,
    thumbnail=thumbnail,
    modes=["Puzzle", "Arcade"],
    music="bubble_pop",
    order=40,
    replaces=None,
    year_style="Bubble shooter",
    achievements=[
        Achievement("first_pop", "First pop", "Pop a group of three or more bubbles."),
        Achievement("cut_loose", "Cut loose", "Make a cluster fall by popping what holds it up."),
        Achievement("bank_shot", "Bank shot", "Pop a group with a shot that bounced off a wall."),
        Achievement("under_par", "Sharp shooter", "Clear a Puzzle board in fewer shots than par."),
        Achievement("arcade_lv5", "Staying power", "Reach level 5 in Arcade."),
    ],
)
