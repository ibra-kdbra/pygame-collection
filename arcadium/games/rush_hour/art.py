"""Procedural art for Rush Hour: car sprites, the scrolling road tile and headlight cones.

Everything is drawn once (supersampled) and cached, so a frame only blits.
"""

from __future__ import annotations

import math
import random

import pygame

from ...gfx import draw, theme

LANES = 4
LANE_W = 96
ROAD_W = LANES * LANE_W
CX = 640
ROAD_L = CX - ROAD_W // 2
ROAD_R = ROAD_L + ROAD_W

TILE_PAD = 20          # the world tile is wider than the screen so a shake never shows an edge
TILE_W = 1280 + TILE_PAD * 2
TILE_H = 720

# kind: (width, height)
KINDS = {"sedan": (56, 100), "hatch": (52, 88), "van": (60, 124), "truck": (64, 172), "sport": (56, 100)}
CAR_PAD = 8

DAY = dict(grass=(30, 64, 58), grass_a=(26, 57, 52), grass_b=(38, 78, 65), tree=(22, 88, 68), tree_b=(34, 118, 86),
           tree_c=(72, 162, 112), road=(64, 68, 82), road_dark=(55, 59, 73), road_light=(72, 77, 92),
           shoulder=(88, 94, 112), line=(236, 238, 246), rail=(146, 154, 176), post=(255, 190, 90),
           sky_shadow=(10, 22, 24))
NIGHT = dict(grass=(8, 14, 20), grass_a=(6, 11, 17), grass_b=(11, 19, 26), tree=(9, 30, 32), tree_b=(13, 42, 44),
             tree_c=(22, 62, 60), road=(21, 23, 34), road_dark=(17, 19, 29), road_light=(27, 30, 43),
             shoulder=(30, 33, 48), line=(118, 126, 158), rail=(54, 60, 80), post=(255, 190, 90),
             sky_shadow=(0, 4, 6))

TRAFFIC_COLORS = [(196, 70, 84), (70, 122, 214), (210, 214, 224), (96, 104, 124), (64, 168, 150), (150, 98, 206),
                  (226, 128, 70), (60, 74, 120), (120, 170, 90)]


# --------------------------------------------------------------------------- cars


def car_sprite(kind: str, color, player: bool = False) -> pygame.Surface:
    return draw.cached(("rh_car", kind, tuple(color), player), lambda: _build_car(kind, tuple(color), player))


def car_rotated(kind: str, color, player: bool, angle: float) -> pygame.Surface:
    """Sprite rotated in 2 degree steps (cached) for lane-change tilt and crash spins."""
    q = int(round(angle / 2.0)) * 2
    if q == 0:
        return car_sprite(kind, color, player)
    return draw.cached(("rh_rot", kind, tuple(color), player, q),
                       lambda: pygame.transform.rotozoom(car_sprite(kind, color, player), q, 1.0))


def _build_car(kind, color, player):
    w, h = KINDS[kind]
    s = 3
    pad = CAR_PAD
    big = pygame.Surface(((w + pad * 2) * s, (h + pad * 2) * s), pygame.SRCALPHA)

    def rr(col, x, y, ww, hh, rad):
        r = pygame.Rect(round((pad + x) * s), round((pad + y) * s), round(ww * s), round(hh * s))
        pygame.draw.rect(big, col, r, border_radius=round(rad * s))

    def poly(col, pts):
        pygame.draw.polygon(big, col, [((pad + px) * s, (pad + py) * s) for px, py in pts])

    dark = theme.shade(color, 0.5)
    mid = theme.shade(color, 0.78)
    light = theme.mix(color, theme.WHITE, 0.22)
    glass = (22, 30, 48)
    glint = (92, 126, 168)
    tyre = (12, 14, 22)

    rr((0, 0, 0, 90), -3, 4, w + 6, h + 2, 16)          # soft contact shadow
    wheel_ys = {"sedan": (14, h - 34), "hatch": (12, h - 30), "van": (14, h - 36), "truck": (8, h - 58, h - 34),
                "sport": (14, h - 34)}[kind]
    for wy in wheel_ys:
        rr(tyre, -2, wy, 6, 20, 3)
        rr(tyre, w - 4, wy, 6, 20, 3)

    if kind == "truck":
        cab = color
        rr(dark, 0, 0, w, 48, 12)
        rr(cab, 2, 2, w - 4, 44, 10)
        rr(light, 7, 4, w - 14, 10, 5)                   # hood highlight
        poly(glass, [(8, 16), (w - 8, 16), (w - 10, 31), (10, 31)])
        poly(glint, [(12, 18), (19, 18), (16, 29), (12, 29)])
        rr((18, 20, 30), 4, 45, w - 8, 6, 2)             # coupling gap
        box = (206, 212, 224)
        rr(theme.shade(box, 0.62), 0, 49, w, h - 49, 6)
        rr(box, 2, 51, w - 4, h - 55, 5)
        for ry in range(62, h - 14, 22):                 # roof ribs
            rr(theme.shade(box, 0.82), 4, ry, w - 8, 3, 1.5)
        rr(theme.shade(box, 1.12), 6, 54, w - 12, 5, 2)
    elif kind == "van":
        rr(dark, 0, 0, w, h, 13)
        rr(color, 2, 2, w - 4, h - 4, 11)
        rr(light, 7, 4, w - 14, 12, 5)
        poly(glass, [(7, 19), (w - 7, 19), (w - 10, 36), (10, 36)])
        poly(glint, [(11, 21), (18, 21), (15, 34), (11, 34)])
        rr(theme.mix(color, theme.WHITE, 0.12), 6, 40, w - 12, h - 48, 6)
        for ry in range(52, h - 16, 20):
            rr(mid, 8, ry, w - 16, 3, 1.5)
    else:
        sport = kind == "sport"
        rr(dark, 0, 0, w, h, 15 if sport else 14)
        rr(color, 2, 2, w - 4, h - 4, 13 if sport else 12)
        hood_h = 26 if kind != "hatch" else 22
        rr(light, 7, 4, w - 14, hood_h, 8)
        top = hood_h + 6
        poly(glass, [(8, top), (w - 8, top), (w - 11, top + 17), (11, top + 17)])
        poly(glint, [(12, top + 2), (20, top + 2), (17, top + 15), (13, top + 15)])
        roof_h = 24 if kind == "sedan" or sport else 26
        rr(theme.mix(color, theme.WHITE, 0.1), 10, top + 16, w - 20, roof_h, 6)
        rear_top = top + 16 + roof_h - 2
        rear_len = 12 if kind != "hatch" else 9
        poly(glass, [(11, rear_top), (w - 11, rear_top), (w - 8, rear_top + rear_len), (8, rear_top + rear_len)])
        if sport:
            rr((30, 34, 52), w / 2 - 7, 3, 4, h - 20, 2)   # twin stripes
            rr((30, 34, 52), w / 2 + 3, 3, 4, h - 20, 2)
            rr((24, 26, 40), 3, h - 15, w - 6, 5, 2)         # spoiler
        rr(dark, -3, top + 4, 5, 7, 2)                      # mirrors
        rr(dark, w - 2, top + 4, 5, 7, 2)

    # lights: pale head lamps at the front, red tail lamps at the back
    lamp_w = 12 if kind != "truck" else 13
    rr((255, 246, 206), 5, 2, lamp_w, 6, 3)
    rr((255, 246, 206), w - 5 - lamp_w, 2, lamp_w, 6, 3)
    rr((255, 58, 70), 4, h - 9, 14, 5, 2)
    rr((255, 58, 70), w - 18, h - 9, 14, 5, 2)
    rr((255, 150, 150), 6, h - 8, 6, 2, 1)
    rr((255, 150, 150), w - 12, h - 8, 6, 2, 1)
    return pygame.transform.smoothscale(big, (w + pad * 2, h + pad * 2))


def cone_surface(width: int, length: int, strength: float) -> pygame.Surface:
    """Soft headlight cone (additive). Apex at the bottom centre, widening upwards."""
    def make():
        s = pygame.Surface((width, length))
        for y in range(length):
            t = y / length                       # 0 = far end, 1 = at the car
            half = width * 0.5 * (0.22 + 0.78 * (1 - t))
            k = (t ** 0.7) * strength
            c = (int(255 * k), int(238 * k), int(180 * k))
            pygame.draw.line(s, c, (width / 2 - half, y), (width / 2 + half, y))
        return pygame.transform.gaussian_blur(s, 5)
    return draw.cached(("rh_cone", width, length, round(strength, 2)), make)


# --------------------------------------------------------------------------- world tile


def world_tile(night: bool) -> pygame.Surface:
    return draw.cached(("rh_world", night), lambda: _build_world(night))


def _tree(surf, x, y, r, pal, rnd):
    for dy in (0, -TILE_H, TILE_H):
        yy = y + dy
        if yy + r + 8 < 0 or yy - r > TILE_H:
            continue
        pygame.draw.circle(surf, pal["sky_shadow"], (x + 5, yy + 7), r)
        pygame.draw.circle(surf, pal["tree"], (x, yy), r)
        for _ in range(3):
            a = rnd.uniform(0, math.tau)
            d = r * rnd.uniform(0.15, 0.5)
            pygame.draw.circle(surf, pal["tree_b"], (x + math.cos(a) * d, yy + math.sin(a) * d - 2), r * 0.55)
        pygame.draw.circle(surf, pal["tree_c"], (x - r * 0.25, yy - r * 0.3), max(2, r * 0.28))


def _build_world(night: bool) -> pygame.Surface:
    rnd = random.Random(23 if night else 21)
    pal = NIGHT if night else DAY
    P = TILE_PAD
    surf = pygame.Surface((TILE_W, TILE_H))
    surf.fill(pal["grass"])
    # mottled ground
    patch = pygame.Surface((TILE_W, TILE_H), pygame.SRCALPHA)
    for _ in range(90):
        x, y = rnd.uniform(0, TILE_W), rnd.uniform(0, TILE_H)
        r = rnd.uniform(30, 90)
        col = pal["grass_a"] if rnd.random() < 0.5 else pal["grass_b"]
        for dy in (0, -TILE_H, TILE_H):
            pygame.draw.ellipse(patch, (*col, 120), (x - r, y + dy - r * 0.6, r * 2, r * 1.2))
    surf.blit(patch, (0, 0))
    for _ in range(420):
        x, y = rnd.randrange(TILE_W), rnd.randrange(TILE_H)
        c = pal["grass_b"] if rnd.random() < 0.6 else pal["grass_a"]
        surf.fill(c, (x, y, 2, 3))

    # trees on both sides, kept away from the carriageway
    placed = []
    for _ in range(420):
        x = rnd.uniform(0, 1280)
        if ROAD_L - 70 < x < ROAD_R + 70:
            continue
        y = rnd.uniform(0, TILE_H)
        r = rnd.uniform(13, 26)
        if any(math.hypot(x - px, min(abs(y - py), TILE_H - abs(y - py))) < r + pr + 6 for px, py, pr in placed):
            continue
        placed.append((x, y, r))
        if len(placed) >= 46:
            break
    for x, y, r in sorted(placed, key=lambda p: p[2]):
        _tree(surf, x + P, y, int(r), pal, rnd)

    # carriageway
    sh = 22
    pygame.draw.rect(surf, pal["shoulder"], (ROAD_L - sh + P, 0, ROAD_W + sh * 2, TILE_H))
    pygame.draw.rect(surf, pal["road"], (ROAD_L + P, 0, ROAD_W, TILE_H))
    # worn tyre tracks and speckles for texture
    track = pygame.Surface((TILE_W, TILE_H), pygame.SRCALPHA)
    for lane in range(LANES):
        cx = ROAD_L + lane * LANE_W + LANE_W // 2 + P
        for off in (-21, 21):
            pygame.draw.rect(track, (*pal["road_dark"], 150), (cx + off - 8, 0, 16, TILE_H), border_radius=8)
    surf.blit(track, (0, 0))
    for _ in range(900):
        x = rnd.randrange(ROAD_L + P, ROAD_R + P)
        y = rnd.randrange(TILE_H)
        c = pal["road_light"] if rnd.random() < 0.5 else pal["road_dark"]
        surf.fill(c, (x, y, rnd.choice((1, 2, 2, 3)), rnd.choice((1, 2))))
    for _ in range(9):                                      # hairline cracks
        x, y = rnd.randrange(ROAD_L + 8 + P, ROAD_R - 8 + P), rnd.randrange(40, TILE_H - 60)
        pts = [(x, y)]
        for _k in range(4):
            x += rnd.randint(-9, 9)
            y += rnd.randint(8, 18)
            pts.append((x, y))
        pygame.draw.lines(surf, pal["road_dark"], False, pts, 1)
    # lane markings: 80 px period divides the tile height, so scrolling wraps cleanly
    for k in range(1, LANES):
        x = ROAD_L + k * LANE_W + P
        for y in range(0, TILE_H, 80):
            pygame.draw.rect(surf, pal["line"], (x - 2, y + 8, 4, 44), border_radius=2)
    for x in (ROAD_L + 7 + P, ROAD_R - 11 + P):
        pygame.draw.rect(surf, pal["line"], (x, 0, 4, TILE_H))
    # rumble stripes on the shoulders
    for y in range(0, TILE_H, 40):
        pygame.draw.rect(surf, theme.mix(pal["shoulder"], pal["line"], 0.3), (ROAD_L - sh + P, y, 5, 20))
        pygame.draw.rect(surf, theme.mix(pal["shoulder"], pal["line"], 0.3), (ROAD_R + sh - 5 + P, y, 5, 20))
    # guard rails with reflector posts
    for x in (ROAD_L - sh - 8 + P, ROAD_R + sh + 4 + P):
        pygame.draw.rect(surf, pal["sky_shadow"], (x + 2, 0, 5, TILE_H))
        pygame.draw.rect(surf, pal["rail"], (x, 0, 4, TILE_H))
        for y in range(0, TILE_H, 60):
            pygame.draw.rect(surf, theme.shade(pal["rail"], 0.7), (x - 2, y + 20, 8, 5), border_radius=2)
            pygame.draw.circle(surf, pal["post"], (x + 2, y + 22), 2)
    if night:
        for x, side in ((ROAD_L - sh - 26 + P, 1), (ROAD_R + sh + 26 + P, -1)):    # lamp posts
            for ly in (60, 420):
                pygame.draw.line(surf, (44, 48, 66), (x, ly), (x + side * 18, ly), 3)
                pygame.draw.circle(surf, (40, 44, 60), (x, ly), 6)
                pygame.draw.circle(surf, (255, 226, 160), (x + side * 18, ly), 4)
    return surf


# --------------------------------------------------------------------------- small helpers


def coin_sprite(r: int = 13) -> pygame.Surface:
    def make():
        s = pygame.Surface((r * 2 + 6, r * 2 + 6), pygame.SRCALPHA)
        c = (r + 3, r + 3)
        pygame.draw.circle(s, (120, 70, 10), (c[0], c[1] + 2), r)
        pygame.draw.circle(s, theme.AMBER, c, r)
        pygame.draw.circle(s, theme.shade(theme.AMBER, 1.5), c, r - 3, 2)
        pygame.draw.circle(s, theme.mix(theme.AMBER, (120, 70, 10), 0.35), c, r - 6)
        pygame.draw.line(s, (255, 244, 200), (c[0] - 2, c[1] - 4), (c[0] - 2, c[1] + 4), 2)
        return s
    return draw.cached(("rh_coin", r), make)
