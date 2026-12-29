"""Gem Cascade: a match-three with faceted gems, special gems and chain reactions."""

import math

import pygame

from ...core.tween import clamp, in_out_cubic, out_back, out_cubic
from ...gfx import draw, theme
from ..base import Achievement, GameInfo
from . import art

_LOOP = 4.8
_X, _Y = 2, 4           # the colour that gets matched, and the one it swaps with


def _kind(r, c):
    return (c + 2 * r) % 6


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (38, 22, 74), theme.BG), (0, 0))
    cols = max(5, min(8, round(w / h * 3.4)))
    rows = 4 if h >= 60 else 3
    cell = min(w * 0.9 / cols, h * 0.86 / rows)
    gx, gy = (w - cell * cols) / 2, (h - cell * rows) / 2
    pad = cell * 0.18
    panel = pygame.Rect(int(gx - pad), int(gy - pad), int(cell * cols + pad * 2), int(cell * rows + pad * 2))
    draw.round_rect(surf, panel, (*theme.SURFACE, 220), max(3, int(cell * 0.3)), 1, (*theme.BORDER, 200))
    t %= _LOOP
    row = rows - 2
    c0 = cols // 2 - 1
    size = max(6, int(cell * 0.94))
    swap_k = in_out_cubic(clamp((t - 1.35) / 0.25))
    pop_k = clamp((t - 1.6) / 0.4)
    fall_k = clamp((t - 2.0) / 0.5)
    land = max(0.0, t - 2.5)
    out_k = clamp((t - 4.2) / 0.5)
    sprites = {}

    def blit(kind, cx, cy, sx, sy):
        key = kind
        img = sprites.get(key)
        if img is None:
            img = sprites[key] = art.gem_sprite(kind, 0, size)
        if abs(sx - 1) > 0.02 or abs(sy - 1) > 0.02:
            img = pygame.transform.smoothscale(img, (max(2, int(img.get_width() * sx)), max(2, int(img.get_height() * sy))))
        surf.blit(img, img.get_rect(center=(round(cx), round(cy))))

    clip = surf.get_clip()
    surf.set_clip(panel)
    fall_cols = (c0 - 1, c0, c0 + 1)
    for r in range(-1, rows):
        for c in range(cols):
            if r == -1 and not (c in fall_cols and fall_k > 0):
                continue
            kind = _kind(r, c)
            x = gx + (c + 0.5) * cell
            y = gy + (r + 0.5) * cell
            hit = False
            if r == row and c in (c0 - 1, c0):
                kind, hit = _X, True
            elif r == row and c == c0 + 1:
                kind = _Y
                x += swap_k * cell
            elif r == row and c == c0 + 2:
                kind, hit = _X, True
                x -= swap_k * cell
            s = out_back(clamp((t - 0.04 * (max(r, 0) + c)) / 0.4)) * (1 - out_cubic(clamp(out_k * 1.4 - 0.03 * (max(r, 0) + c))))
            sy = s
            if hit and pop_k > 0:
                if pop_k >= 1:
                    continue
                k = pop_k
                s = 1 + 0.25 * k / 0.3 if k < 0.3 else 1.25 * (1 - (k - 0.3) / 0.7) ** 1.6
                sy = s
            if c in fall_cols and r < row and fall_k > 0:
                y += fall_k * fall_k * cell
                if fall_k >= 1:
                    q = 0.14 * math.exp(-9 * land) * math.cos(24 * land)
                    s, sy = s * (1 + q), sy * (1 - q)
                    y += (1 - (1 - q)) * cell * 0.4
            blit(kind, x, y, s, sy)
    surf.set_clip(clip)
    # sparkle burst where the match breaks
    if 0 < pop_k < 1:
        for i in range(3):
            cx = gx + (c0 - 1 + i + 0.5) * cell
            cy = gy + (row + 0.5) * cell
            for j in range(6):
                a = j * math.tau / 6 + i
                d = cell * (0.3 + 0.7 * pop_k)
                pygame.draw.circle(surf, theme.mix(theme.AMBER, theme.WHITE, 0.4 * (1 - pop_k)),
                                   (cx + math.cos(a) * d, cy + math.sin(a) * d), max(1, cell * 0.07 * (1 - pop_k)))
    # a pulsing hint ring on the pair about to swap
    if 0.9 < t < 1.35:
        k = 0.5 + 0.5 * math.sin(t * 12)
        for dc in (1, 2):
            rect = pygame.Rect(0, 0, int(cell * 0.96), int(cell * 0.96))
            rect.center = (int(gx + (c0 + dc + 0.5) * cell), int(gy + (row + 0.5) * cell))
            draw.glow(surf, rect.center, int(cell * 0.8), theme.WHITE, round(0.15 + 0.2 * k, 1))


INFO = GameInfo(
    id="gem_cascade",
    title="Gem Cascade",
    tagline="Swap gems, chain cascades, forge special jewels.",
    description="Swap neighbouring gems on an eight by eight board to line up three or more of the same cut. "
                "Four in a row forges a blaster gem, an L or T shape makes a bomb, and five makes a prism that "
                "wipes a whole colour. Cascades pile up multipliers, and the board reshuffles itself when you run "
                "out of moves. Race the clock, count your swaps, or relax in Zen.",
    category="puzzle",
    daily='Moves',
    entry="game:GemCascade",
    controls=[("Drag / Swipe", "Swap with a neighbour"), ("Click / Tap", "Pick a gem, then a neighbour"),
              ("Arrows / WASD", "Move cursor (or swap when picked)"), ("Enter / Space", "Pick up / put down a gem"),
              ("H", "Show a hint"), ("C", "Finish a Zen session"), ("Esc / P", "Pause")],
    color=theme.PINK,
    thumbnail=thumbnail,
    modes=["Timed", "Moves", "Zen"],
    score_label="Score",
    higher_is_better=True,
    music=None,                               # the place is heard instead (sound.py)
    order=15,
    replaces=None,
    year_style="Match-three with special gems",
    achievements=[
        Achievement("first_match", "First sparkle", "Clear your first match."),
        Achievement("forge", "Gem forger", "Forge a special gem."),
        Achievement("prism", "Prism maker", "Forge a prism by lining up five gems."),
        Achievement("cascade_6", "Avalanche", "Trigger a 6-step cascade with a single swap."),
        Achievement("timed_10k", "Gem rush", "Score 10,000 in Timed."),
    ],
)
