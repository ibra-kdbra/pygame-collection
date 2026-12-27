"""Word Rescue: guess the word letter by letter before the balloons pop."""

import math

import pygame

from ...gfx import covers, draw, theme
from ...gfx.text import vtext
from ..base import Achievement, GameInfo
from .words import MODES

COVER = covers.path("word_rescue")
_COLORS = [theme.RED, theme.ORANGE, theme.AMBER, theme.GREEN, theme.CYAN, theme.VIOLET]
_OFFSETS = [(-0.9, 0.3), (0.0, -0.1), (0.9, 0.3), (-0.45, 1.05), (0.45, 1.05), (0.0, 0.55)]
_WORD = "STAR"
# (time, kind, index): kind "ok" reveals letter `index`; "bad" pops balloon `index`
_EVENTS = [(0.8, "ok", 0), (1.8, "bad", 4), (2.8, "ok", 2), (3.8, "bad", 1), (4.8, "ok", 1), (5.6, "ok", 3)]
_KEYS = {0.8: (0, 0), 1.8: (2, 1), 2.8: (1, 2), 3.8: (0, 5), 4.8: (1, 4), 5.6: (2, 3)}   # key lit by each event
_SOLVED_AT = 5.6
_LOOP = 8.6


def _ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def thumbnail(surf, t):
    """The cover art drifting slowly; the drawing below if it is missing (``tools/word_rescue_shots.py --cover`` renders
    it)."""
    art = covers.scaled(COVER, surf.get_size())
    if art is None:
        return _drawn(surf, t)
    covers.drift(surf, art, t)


def _drawn(surf, t):
    """Hand-drawn preview: the balloons popping one by one as a word is found."""
    w, h = surf.get_size()
    t = t % _LOOP
    surf.blit(draw.vgradient((w, h), (40, 30, 96), (255, 150, 118)), (0, 0))
    # distant hills and the net
    pygame.draw.polygon(surf, (86, 52, 120), [(0, h), (0, h * 0.78), (w * 0.2, h * 0.7), (w * 0.45, h * 0.8), (w * 0.62, h * 0.74), (w * 0.62, h)])
    ground = pygame.Rect(0, int(h * 0.88), int(w * 0.62), h - int(h * 0.88))
    pygame.draw.rect(surf, (28, 36, 60), ground)
    scene_w = w * 0.62
    cx = scene_w * 0.5
    unit = min(scene_w, h) * 0.16
    popped = [e for e in _EVENTS if e[1] == "bad" and t >= e[0]]
    done = t >= _SOLVED_AT
    pops = len(popped)
    last = popped[-1][0] if popped else -9
    frac = _ease((t - last) / 0.5) if popped else 0.0
    sink = (pops - 1 + frac) if popped else 0.0
    reinflate = _ease((t - 7.4) / 0.8) if t > 7.4 else None
    if t > 7.4:
        sink = (pops) * (1 - reinflate)
    top_y = h * 0.44 + sink * h * 0.03 - (h * 0.04 if done and t < 7.4 else 0)
    hx = cx + math.sin(t * 1.3) * unit * 0.1
    net_y = h * 0.9
    # net
    pygame.draw.line(surf, (236, 232, 255), (scene_w * 0.12, net_y - unit * 0.4), (scene_w * 0.88, net_y - unit * 0.4), 2)
    for k in range(7):
        x = scene_w * (0.12 + 0.76 * k / 6)
        pygame.draw.line(surf, (200, 196, 240), (x, net_y - unit * 0.4), (x + unit * 0.1, net_y + unit * 0.1), 1)
    # balloons
    knot = (hx, top_y)
    alive = []
    for i in range(6):
        gone = any(e[2] == i for e in popped) and not (t > 7.4)
        if gone:
            if popped and any(e[2] == i and 0 <= t - e[0] < 0.25 for e in popped):
                age = [t - e[0] for e in popped if e[2] == i][0]
                bx, by = hx + _OFFSETS[i][0] * unit * 0.8, top_y - unit * (1.6 - _OFFSETS[i][1] * 0.45)
                pygame.draw.circle(surf, _COLORS[i], (bx, by), unit * (0.5 + age * 3.5), max(1, int(unit * 0.12 * (1 - age * 4))))
            continue
        scale = 1.0 if reinflate is None else min(1.0, reinflate * 1.6)
        alive.append((i, scale))
    for i, scale in alive:
        bx, by = hx + _OFFSETS[i][0] * unit * 0.8, top_y - unit * (1.6 - _OFFSETS[i][1] * 0.45)
        pygame.draw.line(surf, (240, 236, 255), (bx, by + unit * 0.5 * scale), knot, 1)
    for i, scale in alive:
        bx, by = hx + _OFFSETS[i][0] * unit * 0.8, top_y - unit * (1.6 - _OFFSETS[i][1] * 0.45)
        r = max(2, unit * 0.5 * scale)
        pygame.draw.ellipse(surf, _COLORS[i], (bx - r * 0.9, by - r, r * 1.8, r * 2.1))
        pygame.draw.circle(surf, theme.mix(_COLORS[i], theme.WHITE, 0.65), (bx - r * 0.35, by - r * 0.4), max(1, r * 0.22))
    # explorer
    head = unit * 0.38
    hy = top_y + unit * 0.75
    pygame.draw.rect(surf, (46, 176, 170), (hx - head * 0.8, hy + head * 0.8, head * 1.6, head * 1.7), border_radius=max(2, int(head * 0.4)))
    pygame.draw.circle(surf, (255, 212, 170), (hx, hy), head)
    pygame.draw.ellipse(surf, (214, 168, 90), (hx - head * 1.45, hy - head * 0.8, head * 2.9, head * 0.75))
    pygame.draw.ellipse(surf, (232, 190, 110), (hx - head * 0.9, hy - head * 1.45, head * 1.8, head * 1.3))
    if done and t < 7.4:
        pygame.draw.arc(surf, (60, 40, 60), (hx - head * 0.5, hy - head * 0.1, head, head * 0.7), math.pi, math.tau, max(1, int(head * 0.15)))
    for side in (-1, 1):
        pygame.draw.line(surf, (255, 212, 170), (hx + side * head * 0.4, hy + head * 2.4), (hx + side * head * 0.5, hy + head * 3.2), max(1, int(head * 0.35)))
        pygame.draw.line(surf, (136, 88, 60), (hx + side * head * 0.7, hy + head), knot, 1)
    if done and t < 7.4:
        for k in range(6):
            a = t * 4 + k
            pygame.draw.circle(surf, _COLORS[k], (hx + math.cos(a) * unit * 1.5, top_y + unit * 0.5 + math.sin(a) * unit * 0.9),
                               max(1, unit * 0.1))
    # right side: word slots and a few keys
    px = scene_w
    pygame.draw.rect(surf, theme.BG_2, (px, 0, w - px, h))
    pygame.draw.line(surf, theme.BORDER, (px, 0), (px, h), 1)
    area_w = w - px
    slot_w = area_w * 0.17
    gap = area_w * 0.05
    x0 = px + (area_w - (4 * slot_w + 3 * gap)) / 2
    sy = h * 0.3
    for i, ch in enumerate(_WORD):
        x = x0 + i * (slot_w + gap)
        known = any(e[1] == "ok" and e[2] == i and t >= e[0] for e in _EVENTS) and t < 7.4
        pygame.draw.rect(surf, theme.GREEN if known else theme.SURFACE_3, (x, sy + slot_w * 0.9, slot_w, max(2, h * 0.025)), border_radius=2)
        if known:
            size = max(6, slot_w * 0.9)
            img = vtext(ch, size, theme.TEXT, 1.2)
            surf.blit(img, img.get_rect(center=(x + slot_w / 2, sy + slot_w * 0.2)))
    ky = h * 0.55
    kw = area_w / 8.5
    for r, count in enumerate((7, 6, 5)):
        for c in range(count):
            kx = px + area_w / 2 + (c - (count - 1) / 2) * kw
            state = 0
            for et, kind, _ in _EVENTS:
                if t >= et and (r, c) == _KEYS[et]:
                    state = 1 if kind == "ok" else 2
            color = (theme.GREEN, theme.RED)[state - 1] if state else theme.SURFACE_3
            pygame.draw.circle(surf, color, (kx, ky + r * kw * 1.25), max(1.5, kw * 0.34))


INFO = GameInfo(
    id="word_rescue",
    title="Word Rescue",
    tagline="Guess the word before the balloons pop.",
    description="A little explorer floats on balloons. Guess the hidden word letter by letter: every wrong letter "
                "pops one, and with none left it drops into the net and you lose a life. Perfect words win a life "
                "back. Two hints last the whole run, and each word saved without one brings one back. Words get trickier "
                "(rarer letters, fewer clues) and balloons fewer as you go. Pick a category or mix them all.",
    category="puzzle",
    post_fx={'bloom': 0.3, 'threshold': 0.88, 'white': 0.05},
    daily=True,
    entry="game:WordRescue",
    controls=[("A-Z", "Guess a letter"), ("Click / Tap", "Press a key on the screen"), ("Arrows + Enter", "Move and pick a key"),
              ("Tab", "Use a hint"), ("Esc", "Pause")],
    color=theme.ORANGE,
    thumbnail=thumbnail,
    modes=list(MODES),
    music="word_rescue",
    order=30,
    replaces="Hangman",
    year_style="Word guessing",
    achievements=[
        Achievement("first_word", "First rescue", "Solve your first word."),
        Achievement("no_misses", "Steady aim", "Solve a word without guessing a wrong letter."),
        Achievement("streak_8", "Long flight", "Solve 8 words in one run."),
        Achievement("perfect_3", "Sure thing", "Solve 3 words in a row without a wrong letter."),
    ],
)
