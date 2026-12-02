"""Procedural art for Flutter: the lantern moth, pillars, hills and clouds.

Sprites are drawn once (at 3x and scaled down for smooth edges) and cached.
"""

from __future__ import annotations

import math
import random

import pygame

from ...gfx import draw

FRAMES = 8          # wing animation frames
SS = 3              # supersampling factor
MOTH_W, MOTH_H = 120, 100

PW = 84             # pillar width
CAP_W, CAP_H = 104, 32


def _wing(size, pivot, length, width, angle_deg, fill, edge, spot=None):
    """One wing as an elliptical leaf starting at ``pivot``."""
    s = pygame.Surface(size, pygame.SRCALPHA)
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    pts = []
    for i in range(28):
        t = i / 28 * math.tau
        lx = length / 2 * (1 + math.cos(t))
        ly = width / 2 * math.sin(t) * (1.0 - 0.25 * math.cos(t))
        pts.append((pivot[0] + lx * ca - ly * sa, pivot[1] + lx * sa + ly * ca))
    pygame.draw.polygon(s, fill, pts)
    pygame.draw.polygon(s, edge, pts, max(2, SS))
    for k in (-0.45, 0.0, 0.45):       # veins
        b = a + k * 0.5
        pygame.draw.line(s, (*edge[:3], 120), pivot, (pivot[0] + math.cos(b) * length * 0.82,
                                                       pivot[1] + math.sin(b) * length * 0.82), SS)
    if spot:
        c = (pivot[0] + ca * length * 0.62, pivot[1] + sa * length * 0.62)
        pygame.draw.circle(s, (255, 150, 110, 215), c, width * 0.26)
        pygame.draw.circle(s, (90, 50, 110, 235), c, width * 0.11)
    return s


def _moth_frame(i: int) -> pygame.Surface:
    w, h = MOTH_W * SS, MOTH_H * SS
    s = pygame.Surface((w, h), pygame.SRCALPHA)

    def P(x, y):
        return (x * SS, y * SS)

    phase = i / FRAMES * math.tau
    base = 192 + 66 * math.cos(phase)       # 126 (down) .. 258 (up)
    # far wings
    s.blit(_wing((w, h), P(55, 45), 46 * SS, 24 * SS, base + 14, (255, 220, 205, 130), (255, 240, 235, 170)), (0, 0))
    s.blit(_wing((w, h), P(55, 50), 32 * SS, 17 * SS, 214 + (base - 192) * 0.7 + 14, (255, 190, 160, 120),
                 (255, 230, 210, 150)), (0, 0))
    # lantern body: stacked ellipses make a cheap gradient
    for k, col in enumerate(((255, 140, 66), (255, 176, 92), (255, 210, 130), (255, 238, 180))):
        inset = k * 3
        pygame.draw.ellipse(s, col, (*P(44 + inset, 36 + inset * 0.9), (26 - inset * 2) * SS, (34 - inset * 1.8) * SS))
    for y in (45, 53, 61):                # paper ribs
        pygame.draw.arc(s, (190, 90, 50), (*P(46, y - 5), 22 * SS, 10 * SS), math.pi, math.tau, SS)
    pygame.draw.rect(s, (96, 52, 40), (*P(50, 32), 14 * SS, 6 * SS), border_radius=2 * SS)
    pygame.draw.rect(s, (96, 52, 40), (*P(53, 68), 8 * SS, 5 * SS), border_radius=2 * SS)
    pygame.draw.line(s, (255, 214, 140), P(57, 73), P(57, 84), SS)
    pygame.draw.circle(s, (255, 214, 140), P(57, 86), 2.5 * SS)
    # head and antennae
    pygame.draw.circle(s, (255, 244, 224), P(75, 42), 8 * SS)
    pygame.draw.circle(s, (60, 36, 56), P(78, 40), 2.2 * SS)
    for a, b, c in (((77, 35), (84, 22), (94, 16)), ((74, 35), (78, 20), (84, 12))):
        pts = [P(*a), P(*b), P(*c)]
        pygame.draw.lines(s, (255, 232, 200), False, pts, SS)
        pygame.draw.circle(s, (255, 232, 200), pts[-1], 1.8 * SS)
    # near wings
    s.blit(_wing((w, h), P(56, 46), 48 * SS, 26 * SS, base, (255, 238, 222, 215), (255, 255, 255, 240), spot=True),
           (0, 0))
    s.blit(_wing((w, h), P(56, 51), 34 * SS, 18 * SS, 214 + (base - 192) * 0.7, (255, 206, 176, 205),
                 (255, 244, 226, 230), spot=True), (0, 0))
    return pygame.transform.smoothscale(s, (MOTH_W, MOTH_H))


def moth_frame(i: int) -> pygame.Surface:
    i %= FRAMES
    return draw.cached(("fl_moth", i), lambda: _moth_frame(i))


def moth_sprite(i: int, width: int) -> pygame.Surface:
    """The moth scaled to ``width`` pixels (used by the thumbnail)."""
    width = max(4, int(width))
    return draw.cached(("fl_moth_s", i % FRAMES, width),
                       lambda: pygame.transform.smoothscale(moth_frame(i), (width, max(3, int(width * MOTH_H / MOTH_W)))))


# --------------------------------------------------------------------------- pillars


def pillar_body() -> pygame.Surface:
    def make():
        h = 760
        s = pygame.Surface((PW, h), pygame.SRCALPHA)
        s.blit(draw.hgradient((PW // 2, h), (20, 26, 62), (58, 70, 140)), (0, 0))
        s.blit(draw.hgradient((PW - PW // 2, h), (58, 70, 140), (26, 32, 74)), (PW // 2, 0))
        for y in range(40, h, 64):            # stone seams
            pygame.draw.line(s, (8, 10, 30, 150), (0, y), (PW, y), 2)
            pygame.draw.line(s, (170, 190, 255, 36), (0, y + 2), (PW, y + 2), 1)
        for y in range(8, h, 32):             # glowing rune strip
            pygame.draw.line(s, (120, 224, 255, 120), (PW // 2, y), (PW // 2, y + 14), 3)
        pygame.draw.rect(s, (190, 205, 255, 60), (0, 0, PW, h), 2)
        return s

    return draw.cached(("fl_pillar_body",), make)


def pillar_cap(top: bool) -> pygame.Surface:
    """Cap with a warm lit lip on the side that faces the gap."""
    def make():
        s = pygame.Surface((CAP_W, CAP_H), pygame.SRCALPHA)
        s.blit(draw.gradient_round_rect((CAP_W, CAP_H), 9, (96, 110, 190), (40, 50, 112)), (0, 0))
        s.blit(draw.round_rect_surface((CAP_W, CAP_H), 9, (0, 0, 0, 0), 2, (200, 215, 255, 150)), (0, 0))
        lip = pygame.Surface((CAP_W - 20, 5), pygame.SRCALPHA)
        lip.blit(draw.hgradient((CAP_W - 20, 5), (255, 170, 80), (255, 226, 150)), (0, 0))
        s.blit(lip, (10, CAP_H - 9 if top else 4))
        return s

    return draw.cached(("fl_pillar_cap", top), make)


# --------------------------------------------------------------------------- scenery


def hill_mask(kind: str, width: int) -> pygame.Surface:
    """White-on-transparent silhouette that tiles horizontally; tinted at runtime."""
    def make():
        rnd = random.Random({"far": 5, "near": 9, "ground": 3}[kind])
        h = {"far": 230, "near": 170, "ground": 90}[kind]
        ss = 2
        s = pygame.Surface((width * ss, h * ss), pygame.SRCALPHA)
        base, amp = {"far": (0.55, 0.28), "near": (0.6, 0.22), "ground": (0.35, 0.12)}[kind]
        ks = [(1, rnd.uniform(0, 6.28), 0.55), (2, rnd.uniform(0, 6.28), 0.3), (3, rnd.uniform(0, 6.28), 0.18)]
        pts = [(0, h * ss)]
        profile = []
        for x in range(0, width + 1, 4):
            v = sum(a * math.sin(k * math.tau * x / width + p) for k, p, a in ks)
            y = h * (base - amp * v)
            profile.append((x, y))
            pts.append((x * ss, y * ss))
        pts.append((width * ss, h * ss))
        pygame.draw.polygon(s, (255, 255, 255, 255), pts)
        if kind == "near":                       # round-topped trees along the ridge
            for tx in range(30, width, 70):
                tx += rnd.randint(-14, 14)
                ty = min(profile, key=lambda p: abs(p[0] - tx))[1]
                r = rnd.randint(12, 20)
                pygame.draw.rect(s, (255, 255, 255, 255), ((tx - 2) * ss, (ty - r) * ss, 4 * ss, (r + 6) * ss))
                for dx, dy, rr in ((0, -r, r), (-r * 0.6, -r * 0.5, r * 0.7), (r * 0.6, -r * 0.5, r * 0.7)):
                    pygame.draw.circle(s, (255, 255, 255, 255), ((tx + dx) * ss, (ty + dy) * ss), rr * ss)
        if kind == "ground":                     # grass tufts
            for gx in range(0, width, 9):
                gy = h * (base - amp * sum(a * math.sin(k * math.tau * gx / width + p) for k, p, a in ks))
                n = rnd.randint(9, 20)
                lean = rnd.uniform(-5, 5)
                pygame.draw.polygon(s, (255, 255, 255, 255), [((gx - 3) * ss, (gy + 4) * ss), ((gx + 3) * ss, (gy + 4) * ss),
                                                              ((gx + lean) * ss, (gy - n) * ss)])
        return pygame.transform.smoothscale(s, (width, h))

    return draw.cached(("fl_hill", kind, width), make)


def cloud(kind: int) -> pygame.Surface:
    def make():
        rnd = random.Random(40 + kind)
        w, h = 150 + kind * 20, 56
        s = pygame.Surface((w * 2, h * 2), pygame.SRCALPHA)
        for _ in range(7):
            r = rnd.randint(11, 20)
            x = rnd.randint(r, w - r)
            y = h - r - rnd.randint(2, 14)
            pygame.draw.circle(s, (255, 255, 255, 120), (x * 2, y * 2), r * 2)
        pygame.draw.rect(s, (255, 255, 255, 120), (28, (h - 22) * 2, (w - 28) * 2, 36), border_radius=18)
        return pygame.transform.smoothscale(s, (w, h))

    return draw.cached(("fl_cloud", kind), make)


def spark_sprite(r: int) -> pygame.Surface:
    def make():
        size = r * 4
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        c = size / 2
        pts = draw.star_points((c, c), r * 1.7, r * 0.55, 4, -math.pi / 2)
        pygame.draw.polygon(s, (255, 244, 190), pts)
        pygame.draw.aalines(s, (255, 255, 255), True, pts)
        pygame.draw.circle(s, (255, 255, 255), (c, c), max(1, r * 0.4))
        return s

    return draw.cached(("fl_spark", r), make)
