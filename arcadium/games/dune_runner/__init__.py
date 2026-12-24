"""Dune Runner: an endless desert dash for a scarf-wearing fox."""

import math

import pygame

from ...gfx import covers, draw, theme
from ..base import Achievement, GameInfo
from . import art

COVER = covers.path("dune_runner")


def thumbnail(surf, t):
    """The cover art drifting slowly; the drawing below if it is missing
    (``tools/dune_runner_shots.py --cover`` renders it)."""
    art_ = covers.scaled(COVER, surf.get_size())
    if art_ is None:
        return _drawn(surf, t)
    covers.drift(surf, art_, t)


def _drawn(surf, t):
    """Hand-drawn preview: a dusk sky, dunes and the fox hopping a spire."""
    w, h = surf.get_size()
    ground = int(h * 0.76)
    surf.blit(draw.vgradient((w, h), (60, 44, 120), (255, 130, 96)), (0, 0))
    # sun and dunes
    sx, sy, sr = w * 0.72, ground - h * 0.22, max(4, h * 0.12)
    draw.glow(surf, (sx, sy), int(sr * 3.4), (255, 190, 110), 0.5)
    draw.circle(surf, (255, 226, 160), (sx, sy), sr)
    ridge = []
    for x in range(0, w + 4, 4):
        ridge.append((x, ground - h * (0.12 + 0.08 * math.sin(x / w * 5 + t * 0.12) + 0.04 * math.sin(x / w * 13))))
    pygame.draw.polygon(surf, (150, 66, 110), ridge + [(w, ground), (0, ground)])
    pygame.draw.rect(surf, (226, 170, 110), (0, ground, w, h - ground))
    pygame.draw.rect(surf, (255, 214, 150), (0, ground, w, max(1, h // 60)))
    scroll = t * w * 0.42
    for k in range(0, 6):                         # pebbles streaming past
        x = (w - (scroll * 1.0 + k * w * 0.23) % (w * 1.1))
        surf.fill((184, 128, 84), (int(x), ground + int(h * (0.06 + 0.04 * (k % 3))), max(1, w // 40), max(1, h // 80)))
    # one spire that the fox hops over
    period = w * 1.05
    ox = w * 1.05 - scroll % period
    spire = art.obstacle("spire_s" if int(scroll / period) % 2 == 0 else "cactus_s")
    sh = max(8, int(h * 0.28))
    sprite = pygame.transform.smoothscale(spire, (max(4, int(spire.get_width() * sh / spire.get_height())), sh))
    surf.blit(sprite, (int(ox - sprite.get_width() / 2), ground - sh + 1))
    fx = w * 0.28
    fh = max(12, int(h * 0.46))
    jw = w * 0.2
    dx = ox - fx
    air = math.sin(math.pi * (jw - dx) / (2 * jw)) if abs(dx) < jw else 0.0
    fox = art.fox_scaled("jump" if air > 0.02 else "run", int(t * 12), fh)
    feet = ground + 2 - air * h * 0.3
    surf.blit(fox, fox.get_rect(midbottom=(int(fx), int(feet + fh * 0.04))))


INFO = GameInfo(
    id="dune_runner",
    title="Dune Runner",
    tagline="Sprint a fox across the endless dunes.",
    description="Run, jump and duck as a scarf-wearing fox through an endless desert. Hop spires and cacti, duck under "
                "high blue drones, jump amber skimmers and race the sunset into a starry night. After a couple of "
                "minutes the pace keeps climbing and the dunes throw drone pairs, quick double hops and sinkholes at "
                "you. Some say typing certain words mid-run does something strange.",
    category="arcade",
    post_fx={'bloom': 0.25, 'threshold': 0.92, 'white': 0.05, 'vignette': 0.15},
    daily=True,
    entry="game:DuneRunner",
    controls=[("Space / Up / W", "Jump (hold to go higher and farther)"),
              ("Down / S", "Duck, or drop fast in the air"),
              ("Tap / hold below", "Jump / duck (mouse, touch)"),
              ("Type a code", "IMMORTAL · NIGHTFALL · AUTOPILOT · TURBO"),
              ("Esc / P", "Pause")],
    color=theme.ORANGE,
    thumbnail=thumbnail,
    score_label="Distance",
    music="dune_runner",
    order=50,
    replaces="Dino",
    year_style="Endless runner",
    achievements=[
        Achievement("first_dodge", "Fleet foot", "Get past your first obstacle."),
        Achievement("drone_duck", "Low flyer", "Duck under a high drone without jumping."),
        Achievement("night_run", "Into the dark", "Stay alive until the sky turns to night."),
        Achievement("distance_3000", "Dune marathon", "Reach a distance of 3000 in one run."),
        Achievement("secret_word", "Sand whisperer", "Type one of the hidden words mid-run.", secret=True),
    ],
)
