"""Pulse Runner: a rhythm auto-runner where every obstacle sits on a beat of the music."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo


def thumbnail(surf, t):
    """A cube hopping spikes to a pulsing beat, scaled to any thumbnail size."""
    w, h = surf.get_size()
    surf.blit(draw.vgradient((w, h), (16, 20, 52), (70, 30, 96)), (0, 0))
    u = min(w / 16, h / 10)
    bpm = 120.0
    beat = t * bpm / 60.0
    pulse = math.exp(-(beat % 1.0) * 4.0)
    ground = h * 0.74
    # sun with a halo that breathes on the beat
    draw.glow(surf, (w * 0.72, h * 0.34), int(u * (4.2 + 0.7 * pulse)), (255, 160, 120), 0.35 + 0.3 * pulse)
    pygame.draw.circle(surf, (255, 190, 140), (w * 0.72, h * 0.34), max(2, u * 1.1))
    # skyline
    for i in range(8):
        bw = w / 8
        bh = h * (0.18 + 0.12 * ((i * 5) % 4) / 3)
        pygame.draw.rect(surf, (30, 26, 70), (i * bw + 2, ground - bh, bw - 3, bh))
    pygame.draw.rect(surf, (12, 14, 34), (0, ground, w, h - ground))
    edge = max(2, int(u * 0.18 * (1 + pulse)))
    pygame.draw.line(surf, (90, 230, 255), (0, ground), (w, ground), edge)
    # scrolling beat ticks and spikes: one spike per two beats, the cube jumps each time
    speed = u * 3.0
    spacing = u * 4.0
    off = (t * speed) % spacing
    for i in range(-1, int(w / spacing) + 2):
        x = i * spacing - off + w * 0.2
        pygame.draw.line(surf, (60, 110, 150), (x, ground), (x, ground + u * 0.5), max(1, int(u * 0.12)))
        sx = x + spacing * 0.5
        s = u * 0.9
        pygame.draw.polygon(surf, (24, 40, 70), [(sx - s * 0.5, ground), (sx, ground - s), (sx + s * 0.5, ground)])
        pygame.draw.polygon(surf, (255, 120, 190), [(sx - s * 0.5, ground), (sx, ground - s), (sx + s * 0.5, ground)],
                            max(1, int(u * 0.14)))
    # cube: jump arc over each approaching spike
    cx = w * 0.2
    ph = (t * speed / spacing) % 1.0
    jump = max(0.0, math.sin(min(1.0, max(0.0, (ph - 0.28) / 0.44)) * math.pi))
    cy = ground - u * 0.5 - jump * u * 2.3
    size = u * 1.0
    ang = -90 * min(1.0, max(0.0, (ph - 0.28) / 0.44))
    body = pygame.Surface((int(size * 3), int(size * 3)), pygame.SRCALPHA)
    c = body.get_rect().center
    r = pygame.Rect(0, 0, size, size)
    r.center = c
    pygame.draw.rect(body, (40, 90, 120), r, border_radius=max(1, int(size * 0.18)))
    pygame.draw.rect(body, (255, 255, 255), r, max(1, int(size * 0.1)), border_radius=max(1, int(size * 0.18)))
    body = pygame.transform.rotate(body, ang)
    surf.blit(body, body.get_rect(center=(cx, cy)))
    draw.glow(surf, (cx, cy), int(u * 1.8), (90, 230, 255), 0.3 + 0.2 * pulse)


INFO = GameInfo(
    id="pulse_runner",
    title="Pulse Runner",
    tagline="Every obstacle lands on the beat.",
    description="A neon auto-runner locked to its own soundtrack. Jump spikes and gaps, slide under laser gates, ride pads "
                "and flip gravity across five levels from 110 to 160 BPM. Practice mode adds checkpoints.",
    category="arcade",
    post_fx={'bloom': 0.95, 'spread': 1.3},
    entry="game:PulseRunner",
    controls=[("Space / Up / Click", "Jump (hold = higher)"), ("Down / Hold SLIDE", "Slide, or fall faster"),
              ("Swipe down", "Slide on touch"), ("R", "Restart the attempt"), ("C / X", "Practice: add / remove a checkpoint"),
              ("Esc / P", "Pause")],
    color=theme.PINK,
    thumbnail=thumbnail,
    modes=["Normal", "Practice"],
    score_label="Points",
    music=None,
    order=22,
    year_style="Rhythm runner",
    achievements=[
        Achievement("on_the_beat", "On the beat", "Land a perfect hit on the beat."),
        Achievement("halfway", "Halfway there", "Reach 50% of any level in Normal."),
        Achievement("level_clear", "Beat the beat", "Clear any level in Normal."),
        Achievement("no_crash", "Clean run", "Clear a level in Normal without crashing."),
        Achievement("all_clear", "Full playlist", "Clear all five levels in Normal."),
    ],
)
