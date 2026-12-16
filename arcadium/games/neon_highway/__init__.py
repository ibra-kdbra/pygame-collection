"""Neon Highway: a pseudo-3D synthwave racer against the clock."""

import math
from pathlib import Path

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

_SKY_TOP, _SKY_MID, _SKY_HOR = (14, 6, 44), (104, 26, 118), (255, 108, 96)
_SUN_TOP, _SUN_BOT = (255, 238, 130), (255, 64, 156)


COVER = Path(__file__).resolve().parents[2] / "assets" / "covers" / "neon_highway.jpg"
_covers: dict = {}


def _cover(size):
    """The cover art, rendered by the engine from the game itself (``tools/neon_highway_shots.py --cover``),
    scaled once per size to cover it with room to pan; None when it is missing."""
    got = _covers.get(size)
    if got is None:
        if not COVER.exists():
            return None
        try:
            img = _covers.get("image")
            if img is None:
                img = _covers["image"] = pygame.image.load(str(COVER))
            w, h = size
            k = max(w / img.get_width(), h / img.get_height()) * 1.08
            got = pygame.transform.smoothscale(img, (int(img.get_width() * k) + 1, int(img.get_height() * k) + 1))
        except (pygame.error, OSError):
            return None
        _covers[size] = got
    return got


def thumbnail(surf, t):
    """The cover art drifting slowly, with lines of light streaming past; the drawn road if it is missing."""
    w, h = surf.get_size()
    art = _cover((w, h))
    if art is None:
        return _drawn(surf, t)
    room_x, room_y = art.get_width() - w, art.get_height() - h
    ox = room_x * (0.5 + 0.5 * math.sin(t * 0.18))
    oy = room_y * (0.5 + 0.3 * math.cos(t * 0.13))
    surf.blit(art, (-int(ox), -int(oy)))
    # speed lines from the vanishing point, a little above the middle
    vx, vy = w * 0.5, h * 0.44
    for i in range(14):
        a = i * 2.39996 + 0.4
        k = (t * 0.9 + i * 0.137) % 1.0
        r0, r1 = (0.15 + k * 0.9) * w, (0.15 + k * 0.9 + 0.05 + 0.12 * k) * w
        dx, dy = math.cos(a), math.sin(a) * 0.55
        shade = int(60 + 140 * k)
        pygame.draw.line(surf, (shade, shade, min(255, shade + 40)), (vx + dx * r0, vy + dy * r0),
                         (vx + dx * r1, vy + dy * r1), max(1, int(h * 0.004)))


def _drawn(surf, t):
    """Road streaming into a striped sun; stripes, posts and a car move with time."""
    w, h = surf.get_size()
    hz = int(h * 0.44)
    sky = draw.vgradient((w, hz + 2), _SKY_TOP, _SKY_HOR)
    surf.blit(sky, (0, 0))
    r = max(4, int(h * 0.27))
    cx = w * 0.5
    # striped sun
    sun = draw.cached(("nh_sun", r), lambda: _sun(r))
    surf.blit(sun, (cx - r, hz - r * 1.25))
    # ground
    surf.fill((30, 10, 56), (0, hz, w, h - hz))
    sway = math.sin(t * 0.6) * w * 0.07
    # skyline silhouettes
    base = (22, 8, 50)
    bw = max(3, w // 16)
    for i in range(18):
        bh = (int(i * 7919 % 11) + 3) * h * 0.012
        pygame.draw.rect(surf, base, (i * bw - bw * 0.6 - sway * 0.3, hz - bh, bw - 1, bh))
    # road with moving bands (perspective)
    near_w, far_w = w * 0.95, w * 0.04
    speed = t * 1.6
    bands = 9
    for i in range(bands, -1, -1):
        z0 = ((i - (speed % 1)) / bands)
        z1 = ((i + 1 - (speed % 1)) / bands)
        z0, z1 = max(0.0, z0), max(0.0, z1)
        y0 = hz + (h - hz) * z0 ** 1.8
        y1 = hz + (h - hz) * z1 ** 1.8
        if y1 <= y0:
            continue
        w0 = far_w + (near_w - far_w) * z0 ** 1.8
        w1 = far_w + (near_w - far_w) * z1 ** 1.8
        c0 = cx + sway * (1 - z0) ** 2
        c1 = cx + sway * (1 - z1) ** 2
        odd = (int(speed) + i) % 2
        pygame.draw.polygon(surf, (255, 72, 164) if odd else (236, 238, 255),
                            [(c0 - w0 * 0.58, y0), (c0 + w0 * 0.58, y0), (c1 + w1 * 0.58, y1), (c1 - w1 * 0.58, y1)])
        pygame.draw.polygon(surf, (50, 46, 80) if odd else (44, 40, 72),
                            [(c0 - w0 * 0.5, y0), (c0 + w0 * 0.5, y0), (c1 + w1 * 0.5, y1), (c1 - w1 * 0.5, y1)])
        if odd:
            lw0, lw1 = max(1.0, w0 * 0.02), max(1.0, w1 * 0.02)
            pygame.draw.polygon(surf, (214, 240, 255), [(c0 - lw0, y0), (c0 + lw0, y0), (c1 + lw1, y1), (c1 - lw1, y1)])
    # the car
    cw = w * 0.2
    carx, cary = cx + math.sin(t * 1.1) * w * 0.05, h * 0.9
    draw.glow(surf, (carx, cary), int(cw * 0.9), (255, 56, 160), 0.5)
    pygame.draw.rect(surf, (255, 56, 160), (carx - cw / 2, cary - cw * 0.32, cw, cw * 0.3), border_radius=max(1, int(cw * 0.1)))
    pygame.draw.rect(surf, (18, 22, 44), (carx - cw * 0.34, cary - cw * 0.5, cw * 0.68, cw * 0.22))
    pygame.draw.rect(surf, (80, 234, 255), (carx - cw * 0.46, cary - cw * 0.54, cw * 0.92, max(1, cw * 0.05)))
    for sx in (-1, 1):
        pygame.draw.rect(surf, (255, 40, 72), (carx + sx * cw * 0.3 - cw * 0.1, cary - cw * 0.25, cw * 0.2, cw * 0.07))


def _sun(r):
    s = pygame.Surface((r * 2, int(r * 1.3)), pygame.SRCALPHA)
    disc = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    for y in range(r * 2):
        k = y / (r * 2)
        disc.fill(tuple(int(_SUN_TOP[i] + (_SUN_BOT[i] - _SUN_TOP[i]) * k) for i in range(3)), (0, y, r * 2, 1))
    mask = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    pygame.draw.circle(mask, (255, 255, 255, 255), (r, r), r)
    disc.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    for k in range(4):
        disc.fill((0, 0, 0, 0), (0, int(r * (1.0 + k * 0.17)), r * 2, max(1, 1 + k * r // 12)))
    s.blit(disc, (0, 0))
    return s


INFO = GameInfo(
    id="neon_highway",
    title="Neon Highway",
    tagline="Race the clock through a synthwave sunset.",
    description="Drive an endless neon road of curves and hills, thread through traffic and hit each checkpoint "
                "before the clock runs out. Crashes cost seconds, bends need you to lift off, and every stage "
                "tightens the clock. Endless drops the timer: three crashes end the run, and chains of close "
                "passes multiply your score.",
    category="3d",
    post_fx={'bloom': 0.7, 'spread': 1.25, 'threshold': 0.62, 'saturation': 1.08, 'aberration': 0.4},
    daily='Endless',
    entry="game:NeonHighway",
    controls=[("Up / W", "Accelerate"), ("Down / S", "Brake"), ("Left / Right", "Steer"),
              ("C", "Toggle auto-throttle"), ("Hold mouse or touch", "Drive; move sideways to steer"),
              ("Esc / P", "Pause")],
    color=theme.PINK,
    thumbnail=thumbnail,
    modes=["Arcade", "Endless"],
    score_label="Score",
    format_mode_score=lambda v, mode: f"{v:.1f} km" if mode == "Arcade" else f"{int(v):,}",
    music="retro",
    order=20,
    year_style="Pseudo-3D arcade racer",
    achievements=[
        Achievement("first_gate", "Green light", "Pass your first checkpoint."),
        Achievement("slipstream", "Slipstream", "Make 3 close passes in a row."),
        Achievement("clean_stage", "Spotless stage", "Clear a stage in Arcade without a crash."),
        Achievement("three_stages", "Triple crown", "Clear 3 stages in Arcade."),
        Achievement("long_haul", "Long haul", "Drive 20 km in Endless."),
    ],
)
