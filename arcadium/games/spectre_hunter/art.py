"""Procedural art for Spectre Hunter: themes, tiles, scenery layers, decor, and every sprite.

Sprites are drawn once at 3x and smooth-scaled into caches. Scenery layers are baked into
tileable strips so drawing a frame is a handful of blits.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...gfx import draw
from .levels import T_CRUMBLE, T_LADDER, T_LADDER_TOP, T_PLATFORM, T_SEAL, T_SPIKE, T_STONE, TILE

SS = 3
T = TILE

# name -> palette. "interior" themes have no open sky.
THEMES = {
    "town": dict(sky=((12, 14, 42), (74, 48, 98)), stone=(42, 50, 82), rim=(120, 140, 200), cap=(70, 92, 128),
                 plat=(120, 82, 56), fog=(96, 84, 140), glass=(255, 200, 120), moon=(236, 238, 255), style="cobble",
                 far=(26, 28, 62), mid=(18, 20, 44), fgc=(8, 9, 20), interior=False, light=(255, 188, 96)),
    "graveyard": dict(sky=((6, 18, 28), (46, 78, 78)), stone=(36, 50, 52), rim=(110, 170, 150), cap=(58, 108, 70),
                      plat=(88, 80, 70), fog=(84, 140, 124), glass=(150, 255, 190), moon=(216, 240, 230),
                      style="grass", far=(18, 36, 42), mid=(12, 24, 30), fgc=(5, 10, 12), interior=False,
                      light=(150, 235, 170)),
    "manor": dict(sky=((26, 12, 22), (58, 28, 38)), stone=(64, 38, 42), rim=(170, 118, 96), cap=(122, 72, 52),
                  plat=(140, 88, 56), fog=(110, 66, 78), glass=(255, 200, 130), moon=(220, 225, 255), style="plank",
                  far=(44, 22, 32), mid=(32, 16, 26), fgc=(14, 6, 12), interior=True, light=(255, 178, 96)),
    "roofs": dict(sky=((8, 12, 34), (44, 66, 118)), stone=(44, 62, 78), rim=(150, 215, 215), cap=(84, 150, 140),
                  plat=(130, 100, 70), fog=(74, 104, 156), glass=(255, 214, 140), moon=(230, 238, 255), style="slate",
                  far=(22, 32, 62), mid=(14, 22, 44), fgc=(6, 9, 20), interior=False, light=(255, 196, 110)),
    "vaults": dict(sky=((6, 12, 20), (20, 38, 52)), stone=(54, 64, 72), rim=(150, 195, 195), cap=(98, 112, 112),
                   plat=(110, 100, 84), fog=(50, 96, 108), glass=(130, 230, 255), moon=(200, 230, 240), style="bone",
                   far=(14, 26, 36), mid=(10, 18, 26), fgc=(4, 8, 12), interior=True, light=(120, 220, 255)),
    "finale": dict(sky=((22, 12, 54), (128, 64, 136)), stone=(88, 90, 130), rim=(225, 225, 255), cap=(150, 150, 205),
                   plat=(150, 140, 180), fog=(150, 106, 190), glass=(255, 220, 255), moon=(255, 250, 255),
                   style="marble", far=(46, 28, 84), mid=(30, 18, 60), fgc=(10, 6, 24), interior=False,
                   light=(255, 200, 255)),
}

AMBER = (255, 190, 90)
TEAL = (110, 230, 255)


def _hash(a: int, b: int) -> int:
    return (a * 73856093 ^ b * 19349663) & 0xFFFF


def mulc(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c[:3])


# --------------------------------------------------------------------------------------------- tiles
_TILES: dict = {}


def _tile_sprite(theme_name, kind, mask, var, depth):
    key = (theme_name, kind, mask, var, depth)
    s = _TILES.get(key)
    if s is not None:
        return s
    th = THEMES[theme_name]
    s = pygame.Surface((T, T), pygame.SRCALPHA)
    rnd = random.Random(hash(key) & 0xFFFFF)
    if kind == T_STONE:
        base = mulc(th["stone"], 1.0 - 0.16 * min(depth, 3) + (var - 1) * 0.05)
        s.fill(base)
        line = mulc(base, 0.72)
        for i, y in enumerate((13, 26, 39)):
            pygame.draw.line(s, line, (0, y), (T, y))
            off = (var * 9 + i * 17) % 20
            for x in range(off, T, 20):
                pygame.draw.line(s, line, (x, y - 13), (x, y))
        for _ in range(3):
            x, y = rnd.randrange(T), rnd.randrange(T)
            s.fill(mulc(base, rnd.choice((0.86, 1.14))), (x, y, rnd.randint(3, 7), rnd.randint(2, 4)))
        if not mask & 1:
            _cap(s, th, rnd, mask)
        if not mask & 8:
            pygame.draw.line(s, mulc(th["rim"], 0.5), (0, 8 if not mask & 1 else 0), (0, T))
        if not mask & 2:
            pygame.draw.line(s, mulc(base, 0.5), (T - 1, 0), (T - 1, T))
        if not mask & 4:
            s.fill(mulc(base, 0.55), (0, T - 4, T, 4))
    elif kind == T_PLATFORM:
        wood = th["plat"]
        pygame.draw.rect(s, mulc(wood, 0.8), (0, 0, T, 10))
        pygame.draw.rect(s, wood, (0, 0, T, 6))
        pygame.draw.line(s, mulc(th["rim"], 0.9), (0, 0), (T, 0))
        for x in range(4, T, 10):
            pygame.draw.line(s, mulc(wood, 0.6), (x, 1), (x, 9))
        for x in (6, 16, 26, 34):
            pygame.draw.rect(s, mulc(wood, 0.62), (x, 10, 3, 9))
        if not mask & 8:
            pygame.draw.polygon(s, mulc(wood, 0.55), [(0, 10), (12, 10), (0, 26)])
        if not mask & 2:
            pygame.draw.polygon(s, mulc(wood, 0.55), [(T, 10), (T - 12, 10), (T, 26)])
    elif kind == T_SPIKE:
        steel = (176, 190, 214)
        for i in range(4):
            x = i * 10
            pygame.draw.polygon(s, mulc(steel, 0.6), [(x, T), (x + 10, T), (x + 5, T - 24)])
            pygame.draw.polygon(s, steel, [(x + 5, T), (x + 10, T), (x + 5, T - 24)])
        pygame.draw.rect(s, (40, 44, 60), (0, T - 5, T, 5))
    elif kind in (T_LADDER, T_LADDER_TOP):
        wood = mulc(th["plat"], 1.15)
        for x in (9, 29):
            pygame.draw.rect(s, mulc(wood, 0.8), (x, 0, 3, T))
            pygame.draw.line(s, mulc(wood, 1.2), (x, 0), (x, T))
        for y in range(4, T, 10):
            pygame.draw.rect(s, wood, (9, y, 23, 3))
        if kind == T_LADDER_TOP:
            pygame.draw.rect(s, wood, (4, 0, 32, 4))
            pygame.draw.line(s, mulc(th["rim"], 0.9), (4, 0), (36, 0))
    _TILES[key] = s
    return s


def _cap(s, th, rnd, mask):
    cap, rim = th["cap"], th["rim"]
    style = th["style"]
    h = 9
    pygame.draw.rect(s, mulc(cap, 0.85), (0, 0, T, h))
    pygame.draw.rect(s, cap, (0, 0, T, 5))
    pygame.draw.line(s, rim, (0, 0), (T, 0))
    if style == "cobble":
        for x in range(0, T, 10):
            pygame.draw.line(s, mulc(cap, 0.55), (x, 0), (x, 5))
    elif style == "grass":
        for _ in range(9):
            x = rnd.randrange(T)
            pygame.draw.line(s, mulc(cap, rnd.choice((1.1, 1.3))), (x, 2), (x + rnd.randint(-2, 2), -0))
            pygame.draw.line(s, mulc(cap, 0.7), (x, 5), (x + rnd.randint(-1, 1), 9))
    elif style == "plank":
        for x in range(0, T, 20):
            pygame.draw.line(s, mulc(cap, 0.5), (x, 0), (x, h))
    elif style == "slate":
        for i, x in enumerate(range(0, T, 13)):
            pygame.draw.polygon(s, mulc(cap, 0.7 + 0.1 * (i % 2)), [(x, 0), (x + 13, 0), (x + 6, 9)])
    elif style == "bone":
        for x in range(4, T, 13):
            pygame.draw.circle(s, mulc(cap, 1.25), (x, 3), 2)
    elif style == "marble":
        pygame.draw.line(s, mulc(rim, 0.8), (6, 3), (24, 6))


def draw_tile(surf, tile_id, rect, c, r, m):
    """TileMap drawer. Crumbling floor and seals are drawn live by the game."""
    if tile_id in (T_CRUMBLE, T_SEAL):
        return
    name = m.meta["theme"]
    if tile_id == T_STONE:
        def same(cc, rr):
            return m.get(cc, rr) == T_STONE or (not m.in_bounds(cc, rr) and 0 <= rr < m.rows)
        mask = m.neighbours_mask(c, r, same)
        depth = 0
        k = r - 1
        while k >= 0 and m.get(c, k) in (T_STONE, T_CRUMBLE) and depth < 3:
            depth += 1
            k -= 1
        spr = _tile_sprite(name, T_STONE, mask, _hash(c, r) % 3, depth)
    elif tile_id in (T_PLATFORM, T_LADDER_TOP):
        mask = (2 if m.get(c + 1, r) == tile_id else 0) | (8 if m.get(c - 1, r) == tile_id else 0)
        spr = _tile_sprite(name, tile_id, mask, 0, 0)
        if tile_id == T_LADDER_TOP:
            surf.blit(_tile_sprite(name, T_LADDER, 0, 0, 0), rect.topleft)
    else:
        spr = _tile_sprite(name, tile_id, 0, 0, 0)
    surf.blit(spr, rect.topleft)


def crumble_sprite(theme_name, cracked: bool):
    key = ("crumble", theme_name, cracked)
    s = _TILES.get(key)
    if s is None:
        th = THEMES[theme_name]
        s = _tile_sprite(theme_name, T_STONE, 0, 1, 0).copy()
        s.fill(mulc(th["cap"], 0.9), (0, 0, T, 9))
        pygame.draw.rect(s, mulc(th["stone"], 0.4), (0, 0, T, T), 2)
        pts = [(8, 4), (14, 16), (10, 26), (18, 36)] if cracked else [(12, 6), (16, 14)]
        pygame.draw.lines(s, (10, 10, 16), False, pts, 2)
        pygame.draw.lines(s, (10, 10, 16), False, [(T - 8, 8), (T - 14, 20), (T - 10, 30)], 2)
        _TILES[key] = s
    return s


def minimap_color(tile_id):
    return {T_STONE: (120, 130, 170), T_PLATFORM: (170, 130, 90), T_SPIKE: (255, 100, 110), T_CRUMBLE: (190, 160, 120),
            T_LADDER: (150, 120, 80), T_LADDER_TOP: (150, 120, 80)}.get(tile_id, (90, 90, 120))


# ------------------------------------------------------------------------------------------ decor
_DECOR: dict = {}


def _canvas(w, h):
    return pygame.Surface((w * SS, h * SS), pygame.SRCALPHA)


def _fin(s, w, h):
    return pygame.transform.smoothscale(s, (w, h))


def _p(pts):
    return [(x * SS, y * SS) for x, y in pts]


def decor_sprite(name, theme_name):
    key = (name, theme_name)
    spr = _DECOR.get(key)
    if spr is not None:
        return spr
    th = THEMES[theme_name]
    body = mulc(th["stone"], 1.25)
    dark = mulc(th["stone"], 0.7)
    lit = mulc(th["rim"], 0.75)
    w, h = {"tomb": (34, 44), "barrow": (62, 52), "tree": (96, 150), "crate": (36, 34), "barrel": (30, 36),
            "column": (30, 96), "bones": (46, 22), "oil_lamp": (26, 60), "armour": (44, 84), "statue": (44, 100), "chimney": (30, 60),
            "bush": (52, 28), "urn": (24, 38), "fence": (40, 40), "clockpost": (22, 70)}[name]
    s = _canvas(w, h)
    if name == "tomb":
        pygame.draw.rect(s, body, (4 * SS, 14 * SS, 26 * SS, 30 * SS), border_top_left_radius=13 * SS,
                         border_top_right_radius=13 * SS)
        pygame.draw.rect(s, lit, (4 * SS, 14 * SS, 3 * SS, 30 * SS), border_top_left_radius=13 * SS)
        for y, half in ((22, 5), (26, 7), (30, 6), (34, 4)):                 # who it was, worn away
            pygame.draw.line(s, dark, ((17 - half) * SS, y * SS), ((17 + half) * SS, y * SS), SS)
    elif name == "barrow":
        iron, wood = (50, 52, 66), mulc(th["plat"], 0.9)
        pygame.draw.polygon(s, mulc(th["plat"], 0.45), _p([(12, 26), (22, 17), (36, 16), (46, 26)]))        # a load of earth
        pygame.draw.line(s, wood, (22 * SS, 22 * SS), (12 * SS, 4 * SS), 2 * SS)                             # and the spade in it
        pygame.draw.line(s, wood, (8 * SS, 6 * SS), (16 * SS, 2 * SS), 2 * SS)
        pygame.draw.polygon(s, wood, _p([(8, 25), (50, 25), (42, 39), (14, 39)]))
        pygame.draw.line(s, lit, (8 * SS, 25 * SS), (50 * SS, 25 * SS), SS)
        pygame.draw.line(s, mulc(wood, 0.7), (1 * SS, 31 * SS), (52 * SS, 42 * SS), 2 * SS)
        pygame.draw.line(s, mulc(wood, 0.7), (16 * SS, 38 * SS), (12 * SS, 52 * SS), 2 * SS)
        pygame.draw.circle(s, iron, (52 * SS, 43 * SS), 9 * SS, 2 * SS)
        pygame.draw.circle(s, iron, (52 * SS, 43 * SS), 2 * SS)
    elif name == "tree":
        trunk = mulc(th["far"], 0.6)
        pygame.draw.polygon(s, trunk, _p([(40, 150), (50, 150), (48, 90), (52, 60), (44, 60), (42, 90)]))
        for pts in (((46, 90), (20, 62), (12, 30)), ((48, 78), (74, 56), (86, 24)), ((47, 60), (40, 32), (50, 6)),
                    ((20, 62), (30, 44)), ((74, 56), (68, 40)), ((12, 30), (4, 20)), ((86, 24), (92, 14))):
            pygame.draw.lines(s, trunk, False, _p(pts), 3 * SS)
    elif name == "crate":
        pygame.draw.rect(s, mulc(th["plat"], 0.9), (2 * SS, 2 * SS, 32 * SS, 32 * SS))
        pygame.draw.rect(s, mulc(th["plat"], 0.55), (2 * SS, 2 * SS, 32 * SS, 32 * SS), 2 * SS)
        pygame.draw.line(s, mulc(th["plat"], 0.55), (2 * SS, 2 * SS), (34 * SS, 34 * SS), 2 * SS)
        pygame.draw.line(s, lit, (2 * SS, 2 * SS), (34 * SS, 2 * SS), SS)
    elif name == "barrel":
        pygame.draw.ellipse(s, mulc(th["plat"], 0.85), (2 * SS, 2 * SS, 26 * SS, 32 * SS))
        for y in (10, 24):
            pygame.draw.line(s, (50, 50, 64), (3 * SS, y * SS), (27 * SS, y * SS), 2 * SS)
        pygame.draw.line(s, lit, (8 * SS, 6 * SS), (8 * SS, 30 * SS), SS)
    elif name == "column":
        pygame.draw.rect(s, body, (5 * SS, 8 * SS, 20 * SS, 88 * SS))
        pygame.draw.rect(s, lit, (5 * SS, 8 * SS, 3 * SS, 88 * SS))
        pygame.draw.rect(s, dark, (2 * SS, 0, 26 * SS, 8 * SS))
        pygame.draw.rect(s, dark, (2 * SS, 88 * SS, 26 * SS, 8 * SS))
        for x in (11, 17, 22):
            pygame.draw.line(s, dark, (x * SS, 10 * SS), (x * SS, 88 * SS), SS)
    elif name == "bones":
        bone = (190, 196, 190)
        pygame.draw.circle(s, bone, (14 * SS, 14 * SS), 8 * SS)
        pygame.draw.rect(s, bone, (9 * SS, 18 * SS, 10 * SS, 4 * SS))
        for x in (11, 17):
            pygame.draw.circle(s, (20, 24, 30), (x * SS, 13 * SS), 2 * SS)
        pygame.draw.line(s, bone, (26 * SS, 20 * SS), (44 * SS, 14 * SS), 3 * SS)
        pygame.draw.line(s, bone, (24 * SS, 16 * SS), (42 * SS, 21 * SS), 3 * SS)
    elif name == "oil_lamp":
        gold = (190, 150, 70)
        pygame.draw.line(s, gold, (13 * SS, 58 * SS), (13 * SS, 26 * SS), 3 * SS)
        pygame.draw.ellipse(s, gold, (6 * SS, 21 * SS, 14 * SS, 8 * SS))                                    # the tank, and its wheel
        pygame.draw.circle(s, gold, (22 * SS, 24 * SS), 2 * SS)
        pygame.draw.polygon(s, (255, 206, 128), _p([(8, 4), (18, 4), (25, 20), (1, 20)]))                   # the shade
        pygame.draw.polygon(s, (255, 236, 190), _p([(10, 6), (16, 6), (19, 18), (7, 18)]))
        pygame.draw.line(s, gold, (1 * SS, 20 * SS), (25 * SS, 20 * SS), 2 * SS)
        pygame.draw.line(s, gold, (8 * SS, 4 * SS), (18 * SS, 4 * SS), 2 * SS)
        pygame.draw.rect(s, gold, (4 * SS, 56 * SS, 18 * SS, 4 * SS), border_radius=2 * SS)
    elif name in ("statue", "armour"):
        steel = name == "armour"
        shine = (196, 206, 226) if steel else lit
        metal, shadow = ((122, 130, 152), (70, 76, 96)) if steel else (body, dark)
        if not steel:
            pygame.draw.rect(s, body, (4 * SS, 82 * SS, 36 * SS, 18 * SS))
            pygame.draw.rect(s, lit, (2 * SS, 79 * SS, 40 * SS, 4 * SS))
        for x in (16, 23):                                                                                    # legs, coat, shoulders
            pygame.draw.rect(s, metal, (x * SS, 48 * SS, 6 * SS, 31 * SS), border_radius=2 * SS)
            pygame.draw.rect(s, shadow, (x * SS, 62 * SS, 6 * SS, 2 * SS))
            pygame.draw.rect(s, metal, ((x - 1) * SS, 76 * SS, 9 * SS, 4 * SS), border_radius=2 * SS)
        pygame.draw.polygon(s, metal, _p([(14, 24), (31, 24), (28, 40), (33, 54), (12, 54), (17, 40)]))
        pygame.draw.polygon(s, shine, _p([(14, 24), (17, 24), (19, 40), (15, 54), (12, 54), (17, 40)]))
        for x in (12, 33):
            pygame.draw.circle(s, metal, (x * SS, 26 * SS), 5 * SS)
            pygame.draw.line(s, metal, (x * SS, 28 * SS), ((x + (-5 if x < 20 else 2)) * SS, 42 * SS), 4 * SS)
        pygame.draw.rect(s, metal, (17 * SS, 8 * SS, 11 * SS, 15 * SS), border_top_left_radius=5 * SS, border_top_right_radius=5 * SS)
        pygame.draw.line(s, shadow, (18 * SS, 14 * SS), (27 * SS, 14 * SS), SS)
        pygame.draw.polygon(s, (150, 40, 54) if steel else metal, _p([(21, 8), (24, 8), (32, 3), (25, 1)]))
        pygame.draw.polygon(s, shadow, _p([(28, 44), (42, 44), (42, 58), (35, 70), (28, 58)]))                  # shield and halberd
        pygame.draw.polygon(s, metal, _p([(30, 46), (40, 46), (40, 57), (35, 66), (30, 57)]))
        pygame.draw.line(s, (120, 84, 54) if steel else shadow, (6 * SS, 6 * SS), (6 * SS, 80 * SS), 2 * SS)
        pygame.draw.polygon(s, shine, _p([(6, 0), (8, 6), (4, 6)]))
        pygame.draw.polygon(s, shine, _p([(6, 9), (1, 6), (0, 13), (1, 19), (6, 15)]))
    elif name == "chimney":
        pygame.draw.rect(s, mulc(th["stone"], 1.1), (4 * SS, 12 * SS, 22 * SS, 48 * SS))
        pygame.draw.rect(s, dark, (1 * SS, 6 * SS, 28 * SS, 8 * SS))
        for y in (24, 36, 48):
            pygame.draw.line(s, dark, (4 * SS, y * SS), (26 * SS, y * SS), SS)
    elif name == "bush":
        col = mulc(th["cap"], 0.6)
        for cx, cy, r in ((14, 18, 11), (28, 14, 13), (42, 19, 9), (22, 10, 8)):
            pygame.draw.circle(s, col, (cx * SS, cy * SS), r * SS)
    elif name == "urn":
        pygame.draw.ellipse(s, mulc(th["plat"], 0.85), (3 * SS, 10 * SS, 18 * SS, 26 * SS))
        pygame.draw.rect(s, mulc(th["plat"], 0.7), (7 * SS, 4 * SS, 10 * SS, 8 * SS))
    elif name == "fence":
        iron = (24, 26, 38)
        pygame.draw.line(s, iron, (0, 14 * SS), (40 * SS, 14 * SS), 2 * SS)
        for x in range(3, 40, 9):
            pygame.draw.line(s, iron, (x * SS, 6 * SS), (x * SS, 40 * SS), 2 * SS)
            pygame.draw.polygon(s, iron, _p([(x - 2, 8), (x + 2, 8), (x, 2)]))
    elif name == "clockpost":
        pygame.draw.rect(s, mulc(th["stone"], 0.9), (8 * SS, 10 * SS, 6 * SS, 60 * SS))
        pygame.draw.polygon(s, mulc(th["stone"], 1.1), _p([(11, 0), (20, 14), (2, 14)]))
    spr = _fin(s, w, h)
    _DECOR[key] = spr
    return spr


DECOR_BY_THEME = {
    "town": [("crate", 3), ("barrel", 3), ("fence", 2), ("urn", 1), ("chimney", 0)],
    "graveyard": [("tomb", 7), ("barrow", 1), ("tree", 2), ("fence", 2), ("bush", 2)],
    "manor": [("oil_lamp", 3), ("armour", 2), ("urn", 2), ("crate", 1)],
    "roofs": [("chimney", 4), ("clockpost", 2), ("crate", 1), ("barrel", 1)],
    "vaults": [("bones", 5), ("urn", 2), ("column", 2), ("oil_lamp", 1)],
    "finale": [("column", 4), ("statue", 3), ("bush", 2), ("urn", 1)],
}
DECOR_LIGHT = {"oil_lamp": 120}


def make_decor(m, theme_name, seed=7, c0=1, c1=None):
    """Scatter set dressing along the floor; returns [(sprite, x, y_bottom, name)]."""
    rnd = random.Random(seed)
    table = DECOR_BY_THEME[theme_name]
    names = [n for n, w in table for _ in range(w)]
    out = []
    last = -9
    for c in range(max(1, c0), min(m.cols - 1, c1 if c1 is not None else m.cols - 1)):
        if c - last < 4:
            continue
        for r in range(m.rows - 1):
            if m.get(c, r + 1) == T_STONE and m.get(c, r) == 0 and m.get(c - 1, r) == 0 and m.get(c + 1, r) == 0:
                if rnd.random() < 0.18 and names:
                    n = rnd.choice(names)
                    out.append((decor_sprite(n, theme_name), c * T + T // 2 + rnd.randint(-8, 8), (r + 1) * T, n))
                    last = c
                break
    return out


# --------------------------------------------------------------------------------------- scenery
_SCENERY: dict = {}


def _stars(s, rnd, n, h):
    for _ in range(n):
        x, y = rnd.randrange(WIDTH), rnd.randrange(int(h))
        b = rnd.randint(110, 230)
        s.set_at((x, y), (b, b, min(255, b + 20)))
        if rnd.random() < 0.12:
            s.set_at((x + 1, y), (b // 2, b // 2, b // 2 + 20))


def _sky(theme_name):
    th = THEMES[theme_name]
    s = draw.vgradient((WIDTH, HEIGHT), *th["sky"]).copy()
    rnd = random.Random(3)
    if not th["interior"]:
        _stars(s, rnd, 140, HEIGHT * 0.6)
    return s


def _strip(theme_name, kind, w=WIDTH, h=330):
    """Tileable silhouette strip (SRCALPHA) for the far / mid layers."""
    th = THEMES[theme_name]
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    rnd = random.Random(hash((theme_name, kind)) & 0xFFFF)
    col = th["far"] if kind == "far" else th["mid"]
    col = (*col, 255)
    glass = th["glass"]
    style = {"town": "houses", "graveyard": "trees", "manor": "arches", "roofs": "towers", "vaults": "arches",
             "finale": "castle"}[theme_name]
    x = 0
    while x < w:
        if style == "houses":
            bw = rnd.randint(70, 150) if kind == "far" else rnd.randint(90, 170)
            bh = rnd.randint(90, 200) if kind == "far" else rnd.randint(70, 150)
            bw = min(bw, w - x)
            pygame.draw.rect(s, col, (x, h - bh, bw, bh))
            if rnd.random() < 0.8 and bw > 50:
                pygame.draw.polygon(s, col, [(x - 6, h - bh), (x + bw + 6, h - bh), (x + bw // 2, h - bh - rnd.randint(30, 60))])
            if rnd.random() < 0.5:
                pygame.draw.rect(s, col, (x + rnd.randint(8, max(9, bw - 24)), h - bh - 44, 14, 44))
            if kind == "mid":
                for wy in range(h - bh + 16, h - 20, 34):
                    for wx in range(x + 14, x + bw - 18, 28):
                        if rnd.random() < 0.38:
                            s.fill(mulc(glass, 0.8 + 0.2 * rnd.random()), (wx, wy, 9, 13))
            x += bw + rnd.randint(-10, 14)
        elif style == "trees":
            if kind == "far":
                bw = rnd.randint(60, 120)
                pygame.draw.polygon(s, col, [(x, h), (x + bw // 2, h - rnd.randint(80, 190)), (x + bw, h)])
                x += bw - 20
            else:
                tx, th_ = x + 20, rnd.randint(110, 220)
                pygame.draw.line(s, col, (tx, h), (tx, h - th_), 6)
                for _ in range(5):
                    y0 = h - rnd.randint(40, th_)
                    d = rnd.choice((-1, 1))
                    pygame.draw.line(s, col, (tx, y0), (tx + d * rnd.randint(25, 60), y0 - rnd.randint(18, 50)), 3)
                if rnd.random() < 0.5:                             # a headstone, leaning on nobody
                    cx = x + rnd.randint(60, 110)
                    pygame.draw.rect(s, col, (cx - 11, h - 44, 24, 44), border_top_left_radius=11, border_top_right_radius=11)
                x += rnd.randint(130, 220)
        elif style == "arches":
            aw = 200 if kind == "far" else 150
            ah = 260 if kind == "far" else 200
            pygame.draw.rect(s, col, (x, h - ah, 26, ah))
            pygame.draw.rect(s, col, (x + aw - 26, h - ah, 26, ah))
            pygame.draw.arc(s, col, (x + 13, h - ah - aw // 2 + 14, aw - 26, aw - 26), 0, math.pi, 26)
            if kind == "far":
                inner = pygame.Rect(x + 40, h - ah + 40, aw - 80, ah - 60)
                pygame.draw.rect(s, (0, 0, 0, 0), inner)
                pygame.draw.ellipse(s, (0, 0, 0, 0), (inner.x, inner.y - 40, inner.w, 90))
            x += aw
        elif style == "towers":
            bw = rnd.randint(50, 110)
            bh = rnd.randint(110, 280)
            pygame.draw.rect(s, col, (x, h - bh, bw, bh))
            if rnd.random() < 0.6:
                pygame.draw.polygon(s, col, [(x, h - bh), (x + bw, h - bh), (x + bw // 2, h - bh - rnd.randint(50, 100))])
            else:
                for k in range(0, bw, 14):
                    pygame.draw.rect(s, col, (x + k, h - bh - 10, 9, 10))
            if kind == "mid" and rnd.random() < 0.6:
                s.fill(mulc(glass, 0.9), (x + bw // 2 - 4, h - bh + 24, 9, 14))
            x += bw + rnd.randint(0, 30)
        else:  # a castle: round towers under witch's hats, others flat with teeth, and the wall between them
            bw = rnd.randint(40, 80)
            bh = rnd.randint(110, 250) if kind == "far" else rnd.randint(70, 160)
            pygame.draw.rect(s, col, (x, h - bh, bw, bh))
            pygame.draw.rect(s, col, (x - 5, h - bh, bw + 10, 12))
            if rnd.random() < 0.55:
                mid, top = x + bw / 2, h - bh
                pygame.draw.polygon(s, col, [(x - 9, top), (x + bw * 0.24, top - bw * 0.5), (mid - 3, top - bw * 1.15),
                                             (mid, top - bw * 1.3), (mid + 3, top - bw * 1.15), (x + bw * 0.76, top - bw * 0.5),
                                             (x + bw + 9, top)])
            else:
                for k in range(-5, bw + 1, 16):
                    pygame.draw.rect(s, col, (x + k, h - bh - 10, 9, 10))
            if kind == "mid" and rnd.random() < 0.5:
                s.fill(mulc(glass, 0.9), (x + bw // 2 - 4, h - bh + 26, 8, 14))
            gap, wall = rnd.randint(10, 60), rnd.randint(40, 70)
            pygame.draw.rect(s, col, (x + bw - 2, h - wall, gap + 4, wall))
            for k in range(4, gap - 6, 14):
                pygame.draw.rect(s, col, (x + bw + k, h - wall - 7, 8, 7))
            x += bw + gap
    return s


def _moon(theme_name):
    """Moon disc and soft halo baked into one alpha sprite (an additive halo every frame was costly)."""
    th = THEMES[theme_name]
    r = 70 if theme_name != "finale" else 120
    half = int(r * 2.6)
    k = SS
    big = pygame.Surface((half * 2 * k, half * 2 * k), pygame.SRCALPHA)
    c = (half * k, half * k)
    base = mulc(th["moon"], 0.8)
    for i in range(16, 0, -1):
        f = i / 16
        a = int(70 * (1 - f) ** 2.2) + 2
        pygame.draw.circle(big, (*base, a), c, int(half * k * f))
    pygame.draw.circle(big, (*th["moon"], 255), c, r * k)
    pygame.draw.circle(big, (*mulc(th["moon"], 0.86), 255), (c[0] - r * k * 0.3, c[1] - r * k * 0.1), r * k * 0.22)
    pygame.draw.circle(big, (*mulc(th["moon"], 0.9), 255), (c[0] + r * k * 0.35, c[1] + r * k * 0.3), r * k * 0.16)
    return pygame.transform.smoothscale(big, (half * 2, half * 2))


def _fog(theme_name, h=150):
    th = THEMES[theme_name]
    s = pygame.Surface((WIDTH, h), pygame.SRCALPHA)
    rnd = random.Random(11)
    col = th["fog"]
    for _ in range(14):
        cx, cy = rnd.randint(0, WIDTH), rnd.randint(int(h * 0.35), int(h * 0.75))
        rw, rh = rnd.randint(140, 320), rnd.randint(24, 50)
        blob = pygame.Surface((rw * 2, rh * 2), pygame.SRCALPHA)
        for i in range(6, 0, -1):
            a = 12 + (6 - i) * 3
            pygame.draw.ellipse(blob, (*col, a), (rw - rw * i // 6, rh - rh * i // 6, rw * 2 * i // 6, rh * 2 * i // 6))
        for dx in (-WIDTH, 0, WIDTH):
            s.blit(blob, (cx - rw + dx, cy - rh))
    return s


def _foreground(theme_name):
    th = THEMES[theme_name]
    w = WIDTH * 2
    s = pygame.Surface((w, 260), pygame.SRCALPHA)
    col = (*th["fgc"], 255)
    rnd = random.Random(5)
    for _ in range(26):
        x = rnd.randrange(w)
        if th["interior"]:
            hgt = rnd.randint(90, 250)
            pygame.draw.rect(s, col, (x, 260 - hgt, rnd.randint(14, 30), hgt))
        else:
            y = 260
            for _k in range(rnd.randint(3, 6)):
                bx = x + rnd.randint(-8, 8)
                pygame.draw.polygon(s, col, [(bx, y), (bx + 6, y), (bx + rnd.randint(-6, 8), y - rnd.randint(40, 120))])
    return s


class Scenery:
    """Parallax stack for one theme. Everything is baked once and reused between runs."""

    def __init__(self, theme_name):
        self.name = theme_name
        self.th = THEMES[theme_name]
        cached = _SCENERY.get(theme_name)
        if cached is None:
            cached = dict(sky=_sky(theme_name), far=_strip(theme_name, "far"), mid=_strip(theme_name, "mid"),
                          fog=_fog(theme_name), fg=_foreground(theme_name))
            if theme_name == "manor":
                # the beams never move, so bake them into the sky instead of adding them every frame
                cached["sky"].blit(_beams(), (0, 0), special_flags=pygame.BLEND_ADD)
            cached["moon"] = _moon(theme_name)
            _SCENERY[theme_name] = cached
        self.l = cached
        # crop each strip to its used rows: the empty top of a skyline strip costs as much to blit as the rest
        self.crop = {}
        for k in ("far", "mid", "fog", "fg"):
            strip = cached[k]
            r = strip.get_bounding_rect()
            if r.h:
                self.crop[k] = (strip.subsurface((0, r.y, strip.get_width(), r.h)).copy(), r.y)
            else:
                self.crop[k] = (strip, 0)

    def draw(self, surf, cam_x, cam_y, t, view_h=HEIGHT, world_h=HEIGHT):
        th, L = self.th, self.l
        surf.blit(L["sky"], (0, 0))
        # vertical parallax so tall stages still reveal the sky as the camera climbs
        span = max(0, world_h - view_h)
        vy = cam_y / span if span else 0.0
        if not th["interior"]:
            mx = int(WIDTH * 0.74 - cam_x * 0.02)
            my = int(120 + vy * 90)
            spr = self.l["moon"]
            surf.blit(spr, (mx - spr.get_width() // 2, my - spr.get_height() // 2))
        if self.name == "roofs":
            self._clock(surf, cam_x, vy, t)
        self._tile(surf, "far", cam_x * 0.12, 640 - 330 - vy * 70)
        self._tile(surf, "mid", cam_x * 0.3, 620 - 330 - vy * 40)
        self._tile(surf, "fog", cam_x * 0.45 + t * 14, HEIGHT - 330 - vy * 20)

    def draw_front(self, surf, cam_x, cam_y, t, view_h=HEIGHT, world_h=HEIGHT):
        span = max(0, world_h - view_h)
        vy = cam_y / span if span else 0.0
        self._tile(surf, "fog", cam_x * 1.2 + t * 30 + 400, HEIGHT - 170 + vy * 20)
        self._tile(surf, "fg", cam_x * 1.55, HEIGHT - 150 + vy * 80, wrap=WIDTH * 2)

    def _tile(self, surf, name, offset, y, wrap=WIDTH):
        strip, dy = self.crop[name]
        if y + dy >= HEIGHT or y + dy + strip.get_height() <= 0:
            return
        x = -(offset % wrap)
        w = strip.get_width()
        y += dy
        while x < WIDTH:
            surf.blit(strip, (x, y))
            x += w

    def _clock(self, surf, cam_x, vy, t):
        cx, cy, r = int(WIDTH * 0.32 - cam_x * 0.05), int(250 - vy * 100), 190
        col = mulc(self.th["far"], 1.2)
        pygame.draw.circle(surf, col, (cx, cy), r)
        pygame.draw.circle(surf, mulc(self.th["far"], 0.8), (cx, cy), r - 14)
        for i in range(12):
            a = i * math.tau / 12
            pygame.draw.line(surf, col, (cx + math.cos(a) * (r - 30), cy + math.sin(a) * (r - 30)),
                             (cx + math.cos(a) * (r - 50), cy + math.sin(a) * (r - 50)), 6)
        for ln, sp, wd in ((r * 0.55, 0.01, 8), (r * 0.8, 0.12, 5)):
            a = t * sp - math.pi / 2
            pygame.draw.line(surf, col, (cx, cy), (cx + math.cos(a) * ln, cy + math.sin(a) * ln), wd)


def _beams():
    s = pygame.Surface((WIDTH, HEIGHT))
    s.fill((0, 0, 0))
    for x in (180, 520, 860, 1180):
        pts = [(x, 0), (x + 90, 0), (x + 90 + 150, HEIGHT), (x - 60, HEIGHT)]
        tmp = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        pygame.draw.polygon(tmp, (60, 70, 110, 40), pts)
        s.blit(tmp, (0, 0), special_flags=pygame.BLEND_ADD)
    return s


# ---------------------------------------------------------------------------------------- sprites
_SPR: dict = {}


def _flash_copy(spr):
    f = spr.copy()
    f.fill((190, 190, 190, 0), special_flags=pygame.BLEND_RGB_ADD)
    return f


def _eye(s, x, y, r, col):
    pygame.draw.circle(s, col, (x * SS, y * SS), r * SS)
    pygame.draw.circle(s, (255, 255, 255), (x * SS, y * SS), max(1, r * SS // 2))


def wisp_frames():
    out = _SPR.get("wisp")
    if out:
        return out
    frames = []
    for i in range(4):
        s = _canvas(52, 60)
        ph = i * math.tau / 4
        cx, cy = 22, 38
        # tail streams up and back like a flame
        for k in range(7, 0, -1):
            tx = cx + 5 * k + math.sin(ph + k * 0.9) * 2.5
            ty = cy - 4 - k * 3.6 + abs(math.sin(ph + k)) * 1.5
            rr = 9 - k * 0.95
            c = (60 + 20 * k, 210 - 4 * k, 255)
            pygame.draw.circle(s, (*c, 170 - k * 14), (tx * SS, ty * SS), rr * SS)
        pygame.draw.circle(s, (70, 190, 255), (cx * SS, cy * SS), 14 * SS)
        pygame.draw.circle(s, (170, 240, 255), (cx * SS, (cy - 1) * SS), 11 * SS)
        pygame.draw.circle(s, (240, 255, 255), (cx * SS, (cy - 3) * SS), 6 * SS)
        for ex in (-4.5, 4.5):
            pygame.draw.ellipse(s, (12, 40, 80), ((cx + ex - 2) * SS, (cy - 4) * SS, 4 * SS, 6 * SS))
        pygame.draw.ellipse(s, (12, 40, 80), ((cx - 3) * SS, (cy + 4) * SS, 6 * SS, 4 * SS))
        frames.append(_fin(s, 52, 60))
    out = {"r": frames, "l": [pygame.transform.flip(f, True, False) for f in frames]}
    out["flash"] = {k: [_flash_copy(f) for f in v] for k, v in out.items()}
    _SPR["wisp"] = out
    return out


def shade_frames():
    out = _SPR.get("shade")
    if out:
        return out
    W, H = 56, 68
    poses = {}

    def body(pose, i):
        s = _canvas(W, H)
        ph = i * math.tau / 4
        lean = {"walk": 1 + math.sin(ph) * 1.5, "wind": -3, "charge": 7, "stun": -2}[pose]
        sink = 4 if pose == "wind" else 0
        hem = H - 2
        top = 8 + sink
        cx = 28 + lean * 0.4
        pts = [(cx - 6, top + 6), (cx + 6, top + 6), (cx + 14 + lean, hem - 10), (cx + 12 + lean, hem)]
        # jagged tattered hem
        for k in range(5):
            pts.append((cx + 12 + lean - k * 6, hem - (4 if k % 2 else 0) + math.sin(ph + k) * 1.5))
        pts += [(cx - 14 + lean * 0.2, hem - 8), (cx - 14, top + 16)]
        pygame.draw.polygon(s, (22, 18, 36), _p(pts))
        pygame.draw.polygon(s, (60, 46, 96), _p(pts), SS)
        pygame.draw.circle(s, (22, 18, 36), (cx * SS, (top + 4) * SS), 12 * SS)
        pygame.draw.circle(s, (60, 46, 96), (cx * SS, (top + 4) * SS), 12 * SS, SS)
        pygame.draw.circle(s, (6, 4, 14), ((cx + 3) * SS, (top + 5) * SS), 8 * SS)
        glow = {"walk": (255, 120, 80), "wind": (255, 240, 120), "charge": (255, 60, 60), "stun": (120, 120, 160)}[pose]
        for ex in (-1, 7):
            pygame.draw.ellipse(s, glow, ((cx + ex) * SS, (top + 2) * SS, 4 * SS, 5 * SS))
        # clawed arm
        ax = cx + 8 + lean * 0.6
        pygame.draw.line(s, (34, 28, 56), (cx * SS, (top + 20) * SS), (ax * SS, (top + 32 + math.sin(ph) * 3) * SS), 4 * SS)
        for d in (-3, 0, 3):
            pygame.draw.line(s, (200, 190, 230), (ax * SS, (top + 33) * SS), ((ax + 5) * SS, (top + 37 + d) * SS), SS)
        return _fin(s, W, H)

    for pose, n in (("walk", 4), ("wind", 2), ("charge", 2), ("stun", 1)):
        poses[pose] = [body(pose, i) for i in range(n)]
    out = {"r": poses, "l": {k: [pygame.transform.flip(f, True, False) for f in v] for k, v in poses.items()}}
    out["flash"] = {d: {k: [_flash_copy(f) for f in v] for k, v in out[d].items()} for d in ("r", "l")}
    _SPR["shade"] = out
    return out


def polter_frames():
    out = _SPR.get("polter")
    if out:
        return out
    W, H = 64, 72
    poses = {}

    def body(pose, i):
        s = _canvas(W, H)
        ph = i * math.tau / 4
        cx, cy = 30, 30 + math.sin(ph) * 1.5
        # long wavy sheet-like body
        pts = [(cx - 14, cy - 4), (cx + 14, cy - 4)]
        for k in range(6):
            pts.append((cx + 16 - k * 6.4 + math.sin(ph + k) * 3, cy + 24 + (6 if k % 2 else 0)))
        pygame.draw.polygon(s, (190, 160, 255, 220), _p(pts))
        pygame.draw.circle(s, (205, 180, 255, 235), (cx * SS, (cy - 6) * SS), 15 * SS)
        pygame.draw.circle(s, (235, 225, 255, 255), (cx * SS, (cy - 8) * SS), 9 * SS)
        for ex in (-6, 6):
            pygame.draw.ellipse(s, (50, 20, 90), ((cx + ex - 2.5) * SS, (cy - 12) * SS, 5 * SS, 8 * SS))
        mouth = 6 if pose == "throw" else 3
        pygame.draw.ellipse(s, (50, 20, 90), ((cx - 4) * SS, (cy - 2) * SS, 8 * SS, mouth * SS))
        up = pose in ("wind", "throw")
        for d in (-1, 1):
            ax = cx + d * 22
            ay = (cy - 24 - math.sin(ph) * 2) if up else (cy + 8 + math.sin(ph + d) * 5)
            pygame.draw.line(s, (200, 170, 255, 230), ((cx + d * 10) * SS, (cy + 2) * SS), (ax * SS, ay * SS), 5 * SS)
            pygame.draw.circle(s, (225, 210, 255), (ax * SS, ay * SS), 4 * SS)
        return _fin(s, W, H)

    for pose, n in (("float", 4), ("wind", 2), ("throw", 1)):
        poses[pose] = [body(pose, i) for i in range(n)]
    out = {"r": poses, "l": {k: [pygame.transform.flip(f, True, False) for f in v] for k, v in poses.items()}}
    out["flash"] = {d: {k: [_flash_copy(f) for f in v] for k, v in out[d].items()} for d in ("r", "l")}
    _SPR["polter"] = out
    return out


def bat_frames():
    out = _SPR.get("bat")
    if out:
        return out
    W, H = 60, 40
    frames = []
    for i in range(5):
        s = _canvas(W, H)
        flap = math.sin(i * math.tau / 4)
        cx, cy = 30, 22
        for d in (-1, 1):
            tip = (cx + d * 26, cy - 6 - flap * 14)
            mid = (cx + d * 14, cy - 8 - flap * 6)
            pygame.draw.polygon(s, (34, 20, 54), _p([(cx, cy - 2), mid, tip, (cx + d * 20, cy + 6),
                                                      (cx + d * 12, cy + 2), (cx + d * 7, cy + 8)]))
        pygame.draw.ellipse(s, (54, 34, 80), ((cx - 7) * SS, (cy - 6) * SS, 14 * SS, 16 * SS))
        for d in (-1, 1):
            pygame.draw.polygon(s, (54, 34, 80), _p([(cx + d * 3, cy - 5), (cx + d * 6, cy - 12), (cx + d * 8, cy - 4)]))
            pygame.draw.circle(s, (255, 90, 120), ((cx + d * 3) * SS, (cy - 1) * SS), 2 * SS)
        frames.append(_fin(s, W, H))
    out = {"frames": frames}
    out["flash"] = [_flash_copy(f) for f in frames]
    _SPR["bat"] = out
    return out


def boss_frames(kind):
    key = "boss_" + kind
    out = _SPR.get(key)
    if out:
        return out
    W, H = 200, 230
    frames = []
    duchess = kind == "duchess"
    cloth = (60, 24, 76) if duchess else (28, 36, 84)
    trim = (230, 120, 200) if duchess else (150, 200, 255)
    for i in range(6):
        s = _canvas(W, H)
        ph = i * math.tau / 6
        cx = 100
        # flowing gown / cloak
        pts = [(cx - 26, 70), (cx + 26, 70), (cx + 56, 150)]
        for k in range(8):
            pts.append((cx + 62 - k * 17.5, 214 - (12 if k % 2 else 0) + math.sin(ph + k * 0.8) * 6))
        pts += [(cx - 56, 150)]
        pygame.draw.polygon(s, cloth, _p(pts))
        pygame.draw.polygon(s, trim, _p(pts), 2 * SS)
        for k in range(3):
            pygame.draw.line(s, mulc(trim, 0.6), ((cx - 14 + k * 14) * SS, 110 * SS),
                             ((cx - 30 + k * 30) * SS, 200 * SS), SS)
        # torso + head
        pygame.draw.ellipse(s, mulc(cloth, 1.3), ((cx - 26) * SS, 62 * SS, 52 * SS, 60 * SS))
        pygame.draw.circle(s, (226, 214, 236), (cx * SS, 46 * SS), 24 * SS)
        pygame.draw.circle(s, (246, 240, 250), (cx * SS, 42 * SS), 17 * SS)
        for ex in (-9, 9):
            pygame.draw.ellipse(s, (30, 10, 50), ((cx + ex - 4) * SS, 38 * SS, 8 * SS, 13 * SS))
            pygame.draw.circle(s, trim, ((cx + ex) * SS, 44 * SS), 2 * SS)
        pygame.draw.ellipse(s, (30, 10, 50), ((cx - 5) * SS, 58 * SS, 10 * SS, 9 * SS))
        # her hat with its plumes and glowing pins, or his crown
        if duchess:
            felt = (30, 14, 44)
            for k, (px, py) in enumerate(((40, 13), (34, 7), (24, 4))):                              # plumes, nodding a little
                sway = math.sin(ph + k) * 1.5
                plume = [(cx + 4, 25), (cx + px * 0.5, py + 2 + sway), (cx + px + 4, py + 6 + sway), (cx + px + 10, py + 16 + sway),
                         (cx + px, py + 13 + sway), (cx + 16, 28)]
                pygame.draw.polygon(s, mulc(cloth, 1.5 - 0.2 * k), _p(plume))
                pygame.draw.lines(s, trim, False, _p(plume[:4]), SS)
            pygame.draw.polygon(s, felt, _p([(cx - 20, 32), (cx - 17, 11), (cx + 15, 9), (cx + 20, 32)]))
            pygame.draw.ellipse(s, felt, ((cx - 46) * SS, 25 * SS, 92 * SS, 13 * SS))
            pygame.draw.ellipse(s, trim, ((cx - 46) * SS, 25 * SS, 92 * SS, 13 * SS), SS)
            pygame.draw.line(s, (214, 170, 90), ((cx - 19) * SS, 27 * SS), ((cx + 19) * SS, 27 * SS), 3 * SS)
            for px, py in ((-28, 11), (-15, 4), (-1, 5)):
                pygame.draw.line(s, (214, 170, 90), ((cx - 8) * SS, 24 * SS), ((cx + px) * SS, py * SS), SS)
                pygame.draw.circle(s, (255, 190, 235), ((cx + px) * SS, (py + 1) * SS), 3 * SS)
        else:
            for k in range(-2, 3):
                pygame.draw.polygon(s, trim, _p([(cx + k * 10 - 4, 26), (cx + k * 10 + 4, 26), (cx + k * 10, 4 + abs(k) * 5)]))
        # reaching arms
        for d in (-1, 1):
            ax, ay = cx + d * (60 + math.sin(ph) * 6), 86 + math.cos(ph + d) * 10
            pygame.draw.line(s, (200, 188, 220), ((cx + d * 24) * SS, 78 * SS), (ax * SS, ay * SS), 7 * SS)
            for f in (-1, 0, 1):
                pygame.draw.line(s, (232, 224, 244), (ax * SS, ay * SS), ((ax + d * 10) * SS, (ay + f * 8) * SS), 2 * SS)
        frames.append(_fin(s, W, H))
    out = {"r": frames, "l": [pygame.transform.flip(f, True, False) for f in frames]}
    out["flash"] = {"r": [_flash_copy(f) for f in out["r"]], "l": [_flash_copy(f) for f in out["l"]]}
    _SPR[key] = out
    return out


# ---------------------------------------------------------------------------------------- hero
HSC = 1.2               # on-screen scale of the hero relative to its 76 px drawing grid
HERO_GRID = 76
HERO_W = HERO_H = round(HERO_GRID * HSC)
HERO_FEET = round(68 * HSC)          # y of the soles inside a frame
HERO_CX = round(38 * HSC)
COAT = (46, 82, 128)
COAT_DARK = (28, 52, 88)
COAT_HI = (110, 170, 220)
SCARF = (255, 168, 72)
SKIN = (244, 216, 190)
BOOT = (50, 36, 40)
TROUSER = (36, 40, 66)
_HERO: dict = {}


def _limb(s, a, b, w, col):
    pygame.draw.line(s, col, (a[0] * SS, a[1] * SS), (b[0] * SS, b[1] * SS), int(w * SS))
    pygame.draw.circle(s, col, (a[0] * SS, a[1] * SS), w * SS / 2)
    pygame.draw.circle(s, col, (b[0] * SS, b[1] * SS), w * SS / 2)


def _leg(s, hip, a1, a2, shade_=1.0):
    knee = (hip[0] + math.sin(a1) * 11, hip[1] + math.cos(a1) * 11)
    foot = (knee[0] + math.sin(a2) * 11, knee[1] + math.cos(a2) * 11)
    _limb(s, hip, knee, 6, mulc(TROUSER, shade_))
    _limb(s, knee, foot, 5.5, mulc(TROUSER, shade_ * 0.9))
    pygame.draw.polygon(s, mulc(BOOT, shade_), _p([(foot[0] - 3, foot[1] - 3), (foot[0] + 8, foot[1] - 1),
                                                    (foot[0] + 8, foot[1] + 3), (foot[0] - 3, foot[1] + 3)]))
    return foot


def _hero_frame(pose, i):
    s = pygame.Surface((HERO_GRID * SS, HERO_GRID * SS), pygame.SRCALPHA)
    cx = 38
    ph = i / 8 * math.tau
    bob = 0.0
    lean = 0.0
    if pose == "run":
        bob = -abs(math.sin(ph)) * 2.2
        lean = 2.2
        l1, l2 = math.sin(ph) * 0.95, math.sin(ph) * 0.95 - 0.55 - max(0, -math.sin(ph)) * 0.6
        r1, r2 = math.sin(ph + math.pi) * 0.95, math.sin(ph + math.pi) * 0.95 - 0.55 - max(0, math.sin(ph)) * 0.6
    elif pose == "idle":
        bob = math.sin(ph / 2 * 2) * 0.8 if i < 4 else 0
        bob = math.sin(i / 4 * math.tau) * 0.9
        l1, l2, r1, r2 = 0.12, 0.0, -0.14, 0.0
    elif pose == "up":
        lean = 1.0
        l1, l2, r1, r2 = 0.5, -0.9, -0.35, -0.2
    elif pose == "apex":
        l1, l2, r1, r2 = 0.45, -0.7, -0.4, -0.5
    elif pose == "fall":
        lean = -1.0
        l1, l2, r1, r2 = 0.35, 0.1, -0.35, 0.3
    elif pose == "climb":
        bob = math.sin(i / 4 * math.tau) * 0.6
        l1, l2 = -0.9 * math.sin(i / 4 * math.tau), -0.2
        r1, r2 = 0.9 * math.sin(i / 4 * math.tau), -0.2
    elif pose == "hurt":
        lean = -4
        l1, l2, r1, r2 = 0.5, 0.0, -0.5, 0.2
    else:  # dead
        l1, l2, r1, r2 = 1.2, 0.5, 1.0, 0.6
    hip = (cx + lean * 0.3, 68 - 22 + bob)
    # back leg first, then front
    back_foot = _leg(s, (hip[0] - 1, hip[1]), r1, r2, 0.75)
    del back_foot
    # coat tail flares behind with speed
    tail = 6 + (3 if pose == "run" else 0) + (4 if pose in ("fall", "up") else 0)
    pygame.draw.polygon(s, COAT_DARK, _p([(hip[0] - 5, hip[1] - 14), (hip[0] + 5, hip[1] - 14), (hip[0] + 8, hip[1] + 2),
                                           (hip[0] - tail - 6, hip[1] + 2 + math.sin(ph) * 1.5)]))
    # torso
    top = (cx + lean, 68 - 42 + bob)
    pygame.draw.polygon(s, COAT, _p([(top[0] - 6, top[1]), (top[0] + 6, top[1]), (hip[0] + 8, hip[1] + 3),
                                      (hip[0] - 8, hip[1] + 3)]))
    pygame.draw.polygon(s, COAT_HI, _p([(top[0] + 6, top[1]), (top[0] + 3, top[1] + 2), (hip[0] + 6, hip[1] + 3),
                                         (hip[0] + 8, hip[1] + 3)]))
    pygame.draw.line(s, (200, 150, 70), (top[0] * SS, (top[1] + 3) * SS), (hip[0] * SS, (hip[1] + 2) * SS), SS)
    pygame.draw.rect(s, (200, 150, 70), ((hip[0] - 8) * SS, (hip[1] - 3) * SS, 16 * SS, 2 * SS))
    _leg(s, (hip[0] + 1, hip[1]), l1, l2, 1.0)
    # back arm (swings while running)
    sh = (top[0] - 1, top[1] + 3)
    swing = math.sin(ph + math.pi) * 0.9 if pose == "run" else 0.3
    elbow = (sh[0] + math.sin(swing) * 6, sh[1] + math.cos(swing) * 6)
    hand = (elbow[0] + math.sin(swing - 0.6) * 5, elbow[1] + math.cos(swing - 0.6) * 5)
    if pose in ("up", "apex", "fall", "hurt", "climb"):
        hand = (sh[0] - 5, sh[1] - 8)
        elbow = (sh[0] - 3, sh[1] - 2)
    _limb(s, sh, elbow, 4.5, COAT_DARK)
    _limb(s, elbow, hand, 4, COAT_DARK)
    pygame.draw.circle(s, (210, 160, 90), (hand[0] * SS, hand[1] * SS), 2.4 * SS)
    # head with a brimmed hat
    head = (top[0] + 2, top[1] - 6)
    pygame.draw.circle(s, SKIN, (head[0] * SS, head[1] * SS), 6.2 * SS)
    pygame.draw.ellipse(s, (30, 30, 50), ((head[0] + 1.5) * SS, (head[1] - 2) * SS, 2.2 * SS, 3.4 * SS))
    pygame.draw.polygon(s, (28, 34, 62), _p([(head[0] - 12, head[1] - 4), (head[0] + 12, head[1] - 4),
                                              (head[0] + 5, head[1] - 7), (head[0] + 3, head[1] - 14),
                                              (head[0] - 5, head[1] - 14), (head[0] - 6, head[1] - 7)]))
    pygame.draw.line(s, SCARF, ((head[0] - 5) * SS, (head[1] - 6.5) * SS), ((head[0] + 4) * SS, (head[1] - 6.5) * SS), 2 * SS)
    # scarf trailing behind
    sc0 = (top[0] - 2, top[1] + 1)
    flutter = math.sin(ph * (1 if pose == "run" else 0.5)) * 2
    stream = 9 + (6 if pose in ("run", "fall", "up") else 0)
    pygame.draw.polygon(s, SCARF, _p([(sc0[0] + 2, sc0[1] - 2), (sc0[0] + 5, sc0[1] + 2), (sc0[0] - stream, sc0[1] + 3 + flutter),
                                       (sc0[0] - stream - 4, sc0[1] - 3 + flutter)]))
    pygame.draw.line(s, mulc(SCARF, 0.7), ((sc0[0] - 2) * SS, (sc0[1] + 1) * SS), ((sc0[0] - stream) * SS, (sc0[1] + flutter) * SS), SS)
    spr = pygame.transform.smoothscale(s, (HERO_W, HERO_H))
    shoulder = (round((top[0] + 2) * HSC), round((top[1] + 3) * HSC))
    return spr, shoulder


def hero_frames():
    out = _HERO.get("frames")
    if out:
        return out
    out = {}
    for pose, n in (("run", 8), ("idle", 4), ("up", 1), ("apex", 1), ("fall", 1), ("climb", 4), ("hurt", 1), ("dead", 1)):
        fr = [_hero_frame(pose, i) for i in range(n)]
        out[pose] = {
            "r": [(f, sh) for f, sh in fr],
            "l": [(pygame.transform.flip(f, True, False), (HERO_W - sh[0], sh[1])) for f, sh in fr],
        }
    _HERO["frames"] = out
    return out


def draw_blaster(surf, shoulder, ang, kick, charge, t, facing):
    """Arm plus lantern blaster pointing along ``ang`` (radians, screen space). Returns the muzzle."""
    k = HSC
    sx, sy = shoulder
    dx, dy = math.cos(ang), math.sin(ang)
    back = kick * 5 * k
    hand = (sx + dx * (9 * k - back), sy + dy * (9 * k - back))
    pygame.draw.line(surf, COAT, (sx, sy), hand, round(5 * k))
    pygame.draw.circle(surf, (210, 160, 90), hand, 3 * k)
    nx, ny = -dy, dx
    # barrel
    b0 = (hand[0] - dx * 7 * k, hand[1] - dy * 7 * k)
    b1 = (hand[0] + dx * 15 * k, hand[1] + dy * 15 * k)
    pygame.draw.line(surf, (150, 110, 50), b0, b1, round(7 * k))
    pygame.draw.line(surf, (226, 180, 90), (b0[0] + nx * 1.5, b0[1] + ny * 1.5), (b1[0] + nx * 1.5, b1[1] + ny * 1.5), 2)
    # lantern chamber on top of the barrel: glows brighter while charging
    lc = (hand[0] + dx * 2 * k, hand[1] + dy * 2 * k - 6 * k)
    glow_col = draw_mix((255, 190, 90), (210, 250, 255), min(1.0, charge))
    pygame.draw.circle(surf, (80, 56, 30), lc, 5 * k)
    pygame.draw.circle(surf, glow_col, lc, 3.6 * k)
    pygame.draw.circle(surf, (255, 255, 255), lc, 1.6 * k)
    muzzle = (b1[0] + dx * 3 * k, b1[1] + dy * 3 * k)
    pygame.draw.circle(surf, glow_col, muzzle, 3 * k)
    return muzzle, lc


def draw_mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ------------------------------------------------------------------------------------- pickups
def heart_sprite():
    s = _SPR.get("heart")
    if s is None:
        c = _canvas(30, 30)
        pts = []
        for k in range(40):
            a = k / 40 * math.tau
            x = 16 * math.sin(a) ** 3
            y = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
            pts.append((15 + x * 0.8, 14 + y * 0.8))
        pygame.draw.polygon(c, (255, 90, 120), _p(pts))
        pygame.draw.polygon(c, (255, 200, 210), _p([(p[0] * 0.5 + 7.5, p[1] * 0.5 + 6) for p in pts]))
        pygame.draw.polygon(c, (255, 90, 120), _p(pts), SS)
        s = _SPR["heart"] = _fin(c, 30, 30)
    return s


def mote_sprite(size=8):
    key = ("mote", size)
    s = _SPR.get(key)
    if s is None:
        c = _canvas(size * 2 + 4, size * 2 + 4)
        m = (size * 2 + 4) * SS // 2
        pygame.draw.polygon(c, (255, 214, 120), [(m, m - size * SS), (m + size * SS * 0.6, m), (m, m + size * SS),
                                                 (m - size * SS * 0.6, m)])
        pygame.draw.polygon(c, (255, 250, 220), [(m, m - size * SS * 0.5), (m + size * SS * 0.3, m), (m, m + size * SS * 0.5),
                                                 (m - size * SS * 0.3, m)])
        s = _SPR[key] = _fin(c, size * 2 + 4, size * 2 + 4)
    return s


def lantern_sprite(lit: bool):
    key = ("lantern", lit)
    s = _SPR.get(key)
    if s is None:
        c = _canvas(40, 76)
        iron = (40, 42, 60)
        pygame.draw.rect(c, iron, (19 * SS, 0, 2 * SS, 30 * SS))
        pygame.draw.rect(c, iron, (18 * SS, 66 * SS, 4 * SS, 10 * SS))
        pygame.draw.rect(c, iron, (14 * SS, 74 * SS, 12 * SS, 2 * SS))
        body = (255, 196, 100) if lit else (60, 82, 110)
        pygame.draw.rect(c, iron, (8 * SS, 30 * SS, 24 * SS, 5 * SS))
        pygame.draw.polygon(c, iron, _p([(8, 30), (32, 30), (20, 22)]))
        pygame.draw.rect(c, body, (10 * SS, 35 * SS, 20 * SS, 26 * SS), border_radius=4 * SS)
        if lit:
            pygame.draw.ellipse(c, (255, 250, 220), (14 * SS, 40 * SS, 12 * SS, 16 * SS))
        for x in (10, 20, 30):
            pygame.draw.line(c, iron, (x * SS, 35 * SS), (x * SS, 61 * SS), SS)
        pygame.draw.rect(c, iron, (8 * SS, 61 * SS, 24 * SS, 5 * SS))
        s = _SPR[key] = _fin(c, 40, 76)
    return s


def lamp_sprite():
    s = _SPR.get("lamp")
    if s is None:
        c = _canvas(44, 150)
        iron = (26, 28, 44)
        pygame.draw.rect(c, iron, (20 * SS, 24 * SS, 4 * SS, 124 * SS))
        pygame.draw.rect(c, iron, (14 * SS, 140 * SS, 16 * SS, 10 * SS))
        pygame.draw.polygon(c, iron, _p([(10, 24), (34, 24), (22, 12)]))
        pygame.draw.rect(c, (255, 200, 120), (13 * SS, 12 * SS, 18 * SS, 14 * SS), border_radius=3 * SS)
        pygame.draw.rect(c, (255, 250, 220), (17 * SS, 15 * SS, 10 * SS, 8 * SS), border_radius=2 * SS)
        pygame.draw.rect(c, iron, (11 * SS, 24 * SS, 22 * SS, 3 * SS))
        s = _SPR["lamp"] = _fin(c, 44, 150)
    return s


def gate_sprite(open_: bool):
    key = ("gate", open_)
    s = _SPR.get(key)
    if s is None:
        W, H = 96, 150
        c = _canvas(W, H)
        stone = (74, 80, 120)
        pygame.draw.rect(c, stone, (6 * SS, 22 * SS, 16 * SS, 128 * SS))
        pygame.draw.rect(c, stone, (W * SS - 22 * SS, 22 * SS, 16 * SS, 128 * SS))
        pygame.draw.arc(c, stone, (6 * SS, 0, (W - 12) * SS, 90 * SS), 0, math.pi, 16 * SS)
        pygame.draw.rect(c, mulc(stone, 0.7), (0, 144 * SS, W * SS, 6 * SS))
        if open_:
            pygame.draw.ellipse(c, (230, 240, 255), (28 * SS, 20 * SS, 40 * SS, 130 * SS))
        else:
            for x in range(28, 70, 9):
                pygame.draw.line(c, (46, 50, 74), (x * SS, 24 * SS), (x * SS, 148 * SS), 3 * SS)
        s = _SPR[key] = _fin(c, W, H)
    return s


def thumb_hero(h):
    """Small hero silhouette for the launcher thumbnail (scaled to ``h`` px tall)."""
    f = hero_frames()["run"]["r"][0][0]
    return pygame.transform.smoothscale(f, (int(f.get_width() * h / HERO_W), int(h)))
