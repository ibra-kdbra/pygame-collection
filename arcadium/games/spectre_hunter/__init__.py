"""Spectre Hunter: a side-scrolling run-and-gun through a haunted night."""

import math

from ...gfx import covers, draw, theme
from ..base import Achievement, GameInfo

COVER = covers.path("spectre_hunter")


def thumbnail(surf, t):
    """The cover art drifting slowly; the drawing below if it is missing
    (``tools/spectre_hunter_shots.py --cover`` renders it)."""
    art = covers.scaled(COVER, surf.get_size())
    if art is None:
        return _drawn(surf, t)
    covers.drift(surf, art, t)


def _drawn(surf, t):
    """Hand-drawn preview: the hunter running through a moonlit town, a wisp ahead."""
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (12, 14, 42), (92, 54, 110)), (0, 0))
    unit = h / 112.0
    # moon and its halo
    mx, my = w * 0.78, h * 0.26
    draw.glow(surf, (mx, my), int(h * 0.55), (150, 160, 210), 0.5)
    draw.circle(surf, (236, 238, 255), (mx, my), max(2, h * 0.12))
    # two skyline bands that scroll at different speeds
    for depth, (col, speed, base) in enumerate((((30, 30, 66), 14, 0.74), ((18, 18, 40), 34, 0.84))):
        shift = (t * speed * unit) % (w * 0.5)
        for k in range(-1, 5):
            bx = k * w * 0.25 - shift + (depth * 0.11 * w)
            bh = h * (0.26 + 0.1 * ((k * 5 + depth * 3) % 4) / 3)
            bw = w * 0.2
            y = h * base
            draw.polygon(surf, col, [(bx, h), (bx, y - bh), (bx + bw * 0.5, y - bh - h * 0.09), (bx + bw, y - bh), (bx + bw, h)])
            if depth == 0:
                surf.fill((255, 196, 110), (bx + bw * 0.3, y - bh + h * 0.1, max(1, h * 0.04), max(1, h * 0.05)))
    gy = h * 0.84
    surf.fill((26, 30, 56), (0, gy, w, h - gy))
    surf.fill((84, 104, 150), (0, gy, w, max(1, h * 0.018)))
    # the hero runs in place with a glowing lantern; a wisp floats toward them
    hx = w * 0.3
    bob = abs(math.sin(t * 9)) * h * 0.02
    sz = h * 0.24
    draw.glow(surf, (hx + sz * 0.5, gy - sz * 0.6), int(h * 0.5), (255, 190, 100), 0.55)
    draw.polygon(surf, (46, 82, 128), [(hx - sz * 0.2, gy - sz * 0.9 - bob), (hx + sz * 0.2, gy - sz * 0.9 - bob),
                                       (hx + sz * 0.24, gy - sz * 0.3 - bob), (hx - sz * 0.28, gy - sz * 0.3 - bob)])
    draw.circle(surf, (244, 216, 190), (hx, gy - sz * 1.05 - bob), max(1, sz * 0.17))
    draw.polygon(surf, (28, 34, 62), [(hx - sz * 0.32, gy - sz * 1.1 - bob), (hx + sz * 0.32, gy - sz * 1.1 - bob),
                                      (hx, gy - sz * 1.4 - bob)])
    step = math.sin(t * 9) * sz * 0.2
    for d in (-1, 1):
        draw.line(surf, (36, 40, 66), (hx, gy - sz * 0.32 - bob), (hx + d * step, gy), max(1, int(sz * 0.12)))
    draw.line(surf, (255, 168, 72), (hx - sz * 0.1, gy - sz * 0.95 - bob), (hx - sz * 0.5, gy - sz * 0.8 - bob), max(1, int(sz * 0.1)))
    draw.line(surf, (200, 150, 70), (hx + sz * 0.1, gy - sz * 0.7 - bob), (hx + sz * 0.6, gy - sz * 0.62 - bob), max(1, int(sz * 0.12)))
    # light bolt sweeps from the muzzle and a wisp pops at the end of its path
    phase = (t * 0.9) % 1.0
    bx = hx + sz * 0.6 + phase * w * 0.5
    by = gy - sz * 0.62 - bob
    draw.glow(surf, (bx, by), int(h * 0.2), (255, 200, 110), 0.9)
    draw.circle(surf, (255, 246, 210), (bx, by), max(1.5, h * 0.025))
    wx = w * 0.82 + math.sin(t * 2.2) * w * 0.03
    wy = gy - sz * 0.9 + math.sin(t * 3.1) * h * 0.06
    if phase < 0.92:
        draw.glow(surf, (wx, wy), int(h * 0.3), (70, 190, 255), 0.8)
        draw.circle(surf, (170, 240, 255), (wx, wy), max(2, h * 0.06))
    else:
        for k in range(6):
            a = k * math.tau / 6 + 0.4
            r = (phase - 0.92) * h * 3
            draw.circle(surf, (255, 224, 140), (wx + math.cos(a) * r, wy + math.sin(a) * r), max(1, h * 0.02))


INFO = GameInfo(
    id="spectre_hunter",
    title="Spectre Hunter",
    tagline="Run, jump and light up a haunted night.",
    description="Cross a haunted town, a graveyard, a manor, a clock tower and the deep vaults with a lantern blaster "
                "in hand. Tap to fire, hold to charge a piercing beam, collect the glowing motes the spectres leave behind, "
                "and light the lanterns along the way. Face a boss spectre at the end of every third stage, or run the "
                "Endless course as far as you can.",
    category="action",
    daily='Endless',
    entry="game:SpectreHunter",
    controls=[("Arrows / A D", "Run"), ("Up / W / X / K", "Jump, climb ladders"), ("Down / S", "Climb down, drop through"),
              ("Space / J / Z / Click", "Fire, hold to charge"), ("Esc / P", "Pause")],
    color=theme.AMBER,
    thumbnail=thumbnail,
    modes=["Story", "Endless"],
    score_label="Score",
    higher_is_better=True,
    music="spectre_hunter",
    order=60,
    replaces="GhostBusters",
    year_style="Run-and-gun platformer",
    achievements=[
        Achievement("first_light", "First light", "Banish your first spectre."),
        Achievement("piercing_light", "Piercing light", "Hit two spectres with a single charged beam."),
        Achievement("boss_banished", "Night boss down", "Defeat a boss spectre in Story."),
        Achievement("untouched", "Untouched", "Clear Story stage 3 or later without taking a hit."),
        Achievement("far_run", "Far run", "Run 400 m in Endless."),
    ],
)
