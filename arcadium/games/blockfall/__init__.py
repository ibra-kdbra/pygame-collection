"""Blockfall: a modern falling-block puzzle with gem-like pieces."""

import math

import pygame

from ...gfx import covers, draw, theme
from ..base import Achievement, GameInfo
from .sprites import PALETTE

COVER = covers.path("blockfall")
_ORDER = "TZLJISO"
_PERIOD = 5.0
# Stack rows from the bottom of the demo field (rows 0 and 1 leave a 2-wide gap for the falling square piece).
_STACK = [
    "XXXX..XXXX",
    "XXXX..XXXX",
    "XXX....XXX",
    "XXX....XX.",
    "XX.....XXX",
    ".XX....XX.",
    ".X.....XX.",
    ".X......X.",
    "........X.",
]
_KINDS = "LJSZTIO"


def _cell(surf, x, y, s, color):
    """One tiny gem: rounded body with a highlight. Cheap at any size."""
    x0, y0 = round(x), round(y)
    w, h = round(x + s) - x0, round(y + s) - y0
    if w < 1 or h < 1:
        return
    gap = 1 if s >= 6 else 0
    r = pygame.Rect(x0, y0, w - gap, h - gap)
    pygame.draw.rect(surf, theme.shade(color, 0.6), r, border_radius=int(s * 0.28))
    if s >= 3:
        inner = r.inflate(-max(1, int(s * 0.22)), -max(1, int(s * 0.22)))
        inner.y -= max(0, int(s * 0.04))
        pygame.draw.rect(surf, color, inner, border_radius=int(s * 0.2))
        if s >= 4.5:
            pygame.draw.rect(surf, theme.shade(color, 1.6), (inner.x + 1, inner.y + 1, max(1, int(inner.w * 0.5)), 1))
    else:
        surf.fill(color, r)


def _mini_piece(surf, kind, cx, cy, s):
    shape = {"T": [(1, 0), (0, 1), (1, 1), (2, 1)], "I": [(0, 0), (1, 0), (2, 0), (3, 0)], "O": [(0, 0), (1, 0), (0, 1), (1, 1)],
             "L": [(2, 0), (0, 1), (1, 1), (2, 1)], "J": [(0, 0), (0, 1), (1, 1), (2, 1)],
             "S": [(1, 0), (2, 0), (0, 1), (1, 1)], "Z": [(0, 0), (1, 0), (1, 1), (2, 1)]}[kind]
    w = max(c[0] for c in shape) + 1
    h = max(c[1] for c in shape) + 1
    for x, y in shape:
        _cell(surf, cx + (x - w / 2) * s, cy + (y - h / 2) * s, s, PALETTE[kind])


def _stack_color(r, c):
    return PALETTE[_KINDS[(r * 3 + c * 5) % 7]]


def thumbnail(surf, t):
    """The cover: dusk at the Station, and four rows that catch light, rendered by the engine (``tools/blockfall_shots.py --cover``)."""
    art = covers.scaled(COVER, surf.get_size())
    if art is None:
        return _drawn(surf, t)
    covers.drift(surf, art, t)


def _drawn(surf, t):
    """Without the cover's file, a preview drawn by hand: a square piece falls into its gap, and two rows go."""
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (22, 16, 52), theme.BG), (0, 0))
    draw.glow(surf, (w * 0.5, h * 0.5), int(max(w, h) * 0.55), theme.VIOLET, 0.22)
    # a few twinkling stars outside the board
    for i in range(10):
        sx = (i * 37 + 11) % 100 / 100 * w
        sy = (i * 53 + 7) % 100 / 100 * h
        k = 90 + int(100 * (0.5 + 0.5 * math.sin(t * 1.5 + i * 1.7)))
        surf.set_at((int(sx), int(sy)), (k, k, min(255, k + 40)))

    cell = h * 0.88 / 20
    bw, bh = cell * 10, cell * 20
    bx, by = (w - bw) / 2, (h - bh) / 2
    board = pygame.Rect(round(bx), round(by), round(bw), round(bh))
    pygame.draw.rect(surf, (10, 12, 28), board.inflate(4, 4), border_radius=max(2, int(cell)))
    pygame.draw.rect(surf, (18, 20, 46), board)
    pygame.draw.rect(surf, theme.mix(theme.BORDER, theme.VIOLET, 0.5), board.inflate(4, 4), 1, border_radius=max(2, int(cell)))

    p = t % _PERIOD
    clip = surf.get_clip()
    surf.set_clip(board)

    def row_y(rank_from_bottom):
        return by + bh - (rank_from_bottom + 1) * cell

    flash = 0.0
    cleared = p >= 2.4
    shift_rows = 0.0
    if p < 2.4:
        pass
    elif p < 2.9:
        shift_rows = 2.0 * (1 - (1 - min(1.0, (p - 2.4) / 0.5)) ** 2)   # rows above fall by 2
    else:
        shift_rows = 2.0
    rise = 0.0
    if p >= 4.4:
        rise = 2.0 * (1 - (1 - (p - 4.4) / 0.6) ** 3)
    if 2.0 <= p < 2.4:
        flash = math.sin((p - 2.0) / 0.4 * math.pi)

    for r, row in enumerate(_STACK):
        for c, ch in enumerate(row):
            if ch != "X":
                continue
            if p >= 4.4:
                # rise: new bottom rows slide in while the rest moves back up
                y = row_y(r - 2.0 + rise) if r >= 2 else row_y(r) + (2.0 - rise) * cell
            elif cleared:
                if r < 2:
                    continue
                y = row_y(r - shift_rows)
            else:
                y = row_y(r)
            _cell(surf, bx + c * cell, y, cell, _stack_color(r, c))
    if flash > 0:
        v = int(170 * flash)
        for r in (0, 1):
            surf.fill((v, v, v), (board.x, round(row_y(r)), board.w, round(cell)), special_flags=pygame.BLEND_ADD)

    # falling square piece: slides left twice on its way down, then lands in the gap
    if p < 2.0:
        k = min(1.0, p / 1.7)
        top = -2.0 + 20.0 * k * k * 0.5 + 10.0 * k      # eased fall from above the field to rows 18..19
        top = min(top, 18.0)
        col = 6 - (1 if k > 0.12 else 0) - (1 if k > 0.24 else 0)
        # ghost outline of the landing spot
        gx, gy = bx + 4 * cell, by + 18 * cell
        pygame.draw.rect(surf, (*PALETTE["O"],), (round(gx), round(gy), round(cell * 2), round(cell * 2)), 1,
                         border_radius=max(1, int(cell * 0.3)))
        for dx in (0, 1):
            for dy in (0, 1):
                _cell(surf, bx + (col + dx) * cell, by + (top + dy) * cell, cell, PALETTE["O"])
    surf.set_clip(clip)

    # side panels only when there is room: hold on the left, next queue on the right
    if w >= 120:
        s = max(3.0, cell * 0.8)
        _mini_piece(surf, "T", bx / 2, by + 5 * cell, s)
        for i in range(3):
            kind = _ORDER[(int(t / _PERIOD) + i + 1) % 7]
            _mini_piece(surf, kind, bx + bw + (w - bx - bw) / 2, by + (3 + i * 4.2) * cell, s)


INFO = GameInfo(
    id="blockfall",
    title="Blockfall",
    tagline="Stack glossy gems and clear the lines.",
    description="Guide falling gem pieces into tight rows. Hold a piece for later, plan ahead with the five-piece "
                "queue, and spin your pieces into gaps. Chain clears for combos, land back-to-back quads and "
                "T-spins for big bonuses, and keep up as gravity climbs. Marathon runs to 150 lines; Ultra is a "
                "two-minute score attack.",
    category="puzzle",
    post_fx={'bloom': 0.7, 'spread': 1.15},
    daily='Ultra',
    entry="game:Blockfall",
    controls=[("Left / Right", "Move (hold to slide)"), ("Up, Z / Pad B, Y", "Turn right, left"), ("Down", "Faster"),
              ("Space / Pad A", "Drop"), ("C, Shift / Pad X", "Hold a piece for later"),
              ("Drag / Tap", "Move, faster / Turn"), ("Flick down / up", "Drop / Hold")],
    color=theme.VIOLET,
    thumbnail=thumbnail,
    modes=["Marathon", "Ultra"],
    music="blockfall",
    order=10,
    replaces="Tetris",
    year_style="Falling-block puzzle",
    achievements=[
        Achievement("first_line", "Row cleared", "Clear your first line."),
        Achievement("quad", "Four at once", "Clear 4 lines at once."),
        Achievement("t_spin", "Tight twist", "Clear lines with a full T-spin."),
        Achievement("marathon_done", "Marathon master", "Clear 150 lines in Marathon."),
        Achievement("all_clear", "Spotless", "Empty the whole board after a clear.", secret=True),
    ],
)
