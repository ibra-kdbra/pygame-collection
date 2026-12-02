"""Procedural sprites and background art for Sky Ace (all built once, supersampled, cached)."""

from __future__ import annotations

import math
import random

import pygame

from ...gfx import draw, theme

FW, FH = 480, 720

WHITE = (240, 246, 255)
HULL = (214, 226, 246)
HULL_SHADE = (138, 156, 196)
NAVY = (34, 44, 78)
GLASS = (130, 226, 255)

_SPR: dict = {}


class Painter:
    """Tiny supersampling canvas so every sprite has smooth edges."""

    def __init__(self, w, h, ss=3):
        self.w, self.h, self.ss = w, h, ss
        self.surf = pygame.Surface((w * ss, h * ss), pygame.SRCALPHA)

    def poly(self, col, pts):
        s = self.ss
        pygame.draw.polygon(self.surf, col, [(x * s, y * s) for x, y in pts])

    def circle(self, col, c, r, width=0):
        s = self.ss
        pygame.draw.circle(self.surf, col, (c[0] * s, c[1] * s), r * s, width * s if width else 0)

    def ellipse(self, col, rect):
        s = self.ss
        pygame.draw.ellipse(self.surf, col, tuple(v * s for v in rect))

    def rrect(self, col, rect, rad):
        s = self.ss
        pygame.draw.rect(self.surf, col, tuple(round(v * s) for v in rect), border_radius=round(rad * s))

    def line(self, col, a, b, width):
        s = self.ss
        pygame.draw.line(self.surf, col, (a[0] * s, a[1] * s), (b[0] * s, b[1] * s), max(1, round(width * s)))

    def mirror_poly(self, col, pts, cx):
        self.poly(col, pts)
        self.poly(col, [(2 * cx - x, y) for x, y in pts])

    def done(self):
        return pygame.transform.smoothscale(self.surf, (self.w, self.h))


def spr(name, factory):
    s = _SPR.get(name)
    if s is None:
        s = _SPR[name] = factory()
    return s


def flash_of(name: str, base: pygame.Surface) -> pygame.Surface:
    """White-hot copy of a sprite, used for the hit flash."""
    return spr(name + "!", lambda: _whiten(base))


def _whiten(base):
    s = base.copy()
    s.fill((150, 150, 150, 0), special_flags=pygame.BLEND_RGBA_ADD)
    return s


# --------------------------------------------------------------------------- player


def player_sprite(bank: int) -> pygame.Surface:
    """bank in -2..2: squeezes the jet horizontally to fake a roll."""
    def make():
        p = Painter(64, 72)
        p.mirror_poly(HULL_SHADE, [(27, 30), (1, 56), (3, 63), (28, 54)], 32)
        p.mirror_poly(HULL, [(27, 29), (5, 53), (7, 55), (28, 50)], 32)
        p.mirror_poly(theme.CYAN, [(23, 42), (8, 58), (11, 60), (25, 49)], 32)
        p.mirror_poly(HULL_SHADE, [(27, 56), (15, 68), (18, 71), (29, 66)], 32)
        p.poly(HULL_SHADE, [(32, 1), (39, 24), (41, 52), (36, 66), (28, 66), (23, 52), (25, 24)])
        p.poly(HULL, [(32, 3), (37, 24), (38, 52), (33, 62), (31, 62), (26, 52), (27, 24)])
        p.line(NAVY, (32, 36), (32, 62), 1.4)
        p.ellipse(NAVY, (27.5, 14, 9, 22))
        p.ellipse(GLASS, (28.6, 15.2, 6.8, 19))
        p.ellipse((230, 250, 255), (30, 16.5, 2.4, 8))
        p.rrect(NAVY, (26, 62, 5, 7), 2)
        p.rrect(NAVY, (33, 62, 5, 7), 2)
        out = p.done()
        k = abs(bank) / 2
        if bank:
            w = int(64 * (1 - 0.2 * k))
            out = pygame.transform.smoothscale(out, (w, 72))
            canvas = pygame.Surface((64, 72), pygame.SRCALPHA)
            canvas.blit(out, ((64 - w) // 2, 0))
            out = canvas
        return out
    return spr(("player", bank), make)


# --------------------------------------------------------------------------- enemies


def enemy_sprite(kind: str, variant: int = 0) -> pygame.Surface:
    def make():
        if kind == "weaver":
            p = Painter(44, 46)
            p.mirror_poly(theme.shade(theme.VIOLET, 0.55), [(22, 44), (3, 16), (10, 7), (22, 20)], 22)
            p.mirror_poly(theme.VIOLET, [(22, 40), (6, 16), (11, 10), (22, 22)], 22)
            p.mirror_poly(theme.PINK, [(14, 14), (5, 15), (9, 9)], 22)
            p.circle((28, 18, 42), (22, 22), 9)
            p.circle(theme.mix(theme.PINK, theme.WHITE, 0.4), (22, 22), 6)
            p.circle((255, 255, 255), (22, 21), 2.4)
            return p.done()
        if kind == "diver":
            p = Painter(42, 54)
            p.mirror_poly(theme.shade(theme.RED, 0.55), [(21, 52), (29, 22), (41, 8), (31, 6), (21, 14)], 21)
            p.mirror_poly(theme.RED, [(21, 47), (27, 22), (37, 10), (31, 9), (21, 18)], 21)
            p.mirror_poly(theme.ORANGE, [(12, 12), (4, 8), (10, 6)], 21)
            p.poly((30, 16, 28), [(21, 12), (26, 24), (21, 36), (16, 24)])
            p.poly(theme.AMBER, [(21, 18), (24, 25), (21, 32), (18, 25)])
            return p.done()
        if kind == "fighter":
            p = Painter(46, 44)
            p.mirror_poly(theme.shade(theme.ORANGE, 0.55), [(23, 42), (44, 18), (44, 5), (30, 14), (23, 8)], 23)
            p.mirror_poly(theme.ORANGE, [(23, 37), (40, 17), (40, 8), (30, 16), (23, 12)], 23)
            p.mirror_poly(theme.AMBER, [(33, 14), (40, 9), (40, 14)], 23)
            p.ellipse((30, 20, 34), (17, 14, 12, 18))
            p.ellipse(theme.AMBER, (19, 17, 8, 11))
            return p.done()
        if kind == "gunship":
            p = Painter(104, 88)
            hull = (72, 76, 120)
            p.mirror_poly(theme.shade(hull, 0.55), [(52, 84), (80, 52), (102, 44), (98, 22), (70, 30), (52, 12)], 52)
            p.mirror_poly(hull, [(52, 78), (78, 50), (96, 42), (93, 26), (70, 33), (52, 18)], 52)
            p.mirror_poly(theme.PINK, [(84, 46), (97, 41), (94, 30), (86, 34)], 52)
            p.circle(theme.shade(hull, 0.5), (52, 40), 21)
            p.circle(hull, (52, 40), 18)
            p.circle(theme.PINK, (52, 40), 11)
            p.circle(theme.mix(theme.PINK, theme.WHITE, 0.7), (52, 40), 6)
            for cx in (22, 82):
                p.rrect((26, 28, 44), (cx - 4, 36, 8, 28), 3)
                p.rrect(theme.AMBER, (cx - 2, 60, 4, 6), 2)
            return p.done()
        if kind == "turret_base":
            p = Painter(52, 52)
            p.circle((10, 18, 24, 140), (28, 30), 24)
            p.circle((64, 74, 108), (26, 26), 24)
            p.circle((92, 102, 146), (26, 26), 20)
            p.circle((52, 60, 94), (26, 26), 14)
            for k in range(8):
                a = k * math.tau / 8
                p.circle((150, 160, 196), (26 + math.cos(a) * 18, 26 + math.sin(a) * 18), 1.6)
            return p.done()
        if kind == "turret_cap":
            p = Painter(24, 24)
            p.circle((60, 30, 40), (12, 12), 10)
            p.circle(theme.RED, (12, 12), 8)
            p.circle(theme.mix(theme.RED, theme.WHITE, 0.6), (11, 11), 3)
            return p.done()
        if kind == "turret_gun":
            p = Painter(16, 40)
            p.rrect((30, 34, 58), (3, 0, 10, 36), 3)
            p.rrect((86, 94, 134), (4, 1, 8, 32), 3)
            p.rrect(theme.ORANGE, (5, 33, 6, 4), 2)
            return p.done()
        if kind == "boss":
            return _boss_sprite(variant)
        raise KeyError(kind)
    return spr((kind, variant), make)


def _boss_sprite(variant):
    w, h = 240, 160
    p = Painter(w, h, 2)
    if variant == 0:
        base, accent = (84, 40, 70), theme.RED
    else:
        base, accent = (52, 44, 110), theme.VIOLET
    dark = theme.shade(base, 0.55)
    light = theme.mix(base, theme.WHITE, 0.22)
    cx = w / 2
    # wings and prongs
    p.mirror_poly(dark, [(cx, 150), (cx - 70, 118), (cx - 116, 70), (cx - 118, 24), (cx - 80, 40), (cx - 46, 16)], cx)
    p.mirror_poly(base, [(cx, 142), (cx - 66, 112), (cx - 108, 68), (cx - 110, 32), (cx - 80, 46), (cx - 46, 24)], cx)
    p.mirror_poly(light, [(cx - 50, 40), (cx - 104, 34), (cx - 100, 52), (cx - 64, 56)], cx)
    p.mirror_poly(accent, [(cx - 82, 60), (cx - 108, 40), (cx - 108, 62)], cx)
    # cannon pods
    for sx in (-1, 1):
        px = cx + sx * 78
        p.rrect((30, 24, 44), (px - 11, 60, 22, 52), 8)
        p.rrect(dark, (px - 8, 64, 16, 44), 6)
        p.circle(accent, (px, 112), 6)
    # central hull
    p.poly(dark, [(cx, 154), (cx + 34, 110), (cx + 38, 30), (cx, 6), (cx - 38, 30), (cx - 34, 110)])
    p.poly(base, [(cx, 146), (cx + 29, 108), (cx + 32, 34), (cx, 14), (cx - 32, 34), (cx - 29, 108)])
    p.poly(light, [(cx, 22), (cx + 18, 40), (cx + 14, 54), (cx - 14, 54), (cx - 18, 40)])
    for i in range(5):
        y = 64 + i * 15
        p.line(dark, (cx - 24, y), (cx + 24, y), 3)
    p.circle(dark, (cx, 84), 22)
    p.circle(accent, (cx, 84), 17)
    p.circle(theme.mix(accent, theme.WHITE, 0.5), (cx, 84), 10)
    p.circle((255, 255, 255), (cx, 84), 4)
    out = p.done()
    return out


# --------------------------------------------------------------------------- bullets & pickups


def bullet_sprite(kind: str) -> pygame.Surface:
    def make():
        if kind == "orb":
            p = Painter(30, 30)
            p.circle((255, 80, 150, 70), (15, 15), 14)
            p.circle((255, 70, 120), (15, 15), 9)
            p.circle((255, 150, 190), (15, 15), 6.5)
            p.circle((255, 255, 255), (15, 15), 3.4)
            return p.done()
        if kind == "big":
            p = Painter(44, 44)
            p.circle((255, 120, 60, 70), (22, 22), 21)
            p.circle((255, 92, 48), (22, 22), 14)
            p.circle((90, 20, 28), (22, 22), 10)
            p.circle((255, 190, 100), (22, 22), 7)
            p.circle((255, 255, 240), (22, 22), 3.5)
            return p.done()
        if kind == "needle":
            p = Painter(14, 36)
            p.poly((255, 180, 70, 90), [(7, 35), (13, 14), (7, 0), (1, 14)])
            p.poly((255, 150, 60), [(7, 33), (11, 14), (7, 3), (3, 14)])
            p.poly((255, 240, 200), [(7, 30), (9, 14), (7, 7), (5, 14)])
            return p.done()
        if kind in ("shot", "shot_hot"):
            c = theme.CYAN if kind == "shot" else theme.AMBER
            p = Painter(14, 30)
            p.rrect((*c, 80), (1, 0, 12, 30), 6)
            p.rrect(c, (3.5, 3, 7, 24), 3.5)
            p.rrect((255, 255, 255), (5.2, 6, 3.6, 18), 1.8)
            return p.done()
        raise KeyError(kind)
    return spr(("bullet", kind), make)


def bullet_rotated(kind: str, angle: float) -> pygame.Surface:
    """Needles and shots tilted to their heading (angle in radians, 0 = pointing down)."""
    q = int(round(math.degrees(angle) / 10.0)) * 10
    return spr(("bulletrot", kind, q), lambda: pygame.transform.rotozoom(bullet_sprite(kind), q, 1.0))


PICKUPS = {
    "spread": (theme.LIME, "SPREAD"),
    "rapid": (theme.AMBER, "RAPID"),
    "shield": (theme.CYAN, "SHIELD"),
    "bomb": (theme.PINK, "BOMB"),
    "heart": (theme.RED, "REPAIR"),
}


def pickup_sprite(kind: str) -> pygame.Surface:
    def make():
        col = PICKUPS[kind][0]
        p = Painter(44, 44)
        p.circle((*col, 70), (22, 22), 21)
        p.circle(theme.shade(col, 0.55), (22, 22), 17)
        p.circle((16, 20, 38), (22, 22), 14.5)
        p.circle(col, (22, 22), 15, 2)
        if kind == "spread":
            for dx in (-9, 0, 9):
                p.line(col, (22, 31), (22 + dx, 13), 2.6)
        elif kind == "rapid":
            for dy in (-5, 5):
                p.poly(col, [(13, 21 + dy), (22, 12 + dy), (31, 21 + dy), (27, 22 + dy), (22, 17 + dy), (17, 22 + dy)])
        elif kind == "shield":
            p.poly(col, [(22, 11), (32, 15), (31, 24), (22, 33), (13, 24), (12, 15)])
            p.poly((16, 20, 38), [(22, 15), (28, 18), (27, 24), (22, 29), (17, 24), (16, 18)])
        elif kind == "bomb":
            p.circle(col, (22, 25), 9)
            p.line(col, (27, 18), (31, 12), 2.4)
            p.circle((255, 230, 140), (32, 11), 2.6)
            p.circle((255, 255, 255, 120), (19, 22), 2.6)
        else:
            p.poly(col, [(22, 32), (12, 22), (12, 16), (17, 12), (22, 16), (27, 12), (32, 16), (32, 22)])
        return p.done()
    return spr(("pickup", kind), make)


# --------------------------------------------------------------------------- background


def ocean_tile() -> pygame.Surface:
    """480x720 seamless (vertically) sea with islands and wave dashes."""
    def make():
        rnd = random.Random(11)
        surf = pygame.Surface((FW, FH))
        surf.blit(draw.hgradient((FW, FH), (12, 40, 78), (14, 48, 90)), (0, 0))
        layer = pygame.Surface((FW, FH), pygame.SRCALPHA)
        for _ in range(26):
            x, y, r = rnd.uniform(-40, FW), rnd.uniform(0, FH), rnd.uniform(40, 120)
            col = (22, 66, 112, 50) if rnd.random() < 0.55 else (6, 24, 52, 40)
            for dy in (-FH, 0, FH):
                pygame.draw.ellipse(layer, col, (x - r, y + dy - r * 0.55, r * 2, r * 1.1))
        surf.blit(layer, (0, 0))
        for _ in range(120):                                       # wave dashes
            x, y = rnd.uniform(0, FW), rnd.uniform(0, FH)
            ln = rnd.uniform(8, 22)
            for dy in (-FH, 0, FH):
                pygame.draw.line(surf, (36, 92, 140), (x, y + dy), (x + ln, y + dy), 2)
        # islands: sand rim, grass body, a few trees and a tiny landing strip
        for cx, cy, rr in ((120, 140, 54), (370, 330, 70), (190, 560, 46), (420, 640, 34)):
            for dy in (-FH, 0, FH):
                y0 = cy + dy
                if y0 + rr * 1.6 < 0 or y0 - rr * 1.6 > FH:
                    continue
                blobs = [(cx + rnd.uniform(-rr * 0.5, rr * 0.5), y0 + rnd.uniform(-rr * 0.35, rr * 0.35),
                          rr * rnd.uniform(0.5, 0.8)) for _ in range(6)]
                for bx, by, br in blobs:
                    pygame.draw.circle(surf, (28, 76, 120), (bx, by), br + 12)      # shallows
                for bx, by, br in blobs:
                    pygame.draw.circle(surf, (118, 128, 112), (bx, by), br + 4)      # sand
                for bx, by, br in blobs:
                    pygame.draw.circle(surf, (30, 92, 84), (bx, by), br)
                for bx, by, br in blobs:
                    pygame.draw.circle(surf, (38, 112, 96), (bx - br * 0.2, by - br * 0.2), br * 0.6)
                for _ in range(7):
                    tx, ty = cx + rnd.uniform(-rr * 0.8, rr * 0.8), y0 + rnd.uniform(-rr * 0.4, rr * 0.4)
                    pygame.draw.circle(surf, (20, 70, 66), (tx, ty), rnd.uniform(4, 8))
        return surf
    return spr("ocean", make)


def cloud_sprite(i: int, shadow: bool = False) -> pygame.Surface:
    def make():
        rnd = random.Random(40 + i)
        w, h = 150, 92
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        puffs = [(rnd.uniform(34, w - 34), rnd.uniform(30, h - 28), rnd.uniform(15, 27)) for _ in range(7)]
        for x, y, r in puffs:
            pygame.draw.circle(s, (6, 14, 34) if shadow else (150, 176, 220), (x, y + 6), r)
        for x, y, r in puffs:
            pygame.draw.circle(s, (6, 14, 34) if shadow else (196, 214, 244), (x, y), r)
        if not shadow:
            for x, y, r in puffs:
                pygame.draw.circle(s, (236, 244, 255), (x - r * 0.2, y - r * 0.3), r * 0.55)
        s.set_alpha(70 if shadow else 120)
        return s
    return spr(("cloud", i, shadow), make)


def heart_surface(size: int, full: bool) -> pygame.Surface:
    def make():
        p = Painter(size, size)
        s = size
        pts = [(s / 2, s * 0.92), (s * 0.08, s * 0.46), (s * 0.08, s * 0.28), (s * 0.24, s * 0.1), (s / 2, s * 0.3),
               (s * 0.76, s * 0.1), (s * 0.92, s * 0.28), (s * 0.92, s * 0.46)]
        col = theme.RED if full else (60, 66, 96)
        p.poly(col, pts)
        if full:
            p.circle((255, 200, 210), (s * 0.3, s * 0.3), s * 0.08)
        return p.done()
    return spr(("heart", size, full), make)
