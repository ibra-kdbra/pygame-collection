"""Tile vocabulary, themes and the tile drawer for Rebound.

Tiles are drawn once per (theme, shape) at 3x size and smoothed down, so
edges stay crisp and corners round off where a block meets open air. The
drawer only looks at neighbours through ``tm.kind_at`` so palette previews
(which use a lone stand-in map) work unchanged.
"""

from __future__ import annotations

import random

import pygame

from ...core.tilemap import HAZARD, PLATFORM, SOLID, WATER

TILE = 40

T_GRASS, T_STONE, T_LEDGE, T_SPIKE, T_WATER = 1, 2, 3, 4, 5
TILE_IDS = (T_GRASS, T_STONE, T_LEDGE, T_SPIKE, T_WATER)
KINDS = {T_GRASS: SOLID, T_STONE: SOLID, T_LEDGE: PLATFORM, T_SPIKE: HAZARD, T_WATER: WATER}

ENTITY_TYPES = ("start", "exit", "ring", "gem", "checkpoint", "spring", "mine", "mine_v")

# ASCII legend used by levels.py
LEGEND = {"#": T_GRASS, "%": T_STONE, "=": T_LEDGE, "^": T_SPIKE, "~": T_WATER}
ENTITY_CHARS = {"P": "start", "E": "exit", "o": "ring", "*": "gem", "F": "checkpoint", "u": "spring",
                "m": "mine", "v": "mine_v"}

THEMES = {
    "meadow": dict(
        sky=((70, 156, 236), (186, 228, 246)), layers=((118, 178, 214), (92, 186, 142), (56, 152, 112)),
        dirt=(150, 100, 66), grass=(104, 208, 82), stone=(126, 138, 172), wood=(190, 132, 78),
        water=(60, 150, 230), outline=(34, 28, 46), deco="clouds", accent=(104, 208, 82)),
    "dusk": dict(
        sky=((58, 38, 108), (252, 142, 118)), layers=((126, 72, 142), (96, 52, 122), (66, 38, 98)),
        dirt=(120, 70, 92), grass=(244, 164, 70), stone=(118, 104, 156), wood=(200, 122, 90),
        water=(110, 120, 240), outline=(30, 18, 44), deco="clouds", accent=(244, 164, 70)),
    "night": dict(
        sky=((8, 10, 34), (44, 48, 104)), layers=((30, 40, 92), (24, 30, 74), (18, 22, 58)),
        dirt=(62, 68, 124), grass=(64, 224, 184), stone=(94, 106, 160), wood=(150, 112, 120),
        water=(60, 110, 230), outline=(6, 8, 24), deco="stars", accent=(64, 224, 184)),
    "cave": dict(
        sky=((22, 16, 36), (62, 42, 68)), layers=((52, 36, 70), (40, 28, 56), (30, 20, 44)),
        dirt=(96, 68, 64), grass=(110, 176, 96), stone=(118, 108, 130), wood=(172, 120, 84),
        water=(70, 130, 200), outline=(14, 8, 22), deco="motes", accent=(255, 190, 90)),
    "lagoon": dict(
        sky=((16, 98, 142), (116, 212, 206)), layers=((34, 132, 156), (28, 112, 136), (22, 92, 116)),
        dirt=(208, 172, 112), grass=(70, 206, 152), stone=(102, 152, 174), wood=(196, 136, 90),
        water=(40, 130, 220), outline=(10, 40, 60), deco="bubbles", accent=(70, 206, 152)),
}
THEME_ORDER = ("meadow", "dusk", "night", "cave", "lagoon")

# Flat colours for slot cards and level cards
MINIMAP_COLORS = {T_GRASS: (104, 208, 82), T_STONE: (126, 138, 172), T_LEDGE: (210, 150, 90),
                  T_SPIKE: (255, 82, 98), T_WATER: (70, 150, 240)}
MINIMAP_ENTITIES = {"start": (255, 255, 255), "exit": (60, 226, 156), "ring": (255, 202, 76),
                    "gem": (82, 214, 255), "checkpoint": (255, 88, 170), "spring": (255, 146, 66),
                    "mine": (255, 82, 98), "mine_v": (255, 82, 98)}


def theme_of(name):
    return THEMES.get(name, THEMES["meadow"])


def _shade(c, f):
    if f <= 1:
        return tuple(max(0, int(v * f)) for v in c[:3])
    f -= 1
    return tuple(min(255, int(v + (255 - v) * f)) for v in c[:3])


# --------------------------------------------------------------------------- neighbour helpers


def spike_dir(tm, c, r) -> int:
    """0 up, 1 right, 2 down, 3 left: spikes point away from the block they sit on."""
    if tm.kind_at(c, r + 1) == SOLID:
        return 0
    if tm.kind_at(c, r - 1) == SOLID:
        return 2
    if tm.kind_at(c - 1, r) == SOLID:
        return 1
    if tm.kind_at(c + 1, r) == SOLID:
        return 3
    return 0


# danger zone inside the cell (x, y, w, h) for each direction; smaller than the art so hits feel fair
SPIKE_ZONES = ((9, 18, 22, 22), (0, 9, 22, 22), (9, 0, 22, 22), (18, 9, 22, 22))


# --------------------------------------------------------------------------- sprite builders

_SPRITES: dict = {}
S3 = 3


def _solid_sprite(theme: str, tile_id: int, mask: int, diag: int, seed: int) -> pygame.Surface:
    pal = theme_of(theme)
    S = S3
    N = TILE * S
    s = pygame.Surface((N, N), pygame.SRCALPHA)
    up, right, down, left = bool(mask & 1), bool(mask & 2), bool(mask & 4), bool(mask & 8)
    outline = pal["outline"]
    grass = tile_id == T_GRASS
    base = pal["dirt"] if grass else pal["stone"]
    dark = _shade(base, 0.78)
    light = _shade(base, 1.18)
    R = 10 * S
    OFF = 2 * S + 1
    tl = R if (not up and not left) else 0
    tr = R if (not up and not right) else 0
    bl = R if (not down and not left) else 0
    br = R if (not down and not right) else 0
    pygame.draw.rect(s, outline, (0, 0, N, N), border_top_left_radius=tl, border_top_right_radius=tr,
                     border_bottom_left_radius=bl, border_bottom_right_radius=br)
    x0 = 0 if left else OFF
    y0 = 0 if up else OFF
    x1 = N if right else N - OFF
    y1 = N if down else N - OFF
    body = pygame.Rect(x0, y0, x1 - x0, y1 - y0)
    ir = max(0, R - OFF)
    pygame.draw.rect(s, base, body, border_top_left_radius=ir if tl else 0, border_top_right_radius=ir if tr else 0,
                     border_bottom_left_radius=ir if bl else 0, border_bottom_right_radius=ir if br else 0)
    layer = pygame.Surface((N, N), pygame.SRCALPHA)
    rnd = random.Random(seed * 7919 + tile_id)
    if grass:
        # soft vertical shading, then pebbles and roots
        for i in range(0, N, 6):
            t = i / N
            layer.fill((0, 0, 0, int(34 * t)), (0, i, N, 6))
        for _ in range(7):
            x = rnd.randint(10 * S, 30 * S)
            y = rnd.randint(16 * S, 34 * S)
            rr = rnd.choice((2, 3, 4)) * S // 2 + 1
            pygame.draw.circle(layer, (*dark, 200), (x, y), rr)
            pygame.draw.circle(layer, (*light, 150), (x - 1, y - 2), max(1, rr // 2))
    else:
        top_course = rnd.random() < 0.5
        mortar = (*_shade(base, 0.6), 200)
        yy = 20 * S
        pygame.draw.line(layer, mortar, (0, yy), (N, yy), S + 1)
        for k, (ya, yb) in enumerate(((0, yy), (yy, N))):
            xs = (20 * S,) if (k == 0) == top_course else (10 * S, 30 * S)
            for x in xs:
                pygame.draw.line(layer, mortar, (x, ya), (x, yb), S + 1)
        # bevel: lit top-left, shaded bottom-right of each brick
        for ya, yb in ((0, yy), (yy, N)):
            layer.fill((*light, 90), (0, ya + S, N, S + 1))
            layer.fill((*_shade(base, 0.55), 70), (0, yb - S - 1, N, S + 1))
        for _ in range(4):
            x, y = rnd.randint(6 * S, 34 * S), rnd.randint(6 * S, 34 * S)
            pygame.draw.circle(layer, (*dark, 120), (x, y), S)
    # clip texture to the body shape
    mask_s = pygame.Surface((N, N), pygame.SRCALPHA)
    pygame.draw.rect(mask_s, (255, 255, 255, 255), body, border_top_left_radius=ir if tl else 0,
                     border_top_right_radius=ir if tr else 0, border_bottom_left_radius=ir if bl else 0,
                     border_bottom_right_radius=ir if br else 0)
    layer.blit(mask_s, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    s.blit(layer, (0, 0))
    # inner highlight on open top/left, shade on open bottom/right
    hl = pygame.Surface((N, N), pygame.SRCALPHA)
    if not up and not grass:
        hl.fill((*_shade(base, 1.45), 200), (x0 + (ir if tl else 0), y0, (x1 - x0) - (ir if tl else 0) - (ir if tr else 0), 2 * S))
    if not left:
        hl.fill((255, 255, 255, 34), (x0, y0 + (ir if tl else 0), S + 1, (y1 - y0) - (ir if tl else 0) - (ir if bl else 0)))
    if not down:
        hl.fill((0, 0, 0, 60), (x0 + (ir if bl else 0), y1 - 3 * S, (x1 - x0) - (ir if bl else 0) - (ir if br else 0), 3 * S))
    hl.blit(mask_s, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    s.blit(hl, (0, 0))
    if grass and not up:
        _grass_cap(s, pal, body, tl, tr, ir, left, right, S)
    # inner corners: a neighbour on both sides but empty diagonal leaves a small notch of outline
    notch = OFF
    if up and left and not diag & 1:
        s.fill(outline, (0, 0, notch, notch))
    if up and right and not diag & 2:
        s.fill(outline, (N - notch, 0, notch, notch))
    if down and right and not diag & 4:
        s.fill(outline, (N - notch, N - notch, notch, notch))
    if down and left and not diag & 8:
        s.fill(outline, (0, N - notch, notch, notch))
    return pygame.transform.smoothscale(s, (TILE, TILE))


def _grass_cap(s, pal, body, tl, tr, ir, left, right, S):
    g = pal["grass"]
    g_dark = _shade(g, 0.7)
    g_light = _shade(g, 1.35)
    H = 11 * S
    cap = pygame.Surface(s.get_size(), pygame.SRCALPHA)
    xa, xb = body.x, body.right
    # darker scallops first so the lit cap overlaps them, giving a hanging-turf edge
    for k in range(4):
        cx = (k * 10 + 5) * S
        pygame.draw.circle(cap, g_dark, (cx, body.y + H), 6 * S - 1)
    cap.fill(g_dark, (xa, body.y, xb - xa, H))
    for k in range(4):
        cx = (k * 10 + 5) * S
        pygame.draw.circle(cap, g, (cx, body.y + H - 2 * S), 6 * S - 2)
    cap.fill(g, (xa, body.y, xb - xa, H - 2 * S))
    cap.fill(g_light, (xa + (ir if tl else 0), body.y, (xb - xa) - (ir if tl else 0) - (ir if tr else 0), 2 * S))
    # tiny blades along the top
    for k in range(0, 40, 8):
        pygame.draw.circle(cap, g_light, (k * S + 4 * S, body.y + 3 * S), S)
    # clip to the tile's rounded top corners
    clip = pygame.Surface(s.get_size(), pygame.SRCALPHA)
    clip_rect = pygame.Rect(xa if left else xa, body.y, xb - xa, H + 8 * S)
    pygame.draw.rect(clip, (255, 255, 255, 255), clip_rect, border_top_left_radius=ir if tl else 0,
                     border_top_right_radius=ir if tr else 0)
    # leave the outline at the sides where the block ends in open air
    cap.blit(clip, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    s.blit(cap, (0, 0))


def _ledge_sprite(theme: str, mask: int, seed: int) -> pygame.Surface:
    pal = theme_of(theme)
    S = S3
    W = TILE * S
    s = pygame.Surface((W, W), pygame.SRCALPHA)
    wood = pal["wood"]
    outline = pal["outline"]
    left, right = bool(mask & 8), bool(mask & 2)
    h = 13 * S
    rect = pygame.Rect(0 if left else 1, 0, W + (0 if left else -1) - (0 if right else 1) + (1 if left else 0), h)
    rad = 6 * S
    pygame.draw.rect(s, outline, rect, border_top_left_radius=0 if left else rad,
                     border_bottom_left_radius=0 if left else rad,
                     border_top_right_radius=0 if right else rad, border_bottom_right_radius=0 if right else rad)
    inner = rect.inflate(-4 * S if not (left or right) else 0, -4 * S)
    inner.x = rect.x + (0 if left else 2 * S)
    inner.w = rect.w - (0 if left else 2 * S) - (0 if right else 2 * S)
    pygame.draw.rect(s, wood, inner, border_radius=3 * S)
    s.fill(_shade(wood, 1.3), (inner.x + 2 * S, inner.y, inner.w - 4 * S, 2 * S))
    s.fill(_shade(wood, 0.72), (inner.x + 2 * S, inner.bottom - 2 * S, inner.w - 4 * S, 2 * S))
    # grain and plank seam every 20px so neighbours line up
    rnd = random.Random(seed)
    for x in (0, 20 * S):
        s.fill(_shade(wood, 0.6), (x + (seed % 2) * 10 * S % W, inner.y + S, S, inner.h - 2 * S))
    for _ in range(3):
        x = rnd.randint(4 * S, 36 * S)
        pygame.draw.line(s, (*_shade(wood, 0.8), 255), (x, inner.y + 5 * S), (x + 6 * S, inner.y + 5 * S), S)
    if not left:
        pygame.draw.circle(s, _shade(wood, 0.55), (inner.x + 5 * S, inner.centery), S + 1)
    if not right:
        pygame.draw.circle(s, _shade(wood, 0.55), (inner.right - 5 * S, inner.centery), S + 1)
    return pygame.transform.smoothscale(s, (TILE, TILE))


def _spike_sprite(theme: str, direction: int) -> pygame.Surface:
    pal = theme_of(theme)
    S = S3
    N = TILE * S
    s = pygame.Surface((N, N), pygame.SRCALPHA)
    outline = pal["outline"]
    metal = (178, 188, 210)
    plate = (84, 92, 120)
    s.fill(outline, (0, N - 8 * S, N, 8 * S))
    s.fill(plate, (S, N - 7 * S, N - 2 * S, 5 * S))
    s.fill((130, 140, 170), (S, N - 7 * S, N - 2 * S, S))
    for cx in (8, 20, 32):
        x = cx * S
        base_y = N - 7 * S
        tip_y = 11 * S
        w = 7 * S
        pygame.draw.polygon(s, outline, [(x - w - S, base_y), (x, tip_y - 2 * S), (x + w + S, base_y)])
        pygame.draw.polygon(s, metal, [(x - w + S // 2, base_y), (x, tip_y), (x, base_y)])
        pygame.draw.polygon(s, _shade(metal, 0.62), [(x + w - S // 2, base_y), (x, tip_y), (x, base_y)])
        pygame.draw.polygon(s, (255, 96, 96), [(x - 2 * S, tip_y + 7 * S), (x, tip_y), (x + 2 * S, tip_y + 7 * S)])
    s = pygame.transform.smoothscale(s, (TILE, TILE))
    return pygame.transform.rotate(s, (0, -90, 180, 90)[direction])


def _water_sprite(theme: str, surface: bool) -> pygame.Surface:
    pal = theme_of(theme)
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    w = pal["water"]
    s.fill((*w, 110))
    if surface:
        s.fill((*_shade(w, 1.6), 200), (0, 0, TILE, 4))
        s.fill((*_shade(w, 1.3), 140), (0, 4, TILE, 3))
    return s


def get_sprite(key, factory):
    spr = _SPRITES.get(key)
    if spr is None:
        spr = _SPRITES[key] = factory()
    return spr


def make_drawer(theme: str, live_water: bool):
    """Return the ``TileMap`` drawer. With ``live_water`` the game paints water itself each frame."""

    def drawer(surf, tile_id, rect, c, r, tm):
        if tile_id in (T_GRASS, T_STONE):
            def same(cc, rr):
                return tm.kind_at(cc, rr) == SOLID
            mask = tm.neighbours_mask(c, r, same)
            diag = ((1 if same(c - 1, r - 1) else 0) | (2 if same(c + 1, r - 1) else 0)
                    | (4 if same(c + 1, r + 1) else 0) | (8 if same(c - 1, r + 1) else 0))
            seed = (c * 7 + r * 13) % 4
            spr = get_sprite(("solid", theme, tile_id, mask, diag, seed),
                             lambda: _solid_sprite(theme, tile_id, mask, diag, seed))
            surf.blit(spr, rect.topleft)
        elif tile_id == T_LEDGE:
            def same_l(cc, rr):
                return tm.kind_at(cc, rr) == PLATFORM
            mask = tm.neighbours_mask(c, r, same_l)
            spr = get_sprite(("ledge", theme, mask & 10), lambda: _ledge_sprite(theme, mask, 0))
            surf.blit(spr, rect.topleft)
        elif tile_id == T_SPIKE:
            d = spike_dir(tm, c, r)
            spr = get_sprite(("spike", theme, d), lambda: _spike_sprite(theme, d))
            surf.blit(spr, rect.topleft)
        elif tile_id == T_WATER and not live_water:
            top = tm.kind_at(c, r - 1) != WATER
            spr = get_sprite(("water", theme, top), lambda: _water_sprite(theme, top))
            surf.blit(spr, rect.topleft)

    return drawer


def tile_icon(theme: str, tile_id: int, size: int) -> pygame.Surface:
    """Standalone tile picture for palettes."""
    def make():
        s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        iso = _Iso()
        make_drawer(theme, False)(s, tile_id, s.get_rect(), 0, 0, iso)
        if size != TILE:
            s = pygame.transform.smoothscale(s, (size, size))
        return s

    return get_sprite(("tile-icon", theme, tile_id, size), make)


class _Iso:
    """A lone tile with no neighbours."""

    def kind_at(self, c, r):
        return "empty"

    def neighbours_mask(self, c, r, same=None):
        return 0
