"""Pair Up: a memory game with 24 hand-built symbols."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

_PAIRS = [(theme.PINK, "circle"), (theme.CYAN, "diamond"), (theme.AMBER, "triangle")]
# (card index, flip up at, flip down at); None keeps the card face up until the loop resets
_SCRIPT = [(0, 0.5, 1.9), (1, 1.1, 1.9), (0, 2.4, None), (3, 3.0, None), (1, 3.9, None), (5, 4.5, None),
           (2, 5.3, None), (4, 5.9, None)]
_FACES = [0, 1, 2, 0, 2, 1]
_MATCHED_AT = {0: 3.3, 3: 3.3, 1: 4.8, 5: 4.8, 2: 6.2, 4: 6.2}
_LOOP = 8.6


def _flip(t, up, down):
    f = min(1.0, max(0.0, (t - up) / 0.3))
    if down is not None:
        f -= min(1.0, max(0.0, (t - down) / 0.3))
    return f


def _symbol(surf, kind, color, cx, cy, r):
    if kind == "circle":
        pygame.draw.circle(surf, color, (cx, cy), r)
        pygame.draw.circle(surf, theme.mix(color, theme.WHITE, 0.6), (cx - r * 0.3, cy - r * 0.3), max(1, r * 0.25))
    elif kind == "diamond":
        pygame.draw.polygon(surf, color, [(cx, cy - r * 1.15), (cx + r, cy), (cx, cy + r * 1.15), (cx - r, cy)])
    else:
        pygame.draw.polygon(surf, color, [(cx, cy - r * 1.1), (cx + r * 1.1, cy + r * 0.8), (cx - r * 1.1, cy + r * 0.8)])


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (30, 22, 62), theme.BG), (0, 0))
    t = t % _LOOP
    cols, rows = 3, 2
    gap = max(2, min(w, h) * 0.05)
    cw = (w * 0.86 - gap * (cols - 1)) / cols
    ch = min((h * 0.82 - gap * (rows - 1)) / rows, cw * 1.2)
    cw = min(cw, ch / 1.2)
    x0 = w / 2 - (cw * cols + gap * (cols - 1)) / 2
    y0 = h / 2 - (ch * rows + gap * (rows - 1)) / 2
    up = [0.0] * 6
    for idx, on, off in _SCRIPT:
        up[idx] += _flip(t, on, off)
    tail = min(1.0, (_LOOP - t) / 0.6)       # everything turns back over before the loop restarts
    up = [min(1.0, f) * tail for f in up]
    radius = max(2, int(cw * 0.16))
    for i in range(6):
        col, row = i % cols, i // cols
        cx = x0 + col * (cw + gap) + cw / 2
        cy = y0 + row * (ch + gap) + ch / 2
        f = up[i]
        sx = abs(math.cos(f * math.pi))
        lift = math.sin(f * math.pi)
        rw, rh = max(2, cw * sx * (1 + 0.1 * lift)), ch * (1 + 0.1 * lift)
        rect = pygame.Rect(0, 0, int(rw), int(rh))
        rect.center = (int(cx), int(cy - ch * 0.06 * lift))
        color, kind = _PAIRS[_FACES[i]]
        if f > 0.5:
            pygame.draw.rect(surf, theme.mix(color, theme.BG_2, 0.7), rect, border_radius=radius)
            pygame.draw.rect(surf, color, rect, max(1, int(cw * 0.05)), border_radius=radius)
            if rect.w > cw * 0.45:
                _symbol(surf, kind, color, rect.centerx, rect.centery, cw * 0.22 * (rect.w / cw))
        else:
            pygame.draw.rect(surf, (112, 98, 240), rect, border_radius=radius)
            pygame.draw.rect(surf, (60, 66, 180), rect.inflate(-rect.w * 0.3, -rect.h * 0.3), max(1, int(cw * 0.04)),
                             border_radius=max(1, radius // 2))
        if f > 0.98 and t > _MATCHED_AT[i]:
            pulse = 0.5 + 0.5 * math.sin(t * 6 + i)
            draw.glow(surf, (cx, cy), int(cw * (0.8 + 0.1 * pulse)), color, 0.5)


INFO = GameInfo(
    id="pair_up",
    title="Pair Up",
    tagline="Flip, remember and match every pair.",
    description="Turn over two cards at a time and find the matching symbols hidden among planets, gems, leaves and "
                "friendly geometric creatures. Chain matches for a streak bonus and clear the board quickly for a "
                "time bonus. Easy gives you a short peek at every card first.",
    category="puzzle",
    daily='Normal',
    entry="game:PairUp",
    controls=[("Click / Tap", "Flip a card"), ("Arrows / WASD", "Move the cursor"), ("Enter / Space", "Flip the selected card"),
              ("Esc / P", "Pause")],
    color=theme.VIOLET,
    thumbnail=thumbnail,
    modes=["Easy", "Normal", "Hard"],
    music="pair_up",
    order=10,
    replaces="Memory Puzzle",
    year_style="Memory matching",
    achievements=[
        Achievement("cleared", "All paired", "Clear any board."),
        Achievement("streak_5", "Sharp eye", "Match 5 pairs in a row."),
        Achievement("quick_normal", "Quick study", "Clear a Normal board in under 60 seconds."),
        Achievement("hard_tidy", "Photographic memory", "Clear a Hard board in 38 moves or fewer."),
    ],
)
