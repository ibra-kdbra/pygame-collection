"""Minefield: clear the grid without touching a mine, against the clock."""

import math

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

NUM = {1: (104, 164, 255), 2: (72, 226, 150), 3: (255, 96, 104)}
_PERIOD = 9.0
_N = 6
# a fixed little board: mines (m), numbers worked out from them
_MINES = {(1, 1), (4, 2), (2, 4), (5, 5)}
_ORDER = None


def _board():
    global _ORDER
    if _ORDER is None:
        cells = []
        start = (3, 3)
        for r in range(_N):
            for c in range(_N):
                cells.append((math.hypot(r - start[0], c - start[1]), r, c))
        cells.sort()
        _ORDER = cells
    return _ORDER


def _count(r, c):
    return sum(1 for dr in (-1, 0, 1) for dc in (-1, 0, 1) if (dr or dc) and (r + dr, c + dc) in _MINES)


def _clamp(v):
    return 0.0 if v < 0 else 1.0 if v > 1 else v


def thumbnail(surf, t):
    from ...gfx.text import draw_vtext

    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (30, 20, 38), theme.BG), (0, 0))
    side = min(w, h) * 0.8
    cell = side / _N
    ox, oy = (w - side) / 2, (h - side) / 2
    draw.glow(surf, (w / 2, h / 2), int(min(w, h) * 0.8), theme.ORANGE, 0.12)
    lt = t % _PERIOD
    fade = 1.0 - _clamp((lt - (_PERIOD - 0.6)) / 0.5)
    order = _board()
    gap = max(1, int(cell * 0.08))
    tiny = cell < 8        # at list-icon size the tiles need more contrast to read at all
    for k, (_d, r, c) in enumerate(order):
        x, y = ox + c * cell, oy + r * cell
        rect = (x + gap, y + gap, cell - 2 * gap, cell - 2 * gap)
        show = lt > 0.8 + k * 0.045 and (r, c) not in _MINES
        if show:
            col = theme.mix(theme.BG, theme.SURFACE, 0.6 * fade + 0.4)
            if tiny:
                col = theme.mix(col, theme.CYAN, 0.35)
            draw.round_rect(surf, rect, col, max(2, int(cell * 0.18)))
            n = _count(r, c)
            if n and cell > 14:
                draw_vtext(surf, str(n), (x + cell / 2, y + cell / 2), cell * 0.36, NUM.get(n, theme.TEXT),
                           anchor="center", weight=1.2)
        else:
            top = theme.mix(theme.SURFACE_3, theme.BORDER, 0.5)
            if tiny:
                top = theme.mix(top, theme.TEXT, 0.3)
            draw.round_rect(surf, rect, top, max(2, int(cell * 0.18)))
    # a flag lands on one mine, then the board settles
    fr, fc = 4, 2
    if lt > 3.4:
        x, y = ox + fc * cell + cell / 2, oy + fr * cell + cell / 2
        pop = min(1.0, (lt - 3.4) / 0.25)
        s = cell * 0.36 * pop
        draw.line(surf, (232, 236, 255), (x - s * 0.4, y + s), (x - s * 0.4, y - s), max(1, int(cell * 0.09)))
        draw.polygon(surf, (255, 96, 104), [(x - s * 0.4, y - s), (x + s * 0.9, y - s * 0.4), (x - s * 0.4, y + s * 0.2)])


INFO = GameInfo(
    id="minefield",
    title="Minefield",
    tagline="Sweep the grid. One wrong step and it blows.",
    description="Numbers tell you how many mines touch a square. Use them to work out where the mines hide, flag "
                "them, and open everything else. Your first dig is always safe and opens an area. Click a number "
                "whose flags match to open all its neighbours at once. Race the clock on three board sizes.",
    category="puzzle",
    daily='Intermediate',
    entry="game:Minefield",
    controls=[("Click / Space", "Reveal a square or chord"), ("Right-click / F / long-press on touch", "Flag a mine"),
              ("Arrows / WASD", "Move the cursor"), ("E / Tab", "Switch dig and flag mode"), ("Esc / P", "Pause")],
    color=theme.ORANGE,
    thumbnail=thumbnail,
    modes=["Beginner", "Intermediate", "Expert"],
    score_label="Time",
    higher_is_better=False,
    format_score=lambda v: f"{v:.1f}s",
    music="minefield",
    order=30,
    replaces="MineSweeper",
    year_style="Logic and nerve",
    achievements=[
        Achievement("cleared", "First sweep", "Win a board of any size."),
        Achievement("chord", "Shortcut", "Open a number's neighbours with a matching chord."),
        Achievement("fast_intermediate", "Quick sweep", "Win an Intermediate board in under 90 seconds."),
        Achievement("expert", "Nerves of steel", "Win an Expert board."),
        Achievement("no_flags", "Bare hands", "Win an Intermediate or Expert board without flagging."),
    ],
)
