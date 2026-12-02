"""Procedural sprites and sky layers for Neon Highway.

Every sprite is painted once with a supersampled canvas and then scaled to
the size needed on screen. Props follow the stage palette, cars are fixed.
"""

from __future__ import annotations

import math

import pygame

from ...gfx.text import vtext

# traffic body colours: (body, trim)
CAR_COLORS = [
    ((44, 190, 210), (170, 255, 255)),
    ((255, 140, 56), (255, 220, 150)),
    ((146, 96, 255), (214, 190, 255)),
    ((226, 232, 244), (140, 160, 200)),
    ((206, 232, 64), (246, 255, 170)),
    ((64, 116, 255), (160, 200, 255)),
    ((255, 72, 118), (255, 180, 200)),
]
TRUCK = 7
PLAYER_BODY = ((255, 56, 160), (80, 234, 255))


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


class Painter:
    """Supersampled canvas. Coordinates are in design units; ``out`` scales the final bitmap up."""

    def __init__(self, w, h, ss=3, out=1.0):
        self.w, self.h, self.ss, self.out = w, h, ss, out
        self.surf = pygame.Surface((int(w * ss), int(h * ss)), pygame.SRCALPHA)

    def _p(self, pts):
        s = self.ss
        return [(x * s, y * s) for x, y in pts]

    def poly(self, col, pts):
        pygame.draw.polygon(self.surf, col, self._p(pts))

    def rect(self, col, x, y, w, h, r=0):
        s = self.ss
        pygame.draw.rect(self.surf, col, (x * s, y * s, w * s, h * s), border_radius=int(r * s))

    def ellipse(self, col, x, y, w, h):
        s = self.ss
        pygame.draw.ellipse(self.surf, col, (x * s, y * s, w * s, h * s))

    def circle(self, col, c, r):
        s = self.ss
        pygame.draw.circle(self.surf, col, (c[0] * s, c[1] * s), max(1, r * s))

    def line(self, col, a, b, w):
        s = self.ss
        pygame.draw.line(self.surf, col, (a[0] * s, a[1] * s), (b[0] * s, b[1] * s), max(1, round(w * s)))

    def lines(self, col, pts, w):
        s = self.ss
        pygame.draw.lines(self.surf, col, False, self._p(pts), max(1, round(w * s)))

    def glow(self, col, c, r, strength=0.5):
        """Soft halo built from a few translucent discs, blended on top of what is already painted."""
        s = self.ss
        size = int(r * 2 * s) + 2
        layer = pygame.Surface((size, size), pygame.SRCALPHA)
        for i in range(5, 0, -1):
            a = int(255 * strength * (1 - i / 5) ** 1.5 * 0.5) + 6
            pygame.draw.circle(layer, (*col, a), (size // 2, size // 2), max(1, r * i / 5 * s))
        self.surf.blit(layer, (c[0] * s - size // 2, c[1] * s - size // 2))

    def done(self):
        return pygame.transform.smoothscale(self.surf, (int(self.w * self.out), int(self.h * self.out)))


# --------------------------------------------------------------------------- cars


def car_sprite(body, trim, lean=0, brake=False, player=False):
    """Rear view of a low sports sedan (design size 128x72)."""
    p = Painter(128, 72, 4, 2)
    sh = lean * 3.0
    # soft ground shadow and neon underglow
    p.ellipse((0, 0, 0, 120), 4, 56, 120, 14)
    p.ellipse((*trim, 90), 12, 60, 104, 9)
    # wheels
    for x in (10, 98):
        p.rect((12, 12, 20, 255), x, 44, 20, 22, 5)
        p.rect((48, 50, 66, 255), x + 3, 46, 3, 14, 1)
    dark = _shade(body, 0.55)
    # lower body
    p.rect(body, 5, 30, 118, 28, 7)
    p.rect(dark, 5, 48, 118, 10, 5)
    p.rect(_shade(body, 1.25), 9, 31, 110, 3, 1)
    # cabin
    p.poly(_shade(body, 0.85), [(24 + sh, 31), (104 + sh, 31), (92 + sh, 9), (36 + sh, 9)])
    # rear window with a coloured reflection
    p.poly((16, 22, 44, 255), [(29 + sh, 29), (99 + sh, 29), (89 + sh, 12), (39 + sh, 12)])
    p.poly((*trim, 70), [(36 + sh, 28), (52 + sh, 28), (60 + sh, 12), (46 + sh, 12)])
    p.line((255, 255, 255, 120), (92 + sh, 13), (98 + sh, 26), 1.4)
    # spoiler
    sp = trim if player else _shade(body, 0.7)
    p.rect(sp, 22 + sh, 6, 84, 5, 2)
    p.rect(_shade(sp, 0.6), 30 + sh, 10, 5, 8)
    p.rect(_shade(sp, 0.6), 93 + sh, 10, 5, 8)
    # tail lights
    lamp = (255, 255, 235) if brake else (255, 40, 72)
    for x in (8, 88):
        p.rect((120, 10, 30, 255), x, 35, 32, 9, 3)
        p.rect(lamp, x + 2, 36, 28, 6, 2)
        if brake:
            p.glow((255, 60, 90), (x + 16, 40), 16, 0.9)
        else:
            p.glow((255, 40, 70), (x + 16, 40), 11, 0.5)
    # centre light bar, plate and bumper
    p.rect((255, 40, 72) if not brake else (255, 200, 210), 42, 38, 44, 2.5, 1)
    p.rect((236, 240, 250), 53, 47, 22, 8, 1)
    p.rect((90, 100, 130), 55, 49, 18, 1.4)
    p.rect(_shade(body, 0.4), 8, 55, 112, 4, 2)
    if player:
        # racing stripe
        p.rect((*trim, 255), 60, 31, 8, 18)
        p.rect((*trim, 255), 25 + sh, 31, 78, 1.6)
    return p.done()


def truck_sprite():
    """A boxy lorry from behind (design size 128x96)."""
    p = Painter(128, 96, 4, 2)
    p.ellipse((0, 0, 0, 120), 4, 82, 120, 12)
    for x in (12, 96):
        p.rect((12, 12, 20, 255), x, 66, 20, 26, 5)
    p.rect((118, 130, 168), 8, 6, 112, 64, 4)
    p.rect((170, 184, 220), 8, 6, 112, 8, 4)
    for i in range(5):
        p.rect((86, 96, 132), 8 + i * 22.4, 14, 1.6, 56)
    p.rect((255, 150, 40), 8, 34, 112, 7)
    p.rect((255, 220, 140), 8, 36, 112, 1.5)
    p.rect((40, 44, 62), 14, 70, 100, 8, 2)
    p.rect((255, 40, 72), 12, 60, 18, 8, 2)
    p.rect((255, 40, 72), 98, 60, 18, 8, 2)
    p.glow((255, 40, 70), (21, 64), 11, 0.5)
    p.glow((255, 40, 70), (107, 64), 11, 0.5)
    for i in range(6):
        p.poly((255, 230, 60) if i % 2 == 0 else (30, 30, 40), [(14 + i * 17, 70), (22 + i * 17, 70), (16 + i * 17, 78),
                                                                (8 + i * 17, 78)])
    return p.done()


# --------------------------------------------------------------------------- props


def palm(c1, c2):
    """A neon palm: dark trunk, glowing fronds (design 96x160)."""
    p = Painter(96, 160, 3, 1.5)
    p.glow(c1, (50, 46), 34, 0.7)
    trunk = [(46, 158), (47, 130), (49, 100), (51, 70), (52, 48)]
    p.lines((34, 24, 56), trunk, 7)
    p.lines((*_mix(c2, (20, 14, 40), 0.4), 255), trunk, 3)
    for y in range(56, 150, 14):
        p.line((*c2, 255), (46 + (150 - y) * 0.04, y), (56 + (150 - y) * 0.04, y + 4), 1.3)
    cx, cy = 52, 48
    for k, ang in enumerate((-2.9, -2.35, -1.8, -1.35, -0.8, -0.25, 0.25, 2.9)):
        col = c1 if k % 2 == 0 else c2
        pts = []
        for t in range(0, 11):
            tt = t / 10
            x = cx + math.cos(ang) * 40 * tt
            y = cy + math.sin(ang) * 26 * tt + 34 * tt * tt - 6 * tt
            pts.append((x, y))
        p.lines((*_shade(col, 0.45), 255), pts, 5.5)
        p.lines((*col, 255), pts, 3)
        p.lines((255, 255, 255, 170), pts[1:8], 1.1)
    p.circle((*c1, 255), (cx, cy), 4)
    p.circle((255, 255, 255, 255), (cx, cy), 1.8)
    return p.done()


def post(c1, c2):
    """A tall lamp post topped with a neon bar (design 40x160)."""
    p = Painter(40, 160, 3, 1.5)
    p.glow(c1, (20, 20), 26, 0.8)
    p.rect((30, 28, 54), 18, 24, 5, 132, 1)
    p.rect((70, 78, 120), 18, 24, 1.4, 132)
    p.rect((26, 22, 44), 14, 150, 13, 10, 2)
    p.rect((28, 26, 48), 4, 18, 32, 6, 3)
    p.rect((*c1, 255), 5, 20, 30, 3.6, 2)
    p.rect((255, 255, 255, 255), 8, 20.8, 24, 1.4, 1)
    p.rect((*c2, 255), 17, 70, 6, 3, 1)
    p.rect((*c2, 255), 17, 100, 6, 3, 1)
    return p.done()


def sign(c1, c2, variant=0):
    """A neon billboard on two legs (design 128x112)."""
    p = Painter(128, 112, 3, 1.5)
    p.rect((30, 28, 54), 24, 66, 6, 46, 1)
    p.rect((30, 28, 54), 98, 66, 6, 46, 1)
    p.rect((*c1, 90), 3, 3, 122, 68, 7)
    p.rect((14, 12, 38), 6, 6, 116, 62, 5)
    p.rect((*c1, 255), 6, 6, 116, 62, 5)
    p.rect((14, 12, 38), 9, 9, 110, 56, 4)
    if variant == 0:
        p.poly((*c2, 255), [(14, 64), (50, 14), (74, 14), (38, 64)])
        p.poly((*c1, 255), [(46, 64), (82, 14), (96, 14), (60, 64)])
        p.circle((255, 240, 200, 255), (100, 30), 12)
    else:
        for i in range(5):
            p.rect((*(c1 if i % 2 else c2), 255), 16, 14 + i * 10, 96 - i * 12, 5, 2)
        p.circle((*c2, 255), (104, 44), 9)
    return p.done()


def chevron(c1, c2, right=True):
    """A dark panel with arrow chevrons warning of a sharp bend (design 96x96)."""
    p = Painter(96, 96, 3, 1.5)
    p.rect((30, 28, 54), 44, 60, 8, 36, 1)
    p.rect((*c2, 255), 4, 4, 88, 62, 6)
    p.rect((16, 14, 34), 8, 8, 80, 54, 4)
    for i in range(3):
        x = 20 + i * 22
        pts = [(x, 16), (x + 16, 37), (x, 58), (x + 9, 58), (x + 25, 37), (x + 9, 16)]
        col = c1 if i != 1 else (255, 255, 255)
        p.poly((*col, 255), pts)
    img = p.done()
    return img if right else pygame.transform.flip(img, True, False)


def pylon():
    p = Painter(28, 36, 4, 2)
    p.ellipse((0, 0, 0, 100), 1, 31, 26, 5)
    p.poly((255, 110, 40), [(14, 2), (23, 32), (5, 32)])
    p.poly((255, 255, 255), [(14, 11), (18, 20), (10, 20)])
    p.poly((255, 255, 255), [(10, 23), (18, 23), (19, 28), (9, 28)])
    p.rect((40, 40, 56), 3, 31, 22, 4, 1)
    p.glow((255, 150, 60), (14, 8), 9, 0.7)
    return p.done()


def gate(c1, c2, label, finish=False):
    """Checkpoint arch spanning the road (design 320x120)."""
    p = Painter(320, 120, 2, 1.5)
    p.glow(c1, (160, 28), 90, 0.4)
    for x in (4, 296):
        p.rect((24, 22, 44), x, 14, 20, 106, 2)
        p.rect((*c1, 255), x + 8, 14, 4, 106, 1)
        p.glow(c2, (x + 10, 20), 14, 0.7)
    p.rect((*c1, 255), 0, 6, 320, 46, 8)
    p.rect((12, 10, 30), 3, 9, 314, 40, 6)
    if finish:
        for i in range(40):
            for j in range(2):
                if (i + j) % 2 == 0:
                    p.rect((235, 238, 250), 4 + i * 7.85, 10 + j * 5, 7.85, 5)
    for i in range(16):
        p.rect((*(c2 if i % 2 else c1), 255), 4 + i * 19.6, 44, 19, 3)
    img = p.done()
    txt = vtext(label, 22, (255, 255, 255), 1.0)
    img.blit(txt, txt.get_rect(center=(img.get_width() // 2, 36)))
    return img


# --------------------------------------------------------------------------- sky


def _gradient(w, h, stops):
    """Vertical gradient from ``stops`` = [(pos 0..1, colour), ...]."""
    s = pygame.Surface((w, h))
    for y in range(h):
        t = y / max(1, h - 1)
        for i in range(len(stops) - 1):
            if stops[i][0] <= t <= stops[i + 1][0]:
                a, b = stops[i], stops[i + 1]
                k = (t - a[0]) / max(1e-6, b[0] - a[0])
                s.fill(_mix(a[1], b[1], k), (0, y, w, 1))
                break
    return s


def build_sky(pal, w, h, horizon, rng):
    """Return the sky layers: static gradient, sun, far mountains and a city skyline (the last three scroll)."""
    top, mid, hor = pal.sky
    bg = _gradient(w, horizon + 6, [(0, top), (0.55, mid), (1, hor)])
    # stars in the upper sky
    for _ in range(70):
        x, y = rng.randrange(w), rng.randrange(int(horizon * 0.55))
        b = rng.randint(120, 255)
        bg.set_at((x, y), (b, b, min(255, b + 20)))
    # horizon haze strip so the road melts into the sky
    haze = pygame.Surface((w, 22))
    for i in range(22):
        k = (1 - i / 22) ** 2
        haze.fill(tuple(int(c * k * 0.55) for c in hor), (0, i, w, 1))
    bg.blit(haze, (0, horizon - 20), special_flags=pygame.BLEND_RGB_ADD)

    # sun: gradient disc with retro cut-out stripes, halo behind it
    r = int(h * 0.2)
    sun = pygame.Surface((w, r * 2 + 40), pygame.SRCALPHA)
    cx, cy = w // 2, r + 20
    for i in range(14, 0, -1):
        rr = r + i * 4
        a = int(12 + (14 - i) * 1.4)
        pygame.draw.circle(sun, (*pal.sun[1], a), (cx, cy), rr)
    disc = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    for y in range(r * 2):
        disc.fill((*_mix(pal.sun[0], pal.sun[1], y / (r * 2)), 255), (0, y, r * 2, 1))
    mask = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    pygame.draw.circle(mask, (255, 255, 255, 255), (r, r), r)
    disc.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    for k in range(7):
        y = int(r * (0.9 + k * 0.17))
        disc.fill((0, 0, 0, 0), (0, y, r * 2, 1 + k))
    sun.blit(disc, (cx - r, cy - r))

    mount = pygame.Surface((w, int(h * 0.2)), pygame.SRCALPHA)
    mh = mount.get_height()
    phases = [rng.uniform(0, math.tau) for _ in range(4)]
    pts = []
    for x in range(0, w + 4, 4):
        a = x / w * math.tau
        y = (0.55 + 0.18 * math.sin(a * 2 + phases[0]) + 0.12 * math.sin(a * 5 + phases[1])
             + 0.08 * abs(math.sin(a * 9 + phases[2])) + 0.05 * math.sin(a * 17 + phases[3]))
        pts.append((x, mh * (1 - y * 0.9)))
    poly = [(0, mh + 2)] + pts + [(w, mh + 2)]
    pygame.draw.polygon(mount, (*pal.mountain[0], 255), poly)
    pygame.draw.lines(mount, (*pal.mountain[1], 90), False, pts, 5)
    pygame.draw.lines(mount, (*pal.mountain[1], 255), False, pts, 2)

    city = pygame.Surface((w, int(h * 0.15)), pygame.SRCALPHA)
    ch = city.get_height()
    x = 0
    while x < w:
        bw = rng.randint(9, 24)
        bh = rng.randint(int(ch * 0.25), ch - 2)
        for dx in (0, -w):
            pygame.draw.rect(city, (*pal.city[0], 255), (x + dx, ch - bh, bw, bh))
            pygame.draw.line(city, (*_mix(pal.city[0], pal.mountain[1], 0.5), 255), (x + dx, ch - bh), (x + dx + bw - 1, ch - bh))
            for wy in range(ch - bh + 3, ch - 2, 4):
                for wx in range(x + dx + 2, x + dx + bw - 2, 4):
                    if rng.random() < 0.42:
                        col = pal.city[1] if rng.random() < 0.7 else pal.city[2]
                        city.fill((*col, 255), (wx, wy, 2, 2))
        if rng.random() < 0.25:
            pygame.draw.line(city, (*pal.city[0], 255), (x + bw // 2, ch - bh), (x + bw // 2, ch - bh - 6))
        x += bw + rng.randint(0, 3)
    return bg, sun, mount, city
