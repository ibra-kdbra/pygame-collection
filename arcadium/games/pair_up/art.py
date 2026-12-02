"""Procedural symbols for the Pair Up cards.

Every symbol is drawn once on a 240x240 canvas in unit coordinates (0..1) and
scaled down to the card size on demand, so the supersampling gives smooth
edges without any image files.
"""

from __future__ import annotations

import math

import pygame

from ...gfx import theme

CANVAS = 240


class Pen:
    """Tiny drawing helper that works in 0..1 coordinates."""

    def __init__(self, n: int = CANVAS):
        self.n = n
        self.s = pygame.Surface((n, n), pygame.SRCALPHA)

    def _p(self, pt):
        return (pt[0] * self.n, pt[1] * self.n)

    def poly(self, color, pts):
        pygame.draw.polygon(self.s, color, [self._p(p) for p in pts])

    def circle(self, color, c, r):
        pygame.draw.circle(self.s, color, self._p(c), r * self.n)

    def ellipse(self, color, cx, cy, rx, ry):
        n = self.n
        pygame.draw.ellipse(self.s, color, ((cx - rx) * n, (cy - ry) * n, rx * 2 * n, ry * 2 * n))

    def line(self, color, a, b, w):
        pa, pb = self._p(a), self._p(b)
        wpx = max(1, int(w * self.n))
        pygame.draw.line(self.s, color, pa, pb, wpx)
        pygame.draw.circle(self.s, color, pa, wpx / 2)
        pygame.draw.circle(self.s, color, pb, wpx / 2)

    def path(self, color, pts, w):
        for a, b in zip(pts, pts[1:], strict=False):
            self.line(color, a, b, w)

    def rect(self, color, x, y, w, h, r=0.0):
        n = self.n
        pygame.draw.rect(self.s, color, (x * n, y * n, w * n, h * n), border_radius=int(r * n))

    def erase_circle(self, c, r):
        pygame.draw.circle(self.s, (0, 0, 0, 0), self._p(c), r * self.n)

    def clipped(self, mask_fn, paint_fn):
        """Paint on a temporary layer and keep only what lies inside the mask."""
        layer = Pen(self.n)
        paint_fn(layer)
        mask = Pen(self.n)
        mask_fn(mask)
        layer.s.blit(mask.s, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        self.s.blit(layer.s, (0, 0))


def ell_pts(cx, cy, rx, ry, rot, a0, a1, steps=28):
    out = []
    cr, sr = math.cos(rot), math.sin(rot)
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        x, y = math.cos(a) * rx, math.sin(a) * ry
        out.append((cx + x * cr - y * sr, cy + x * sr + y * cr))
    return out


def sphere(p, c, r, base, dark, light):
    p.circle(dark, c, r)
    p.circle(base, (c[0] - r * 0.1, c[1] - r * 0.1), r * 0.88)
    p.circle(light, (c[0] - r * 0.38, c[1] - r * 0.4), r * 0.17)


def tones(color):
    return color, theme.shade(color, 0.58), theme.mix(color, (255, 255, 255), 0.55)


# --------------------------------------------------------------------------- symbols


def planet_ring(p, c):
    base, dark, light = tones(c)
    ring = theme.mix(c, (255, 255, 255), 0.25)
    p.path(dark, ell_pts(0.5, 0.5, 0.45, 0.13, -0.5, math.pi, math.tau), 0.05)
    sphere(p, (0.5, 0.5), 0.27, base, dark, light)
    p.path(ring, ell_pts(0.5, 0.5, 0.45, 0.13, -0.5, 0, math.pi), 0.055)


def planet_band(p, c):
    base, dark, light = tones(c)
    def mask(m):
        m.circle((255, 255, 255, 255), (0.5, 0.5), 0.34)
    def paint(layer):
        layer.rect(base, 0, 0, 1, 1)
        for y, h, col in ((0.3, 0.07, light), (0.45, 0.1, dark), (0.62, 0.06, light), (0.74, 0.09, dark)):
            layer.rect(col, 0, y, 1, h)
        layer.circle((*dark, 150), (0.66, 0.66), 0.3)
        layer.circle(base, (0.44, 0.44), 0.26)
    p.clipped(mask, lambda layer: (layer.rect(dark, 0, 0, 1, 1), paint(layer)))
    p.circle(light, (0.78, 0.2), 0.05)
    p.circle(theme.mix(c, (255, 255, 255), 0.3), (0.2, 0.8), 0.035)


def moon(p, c):
    base, dark, light = tones(c)
    p.circle(base, (0.46, 0.54), 0.36)
    p.erase_circle((0.62, 0.42), 0.3)
    p.circle(dark, (0.28, 0.62), 0.04)
    p.circle(dark, (0.34, 0.78), 0.03)
    p.poly((255, 220, 110), [(0.74 + math.cos(-math.pi / 2 + i * math.pi / 5) * (0.13 if i % 2 == 0 else 0.055),
                              0.34 + math.sin(-math.pi / 2 + i * math.pi / 5) * (0.13 if i % 2 == 0 else 0.055))
                             for i in range(10)])


def gem_diamond(p, c):
    base, dark, light = tones(c)
    p.poly(base, [(0.18, 0.34), (0.32, 0.16), (0.68, 0.16), (0.82, 0.34), (0.5, 0.86)])
    p.poly(light, [(0.18, 0.34), (0.32, 0.16), (0.42, 0.34)])
    p.poly(dark, [(0.82, 0.34), (0.68, 0.16), (0.58, 0.34)])
    p.poly(light, [(0.32, 0.16), (0.68, 0.16), (0.58, 0.34), (0.42, 0.34)])
    p.poly(dark, [(0.5, 0.86), (0.58, 0.34), (0.82, 0.34)])
    p.poly(theme.mix(c, (255, 255, 255), 0.25), [(0.5, 0.86), (0.42, 0.34), (0.58, 0.34)])
    p.poly(base, [(0.18, 0.34), (0.42, 0.34), (0.5, 0.86)])
    p.circle((255, 255, 255, 220), (0.34, 0.26), 0.025)


def gem_hex(p, c):
    base, dark, light = tones(c)
    outer = [(0.3, 0.12), (0.7, 0.12), (0.89, 0.31), (0.89, 0.69), (0.7, 0.88), (0.3, 0.88), (0.11, 0.69), (0.11, 0.31)]
    inner = [(0.38, 0.28), (0.62, 0.28), (0.72, 0.38), (0.72, 0.62), (0.62, 0.72), (0.38, 0.72), (0.28, 0.62), (0.28, 0.38)]
    p.poly(dark, outer)
    p.poly(base, [(0.3, 0.12), (0.7, 0.12), (0.89, 0.31), (0.11, 0.31)])
    p.poly(light, [(0.3, 0.12), (0.7, 0.12), (0.62, 0.28), (0.38, 0.28)])
    p.poly(theme.mix(c, (0, 0, 0), 0.25), [(0.11, 0.31), (0.11, 0.69), (0.28, 0.62), (0.28, 0.38)])
    p.poly(theme.shade(c, 0.78), [(0.89, 0.31), (0.89, 0.69), (0.72, 0.62), (0.72, 0.38)])
    p.poly(theme.shade(c, 0.66), [(0.3, 0.88), (0.7, 0.88), (0.62, 0.72), (0.38, 0.72)])
    p.poly(base, inner)
    p.poly((*light, 200), [(0.38, 0.28), (0.5, 0.28), (0.38, 0.5), (0.28, 0.38)])


def leaf(p, c):
    base, dark, light = tones(c)
    a, b = (0.2, 0.84), (0.84, 0.16)
    ax, ay = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(ax, ay)
    nx, ny = -ay / ln, ax / ln
    left, right = [], []
    for i in range(0, 25):
        t = i / 24
        w = math.sin(math.pi * t) ** 0.75 * 0.21 * (1 - 0.25 * t)
        x, y = a[0] + ax * t, a[1] + ay * t
        left.append((x + nx * w, y + ny * w))
        right.append((x - nx * w, y - ny * w))
    p.poly(base, left + right[::-1])
    p.poly(dark, right + [b, a])
    p.line(light, (a[0] - 0.02, a[1] + 0.02), (b[0] - 0.04, b[1] + 0.04), 0.03)
    for t in (0.3, 0.5, 0.7):
        x, y = a[0] + ax * t, a[1] + ay * t
        p.line(light, (x, y), (x + nx * 0.11, y + ny * 0.11), 0.022)
        p.line(light, (x, y), (x - nx * 0.11, y - ny * 0.11), 0.022)
    p.line(dark, (0.2, 0.84), (0.1, 0.94), 0.035)


def acorn(p, c):
    base, dark, light = tones(c)
    cap = (150, 100, 60)
    p.ellipse(base, 0.5, 0.58, 0.27, 0.32)
    p.poly(base, [(0.5, 0.92), (0.4, 0.8), (0.6, 0.8)])
    p.ellipse(light, 0.4, 0.58, 0.05, 0.14)
    p.ellipse(cap, 0.5, 0.36, 0.33, 0.21)
    p.rect(cap, 0.17, 0.34, 0.66, 0.1)
    for x in (0.28, 0.4, 0.5, 0.6, 0.72):
        p.line(theme.shade(cap, 0.65), (x, 0.24), (x - 0.04, 0.4), 0.02)
    p.line(theme.shade(cap, 0.7), (0.5, 0.18), (0.54, 0.07), 0.05)


def pine(p, c):
    base, dark, light = tones(c)
    p.rect((130, 90, 60), 0.44, 0.74, 0.12, 0.2)
    for i, (y, w) in enumerate(((0.46, 0.38), (0.3, 0.3), (0.14, 0.22))):
        p.poly(dark if i % 2 else base, [(0.5, y - 0.08 - i * 0.02), (0.5 + w, y + 0.32 - i * 0.05),
                                         (0.5 - w, y + 0.32 - i * 0.05)])
        p.poly(light, [(0.5, y - 0.08 - i * 0.02), (0.5 - w * 0.4, y + 0.12 - i * 0.03),
                       (0.5 - w * 0.12, y + 0.14 - i * 0.03)])
    p.circle((255, 230, 120), (0.5, 0.09), 0.04)


def flower(p, c):
    base, dark, light = tones(c)
    for i in range(6):
        a = i * math.tau / 6 - math.pi / 2
        p.circle(base if i % 2 == 0 else theme.mix(c, (255, 255, 255), 0.18), (0.5 + math.cos(a) * 0.24, 0.5 + math.sin(a) * 0.24), 0.17)
    p.circle(dark, (0.5, 0.5), 0.14)
    p.circle((255, 215, 90), (0.5, 0.5), 0.115)
    p.circle((255, 245, 190), (0.47, 0.47), 0.04)


def mushroom(p, c):
    base, dark, light = tones(c)
    p.poly((240, 225, 200), [(0.36, 0.5), (0.64, 0.5), (0.7, 0.86), (0.3, 0.86)])
    p.rect((240, 225, 200), 0.28, 0.78, 0.44, 0.12, 0.05)
    p.rect((205, 190, 165), 0.36, 0.5, 0.28, 0.07)
    def mask(m):
        m.ellipse((255, 255, 255, 255), 0.5, 0.48, 0.42, 0.34)
        m.rect((0, 0, 0, 0), 0, 0.5, 1, 0.5)
    def paint(layer):
        layer.rect(base, 0, 0, 1, 1)
        layer.ellipse(dark, 0.62, 0.7, 0.5, 0.3)
        layer.ellipse(base, 0.5, 0.5, 0.42, 0.3)
        for x, y, r in ((0.3, 0.38, 0.07), (0.52, 0.27, 0.08), (0.72, 0.4, 0.06), (0.43, 0.5, 0.04)):
            layer.circle((255, 245, 235), (x, y), r)
    p.clipped(mask, paint)
    p.rect(dark, 0.08, 0.47, 0.84, 0.045, 0.02)


def fox(p, c):
    base, dark, light = tones(c)
    p.poly(base, [(0.1, 0.08), (0.37, 0.28), (0.63, 0.28), (0.9, 0.08), (0.89, 0.52), (0.5, 0.92), (0.11, 0.52)])
    p.poly((70, 45, 40), [(0.15, 0.2), (0.3, 0.3), (0.17, 0.4)])
    p.poly((70, 45, 40), [(0.85, 0.2), (0.7, 0.3), (0.83, 0.4)])
    p.poly((255, 248, 238), [(0.11, 0.52), (0.34, 0.6), (0.5, 0.92)])
    p.poly((255, 248, 238), [(0.89, 0.52), (0.66, 0.6), (0.5, 0.92)])
    p.poly((255, 248, 238), [(0.5, 0.58), (0.4, 0.74), (0.5, 0.92), (0.6, 0.74)])
    p.ellipse((40, 28, 36), 0.35, 0.47, 0.045, 0.06)
    p.ellipse((40, 28, 36), 0.65, 0.47, 0.045, 0.06)
    p.circle((255, 255, 255), (0.36, 0.45), 0.014)
    p.circle((255, 255, 255), (0.66, 0.45), 0.014)
    p.circle((40, 28, 36), (0.5, 0.9), 0.05)


def owl(p, c):
    base, dark, light = tones(c)
    p.poly(dark, [(0.2, 0.1), (0.4, 0.22), (0.24, 0.34)])
    p.poly(dark, [(0.8, 0.1), (0.6, 0.22), (0.76, 0.34)])
    p.ellipse(base, 0.5, 0.56, 0.34, 0.38)
    p.ellipse(light, 0.5, 0.68, 0.2, 0.2)
    p.ellipse(dark, 0.17, 0.62, 0.08, 0.2)
    p.ellipse(dark, 0.83, 0.62, 0.08, 0.2)
    for x in (0.43, 0.5, 0.57):
        p.path(theme.mix(c, (255, 255, 255), 0.3), [(x - 0.03, 0.66), (x, 0.7), (x + 0.03, 0.66)], 0.018)
    for x in (0.37, 0.63):
        p.circle((250, 250, 255), (x, 0.42), 0.14)
        p.circle((255, 190, 60), (x, 0.42), 0.085)
        p.circle((30, 30, 60), (x, 0.42), 0.05)
    p.poly((255, 175, 60), [(0.45, 0.5), (0.55, 0.5), (0.5, 0.6)])
    p.rect((255, 175, 60), 0.36, 0.9, 0.1, 0.05, 0.02)
    p.rect((255, 175, 60), 0.54, 0.9, 0.1, 0.05, 0.02)


def fish(p, c):
    base, dark, light = tones(c)
    p.poly(dark, [(0.68, 0.5), (0.93, 0.26), (0.9, 0.5), (0.93, 0.74)])
    p.poly(dark, [(0.35, 0.34), (0.5, 0.16), (0.62, 0.36)])
    p.poly(dark, [(0.4, 0.66), (0.5, 0.82), (0.6, 0.64)])
    p.ellipse(base, 0.42, 0.5, 0.35, 0.22)
    def mask(m):
        m.ellipse((255, 255, 255, 255), 0.42, 0.5, 0.35, 0.22)
    def paint(layer):
        for x in (0.52, 0.62, 0.72):
            layer.rect(theme.mix(c, (255, 255, 255), 0.35), x - 0.025, 0.2, 0.05, 0.6)
        layer.ellipse(theme.mix(c, (255, 255, 255), 0.3), 0.36, 0.34, 0.2, 0.05)
    p.clipped(mask, paint)
    p.circle((255, 255, 255), (0.24, 0.45), 0.065)
    p.circle((25, 30, 60), (0.23, 0.45), 0.035)
    p.path(dark, [(0.14, 0.58), (0.19, 0.61), (0.24, 0.6)], 0.02)


def butterfly(p, c):
    base, dark, light = tones(c)
    wing2 = theme.mix(c, (255, 190, 80), 0.5)
    p.ellipse(base, 0.28, 0.33, 0.22, 0.2)
    p.ellipse(base, 0.72, 0.33, 0.22, 0.2)
    p.ellipse(wing2, 0.33, 0.67, 0.16, 0.17)
    p.ellipse(wing2, 0.67, 0.67, 0.16, 0.17)
    for x in (0.26, 0.74):
        p.circle(light, (x, 0.32), 0.07)
        p.circle(dark, (x, 0.32), 0.035)
    for x in (0.33, 0.67):
        p.circle(theme.mix(wing2, (255, 255, 255), 0.5), (x, 0.68), 0.05)
    p.ellipse((50, 35, 70), 0.5, 0.5, 0.045, 0.3)
    p.path((50, 35, 70), [(0.48, 0.22), (0.4, 0.08)], 0.02)
    p.path((50, 35, 70), [(0.52, 0.22), (0.6, 0.08)], 0.02)
    p.circle((50, 35, 70), (0.4, 0.08), 0.025)
    p.circle((50, 35, 70), (0.6, 0.08), 0.025)


def jellyfish(p, c):
    base, dark, light = tones(c)
    for i, x in enumerate((0.3, 0.4, 0.5, 0.6, 0.7)):
        off = 0.04 if i % 2 else -0.04
        p.path(theme.mix(c, (255, 255, 255), 0.25), [(x, 0.5), (x + off, 0.66), (x - off, 0.8), (x + off * 0.8, 0.92)], 0.03)
    def mask(m):
        m.ellipse((255, 255, 255, 255), 0.5, 0.42, 0.37, 0.34)
        m.rect((0, 0, 0, 0), 0, 0.42, 1, 0.6)
        m.rect((255, 255, 255, 255), 0.13, 0.42, 0.74, 0.1, 0.05)
    def paint(layer):
        layer.rect(base, 0, 0, 1, 1)
        layer.ellipse(dark, 0.5, 0.62, 0.4, 0.2)
        layer.ellipse(base, 0.5, 0.45, 0.36, 0.3)
        layer.circle(light, (0.36, 0.28), 0.06)
        for x in (0.42, 0.55, 0.66):
            layer.circle(light, (x, 0.4), 0.025)
    p.clipped(mask, paint)


def bee(p, c):
    base, dark, light = tones(c)
    p.ellipse((200, 235, 255, 190), 0.38, 0.22, 0.16, 0.12)
    p.ellipse((200, 235, 255, 190), 0.64, 0.2, 0.16, 0.12)
    def mask(m):
        m.ellipse((255, 255, 255, 255), 0.5, 0.58, 0.34, 0.27)
    def paint(layer):
        layer.rect(base, 0, 0, 1, 1)
        for x in (0.4, 0.55, 0.7):
            layer.rect((45, 35, 55), x, 0, 0.07, 1)
        layer.ellipse(theme.mix(c, (255, 255, 255), 0.5), 0.46, 0.4, 0.2, 0.05)
    p.clipped(mask, paint)
    p.poly((45, 35, 55), [(0.82, 0.58), (0.95, 0.6), (0.82, 0.64)])
    p.circle((45, 35, 55), (0.22, 0.58), 0.15)
    p.circle((255, 255, 255), (0.18, 0.55), 0.04)
    p.path((45, 35, 55), [(0.16, 0.45), (0.1, 0.34)], 0.02)
    p.path((45, 35, 55), [(0.24, 0.44), (0.24, 0.32)], 0.02)


def robot(p, c):
    base, dark, light = tones(c)
    p.line(dark, (0.5, 0.26), (0.5, 0.12), 0.035)
    p.circle((255, 110, 110), (0.5, 0.1), 0.055)
    p.rect(dark, 0.08, 0.44, 0.1, 0.18, 0.03)
    p.rect(dark, 0.82, 0.44, 0.1, 0.18, 0.03)
    p.rect(base, 0.17, 0.26, 0.66, 0.58, 0.1)
    p.rect(light, 0.17, 0.26, 0.66, 0.1, 0.05)
    p.rect((30, 36, 60), 0.26, 0.4, 0.48, 0.22, 0.05)
    p.rect((90, 240, 255), 0.31, 0.45, 0.14, 0.12, 0.03)
    p.rect((90, 240, 255), 0.55, 0.45, 0.14, 0.12, 0.03)
    for i in range(4):
        p.rect(dark, 0.3 + i * 0.1, 0.7, 0.05, 0.09, 0.02)


def rocket(p, c):
    base, dark, light = tones(c)
    p.poly((255, 160, 50), [(0.42, 0.8), (0.58, 0.8), (0.5, 0.98)])
    p.poly((255, 230, 120), [(0.45, 0.8), (0.55, 0.8), (0.5, 0.92)])
    p.poly((235, 70, 85), [(0.34, 0.5), (0.14, 0.8), (0.36, 0.72)])
    p.poly((235, 70, 85), [(0.66, 0.5), (0.86, 0.8), (0.64, 0.72)])
    p.poly(base, [(0.5, 0.04), (0.65, 0.24), (0.68, 0.5), (0.64, 0.8), (0.36, 0.8), (0.32, 0.5), (0.35, 0.24)])
    p.poly(dark, [(0.5, 0.04), (0.65, 0.24), (0.68, 0.5), (0.64, 0.8), (0.55, 0.8), (0.58, 0.5), (0.56, 0.2)])
    p.poly((235, 70, 85), [(0.5, 0.04), (0.65, 0.24), (0.35, 0.24)])
    p.circle((50, 70, 120), (0.5, 0.42), 0.1)
    p.circle((130, 220, 255), (0.5, 0.42), 0.075)
    p.circle((255, 255, 255), (0.47, 0.39), 0.025)
    p.rect((235, 70, 85), 0.34, 0.66, 0.32, 0.05)


def comet(p, c):
    base, dark, light = tones(c)
    for w, col in ((0.26, (110, 160, 255, 90)), (0.18, (140, 200, 255, 140)), (0.1, (210, 240, 255, 220))):
        p.poly(col, [(0.62 - w * 0.55, 0.38 + w * 0.15), (0.06, 0.94), (0.62 + w * 0.15, 0.38 + w * 0.55)])
    sphere(p, (0.64, 0.36), 0.22, base, (120, 180, 240), (255, 255, 255))
    for x, y in ((0.24, 0.2), (0.86, 0.72), (0.3, 0.52)):
        p.path(light, [(x - 0.04, y), (x + 0.04, y)], 0.02)
        p.path(light, [(x, y - 0.04), (x, y + 0.04)], 0.02)


def crown(p, c):
    base, dark, light = tones(c)
    p.poly(base, [(0.12, 0.74), (0.1, 0.3), (0.32, 0.5), (0.5, 0.2), (0.68, 0.5), (0.9, 0.3), (0.88, 0.74)])
    p.poly(light, [(0.1, 0.3), (0.32, 0.5), (0.2, 0.74), (0.12, 0.74)])
    p.rect(dark, 0.12, 0.72, 0.76, 0.14, 0.04)
    for x, col in ((0.3, (255, 90, 120)), (0.5, (90, 220, 255)), (0.7, (255, 90, 120))):
        p.circle(col, (x, 0.79), 0.04)
    for x, y in ((0.1, 0.28), (0.5, 0.17), (0.9, 0.28)):
        p.circle((255, 245, 200), (x, y), 0.055)


def drop(p, c):
    base, dark, light = tones(c)

    def outline(cx, cy, r, top):
        arc = [(cx + math.cos(a) * r, cy + math.sin(a) * r) for a in [i * math.pi / 14 for i in range(-3, 18)]]
        return [(cx, top)] + arc

    p.poly(dark, outline(0.5, 0.62, 0.31, 0.05))
    p.poly(base, outline(0.47, 0.6, 0.27, 0.1))
    p.ellipse(light, 0.36, 0.62, 0.045, 0.11)


def snowflake(p, c):
    base, dark, light = tones(c)
    for i in range(6):
        a = i * math.pi / 3 - math.pi / 2
        ca, sa = math.cos(a), math.sin(a)
        p.line(base, (0.5, 0.5), (0.5 + ca * 0.42, 0.5 + sa * 0.42), 0.05)
        for t in (0.55, 0.8):
            bx, by = 0.5 + ca * 0.42 * t, 0.5 + sa * 0.42 * t
            for s in (-1, 1):
                b = a + s * 0.9
                p.line(base, (bx, by), (bx + math.cos(b) * 0.13, by + math.sin(b) * 0.13), 0.035)
    p.circle(light, (0.5, 0.5), 0.07)


def shell(p, c):
    base, dark, light = tones(c)
    p.ellipse(dark, 0.5, 0.82, 0.38, 0.1)
    p.circle(base, (0.5, 0.5), 0.36)
    pts = [(0.5 + math.cos(a) * r, 0.5 + math.sin(a) * r)
           for a, r in ((t * 0.55, 0.33 * (1 - t / 28)) for t in range(0, 40))]
    p.path(dark, pts, 0.035)
    p.circle(light, (0.5, 0.5), 0.04)
    p.circle(light, (0.34, 0.34), 0.05)


def whale(p, c):
    base, dark, light = tones(c)
    p.path((150, 215, 255), [(0.4, 0.28), (0.4, 0.14)], 0.03)
    p.path((150, 215, 255), [(0.4, 0.14), (0.3, 0.08)], 0.03)
    p.path((150, 215, 255), [(0.4, 0.14), (0.5, 0.08)], 0.03)
    p.poly(dark, [(0.74, 0.58), (0.88, 0.34), (0.95, 0.36), (0.9, 0.52), (0.97, 0.7), (0.88, 0.7)])
    p.ellipse(base, 0.44, 0.6, 0.4, 0.26)
    def mask(m):
        m.ellipse((255, 255, 255, 255), 0.44, 0.6, 0.4, 0.26)
    def paint(layer):
        layer.ellipse(light, 0.4, 0.82, 0.4, 0.14)
    p.clipped(mask, paint)
    p.ellipse(dark, 0.45, 0.68, 0.1, 0.045)
    p.circle((255, 255, 255), (0.24, 0.52), 0.05)
    p.circle((25, 30, 70), (0.23, 0.52), 0.028)
    p.path(dark, [(0.12, 0.62), (0.2, 0.68), (0.3, 0.68)], 0.018)


# (draw function, colour)
SYMBOLS = [
    (planet_ring, (165, 120, 255)), (planet_band, (255, 120, 100)), (moon, (245, 235, 190)),
    (gem_diamond, (80, 215, 255)), (gem_hex, (60, 225, 150)), (leaf, (175, 235, 75)),
    (acorn, (200, 140, 80)), (pine, (70, 165, 100)), (flower, (255, 100, 190)),
    (mushroom, (255, 75, 85)), (fox, (255, 145, 55)), (owl, (140, 150, 255)),
    (fish, (40, 200, 200)), (butterfly, (255, 130, 170)), (jellyfish, (110, 175, 255)),
    (bee, (250, 225, 70)), (robot, (160, 180, 210)), (rocket, (235, 240, 255)),
    (comet, (190, 230, 255)), (crown, (255, 190, 60)), (drop, (60, 130, 255)),
    (snowflake, (170, 235, 250)), (shell, (255, 175, 130)), (whale, (100, 110, 240)),
]

_CACHE: dict = {}


def symbol_color(index: int):
    return SYMBOLS[index][1]


def symbol(index: int, size: int) -> pygame.Surface:
    """The symbol scaled to ``size`` px square (cached)."""
    key = (index, size)
    surf = _CACHE.get(key)
    if surf is None:
        big = _CACHE.get((index, 0))
        if big is None:
            fn, color = SYMBOLS[index]
            pen = Pen()
            fn(pen, color)
            big = pen.s
            _CACHE[(index, 0)] = big
        surf = pygame.transform.smoothscale(big, (size, size))
        _CACHE[key] = surf
    return surf
