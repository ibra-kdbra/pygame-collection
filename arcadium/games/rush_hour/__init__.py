"""Rush Hour: weave through highway traffic, honk the car ahead aside and chase close overtakes."""

import math

import pygame

from ...gfx import draw, theme
from ..base import Achievement, GameInfo

_TRAFFIC = [(196, 70, 84), (70, 122, 214), (210, 214, 224), (64, 168, 150)]


def _mini_car(surf, cx, cy, w, h, color, player=False):
    body = pygame.Rect(0, 0, w, h)
    body.center = (round(cx), round(cy))
    rad = max(2, int(w * 0.28))
    pygame.draw.rect(surf, theme.shade(color, 0.55), body, border_radius=rad)
    inner = body.inflate(-max(2, w // 7), -max(2, w // 7))
    pygame.draw.rect(surf, color, inner, border_radius=max(2, rad - 1))
    glass = (22, 30, 48)
    ww = max(2, int(w * 0.66))
    pygame.draw.rect(surf, glass, (body.centerx - ww // 2, body.y + h * 0.27, ww, max(2, h * 0.17)), border_radius=2)
    pygame.draw.rect(surf, glass, (body.centerx - ww // 2 + 1, body.y + h * 0.64, ww - 2, max(2, h * 0.12)),
                     border_radius=2)
    if player:
        pygame.draw.rect(surf, (30, 34, 52), (body.centerx - 1, body.y + 2, max(2, w // 8), h - 5))
    lw = max(2, w // 4)
    pygame.draw.rect(surf, (255, 244, 200), (body.x + 2, body.y + 1, lw, max(1, h // 22 + 1)))
    pygame.draw.rect(surf, (255, 244, 200), (body.right - 2 - lw, body.y + 1, lw, max(1, h // 22 + 1)))
    pygame.draw.rect(surf, (255, 64, 76), (body.x + 2, body.bottom - max(2, h // 18) - 1, lw, max(2, h // 18)))
    pygame.draw.rect(surf, (255, 64, 76), (body.right - 2 - lw, body.bottom - max(2, h // 18) - 1, lw, max(2, h // 18)))


def thumbnail(surf, t):
    w, h = surf.get_size()
    surf.fill((30, 64, 58))
    lane_w = min(w * 0.17, h * 0.3)
    road_w = lane_w * 4
    x0 = w / 2 - road_w / 2
    pygame.draw.rect(surf, (88, 94, 112), (x0 - lane_w * 0.18, 0, road_w + lane_w * 0.36, h))
    pygame.draw.rect(surf, (64, 68, 82), (x0, 0, road_w, h))
    # grass blobs scroll to give a sense of speed
    off = (t * h * 0.9) % h
    for i in range(5):
        y = (i * h / 5 + off) % h
        pygame.draw.circle(surf, (34, 110, 80), (x0 - lane_w * 0.7 - (i % 2) * lane_w * 0.3, y), max(2, lane_w * 0.22))
        pygame.draw.circle(surf, (34, 110, 80), (x0 + road_w + lane_w * 0.7 + (i % 3) * lane_w * 0.2, (y + h * 0.3) % h),
                           max(2, lane_w * 0.2))
    period = h / 4
    for k in range(1, 4):
        x = x0 + k * lane_w
        for j in range(-1, 6):
            y = j * period + (t * h * 0.9) % period
            pygame.draw.rect(surf, (236, 238, 246), (x - max(1, h / 90), y, max(1, h / 45), period * 0.45))
    for edge in (x0 + 2, x0 + road_w - 2 - max(1, h / 60)):
        pygame.draw.rect(surf, (236, 238, 246), (edge, 0, max(1, h / 60), h))
    ch = lane_w * 1.7
    cw = lane_w * 0.58
    lane_cx = [x0 + lane_w * (i + 0.5) for i in range(4)]
    cars = [(0, 0.0, 0), (1, 0.45, 1), (3, 0.2, 2), (2, 0.78, 3)]
    for lane, phase, ci in cars:
        y = ((t * 0.28 + phase) % 1.35) * (h + ch * 2) - ch
        _mini_car(surf, lane_cx[lane], y, cw, ch, _TRAFFIC[ci])
    # the player weaves between lanes 1 and 2
    k = 0.5 - 0.5 * math.cos(t * 1.3)
    px = lane_cx[1] + (lane_cx[2] - lane_cx[1]) * k
    _mini_car(surf, px, h * 0.76, cw, ch, theme.AMBER, True)
    draw.glow(surf, (px, h * 0.76 - ch * 0.62), int(lane_w * 1.1), (255, 240, 190), 0.35)


INFO = GameInfo(
    id="rush_hour",
    title="Rush Hour",
    tagline="Weave through traffic. Honk to clear.",
    description="Race down a busy four-lane highway, dodging slow cars that sometimes swerve without warning. Change "
                "lanes, squeeze past traffic for close-overtake bonuses, collect coins and hit the horn to push the "
                "car ahead aside. Drive by day or by headlight at night.",
    category="arcade",
    daily=True,
    entry="game:RushHour",
    controls=[("Left / Right  (A / D)", "Change lane"), ("Up / Down  (W / S)", "Gas and brake"),
              ("Space", "Honk the car ahead"), ("Click / tap road", "Steer, buttons for the rest"),
              ("Esc / P", "Pause")],
    color=theme.AMBER,
    thumbnail=thumbnail,
    modes=["Day", "Night"],
    score_label="Score",
    music="rush_hour",
    order=20,
    replaces="Car Racing 2d",
    year_style="Top-down traffic dodger",
    achievements=[
        Achievement("first_coin", "Pocket change", "Collect a coin."),
        Achievement("move_it", "Move it", "Honk and push the car ahead out of your lane."),
        Achievement("near_five", "Needle threader", "Make 5 near misses in one run."),
        Achievement("night_1500", "Night owl", "Score 1500 in Night."),
    ],
)
