"""Procedural art for Grove Quest: palettes, tiles, room baking and sprites.

Everything is drawn once (at 2x and scaled down for clean edges) and cached,
so a frame only ever blits ready-made surfaces. Rooms are baked into one
opaque 1280x640 image per palette; only animated bits are drawn on top.
"""

from __future__ import annotations

import math
import random

import pygame

from ...gfx import draw
from . import world as W

T = W.TILE

# --------------------------------------------------------------------------- palettes
_FOREST = {
    False: dict(
        g1=(78, 74, 104), g2=(70, 66, 96), g3=(58, 54, 84), gh=(102, 98, 134), p1=(124, 114, 136), p2=(104, 96, 118),
        pe=(84, 76, 98), trunk=(70, 52, 74), trunk_dk=(46, 36, 58), leaf_dk=(44, 36, 72), leaf=(66, 56, 100),
        leaf_hi=(100, 88, 142), w1=(62, 64, 128), w2=(46, 48, 102), wh=(150, 160, 232), shore=(130, 134, 196),
        bush_dk=(50, 38, 80), bush=(78, 62, 112), bush_hi=(116, 96, 156), rock=(114, 112, 130), rock_dk=(78, 76, 96),
        rock_hi=(152, 150, 170), wall=(102, 98, 124), wall_dk=(66, 62, 90), wall_hi=(138, 132, 164),
        spore=(220, 100, 230), f1=(206, 120, 232), f2=(150, 226, 240), moss=(70, 88, 90)),
    True: dict(
        g1=(98, 178, 88), g2=(86, 164, 78), g3=(66, 138, 70), gh=(142, 208, 106), p1=(220, 194, 136), p2=(200, 172, 116),
        pe=(170, 146, 98), trunk=(118, 80, 50), trunk_dk=(84, 56, 36), leaf_dk=(36, 108, 62), leaf=(58, 148, 74),
        leaf_hi=(128, 206, 98), w1=(72, 164, 228), w2=(46, 126, 202), wh=(210, 242, 255), shore=(236, 240, 214),
        bush_dk=(40, 112, 58), bush=(70, 162, 72), bush_hi=(132, 210, 98), rock=(158, 158, 166), rock_dk=(112, 112, 124),
        rock_hi=(204, 204, 210), wall=(156, 148, 152), wall_dk=(112, 104, 114), wall_hi=(204, 196, 196),
        spore=(255, 236, 130), f1=(255, 214, 90), f2=(255, 255, 255), moss=(96, 150, 84)),
}
_DUNGEON = {
    False: dict(
        g1=(56, 52, 76), g2=(48, 44, 68), g3=(36, 33, 52), gh=(76, 72, 100), p1=(72, 62, 92), p2=(60, 52, 80),
        pe=(40, 34, 56), trunk=(70, 52, 74), trunk_dk=(46, 36, 58), leaf_dk=(44, 36, 72), leaf=(66, 56, 100),
        leaf_hi=(100, 88, 142), w1=(46, 50, 112), w2=(32, 34, 86), wh=(120, 130, 210), shore=(100, 104, 170),
        bush_dk=(50, 38, 80), bush=(78, 62, 112), bush_hi=(116, 96, 156), rock=(100, 98, 120), rock_dk=(66, 64, 86),
        rock_hi=(138, 136, 160), wall=(92, 86, 120), wall_dk=(54, 50, 78), wall_hi=(128, 120, 160),
        spore=(220, 100, 230), f1=(206, 120, 232), f2=(150, 226, 240), moss=(70, 88, 90)),
    True: dict(
        g1=(112, 124, 108), g2=(100, 114, 98), g3=(78, 94, 80), gh=(146, 158, 136), p1=(160, 140, 108), p2=(140, 122, 94),
        pe=(100, 88, 70), trunk=(118, 80, 50), trunk_dk=(84, 56, 36), leaf_dk=(36, 108, 62), leaf=(58, 148, 74),
        leaf_hi=(128, 206, 98), w1=(72, 164, 228), w2=(46, 126, 202), wh=(210, 242, 255), shore=(220, 230, 210),
        bush_dk=(40, 112, 58), bush=(70, 162, 72), bush_hi=(132, 210, 98), rock=(158, 158, 166), rock_dk=(112, 112, 124),
        rock_hi=(204, 204, 210), wall=(150, 156, 146), wall_dk=(100, 108, 98), wall_hi=(196, 204, 190),
        spore=(255, 236, 130), f1=(255, 214, 90), f2=(255, 255, 255), moss=(96, 150, 84)),
}


def palette(dungeon: bool, restored: bool) -> dict:
    return (_DUNGEON if dungeon else _FOREST)[bool(restored)]


class Cv:
    """Small supersampled canvas: draw at 2x, scale down once for smooth edges."""

    def __init__(self, w, h, k=2, oy=0):
        self.w, self.h, self.k, self.oy = w, h, k, oy
        self.s = pygame.Surface((w * k, h * k), pygame.SRCALPHA)

    def circle(self, col, x, y, r):
        pygame.draw.circle(self.s, col, (x * self.k, (y + self.oy) * self.k), max(1, r * self.k))

    def ell(self, col, cx, cy, rx, ry):
        k = self.k
        pygame.draw.ellipse(self.s, col, pygame.Rect(round((cx - rx) * k), round((cy + self.oy - ry) * k),
                                                     max(2, round(rx * 2 * k)), max(2, round(ry * 2 * k))))

    def rect(self, col, x, y, w, h, rad=0):
        k = self.k
        pygame.draw.rect(self.s, col, pygame.Rect(round(x * k), round((y + self.oy) * k), round(w * k), round(h * k)),
                         border_radius=round(rad * k))

    def poly(self, col, pts):
        pygame.draw.polygon(self.s, col, [(x * self.k, (y + self.oy) * self.k) for x, y in pts])

    def line(self, col, a, b, w=1):
        k, oy = self.k, self.oy
        pygame.draw.line(self.s, col, (a[0] * k, (a[1] + oy) * k), (b[0] * k, (b[1] + oy) * k), max(1, round(w * k)))

    def done(self):
        out = pygame.transform.smoothscale(self.s, (self.w, self.h))
        return _fast(out)


def _fast(s):
    try:
        return s.convert_alpha()
    except pygame.error:
        return s


def flash_copy(s, amount=170):
    """White-hot copy of a sprite for hit flashes."""
    out = s.copy()
    out.fill((amount, amount, amount, 0), special_flags=pygame.BLEND_RGB_ADD)
    return out


def tint_copy(s, color):
    out = s.copy()
    out.fill((*color, 0), special_flags=pygame.BLEND_RGB_ADD)
    return out


def shade(c, f):
    if f >= 1:
        return tuple(min(255, int(v + (255 - v) * (f - 1))) for v in c[:3])
    return tuple(int(v * f) for v in c[:3])


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# --------------------------------------------------------------------------- tiles
_TILESETS: dict = {}


def _soft_shadow(w, h, alpha=70):
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for i in range(4):
        k = 1 - i * 0.2
        r = pygame.Rect(0, 0, int(w * k), int(h * k))
        r.center = (w // 2, h // 2)
        pygame.draw.ellipse(s, (8, 6, 22, int(alpha / 3.2)), r)
    return s


def _ground(P, v, dungeon):
    s = pygame.Surface((T, T))
    rnd = random.Random(v * 131 + (7 if dungeon else 3))
    s.fill(P["g1"])
    if dungeon:
        pygame.draw.rect(s, P["g3"], (0, 0, T, T), 1)
        pygame.draw.line(s, P["gh"], (1, 1), (T - 2, 1))
        pygame.draw.line(s, P["gh"], (1, 1), (1, T - 2))
        for _ in range(6):
            x, y = rnd.randint(6, 56), rnd.randint(6, 56)
            pygame.draw.circle(s, P["g2"], (x, y), rnd.randint(3, 7))
        for _ in range(4):
            x, y = rnd.randint(6, 56), rnd.randint(6, 56)
            s.fill(P["g3"], (x, y, rnd.randint(2, 4), 1))
        if v % 4 == 1:
            pygame.draw.line(s, P["g3"], (10, 14), (24, 30), 1)
            pygame.draw.line(s, P["g3"], (24, 30), (22, 44), 1)
        if v % 4 == 2:
            for _ in range(4):
                pygame.draw.circle(s, P["moss"], (rnd.randint(8, 54), rnd.randint(8, 54)), rnd.randint(2, 4))
        return s
    for _ in range(5):
        x, y = rnd.randint(8, 40), rnd.randint(8, 44)
        pygame.draw.ellipse(s, P["g2"] if rnd.random() < 0.6 else P["gh"], (x, y, rnd.randint(14, 24), rnd.randint(8, 14)))
    # blend the blobs back with the base so the pattern stays soft
    soft = pygame.Surface((T, T))
    soft.fill(P["g1"])
    s.set_alpha(150)
    soft.blit(s, (0, 0))
    s = soft
    for _ in range(16):
        x, y = rnd.randint(3, 60), rnd.randint(5, 60)
        col = P["g3"] if rnd.random() < 0.6 else P["gh"]
        pygame.draw.line(s, col, (x, y), (x + rnd.randint(-1, 1), y - rnd.randint(2, 4)), 1)
    k = v % 6
    if k == 1:
        for _ in range(3):
            x, y = rnd.randint(8, 54), rnd.randint(10, 54)
            col = P["f1"] if rnd.random() < 0.5 else P["f2"]
            pygame.draw.circle(s, col, (x, y), 2)
            pygame.draw.circle(s, P["spore"], (x, y), 1)
    elif k == 2:
        for _ in range(3):
            x, y = rnd.randint(8, 54), rnd.randint(8, 54)
            pygame.draw.ellipse(s, P["rock_dk"], (x, y + 1, 6, 3))
            pygame.draw.ellipse(s, P["rock"], (x, y, 6, 3))
    elif k == 3 and P["g1"][1] < 120:
        # corruption: dark thorn sprigs with a faint violet glow
        x, y = rnd.randint(14, 48), rnd.randint(16, 48)
        for a in (-0.7, 0.0, 0.7):
            pygame.draw.line(s, (34, 24, 52), (x, y), (x + math.sin(a) * 9, y - math.cos(a) * 11), 2)
            pygame.draw.circle(s, P["spore"], (x + math.sin(a) * 9, y - math.cos(a) * 11), 1)
    elif k == 3:
        x, y = rnd.randint(14, 48), rnd.randint(16, 48)
        for dx, dy in ((0, 0), (5, 2), (-4, 3)):
            pygame.draw.circle(s, P["g3"], (x + dx, y + dy), 3)
            pygame.draw.circle(s, P["gh"], (x + dx - 1, y + dy - 1), 1)
    return s


def _path(P, mask, v, dungeon):
    s = pygame.Surface((T, T))
    rnd = random.Random(v * 53 + 11)
    s.fill(P["p1"])
    for _ in range(9):
        x, y = rnd.randint(4, 58), rnd.randint(4, 58)
        pygame.draw.ellipse(s, P["p2"], (x, y, rnd.randint(4, 9), rnd.randint(3, 5)))
    for _ in range(7):
        x, y = rnd.randint(4, 58), rnd.randint(4, 58)
        s.fill(P["pe"], (x, y, 2, 1))
    if dungeon:
        pygame.draw.rect(s, P["pe"], (0, 0, T, T), 1)
        pygame.draw.rect(s, P["p2"], (8, 8, T - 16, T - 16), 1)
    # grassy fringe where the path meets the ground
    edge = [(1, (0, 0, T, 0)), (2, (T, 0, T, T)), (4, (0, T, T, T)), (8, (0, 0, 0, T))]
    if not dungeon:
        for bit, (x0, y0, x1, y1) in edge:
            if mask & bit:
                n = 8
                for i in range(n + 1):
                    x = x0 + (x1 - x0) * i / n
                    y = y0 + (y1 - y0) * i / n
                    col = P["g2"] if i % 2 else P["g1"]
                    pygame.draw.circle(s, col, (x, y), rnd.randint(4, 7))
                    pygame.draw.circle(s, P["g3"], (x, y), 1)
    return s


def _water(P, mask, dungeon):
    s = pygame.Surface((T, T))
    s.fill(P["w1"])
    rnd = random.Random(5)
    for _ in range(5):
        x, y = rnd.randint(2, 40), rnd.randint(2, 50)
        pygame.draw.ellipse(s, P["w2"], (x, y, rnd.randint(14, 24), rnd.randint(8, 12)))
    soft = pygame.Surface((T, T))
    soft.fill(P["w1"])
    s.set_alpha(130)
    soft.blit(s, (0, 0))
    s = soft
    foam = pygame.Surface((T, T), pygame.SRCALPHA)
    for bit, rect in ((1, (0, 0, T, 7)), (2, (T - 7, 0, 7, T)), (4, (0, T - 7, T, 7)), (8, (0, 0, 7, T))):
        if mask & bit:
            pygame.draw.rect(foam, (*P["shore"], 230), rect)
            inner = (rect[0] + (0 if bit in (1, 4) else (7 if bit == 8 else -7)),
                     rect[1] + (0 if bit in (2, 8) else (7 if bit == 1 else -7)), rect[2], rect[3])
            pygame.draw.rect(foam, (*P["wh"], 90), inner)
    s.blit(foam, (0, 0))
    return s


def _ripples(P, frames=6):
    out = []
    for f in range(frames):
        s = pygame.Surface((T, T), pygame.SRCALPHA)
        for i in range(3):
            ph = (f / frames + i / 3) % 1.0
            y = 10 + i * 18
            x = 8 + 22 * ph
            a = int(120 * math.sin(ph * math.pi))
            pygame.draw.line(s, (*P["wh"], a), (x, y), (x + 14, y), 2)
            pygame.draw.line(s, (*P["wh"], a // 2), (x + 20, y + 5), (x + 28, y + 5), 1)
        out.append(s)
    return out


def _tuft(P, sway, size):
    c = Cv(26, 26)
    cols = [P["g3"], P["leaf"], P["gh"]]
    for i, a in enumerate((-0.5, -0.15, 0.2, 0.55)):
        h = (13 + (i % 2) * 4) * size
        tip = (13 + math.sin(a) * 5 + sway * (0.5 + i * 0.25) * 2.6, 22 - math.cos(a) * h)
        c.line(cols[i % 3], (13 + a * 4, 23), tip, 2)
    return c.done()


def _tree(P, v):
    c = Cv(96, 104)
    rnd = random.Random(v * 17 + 1)
    c.rect(P["trunk_dk"], 39, 62, 18, 36, 5)
    c.rect(P["trunk"], 39, 62, 12, 36, 5)
    c.poly(P["trunk_dk"], [(36, 98), (32, 102), (46, 98)])
    c.poly(P["trunk_dk"], [(60, 98), (66, 102), (52, 98)])
    lobes = [(48, 50, 30), (28, 56, 22), (68, 56, 22), (34, 34, 22), (62, 34, 22), (48, 26, 21)]
    jit = [(rnd.uniform(-2, 2), rnd.uniform(-2, 2)) for _ in lobes]
    for (x, y, r), (jx, jy) in zip(lobes, jit, strict=True):
        c.circle(P["leaf_dk"], x + jx + 2, y + jy + 4, r)
    for (x, y, r), (jx, jy) in zip(lobes, jit, strict=True):
        c.circle(P["leaf"], x + jx - 1, y + jy - 1, r - 2)
    for (x, y, r), (jx, jy) in zip(lobes, jit, strict=True):
        c.circle(P["leaf_hi"], x + jx - 7, y + jy - 8, r * 0.5)
    for _ in range(26):
        a, d = rnd.uniform(0, math.tau), rnd.uniform(4, 32)
        x, y = 48 + math.cos(a) * d, 42 + math.sin(a) * d * 0.9
        c.circle(P["leaf_dk"] if rnd.random() < 0.5 else P["leaf_hi"], x, y, rnd.uniform(1.4, 3))
    if P["g1"][1] < 120:
        for _ in range(3):
            a, d = rnd.uniform(0, math.tau), rnd.uniform(6, 26)
            x, y = 48 + math.cos(a) * d, 42 + math.sin(a) * d * 0.8
            c.circle((*P["spore"],), x, y, 2.2)
            c.circle((255, 220, 255), x, y, 1)
    return c.done()


def _bush(P, v):
    c = Cv(T, T)
    rnd = random.Random(v * 29 + 4)
    c.ell((0, 0, 0, 0), 32, 50, 1, 1)
    for x, y, r in ((22, 40, 15), (42, 40, 15), (32, 32, 17)):
        c.circle(P["bush_dk"], x + 1, y + 3, r)
    for x, y, r in ((22, 40, 14), (42, 40, 14), (32, 32, 16)):
        c.circle(P["bush"], x - 1, y - 1, r)
    for x, y, r in ((26, 32, 7), (40, 36, 6), (30, 42, 5)):
        c.circle(P["bush_hi"], x - 2, y - 3, r)
    berry = (255, 110, 150) if P["g1"][1] > 120 else P["spore"]
    for _ in range(4):
        c.circle(berry, rnd.randint(18, 46), rnd.randint(30, 48), 2)
    return c.done()


def _rock(P, v):
    c = Cv(T, T)
    pts = [(10, 50), (6, 36), (16, 20), (34, 14), (50, 22), (58, 38), (52, 52)]
    c.poly(P["rock_dk"], [(x + 1, y + 2) for x, y in pts])
    c.poly(P["rock"], pts)
    c.poly(P["rock_hi"], [(16, 20), (34, 14), (44, 20), (30, 28), (18, 34)])
    c.poly(P["rock_dk"], [(30, 30), (50, 30), (58, 38), (52, 52), (34, 50)])
    c.line(P["rock_dk"], (22, 40), (30, 48), 1.5)
    return c.done()


def _wall(P, front, v, crack=False, dungeon=False):
    s = pygame.Surface((T, T), pygame.SRCALPHA)
    h = T - 14 if front else T
    s.fill(P["wall"], (0, 0, T, h))
    rnd = random.Random(v)
    # brick courses
    rows = max(2, h // 16)
    for i in range(rows + 1):
        y = i * (h // rows)
        pygame.draw.line(s, P["wall_dk"], (0, y), (T, y), 1)
        off = 0 if i % 2 else 16
        for x in range(off, T, 32):
            pygame.draw.line(s, P["wall_dk"], (x, y), (x, min(h, y + h // rows)), 1)
    pygame.draw.line(s, P["wall_hi"], (0, 0), (T, 0), 2)
    for _ in range(4):
        x, y = rnd.randint(2, 56), rnd.randint(2, max(3, h - 6))
        s.fill(P["wall_hi"] if rnd.random() < 0.5 else P["wall_dk"], (x, y, 5, 2))
    if front:
        s.fill(P["wall_dk"], (0, h, T, 14))
        pygame.draw.line(s, shade(P["wall_dk"], 0.6), (0, h), (T, h), 1)
        for x in range(0, T, 20):
            pygame.draw.line(s, shade(P["wall_dk"], 0.7), (x, h), (x, T), 1)
        pygame.draw.line(s, shade(P["wall_dk"], 0.5), (0, T - 1), (T, T - 1), 2)
    if not dungeon and P["g1"][1] > 120:
        for _ in range(5):
            s.fill(P["moss"], (rnd.randint(0, 58), rnd.choice((0, 1, h - 4)), rnd.randint(4, 9), 3))
    if crack:
        pts = [(34, 0), (28, 14), (38, 24), (26, 36), (34, h)]
        pygame.draw.lines(s, (24, 20, 36), False, pts, 3)
        pygame.draw.lines(s, (150, 120, 190), False, [(x + 1, y) for x, y in pts], 1)
        pygame.draw.circle(s, P["wall_hi"], (46, 22), 2)
    return s


def _chest(P, opened):
    c = Cv(T, T)
    c.ell((0, 0, 0, 90), 32, 52, 24, 7)
    wood, wood_dk, band = (150, 92, 52), (98, 58, 36), (236, 190, 80)
    c.rect(wood_dk, 10, 28, 44, 24, 4)
    c.rect(wood, 10, 28, 44, 20, 4)
    if opened:
        c.rect(wood_dk, 10, 12, 44, 14, 4)
        c.rect((255, 214, 110), 14, 26, 36, 5, 2)
        c.rect(shade(wood, 1.1), 10, 8, 44, 10, 4)
    else:
        c.rect(shade(wood, 1.12), 10, 16, 44, 16, 6)
        c.rect(wood_dk, 10, 28, 44, 2)
        c.rect(band, 28, 26, 8, 10, 2)
        c.circle((90, 60, 30), 32, 31, 2)
    c.rect(band, 12, 16 if not opened else 8, 5, 34 if not opened else 40, 1)
    c.rect(band, 47, 16 if not opened else 8, 5, 34 if not opened else 40, 1)
    return c.done()


def _door(P, kind):
    c = Cv(T, T)
    c.rect(P["wall_dk"], 0, 0, T, T)
    c.rect(P["wall"], 3, 3, T - 6, T - 6, 4)
    c.rect(P["wall_hi"], 3, 3, T - 6, 5, 3)
    if kind == W.DOOR:
        c.circle((236, 190, 80), 32, 28, 9)
        c.circle((70, 50, 30), 32, 28, 4)
        c.rect((70, 50, 30), 30, 28, 4, 12)
    elif kind == W.RING_GATE:
        c.rect((52, 34, 62), 3, 3, T - 6, T - 6, 4)
        for x in (12, 28, 44):
            c.line((84, 150, 90), (x, 2), (x + 6, 62), 3)
            c.line((130, 210, 120), (x + 2, 6), (x + 7, 50), 1)
        c.circle((120, 230, 160), 32, 32, 12)
        c.circle((52, 34, 62), 32, 32, 8)
        c.circle((220, 255, 200), 32, 32, 3)
    else:
        c.rect((84, 56, 40), 3, 3, T - 6, T - 6, 4)
        c.circle((230, 170, 60), 32, 32, 13)
        c.poly((70, 40, 20), [(32, 22), (40, 38), (24, 38)])
        c.line((70, 40, 20), (32, 38), (32, 46), 3)
    return c.done()


def _crystal(P, on):
    c = Cv(T, T)
    c.ell((0, 0, 0, 90), 32, 54, 20, 6)
    c.rect(P["rock_dk"], 16, 44, 32, 12, 3)
    c.rect(P["rock"], 16, 42, 32, 10, 3)
    base = (255, 214, 90) if on else (110, 120, 170)
    hi = (255, 250, 200) if on else (170, 180, 220)
    c.poly(shade(base, 0.7), [(32, 6), (46, 24), (40, 44), (24, 44), (18, 24)])
    c.poly(base, [(32, 6), (40, 24), (32, 44), (24, 44), (18, 24)])
    c.poly(hi, [(32, 10), (36, 24), (30, 36), (24, 24)])
    return c.done()


def _plate(P, on):
    c = Cv(T, T)
    c.rect(P["g3"], 10, 10, 44, 44, 8)
    c.rect(P["rock_dk"], 12, 12, 40, 40, 7)
    c.rect(P["rock"] if not on else shade(P["rock"], 0.85), 14, 14 if not on else 15, 36, 34 if not on else 33, 6)
    col = (255, 214, 90) if on else (120, 120, 150)
    c.circle(col, 32, 32, 8)
    c.circle(shade(col, 1.4), 32, 30, 4)
    return c.done()


def _gate(P, open_):
    c = Cv(T, T)
    if open_:
        for x in (12, 28, 44):
            c.circle((70, 50, 70), x + 3, 54, 4)
        return c.done()
    c.rect(P["wall_dk"], 0, 52, T, 12)
    for x in (8, 22, 36, 50):
        c.line((60, 40, 70), (x, 8), (x, 60), 6)
        c.line((150, 110, 190), (x - 1, 10), (x - 1, 58), 2)
        c.poly((200, 120, 220), [(x - 5, 12), (x, 0), (x + 5, 12)])
    c.line((60, 40, 70), (4, 30), (60, 30), 4)
    return c.done()


def _spikes(P):
    c = Cv(T, T)
    c.rect(P["g3"], 6, 6, 52, 52, 4)
    for gx in range(3):
        for gy in range(3):
            x, y = 14 + gx * 18, 14 + gy * 18
            c.poly((60, 56, 72), [(x - 5, y + 7), (x, y - 8), (x + 5, y + 7)])
            c.poly((200, 200, 222), [(x - 1, y + 5), (x, y - 8), (x + 3, y + 5)])
    return c.done()


def _stairs(P, down):
    c = Cv(T, T)
    c.rect(P["wall_dk"], 0, 0, T, T)
    if down:
        c.rect((10, 8, 22), 6, 6, 52, 52, 6)
        for i in range(5):
            c.rect(shade((50, 44, 72), 0.6 + i * 0.12), 8 + i * 2, 10 + i * 9, 48 - i * 4, 9)
        c.rect((255, 200, 90, 60), 6, 6, 52, 3)
    else:
        for i in range(5):
            c.rect(shade(P["wall_hi"], 0.6 + i * 0.12), 6, 6 + i * 11, 52, 10)
        c.rect((255, 230, 150), 6, 54, 52, 4)
    return c.done()


def _tall(P, v):
    c = Cv(T, T)
    rnd = random.Random(v * 7 + 2)
    for _ in range(34):
        x = rnd.uniform(4, 60)
        y = rnd.uniform(18, 60)
        h = rnd.uniform(12, 24)
        col = (P["g3"], P["leaf"], P["gh"], P["leaf_dk"])[rnd.randint(0, 3)]
        c.line(col, (x, y), (x + rnd.uniform(-4, 4), y - h), 2.2)
    return c.done()


def _bridge(P, horizontal):
    c = Cv(T, T)
    wood, dk = (176, 120, 70), (112, 72, 44)
    if horizontal:
        c.rect(dk, 0, 4, T, 8)
        c.rect(dk, 0, 52, T, 8)
        for x in range(0, T, 16):
            c.rect(wood, x + 1, 8, 14, 48, 2)
            c.line(dk, (x + 15, 8), (x + 15, 56), 1)
        c.rect((90, 56, 36), 0, 3, T, 3)
        c.rect((90, 56, 36), 0, 58, T, 3)
    else:
        c.rect(dk, 4, 0, 8, T)
        c.rect(dk, 52, 0, 8, T)
        for y in range(0, T, 16):
            c.rect(wood, 8, y + 1, 48, 14, 2)
            c.line(dk, (8, y + 15), (56, y + 15), 1)
        c.rect((90, 56, 36), 3, 0, 3, T)
        c.rect((90, 56, 36), 58, 0, 3, T)
    return c.done()


def _torch(P):
    c = Cv(T, T)
    c.ell((0, 0, 0, 90), 32, 56, 16, 5)
    c.rect(P["wall_dk"], 22, 30, 20, 26, 3)
    c.rect(P["wall"], 22, 30, 16, 24, 3)
    c.rect(P["wall_hi"], 18, 24, 28, 8, 3)
    c.rect((40, 34, 46), 24, 20, 16, 6, 2)
    return c.done()


def _sign(P):
    c = Cv(T, T)
    c.ell((0, 0, 0, 80), 32, 54, 14, 5)
    c.rect((90, 58, 38), 28, 34, 8, 20, 2)
    c.rect((168, 120, 72), 10, 12, 44, 28, 4)
    c.rect((206, 160, 100), 10, 12, 44, 8, 4)
    for y in (22, 28, 34):
        c.rect((90, 58, 38), 16, y, 32 - (y - 22) // 2, 2)
    return c.done()


def _pillar(P):
    c = Cv(T, T)
    c.ell((0, 0, 0, 90), 32, 56, 20, 6)
    c.rect(P["wall_dk"], 14, 8, 36, 48, 5)
    c.rect(P["wall"], 14, 8, 28, 46, 5)
    c.rect(P["wall_hi"], 10, 4, 44, 10, 4)
    c.rect(P["wall_hi"], 10, 48, 44, 8, 4)
    for y in (20, 30, 40):
        c.line(P["wall_dk"], (18, y), (42, y), 1.5)
    return c.done()


def _statue(P):
    c = Cv(T, T)
    c.ell((0, 0, 0, 90), 32, 56, 20, 6)
    c.rect(P["rock_dk"], 12, 44, 40, 14, 3)
    c.rect(P["rock"], 12, 42, 40, 12, 3)
    c.rect(P["rock_dk"], 22, 18, 20, 26, 6)
    c.rect(P["rock"], 22, 18, 16, 26, 6)
    c.circle(P["rock"], 32, 14, 9)
    c.circle(P["rock_hi"], 29, 11, 4)
    c.poly(P["moss"], [(32, 0), (38, 8), (26, 8)])
    c.circle((255, 210, 100), 28, 14, 1.5)
    c.circle((255, 210, 100), 36, 14, 1.5)
    return c.done()


def _flowers(P, v):
    c = Cv(T, T)
    rnd = random.Random(v * 3 + 9)
    cols = [(255, 120, 170), (255, 220, 100), (250, 250, 255), (170, 150, 255)]
    if P["g1"][1] < 120:
        cols = [(220, 100, 230), (150, 226, 240), (255, 160, 220), (190, 130, 255)]
    for _ in range(9):
        x, y = rnd.uniform(8, 56), rnd.uniform(14, 56)
        c.line(P["g3"], (x, y), (x, y + 8), 1.5)
        col = rnd.choice(cols)
        for a in range(5):
            c.circle(col, x + math.cos(a * 1.257) * 3, y + math.sin(a * 1.257) * 3, 2.2)
        c.circle((255, 236, 130), x, y, 1.6)
    return c.done()


def _rubble(P):
    c = Cv(T, T)
    rnd = random.Random(12)
    for _ in range(9):
        x, y = rnd.uniform(10, 54), rnd.uniform(20, 56)
        r = rnd.uniform(3, 7)
        c.poly(P["rock_dk"], [(x - r, y + r * 0.6), (x - r * 0.4, y - r), (x + r, y - r * 0.2), (x + r * 0.7, y + r * 0.7)])
        c.circle(P["rock"], x - 1, y - 1, r * 0.5)
    return c.done()


def _doorway(P):
    c = Cv(T, T)
    c.rect(P["g3"], 4, 0, 6, T)
    c.rect(P["g3"], 54, 0, 6, T)
    c.rect(P["gh"], 4, 0, 2, T)
    return c.done()


class TileSet:
    """All tile sprites for one palette."""

    def __init__(self, dungeon: bool, restored: bool):
        P = self.P = palette(dungeon, restored)
        self.dungeon = dungeon
        self.ground = [_ground(P, v, dungeon) for v in range(8)]
        self.path = {m: _path(P, m, m, dungeon) for m in range(16)}
        self.water = {m: _water(P, m, dungeon) for m in range(16)}
        self.ripples = _ripples(P)
        self.tufts = [[_tuft(P, s, z) for s in (-1.0, -0.5, 0.0, 0.5, 1.0)] for z in (0.8, 1.1)]
        self.trees = [_tree(P, v) for v in range(3)]
        self.bush = [_bush(P, v) for v in range(2)]
        self.rock = _rock(P, 0)
        self.wall = {(f, c): _wall(P, f, 1 + f, c, dungeon) for f in (False, True) for c in (False, True)}
        self.chest = [_chest(P, False), _chest(P, True)]
        self.doors = {k: _door(P, k) for k in (W.DOOR, W.RING_GATE, W.BOSS_DOOR)}
        self.crystal = [_crystal(P, False), _crystal(P, True)]
        self.plate = [_plate(P, False), _plate(P, True)]
        self.gate = [_gate(P, False), _gate(P, True)]
        self.spikes = _spikes(P)
        self.stairs = [_stairs(P, True), _stairs(P, False)]
        self.tall = [_tall(P, v) for v in range(2)]
        self.bridge = [_bridge(P, True), _bridge(P, False)]
        self.torch = _torch(P)
        self.sign = _sign(P)
        self.pillar = _pillar(P)
        self.statue = _statue(P)
        self.flowers = [_flowers(P, v) for v in range(2)]
        self.rubble = _rubble(P)
        self.doorway = _doorway(P)
        self.shadows = {"tree": _soft_shadow(88, 40, 80), "bush": _soft_shadow(60, 26, 60), "block": _soft_shadow(74, 30, 50)}


def tileset(dungeon: bool, restored: bool) -> TileSet:
    key = (bool(dungeon), bool(restored))
    ts = _TILESETS.get(key)
    if ts is None:
        ts = _TILESETS[key] = TileSet(*key)
    return ts


def _hash(c, r, seed):
    return (c * 73856093 ^ r * 19349663 ^ seed * 83492791) & 0xFFFF


def bake_room(tm, dungeon: bool, restored: bool, seed: int) -> pygame.Surface:
    """Render a room's tile layer into one opaque surface."""
    ts = tileset(dungeon, restored)
    surf = pygame.Surface((W.ROOM_W, W.ROOM_H))
    g = tm.grid

    def at(c, r):
        return g[r][c] if 0 <= c < tm.cols and 0 <= r < tm.rows else None

    def mask(c, r, same):
        m = 0
        for bit, dc, dr in ((1, 0, -1), (2, 1, 0), (4, 0, 1), (8, -1, 0)):
            n = at(c + dc, r + dr)
            if n is not None and not same(n):
                m |= bit
        return m

    # pass 1: ground, path, water
    for r in range(tm.rows):
        for c in range(tm.cols):
            t = g[r][c]
            x, y = c * T, r * T
            h = _hash(c, r, seed)
            if t == W.WATER:
                surf.blit(ts.water[mask(c, r, lambda n: n in (W.WATER, W.BRIDGE))], (x, y))
            elif t == W.BRIDGE:
                surf.blit(ts.water[0], (x, y))
            elif t == W.PATH:
                surf.blit(ts.path[mask(c, r, lambda n: n in (W.PATH, W.STAIRS_DOWN, W.STAIRS_UP, W.DOORWAY))], (x, y))
            else:
                surf.blit(ts.ground[h % 8], (x, y))
    # pass 2: soft shadows of tall objects
    for r in range(tm.rows):
        for c in range(tm.cols):
            t = g[r][c]
            x, y = c * T, r * T
            if t == W.TREE:
                surf.blit(ts.shadows["tree"], (x - 6, y + 28), special_flags=0)
            elif t in (W.BUSH, W.ROCK, W.STATUE):
                surf.blit(ts.shadows["bush"], (x + 2, y + 34))
            elif t in (W.CHEST, W.CHEST_OPEN, W.PILLAR, W.CRYSTAL, W.CRYSTAL_ON):
                surf.blit(ts.shadows["block"], (x - 5, y + 32))
    # pass 3: objects, top to bottom so lower trees overlap upper canopies
    for r in range(tm.rows):
        for c in range(tm.cols):
            t = g[r][c]
            if t in (W.GROUND, W.PATH, W.WATER):
                continue
            x, y = c * T, r * T
            h = _hash(c, r, seed)
            if t == W.TREE:
                surf.blit(ts.trees[h % 3], (x - 16, y - 40))
            elif t == W.BUSH:
                surf.blit(ts.bush[h % 2], (x, y))
            elif t == W.ROCK:
                surf.blit(ts.rock, (x, y))
            elif t in (W.WALL, W.CRACK):
                front = at(c, r + 1) not in (W.WALL, W.CRACK, W.DOOR, W.RING_GATE, W.BOSS_DOOR, W.TORCH)
                surf.blit(ts.wall[(front and r + 1 < tm.rows, t == W.CRACK)], (x, y))
            elif t in (W.DOOR, W.RING_GATE, W.BOSS_DOOR):
                surf.blit(ts.doors[t], (x, y))
            elif t == W.CHEST:
                surf.blit(ts.chest[0], (x, y))
            elif t == W.CHEST_OPEN:
                surf.blit(ts.chest[1], (x, y))
            elif t in (W.CRYSTAL, W.CRYSTAL_ON):
                surf.blit(ts.crystal[t == W.CRYSTAL_ON], (x, y))
            elif t in (W.PLATE, W.PLATE_ON):
                surf.blit(ts.plate[t == W.PLATE_ON], (x, y))
            elif t in (W.GATE, W.GATE_OPEN):
                surf.blit(ts.gate[t == W.GATE_OPEN], (x, y))
            elif t == W.SPIKES:
                surf.blit(ts.spikes, (x, y))
            elif t == W.STAIRS_DOWN:
                surf.blit(ts.stairs[0], (x, y))
            elif t == W.STAIRS_UP:
                surf.blit(ts.stairs[1], (x, y))
            elif t == W.TALL:
                surf.blit(ts.tall[h % 2], (x, y))
            elif t == W.BRIDGE:
                horiz = at(c, r - 1) == W.WATER or at(c, r + 1) == W.WATER
                surf.blit(ts.bridge[0 if horiz else 1], (x, y))
            elif t == W.TORCH:
                surf.blit(ts.torch, (x, y))
            elif t == W.SIGN:
                surf.blit(ts.sign, (x, y))
            elif t == W.PILLAR:
                surf.blit(ts.pillar, (x, y))
            elif t == W.STATUE:
                surf.blit(ts.statue, (x, y))
            elif t == W.FLOWERS:
                surf.blit(ts.flowers[h % 2], (x, y))
            elif t == W.RUBBLE:
                surf.blit(ts.rubble, (x, y))
            elif t == W.DOORWAY:
                surf.blit(ts.doorway, (x, y))
    try:
        return surf.convert()
    except pygame.error:
        return surf


# --------------------------------------------------------------------------- warden (player)
SKIN, HAIR, TUNIC, CAPE, SCARF, BOOT = (244, 204, 164), (136, 86, 54), (238, 236, 222), (34, 112, 132), (250, 182, 58), (96, 62, 44)
_SPR: dict = {}


def _warden(d, step, raised=False):
    c = Cv(64, 64)
    bob = (0, -1.2, 0, -1.2)[step]
    sw = (0, 3, 0, -3)[step]
    c.ell((0, 0, 0, 90), 32, 56, 16, 5)
    if d == 3:                                   # back
        c.poly(shade(CAPE, 0.8), [(22, 30), (42, 30), (47, 54), (17, 54)])
        c.poly(CAPE, [(24, 30), (40, 30), (43, 52), (21, 52)])
        c.line(shade(CAPE, 1.3), (32, 32), (32, 52), 1.5)
        c.ell(BOOT, 27, 54 + max(0, sw) * 0.4, 5, 3.4)
        c.ell(BOOT, 37, 54 - min(0, sw) * 0.4, 5, 3.4)
        c.circle(HAIR, 32, 25 + bob, 12)
        c.circle(shade(HAIR, 1.25), 28, 21 + bob, 5)
        c.poly((120, 200, 100), [(32, 8 + bob), (37, 15 + bob), (27, 15 + bob)])
        c.rect(SCARF, 23, 33, 18, 4, 2)
    elif d == 0:                                  # front
        c.poly(shade(CAPE, 0.8), [(20, 30), (44, 30), (49, 52), (15, 52)])
        c.ell(BOOT, 27, 53 + max(0, sw) * 0.5, 5, 3.4)
        c.ell(BOOT, 37, 53 - min(0, sw) * 0.5, 5, 3.4)
        c.rect(TUNIC, 23, 32 + bob, 18, 19, 5)
        c.rect(shade(TUNIC, 0.85), 23, 44 + bob, 18, 3)
        c.rect(SCARF, 23, 43 + bob, 18, 2.5)
        ay = 41 + bob
        if raised:
            c.circle(SKIN, 20, 24, 3.4)
            c.circle(SKIN, 44, 24, 3.4)
            c.line(TUNIC, (23, 36), (20, 26), 4)
            c.line(TUNIC, (41, 36), (44, 26), 4)
        else:
            c.circle(SKIN, 21, ay + sw * 0.4, 3.2)
            c.circle(SKIN, 43, ay - sw * 0.4, 3.2)
        c.circle(HAIR, 32, 22 + bob, 12.5)
        c.ell(SKIN, 32, 27 + bob, 9, 8)
        c.rect(HAIR, 22, 16 + bob, 20, 6, 3)
        c.circle((50, 36, 36), 28.2, 27 + bob, 1.6)
        c.circle((50, 36, 36), 35.8, 27 + bob, 1.6)
        c.circle((255, 150, 140), 25, 30 + bob, 1.6)
        c.circle((255, 150, 140), 39, 30 + bob, 1.6)
        c.poly((120, 200, 100), [(32, 7 + bob), (38, 14 + bob), (26, 14 + bob)])
        c.rect(SCARF, 24, 34 + bob, 16, 3, 1.5)
    else:                                         # side, drawn facing left
        c.poly(shade(CAPE, 0.8), [(36, 30), (50, 32), (54, 52), (38, 52)])
        c.ell(BOOT, 30 + sw * 0.6, 54, 5.5, 3.2)
        c.ell(BOOT, 34 - sw * 0.6, 54, 5.5, 3.2)
        c.rect(TUNIC, 24, 32 + bob, 17, 19, 5)
        c.rect(SCARF, 24, 43 + bob, 17, 2.5)
        c.circle(SKIN, 32 + sw * 0.4, 41 + bob, 3.2)
        c.circle(HAIR, 33, 22 + bob, 12.5)
        c.ell(SKIN, 28, 27 + bob, 8, 7.5)
        c.rect(HAIR, 26, 16 + bob, 18, 6, 3)
        c.circle((50, 36, 36), 24.5, 27 + bob, 1.6)
        c.circle((255, 150, 140), 24, 30.5 + bob, 1.5)
        c.poly((120, 200, 100), [(34, 7 + bob), (40, 14 + bob), (28, 14 + bob)])
        c.rect(SCARF, 40, 33 + bob, 10, 3, 1.5)
        c.rect(SCARF, 46, 35 + bob, 8, 3, 1.5)
    return c.done()


def warden(d, step, flash=False, raised=False):
    key = ("w", d, step, flash, raised)
    s = _SPR.get(key)
    if s is None:
        if d == 2:
            s = pygame.transform.flip(warden(1, step, flash, raised), True, False)
        else:
            s = _warden(d, step, raised)
            if flash:
                s = flash_copy(s, 190)
        _SPR[key] = s
    return s


_SLASH: dict = {}


def slash_arc(d, k):
    """Crescent swing effect for facing ``d`` at progress index ``k`` (0..5)."""
    key = (d, k)
    s = _SLASH.get(key)
    if s is None:
        size = 150
        c = Cv(size, size)
        mid = {0: 90, 1: 180, 2: 0, 3: 270}[d]
        sweep = -60 + k * 24
        a0 = math.radians(mid + sweep - 34)
        a1 = math.radians(mid + sweep + 34)
        cx = cy = size / 2
        outer, inner = 62, 44
        pts = []
        n = 12
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            pts.append((cx + math.cos(a) * outer, cy + math.sin(a) * outer))
        for i in range(n, -1, -1):
            a = a0 + (a1 - a0) * i / n
            pts.append((cx + math.cos(a) * (inner + (i / n) * 6), cy + math.sin(a) * (inner + (i / n) * 6)))
        alpha = (200, 235, 255, 240) if k < 5 else (200, 235, 255, 140)
        c.poly(alpha, pts)
        s = _SLASH[key] = c.done()
    return s


# --------------------------------------------------------------------------- enemies
def slime_frame(squash, flash=False):
    q = max(0, min(6, int(round(squash * 3 + 3))))
    key = ("slime", q, flash)
    s = _SPR.get(key)
    if s is None:
        k = (q - 3) / 3.0
        w, h = 22 + k * 5, 17 - k * 5
        c = Cv(64, 56)
        c.ell((0, 0, 0, 90), 32, 48, w * 0.9, 5)
        cy = 46 - h
        body, dk, hi = (170, 84, 214), (108, 48, 156), (226, 160, 255)
        c.ell(dk, 32, cy + h * 0.55, w, h)
        c.ell(body, 32, cy + h * 0.45, w - 2, h - 2)
        c.ell(hi, 25, cy + h * 0.1, 7, 3.6)
        ey = cy + h * 0.5
        c.circle((255, 255, 255), 26, ey, 4.4)
        c.circle((255, 255, 255), 38, ey, 4.4)
        c.circle((50, 16, 70), 27, ey + 0.6, 2.2)
        c.circle((50, 16, 70), 39, ey + 0.6, 2.2)
        c.circle((255, 200, 250), 32, cy - 2, 2)
        s = c.done()
        if flash:
            s = flash_copy(s)
        _SPR[key] = s
    return s


def crawler_frame(d, step, flash=False):
    key = ("crawler", d, step, flash)
    s = _SPR.get(key)
    if s is None:
        c = Cv(64, 44)
        c.ell((0, 0, 0, 90), 32, 36, 22, 5)
        body, dk = (58, 88, 54), (32, 52, 38)
        for i in range(6):                      # legs
            x = 14 + i * 7
            off = 3 if (i + step) % 2 else -2
            c.line(dk, (x, 28), (x + off, 38), 2)
        for x, r in ((16, 7), (28, 9), (40, 9)):
            c.circle(dk, x, 25, r + 1)
            c.circle(body, x, 24, r)
        for x in (16, 28, 40):                  # thorns
            c.poly((214, 70, 128), [(x - 4, 19), (x, 6), (x + 4, 19)])
            c.poly((255, 160, 200), [(x - 1, 18), (x, 8), (x + 1.5, 18)])
        c.circle(dk, 50, 26, 8.5)
        c.circle((84, 120, 70), 50, 25, 7.5)
        c.circle((255, 80, 90), 53, 23, 2.4)
        c.circle((255, 80, 90), 53, 28, 2.4)
        s = c.done()
        if d == 1:
            s = pygame.transform.flip(s, True, False)
        elif d == 3:
            s = pygame.transform.rotate(s, 90)
        elif d == 0:
            s = pygame.transform.rotate(s, -90)
        if flash:
            s = flash_copy(s)
        _SPR[key] = s
    return s


def flower_frame(state, flash=False):
    """state 0 closed, 1 opening (charging), 2 open."""
    key = ("flower", state, flash)
    s = _SPR.get(key)
    if s is None:
        c = Cv(72, 80)
        c.ell((0, 0, 0, 90), 36, 70, 20, 6)
        c.line((40, 100, 52), (36, 68), (36, 36), 6)
        c.line((90, 170, 80), (35, 66), (35, 38), 2)
        c.poly((60, 130, 66), [(36, 62), (14, 52), (24, 66)])
        c.poly((60, 130, 66), [(36, 62), (58, 52), (48, 66)])
        pet, pet_dk = (232, 78, 160), (150, 40, 110)
        spread = 17 + state * 4
        for i in range(7):
            a = i * math.tau / 7 - math.pi / 2
            x, y = 36 + math.cos(a) * spread, 34 + math.sin(a) * spread * 0.85
            c.circle(pet_dk, x + 1, y + 2, 10)
        for i in range(7):
            a = i * math.tau / 7 - math.pi / 2
            x, y = 36 + math.cos(a) * spread, 34 + math.sin(a) * spread * 0.85
            c.circle(pet, x, y, 9.5)
        c.circle((70, 20, 60), 36, 34, 11 + state * 1.5)
        if state:
            c.circle((255, 190, 90) if state == 2 else (240, 120, 90), 36, 34, 6 + state * 1.5)
        c.poly((240, 240, 240), [(28, 28), (31, 33), (34, 28)])
        c.poly((240, 240, 240), [(38, 28), (41, 33), (44, 28)])
        s = c.done()
        if flash:
            s = flash_copy(s)
        _SPR[key] = s
    return s


def bat_frame(f, flash=False):
    key = ("bat", f, flash)
    s = _SPR.get(key)
    if s is None:
        c = Cv(64, 44)
        wing, wing_dk = (92, 62, 120), (56, 36, 84)
        up = f == 0
        for sx in (-1, 1):
            tip = (32 + sx * 28, 10 if up else 30)
            c.poly(wing_dk, [(32 + sx * 4, 20), tip, (32 + sx * 18, 16 if up else 26), (32 + sx * 22, 24), (32 + sx * 10, 30)])
            c.poly(wing, [(32 + sx * 4, 20), (32 + sx * 25, 14 if up else 27), (32 + sx * 14, 26)])
        c.ell((70, 46, 96), 32, 24, 8, 9)
        c.poly((70, 46, 96), [(26, 17), (24, 8), (30, 14)])
        c.poly((70, 46, 96), [(38, 17), (40, 8), (34, 14)])
        c.circle((255, 90, 110), 29, 22, 1.8)
        c.circle((255, 90, 110), 35, 22, 1.8)
        c.poly((255, 255, 255), [(30, 28), (31, 31), (32, 28)])
        s = c.done()
        if flash:
            s = flash_copy(s)
        _SPR[key] = s
    return s


def knight_frame(d, pose, flash=False):
    """pose 0 walk, 1 windup (sword raised), 2 thrust, 3 stunned (shield down)."""
    key = ("knight", d, pose, flash)
    s = _SPR.get(key)
    if s is None:
        c = Cv(80, 84)
        steel, steel_dk, steel_hi = (150, 158, 178), (88, 94, 116), (206, 214, 232)
        moss, plume = (84, 130, 80), (200, 70, 110)
        c.ell((0, 0, 0, 100), 40, 74, 22, 6)
        c.rect(steel_dk, 28, 56, 10, 18, 3)
        c.rect(steel_dk, 42, 56, 10, 18, 3)
        c.ell(steel_dk, 33, 74, 7, 3.5)
        c.ell(steel_dk, 47, 74, 7, 3.5)
        c.rect(steel_dk, 24, 28, 32, 32, 8)
        c.rect(steel, 24, 28, 28, 28, 8)
        c.rect(steel_hi, 28, 30, 10, 4, 2)
        c.poly(moss, [(26, 52), (54, 52), (50, 60), (30, 60)])
        c.circle(steel_dk, 40, 22, 14)
        c.circle(steel, 39, 21, 13)
        if d == 3:
            c.rect(steel_dk, 30, 16, 20, 4, 2)
            c.poly(plume, [(40, 4), (46, 12), (34, 12)])
        elif d == 0:
            c.rect((20, 16, 34), 29, 19, 22, 5, 2)
            c.rect((255, 120, 90), 33, 20, 4, 3)
            c.rect((255, 120, 90), 43, 20, 4, 3)
            c.poly(plume, [(40, 3), (46, 11), (34, 11)])
        else:
            c.rect((20, 16, 34), 28, 19, 14, 5, 2)
            c.rect((255, 120, 90), 31, 20, 4, 3)
            c.poly(plume, [(44, 4), (50, 12), (38, 12)])
        # shield on the facing side (hidden from the back)
        if pose != 3:
            if d == 0:
                c.ell((54, 40, 86), 40, 48, 15, 17)
                c.ell((120, 90, 170), 40, 47, 12, 14)
                c.poly((236, 200, 90), [(40, 38), (46, 48), (40, 58), (34, 48)])
            elif d == 1:
                c.ell((54, 40, 86), 22, 46, 8, 17)
                c.ell((120, 90, 170), 21, 45, 6, 14)
            elif d == 2:
                c.ell((54, 40, 86), 58, 46, 8, 17)
                c.ell((120, 90, 170), 59, 45, 6, 14)
        else:
            c.ell((54, 40, 86), 40, 66, 14, 6)
        if pose in (1, 2):
            vx, vy = {0: (0, 1), 1: (-1, 0), 2: (1, 0), 3: (0, -1)}[d]
            ln = 22 if pose == 1 else 34
            x0, y0 = 40 + vx * 8, 40 + vy * 8
            if pose == 1:
                x0, y0 = 54 if d in (0, 3) else 40, 34
                c.line(steel_hi, (x0, y0), (x0, y0 - 28), 4)
            else:
                c.line(steel_hi, (x0, y0), (x0 + vx * ln, y0 + vy * ln), 4)
                c.circle((255, 255, 255), x0 + vx * ln, y0 + vy * ln, 3)
        s = c.done()
        if flash:
            s = flash_copy(s)
        _SPR[key] = s
    return s


def merchant_sprite():
    s = _SPR.get("merchant")
    if s is None:
        c = Cv(112, 92)
        c.ell((0, 0, 0, 100), 56, 82, 44, 7)
        # little cart
        c.rect((120, 76, 52), 6, 50, 52, 24, 4)
        c.rect((170, 120, 70), 6, 48, 52, 8, 3)
        c.circle((70, 50, 30), 18, 76, 8)
        c.circle((200, 160, 90), 18, 76, 4)
        for i, col in enumerate(((255, 120, 150), (255, 214, 90), (120, 220, 160))):
            c.circle(col, 16 + i * 14, 46, 6)
        # peddler
        c.ell((90, 70, 130), 78, 62, 17, 20)
        c.ell((130, 100, 170), 76, 60, 15, 18)
        c.rect((200, 160, 60), 64, 56, 28, 4, 2)
        c.circle(SKIN, 76, 36, 11)
        c.ell((210, 90, 90), 76, 26, 20, 8)           # mushroom-cap hat
        c.ell((236, 130, 120), 76, 22, 16, 9)
        for x, y in ((68, 20), (80, 18), (76, 26)):
            c.circle((255, 250, 240), x, y, 2.4)
        c.circle((50, 36, 36), 72, 36, 1.6)
        c.circle((50, 36, 36), 81, 36, 1.6)
        c.rect((90, 60, 40), 70, 41, 12, 3, 1.5)
        c.circle((200, 160, 90), 95, 62, 8)           # backpack
        c.circle((236, 200, 120), 95, 59, 5)
        s = _SPR["merchant"] = c.done()
    return s


def boss_sprite(phase, mouth=False, flash=False):
    key = ("boss", phase, mouth, flash)
    s = _SPR.get(key)
    if s is None:
        c = Cv(260, 308, oy=28)
        cx = 130
        bark, bark_dk, bark_hi = (82, 58, 84), (48, 34, 58), (122, 92, 120)
        c.ell((0, 0, 0, 110), cx, 262, 100, 14)
        # roots
        for dx in (-84, -52, 52, 84):
            c.poly(bark_dk, [(cx + dx * 0.4, 214), (cx + dx, 262), (cx + dx * 1.2 + (14 if dx > 0 else -14), 268),
                             (cx + dx * 0.7, 238), (cx + dx * 0.2, 232)])
        # trunk
        c.poly(bark_dk, [(cx - 66, 232), (cx - 58, 110), (cx - 46, 56), (cx + 46, 56), (cx + 58, 110), (cx + 66, 232)])
        c.poly(bark, [(cx - 60, 232), (cx - 52, 110), (cx - 42, 58), (cx + 30, 58), (cx + 44, 110), (cx + 52, 232)])
        for i, x in enumerate((-38, -14, 12, 36)):
            c.line(bark_dk, (cx + x, 70 + (i % 2) * 10), (cx + x + (i % 2) * 4 - 2, 224), 3)
            c.line(bark_hi, (cx + x - 3, 76), (cx + x - 4, 190), 1.5)
        # crown
        lobes = [(cx, 34, 52), (cx - 58, 56, 38), (cx + 58, 56, 38), (cx - 32, 14, 34), (cx + 32, 14, 34)]
        for x, y, r in lobes:
            c.circle((36, 26, 62), x + 3, y + 5, r)
        for x, y, r in lobes:
            c.circle((60, 44, 96), x - 1, y - 1, r - 3)
        for x, y, r in lobes:
            c.circle((96, 72, 140), x - 9, y - 10, r * 0.45)
        rnd = random.Random(4)
        for _ in range(26):
            a, d = rnd.uniform(0, math.tau), rnd.uniform(8, 64)
            c.circle((230, 100, 230) if rnd.random() < 0.3 else (36, 26, 62), cx + math.cos(a) * d * 1.3,
                     38 + math.sin(a) * d * 0.7, rnd.uniform(1.4, 3))
        # face
        eye = [(255, 214, 100), (255, 140, 60), (255, 60, 70)][phase]
        for sx in (-1, 1):
            c.poly((20, 10, 28), [(cx + sx * 12, 104), (cx + sx * 40, 92), (cx + sx * 38, 118), (cx + sx * 16, 122)])
            c.poly(eye, [(cx + sx * 16, 106), (cx + sx * 36, 98), (cx + sx * 34, 112), (cx + sx * 20, 116)])
            c.circle((255, 255, 230), cx + sx * 26, 108, 3)
        c.poly(bark_dk, [(cx - 6, 108), (cx, 94), (cx + 6, 108), (cx, 126)])
        if mouth:
            c.ell((20, 6, 26), cx, 152, 30, 26)
            c.ell((255, 150, 60), cx, 156, 20, 16)
            for i in range(5):
                c.poly((230, 220, 200), [(cx - 26 + i * 13, 134), (cx - 20 + i * 13, 150), (cx - 14 + i * 13, 134)])
        else:
            c.ell((20, 6, 26), cx, 148, 26, 12)
            for i in range(5):
                c.poly((230, 220, 200), [(cx - 22 + i * 11, 140), (cx - 17 + i * 11, 150), (cx - 12 + i * 11, 140)])
        # cracks grow with each phase
        for i in range(phase * 2 + 1):
            x = cx - 44 + i * 22
            c.line((255, 120, 220), (x, 170), (x + 8, 190 + i * 6), 2)
        s = c.done()
        if flash:
            s = flash_copy(s, 150)
        _SPR[key] = s
    return s


# --------------------------------------------------------------------------- items, pickups, ui
def heart_sprite(kind, size=26):
    """kind: 'full', 'half', 'empty'."""
    key = ("heart", kind, size)
    s = _SPR.get(key)
    if s is None:
        k = size / 26

        def outline(scale):
            pts = []
            for i in range(41):
                t = i / 40 * math.tau
                x = 16 * math.sin(t) ** 3
                y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
                pts.append((size / 2 + x * 0.78 * k * scale, size / 2 + 1 + y * 0.78 * k * scale))
            return pts

        c = Cv(size, size)
        c.poly((30, 18, 38), outline(1.08))
        c.poly((68, 46, 78), outline(0.92))
        if kind != "empty":
            red = Cv(size, size)
            red.poly((236, 64, 88), outline(0.92))
            red.poly((255, 120, 134), [(x * 0.7 + size * 0.15, y * 0.5 + size * 0.1) for x, y in outline(0.3)])
            red.circle((255, 190, 196), size * 0.34, size * 0.34, 2.2 * k)
            if kind == "half":
                red.s.fill((0, 0, 0, 0), pygame.Rect(size // 2 * 2, 0, size * 2, size * 2))
            c.s.blit(red.s, (0, 0))
        s = _SPR[key] = c.done()
    return s


def item_icon(name, size=40):
    """Inventory icons drawn on a transparent square."""
    key = ("icon", name, size)
    s = _SPR.get(key)
    if s is None:
        k = size / 40
        c = Cv(size, size)

        def P(x, y):
            return (x * k, y * k)
        if name == "sling":
            c.line((130, 86, 50), P(20, 36), P(20, 22), 4 * k)
            c.line((130, 86, 50), P(20, 24), P(10, 10), 4 * k)
            c.line((130, 86, 50), P(20, 24), P(30, 10), 4 * k)
            c.line((240, 200, 120), P(10, 10), P(30, 10), 1.5 * k)
            c.circle((250, 190, 70), 20 * k, 9 * k, 4 * k)
        elif name == "bombs":
            c.circle((60, 50, 70), 20 * k, 24 * k, 12 * k)
            c.circle((96, 84, 110), 16 * k, 20 * k, 4 * k)
            c.line((200, 170, 100), P(24, 14), P(30, 7), 2.5 * k)
            c.circle((255, 190, 60), 31 * k, 6 * k, 3.5 * k)
            c.circle((255, 250, 200), 31 * k, 6 * k, 1.6 * k)
        elif name == "cloak":
            c.poly((30, 100, 130), [P(12, 10), P(28, 10), P(36, 36), P(4, 36)])
            c.poly((54, 150, 170), [P(14, 10), P(26, 10), P(31, 32), P(9, 32)])
            c.circle((250, 190, 70), 20 * k, 12 * k, 3 * k)
            c.line((250, 190, 70), P(8, 33), P(32, 33), 2.5 * k)
        elif name == "keyring":
            c.circle((250, 200, 80), 16 * k, 14 * k, 9 * k)
            c.circle((22, 20, 34), 16 * k, 14 * k, 5.5 * k)
            c.line((250, 200, 80), P(22, 20), P(34, 32), 3.5 * k)
            c.line((250, 200, 80), P(30, 28), P(34, 24), 3 * k)
            c.circle((250, 200, 80), 10 * k, 28 * k, 5 * k)
            c.circle((22, 20, 34), 10 * k, 28 * k, 2.8 * k)
        elif name in ("key", "bosskey"):
            col = (250, 200, 80) if name == "key" else (120, 230, 140)
            c.circle(col, 14 * k, 14 * k, 8 * k)
            c.circle((22, 20, 34), 14 * k, 14 * k, 4 * k)
            c.line(col, P(18, 18), P(32, 32), 4 * k)
            c.line(col, P(26, 26), P(32, 20), 3.5 * k)
        elif name == "seed":
            c.ell((60, 120, 50), 20 * k, 22 * k, 11 * k, 14 * k)
            c.ell((140, 220, 90), 18 * k, 18 * k, 7 * k, 9 * k)
            c.line((50, 90, 40), P(20, 12), P(20, 28), 1.5 * k)
            c.poly((255, 255, 255, 220), [P(14, 14), P(17, 12), P(16, 17)])
        elif name == "heart":
            h = heart_sprite("full", size)
            return h
        s = _SPR[key] = c.done()
    return s


def pickup_sprite(kind):
    key = ("pick", kind)
    s = _SPR.get(key)
    if s is None:
        if kind == "heart":
            s = heart_sprite("full", 30)
        elif kind in ("seed", "seed5"):
            s = pygame.transform.smoothscale(item_icon("seed", 40), (24, 24) if kind == "seed" else (34, 34))
        elif kind == "bomb":
            s = pygame.transform.smoothscale(item_icon("bombs", 40), (30, 30))
        else:
            s = item_icon(kind, 36)
        _SPR[key] = s
    return s


def orb(color, r, key):
    """Glowing projectile orb."""
    k = ("orb", color, r, key)
    s = _SPR.get(k)
    if s is None:
        c = Cv(int(r * 2 + 4), int(r * 2 + 4))
        mid = r + 2
        c.circle(shade(color, 0.55), mid, mid, r)
        c.circle(color, mid - 0.5, mid - 0.5, r * 0.78)
        c.circle(shade(color, 1.7), mid - r * 0.3, mid - r * 0.3, r * 0.35)
        s = _SPR[k] = c.done()
    return s


def bomb_seed(fuse_pulse):
    key = ("bseed", int(fuse_pulse * 3))
    s = _SPR.get(key)
    if s is None:
        c = Cv(40, 40)
        c.ell((0, 0, 0, 90), 20, 32, 11, 4)
        c.circle((52, 44, 66), 20, 22, 11)
        c.circle((92, 80, 112), 16, 18, 4)
        c.line((200, 170, 100), (24, 12), (28, 6), 2.5)
        c.circle((255, 150 + 90 * (int(fuse_pulse * 3) % 2), 60), 28, 6, 4)
        s = _SPR[key] = c.done()
    return s


def root_spike(h):
    """A thorny root erupting from the ground, ``h`` 0..1 tall."""
    q = max(1, int(h * 8))
    key = ("root", q)
    s = _SPR.get(key)
    if s is None:
        c = Cv(96, 130)
        ht = 22 + q * 13
        for dx, hh in ((-22, 0.6), (0, 1.0), (22, 0.7)):
            base = 120
            c.poly((46, 30, 52), [(48 + dx - 14, base), (48 + dx, base - ht * hh), (48 + dx + 14, base)])
            c.poly((96, 64, 96), [(48 + dx - 10, base), (48 + dx - 1, base - ht * hh), (48 + dx + 4, base)])
            c.poly((220, 100, 220), [(48 + dx - 3, base - ht * hh + 14), (48 + dx, base - ht * hh), (48 + dx + 3, base - ht * hh + 14)])
        s = _SPR[key] = c.done()
    return s


def log_sprite():
    s = _SPR.get("log")
    if s is None:
        c = Cv(120, 64)
        c.ell((0, 0, 0, 100), 60, 56, 54, 6)
        c.rect((60, 40, 56), 6, 10, 108, 42, 18)
        c.rect((100, 72, 90), 6, 10, 108, 34, 16)
        for x in (24, 50, 80):
            c.line((60, 40, 56), (x, 16), (x + 6, 46), 2)
        for i in range(5):
            c.poly((200, 100, 220), [(14 + i * 22, 16), (20 + i * 22, 2), (26 + i * 22, 16)])
        c.circle((130, 100, 150), 14, 31, 14)
        c.circle((60, 40, 56), 14, 31, 8)
        s = _SPR["log"] = c.done()
    return s


def shadow_blob(w, h):
    """Soft ground shadow under actors."""
    key = ("shadow", w, h)
    s = _SPR.get(key)
    if s is None:
        s = _SPR[key] = _fast(_soft_shadow(max(4, w), max(3, h), 150))
    return s


def seed_icon_small():
    return item_icon("seed", 22)


def logo_surface(width):
    """Cached game title for the start menu."""
    from ...gfx.text import vtext
    key = ("logo", width)
    s = _SPR.get(key)
    if s is None:
        s = _SPR[key] = vtext("GROVE QUEST", 58, (236, 255, 226), 1.2)
    return s


def clear_cache():
    _SPR.clear()
    _SLASH.clear()
    _TILESETS.clear()
    draw.clear_cache()
