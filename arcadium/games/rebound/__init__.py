"""Rebound: roll, bounce and spring a glossy rubber ball through ring-gated levels."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

SKY_TOP = (70, 156, 236)
SKY_BOT = (186, 228, 246)
GRASS = (104, 208, 82)
DIRT = (150, 100, 66)
BALL = (232, 54, 66)
GOLD = (255, 196, 64)


def _bake(w, h):
    """Static scenery for the thumbnail, drawn once per size."""
    u = h / 112
    s = draw.vgradient((w, h), SKY_TOP, SKY_BOT).copy()
    draw.glow(s, (w * 0.82, h * 0.2), int(60 * u) + 6, (255, 250, 210), 0.5)
    ground = int(h * 0.76)
    for base, amp, col, k in ((0.62, 0.10, (110, 178, 214), 1.0), (0.7, 0.07, (92, 186, 142), 2.0)):
        pts = [(x, h * base - math.sin(x / w * math.tau * k + k) * h * amp - math.sin(x / w * math.tau * 2 * k) * h * amp * 0.4)
               for x in range(0, w + 6, 6)]
        pygame.draw.polygon(s, col, pts + [(w, h), (0, h)])
    pygame.draw.rect(s, DIRT, (0, ground, w, h - ground))
    pygame.draw.rect(s, GRASS, (0, ground, w, max(2, int(5 * u))))
    pygame.draw.rect(s, (34, 28, 46), (0, ground, w, 1))
    # a raised block, a ledge and a patch of spikes to hop over
    bw = max(4, int(14 * u))
    pygame.draw.rect(s, DIRT, (int(w * 0.66), ground - bw, bw, bw))
    pygame.draw.rect(s, GRASS, (int(w * 0.66), ground - bw, bw, max(2, int(3 * u))))
    ly = int(h * 0.34)
    pygame.draw.rect(s, (190, 132, 78), (int(w * 0.28), ly, int(w * 0.2), max(2, int(4 * u))), border_radius=2)
    sp = max(3, int(6 * u))
    for i in range(3):
        x = int(w * 0.43) + i * sp * 2
        pygame.draw.polygon(s, (200, 208, 228), [(x, ground), (x + sp, ground), (x + sp / 2, ground - sp * 1.7)])
        pygame.draw.polygon(s, (255, 96, 96), [(x + sp * 0.3, ground - sp * 1.1), (x + sp * 0.7, ground - sp * 1.1),
                                                (x + sp / 2, ground - sp * 1.7)])
    return s


def thumbnail(surf, t):
    w, h = surf.get_size()
    u = h / 112
    surf.blit(draw.cached(("rebound-thumb", w, h), lambda: _bake(w, h)), (0, 0))
    ground = h * 0.76
    for i, (sp, y, r) in enumerate(((6, 0.14, 9), (4, 0.3, 7), (8, 0.22, 6))):
        x = (t * sp * u + i * w * 0.4) % (w + 60 * u) - 30 * u
        rr = max(2, r * u)
        pygame.draw.circle(surf, (250, 252, 255), (x, y * h), rr)
        pygame.draw.circle(surf, (250, 252, 255), (x + rr * 1.1, y * h + rr * 0.2), rr * 0.8)
        pygame.draw.circle(surf, (250, 252, 255), (x - rr * 1.0, y * h + rr * 0.3), rr * 0.7)
    # a ring turning and a gem floating over the ledge
    rr = max(3, 10 * u)
    rx = w * 0.38
    ry = h * 0.2 + math.sin(t * 2) * 2 * u
    wd = max(1.0, abs(math.cos(t * 2.6)) * rr)
    pygame.draw.ellipse(surf, GOLD, (rx - wd, ry - rr, wd * 2, rr * 2), max(1, int(2.5 * u)))
    gx, gy = w * 0.8, h * 0.5 + math.sin(t * 2.4) * 2 * u
    gs = max(3, 6 * u)
    pygame.draw.polygon(surf, (82, 214, 255), [(gx - gs, gy), (gx - gs * 0.5, gy - gs), (gx + gs * 0.5, gy - gs), (gx + gs, gy),
                                               (gx, gy + gs * 1.2)])
    # the ball hops back and forth, squashing as it lands
    r = max(3.0, 9 * u)
    pos = t * 0.22
    tri = abs((pos % 2) - 1)
    bx = w * (0.12 + 0.74 * tri)
    hop = abs(math.sin(t * 3.1))
    lift = hop * h * 0.36
    squash = max(0.0, 0.16 - hop) / 0.16
    by = ground - r - lift
    if squash > 0:
        rw, rh = r * (1 + 0.3 * squash), r * (1 - 0.3 * squash)
        by = ground - rh
        pygame.draw.ellipse(surf, BALL, (bx - rw, by - rh, rw * 2, rh * 2))
        pygame.draw.ellipse(surf, (120, 20, 40), (bx - rw, by - rh, rw * 2, rh * 2), 1)
    else:
        sh = max(2, int(r * 1.2 * (1 - lift / (h * 0.5))))
        pygame.draw.ellipse(surf, (60, 90, 50), (bx - sh, ground - 1, sh * 2, 3))
        draw.circle(surf, BALL, (bx, by), r)
        draw.circle(surf, (120, 20, 40), (bx, by), r, 1)
    pygame.draw.circle(surf, (255, 255, 255), (bx - r * 0.35, by - r * 0.4), max(1, r * 0.22))


INFO = GameInfo(
    id="rebound",
    title="Rebound",
    tagline="Roll, bounce and spring through ring-gated levels.",
    description="Steer a glossy rubber ball through ten handmade levels of ledges, springs, spikes, rolling mines and "
                "water. Collect every ring to open the exit gate, grab gems for points and hold jump as you land to "
                "bounce higher. Build your own levels in the editor and play them any time.",
    category="action",
    entry="game:Rebound",
    controls=[("Left / Right  (A / D)", "Roll the ball"), ("Up / W / Space", "Jump. Hold as you land to bounce higher"),
              ("Down / S", "Fall faster, drop through ledges, dive in water"),
              ("Hold mouse / Touch pads", "Roll toward the cursor, aim above the ball to jump"),
              ("Esc / P", "Pause"), ("Backspace", "Back to level select")],
    color=theme.RED,
    thumbnail=thumbnail,
    modes=["Campaign", "Create", "My Levels"],
    score_label="Score",
    music="rebound",
    order=40,
    replaces="Bounce",
    year_style="Rubber-ball platformer with level editor",
    achievements=[
        Achievement("gate_open", "Gate keeper", "Collect every ring to open an exit gate in Campaign."),
        Achievement("every_gem", "Every gem", "Clear a Campaign level after collecting every gem."),
        Achievement("no_deaths", "Steady roll", "Clear Campaign level 4 or later without losing a life."),
        Achievement("campaign_done", "Full circle", "Clear all ten Campaign levels."),
        Achievement("home_grown", "Built to bounce", "Clear a level you built yourself."),
    ],
)
