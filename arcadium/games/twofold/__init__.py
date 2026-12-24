"""Twofold: slide the board, merge equal tiles, reach the goal tile."""

import math
import random

import pygame

from ...core.tween import clamp, out_back, out_cubic
from ...gfx import draw, theme
from ...gfx.text import draw_vtext
from ..base import Achievement, GameInfo
from . import art
from . import logic as L

_PERIOD = 1.0           # seconds per scripted move in the thumbnail
_MOVES = 9
_script = None


class _T(L.Tile):
    __slots__ = ("uid",)


def _build_script():
    """Play a short greedy game once and record every move so the thumbnail can replay it cheaply."""
    rng = random.Random(21)
    counter = [0]

    def make(v):
        t = _T(v)
        counter[0] += 1
        t.uid = counter[0]
        return t

    grid = L.new_grid(4)
    for cell, v in (((3, 0), 2), ((3, 1), 2), ((2, 2), 4), ((3, 3), 2)):
        grid[cell[0]][cell[1]] = make(v)
    steps = []
    for _ in range(_MOVES):
        before = [(t.uid, t.value, r, c) for r, row in enumerate(grid) for c, t in enumerate(row) if t is not None]
        best = None
        for d in ("left", "down", "right", "up"):
            trial = L.restore(L.snapshot(grid))
            mv = L.slide(trial, d)
            if mv.moved and (best is None or len(mv.merges) > best[0]):
                best = (len(mv.merges), d)
        if best is None:
            break
        mv = L.slide(grid, best[1], make)
        merged = {m[1].uid: (m[0], m[2].uid, m[3].uid, m[1].value) for m in mv.merges}
        dest = {t.uid: (a, b) for t, a, b in mv.slides}
        spawn = L.spawn(grid, rng, 0.1, make)
        sp = (spawn[1].uid, spawn[0], spawn[1].value) if spawn else None
        after = [(t.uid, t.value, r, c) for r, row in enumerate(grid) for c, t in enumerate(row) if t is not None]
        steps.append((before, dest, merged, sp, after))
    return steps


def _tile(surf, value, cx, cy, size, scale):
    size = max(3, int(size * scale))
    if size >= 30:
        img = art.tile_sprite(value, int(size))
        surf.blit(img, img.get_rect(center=(round(cx), round(cy))))
        return
    rect = pygame.Rect(0, 0, size, size)
    rect.center = (round(cx), round(cy))
    base = art.tile_color(value)
    draw.round_rect(surf, rect, base, max(1, size // 4))
    pygame.draw.line(surf, theme.mix(base, theme.WHITE, 0.45), (rect.x + 2, rect.y + 1), (rect.right - 3, rect.y + 1))
    if size >= 15:
        digits = len(str(value))
        draw_vtext(surf, str(value), rect.center, max(5, size * (0.42 if digits < 3 else 0.32)), art.text_color(value),
                   anchor="center", weight=1.0, tracking=0.6)


def thumbnail(surf, t):
    global _script
    if _script is None:
        _script = _build_script()
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (46, 30, 60), theme.BG), (0, 0))
    side = min(w * 0.7, h * 0.86)
    cell = side / 4
    x0, y0 = (w - side) / 2, (h - side) / 2
    pad = cell * 0.12
    panel = pygame.Rect(int(x0 - pad), int(y0 - pad), int(side + pad * 2), int(side + pad * 2))
    draw.round_rect(surf, panel, (*theme.SURFACE, 230), max(3, int(cell * 0.3)), 1, (*theme.BORDER, 200))
    gap = max(1, cell * 0.1)
    for r in range(4):
        for c in range(4):
            slot = pygame.Rect(int(x0 + c * cell + gap), int(y0 + r * cell + gap), max(2, int(cell - gap * 2)), max(2, int(cell - gap * 2)))
            pygame.draw.rect(surf, theme.BG_2, slot, border_radius=max(1, int(cell * 0.12)))
    if w / h > 1.8:
        # wide thumbnails get a "doubling ladder" on each side so the board is not lost in empty space
        small = cell * 0.7
        for side_x, vals in ((x0 / 2 - small * 0.1, (2, 4, 8, 16)), (w - x0 / 2 + small * 0.1, (32, 64, 128, 256))):
            for j, v in enumerate(vals):
                cy = h / 2 + (1.5 - j) * small * 1.12
                _tile(surf, v, side_x, cy, small, 0.92)
    total = len(_script) * _PERIOD
    t %= total + 0.8
    size = cell - gap * 2
    fade_in = clamp(t / 0.4)
    fade_out = clamp((total + 0.8 - t) / 0.5)

    def pos(r, c):
        return x0 + (c + 0.5) * cell, y0 + (r + 0.5) * cell

    if t >= total:                       # hold the last board, then shrink it away before the loop restarts
        for _uid, v, r, c in _script[-1][4]:
            cx, cy = pos(r, c)
            _tile(surf, v, cx, cy, size, out_cubic(fade_out))
        return
    i = int(t // _PERIOD)
    p = (t % _PERIOD) / _PERIOD
    before, dest, merged, sp, after = _script[i]
    slide_k = out_cubic(clamp(p / 0.4))
    merge_src = {m[1] for m in merged.values()} | {m[2] for m in merged.values()}
    for uid, v, r, c in before:
        if uid in merge_src and p >= 0.4:
            continue
        to = dest.get(uid)
        r1, c1 = to[1] if to else (r, c)
        cx, cy = pos(r + (r1 - r) * slide_k, c + (c1 - c) * slide_k)
        s = fade_in if i == 0 else 1.0
        _tile(surf, v, cx, cy, size, s)
    for cell_rc, _a, _b, v in merged.values():
        if p >= 0.4:
            k = clamp((p - 0.4) / 0.3)
            cx, cy = pos(*cell_rc)
            _tile(surf, v, cx, cy, size, 1 + 0.22 * math.sin(k * math.pi))
    if sp and p >= 0.5:
        cx, cy = pos(*sp[1])
        _tile(surf, sp[2], cx, cy, size, out_back(clamp((p - 0.5) / 0.35)))


INFO = GameInfo(
    id="twofold",
    title="Twofold",
    tagline="Slide, merge and double your way up.",
    description="Slide the whole board in any direction. Equal tiles that bump into each other merge into one tile "
                "of double the value, and a fresh tile appears after every move. Every value has its own colour and "
                "its own pip pattern, so you can read the board at a glance. Reach the goal tile (1,024 on the small board, more on the larger ones), then keep going. "
                "Three undos per game save you from a slip.",
    category="puzzle",
    daily=True,
    entry="game:Twofold",
    controls=[("Arrows / WASD", "Slide the tiles"), ("Swipe / Drag", "Slide the tiles"),
              ("U / Z", "Undo the last move (3 per game)"), ("Esc / P", "Pause")],
    color=theme.AMBER,
    thumbnail=thumbnail,
    modes=["4x4", "5x5", "6x6"],
    score_label="Score",
    higher_is_better=True,
    music="twofold",
    order=25,
    replaces=None,
    year_style="Sliding merge puzzle",
    achievements=[
        Achievement("tile_128", "Warming up", "Build a 128 tile on any board."),
        Achievement("goal", "Summit", "Reach the goal tile on any board."),
        Achievement("goal_no_undo", "Clean climb", "Reach the goal tile without using undo."),
        Achievement("tile_2048", "Beyond the goal", "Build a 2,048 tile on the 4x4 board."),
    ],
)
