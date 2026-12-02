"""Procedural art for Lantern Depths: lit tiles, creatures and item glyphs (all cached)."""

from __future__ import annotations

import math

import pygame

from ...gfx import draw, theme
from . import data

T = 40                      # tile size in pixels
LEVELS = 8                  # light steps for tiles and creatures (0 = remembered, dim)
_cache: dict = {}
SS = 4


def _surf(w, h, fn, ss=SS) -> pygame.Surface:
    big = pygame.Surface((w * ss, h * ss), pygame.SRCALPHA)
    fn(big, ss)
    return pygame.transform.smoothscale(big, (w, h))


def _c(s, color, c, r, k, width=0):
    pygame.draw.circle(s, color, (c[0] * k, c[1] * k), r * k, int(width * k))


def _p(s, color, pts, k, width=0):
    pygame.draw.polygon(s, color, [(x * k, y * k) for x, y in pts], int(width * k))


def _r(s, color, rect, k, radius=0, width=0):
    x, y, w, h = rect
    pygame.draw.rect(s, color, (x * k, y * k, w * k, h * k), int(width * k), border_radius=int(radius * k))


def _l(s, color, a, b, k, width=1):
    pygame.draw.line(s, color, (a[0] * k, a[1] * k), (b[0] * k, b[1] * k), max(1, int(width * k)))


def light_mult(level: int):
    """RGB multiplier for a light level: warm near the lantern, cold and dim far away."""
    if level <= 0:
        return (44, 52, 78)
    b = level / (LEVELS - 1)
    return (int(255 * min(1.0, 0.16 + b * 0.9)), int(255 * (0.15 + b * 0.8)), int(255 * (0.18 + b * 0.62)))


def shade(img: pygame.Surface, level: int) -> pygame.Surface:
    out = img.copy()
    out.fill(light_mult(level), special_flags=pygame.BLEND_RGB_MULT)
    return out


# --------------------------------------------------------------------------- tiles


def _base_tile(kind: int, variant: int) -> pygame.Surface:
    def fn(s, k):
        if kind == 0:   # wall: rough stone blocks seen from above
            s.fill((46, 50, 74))
            for row in range(3):
                y = row * 13.3
                off = 0 if (row + variant) % 2 == 0 else 10
                _l(s, (28, 31, 48), (0, y), (T, y), k, 1.4)
                for x in range(-10 + off, T, 20):
                    _l(s, (28, 31, 48), (x, y), (x, y + 13.3), k, 1.4)
            _r(s, (64, 70, 100, 150), (1, 1, T - 2, 4), k, 1)
            _c(s, (60, 66, 96), (8 + variant * 7, 28), 1.6, k)
        else:
            s.fill((74, 70, 92))
            _r(s, (84, 80, 104), (1, 1, T - 2, T - 2), k, 2)
            _l(s, (58, 54, 76), (0, 0), (T, 0), k, 1.2)
            _l(s, (58, 54, 76), (0, 0), (0, T), k, 1.2)
            if variant == 1:
                _l(s, (60, 56, 80), (8, 14), (17, 20), k, 1)
                _l(s, (60, 56, 80), (17, 20), (14, 28), k, 1)
            elif variant == 2:
                _c(s, (92, 88, 114), (27, 12), 3, k)
            elif variant == 3:
                _r(s, (66, 62, 86), (8, 22, 12, 7), k, 2)
        if kind == 2:   # stairs down
            s.fill((54, 50, 70))
            for i in range(5):
                _r(s, (30 + i * 10, 26 + i * 8, 40 - i * 4), (4 + i * 3, 4 + i * 6, T - 8 - i * 6, 5), k, 1)
            _p(s, (255, 205, 100), [(20, 31), (30, 20), (24, 20), (24, 9), (16, 9), (16, 20), (10, 20)], k)
            _p(s, (150, 100, 30), [(20, 31), (30, 20), (24, 20), (24, 9), (16, 9), (16, 20), (10, 20)], k, 1.2)
        elif kind == 3:  # stairs up (arrival point)
            s.fill((60, 58, 80))
            _r(s, (50, 48, 68), (6, 6, T - 12, T - 12), k, 4)
            _r(s, (120, 116, 150), (6, 6, T - 12, T - 12), k, 4, 1.6)
            _c(s, (150, 146, 180), (20, 20), 3.5, k)

    return _surf(T, T, fn)


def tile(kind: int, variant: int, level: int) -> pygame.Surface:
    key = ("tile", kind, variant if kind < 2 else 0, level)
    hit = _cache.get(key)
    if hit is None:
        base_key = ("tilebase", kind, variant if kind < 2 else 0)
        base = _cache.get(base_key)
        if base is None:
            base = _cache[base_key] = _base_tile(kind, variant)
        hit = _cache[key] = shade(base, level)
    return hit


# --------------------------------------------------------------------------- creatures


def creature_base(kind: str, state: int = 0) -> pygame.Surface:
    """Full-bright creature sprite on a transparent tile. state 1 = revealed mimic, armed bloat."""
    key = ("cbase", kind, state)
    hit = _cache.get(key)
    if hit:
        return hit
    big_kinds = ("boss1", "boss2")
    size = 60 if kind in big_kinds else T
    col = data.MONSTERS.get(kind, {}).get("color", (200, 200, 200))
    dark = theme.shade(col, 0.45)
    light = theme.mix(col, (255, 255, 255), 0.5)

    def fn(s, k):
        m = size / 2
        eye = (255, 250, 210)
        if kind == "player":
            _p(s, (70, 90, 150), [(m, 9), (m + 11, 33), (m - 11, 33)], k)
            _p(s, (96, 120, 190), [(m, 9), (m + 6, 33), (m - 6, 33)], k)
            _c(s, (222, 190, 150), (m, 14), 6, k)
            _p(s, (50, 66, 120), [(m - 8, 14), (m, 5), (m + 8, 14), (m + 5, 18), (m - 5, 18)], k)
            _c(s, (20, 20, 30), (m + 1, 15), 3.2, k)
            _c(s, (255, 214, 120), (m + 11, 24), 4, k)           # the lantern
            _c(s, (255, 250, 220), (m + 11, 24), 2, k)
            _l(s, (120, 90, 50), (m + 8, 20), (m + 11, 20), k, 1.4)
        elif kind in ("grunt", "imp"):
            r = 12 if kind == "grunt" else 9
            _c(s, dark, (m, m + 3), r + 1, k)
            _c(s, col, (m, m + 2), r, k)
            _c(s, eye, (m - 4, m), 3 if kind == "grunt" else 2.4, k)
            _c(s, eye, (m + 4, m), 3 if kind == "grunt" else 2.4, k)
            _c(s, (20, 20, 30), (m - 4, m + 0.5), 1.4, k)
            _c(s, (20, 20, 30), (m + 4, m + 0.5), 1.4, k)
            if kind == "imp":
                _p(s, col, [(m - 7, m - 6), (m - 4, m - 15), (m - 1, m - 7)], k)
                _p(s, col, [(m + 7, m - 6), (m + 4, m - 15), (m + 1, m - 7)], k)
        elif kind == "scuttler":
            for i in range(3):
                for sgn in (-1, 1):
                    _l(s, dark, (m, m + 2), (m + sgn * 15, m - 6 + i * 7), k, 2)
                    _l(s, dark, (m + sgn * 15, m - 6 + i * 7), (m + sgn * 17, m - 2 + i * 7), k, 2)
            _c(s, col, (m, m + 2), 7, k)
            _c(s, light, (m, m + 3), 4, k)
            _c(s, eye, (m - 2.5, m - 1), 1.8, k)
            _c(s, eye, (m + 2.5, m - 1), 1.8, k)
        elif kind == "bloat":
            _c(s, dark, (m, m + 3), 13, k)
            _c(s, col, (m, m + 3), 11.5, k)
            _l(s, dark, (m - 11, m + 3), (m + 11, m + 3), k, 1.6)
            _l(s, dark, (m, m - 8), (m, m + 14), k, 1.6)
            _l(s, (150, 120, 70), (m + 2, m - 9), (m + 6, m - 15), k, 2)
            _c(s, (255, 230, 120) if state else (160, 130, 80), (m + 7, m - 16), 3 if state else 2, k)
            if state:
                _c(s, (255, 255, 255), (m, m + 3), 12, k, 1.5)
        elif kind == "mimic":
            _r(s, (96, 62, 32), (6, 14, 28, 20), k, 3)
            _r(s, (150, 100, 52), (6, 8, 28, 13), k, 3)
            _r(s, (255, 205, 100), (6, 19, 28, 3), k, 0)
            if state:       # revealed: the lid yawns open and teeth show
                _r(s, (60, 20, 30), (8, 16, 24, 10), k, 2)
                for i in range(5):
                    _p(s, (240, 240, 230), [(9 + i * 5, 16), (11.5 + i * 5, 22), (14 + i * 5, 16)], k)
                _c(s, (255, 90, 90), (m - 6, 11), 2.4, k)
                _c(s, (255, 90, 90), (m + 6, 11), 2.4, k)
            else:
                _r(s, (255, 214, 120), (m - 3, 19, 6, 7), k, 1.5)
        elif kind == "caster":
            _p(s, dark, [(m, 8), (m + 12, 34), (m - 12, 34)], k)
            _p(s, col, [(m, 10), (m + 9, 33), (m - 9, 33)], k)
            _c(s, (20, 20, 40), (m, 18), 5, k)
            _c(s, eye, (m - 2, 18), 1.4, k)
            _c(s, eye, (m + 2, 18), 1.4, k)
            _c(s, light, (m + 11, 12), 4, k)
            _c(s, (255, 255, 255), (m + 11, 12), 2, k)
        elif kind == "brute":
            _r(s, dark, (6, 8, 28, 28), k, 7)
            _r(s, col, (8, 10, 24, 24), k, 6)
            _p(s, (230, 230, 210), [(8, 12), (5, 4), (13, 10)], k)
            _p(s, (230, 230, 210), [(32, 12), (35, 4), (27, 10)], k)
            _c(s, eye, (m - 5, 17), 2.6, k)
            _c(s, eye, (m + 5, 17), 2.6, k)
            _r(s, dark, (m - 7, 25, 14, 5), k, 2)
            _p(s, (240, 240, 220), [(m - 6, 25), (m - 4, 29), (m - 2, 25)], k)
            _p(s, (240, 240, 220), [(m + 6, 25), (m + 4, 29), (m + 2, 25)], k)
        elif kind == "wraith":
            pts = [(m - 11, 34), (m - 11, 16), (m - 6, 7), (m + 6, 7), (m + 11, 16), (m + 11, 34), (m + 7, 30), (m + 3, 35),
                   (m - 1, 30), (m - 5, 35), (m - 8, 30)]
            _p(s, (*col, 190), pts, k)
            _c(s, (20, 24, 50), (m - 4, 17), 3, k)
            _c(s, (20, 24, 50), (m + 4, 17), 3, k)
            _c(s, (20, 24, 50), (m, 25), 2.6, k)
        elif kind == "summoner":
            _p(s, dark, [(m - 11, 36), (m - 6, 12), (m + 6, 12), (m + 11, 36)], k)
            _p(s, col, [(m - 9, 35), (m - 5, 14), (m + 5, 14), (m + 9, 35)], k)
            _c(s, (24, 14, 34), (m, 15), 5.5, k)
            _p(s, (255, 214, 100), [(m - 6, 8), (m - 3, 3), (m, 8), (m + 3, 3), (m + 6, 8)], k)
            _c(s, eye, (m - 2, 15), 1.4, k)
            _c(s, eye, (m + 2, 15), 1.4, k)
            _l(s, (150, 110, 60), (m + 12, 8), (m + 12, 36), k, 2)
            _c(s, (255, 120, 220), (m + 12, 7), 3, k)
        elif kind == "boss1":
            _c(s, dark, (m, m + 4), 22, k)
            _c(s, col, (m, m + 4), 19, k)
            _p(s, (235, 230, 210), [(m - 15, m - 6), (m - 25, m - 22), (m - 7, m - 14)], k)
            _p(s, (235, 230, 210), [(m + 15, m - 6), (m + 25, m - 22), (m + 7, m - 14)], k)
            _c(s, eye, (m - 7, m), 4, k)
            _c(s, eye, (m + 7, m), 4, k)
            _c(s, (60, 10, 20), (m - 7, m + 0.5), 2, k)
            _c(s, (60, 10, 20), (m + 7, m + 0.5), 2, k)
            _r(s, (50, 14, 20), (m - 11, m + 9, 22, 8), k, 3)
            for i in range(5):
                _p(s, (240, 236, 220), [(m - 10 + i * 5, m + 9), (m - 7.5 + i * 5, m + 14), (m - 5 + i * 5, m + 9)], k)
        elif kind == "boss2":
            _c(s, (60, 36, 20), (m, m + 3), 22, k)
            _c(s, col, (m, m + 3), 19, k)
            _c(s, (255, 244, 190), (m, m + 3), 12, k)
            _c(s, (40, 20, 10), (m, m + 5), 7, k)
            for i in range(8):
                a = i * math.tau / 8
                _p(s, (80, 40, 20), [(m + math.cos(a - 0.2) * 20, m + 3 + math.sin(a - 0.2) * 20),
                                      (m + math.cos(a) * 28, m + 3 + math.sin(a) * 28),
                                      (m + math.cos(a + 0.2) * 20, m + 3 + math.sin(a + 0.2) * 20)], k)
            _c(s, (255, 255, 255), (m - 7, m - 4), 2.4, k)
            _c(s, (255, 255, 255), (m + 7, m - 4), 2.4, k)

    hit = _cache[key] = _surf(size, size, fn)
    return hit


def creature(kind: str, state: int, level: int, flash: bool = False) -> pygame.Surface:
    key = ("creature", kind, state, level, flash)
    hit = _cache.get(key)
    if hit is None:
        base = creature_base(kind, state)
        hit = shade(base, level) if level < LEVELS else base
        if flash:
            hit = hit.copy()
            hit.fill((150, 150, 150, 0), special_flags=pygame.BLEND_RGB_ADD)
        _cache[key] = hit
    return hit


# --------------------------------------------------------------------------- item glyphs


def potion_surface(color, shape: str, size: int = 28) -> pygame.Surface:
    key = ("potion", tuple(color), shape, size)
    hit = _cache.get(key)
    if hit:
        return hit

    def fn(s, k):
        m = size / 2
        sc = size / 28
        glass = (210, 225, 245)
        if shape == "round":
            _c(s, glass, (m, m + 3 * sc), 9 * sc, k)
            _c(s, color, (m, m + 3.5 * sc), 7.6 * sc, k)
            _r(s, glass, (m - 2.2 * sc, 3 * sc, 4.4 * sc, 7 * sc), k, 1)
        elif shape == "tall":
            _r(s, glass, (m - 5 * sc, 7 * sc, 10 * sc, 19 * sc), k, 3 * sc)
            _r(s, color, (m - 3.8 * sc, 11 * sc, 7.6 * sc, 13.6 * sc), k, 2 * sc)
            _r(s, glass, (m - 2 * sc, 3 * sc, 4 * sc, 5 * sc), k, 1)
        elif shape == "square":
            _r(s, glass, (m - 8 * sc, 10 * sc, 16 * sc, 15 * sc), k, 2)
            _r(s, color, (m - 6.6 * sc, 12.6 * sc, 13.2 * sc, 11 * sc), k, 1.5)
            _r(s, glass, (m - 3 * sc, 4 * sc, 6 * sc, 7 * sc), k, 1)
        elif shape == "triangle":
            _p(s, glass, [(m, 6 * sc), (m + 10 * sc, 25 * sc), (m - 10 * sc, 25 * sc)], k)
            _p(s, color, [(m, 11 * sc), (m + 7.6 * sc, 23.4 * sc), (m - 7.6 * sc, 23.4 * sc)], k)
            _r(s, glass, (m - 2 * sc, 2 * sc, 4 * sc, 6 * sc), k, 1)
        elif shape == "gem":
            pts = [(m, 3 * sc), (m + 9 * sc, 12 * sc), (m, 25 * sc), (m - 9 * sc, 12 * sc)]
            _p(s, glass, pts, k)
            _p(s, color, [(m, 6 * sc), (m + 6.6 * sc, 12 * sc), (m, 21 * sc), (m - 6.6 * sc, 12 * sc)], k)
        else:  # drop
            _p(s, glass, [(m, 2 * sc), (m + 8 * sc, 15 * sc), (m, 26 * sc), (m - 8 * sc, 15 * sc)], k)
            _c(s, glass, (m, 17 * sc), 9 * sc, k)
            _c(s, color, (m, 17.5 * sc), 7.4 * sc, k)
        _c(s, (255, 255, 255, 200), (m - 3 * sc, m + 1 * sc), 1.6 * sc, k)

    hit = _cache[key] = _surf(size, size, fn)
    return hit


def item_surface(kind: str, d: dict, look=None, size: int = 28) -> pygame.Surface:
    """Glyph for a floor item or inventory item. ``look`` is (colour index, shape) for potions."""
    if kind == "potion":
        ci, shape = look
        return potion_surface(data.COLOURS[ci][1], shape, size)
    key = ("item", kind, d.get("tier", 0) if kind in ("weapon", "armour") else d.get("id", ""), size)
    hit = _cache.get(key)
    if hit:
        return hit
    tier = d.get("tier", 0)

    def fn(s, k):
        m = size / 2
        sc = size / 28
        if kind == "gold":
            for dx, dy in ((-5, 3), (5, 4), (0, -1)):
                _c(s, (190, 130, 30), (m + dx * sc, m + dy * sc + 1), 6 * sc, k)
                _c(s, (255, 214, 90), (m + dx * sc, m + dy * sc), 6 * sc, k)
                _c(s, (255, 244, 170), (m + dx * sc, m + dy * sc), 3.2 * sc, k)
        elif kind == "oil":
            _r(s, (120, 80, 40), (m - 6 * sc, 12 * sc, 12 * sc, 13 * sc), k, 3 * sc)
            _r(s, (255, 170, 60), (m - 4.6 * sc, 14 * sc, 9.2 * sc, 9 * sc), k, 2 * sc)
            _r(s, (90, 60, 30), (m - 2.4 * sc, 8 * sc, 4.8 * sc, 5 * sc), k, 1)
            _p(s, (255, 230, 120), [(m, 1.5 * sc), (m + 3 * sc, 7 * sc), (m - 3 * sc, 7 * sc)], k)
        elif kind == "scroll":
            _r(s, (232, 218, 170), (m - 8 * sc, 6 * sc, 16 * sc, 17 * sc), k, 3 * sc)
            _r(s, (190, 170, 120), (m - 9 * sc, 5 * sc, 18 * sc, 4 * sc), k, 2 * sc)
            _r(s, (190, 170, 120), (m - 9 * sc, 21 * sc, 18 * sc, 4 * sc), k, 2 * sc)
            for i in range(3):
                _l(s, (130, 100, 70), (m - 5 * sc, (11 + i * 3.4) * sc), (m + 5 * sc, (11 + i * 3.4) * sc), k, 1.2)
            sid = d.get("id")
            c = {"teleport": (150, 130, 255), "map": (90, 200, 160), "fire": (255, 120, 70)}.get(sid, (200, 60, 60))
            _c(s, c, (m + 6 * sc, 22 * sc), 3.4 * sc, k)
        elif kind == "weapon":
            blade = [(190, 190, 200), (214, 214, 224), (200, 170, 120), (160, 160, 175), (150, 230, 250), (255, 120, 120)][tier]
            if tier in (2, 3):   # axe / mace head
                _l(s, (120, 80, 50), (m - 7 * sc, 24 * sc), (m + 5 * sc, 6 * sc), k, 3 * sc)
                _p(s, blade, [(m + 1 * sc, 4 * sc), (m + 11 * sc, 9 * sc), (m + 7 * sc, 15 * sc), (m, 11 * sc)], k)
            else:
                _l(s, (210, 190, 120), (m - 7 * sc, 22 * sc), (m - 3 * sc, 18 * sc), k, 3 * sc)
                _l(s, (130, 90, 50), (m - 9 * sc, 24 * sc), (m - 6 * sc, 21 * sc), k, 3.4 * sc)
                _l(s, blade, (m - 3 * sc, 18 * sc), (m + 9 * sc, 4 * sc), k, 3.6 * sc + tier * 0.4)
                _l(s, (255, 255, 255), (m - 1 * sc, 16 * sc), (m + 8 * sc, 5 * sc), k, 1)
        elif kind == "armour":
            col = [(150, 120, 90), (170, 130, 90), (140, 100, 70), (170, 180, 200), (130, 150, 190), (255, 200, 90)][tier]
            _p(s, col, [(m - 10 * sc, 8 * sc), (m - 5 * sc, 5 * sc), (m + 5 * sc, 5 * sc), (m + 10 * sc, 8 * sc),
                        (m + 8 * sc, 25 * sc), (m - 8 * sc, 25 * sc)], k)
            _p(s, theme.shade(col, 0.6), [(m - 10 * sc, 8 * sc), (m - 5 * sc, 5 * sc), (m + 5 * sc, 5 * sc), (m + 10 * sc, 8 * sc),
                                           (m + 8 * sc, 25 * sc), (m - 8 * sc, 25 * sc)], k, 1.5)
            _l(s, theme.shade(col, 0.6), (m, 7 * sc), (m, 24 * sc), k, 1.4)
        elif kind == "chest":
            _r(s, (96, 62, 32), (m - 11 * sc, 12 * sc, 22 * sc, 13 * sc), k, 2 * sc)
            _r(s, (150, 100, 52), (m - 11 * sc, 7 * sc, 22 * sc, 9 * sc), k, 3 * sc)
            _r(s, (255, 205, 100), (m - 11 * sc, 14 * sc, 22 * sc, 2.4 * sc), k)
            _r(s, (255, 214, 120), (m - 2.4 * sc, 13 * sc, 4.8 * sc, 6 * sc), k, 1)

    hit = _cache[key] = _surf(size, size, fn)
    return hit


def dim(img: pygame.Surface, level: int) -> pygame.Surface:
    key = ("dim", id(img), level)
    hit = _cache.get(key)
    if hit is None:
        hit = _cache[key] = shade(img, level)
    return hit


def glow_disc(radius: int):
    return draw.glow_surface(radius, (255, 190, 100), 0.5)


def prewarm() -> None:
    """Build every tile and creature variant up front so no frame pays for a cache miss."""
    for kind, variants in ((0, 4), (1, 4), (2, 1), (3, 1)):
        for v in range(variants):
            for lvl in range(LEVELS):
                tile(kind, v, lvl)
    for lvl in range(LEVELS):
        for kind in data.MONSTERS:
            states = (0, 1) if kind in ("mimic", "bloat") else (0,)
            for st in states:
                creature(kind, st, lvl)
    creature("player", 0, LEVELS)
    creature("player", 0, LEVELS, True)
    for r in range(32, 480, 16):
        glow_disc(r)
