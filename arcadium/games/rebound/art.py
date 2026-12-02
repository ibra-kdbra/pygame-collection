"""Procedural art for Rebound: the ball, pickups, hazards and layered backgrounds.

Everything is drawn once at 3x (or 2x) size, smoothed down and cached, so a
frame only blits small sprites.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...gfx import draw, theme
from .tiles import TILE, theme_of

_C: dict = {}


def memo(key, factory):
    v = _C.get(key)
    if v is None:
        v = _C[key] = factory()
    return v


def shade(c, f):
    return theme.shade(c, f)


# --------------------------------------------------------------------------- the ball

BALL_PX = 32          # sprite diameter, a little larger than the 28 px collision box
BALL_RED = (232, 54, 66)


def _disc_mask(n, margin=0):
    m = pygame.Surface((n, n), pygame.SRCALPHA)
    pygame.draw.circle(m, (255, 255, 255, 255), (n / 2, n / 2), n / 2 - margin)
    return m


def _ball_layers():
    S = 2
    n = BALL_PX * S
    pat = pygame.Surface((n, n), pygame.SRCALPHA)
    c = n / 2
    pygame.draw.circle(pat, BALL_RED, (c, c), c)
    # a lighter band and two dots make the spin readable while the shading stays put
    band = pygame.Surface((n, n), pygame.SRCALPHA)
    pygame.draw.rect(band, (255, 206, 190), (0, c - 6 * S, n, 12 * S))
    pygame.draw.rect(band, (190, 30, 50), (0, c - 6 * S, n, 2 * S))
    pygame.draw.rect(band, (190, 30, 50), (0, c + 4 * S, n, 2 * S))
    pygame.draw.circle(band, (255, 255, 255), (c - 17 * S + 6, c), 3 * S)
    pygame.draw.circle(band, (255, 255, 255), (c + 17 * S - 6, c), 3 * S)
    band.blit(_disc_mask(n), (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    pat.blit(band, (0, 0))
    over = pygame.Surface((n, n), pygame.SRCALPHA)
    pygame.draw.circle(over, (30, 0, 24, 170), (c, c), c)
    steps = 26
    for i in range(steps, 0, -1):
        k = i / steps
        pygame.draw.circle(over, (30, 0, 24, int(170 * k ** 2.6)), (c - 5 * S * (1 - k) - 1 * S, c - 6 * S * (1 - k) - 1 * S),
                           c * k * 0.98)
    pygame.draw.arc(over, (150, 210, 255, 120), pygame.Rect(S * 2, S * 2, n - S * 4, n - S * 4),
                    math.radians(-65), math.radians(10), 3 * S)
    hl = pygame.Surface((n, n), pygame.SRCALPHA)
    pygame.draw.ellipse(hl, (255, 255, 255, 120), (8 * S, 5 * S, 15 * S, 9 * S))
    pygame.draw.ellipse(hl, (255, 255, 255, 235), (10 * S, 7 * S, 9 * S, 5 * S))
    over.blit(hl, (0, 0))
    pygame.draw.circle(over, (70, 4, 20, 255), (c, c), c, 2 * S)
    return pat, over, n


class BallSprite:
    """Glossy rubber ball: the pattern rotates, the light and shadow never do."""

    def __init__(self):
        self.pat, self.over, self.n = _ball_layers()
        self.tmp = pygame.Surface((self.n, self.n), pygame.SRCALPHA)

    def render(self, angle: float, w: int, h: int) -> pygame.Surface:
        rot = pygame.transform.rotate(self.pat, -math.degrees(angle))
        tmp = self.tmp
        tmp.fill((0, 0, 0, 0))
        tmp.blit(rot, rot.get_rect(center=(self.n // 2, self.n // 2)))
        tmp.blit(self.over, (0, 0))
        return pygame.transform.smoothscale(tmp, (max(2, w), max(2, h)))


def ball_sprite() -> BallSprite:
    return memo("ball", BallSprite)


def ball_icon(size: int) -> pygame.Surface:
    return memo(("ball-icon", size), lambda: ball_sprite().render(0.5, size, size))


def shadow_sprite(w: int) -> pygame.Surface:
    def make():
        s = pygame.Surface((w, max(4, w // 3)), pygame.SRCALPHA)
        for i in range(6, 0, -1):
            k = i / 6
            pygame.draw.ellipse(s, (0, 0, 0, int(80 * (1 - k) + 14)),
                                (w * (1 - k) / 2, s.get_height() * (1 - k) / 2, w * k, s.get_height() * k))
        return s

    return memo(("shadow", w), make)


# --------------------------------------------------------------------------- pickups


GEM_COLORS = ((82, 214, 255), (255, 110, 190), (150, 240, 110))


def ring_frame(i: int) -> pygame.Surface:
    """12 frames of a gold ring turning about its vertical axis."""
    def make():
        S = 3
        N = TILE * S
        s = pygame.Surface((N, N), pygame.SRCALPHA)
        f = max(0.16, abs(math.cos(math.pi * i / 12)))
        rx, ry = 15 * S * f, 16 * S
        cx, cy = N / 2, N / 2
        for color, grow, width in (((176, 96, 16), 0, 7 * S // 1), ((255, 190, 56), -S, 5 * S), ((255, 238, 160), -2 * S, 2 * S)):
            r = pygame.Rect(0, 0, max(2 * S, 2 * (rx + grow * f)), 2 * (ry + grow))
            r.center = (cx, cy)
            pygame.draw.ellipse(s, color, r, min(width, max(1, int(r.w / 2))))
        return pygame.transform.smoothscale(s, (TILE, TILE))

    return memo(("ring", i), make)


def gem_sprite(hue: int) -> pygame.Surface:
    def make():
        S = 4
        N = 28 * S
        s = pygame.Surface((N, N), pygame.SRCALPHA)
        base = GEM_COLORS[hue % len(GEM_COLORS)]
        cx = N / 2
        top = 3 * S
        belt = 11 * S
        bot = 25 * S
        w = 11 * S
        pts_outer = [(cx - w, belt), (cx - 6 * S, top), (cx + 6 * S, top), (cx + w, belt), (cx, bot)]
        pygame.draw.polygon(s, (20, 18, 40), [(x + (1 if x > cx else -1) * (S // 2) if x != cx else x, y + (S // 2 if y == bot else -S // 2 if y == top else 0)) for x, y in pts_outer])
        pygame.draw.polygon(s, shade(base, 0.8), pts_outer)
        pygame.draw.polygon(s, shade(base, 1.25), [(cx - 6 * S, top), (cx + 6 * S, top), (cx + 3 * S, belt), (cx - 3 * S, belt)])
        pygame.draw.polygon(s, shade(base, 1.55), [(cx - w, belt), (cx - 6 * S, top), (cx - 3 * S, belt)])
        pygame.draw.polygon(s, shade(base, 0.62), [(cx + w, belt), (cx + 6 * S, top), (cx + 3 * S, belt)])
        pygame.draw.polygon(s, shade(base, 1.0), [(cx - w, belt), (cx - 3 * S, belt), (cx, bot)])
        pygame.draw.polygon(s, shade(base, 0.7), [(cx + w, belt), (cx + 3 * S, belt), (cx, bot)])
        pygame.draw.polygon(s, shade(base, 0.9), [(cx - 3 * S, belt), (cx + 3 * S, belt), (cx, bot)])
        pygame.draw.line(s, (255, 255, 255), (cx - 4 * S, top + 2 * S), (cx - 1 * S, top + 2 * S), 2 * S)
        return pygame.transform.smoothscale(s, (28, 28))

    return memo(("gem", hue % 3), make)


def spring_sprite(step: int) -> pygame.Surface:
    """step 0 = extended ... 3 = squashed flat."""
    def make():
        S = 3
        N = TILE * S
        s = pygame.Surface((N, N), pygame.SRCALPHA)
        top_h = (24, 17, 11, 8)[step] * S
        base_y = N - 5 * S
        pygame.draw.rect(s, (24, 22, 40), (5 * S, base_y - 1 * S, 30 * S, 6 * S), border_radius=3 * S)
        pygame.draw.rect(s, (96, 104, 140), (6 * S, base_y, 28 * S, 4 * S), border_radius=2 * S)
        top_y = base_y - top_h
        coils = 4
        x0, x1 = 11 * S, 29 * S
        pts = [(N / 2, base_y)]
        for k in range(coils * 2):
            y = base_y - top_h * (k + 0.5) / (coils * 2)
            pts.append((x1 if k % 2 == 0 else x0, y))
        pts.append((N / 2, top_y + 3 * S))
        pygame.draw.lines(s, (24, 22, 40), False, pts, 6 * S)
        pygame.draw.lines(s, (255, 168, 56), False, pts, 4 * S)
        pygame.draw.lines(s, (255, 226, 150), False, [(x - S, y - S) for x, y in pts], S)
        pygame.draw.rect(s, (24, 22, 40), (4 * S, top_y - 3 * S, 32 * S, 7 * S), border_radius=3 * S)
        pygame.draw.rect(s, (255, 92, 84), (5 * S, top_y - 2 * S, 30 * S, 5 * S), border_radius=2 * S)
        pygame.draw.rect(s, (255, 170, 160), (7 * S, top_y - 2 * S, 22 * S, S + 1), border_radius=S)
        return pygame.transform.smoothscale(s, (TILE, TILE))

    return memo(("spring", step), make)


def mine_frame(i: int, n: int = 12) -> pygame.Surface:
    """Spiked mine; eight spikes repeat every 45 degrees so 12 frames cover a full turn."""
    def make():
        S = 3
        N = TILE * S
        s = pygame.Surface((N, N), pygame.SRCALPHA)
        c = N / 2
        ang = math.radians(45 * i / n)
        for k in range(8):
            a = ang + k * math.pi / 4
            tip = (c + math.cos(a) * 17.5 * S, c + math.sin(a) * 17.5 * S)
            l1 = (c + math.cos(a + 0.34) * 9 * S, c + math.sin(a + 0.34) * 9 * S)
            l2 = (c + math.cos(a - 0.34) * 9 * S, c + math.sin(a - 0.34) * 9 * S)
            pygame.draw.polygon(s, (22, 18, 34), [tip, l1, l2])
            tip2 = (c + math.cos(a) * 15.5 * S, c + math.sin(a) * 15.5 * S)
            pygame.draw.polygon(s, (236, 88, 96), [tip2, (c + math.cos(a + 0.27) * 9 * S, c + math.sin(a + 0.27) * 9 * S),
                                                   (c + math.cos(a - 0.27) * 9 * S, c + math.sin(a - 0.27) * 9 * S)])
        pygame.draw.circle(s, (22, 18, 34), (c, c), 11.5 * S)
        pygame.draw.circle(s, (74, 80, 108), (c, c), 10 * S)
        pygame.draw.circle(s, (46, 50, 74), (c + 1.5 * S, c + 2 * S), 8 * S)
        pygame.draw.circle(s, (130, 138, 172), (c - 3 * S, c - 3.5 * S), 3.5 * S)
        pygame.draw.circle(s, (230, 60, 70), (c, c), 4 * S)
        pygame.draw.circle(s, (255, 170, 150), (c - S, c - S), 1.6 * S)
        return pygame.transform.smoothscale(s, (TILE, TILE))

    return memo(("mine", i % n), make)


def draw_flag(surf, x, y, lit: float, t: float, accent=(255, 88, 170)):
    """Checkpoint: pole with a flag that rises and waves once lit. (x, y) is the base."""
    pole_h = 40
    top = y - pole_h
    pygame.draw.line(surf, (22, 20, 36), (x, y), (x, top), 5)
    pygame.draw.line(surf, (176, 184, 214), (x, y), (x, top), 3)
    pygame.draw.circle(surf, (22, 20, 36), (x, top), 5)
    pygame.draw.circle(surf, (255, 226, 150), (x, top), 3)
    fy = top + 4 + (1 - lit) * 20
    col = tuple(int(a + (b - a) * lit) for a, b in zip((92, 100, 136), accent, strict=True))
    amp = 1.0 + 3.0 * lit
    pts = [(x + 1, fy)]
    for k in range(1, 6):
        px = x + 1 + k * 4.4
        pts.append((px, fy + math.sin(t * 7 * (0.4 + lit) - k * 0.9) * amp * k / 5))
    low = [(px, py + 13 - k * 0.6) for k, (px, py) in enumerate(pts)]
    poly = pts + low[::-1]
    pygame.draw.polygon(surf, (22, 20, 36), [(px + (1 if px > x + 2 else 0), py) for px, py in poly], 3)
    pygame.draw.polygon(surf, col, poly)
    pygame.draw.lines(surf, shade(col, 1.4), False, pts, 2)
    if lit > 0.6:
        draw.glow(surf, (x + 10, fy + 6), 28, accent, 0.4 * lit)


def gate_arch() -> pygame.Surface:
    def make():
        S = 3
        w, h = 46, 66
        s = pygame.Surface((w * S, h * S), pygame.SRCALPHA)
        out = (20, 18, 36)
        stone = (118, 128, 168)
        pygame.draw.rect(s, out, (0, 0, w * S, h * S), border_top_left_radius=23 * S, border_top_right_radius=23 * S)
        pygame.draw.rect(s, stone, (2 * S, 2 * S, (w - 4) * S, (h - 2) * S), border_top_left_radius=21 * S,
                         border_top_right_radius=21 * S)
        pygame.draw.rect(s, shade(stone, 1.3), (2 * S, 2 * S, (w - 4) * S, 2 * S), border_top_left_radius=21 * S,
                         border_top_right_radius=21 * S)
        inner = pygame.Rect(9 * S, 9 * S, (w - 18) * S, (h - 9) * S)
        pygame.draw.rect(s, out, inner.inflate(2 * S, 2 * S), border_top_left_radius=14 * S, border_top_right_radius=14 * S)
        pygame.draw.rect(s, (10, 8, 22), inner, border_top_left_radius=13 * S, border_top_right_radius=13 * S)
        for yy in range(14, h, 11):
            pygame.draw.line(s, shade(stone, 0.7), (2 * S, yy * S), (9 * S, yy * S), S)
            pygame.draw.line(s, shade(stone, 0.7), ((w - 9) * S, yy * S), ((w - 2) * S, yy * S), S)
        pygame.draw.polygon(s, shade(stone, 1.45), [(w * S / 2 - 4 * S, 2 * S), (w * S / 2 + 4 * S, 2 * S), (w * S / 2, 8 * S)])
        return pygame.transform.smoothscale(s, (w, h))

    return memo("arch", make)


def draw_gate(surf, cx, bottom, open_t: float, t: float, accent=(60, 226, 156)):
    """Exit gate: bars slide up and a swirl lights up when the last ring is collected."""
    arch = gate_arch()
    w, h = arch.get_size()
    x0, y0 = int(cx - w / 2), int(bottom - h)
    ix, iy, iw, ih = x0 + 9, y0 + 9, w - 18, h - 9
    clip = surf.get_clip()
    surf.set_clip(pygame.Rect(ix, iy, iw, ih).clip(clip))
    inner_c = (cx, iy + ih * 0.55)
    if open_t > 0:
        k = min(1.0, open_t)
        for i, rad in enumerate((26, 20, 14, 8)):
            col = tuple(int(c * (0.35 + 0.18 * (4 - i)) * k) for c in accent)
            pygame.draw.circle(surf, col, inner_c, rad)
        for j in range(3):
            a = t * (2.4 + j * 0.6) + j * 2.1
            r = 7 + j * 5
            pygame.draw.arc(surf, (230, 255, 240), pygame.Rect(inner_c[0] - r, inner_c[1] - r, 2 * r, 2 * r), a, a + 1.5, 2)
    surf.set_clip(clip)
    surf.blit(arch, (x0, y0))
    if open_t > 0:
        draw.glow(surf, inner_c, 46, accent, 0.5 * min(1.0, open_t))
    if open_t < 1:
        # bars lift away as the gate opens
        shown = int(ih * (1 - open_t))
        surf.set_clip(pygame.Rect(ix, iy, iw, shown).clip(clip))
        pygame.draw.rect(surf, (20, 18, 36), (ix, iy, iw, ih))
        for bx in range(ix + 3, ix + iw, 6):
            pygame.draw.line(surf, (150, 160, 190), (bx, iy), (bx, iy + ih), 3)
        pygame.draw.line(surf, (110, 120, 150), (ix, iy + ih * 0.35), (ix + iw, iy + ih * 0.35), 3)
        pygame.draw.line(surf, (110, 120, 150), (ix, iy + ih * 0.7), (ix + iw, iy + ih * 0.7), 3)
        surf.set_clip(clip)
        if open_t <= 0.01:
            pygame.draw.circle(surf, (20, 18, 36), (cx, iy + ih * 0.5), 9)
            pygame.draw.circle(surf, (255, 120, 120), (cx, iy + ih * 0.5), 7)
            pygame.draw.rect(surf, (80, 20, 30), (cx - 3, iy + ih * 0.5 - 1, 6, 5))


# --------------------------------------------------------------------------- editor icons


def entity_icon(kind: str, size: int, theme_name: str = "meadow") -> pygame.Surface:
    """Static picture of an entity inside a ``size`` square, for palettes and the editor view."""
    def make():
        s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        if kind == "start":
            pygame.draw.circle(s, (255, 255, 255, 40), (20, 20), 19)
            for a in range(0, 360, 45):
                r = math.radians(a)
                pygame.draw.circle(s, (255, 255, 255, 190), (20 + math.cos(r) * 18, 20 + math.sin(r) * 18), 1.6)
            s.blit(ball_icon(28), (6, 6))
        elif kind == "exit":
            draw_gate(s, 20, 38, 1.0, 0.3)
        elif kind == "ring":
            s.blit(ring_frame(0), (0, 0))
        elif kind == "gem":
            s.blit(gem_sprite(0), (6, 6))
        elif kind == "checkpoint":
            draw_flag(s, 12, 38, 1.0, 0.0)
        elif kind == "spring":
            s.blit(spring_sprite(0), (0, 0))
        elif kind in ("mine", "mine_v"):
            s.blit(mine_frame(0), (0, 0))
            col = (255, 255, 255, 200)
            if kind == "mine":
                pygame.draw.polygon(s, col, [(0, 20), (6, 15), (6, 25)])
                pygame.draw.polygon(s, col, [(39, 20), (33, 15), (33, 25)])
            else:
                pygame.draw.polygon(s, col, [(20, 0), (15, 6), (25, 6)])
                pygame.draw.polygon(s, col, [(20, 39), (15, 33), (25, 33)])
        if size != TILE:
            s = pygame.transform.smoothscale(s, (size, size))
        return s

    return memo(("entity-icon", kind, size), make)


# --------------------------------------------------------------------------- backgrounds


def _periodic_hills(w, h, color, rim, seed, amp, base, octaves=3):
    """A seamless hill silhouette: sums of sines whose periods divide the strip width."""
    rnd = random.Random(seed)
    S = 2
    s = pygame.Surface((w * S, h * S), pygame.SRCALPHA)
    ks = [rnd.choice((1, 2, 3)) + 2 * i for i in range(octaves)]
    ph = [rnd.uniform(0, math.tau) for _ in ks]
    am = [amp / (1 + 0.8 * i) for i in range(octaves)]
    pts = []
    for x in range(0, w + 8, 8):
        y = base - sum(a * math.sin(math.tau * k * x / w + p) for a, k, p in zip(am, ks, ph, strict=True))
        pts.append((x * S, y * S))
    pts += [(w * S + 8, h * S), (0, h * S)]
    pygame.draw.polygon(s, color, pts)
    pygame.draw.lines(s, rim, False, pts[:-2], 3 * S)
    return pygame.transform.smoothscale(s, (w, h))


def _periodic_peaks(w, h, color, rim, seed, count, base, height):
    """Mountain range that tiles seamlessly: valleys at both ends share one height."""
    rnd = random.Random(seed)
    S = 2
    s = pygame.Surface((w * S, h * S), pygame.SRCALPHA)
    step = w / count
    edge = base - height * 0.1
    pts = [(0, edge)]
    for i in range(count):
        pts.append(((i + 0.5 + rnd.uniform(-0.15, 0.15)) * step, base - height * rnd.uniform(0.55, 1.0)))
        pts.append(((i + 1) * step, edge if i == count - 1 else base - height * rnd.uniform(0.08, 0.3)))
    pts = [(x * S, y * S) for x, y in pts]
    pygame.draw.polygon(s, color, pts + [(w * S, h * S), (0, h * S)])
    pygame.draw.lines(s, rim, False, pts, 2 * S)
    return pygame.transform.smoothscale(s, (w, h))


def _periodic_trees(w, h, color, seed, base, count):
    rnd = random.Random(seed)
    S = 2
    s = pygame.Surface((w * S, h * S), pygame.SRCALPHA)
    pygame.draw.rect(s, color, (0, base * S, w * S, (h - base) * S))
    for _ in range(count):
        x = rnd.uniform(0, w)
        th = rnd.uniform(60, 120)
        tw = th * 0.38
        for k in range(3):
            yy = base - th * (0.22 + 0.26 * k)
            ww = tw * (1 - 0.24 * k)
            pygame.draw.polygon(s, color, [((x - ww) * S, (yy + th * 0.34) * S), ((x + ww) * S, (yy + th * 0.34) * S),
                                           (x * S, (yy - th * 0.1) * S)])
        pygame.draw.rect(s, color, ((x - 3) * S, (base - 6) * S, 6 * S, 10 * S))
    return pygame.transform.smoothscale(s, (w, h))


def _hanging_rocks(w, h, color, rim, seed, count):
    rnd = random.Random(seed)
    S = 2
    s = pygame.Surface((w * S, h * S), pygame.SRCALPHA)
    pygame.draw.rect(s, color, (0, 0, w * S, 18 * S))
    for _ in range(count):
        x = rnd.uniform(0, w)
        ln = rnd.uniform(40, h - 20)
        wd = rnd.uniform(14, 34)
        pygame.draw.polygon(s, color, [((x - wd) * S, 10 * S), ((x + wd) * S, 10 * S), ((x + wd * 0.12) * S, (ln) * S)])
    pygame.draw.line(s, rim, (0, 18 * S), (w * S, 18 * S), 2 * S)
    return pygame.transform.smoothscale(s, (w, h))


def _cloud(seed, scale=1.0):
    def make():
        rnd = random.Random(seed)
        w, h = int(190 * scale), int(80 * scale)
        S = 2
        s = pygame.Surface((w * S, h * S), pygame.SRCALPHA)
        for _ in range(7):
            r = rnd.uniform(15, 30) * scale * S
            x = rnd.uniform(0.2, 0.8) * w * S
            y = h * S - r - rnd.uniform(0, 14) * S
            pygame.draw.circle(s, (255, 255, 255, 235), (x, y), r)
        pygame.draw.rect(s, (255, 255, 255, 235), (w * S * 0.15, h * S - 22 * S * scale, w * S * 0.7, 22 * S * scale),
                         border_radius=int(11 * S * scale))
        return pygame.transform.smoothscale(s, (w, h))

    return memo(("cloud", seed, scale), make)


class Background:
    """Sky gradient, drifting clouds or stars, and three parallax silhouette layers."""

    def __init__(self, theme_name: str):
        self.pal = theme_of(theme_name)
        self.name = theme_name
        pal = self.pal
        top, bot = pal["sky"]
        self.sky = memo(("sky", theme_name), lambda: self._bake_sky(top, bot))
        far, mid, near = pal["layers"]
        rim = tuple(min(255, c + 28) for c in far)
        W = WIDTH
        kind = pal["deco"]
        # each layer: (strip, parallax, top y on screen, colour that fills the screen below the strip or None)
        if kind == "motes":
            self.layers = [
                (memo(("bg-far", theme_name), lambda: _periodic_peaks(W, 360, far, shade(far, 1.2), 5, 6, 300, 230)), 0.06, 220, far),
                (memo(("bg-mid", theme_name), lambda: _periodic_hills(W, 270, mid, shade(mid, 1.2), 9, 40, 140, 3)), 0.14, 380, mid),
                (memo(("bg-top", theme_name), lambda: _hanging_rocks(W, 300, shade(near, 0.8), shade(near, 1.3), 4, 9)), 0.22, -40, None),
            ]
        elif kind == "stars":
            self.layers = [
                (memo(("bg-far", theme_name), lambda: _periodic_peaks(W, 360, far, shade(far, 1.4), 3, 7, 300, 230)), 0.05, 220, far),
                (memo(("bg-mid", theme_name), lambda: _periodic_hills(W, 270, mid, shade(mid, 1.5), 8, 38, 140, 3)), 0.12, 380, mid),
                (memo(("bg-near", theme_name), lambda: _periodic_trees(W, 240, near, 6, 180, 14)), 0.28, 420, near),
            ]
        elif kind == "bubbles":
            self.layers = [
                (memo(("bg-far", theme_name), lambda: _periodic_hills(W, 330, far, shade(far, 1.3), 21, 80, 200, 3)), 0.06, 240, far),
                (memo(("bg-mid", theme_name), lambda: _periodic_hills(W, 270, mid, shade(mid, 1.3), 5, 46, 140, 3)), 0.14, 390, mid),
                (memo(("bg-near", theme_name), lambda: _periodic_hills(W, 220, near, shade(near, 1.3), 12, 28, 110, 3)), 0.26, 470, near),
            ]
        else:
            self.layers = [
                (memo(("bg-far", theme_name), lambda: _periodic_peaks(W, 360, far, rim, 7, 6, 300, 230)), 0.05, 220, far),
                (memo(("bg-mid", theme_name), lambda: _periodic_hills(W, 270, mid, shade(mid, 1.25), 14, 42, 140, 3)), 0.12, 380, mid),
                (memo(("bg-near", theme_name), lambda: _periodic_trees(W, 240, near, 2, 180, 12)), 0.28, 420, near),
            ]
        rnd = random.Random(11)
        self.clouds = [(rnd.uniform(0, WIDTH + 300), rnd.uniform(40, 330), rnd.uniform(8, 20), rnd.choice((0, 1, 2, 3)),
                        rnd.uniform(0.04, 0.12)) for _ in range(7)] if kind == "clouds" else []
        self.twinkles = [(rnd.uniform(0, WIDTH), rnd.uniform(0, 400), rnd.uniform(0, 6.28)) for _ in range(22)] if kind == "stars" else []
        self.motes = [(rnd.uniform(0, WIDTH), rnd.uniform(0, HEIGHT), rnd.uniform(6, 18), rnd.uniform(0, 6.28)) for _ in range(26)] \
            if kind in ("motes", "bubbles") else []
        self.kind = kind

    def _bake_sky(self, top, bot):
        s = draw.vgradient((WIDTH, HEIGHT), top, bot).copy()
        rnd = random.Random(5)
        if self.pal["deco"] == "stars":
            for _ in range(150):
                x, y = rnd.randrange(WIDTH), rnd.randrange(int(HEIGHT * 0.75))
                v = rnd.randint(110, 230)
                s.set_at((x, y), (v, v, min(255, v + 25)))
                if rnd.random() < 0.15:
                    s.set_at((x + 1, y), (v, v, 255))
            draw.glow(s, (1010, 130), 120, (160, 180, 255), 0.55)
            pygame.draw.circle(s, (236, 240, 255), (1010, 130), 34)
            pygame.draw.circle(s, (206, 214, 244), (1000, 122), 8)
            pygame.draw.circle(s, (206, 214, 244), (1022, 146), 5)
        elif self.name == "dusk":
            draw.glow(s, (860, 440), 340, (255, 190, 120), 0.7)
            pygame.draw.circle(s, (255, 226, 170), (860, 440), 54)
        elif self.name == "meadow":
            draw.glow(s, (1040, 120), 220, (255, 250, 210), 0.5)
        return s

    def draw(self, surf, cam_x: float, cam_y: float, t: float) -> None:
        surf.blit(self.sky, (0, 0))
        for x, y, ph in self.twinkles:
            a = 0.5 + 0.5 * math.sin(t * 2.2 + ph)
            v = int(120 + 135 * a)
            pygame.draw.circle(surf, (v, v, 255), (x, y), 1.4 + a)
        for x, y, sp, i, par in self.clouds:
            sprite = _cloud(i, 1.0 + (i % 3) * 0.25)
            span = WIDTH + 400
            cx = (x + t * sp - cam_x * par) % span - 200
            surf.blit(sprite, (cx, y - cam_y * par * 0.3))
        for layer, par, top_y, fill in self.layers:
            w, h = layer.get_size()
            x = -((cam_x * par) % w)
            if fill is None:
                y = min(0.0, top_y - cam_y * par * 0.2)
            else:
                y = top_y - cam_y * par * 0.45
            surf.blit(layer, (x, y))
            if x + w < WIDTH:
                surf.blit(layer, (x + w, y))
            if fill is not None and y + h < HEIGHT:
                surf.fill(fill, (0, int(y + h), WIDTH, HEIGHT - int(y + h)))
        if self.kind == "motes":
            for x, y, sp, ph in self.motes:
                px = (x + t * sp * 0.6 + math.sin(t * 0.5 + ph) * 14 - cam_x * 0.12) % WIDTH
                py = (y - t * sp * 0.5 - cam_y * 0.08) % HEIGHT
                a = 0.5 + 0.5 * math.sin(t + ph)
                disc = draw.circle_surface(1.2 + a, (255, 210, 130, 90 + int(100 * a)))
                surf.blit(disc, (px, py))
        elif self.kind == "bubbles":
            for x, y, sp, ph in self.motes:
                px = (x + math.sin(t * 0.8 + ph) * 12 - cam_x * 0.1) % WIDTH
                py = (y - t * sp * 2.0 - cam_y * 0.1) % HEIGHT
                pygame.draw.circle(surf, (200, 240, 255), (px, py), 2 + sp / 9, 1)
