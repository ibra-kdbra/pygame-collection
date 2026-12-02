"""Procedural artworks for Tile Slide.

Each function renders a square picture once (a few milliseconds) from gradients,
polygons and soft glows. Every region carries some detail so no two tiles look
alike, which is what makes a sliding puzzle fair.
"""

from __future__ import annotations

import math
import random

import pygame

from ...gfx import draw

NAMES = ["Sunset Lake", "Low-Poly Mosaic", "Nebula", "Night City", "Aurora Forest", "Numbers"]


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _stops(t, stops):
    for (t0, c0), (t1, c1) in zip(stops, stops[1:], strict=False):
        if t <= t1:
            return _lerp(c0, c1, (t - t0) / max(1e-6, t1 - t0))
    return stops[-1][1]


def _vgrad(surf, rect, stops):
    x, y, w, h = rect
    for j in range(h):
        pygame.draw.line(surf, _stops(j / max(1, h - 1), stops), (x, y + j), (x + w, y + j))


def _ridge(S, base, amp, rough, rnd, steps=7):
    """Mountain outline by midpoint displacement; returns a closed polygon."""
    pts = [(0.0, base - amp * rnd.uniform(0.2, 0.9)), (float(S), base - amp * rnd.uniform(0.2, 0.9))]
    spread = amp
    for _ in range(steps):
        out = []
        for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
            out += [(x0, y0), ((x0 + x1) / 2, (y0 + y1) / 2 + rnd.uniform(-spread, spread))]
        out.append(pts[-1])
        pts = out
        spread *= rough
    return pts + [(S, S), (0, S)]


def _stars(surf, rnd, count, ymax, S, bright=(200, 255)):
    for _ in range(count):
        x, y = rnd.uniform(0, S), rnd.uniform(0, ymax)
        b = rnd.randint(*bright)
        r = rnd.choice((1, 1, 1, 1.4, 2))
        pygame.draw.circle(surf, (b, b, min(255, b + 20)), (x, y), r)


def _pine(surf, x, base, h, color):
    w = h * 0.34
    for k in range(4):
        y1 = base - h * (0.2 + k * 0.22)
        y0 = base - h * (0.55 + k * 0.22) - h * 0.0
        ww = w * (1 - k * 0.2)
        pygame.draw.polygon(surf, color, [(x, y0 - h * 0.12), (x + ww, y1), (x - ww, y1)])
    pygame.draw.rect(surf, color, (x - h * 0.03, base - h * 0.2, h * 0.06, h * 0.2))


# --------------------------------------------------------------------------- pictures


def sunset(S, rnd):
    s = pygame.Surface((S, S))
    hor = int(S * 0.62)
    _vgrad(s, (0, 0, S, hor), [(0, (20, 16, 58)), (0.3, (88, 44, 126)), (0.68, (236, 98, 122)), (1, (255, 182, 108))])
    _stars(s, rnd, 70, hor * 0.4, S, (120, 220))
    sx, sy = S * 0.58, hor - S * 0.03
    draw.glow(s, (sx, sy), int(S * 0.62), (255, 120, 60), 0.75)
    draw.glow(s, (sx, sy), int(S * 0.3), (255, 210, 120), 0.9)
    clouds = pygame.Surface((S, S), pygame.SRCALPHA)
    for _ in range(9):
        cx, cy = rnd.uniform(0.05, 0.95) * S, rnd.uniform(0.12, 0.5) * S
        for k in range(3):
            pygame.draw.ellipse(clouds, (255, 170, 170, 70 - k * 16), (cx - S * (0.16 - k * 0.04), cy + k * 3, S * (0.32 - k * 0.08), S * 0.022))
    s.blit(clouds, (0, 0))
    pygame.draw.circle(s, (255, 238, 176), (sx, sy), S * 0.115)
    pygame.draw.circle(s, (255, 250, 220), (sx - S * 0.02, sy - S * 0.02), S * 0.07)
    for col, base, amp, rough in (((150, 72, 140), hor - S * 0.02, S * 0.17, 0.52),
                                  ((98, 50, 112), hor, S * 0.13, 0.5),
                                  ((52, 32, 84), hor + S * 0.012, S * 0.09, 0.5)):
        pygame.draw.polygon(s, col, [(x, min(y, hor + S * 0.012)) for x, y in _ridge(S, base, amp, rough, rnd)][:-2] +
                            [(S, hor + S * 0.012), (0, hor + S * 0.012)])
    # lake: darker mirror of the sky with a glittering sun path
    _vgrad(s, (0, hor + int(S * 0.012), S, S - hor), [(0, (246, 150, 110)), (0.35, (120, 56, 120)), (1, (26, 20, 62))])
    refl = pygame.Surface((S, S), pygame.SRCALPHA)
    for k in range(26):
        y = hor + S * 0.03 + k * S * 0.0125 * (1 + k * 0.05)
        w = S * (0.2 - k * 0.006) * rnd.uniform(0.6, 1.1)
        pygame.draw.ellipse(refl, (255, 222, 150, max(30, 200 - k * 6)), (sx - w / 2 + rnd.uniform(-8, 8), y, w, S * 0.007))
    for _ in range(40):
        x, y = rnd.uniform(0, S), rnd.uniform(hor + S * 0.05, S)
        pygame.draw.line(refl, (255, 190, 170, 50), (x, y), (x + rnd.uniform(14, 40), y), 2)
    s.blit(refl, (0, 0))
    # shore with trees in the foreground
    shore = [(0, S * 0.84), (S * 0.18, S * 0.8), (S * 0.36, S * 0.9), (S * 0.5, S), (0, S)]
    pygame.draw.polygon(s, (16, 12, 36), shore)
    pygame.draw.polygon(s, (16, 12, 36), [(S, S * 0.9), (S * 0.82, S * 0.88), (S * 0.66, S * 0.97), (S * 0.62, S), (S, S)])
    for x, base, h in ((S * 0.05, S * 0.86, S * 0.28), (S * 0.15, S * 0.83, S * 0.2), (S * 0.27, S * 0.9, S * 0.13),
                       (S * 0.92, S * 0.9, S * 0.25), (S * 0.82, S * 0.89, S * 0.15)):
        _pine(s, x, base, h, (16, 12, 36))
    for bx, by, k in ((0.3, 0.2, 1.0), (0.37, 0.26, 0.7), (0.74, 0.3, 0.8), (0.82, 0.18, 0.6)):
        x, y, w = bx * S, by * S, S * 0.03 * k
        pygame.draw.lines(s, (40, 20, 60), False, [(x - w, y - w * 0.2), (x - w * 0.4, y + w * 0.1), (x, y), (x + w * 0.4, y + w * 0.1),
                                                   (x + w, y - w * 0.2)], 2)
    return s


def mosaic(S, rnd):
    s = pygame.Surface((S, S))
    palette = [(18, 36, 92), (32, 96, 168), (48, 176, 190), (250, 206, 96), (246, 124, 92), (204, 72, 124), (116, 62, 166)]
    n = 11
    cell = S / n
    pts = [[(i * cell + (rnd.uniform(-0.32, 0.32) * cell if 0 < i < n else 0),
             j * cell + (rnd.uniform(-0.32, 0.32) * cell if 0 < j < n else 0)) for i in range(n + 1)] for j in range(n + 1)]
    phase = rnd.uniform(0, 1)
    for j in range(n):
        for i in range(n):
            a, b, c, d = pts[j][i], pts[j][i + 1], pts[j + 1][i + 1], pts[j + 1][i]
            tris = ((a, b, c), (a, c, d)) if (i + j) % 2 else ((a, b, d), (b, c, d))
            for tri in tris:
                cx = sum(p[0] for p in tri) / 3 / S
                cy = sum(p[1] for p in tri) / 3 / S
                t = (cx * 0.55 + cy * 0.45 + math.sin(cx * 9 + phase * 6) * 0.07 + rnd.uniform(-0.06, 0.06) + phase) % 1.0
                pos = t * (len(palette) - 1)
                k = int(pos)
                col = _lerp(palette[k], palette[min(k + 1, len(palette) - 1)], pos - k)
                col = _lerp(col, (255, 255, 255) if rnd.random() < 0.5 else (0, 0, 20), rnd.uniform(0.0, 0.16))
                pygame.draw.polygon(s, col, tri)
    ov = pygame.Surface((S, S), pygame.SRCALPHA)
    cx, cy = S / 2, S / 2
    for k in range(1, 6):
        r = S * 0.09 * k
        pts8 = [(cx + math.cos(a * math.pi / 4 + math.pi / 8) * r, cy + math.sin(a * math.pi / 4 + math.pi / 8) * r) for a in range(8)]
        pygame.draw.polygon(ov, (255, 255, 255, 70 if k % 2 else 36), pts8, max(2, int(S * 0.006 * (6 - k) / 2 + 1)))
    pygame.draw.polygon(ov, (255, 246, 214, 235), [(cx + math.cos(a * math.pi / 4 - math.pi / 2) * S * (0.14 if a % 2 == 0 else 0.07),
                                                     cy + math.sin(a * math.pi / 4 - math.pi / 2) * S * (0.14 if a % 2 == 0 else 0.07))
                                                    for a in range(8)])
    pygame.draw.circle(ov, (30, 40, 100, 255), (cx, cy), S * 0.035)
    for x, y, r in ((0.12, 0.14, 0.07), (0.88, 0.2, 0.05), (0.14, 0.86, 0.06), (0.9, 0.84, 0.085)):
        pygame.draw.circle(ov, (255, 255, 255, 60), (x * S, y * S), r * S)
        pygame.draw.circle(ov, (255, 255, 255, 120), (x * S, y * S), r * S, 3)
    s.blit(ov, (0, 0))
    return s


def nebula(S, rnd):
    s = pygame.Surface((S, S))
    _vgrad(s, (0, 0, S, S), [(0, (6, 8, 26)), (1, (14, 8, 34))])
    colors = [(255, 60, 160), (130, 80, 255), (60, 190, 255), (255, 130, 70), (80, 255, 200)]
    for _ in range(34):
        t = rnd.random()
        x = S * (0.05 + 0.9 * t) + rnd.uniform(-0.18, 0.18) * S
        y = S * (0.85 - 0.7 * t) + rnd.uniform(-0.2, 0.2) * S
        c = colors[int(t * 3 + rnd.random() * 2.2) % len(colors)]
        draw.glow(s, (x, y), int(S * rnd.uniform(0.12, 0.34)), c, rnd.uniform(0.28, 0.55))
    dust = pygame.Surface((S, S), pygame.SRCALPHA)
    for _ in range(14):
        x, y = rnd.uniform(0, S), rnd.uniform(0, S)
        pygame.draw.ellipse(dust, (4, 4, 16, 70), (x, y, S * rnd.uniform(0.12, 0.3), S * rnd.uniform(0.03, 0.07)))
    dust = pygame.transform.gaussian_blur(dust, 12)
    s.blit(dust, (0, 0))
    draw.glow(s, (S * 0.6, S * 0.4), int(S * 0.3), (255, 240, 220), 0.8)
    draw.glow(s, (S * 0.6, S * 0.4), int(S * 0.1), (255, 255, 255), 1.0)
    _stars(s, rnd, 260, S, S, (90, 255))
    for _ in range(14):
        x, y = rnd.uniform(0, S), rnd.uniform(0, S)
        r = rnd.uniform(6, 14)
        draw.glow(s, (x, y), int(r * 2.2), (200, 220, 255), 0.7)
        pygame.draw.line(s, (255, 255, 255), (x - r, y), (x + r, y))
        pygame.draw.line(s, (255, 255, 255), (x, y - r), (x, y + r))
    # a small ringed planet in the lower left for a clear landmark
    px, py, pr = S * 0.2, S * 0.78, S * 0.09
    draw.glow(s, (px, py), int(pr * 3), (120, 160, 255), 0.45)
    pygame.draw.circle(s, (36, 40, 90), (px, py), pr)
    pygame.draw.circle(s, (96, 130, 235), (px - pr * 0.1, py - pr * 0.1), pr * 0.88)
    pygame.draw.circle(s, (180, 210, 255), (px - pr * 0.4, py - pr * 0.4), pr * 0.22)
    rw, rh = int(pr * 3.8), int(pr * 1.0)
    ring = pygame.Surface((rw + 8, rw + 8), pygame.SRCALPHA)
    pygame.draw.ellipse(ring, (255, 220, 150, 220), (4, (rw + 8) / 2 - rh / 2, rw, rh), max(3, int(pr * 0.12)))
    ring = pygame.transform.rotozoom(ring, 18, 1.0)
    s.blit(ring, ring.get_rect(center=(px, py)))
    return s


def city(S, rnd):
    s = pygame.Surface((S, S))
    hor = int(S * 0.8)
    _vgrad(s, (0, 0, S, S), [(0, (8, 10, 38)), (0.45, (52, 34, 104)), (0.75, (214, 96, 128)), (1, (255, 170, 120))])
    _stars(s, rnd, 80, S * 0.4, S, (110, 230))
    mx, my = S * 0.74, S * 0.2
    draw.glow(s, (mx, my), int(S * 0.28), (200, 190, 255), 0.5)
    pygame.draw.circle(s, (240, 236, 255), (mx, my), S * 0.075)
    for dx, dy, r in ((-0.02, -0.01, 0.015), (0.025, 0.02, 0.012), (-0.01, 0.03, 0.01)):
        pygame.draw.circle(s, (206, 200, 236), (mx + dx * S, my + dy * S), r * S)
    clouds = pygame.Surface((S, S), pygame.SRCALPHA)
    for _ in range(6):
        cx, cy = rnd.uniform(0, S), rnd.uniform(0.1, 0.5) * S
        pygame.draw.ellipse(clouds, (255, 190, 200, 45), (cx, cy, S * rnd.uniform(0.2, 0.4), S * 0.03))
    s.blit(clouds, (0, 0))
    beam = pygame.Surface((S, S), pygame.SRCALPHA)
    pygame.draw.polygon(beam, (255, 255, 220, 36), [(S * 0.24, hor), (S * 0.12, 0), (S * 0.3, 0)])
    s.blit(beam, (0, 0))

    def skyline(base_y, hmin, hmax, wmin, wmax, color, lit, wcol):
        x = -rnd.uniform(0, 20)
        while x < S:
            w = rnd.uniform(wmin, wmax)
            h = rnd.uniform(hmin, hmax)
            pygame.draw.rect(s, color, (x, base_y - h, w, h + S))
            if rnd.random() < 0.25:
                pygame.draw.rect(s, color, (x + w * 0.4, base_y - h - rnd.uniform(8, 22), w * 0.18, 30))
            step = max(7, int(S * 0.02))
            for wy in range(int(base_y - h + 8), int(base_y - 2), step):
                for wx in range(int(x + 5), int(x + w - 7), step):
                    if rnd.random() < lit:
                        pygame.draw.rect(s, rnd.choice(wcol), (wx, wy, max(2, step // 3), max(3, step // 2)))
            x += w + rnd.uniform(0, 4)

    skyline(S * 0.7, S * 0.08, S * 0.26, S * 0.05, S * 0.1, (70, 44, 112), 0.12, [(255, 214, 140), (170, 200, 255)])
    skyline(S * 0.84, S * 0.1, S * 0.36, S * 0.06, S * 0.12, (34, 24, 74), 0.3, [(255, 214, 120), (255, 170, 90), (120, 230, 255)])
    # tower with a red beacon marks the centre of the picture
    tx = S * 0.5
    pygame.draw.polygon(s, (24, 16, 56), [(tx - S * 0.03, S * 0.86), (tx - S * 0.012, S * 0.34), (tx + S * 0.012, S * 0.34), (tx + S * 0.03, S * 0.86)])
    pygame.draw.line(s, (24, 16, 56), (tx, S * 0.34), (tx, S * 0.22), 3)
    draw.glow(s, (tx, S * 0.22), 18, (255, 70, 70), 1.0)
    pygame.draw.circle(s, (255, 120, 120), (tx, S * 0.22), 3)
    skyline(S * 1.0, S * 0.1, S * 0.3, S * 0.08, S * 0.16, (14, 10, 36), 0.22, [(255, 224, 150), (255, 190, 100)])
    # street glow and car lights along the bottom
    pygame.draw.rect(s, (22, 14, 44), (0, S * 0.95, S, S * 0.05))
    for _ in range(22):
        x = rnd.uniform(0, S)
        col = (255, 230, 170) if rnd.random() < 0.5 else (255, 80, 80)
        draw.glow(s, (x, S * 0.975), 14, col, 0.8)
    # a blimp
    bx, by = S * 0.3, S * 0.4
    pygame.draw.ellipse(s, (120, 100, 180), (bx, by, S * 0.14, S * 0.05))
    pygame.draw.ellipse(s, (170, 150, 230), (bx + S * 0.01, by + S * 0.005, S * 0.1, S * 0.015))
    pygame.draw.polygon(s, (90, 76, 150), [(bx + S * 0.01, by + S * 0.025), (bx - S * 0.02, by + S * 0.005), (bx - S * 0.02, by + S * 0.045)])
    return s


def aurora(S, rnd):
    s = pygame.Surface((S, S))
    _vgrad(s, (0, 0, S, S), [(0, (4, 10, 28)), (0.55, (10, 36, 56)), (1, (20, 60, 84))])
    _stars(s, rnd, 150, S * 0.55, S, (100, 255))
    layer = pygame.Surface((S, S), pygame.SRCALPHA)
    for k, (col, y0, amp, freq) in enumerate((((60, 255, 160), 0.18, 0.07, 3.0), ((70, 200, 255), 0.26, 0.06, 2.4),
                                              ((200, 90, 255), 0.12, 0.05, 3.8))):
        ph = rnd.uniform(0, 6.28)
        top = [(x, S * (y0 + amp * math.sin(x / S * freq * math.pi + ph) + 0.03 * math.sin(x / S * 9 + ph))) for x in range(0, S + 12, 12)]
        for x, y in top:
            h = S * (0.2 + 0.06 * math.sin(x / S * 5 + ph + k))
            for j in range(0, 7):
                a = int(150 * (1 - j / 7) ** 1.6)
                pygame.draw.line(layer, (*col, a), (x, y + j * h / 7), (x, y + (j + 1) * h / 7), 14)
    layer = pygame.transform.gaussian_blur(layer, 7)
    glowing = pygame.Surface((S, S))
    glowing.blit(layer, (0, 0))
    s.blit(glowing, (0, 0), special_flags=pygame.BLEND_ADD)
    # distant mountains, snowy hills and the pine forest
    pygame.draw.polygon(s, (20, 48, 70), _ridge(S, S * 0.66, S * 0.14, 0.52, rnd))
    pygame.draw.polygon(s, (14, 34, 56), _ridge(S, S * 0.74, S * 0.08, 0.5, rnd))
    pygame.draw.polygon(s, (214, 232, 248), [(0, S * 0.84), (S * 0.3, S * 0.78), (S * 0.62, S * 0.84), (S, S * 0.79), (S, S), (0, S)])
    pygame.draw.polygon(s, (150, 184, 220), [(0, S * 0.92), (S * 0.4, S * 0.88), (S, S * 0.94), (S, S), (0, S)])
    for _ in range(26):
        x = rnd.uniform(0, S)
        base = S * rnd.uniform(0.8, 0.96)
        _pine(s, x, base, S * rnd.uniform(0.1, 0.24), (6, 22, 34))
    cabin_x, cabin_y = S * 0.62, S * 0.9
    pygame.draw.rect(s, (60, 36, 40), (cabin_x, cabin_y - S * 0.05, S * 0.09, S * 0.05))
    pygame.draw.polygon(s, (30, 20, 28), [(cabin_x - 6, cabin_y - S * 0.05), (cabin_x + S * 0.045, cabin_y - S * 0.085), (cabin_x + S * 0.096, cabin_y - S * 0.05)])
    pygame.draw.rect(s, (255, 214, 120), (cabin_x + S * 0.03, cabin_y - S * 0.036, S * 0.025, S * 0.025))
    draw.glow(s, (cabin_x + S * 0.042, cabin_y - S * 0.024), 30, (255, 190, 90), 0.7)
    for _ in range(40):
        x, y = rnd.uniform(0, S), rnd.uniform(S * 0.86, S)
        pygame.draw.circle(s, (255, 255, 255), (x, y), 1.4)
    return s


def numbers(S, rnd):
    """Soft rainbow plate; the game paints the digits on each tile itself."""
    s = pygame.Surface((S, S))
    stops = [(0, (80, 120, 255)), (0.33, (170, 100, 255)), (0.66, (255, 100, 160)), (1, (255, 170, 90))]
    for d in range(0, 2 * S, 2):
        t = d / (2 * S)
        pygame.draw.line(s, _stops(t, stops), (d, 0), (0, d), 3)
    return s


RENDERERS = [sunset, mosaic, nebula, city, aurora, numbers]


def render(index: int, size: int) -> pygame.Surface:
    """Render artwork ``index`` at ``size`` x ``size`` px."""
    return RENDERERS[index](size, random.Random(random.random()))
