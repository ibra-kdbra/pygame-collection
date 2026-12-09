"""Key Rush: tap the glowing tiles in order and play a classic melody note by note."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

_LANE = [theme.CYAN, theme.VIOLET, theme.PINK, theme.AMBER]


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (22, 16, 46), theme.BG), (0, 0))
    fw = min(w * 0.7, h * 0.62)
    x0 = w / 2 - fw / 2
    lane_w = fw / 4
    pygame.draw.rect(surf, (16, 19, 40), (x0, 0, fw, h))
    for i in range(1, 4):
        pygame.draw.line(surf, (40, 44, 86), (x0 + i * lane_w, 0), (x0 + i * lane_w, h), max(1, h // 90))
    row_h = h / 3.2
    speed = row_h * 1.35
    off = (t * speed) % row_h
    # tiles are a fixed pseudo-random lane sequence scrolling down; the lowest one gets "hit" as it nears the bottom
    seq = (1, 3, 0, 2, 1, 2, 0, 3)
    base_idx = int(t * speed / row_h)
    for k in range(-1, 5):
        idx = base_idx + k
        lane = seq[idx % len(seq)]
        y = h - row_h * (k + 1) + off + row_h * 0.0
        if y > h or y < -row_h:
            continue
        pad = max(1, lane_w * 0.07)
        rect = pygame.Rect(round(x0 + lane * lane_w + pad), round(y + pad), round(lane_w - pad * 2), round(row_h - pad * 2))
        bottom = k == 0
        col = theme.mix((90, 80, 190), _LANE[lane], 0.55 if bottom else 0.0)
        if bottom:
            draw.glow(surf, rect.center, int(row_h * 0.8), _LANE[lane], 0.35)
        pygame.draw.rect(surf, col, rect, border_radius=max(2, int(lane_w * 0.16)))
        pygame.draw.rect(surf, theme.mix(col, theme.WHITE, 0.45), (rect.x + rect.w * 0.2, rect.y + max(1, h * 0.02),
                                                                   rect.w * 0.6, max(1, h * 0.02)))
    # a note ring pops where the last tile was hit
    ph = (t * speed / row_h) % 1.0
    if ph < 0.5:
        r = (0.1 + ph * 1.3) * lane_w
        cx = x0 + (seq[(base_idx - 1) % len(seq)] + 0.5) * lane_w
        pygame.draw.circle(surf, _LANE[seq[(base_idx - 1) % len(seq)]], (cx, h - row_h * 0.5), r, max(1, int(h / 60)))
    pygame.draw.rect(surf, (58, 66, 108), (x0 - 2, 0, 2, h))
    pygame.draw.rect(surf, (58, 66, 108), (x0 + fw, 0, 2, h))
    # a few floating notes on the sides
    for i in range(3):
        nx = x0 - lane_w * 0.9 if i % 2 == 0 else x0 + fw + lane_w * 0.9
        ny = h - ((t * 0.3 + i / 3) % 1.0) * h
        a = math.sin(((t * 0.3 + i / 3) % 1.0) * math.pi)
        c = theme.mix(theme.BG, _LANE[i], a)
        pygame.draw.circle(surf, c, (nx, ny), max(2, h * 0.035))
        pygame.draw.line(surf, c, (nx + h * 0.03, ny), (nx + h * 0.03, ny - h * 0.12), max(1, h // 80))


INFO = GameInfo(
    id="key_rush",
    title="Key Rush",
    tagline="Tap the tiles, play the tune.",
    description="Four lanes of glowing tiles fall toward you. Hit the lowest one, in order, with D F J K, 1-4, the "
                "arrow keys or a tap, and every hit plays the next note of a classic tune. Miss a tile or tap an "
                "empty lane and the music stops. Classic speeds up forever, Zen gives you 30 seconds, Rush starts fast.",
    category="arcade",
    post_fx={'bloom': 0.5, 'threshold': 0.72, 'white': 0.1},
    daily=True,
    entry="game:KeyRush",
    controls=[("D F J K  /  1 2 3 4", "Hit a lane"), ("Arrow keys", "Left, down, up, right"),
              ("Click / tap a lane", "Hit that lane"), ("Esc / P", "Pause")],
    color=theme.VIOLET,
    thumbnail=thumbnail,
    modes=["Classic", "Zen", "Rush"],
    score_label="Tiles",
    music=None,
    order=30,
    replaces="Piano Tiles",
    year_style="Rhythm tapper",
    achievements=[
        Achievement("first_note", "First note", "Hit your first tile."),
        Achievement("classic_50", "Warmed up", "Hit 50 tiles in Classic."),
        Achievement("classic_100", "Hundred club", "Hit 100 tiles in Classic."),
        Achievement("rush_40", "Fast fingers", "Hit 40 tiles in Rush."),
        Achievement("zen_clean", "Calm hands", "Finish a Zen round without a mistake."),
    ],
)
