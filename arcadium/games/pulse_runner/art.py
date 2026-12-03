"""Cached procedural art for Pulse Runner: obstacle sprites, the cube and baked backdrops."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...gfx import draw
from .sim import BOT, CLEAR, SPAN, TOP, UNIT, WALL_H

SS = 3
_cache: dict = {}


def _opaque(img):
    """Match the display format so big blits skip alpha work."""
    try:
        if pygame.display.get_surface() is not None:
            return img.convert()
    except pygame.error:
        pass
    return img


def _mix(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def _canvas(w, h, fn):
    """Draw at 3x scale with ``fn(surface, scale)`` then smooth down."""
    big = pygame.Surface((w * SS, h * SS), pygame.SRCALPHA)
    fn(big, SS)
    return pygame.transform.smoothscale(big, (w, h))


def spike(color, flip=False):
    key = ("spike", color, flip)
    hit = _cache.get(key)
    if hit:
        return hit
    h = 38

    def fn(s, k):
        pts = [(2 * k, h * k), (UNIT * k / 2, 2 * k), ((UNIT - 2) * k, h * k)]
        pygame.draw.polygon(s, _mix(color, (0, 0, 0), 0.62), pts)
        inner = [(8 * k, (h - 3) * k), (UNIT * k / 2, 12 * k), ((UNIT - 8) * k, (h - 3) * k)]
        pygame.draw.polygon(s, _mix(color, (0, 0, 0), 0.35), inner)
        pygame.draw.polygon(s, color, pts, 3 * k)
        pygame.draw.line(s, (255, 255, 255), (UNIT * k / 2, 6 * k), (UNIT * k / 2, 14 * k), 2 * k)

    img = _canvas(UNIT, h, fn)
    if flip:
        img = pygame.transform.flip(img, False, True)
    _cache[key] = img
    return img


def wall(color, w, flip=False):
    key = ("wall", color, w, flip)
    hit = _cache.get(key)
    if hit:
        return hit
    h = int(WALL_H)

    def fn(s, k):
        pygame.draw.rect(s, _mix(color, (0, 0, 0), 0.7), (0, 0, w * k, h * k), border_radius=4 * k)
        for i in range(-h, w + h, 22):
            pygame.draw.line(s, _mix(color, (0, 0, 0), 0.45), (i * k, h * k), ((i + h) * k, 0), 7 * k)
        pygame.draw.rect(s, color, (0, 0, w * k, h * k), 3 * k, border_radius=4 * k)
        pygame.draw.rect(s, (255, 255, 255), (4 * k, 4 * k, (w - 8) * k, 2 * k))

    img = _canvas(w, h, fn)
    if flip:
        img = pygame.transform.flip(img, False, True)
    _cache[key] = img
    return img


def gate(color, w, flip=False):
    """A laser curtain: emitters at both ends and bars across the gap in between."""
    key = ("gate", color, w, flip)
    hit = _cache.get(key)
    if hit:
        return hit
    h = int(BOT - TOP - CLEAR)

    def fn(s, k):
        s.fill((0, 0, 0, 0))
        for i in range(0, h, 9):
            a = 70 + 60 * ((i // 9) % 2)
            pygame.draw.rect(s, (*color, a), (6 * k, i * k, (w - 12) * k, 4 * k))
        pygame.draw.rect(s, (*color, 46), (6 * k, 0, (w - 12) * k, h * k))
        for x in (3, w - 3):
            pygame.draw.line(s, color, (x * k, 0), (x * k, h * k), 3 * k)
        pygame.draw.rect(s, (255, 255, 255), (0, (h - 14) * k, w * k, 14 * k), border_radius=4 * k)
        pygame.draw.rect(s, color, (0, (h - 14) * k, w * k, 14 * k), 3 * k, border_radius=4 * k)
        for i in range(3):   # hazard chevrons on the emitter
            x = (10 + i * 20) * k
            pygame.draw.polygon(s, color, [(x, (h - 3) * k), (x + 8 * k, (h - 11) * k), (x + 12 * k, (h - 11) * k),
                                           (x + 4 * k, (h - 3) * k)])

    img = _canvas(w, h, fn)
    if flip:
        img = pygame.transform.flip(img, False, True)
    _cache[key] = img
    return img


def pad(color, w, flip=False):
    key = ("pad", color, w, flip)
    hit = _cache.get(key)
    if hit:
        return hit
    h = 16

    def fn(s, k):
        pygame.draw.rect(s, _mix(color, (0, 0, 0), 0.6), (0, 4 * k, w * k, 12 * k), border_radius=5 * k)
        pygame.draw.rect(s, color, (0, 4 * k, w * k, 12 * k), 3 * k, border_radius=5 * k)
        for i in range(3):
            x = (8 + i * 15) * k
            pygame.draw.polygon(s, (255, 255, 255), [(x, 14 * k), (x + 6 * k, 6 * k), (x + 12 * k, 14 * k),
                                                     (x + 9 * k, 14 * k), (x + 6 * k, 10 * k), (x + 3 * k, 14 * k)])

    img = _canvas(w, h, fn)
    if flip:
        img = pygame.transform.flip(img, False, True)
    _cache[key] = img
    return img


def portal(color):
    key = ("portal", color)
    hit = _cache.get(key)
    if hit:
        return hit
    w, h = 54, int(SPAN)

    def fn(s, k):
        for i in range(4):
            a = 30 + i * 18
            pygame.draw.ellipse(s, (*color, a), ((4 + i * 4) * k, (i * 8) * k, (w - 8 - i * 8) * k, (h - i * 16) * k))
        pygame.draw.ellipse(s, color, (3 * k, 0, (w - 6) * k, h * k), 4 * k)
        pygame.draw.ellipse(s, (255, 255, 255), (12 * k, 20 * k, (w - 24) * k, (h - 40) * k), 2 * k)

    img = _canvas(w, h, fn)
    _cache[key] = img
    return img


def cube(color, size=44):
    """The runner: a bright cube with a visor, drawn once and rotated per frame."""
    key = ("cube", color, size)
    hit = _cache.get(key)
    if hit:
        return hit
    pad_ = 14
    full = size + pad_ * 2

    def fn(s, k):
        for i in range(6):
            r = (size / 2 + pad_ - i * 2) * k
            pygame.draw.circle(s, (*color, 10 + i * 4), (full * k / 2, full * k / 2), r)
        body = pygame.Rect(pad_ * k, pad_ * k, size * k, size * k)
        pygame.draw.rect(s, _mix(color, (0, 0, 0), 0.5), body, border_radius=7 * k)
        inner = body.inflate(-10 * k, -10 * k)
        pygame.draw.rect(s, _mix(color, (255, 255, 255), 0.15), inner, border_radius=4 * k)
        pygame.draw.rect(s, (255, 255, 255), body, 3 * k, border_radius=7 * k)
        eye_y = pad_ * k + size * k * 0.38
        for ex in (0.32, 0.68):
            pygame.draw.rect(s, (14, 16, 30), (pad_ * k + size * k * ex - 4 * k, eye_y - 6 * k, 8 * k, 12 * k),
                             border_radius=3 * k)

    img = _canvas(full, full, fn)
    _cache[key] = img
    return img


def flag(color):
    key = ("flag", color)
    hit = _cache.get(key)
    if hit:
        return hit

    def fn(s, k):
        pygame.draw.line(s, (255, 255, 255), (4 * k, 2 * k), (4 * k, 34 * k), 3 * k)
        pygame.draw.polygon(s, color, [(5 * k, 3 * k), (22 * k, 10 * k), (5 * k, 17 * k)])

    img = _canvas(26, 36, fn)
    _cache[key] = img
    return img


# --------------------------------------------------------------------------- backdrops


def backdrop(pal: dict, seed: int):
    """Sky with a sun, plus two tileable parallax layers of skyline silhouettes."""
    key = ("bg", seed)
    hit = _cache.get(key)
    if hit:
        return hit
    rnd = random.Random(seed * 31 + 7)
    sky = draw.vgradient((WIDTH, HEIGHT), pal["top"], pal["bot"]).copy()
    # soft horizontal bands for depth
    for i in range(6):
        y = 120 + i * 70
        band = pygame.Surface((WIDTH, 22), pygame.SRCALPHA)
        band.fill((*pal["acc2"], 5 + i))
        sky.blit(band, (0, y))
    far = pygame.Surface((WIDTH, 262), pygame.SRCALPHA)
    mid = pygame.Surface((WIDTH, 160), pygame.SRCALPHA)
    base_far = _mix(pal["bot"], pal["top"], 0.25)
    base_mid = _mix(pal["bot"], (0, 0, 0), 0.35)
    x = 0
    while x < WIDTH:
        w = rnd.randint(46, 120)
        h = rnd.randint(90, 250)
        r = pygame.Rect(x, far.get_height() - h, min(w, WIDTH - x), h)
        pygame.draw.rect(far, base_far, r)
        for wy in range(r.y + 12, r.bottom - 10, 22):
            for wx in range(r.x + 8, r.right - 10, 18):
                if rnd.random() < 0.22:
                    pygame.draw.rect(far, _mix(base_far, pal["acc2"], 0.55), (wx, wy, 6, 8))
        x += w + rnd.randint(4, 20)
    x = 0
    while x < WIDTH:
        w = rnd.randint(30, 70)
        h = rnd.randint(50, 150)
        kind = rnd.random()
        if kind < 0.5:
            pygame.draw.rect(mid, base_mid, (x, mid.get_height() - h, w, h))
            pygame.draw.rect(mid, _mix(base_mid, pal["acc"], 0.35), (x, mid.get_height() - h, w, 3))
        else:
            pts = [(x, mid.get_height()), (x + w / 2, mid.get_height() - h), (x + w, mid.get_height())]
            pygame.draw.polygon(mid, base_mid, pts)
            pygame.draw.polygon(mid, _mix(base_mid, pal["acc"], 0.3), pts, 2)
        x += w + rnd.randint(20, 90)
    out = (_opaque(sky), far, mid)
    _cache[key] = out
    return out


def sun(pal, r):
    key = ("sun", pal["sun"], r)
    hit = _cache.get(key)
    if hit:
        return hit
    s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    for i in range(r, 0, -2):
        k = i / r
        pygame.draw.circle(s, (*pal["sun"], int(255 * (1 - k) ** 1.6 * 0.6)), (r, r), i)
    pygame.draw.circle(s, _mix(pal["sun"], (255, 255, 255), 0.35), (r, r), int(r * 0.36))
    _cache[key] = s
    return s


def panel(color, w, h, top_edge: bool):
    """A floor or ceiling slab with a faint inner gradient."""
    key = ("panel", color, w, h, top_edge)
    hit = _cache.get(key)
    if hit:
        return hit
    a, b = _mix(color, (255, 255, 255), 0.08), _mix(color, (0, 0, 0), 0.25)
    g = draw.vgradient((w, h), a, b) if top_edge else draw.vgradient((w, h), b, a)
    g = _opaque(g)
    _cache[key] = g
    return g


def clear_cache() -> None:
    _cache.clear()


def wobble(t: float, k: float = 1.0) -> float:
    return math.sin(t * 6.0 * k)
