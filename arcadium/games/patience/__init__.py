"""Patience: classic Klondike solitaire with draw-1 and draw-3 modes."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo
from . import art

_CYCLE = 6.0


def _card(surf, x, y, w, h, face, suit=None, big=False):
    r = max(2, w // 8)
    if face:
        pygame.draw.rect(surf, art.PAPER, (x, y, w, h), border_radius=r)
        pygame.draw.rect(surf, (176, 172, 190), (x, y, w, h), 1, border_radius=r)
        if suit is not None:
            size = max(5, int(w * (0.62 if big else 0.4)))
            s = art.suit_surface(suit, size)
            surf.blit(s, s.get_rect(center=(x + w / 2, y + h / 2)))
    else:
        pygame.draw.rect(surf, art.BACK_B, (x, y, w, h), border_radius=r)
        pygame.draw.rect(surf, art.BACK_A, (x + 1, y + 1, w - 2, h - 2), 1, border_radius=r)
        pygame.draw.rect(surf, (250, 202, 90), (x + w * 0.3, y + h * 0.36, w * 0.4, h * 0.28), border_radius=max(1, r // 2))


def thumbnail(surf, t):
    """Seven columns deal out, then an ace flies up to its foundation and lights it."""
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (26, 74, 62), (14, 44, 40)), (0, 0))
    cw = int(min(w * 0.1, h * 0.2))
    ch = int(cw * 1.4)
    gap = (w - cw * 7) / 8
    xs = [gap + i * (cw + gap) for i in range(7)]
    step = ch * 0.2
    block = ch + ch * 0.18 + ch + 3 * step
    top = (h - block) / 2
    ty = top + ch * 1.18
    rr = max(2, cw // 8)
    for i in range(3, 7):                       # four foundation outlines
        pygame.draw.rect(surf, (70, 130, 112), (xs[i], top, cw, ch), 1, border_radius=rr)
    _card(surf, xs[0], top, cw, ch, False)       # stock
    k = (t % _CYCLE) / _CYCLE
    fade = min(1.0, (1 - k) / 0.08)             # shrink everything away at the loop point
    for col in range(7):
        n = min(col + 1, 4)
        for j in range(n):
            born = k * 7 - (col * 0.45 + j * 0.12)
            if born <= 0:
                continue
            pop = min(1.0, born * 3) * fade
            last = j == n - 1
            face = last and born > 0.9
            suit = (col * 3 + 1) % 4 if col != 1 else 0
            x = xs[col]
            y = ty + j * step
            if col == 1 and last and k > 0.5:
                continue                         # the ace has left for the foundation
            _card(surf, x, y + (1 - pop) * ch * 0.3, cw, ch * pop if pop < 1 else ch, face, suit if face else None)
    # flying ace: column 1 to the first foundation between k=0.5 and 0.72
    f = min(1.0, max(0.0, (k - 0.5) / 0.22))
    if k > 0.5:
        e = f * f * (3 - 2 * f)
        sx, sy = xs[1], ty + step
        x = sx + (xs[3] - sx) * e
        y = sy + (top - sy) * e - math.sin(f * math.pi) * ch * 0.25
        _card(surf, int(x), int(y), cw, ch, True, 0, big=True)
        if f >= 1.0:
            pygame.draw.rect(surf, theme.AMBER, (xs[3] - 1, top - 1, cw + 2, ch + 2), 2, border_radius=rr)


INFO = GameInfo(
    id="patience",
    title="Patience",
    tagline="The classic card game, dealt fair.",
    description="Build four foundations from ace to king, stacking alternating colours in seven columns. "
                "Points: +5 to a column, +10 home, +5 for turning a card, -15 off a foundation, "
                "-100 per recycle (-20 in Draw 3), plus a time bonus.",
    category="classic",
    post_fx={'bloom': 0.15, 'threshold': 0.9, 'white': 0.0},
    daily=True,
    entry="game:Patience",
    controls=[("Arrows", "Move the cursor"), ("Enter", "Pick up / drop"), ("Space", "Draw from the stock"),
              ("Drag / Click", "Move a card, or click to auto-move"), ("X", "Send to its best spot"), ("H", "Hint"),
              ("U / Z / Backspace", "Undo"), ("R / N / W", "Replay, new deal, winnable")],
    color=theme.AMBER,
    thumbnail=thumbnail,
    modes=["Draw 1", "Draw 3"],
    score_label="Score",
    higher_is_better=True,
    music="patience",
    order=40,
    year_style="Klondike solitaire",
    achievements=[
        Achievement("first_home", "Homeward", "Send a card up to a foundation."),
        Achievement("clear_deal", "Deal cleared", "Win a deal in either draw mode."),
        Achievement("draw_three", "Three at a time", "Win a deal in Draw 3."),
        Achievement("fast_deal", "Quick hands", "Win a deal in under 4 minutes."),
        Achievement("clean_deal", "No take-backs", "Win a deal without using undo or hints."),
    ],
)
