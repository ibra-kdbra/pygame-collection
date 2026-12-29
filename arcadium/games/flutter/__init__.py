"""Flutter: guide a glowing lantern moth through gates of glowing pillars."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo
from . import art

_STARS = [(0.08, 0.1, 1), (0.23, 0.28, 0), (0.41, 0.07, 0), (0.55, 0.22, 1), (0.7, 0.1, 0), (0.86, 0.3, 1),
          (0.95, 0.06, 0), (0.33, 0.4, 0), (0.62, 0.42, 0), (0.15, 0.5, 0)]


def _rand01(n: int) -> float:
    x = math.sin(n * 12.9898 + 4.1) * 43758.5453
    return x - math.floor(x)


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (14, 14, 46), (96, 52, 118)), (0, 0))
    for fx, fy, big in _STARS:
        a = 0.55 + 0.45 * math.sin(t * 2.2 + fx * 20)
        c = int(120 + 135 * a)
        r = 2 if big and h > 90 else 1
        surf.fill((c, c, min(255, c + 30)), (int(fx * w), int(fy * h), r, r))
    # moon and hills
    mx, my, mr = w * 0.8, h * 0.24, max(3, h * 0.1)
    draw.glow(surf, (mx, my), int(mr * 3.2), (200, 210, 255), 0.35)
    draw.circle(surf, (236, 240, 255), (mx, my), mr)
    hills = pygame.Surface((w, int(h * 0.3)), pygame.SRCALPHA)
    for x in range(0, w, 2):
        y = h * 0.3 * (0.4 + 0.2 * math.sin(x / w * 7 + t * 0.15) + 0.1 * math.sin(x / w * 17))
        pygame.draw.line(hills, (22, 20, 58, 255), (x, y), (x, h), 2)
    surf.blit(hills, (0, int(h * 0.7)))
    # gates scrolling past
    pw = max(6, int(w * 0.17))
    period = w * 0.72
    shift = t * w * 0.26
    gap_h = h * 0.44
    base_n = math.floor(shift / period)
    gates = []
    for k in range(0, 3):
        n = base_n + k
        x = w * 1.05 + k * period - (shift % period)
        gy = h * (0.3 + 0.38 * _rand01(n))
        gates.append((x, gy))
        top = pygame.Rect(0, 0, pw, int(gy - gap_h / 2))
        top.bottomleft = (int(x - pw / 2), int(gy - gap_h / 2))
        bot = pygame.Rect(int(x - pw / 2), int(gy + gap_h / 2), pw, h)
        for r, up in ((top, True), (bot, False)):
            pygame.draw.rect(surf, (52, 64, 132), r)
            pygame.draw.rect(surf, (150, 170, 240), r, 1)
            cap = pygame.Rect(0, 0, pw + max(2, pw // 5), max(3, int(h * 0.05)))
            cap.midbottom = r.midbottom if up else r.midtop
            cap.y += 0 if up else 0
            pygame.draw.rect(surf, (92, 108, 190), cap, border_radius=2)
            pygame.draw.line(surf, (255, 190, 100), (cap.left + 1, cap.bottom - 1 if up else cap.top),
                             (cap.right - 1, cap.bottom - 1 if up else cap.top))
    # the moth follows the gap centres
    px = w * 0.27
    prev = next_ = None
    for x, gy in gates:
        if x - pw >= px and next_ is None:
            next_ = (x, gy)
        elif x - pw < px:
            prev = (x, gy)
    if prev is None:
        prev = (next_[0] - period, next_[1])
    u = max(0.0, min(1.0, (px - prev[0]) / max(1.0, next_[0] - prev[0])))
    u = u * u * (3 - 2 * u)
    py = prev[1] + (next_[1] - prev[1]) * u + math.sin(t * 7) * h * 0.035
    mw = max(8, int(min(w * 0.3, h * 0.7)))
    sprite = art.moth_sprite(int(t * 14), mw)
    draw.glow(surf, (px, py), int(mw * 0.9), (255, 170, 80), 0.55)
    surf.blit(sprite, sprite.get_rect(center=(round(px), round(py))))


INFO = GameInfo(
    id="flutter",
    title="Flutter",
    tagline="Flap through the lit gates.",
    description="Tap to flutter your glowing lantern moth between pairs of lit pillars. Every gate scores 10; sparks "
                "and close brushes with the stone add small bonuses. The gaps keep tightening, later gates bob up "
                "and down, gusts push you about, and at night the stone goes dark so you read each gap by its "
                "lit lips (sparks are worth double then). The day goes on from one flight to the next. Hard "
                "starts narrower and faster.",
    category="arcade",
    daily=True,
    entry="game:Flutter",
    controls=[("Space / Up / Click / Tap", "Flap"), ("Esc / P", "Pause")],
    color=theme.AMBER,
    thumbnail=thumbnail,
    modes=["Normal", "Hard"],
    score_label="Score",
    music=None,                               # the place is heard instead (sound.py)
    order=40,
    replaces="Flappy Bird",
    year_style="One-tap flyer",
    achievements=[
        Achievement("first_gate", "First gate", "Fly between a pair of pillars."),
        Achievement("close_shave", "Feather touch", "Brush the stone for 3 near misses in one run."),
        Achievement("spark_trail", "Spark trail", "Collect 10 sparks in a row without missing one."),
        Achievement("gate_runner", "Pillar weaver", "Pass 25 gates in one run."),
        Achievement("night_flier", "Night flier", "Pass a gate after the sky has turned to night."),
    ],
)
