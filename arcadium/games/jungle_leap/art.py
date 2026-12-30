"""Procedural art for Jungle Leap: palettes, tiles, sprites and parallax backgrounds.

Nothing is loaded from disk. Tiles and sprites are drawn once (supersampled for
smooth edges) and cached, so a frame only blits ready-made surfaces.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...gfx import draw
from .defs import BUSH, EARTH, FERN, PILLAR, PLANK, POOL, STONE, THORN, TILE, VINE

T = TILE
SS = 4  # supersampling factor for sprites

PAL = {
    "canopy": dict(
        sky_top=(58, 150, 222), sky_mid=(124, 206, 232), sky_bot=(226, 244, 214), sun=(255, 246, 200),
        far=(146, 200, 206), mid=(98, 170, 160), near=(58, 128, 100), trunk=(66, 54, 44), trunk_hi=(94, 78, 58),
        canopy=(36, 104, 70), canopy_hi=(70, 150, 84),
        dirt=(128, 92, 62), dirt_dark=(94, 64, 44), dirt_light=(156, 116, 80), edge=(62, 40, 30),
        grass=(94, 196, 74), grass_dark=(52, 140, 58), grass_light=(170, 232, 106),
        stone=(154, 156, 150), stone_dark=(104, 106, 106), stone_light=(196, 196, 184), moss=(96, 170, 84),
        wood=(190, 132, 74), wood_dark=(126, 82, 48), wood_light=(228, 172, 104),
        thorn=(58, 98, 54), thorn_tip=(255, 96, 64),
        water=(58, 160, 226), water_light=(170, 230, 250),
        leaf=(70, 170, 80), leaf_light=(150, 224, 100), vine=(54, 132, 62),
        glow=(255, 232, 150), ui=(150, 240, 120),
        beetle=(204, 84, 52), beetle_hi=(255, 150, 100), beetle_spot=(255, 214, 96),
        frog=(88, 200, 96), frog_belly=(220, 244, 160),
    ),
    "ruins": dict(
        sky_top=(20, 14, 52), sky_mid=(78, 40, 100), sky_bot=(238, 128, 104), sun=(255, 226, 190),
        far=(88, 54, 118), mid=(58, 38, 96), near=(32, 24, 66), trunk=(34, 24, 44), trunk_hi=(56, 42, 66),
        canopy=(24, 54, 70), canopy_hi=(40, 110, 110),
        dirt=(84, 62, 86), dirt_dark=(58, 40, 66), dirt_light=(112, 86, 112), edge=(30, 20, 40),
        grass=(70, 190, 160), grass_dark=(36, 116, 112), grass_light=(130, 240, 200),
        stone=(112, 106, 138), stone_dark=(70, 66, 96), stone_light=(162, 156, 190), moss=(60, 170, 140),
        wood=(150, 104, 90), wood_dark=(92, 60, 66), wood_light=(196, 146, 120),
        thorn=(86, 44, 110), thorn_tip=(255, 80, 170),
        water=(48, 110, 210), water_light=(140, 200, 255),
        leaf=(48, 160, 140), leaf_light=(120, 230, 190), vine=(38, 118, 110),
        glow=(255, 200, 120), ui=(130, 240, 200),
        beetle=(104, 84, 190), beetle_hi=(170, 150, 255), beetle_spot=(120, 240, 230),
        frog=(76, 180, 170), frog_belly=(200, 240, 210),
    ),
}


def pal(theme_name: str) -> dict:
    return PAL.get(theme_name, PAL["canopy"])


def _mul(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c[:3])


def _mixc(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------------------------------------------------------------------------- supersampled helpers


def _canvas(w, h):
    return pygame.Surface((int(w * SS), int(h * SS)), pygame.SRCALPHA)


def _done(big, w, h):
    return pygame.transform.smoothscale(big, (int(w), int(h)))


def _circ(s, col, x, y, r):
    pygame.draw.circle(s, col, (x * SS, y * SS), max(1, r * SS))


def _ell(s, col, cx, cy, rx, ry):
    pygame.draw.ellipse(s, col, ((cx - rx) * SS, (cy - ry) * SS, rx * 2 * SS, ry * 2 * SS))


def _poly(s, col, pts):
    pygame.draw.polygon(s, col, [(x * SS, y * SS) for x, y in pts])


def _line(s, col, a, b, w):
    wpx = max(1, int(w * SS))
    pygame.draw.line(s, col, (a[0] * SS, a[1] * SS), (b[0] * SS, b[1] * SS), wpx)
    pygame.draw.circle(s, col, (a[0] * SS, a[1] * SS), wpx / 2)
    pygame.draw.circle(s, col, (b[0] * SS, b[1] * SS), wpx / 2)


def _rrect(s, col, x, y, w, h, r):
    pygame.draw.rect(s, col, (x * SS, y * SS, w * SS, h * SS), border_radius=int(r * SS))


# ---------------------------------------------------------------------------- tiles


def _shape_mask(tl, tr, bl, br):
    """Alpha mask that rounds only the corners whose two neighbours are open."""
    m = pygame.Surface((T, T), pygame.SRCALPHA)
    pygame.draw.rect(m, (255, 255, 255, 255), (0, 0, T, T), border_top_left_radius=tl, border_top_right_radius=tr,
                     border_bottom_left_radius=bl, border_bottom_right_radius=br)
    return m


def _round_corners(s, mask):
    tl = 9 if (mask & 1 == 0 and mask & 8 == 0) else 0
    tr = 9 if (mask & 1 == 0 and mask & 2 == 0) else 0
    bl = 7 if (mask & 4 == 0 and mask & 8 == 0) else 0
    br = 7 if (mask & 4 == 0 and mask & 2 == 0) else 0
    if tl or tr or bl or br:
        m = draw.cached(("jl-corner", tl, tr, bl, br), lambda: _shape_mask(tl, tr, bl, br))
        s.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)


def _outline(s, mask, col):
    if mask & 8 == 0:
        pygame.draw.line(s, col, (0, 0), (0, T - 1), 2)
    if mask & 2 == 0:
        pygame.draw.line(s, col, (T - 1, 0), (T - 1, T - 1), 2)
    if mask & 4 == 0:
        pygame.draw.line(s, col, (0, T - 1), (T - 1, T - 1), 3)


def _earth_tile(th, mask, var):
    p = pal(th)
    rng = random.Random(var * 131 + mask * 7)
    s = pygame.Surface((T, T), pygame.SRCALPHA)
    s.fill(p["dirt"])
    # darker strata and pebbles so large areas of earth do not look flat
    for _ in range(3):
        y = rng.randint(6, T - 6)
        pygame.draw.line(s, _mul(p["dirt"], 0.92), (rng.randint(0, 10), y), (rng.randint(24, T), y + rng.randint(-2, 2)), 2)
    for _ in range(6):
        x, y = rng.randint(3, T - 8), rng.randint(10, T - 6)
        w, h = rng.randint(4, 8), rng.randint(3, 5)
        pygame.draw.ellipse(s, p["dirt_dark"] if rng.random() < 0.6 else p["dirt_light"], (x, y, w, h))
    if mask & 1 == 0:
        # grass cap: dark lobes first, bright lobes on top give a soft overhang
        pygame.draw.rect(s, p["grass_dark"], (0, 0, T, 13))
        for x in range(-2, T + 6, 8):
            pygame.draw.circle(s, p["grass_dark"], (x + rng.randint(-1, 1), 13), rng.randint(4, 6))
        pygame.draw.rect(s, p["grass"], (0, 0, T, 9))
        for x in range(0, T + 6, 8):
            pygame.draw.circle(s, p["grass"], (x + rng.randint(-1, 1), 9), rng.randint(4, 5))
        pygame.draw.rect(s, p["grass_light"], (0, 0, T, 3))
        for _ in range(3):
            x = rng.randint(3, T - 4)
            pygame.draw.line(s, p["grass_light"], (x, 3), (x + 1, 8), 1)
    if mask & 4 == 0:
        for x in range(2, T, 9):
            pygame.draw.line(s, p["dirt_dark"], (x, T - 4), (x + rng.randint(-2, 2), T - 1 - rng.randint(0, 5)), 2)
    _round_corners(s, mask)
    _outline(s, mask, p["edge"])
    return s


def _stone_tile(th, mask, var, row_parity):
    p = pal(th)
    rng = random.Random(var * 53 + mask)
    s = pygame.Surface((T, T), pygame.SRCALPHA)
    s.fill(p["stone"])
    # two courses of big blocks, offset like masonry
    for i in range(2):
        y = i * 20
        off = 0 if (i + row_parity) % 2 == 0 else 20
        pygame.draw.rect(s, _mul(p["stone"], 1.0 + 0.06 * rng.random()), (0, y, T, 20))
        pygame.draw.line(s, p["stone_dark"], (0, y + 19), (T, y + 19), 2)
        for x in (off, off + 40, off - 40):
            if 0 <= x < T:
                pygame.draw.line(s, p["stone_dark"], (x, y), (x, y + 19), 2)
        pygame.draw.line(s, p["stone_light"], (1, y + 1), (T - 2, y + 1), 1)
    for _ in range(4):
        x, y = rng.randint(2, T - 8), rng.randint(2, T - 6)
        pygame.draw.ellipse(s, _mul(p["stone"], 0.9), (x, y, rng.randint(4, 8), rng.randint(2, 4)))
    # carved spiral on a few blocks gives the ruins character
    if var % 5 == 0 and mask == 15:
        col = _mul(p["stone"], 0.82)
        pts = []
        for k in range(26):
            a = k * 0.55
            r = 1.2 + k * 0.45
            pts.append((20 + math.cos(a) * r, 20 + math.sin(a) * r))
        pygame.draw.lines(s, col, False, pts, 2)
    if mask & 1 == 0:
        pygame.draw.rect(s, p["moss"], (0, 0, T, 6))
        for x in range(0, T + 5, 6):
            pygame.draw.circle(s, p["moss"], (x + rng.randint(-1, 1), 6), rng.randint(3, 4))
        pygame.draw.rect(s, _mul(p["moss"], 1.25), (0, 0, T, 2))
    _round_corners(s, mask)
    _outline(s, mask, _mul(p["stone_dark"], 0.6))
    return s


def _plank_tile(th, mask):
    """One-way platform: a plank on the top 14 px with rope-bound ends."""
    p = pal(th)
    s = pygame.Surface((T, T), pygame.SRCALPHA)
    left, right = mask & 8 == 0, mask & 2 == 0
    pygame.draw.rect(s, (0, 0, 0, 50), (0, 13, T, 4))
    pygame.draw.rect(s, p["wood_dark"], (0, 1, T, 13), border_radius=4)
    pygame.draw.rect(s, p["wood"], (0, 1, T, 10), border_radius=4)
    pygame.draw.rect(s, p["wood_light"], (2, 2, T - 4, 2), border_radius=1)
    for x in (13, 27):
        pygame.draw.line(s, p["wood_dark"], (x, 3), (x, 12), 1)
    for x, edge in ((3, left), (T - 5, right)):
        if edge:
            pygame.draw.rect(s, (86, 60, 40), (x, 0, 3, 15))
            pygame.draw.rect(s, (214, 190, 140), (x, 4, 3, 2))
            pygame.draw.rect(s, (214, 190, 140), (x, 9, 3, 2))
    return s


def _thorn_up(th):
    p = pal(th)
    big = _canvas(T, T)
    _poly(big, _mul(p["thorn"], 0.7), [(0, 40), (0, 34), (40, 34), (40, 40)])
    for x, hgt, wid in ((7, 24, 7), (20, 30, 8), (33, 22, 7)):
        base = 38
        _poly(big, p["thorn"], [(x - wid, base), (x, base - hgt), (x + wid, base)])
        _poly(big, p["thorn_tip"], [(x - wid * 0.38, base - hgt * 0.62), (x, base - hgt), (x + wid * 0.38, base - hgt * 0.62)])
        _line(big, _mul(p["thorn"], 1.4), (x - wid * 0.45, base - 2), (x - 0.5, base - hgt + 4), 1)
    return _done(big, T, T)


def _thorn_tile(th, direction):
    up = draw.cached(("jl-thorn", th), lambda: _thorn_up(th))
    angle = {"up": 0, "left": 90, "down": 180, "right": -90}[direction]
    return pygame.transform.rotate(up, angle) if angle else up


def _vine_tile(th, row):
    p = pal(th)
    big = _canvas(T, T)
    for sign, col in ((1, p["vine"]), (-1, _mul(p["vine"], 1.3))):
        pts = []
        for i in range(0, 17):
            y = i * 2.5
            a = (y + row * T) / T * math.tau
            pts.append((20 + sign * 5.5 * math.sin(a), y))
        for a, b in zip(pts, pts[1:], strict=False):
            _line(big, col, a, b, 3.4)
    # leaf pairs at fixed heights keep the pattern continuous between rows
    for k, y in enumerate((9, 29)):
        a = (y + row * T) / T * math.tau
        x = 20 + 5.5 * math.sin(a)
        side = 1 if (k + row) % 2 == 0 else -1
        _poly(big, p["leaf"], [(x, y), (x + side * 13, y - 7), (x + side * 16, y + 1), (x + side * 8, y + 5)])
        _line(big, p["leaf_light"], (x, y), (x + side * 14, y - 3), 1)
        _poly(big, _mul(p["leaf"], 0.85), [(x, y + 1), (x - side * 9, y - 4), (x - side * 11, y + 3), (x - side * 5, y + 5)])
    return _done(big, T, T)


def _water_tile(th, mask):
    p = pal(th)
    s = pygame.Surface((T, T), pygame.SRCALPHA)
    s.fill((*p["water"], 130))
    if mask & 1 == 0:
        pygame.draw.rect(s, (*p["water_light"], 190), (0, 0, T, 4))
    return s


def _bush_tile(th, var):
    p = pal(th)
    big = _canvas(T, T)
    rng = random.Random(var)
    for cx, cy, r, col in ((12, 30, 11, _mul(p["leaf"], 0.75)), (27, 30, 12, _mul(p["leaf"], 0.8)),
                           (20, 24, 12, p["leaf"])):
        _circ(big, col, cx + rng.uniform(-1, 1), cy, r)
    for cx, cy in ((14, 22), (25, 24), (20, 17)):
        _circ(big, p["leaf_light"], cx, cy, 3.2)
    if th == "canopy" and var % 2 == 0:
        for cx, cy in ((11, 28), (28, 27), (20, 21)):
            _circ(big, (255, 120, 150), cx, cy, 2.3)
    return _done(big, T, T)


def _fern_tile(th, var):
    p = pal(th)
    big = _canvas(T, T)
    rng = random.Random(var + 7)
    for x0 in (11, 20, 30):
        top = 40 - rng.randint(15, 26)
        sway = rng.uniform(-5, 5)
        _line(big, _mul(p["leaf"], 0.9), (x0, 40), (x0 + sway, top), 2)
        for k in range(1, 4):
            y = 40 - k * (40 - top) / 4
            x = x0 + sway * k / 4
            _poly(big, p["leaf"], [(x, y), (x - 8, y - 5), (x - 2, y + 1)])
            _poly(big, p["leaf_light"], [(x, y), (x + 8, y - 5), (x + 2, y + 1)])
        col = [(255, 214, 90), (255, 150, 180), (250, 250, 250)][rng.randint(0, 2)] if th == "canopy" else \
            [(120, 240, 230), (255, 140, 220), (200, 180, 255)][rng.randint(0, 2)]
        _circ(big, col, x0 + sway, top - 1, 3)
        _circ(big, (255, 255, 255), x0 + sway, top - 1, 1.2)
    return _done(big, T, T)


def _pillar_tile(th, mask):
    p = pal(th)
    s = pygame.Surface((T, T), pygame.SRCALPHA)
    body = _mul(p["stone"], 0.88)
    pygame.draw.rect(s, body, (9, 0, 22, T))
    pygame.draw.rect(s, _mul(p["stone"], 1.12), (11, 0, 4, T))
    pygame.draw.rect(s, p["stone_dark"], (26, 0, 5, T))
    for x in (17, 22):
        pygame.draw.line(s, _mul(p["stone"], 0.7), (x, 0), (x, T), 1)
    if mask & 1 == 0:
        pygame.draw.rect(s, p["stone_light"], (4, 0, 32, 9), border_radius=3)
        pygame.draw.rect(s, p["stone_dark"], (4, 7, 32, 3), border_radius=1)
    if mask & 4 == 0:
        pygame.draw.rect(s, p["stone_light"], (4, T - 9, 32, 9), border_radius=3)
        pygame.draw.rect(s, p["stone_dark"], (4, T - 10, 32, 3))
    pygame.draw.line(s, p["moss"], (9, 14), (30, 18), 2)
    return s


def tile_surface(th: str, tile_id: int, mask: int, c: int, r: int, extra=None) -> pygame.Surface:
    """Cached 40x40 picture for one tile in its neighbourhood."""
    var = (c * 7 + r * 13) % 4
    if tile_id == EARTH:
        key = ("jl-earth", th, mask, var)
        return draw.cached(key, lambda: _earth_tile(th, mask, var))
    if tile_id == STONE:
        var = (c * 3 + r * 5) % 10
        key = ("jl-stone", th, mask, var, r % 2)
        return draw.cached(key, lambda: _stone_tile(th, mask, var, r))
    if tile_id == PLANK:
        return draw.cached(("jl-plank", th, mask), lambda: _plank_tile(th, mask))
    if tile_id == THORN:
        return draw.cached(("jl-thornt", th, extra), lambda: _thorn_tile(th, extra or "up"))
    if tile_id == VINE:
        return draw.cached(("jl-vine", th, r % 2), lambda: _vine_tile(th, r))
    if tile_id == POOL:
        return draw.cached(("jl-pool", th, mask), lambda: _water_tile(th, mask))
    if tile_id == BUSH:
        return draw.cached(("jl-bush", th, var), lambda: _bush_tile(th, var))
    if tile_id == FERN:
        return draw.cached(("jl-fern", th, var), lambda: _fern_tile(th, var))
    if tile_id == PILLAR:
        return draw.cached(("jl-pillar", th, mask), lambda: _pillar_tile(th, mask))
    return draw.cached(("jl-blank",), lambda: pygame.Surface((T, T), pygame.SRCALPHA))


def make_drawer(default_theme: str = "canopy"):
    """Tile drawer for ``TileMap.set_drawer``; the theme comes from the map's metadata."""

    def solid(m):
        return lambda cc, rr: m.kind_at(cc, rr) == "solid"

    def drawer(surf, tid, rect, c, r, m):
        th = m.meta.get("theme", default_theme)
        if th not in PAL:
            th = default_theme
        kind = m.kind(tid)
        if kind == "solid":
            mask = m.neighbours_mask(c, r, solid(m))
            img = tile_surface(th, tid, mask, c, r)
        elif tid == PLANK:
            mask = m.neighbours_mask(c, r, lambda cc, rr: m.get(cc, rr) == PLANK)
            img = tile_surface(th, tid, mask, c, r)
        elif tid == POOL:
            if getattr(m, "front_water", False):
                return
            mask = m.neighbours_mask(c, r, lambda cc, rr: m.get(cc, rr) == POOL)
            img = tile_surface(th, tid, mask, c, r)
        elif tid == THORN:
            direction = "up"
            if m.kind_at(c, r + 1) == "solid":
                direction = "up"
            elif m.kind_at(c, r - 1) == "solid":
                direction = "down"
            elif m.kind_at(c - 1, r) == "solid":
                direction = "right"
            elif m.kind_at(c + 1, r) == "solid":
                direction = "left"
            img = tile_surface(th, tid, 0, c, r, direction)
        elif tid == PILLAR:
            mask = m.neighbours_mask(c, r, lambda cc, rr: m.get(cc, rr) == PILLAR)
            img = tile_surface(th, tid, mask, c, r)
        else:
            img = tile_surface(th, tid, 0, c, r)
        surf.blit(img, rect.topleft)

    return drawer


# ---------------------------------------------------------------------------- explorer (player)

EXPL = dict(
    hat=(216, 178, 98), hat_shade=(168, 130, 64), band=(190, 66, 56), skin=(248, 210, 172), skin_shade=(224, 178, 140),
    tunic=(44, 160, 152), tunic_shade=(30, 118, 116), scarf=(255, 100, 74), scarf_shade=(212, 62, 52),
    pants=(126, 94, 66), pants_shade=(98, 70, 50), boot=(72, 50, 40), strap=(156, 104, 62), ink=(40, 30, 40),
)
_FRAMES: dict = {}
FRAME_W, FRAME_H = 64, 64
FEET = (32, 58)


def _limb(big, root, a, bend, l1, l2, width, col, end_col=None):
    """Two-segment limb: angle ``a`` from straight down, bending back by ``bend``."""
    kx = root[0] + l1 * math.sin(a)
    ky = root[1] + l1 * math.cos(a)
    b = a - bend
    fx = kx + l2 * math.sin(b)
    fy = ky + l2 * math.cos(b)
    _line(big, col, root, (kx, ky), width)
    _line(big, col, (kx, ky), (fx, fy), width)
    if end_col:
        _circ(big, end_col, fx, fy, width * 0.62)
    return (fx, fy)


def _pose(name: str, k: int):
    """Joint angles for an animation pose: (legs, arms, bob, lean, scarf, eyes)."""
    if name == "run":
        ph = k / 8 * math.tau
        legs = [(0.85 * math.sin(ph), 0.2 + 1.1 * max(0.0, math.cos(ph))),
                (0.85 * math.sin(ph + math.pi), 0.2 + 1.1 * max(0.0, math.cos(ph + math.pi)))]
        arms = [(-0.95 * math.sin(ph), 0.6 + 0.4 * max(0.0, -math.cos(ph))),
                (-0.95 * math.sin(ph + math.pi), 0.6 + 0.4 * max(0.0, -math.cos(ph + math.pi)))]
        return legs, arms, -abs(math.sin(ph)) * 1.6, 2.2, 1.0, "open"
    if name == "idle":
        br = math.sin(k / 4 * math.tau) * 0.7
        return [(0.12, 0.1), (-0.1, 0.1)], [(0.14, 0.25), (-0.12, 0.25)], br, 0.0, 0.2 * math.sin(k / 4 * math.tau), \
            ("blink" if k == 3 else "open")
    if name == "jump":
        return [(0.8, 1.15), (-0.55, 0.9)], [(2.7, 0.5), (2.0, 0.6)], 0.0, 1.0, 0.9, "open"
    if name == "fall":
        return [(0.45, 0.25), (-0.4, 0.3)], [(2.4, 0.3), (-2.4, 0.3)], 0.0, 0.0, -0.6, "wide"
    if name == "wall":
        return [(0.2, 0.9), (-0.1, 0.4)], [(2.9, 0.1), (2.4, 0.3)], 0.0, -2.0, 0.3, "open"
    if name == "climb":
        s = 1 if k % 2 == 0 else -1
        return [(0.7 * s, 1.0), (-0.7 * s, 1.0)], [(2.5 * s, 0.7), (-2.5 * s + 6.28, 0.7)], 0.0, 0.0, 0.3, "open"
    if name == "swim":
        ph = k / 4 * math.tau
        return [(0.5 * math.sin(ph), 0.5), (-0.5 * math.sin(ph), 0.5)], [(1.4 + 0.8 * math.sin(ph), 0.3),
                                                                      (1.4 - 0.8 * math.sin(ph), 0.3)], \
            0.8 * math.sin(ph), 1.0, 0.5, "open"
    if name == "hurt":
        return [(0.55, 0.3), (-0.5, 0.3)], [(2.6, 0.2), (-2.6, 0.2)], 0.0, -1.5, -0.8, "hurt"
    return [(0, 0), (0, 0)], [(0, 0), (0, 0)], 0.0, 0.0, 0.0, "open"


def explorer_frame(name: str, k: int = 0) -> pygame.Surface:
    """Pre-rendered explorer facing right; feet at FEET."""
    key = (name, k)
    img = _FRAMES.get(key)
    if img is not None:
        return img
    c = EXPL
    legs, arms, bob, lean, scarf, eyes = _pose(name, k)
    big = _canvas(FRAME_W, FRAME_H)
    fx, fy = FEET
    hip = (fx, fy - 17 + bob * 0.5)
    sh = (fx + lean * 0.35, fy - 27 + bob)
    head = (fx + lean * 0.7 + 0.8, fy - 36 + bob)
    # far limbs first (shaded), then the torso, then near limbs
    _limb(big, (hip[0] - 1, hip[1]), legs[1][0], legs[1][1], 8.5, 8.5, 5.2, c["pants_shade"])
    foot_b = (hip[0] - 1 + 8.5 * math.sin(legs[1][0]) + 8.5 * math.sin(legs[1][0] - legs[1][1]),
              hip[1] + 8.5 * math.cos(legs[1][0]) + 8.5 * math.cos(legs[1][0] - legs[1][1]))
    _ell(big, c["boot"], foot_b[0] + 1.6, foot_b[1] + 0.2, 4.6, 2.9)
    _limb(big, (sh[0] - 1, sh[1] + 1), arms[1][0], arms[1][1], 6.0, 6.0, 4.2, c["tunic_shade"], c["skin_shade"])
    # scarf tail streams behind the neck
    sx, sy = sh[0] - 1, sh[1] - 2
    wave = scarf * 4.0
    _poly(big, c["scarf_shade"], [(sx, sy), (sx - 7, sy + 1 + wave * 0.4), (sx - 13, sy + 3 + wave),
                                  (sx - 11, sy + 7 + wave), (sx - 4, sy + 5), (sx, sy + 4)])
    # torso with a satchel strap
    _rrect(big, c["tunic"], sh[0] - 7.5, sh[1] - 2, 15, 17, 5)
    _rrect(big, c["tunic_shade"], sh[0] + 2, sh[1] - 1, 5, 15, 3)
    _line(big, c["strap"], (sh[0] - 6, sh[1] - 1), (sh[0] + 6, sh[1] + 12), 2.2)
    _rrect(big, c["strap"], sh[0] - 11, sh[1] + 6, 7, 8, 2)
    _rrect(big, c["pants"], hip[0] - 7, hip[1] - 3, 14, 6, 2)
    # near leg and arm
    _limb(big, (hip[0] + 1, hip[1]), legs[0][0], legs[0][1], 8.5, 8.5, 5.4, c["pants"])
    foot_f = (hip[0] + 1 + 8.5 * math.sin(legs[0][0]) + 8.5 * math.sin(legs[0][0] - legs[0][1]),
              hip[1] + 8.5 * math.cos(legs[0][0]) + 8.5 * math.cos(legs[0][0] - legs[0][1]))
    _ell(big, c["boot"], foot_f[0] + 1.8, foot_f[1] + 0.2, 5.0, 3.1)
    _limb(big, (sh[0] + 1, sh[1] + 1), arms[0][0], arms[0][1], 6.0, 6.0, 4.4, c["tunic"], c["skin"])
    # scarf knot
    _rrect(big, c["scarf"], sh[0] - 6.5, sh[1] - 3.5, 13, 5, 2.5)
    # head
    _circ(big, c["skin_shade"], head[0] - 0.4, head[1] + 0.6, 8.2)
    _circ(big, c["skin"], head[0], head[1], 8.2)
    ex, ey = head[0] + 3.6, head[1] + 0.8
    if eyes == "blink":
        _line(big, c["ink"], (ex - 1.8, ey), (ex + 1.8, ey), 1.2)
    elif eyes == "hurt":
        _line(big, c["ink"], (ex - 1.8, ey - 1.8), (ex + 1.8, ey + 1.8), 1.1)
        _line(big, c["ink"], (ex - 1.8, ey + 1.8), (ex + 1.8, ey - 1.8), 1.1)
    else:
        _ell(big, (255, 255, 255), ex, ey, 2.2, 2.7 if eyes == "wide" else 2.3)
        _circ(big, c["ink"], ex + 0.7, ey + 0.2, 1.3)
    _circ(big, (255, 150, 140), head[0] + 4.4, head[1] + 4, 1.6)
    # safari hat: brim, dome, band
    _ell(big, c["hat_shade"], head[0] + 0.5, head[1] - 5, 13.5, 3.8)
    _ell(big, c["hat"], head[0] + 0.5, head[1] - 5.6, 13.2, 3.4)
    _poly(big, c["hat"], [(head[0] - 7.5, head[1] - 5.5), (head[0] - 5.5, head[1] - 12.5), (head[0] - 1, head[1] - 15),
                          (head[0] + 4, head[1] - 13), (head[0] + 7.5, head[1] - 5.5)])
    _circ(big, c["hat"], head[0] - 0.5, head[1] - 11, 6.5)
    _poly(big, c["band"], [(head[0] - 7.4, head[1] - 7), (head[0] + 7.4, head[1] - 7), (head[0] + 7.6, head[1] - 5),
                           (head[0] - 7.6, head[1] - 5)])
    _circ(big, (255, 226, 120), head[0] + 4.5, head[1] - 6, 1.1)
    img = _done(big, FRAME_W, FRAME_H)
    _FRAMES[key] = img
    return img


def explorer_pose(state: str, t: float, vy: float = 0.0, run_phase: float = 0.0):
    """Pick the frame for the current movement state."""
    if state == "run":
        return explorer_frame("run", int(run_phase) % 8)
    if state == "idle":
        return explorer_frame("idle", int(t * 2.6) % 4)
    if state == "air":
        return explorer_frame("jump" if vy < -60 else "fall")
    if state == "climb":
        return explorer_frame("climb", int(run_phase) % 2)
    if state == "swim":
        return explorer_frame("swim", int(t * 6) % 4)
    return explorer_frame(state)


# ---------------------------------------------------------------------------- enemies

_ESPR: dict = {}


def beetle_frame(th: str, k: int, squash: bool = False) -> pygame.Surface:
    key = ("beetle", th, k, squash)
    img = _ESPR.get(key)
    if img:
        return img
    p = pal(th)
    w, h = 44, 34
    big = _canvas(w, h)
    cx, base = 22, 30
    if squash:
        _ell(big, _mul(p["beetle"], 0.8), cx, base - 3, 17, 4)
        _ell(big, p["beetle"], cx, base - 4, 16, 3.2)
        img = _done(big, w, h)
        _ESPR[key] = img
        return img
    ph = k / 4 * math.tau
    # shell: dome with a seam and highlights; the lower half is cut away so it sits flat
    _ell(big, _mul(p["beetle"], 0.7), cx, base - 8, 17, 12)
    _ell(big, p["beetle"], cx - 0.5, base - 9, 16, 11)
    pygame.draw.rect(big, (0, 0, 0, 0), (0, (base - 4) * SS, w * SS, 12 * SS))
    for i, lx in enumerate((-9, 0, 9)):
        swing = math.sin(ph + i * 2.1) * 3
        _line(big, (50, 32, 30), (cx + lx, base - 5), (cx + lx + swing, base), 2)
    _ell(big, p["beetle_hi"], cx - 5, base - 15, 6.5, 3.2)
    _line(big, _mul(p["beetle"], 0.55), (cx - 0.5, base - 19), (cx - 0.5, base - 5), 1.4)
    _circ(big, p["beetle_spot"], cx - 8, base - 9, 2.6)
    _circ(big, p["beetle_spot"], cx + 7, base - 10, 2.6)
    # head with horn and an irritated eye
    _ell(big, (60, 40, 38), cx + 15, base - 7, 6.5, 5.5)
    _poly(big, (60, 40, 38), [(cx + 17, base - 10), (cx + 21, base - 16), (cx + 20, base - 9)])
    _circ(big, (255, 255, 255), cx + 16.5, base - 8, 2.4)
    _circ(big, (30, 20, 20), cx + 17.3, base - 7.6, 1.2)
    _line(big, (30, 20, 20), (cx + 14.2, base - 11.3), (cx + 18.6, base - 9.8), 1.2)
    img = _done(big, w, h)
    _ESPR[key] = img
    return img


def frog_frame(th: str, state: str) -> pygame.Surface:
    key = ("frog", th, state)
    img = _ESPR.get(key)
    if img:
        return img
    p = pal(th)
    w, h = 44, 40
    big = _canvas(w, h)
    cx, base = 22, 38
    body = p["frog"]
    dark = _mul(body, 0.68)
    if state == "idle":
        by, rx, ry = base - 9, 14, 9
        _ell(big, dark, cx - 11, base - 3, 8, 3.4)
        _ell(big, dark, cx + 12, base - 3, 8, 3.4)
    elif state == "crouch":
        by, rx, ry = base - 6, 16, 6.5
        _ell(big, dark, cx - 12, base - 2, 9, 3)
        _ell(big, dark, cx + 13, base - 2, 9, 3)
    elif state == "air":
        by, rx, ry = base - 17, 10.5, 12
        _line(big, dark, (cx - 6, base - 9), (cx - 13, base - 1), 4)
        _line(big, dark, (cx + 6, base - 9), (cx + 14, base - 2), 4)
    else:
        by, rx, ry = base - 17, 11.5, 11
        _line(big, dark, (cx - 6, base - 9), (cx - 9, base - 3), 4)
        _line(big, dark, (cx + 6, base - 9), (cx + 9, base - 3), 4)
    _ell(big, dark, cx, by + 1, rx, ry)
    _ell(big, body, cx, by, rx, ry)
    _ell(big, p["frog_belly"], cx + 1, by + ry * 0.35, rx * 0.65, ry * 0.5)
    for ex in (cx - 7, cx + 7):
        _circ(big, body, ex, by - ry + 2, 5.2)
        _circ(big, (255, 255, 255), ex, by - ry + 1.6, 3.6)
        _circ(big, (24, 24, 30), ex + 0.9, by - ry + 1.8, 1.9)
    _line(big, dark, (cx - 6, by - ry * 0.1), (cx + 6, by - ry * 0.1), 1.2)
    img = _done(big, w, h)
    _ESPR[key] = img
    return img


# ---------------------------------------------------------------------------- pickups and props

_PROPS: dict = {}


def _cached_prop(key, factory):
    img = _PROPS.get(key)
    if img is None:
        img = _PROPS[key] = factory()
    return img


def fruit_sprite(th: str, kind: int) -> pygame.Surface:
    def make():
        big = _canvas(30, 30)
        p = pal(th)
        if kind == 0:  # mango-like fruit
            _ell(big, (214, 120, 34), 15, 17, 10, 10.5)
            _ell(big, (255, 178, 52), 14.5, 16.5, 9.2, 9.6)
            _ell(big, (255, 226, 130), 11.5, 12.5, 3.4, 2.2)
        elif kind == 1:  # berry cluster
            for cx, cy in ((11, 19), (19, 19), (15, 12.5)):
                _circ(big, (130, 40, 130), cx, cy + 0.6, 6.4)
                _circ(big, (186, 70, 190), cx, cy, 6)
                _circ(big, (240, 170, 240), cx - 2, cy - 2, 1.7)
        else:  # lime-green fruit with a stripe
            _ell(big, (80, 160, 40), 15, 17, 10.5, 9.5)
            _ell(big, (150, 220, 70), 14.5, 16.5, 9.6, 8.7)
            _ell(big, (220, 250, 140), 11.5, 13, 3.2, 2)
        _line(big, (96, 66, 40), (15, 8), (16.5, 4), 1.6)
        _poly(big, p["leaf_light"], [(16.5, 5.5), (24, 2), (22, 8.5)])
        return _done(big, 30, 30)

    return _cached_prop(("fruit", th, kind), make)


def gem_sprite(th: str) -> pygame.Surface:
    def make():
        big = _canvas(36, 36)
        top, bot = ((120, 240, 255), (30, 130, 220)) if th == "canopy" else ((255, 150, 255), (130, 60, 230))
        pts = [(18, 3), (31, 13), (18, 33), (5, 13)]
        _poly(big, bot, pts)
        _poly(big, top, [(18, 3), (31, 13), (18, 15), (5, 13)])
        _poly(big, _mixc(top, bot, 0.5), [(18, 15), (31, 13), (18, 33)])
        _poly(big, (255, 255, 255), [(18, 5.5), (23, 11), (18, 12.5), (13, 11)])
        _line(big, (255, 255, 255), (8, 13), (28, 13), 0.9)
        return _done(big, 36, 36)

    return _cached_prop(("gem", th), make)


def heart_sprite() -> pygame.Surface:
    def make():
        big = _canvas(30, 30)
        for col, dy, sc in (((150, 24, 52), 1, 1.0), ((255, 74, 104), 0, 1.0)):
            _circ(big, col, 10.5, 11 + dy, 6.8 * sc)
            _circ(big, col, 19.5, 11 + dy, 6.8 * sc)
            _poly(big, col, [(4.2, 13 + dy), (25.8, 13 + dy), (15, 25 + dy)])
        _circ(big, (255, 200, 210), 9, 8.5, 2.2)
        _poly(big, (110, 210, 100), [(15, 6), (21, 1.5), (19.5, 7)])
        return _done(big, 30, 30)

    return _cached_prop(("heart",), make)


def lamp_post_sprite(th: str, lit: bool) -> pygame.Surface:
    """A checkpoint: an explorer's post with a storm lamp on its arm, which burns once you have been there."""
    def make():
        p = pal(th)
        w, h = 48, 92
        big = _canvas(w, h)
        wood, dark, light = p["wood"], p["wood_dark"], p["wood_light"]
        iron = _mul(p["stone_dark"], 0.5)
        # the post, held up by a few stones
        _rrect(big, dark, 10, 6, 9, 80, 2)
        _rrect(big, wood, 10, 6, 7, 80, 2)
        _rrect(big, light, 11, 8, 2, 74, 1)
        for y in (30, 58):
            _line(big, dark, (13, y), (15, y + 7), 1.2)
        for x, y, rx, ry in ((7, 86, 7, 5), (22, 87, 7, 4.5), (14, 88, 6, 4)):
            _ell(big, p["stone_dark"], x, y + 1, rx, ry)
            _ell(big, p["stone"], x, y, rx, ry - 0.6)
        _poly(big, p["leaf"], [(24, 88), (33, 78), (30, 91)])
        _poly(big, p["leaf_light"], [(6, 86), (0, 77), (3, 91)])
        # its arm and the strut under it, and a board that points on
        _line(big, dark, (16, 28), (30, 15), 3.4)
        _rrect(big, dark, 6, 11, 38, 6, 2)
        _rrect(big, wood, 6, 11, 38, 4, 2)
        _poly(big, dark, [(4, 45), (26, 45), (33, 51), (26, 57), (4, 57)])
        _poly(big, light, [(4, 44), (26, 44), (32, 50), (26, 55), (4, 55)])
        _line(big, dark, (9, 50), (22, 50), 1.3)
        # the lamp
        glass = (255, 190, 78) if lit else _mul(p["stone_dark"], 0.9)
        _line(big, iron, (37, 16), (37, 20), 1.4)
        _rrect(big, iron, 33, 19, 8, 4, 1.5)
        _rrect(big, glass, 31.5, 22, 11, 13, 4)
        if lit:
            _ell(big, (255, 246, 206), 37, 29, 3, 4)
        for x in (31, 42):
            _line(big, iron, (x + 0.5, 22), (x + 0.5, 35), 1.1)
        _rrect(big, iron, 30.5, 34, 13, 4, 1.5)
        return _done(big, w, h)

    return _cached_prop(("lamp post", th, lit), make)


def goal_frame(th: str) -> pygame.Surface:
    """Stone arch (the portal swirl is drawn separately behind it)."""
    def make():
        p = pal(th)
        w, h = 88, 116
        big = _canvas(w, h)
        stone, dark = p["stone"], p["stone_dark"]
        _rrect(big, dark, 4, 22, 20, 94, 4)
        _rrect(big, dark, 64, 22, 20, 94, 4)
        _rrect(big, stone, 4, 22, 17, 92, 4)
        _rrect(big, stone, 64, 22, 17, 92, 4)
        _rrect(big, _mul(stone, 1.15), 6, 24, 4, 86, 2)
        _rrect(big, _mul(stone, 1.15), 66, 24, 4, 86, 2)
        _rrect(big, dark, 0, 106, 28, 10, 3)
        _rrect(big, dark, 60, 106, 28, 10, 3)
        _rrect(big, dark, 6, 8, 76, 20, 8)
        _rrect(big, stone, 6, 7, 76, 18, 8)
        _rrect(big, _mul(stone, 1.15), 10, 9, 68, 4, 2)
        for x in (14, 32, 50, 68):
            _line(big, _mul(dark, 0.75), (x, 16), (x + 4, 21), 1.5)
        _poly(big, p["moss"], [(6, 14), (2, 26), (12, 20)])
        _poly(big, p["moss"], [(82, 14), (86, 28), (76, 20)])
        return _done(big, w, h)

    return _cached_prop(("goal", th), make)


def portal_swirl(th: str) -> pygame.Surface:
    def make():
        size = 84
        big = pygame.Surface((size * 2, size * 2), pygame.SRCALPHA)
        p = pal(th)
        a, b = ((140, 255, 220), (60, 200, 170)) if th == "canopy" else ((255, 170, 255), (130, 90, 240))
        cx = cy = size
        for arm in range(3):
            for i in range(40):
                t = i / 40
                ang = arm * math.tau / 3 + t * 4.2
                r = 4 + t * (size - 6)
                pygame.draw.circle(big, _mixc(a, b, t) + (int(230 * (1 - t * 0.55)),),
                                   (cx + math.cos(ang) * r, cy + math.sin(ang) * r), 5 + t * 8)
        pygame.draw.circle(big, (255, 255, 255, 200), (cx, cy), 9)
        del p
        return pygame.transform.smoothscale(big, (size, size))

    return _cached_prop(("swirl", th), make)


def compass_sprite() -> pygame.Surface:
    """The golden compass that hangs over the gate."""
    def make():
        big = _canvas(34, 40)
        gold, dark, light = (255, 200, 70), (190, 130, 30), (255, 240, 170)
        _circ(big, dark, 17, 4.5, 4.2)
        _circ(big, gold, 17, 4.0, 3.6)
        _circ(big, dark, 17, 4.5, 1.6)
        _circ(big, dark, 17, 24, 14.5)
        _circ(big, gold, 17, 23.2, 14)
        _circ(big, dark, 17, 23.2, 11)
        _circ(big, (250, 244, 224), 17, 23.6, 10.4)
        for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
            _line(big, dark, (17 + dx * 7.6, 23.6 + dy * 7.6), (17 + dx * 9.4, 23.6 + dy * 9.4), 1.4)
        _poly(big, (226, 84, 66), [(22.5, 17), (18.8, 25.2), (15.2, 22)])
        _poly(big, (74, 92, 120), [(11.5, 30.2), (18.8, 25.2), (15.2, 22)])
        _circ(big, dark, 17, 23.6, 1.5)
        _ell(big, light, 8.5, 14.5, 2.4, 1.6)
        return _done(big, 34, 40)

    return _cached_prop(("compass",), make)


def mover_sprite(th: str) -> pygame.Surface:
    def make():
        p = pal(th)
        w, h = 80, 22
        big = _canvas(w, h)
        _rrect(big, (0, 0, 0, 70), 2, 14, 76, 6, 3)
        _rrect(big, p["wood_dark"], 0, 2, 80, 14, 5)
        _rrect(big, p["wood"], 0, 2, 80, 11, 5)
        _rrect(big, p["wood_light"], 3, 3, 74, 2.5, 1)
        for x in (20, 40, 60):
            _line(big, p["wood_dark"], (x, 4), (x, 14), 1)
        for x in (7, 73):
            _rrect(big, (86, 60, 40), x - 3, 0, 6, 17, 2)
            _rrect(big, (232, 210, 160), x - 3, 5, 6, 2, 0)
            _rrect(big, (232, 210, 160), x - 3, 10, 6, 2, 0)
        _circ(big, p["glow"], 40, 8, 2.2)
        return _done(big, w, h)

    return _cached_prop(("mover", th), make)


def crumble_sprite(th: str, cracked: bool = False) -> pygame.Surface:
    def make():
        p = pal(th)
        big = _canvas(T, T)
        base = _mul(p["dirt_light"], 1.0)
        _rrect(big, p["edge"], 0, 0, T, T, 7)
        _rrect(big, base, 2, 2, T - 4, T - 4, 6)
        _rrect(big, p["dirt"], 2, 16, T - 4, T - 18, 6)
        _rrect(big, p["grass"] if th == "canopy" else p["moss"], 2, 2, T - 4, 8, 5)
        _rrect(big, p["grass_light"] if th == "canopy" else _mul(p["moss"], 1.3), 4, 2.5, T - 8, 2.5, 1)
        pts = [(10, 12), (15, 20), (12, 27), (19, 33)]
        pts2 = [(30, 14), (26, 22), (31, 29)]
        for seq in (pts, pts2):
            for a, b in zip(seq, seq[1:], strict=False):
                _line(big, p["edge"], a, b, 1.6)
        if cracked:
            _line(big, p["edge"], (20, 12), (24, 24), 1.6)
            _line(big, p["edge"], (6, 24), (16, 24), 1.4)
        return _done(big, T, T)

    return _cached_prop(("crumble", th, cracked), make)


# Editor palette icons -------------------------------------------------------


def entity_icon(th: str, kind: str) -> pygame.Surface:
    """40x40 picture of an entity for the editor (sprites squeezed into one cell)."""

    def make():
        s = pygame.Surface((T, T), pygame.SRCALPHA)
        pygame.draw.rect(s, (10, 14, 30, 120), (3, 3, T - 6, T - 6), border_radius=9)

        def put(img, bottom=False, scale=None):
            if scale:
                img = pygame.transform.smoothscale(img, (int(img.get_width() * scale), int(img.get_height() * scale)))
            r = img.get_rect(center=(T // 2, T // 2))
            if bottom:
                r.bottom = T - 3
            s.blit(img, r)

        if kind == "start":
            put(explorer_frame("idle", 0), scale=0.8)
            pygame.draw.polygon(s, (255, 255, 255), [(T - 10, 5), (T - 4, 5), (T - 7, 11)])
        elif kind == "goal":
            put(portal_swirl(th), scale=0.38)
            put(goal_frame(th), scale=0.34)
        elif kind == "fruit":
            put(fruit_sprite(th, 0), scale=1.0)
        elif kind == "gem":
            put(gem_sprite(th), scale=0.95)
        elif kind == "heart":
            put(heart_sprite(), scale=1.0)
        elif kind == "checkpoint":
            put(lamp_post_sprite(th, True), scale=0.4)
        elif kind == "beetle":
            put(beetle_frame(th, 0), scale=0.85)
        elif kind == "frog":
            put(frog_frame(th, "idle"), scale=0.85)
        elif kind == "crumble":
            put(crumble_sprite(th, True), scale=0.9)
        elif kind in ("mover_h", "mover_v"):
            put(mover_sprite(th), scale=0.42)
            col = (255, 255, 255)
            if kind == "mover_h":
                pygame.draw.polygon(s, col, [(4, 12), (11, 8), (11, 16)])
                pygame.draw.polygon(s, col, [(T - 4, 12), (T - 11, 8), (T - 11, 16)])
            else:
                pygame.draw.polygon(s, col, [(T // 2, 3), (T // 2 - 5, 10), (T // 2 + 5, 10)])
                pygame.draw.polygon(s, col, [(T // 2, T - 3), (T // 2 - 5, T - 10), (T // 2 + 5, T - 10)])
        return s

    return draw.cached(("jl-entity-icon", th, kind), make)


# ---------------------------------------------------------------------------- backgrounds


class Background:
    """Four parallax layers, light shafts or fireflies, and hanging foreground vines."""

    def __init__(self, th: str, world_h: int, seed: int = 1):
        self.th = th
        p = pal(th)
        self.p = p
        rng = random.Random(seed)
        self.world_h = world_h
        self.sky = pygame.Surface((WIDTH, HEIGHT))
        top, mid, bot = p["sky_top"], p["sky_mid"], p["sky_bot"]
        for y in range(0, HEIGHT, 4):
            t = y / HEIGHT
            col = _mixc(top, mid, t / 0.55) if t < 0.55 else _mixc(mid, bot, (t - 0.55) / 0.45)
            self.sky.fill(col, (0, y, WIDTH, 4))
        self.night = th == "ruins"
        # sun or moon and stars live in the static sky
        if self.night:
            for _ in range(90):
                x, y = rng.randint(0, WIDTH), rng.randint(0, int(HEIGHT * 0.55))
                b = rng.randint(120, 255)
                self.sky.fill((b, b, min(255, b + 20)), (x, y, 2 if rng.random() < 0.2 else 1, 2 if rng.random() < 0.2 else 1))
            self._disc(self.sky, (930, 150), 46, (255, 240, 214), (150, 100, 170))
        else:
            self._disc(self.sky, (250, 130), 54, p["sun"], (255, 255, 230))
        self.far = self._ridge(2048, 190, p["far"], rng, 0.55)
        self.mid = self._tree_line(2048, 230, p["mid"], rng) if not self.night else self._aqueduct(2048, 280, p["mid"], rng)
        self.near_lines = self._canopy_fringe(p, rng)
        self.trunks = [self._trunk(rng) for _ in range(4)]
        self.trunk_x = [rng.randint(0, 2400) for _ in range(9)]
        self.shafts = self._make_shafts() if not self.night else []
        self.flies = [(rng.random() * 1500, rng.random() * 600, rng.random() * 6.28, rng.uniform(0.3, 0.9))
                      for _ in range(26)] if self.night else []
        self.vines = [self._fg_vine(rng) for _ in range(3)]
        self.vine_x = [rng.randint(0, 1800) for _ in range(5)]

    # -- builders
    @staticmethod
    def _disc(surf, pos, r, col, rim):
        glow = draw.glow_surface(r * 3, col, 0.5)
        surf.blit(glow, (pos[0] - glow.get_width() // 2, pos[1] - glow.get_height() // 2), special_flags=pygame.BLEND_ADD)
        pygame.draw.circle(surf, col, pos, r)
        pygame.draw.circle(surf, rim, pos, r, 2)

    def _ridge(self, w, h, col, rng, rough):
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        waves = [(rng.randint(2, 4), rng.uniform(0, 6.28), 46), (rng.randint(5, 8), rng.uniform(0, 6.28), 24),
                 (rng.randint(11, 17), rng.uniform(0, 6.28), 9)]
        pts = [(0, h)]
        for x in range(0, w + 1, 8):
            y = h * 0.55 + sum(a * math.sin(k * x / w * math.tau + ph) for k, ph, a in waves) * rough
            pts.append((x, y))
        pts.append((w, h))
        pygame.draw.polygon(s, col, pts)
        pygame.draw.lines(s, _mul(col, 1.12), False, pts[1:-1], 2)
        return s

    def _tree_line(self, w, h, col, rng):
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        x = -20
        dark = _mul(col, 0.9)
        while x < w + 20:
            r = rng.randint(34, 62)
            y = h * 0.52 + rng.randint(-10, 30)
            for col2, dy in ((dark, 6), (col, 0)):
                pygame.draw.circle(s, col2, (x, y + dy), r)
                pygame.draw.circle(s, col2, (x - r * 0.5, y + r * 0.35 + dy), r * 0.72)
                pygame.draw.circle(s, col2, (x + r * 0.55, y + r * 0.3 + dy), r * 0.68)
            x += int(r * 1.05)
        pygame.draw.rect(s, col, (0, h * 0.8, w, h * 0.2))
        return s

    def _aqueduct(self, w, h, col, rng):
        """An old aqueduct with broken stretches, and lamps in its watchtowers, for the dusk theme."""
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        lit = self.p["glow"]
        span, pier, top = 128, 30, 78
        for k in range(w // span):
            x = k * span
            tower, gone = k % 5 == 2, k % 7 == 5
            pygame.draw.rect(s, col, (x, top + (rng.randint(26, 80) if gone else 0), pier, h))
            if tower:
                high = rng.randint(30, 52)
                pygame.draw.rect(s, col, (x - 10, top - high, pier + 20, h))
                for q in range(3):                               # battlements, one of them missing now and then
                    if rng.random() < 0.8:
                        pygame.draw.rect(s, col, (x - 10 + q * 19, top - high - 10, 12, 12))
                pygame.draw.rect(s, lit, (x + pier // 2 - 4, top - high + 14, 8, 14), border_radius=2)
            if gone:
                continue
            body = pygame.Surface((span - pier, h), pygame.SRCALPHA)
            body.fill(col)
            wide = span - pier
            pygame.draw.circle(body, (0, 0, 0, 0), (wide // 2, 30 + wide // 2), wide // 2)
            pygame.draw.rect(body, (0, 0, 0, 0), (0, 30 + wide // 2, wide, h))
            s.blit(body, (x + pier, top))
            for q in range(4):                                   # the parapet has lost some stones
                if rng.random() < 0.7:
                    pygame.draw.rect(s, col, (x + 6 + q * 32, top - 7, 22, 8))
        pygame.draw.rect(s, col, (0, h - 24, w, 24))
        return s

    def _canopy_fringe(self, p, rng):
        """Dark leafy band across the top of the view."""
        w, h = 2048, 170
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        for layer, (col, base) in enumerate(((p["canopy"], 54), (_mul(p["canopy"], 0.78), 34))):
            x = 0
            while x < w + 40:
                r = rng.randint(30, 60)
                pygame.draw.circle(s, col, (x, base + rng.randint(-12, 12) - layer * 4), r)
                x += int(r * 0.9)
        for _ in range(26):
            x = rng.randint(0, w)
            pygame.draw.circle(s, p["canopy_hi"], (x, rng.randint(20, 70)), rng.randint(8, 18))
        return s

    def _trunk(self, rng):
        p = self.p
        w, h = 72, HEIGHT + 120
        key = (255, 0, 255)
        s = pygame.Surface((w, h))
        s.fill(key)
        tw = rng.randint(30, 44)
        x0 = (w - tw) // 2
        pygame.draw.rect(s, p["trunk"], (x0, 0, tw, h))
        pygame.draw.rect(s, p["trunk_hi"], (x0 + 3, 0, 5, h))
        for _ in range(7):
            y = rng.randint(60, h - 20)
            pygame.draw.line(s, _mul(p["trunk"], 0.7), (x0 + rng.randint(6, tw - 6), y), (x0 + rng.randint(6, tw - 6), y + rng.randint(16, 40)), 2)
        pygame.draw.polygon(s, p["trunk"], [(x0 - 14, h), (x0 + 6, h - 90), (x0 + tw - 6, h - 90), (x0 + tw + 14, h)])
        s = s.convert()
        s.set_colorkey(key, pygame.RLEACCEL)  # hard-edged shapes: a colour key blits much faster than per-pixel alpha
        return s

    def _make_shafts(self):
        """Soft light beams; blitted with their own per-pixel alpha (cheaper than animating surface alpha)."""
        shafts = []
        for w, skew, alpha in ((150, 150, 44), (90, 170, 36), (200, 120, 28)):
            s = pygame.Surface((w + skew, 560), pygame.SRCALPHA)
            for y in range(0, 560, 6):
                k = y / 560
                a = int(alpha * (1 - k * 0.8))
                x0 = skew * k
                pygame.draw.rect(s, (255, 248, 200, a), (x0, y, w * (0.6 + 0.4 * k), 6))
            shafts.append(s.convert_alpha())
        return shafts

    def _fg_vine(self, rng):
        p = self.p
        h = rng.randint(180, 320)
        s = pygame.Surface((46, h), pygame.SRCALPHA)
        x = 23
        col = _mul(p["vine"], 0.75)
        for y in range(0, h, 4):
            x = 23 + 6 * math.sin(y / 30.0 + rng.random() * 0.02)
            pygame.draw.circle(s, col, (x, y), 3)
        for y in range(30, h - 10, 38):
            x = 23 + 6 * math.sin(y / 30.0)
            side = 1 if (y // 38) % 2 == 0 else -1
            pygame.draw.polygon(s, _mul(p["leaf"], 0.8), [(x, y), (x + side * 15, y - 8), (x + side * 17, y + 2), (x + side * 8, y + 7)])
        return s

    # -- drawing
    def draw_back(self, surf, cam_x, cam_y, t, cam_max_y=0):
        drop = max(0.0, cam_max_y - cam_y)
        far_y = 300 + int(drop * 0.05)
        mid_y = 400 + int(drop * 0.1) - (0 if not self.night else 40)
        far_h, mid_h = self.far.get_height(), self.mid.get_height()
        # Everything below the far ridge is overpainted, so the sky only needs the rows above it.
        sky_h = min(HEIGHT, far_y + far_h)
        surf.blit(self.sky, (0, 0), (0, 0, WIDTH, sky_h))
        # far ridges, then a flat fill down to where the mid layer's own fill takes over
        self._tile_x(surf, self.far, -int(cam_x * 0.06) % self.far.get_width(), far_y)
        surf.fill(self.p["far"], (0, far_y + far_h - 1, WIDTH, max(0, mid_y + mid_h - (far_y + far_h) + 1)))
        # mid trees or the aqueduct
        self._tile_x(surf, self.mid, -int(cam_x * 0.14) % self.mid.get_width(), mid_y)
        surf.fill(self.p["mid"], (0, mid_y + mid_h - 1, WIDTH, HEIGHT))
        # light shafts or fireflies sit between the far and near layers
        if self.shafts:
            for i, s in enumerate(self.shafts):
                x = (200 + i * 380 - int(cam_x * 0.1) + int(30 * math.sin(t * 0.25 + i))) % (WIDTH + 400) - 200
                surf.blit(s, (x, 0))
        # near trunks
        for i, sx in enumerate(self.trunk_x):
            x = (sx - int(cam_x * 0.38)) % 2600 - 140
            if -80 < x < WIDTH + 20:
                surf.blit(self.trunks[i % len(self.trunks)], (x, int(drop * 0.2) - 80))
        cx = -int(cam_x * 0.22) % self.near_lines.get_width()
        self._tile_x(surf, self.near_lines, cx, -80 - int(cam_y * 0.04))
        if self.flies:
            for fx, fy, ph, sp in self.flies:
                x = (fx - cam_x * 0.5 + 60 * math.sin(t * sp + ph)) % (WIDTH + 80) - 40
                y = 200 + (fy + 40 * math.sin(t * sp * 0.8 + ph * 2)) % 460 + drop * 0.1
                a = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 2.2 * sp + ph * 3))
                g = draw.glow_surface(9, self.p["glow"], round(a * 6) / 6)  # few levels so the sprite stays cached
                surf.blit(g, (x - g.get_width() // 2, y - g.get_height() // 2), special_flags=pygame.BLEND_ADD)

    @staticmethod
    def _tile_x(surf, strip, x, y):
        w = strip.get_width()
        surf.blit(strip, (x - w, y))
        if x < WIDTH:
            surf.blit(strip, (x, y))

    def draw_front(self, surf, cam_x, t):
        for i, sx in enumerate(self.vine_x):
            x = (sx - int(cam_x * 1.3)) % 2000 - 120
            if -60 < x < WIDTH + 20:
                v = self.vines[i % len(self.vines)]
                surf.blit(v, (x + int(3 * math.sin(t * 0.8 + i)), -40))
