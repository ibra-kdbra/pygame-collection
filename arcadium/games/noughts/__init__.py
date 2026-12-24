"""Noughts & Crosses: best-of-five rounds against a CPU, a friend, or on the 9x9 ultimate board."""

import math

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

X_COL = theme.CYAN
O_COL = theme.PINK
# scripted demo game: (cell, mark); X wins on the anti-diagonal
_SCRIPT = ((4, 1), (0, 2), (2, 1), (1, 2), (6, 1))
_STEP = 0.7
_PERIOD = 7.2


def _clamp(v):
    return 0.0 if v < 0 else 1.0 if v > 1 else v


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (22, 20, 46), theme.BG), (0, 0))
    unit = min(w, h)
    side = unit * 0.84
    ox, oy = (w - side) / 2, (h - side) / 2
    cell = side / 3
    lw = max(1, int(unit / 40))
    draw.glow(surf, (w / 2, h / 2), int(unit * 0.8), theme.VIOLET, 0.16)
    # grid
    for i in (1, 2):
        draw.line(surf, (88, 98, 150), (ox + cell * i, oy + cell * 0.12), (ox + cell * i, oy + side - cell * 0.12), lw + 1)
        draw.line(surf, (88, 98, 150), (ox + cell * 0.12, oy + cell * i), (ox + side - cell * 0.12, oy + cell * i), lw + 1)
    lt = t % _PERIOD
    fade = 1.0 - _clamp((lt - (_PERIOD - 0.6)) / 0.5)
    r = cell * 0.27
    for n, (c, who) in enumerate(_SCRIPT):
        p = _clamp((lt - 0.4 - n * _STEP) / 0.4)
        if p <= 0:
            continue
        cx = ox + (c % 3 + 0.5) * cell
        cy = oy + (c // 3 + 0.5) * cell
        col = tuple(int(ch * fade + 22 * (1 - fade)) for ch in (X_COL if who == 1 else O_COL))
        width = max(1, int(r * 0.4))
        if who == 1:
            k = r * 0.9
            a = _clamp(p * 2)
            b = _clamp(p * 2 - 1)
            draw.line(surf, col, (cx - k, cy - k), (cx - k + 2 * k * a, cy - k + 2 * k * a), width)
            if b > 0:
                draw.line(surf, col, (cx + k, cy - k), (cx + k - 2 * k * b, cy - k + 2 * k * b), width)
        else:
            draw.arc(surf, col, (cx, cy), r, -math.pi / 2, -math.pi / 2 + math.tau * p, width)
    # win line across the anti-diagonal
    wl = _clamp((lt - 0.4 - len(_SCRIPT) * _STEP + 0.2) / 0.5)
    if wl > 0:
        ax, ay = ox + 2.5 * cell, oy + 0.5 * cell
        bx, by = ox + 0.5 * cell, oy + 2.5 * cell
        ex, ey = ax + (bx - ax) * wl, ay + (by - ay) * wl
        draw.glow(surf, (ex, ey), int(cell * 0.9), X_COL, 0.6 * fade)
        draw.line(surf, theme.mix(X_COL, theme.WHITE, 0.5), (ax, ay), (ex, ey), max(2, lw + 1))


INFO = GameInfo(
    id="noughts",
    title="Noughts & Crosses",
    short_title="Noughts",
    tagline="Best of five on a classic grid, or go ultimate.",
    description="Line up three marks before your rival does. Play the CPU, a friend on the same screen, or the "
                "ultimate 9x9 board where every square you choose decides which board your opponent must play "
                "next. Rounds alternate who goes first, and the first to win three takes the match.",
    category="classic",
    entry="game:Noughts",
    controls=[("Arrows / WASD", "Move the cursor"), ("Space / Enter", "Place a mark"), ("Click / Tap", "Place a mark"),
              ("Esc / P", "Pause")],
    color=theme.CYAN,
    thumbnail=thumbnail,
    modes=["Vs CPU", "2 Players", "Ultimate"],
    score_label="Rounds won",
    music="noughts",
    order=10,
    replaces="Tic Tac Toe",
    year_style="Classic strategy duel",
    achievements=[
        Achievement("round_win", "Round one", "Win a round against the CPU."),
        Achievement("match_win", "Series winner", "Win a match against the CPU."),
        Achievement("clean_sweep", "Flawless series", "Win a match against the CPU without losing a round."),
        Achievement("small_board", "Corner claimed", "Win a small board in Ultimate."),
        Achievement("ultimate_win", "Ultimate champion", "Win an Ultimate match against the CPU."),
    ],
)
