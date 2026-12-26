"""The painted surfaces of Skyline Stack: lit rooms, walls, paving, streets, clouds and the Earth at night.

Everything is painted when it is needed: there are no picture files. Nothing here uses OpenGL, so it can be painted on
another thread. Pictures are H x W x 4 uint8, top row first.

A unit is a little over five and a half metres: a floor of the tower is ``rules.SLAB_H`` tall.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import procedural, textures
from ...engine.kept import kept
from ...engine.painting import cloud, cloud_picture, colour, in_strips, mix, rgba, rough, step  # noqa: F401 - cloud: for the skies

F32 = np.float32
LOOKING = (-0.599, -0.531, 0.599)                    # how the player looks into a window: along the wall, down, and in
BAY = 1 / 3                                          # the width of one window of the tower
GLASS = 0.45                                         # and its height
ROOMS = (8, 8)                                       # rooms in the picture: across (each two windows wide) and down


# ---------------------------------------------------------------------------- the rooms behind the windows
def _box(o, d, lo, hi):
    """Where rays from ``o`` (its x, y and z, as arrays that broadcast) along ``d`` enter a box: how far, and through which of its
    sides (0-2 along x, y, z)."""
    a, b = zip(*(((F32(lo[k]) - o[k]) / d[k], (F32(hi[k]) - o[k]) / d[k]) for k in range(3)), strict=True)
    (nx, ny, nz), (fx, fy, fz) = (tuple(np.minimum(p, q) for p, q in zip(a, b, strict=True)), tuple(np.maximum(p, q) for p, q in zip(a, b, strict=True)))
    t0, t1 = np.maximum(np.maximum(nx, ny), nz), np.minimum(np.minimum(fx, fy), fz)
    return np.where((t0 < t1) & (t0 > 0), t0, F32(np.inf)), np.where(nx >= np.maximum(ny, nz), 0, np.where(ny >= nz, 1, 2))


WALLS = ((236, 222, 200), (206, 216, 222), (222, 204, 190), (198, 212, 196), (232, 214, 172), (214, 200, 220))
FLOORS = ((156, 112, 74), (190, 160, 122), (112, 88, 74), (170, 170, 176), (146, 92, 76))
CLOTH = ((196, 72, 60), (64, 104, 150), (222, 164, 66), (82, 132, 104), (150, 90, 140), (226, 220, 208), (60, 66, 84))
LIGHTS = ((1.0, 0.76, 0.48), (1.0, 0.76, 0.48), (1.0, 0.86, 0.66), (0.92, 0.96, 1.0), (1.0, 0.68, 0.38))


def _furniture(rng, kind: str, w: float, h: float, deep: float) -> list:
    """What stands in a room: (low corner, high corner, colour, glow)."""
    c = lambda: CLOTH[rng.integers(len(CLOTH))]  # noqa: E731
    out = []
    if kind == "living":
        x = rng.uniform(0.16, 0.24)
        out += [((x, 0, 0.3), (x + 0.3, 0.07, 0.42), c(), 0), ((x, 0.07, 0.38), (x + 0.3, 0.14, 0.42), c(), 0), ((x + 0.06, 0, 0.12), (x + 0.22, 0.045, 0.2), (120, 84, 56), 0),
                ((x + 0.36, 0, 0.36), (x + 0.42, 0.2, 0.42), (255, 226, 170), 1.6)]
    elif kind == "bed":
        out += [((0.1, 0, 0.2), (0.38, 0.06, 0.5), (240, 236, 228), 0), ((0.1, 0.06, 0.2), (0.38, 0.072, 0.4), c(), 0), ((0.44, 0, 0.42), (0.5, 0.09, 0.48), (120, 84, 56), 0), ((0.45, 0.09, 0.43), (0.49, 0.15, 0.47), (255, 220, 160), 1.8)]
    elif kind == "office":
        for x in (0.08, 0.36):
            out += [((x, 0.1, 0.14), (x + 0.2, 0.115, 0.26), (226, 224, 218), 0), ((x + 0.05, 0.12, 0.22), (x + 0.15, 0.18, 0.23), (150, 200, 255), 1.3), ((x + 0.06, 0, 0.3), (x + 0.13, 0.12, 0.36), (52, 58, 72), 0)]
    elif kind == "library":
        out += [((0.02, 0, 0.44), (w - 0.02, 0.36, 0.5), (124, 84, 58), 0)]
        out += [((x, y, 0.42), (x + 0.03, y + 0.07, 0.44), c(), 0) for y in (0.03, 0.13, 0.23) for x in np.arange(0.05, w - 0.06, 0.042)]
        out += [((0.22, 0, 0.16), (0.36, 0.09, 0.26), c(), 0)]
    elif kind == "garden":
        out += [((x, 0, z), (x + 0.07, 0.06, z + 0.07), (190, 120, 86), 0) for x, z in ((0.08, 0.1), (0.3, 0.3), (0.5, 0.12))]
        out += [((x - 0.03, 0.06, z - 0.03), (x + 0.1, rng.uniform(0.16, 0.3), z + 0.1), (70, 140, 66), 0) for x, z in ((0.08, 0.1), (0.3, 0.3), (0.5, 0.12))]
    elif kind == "dining":
        out += [((0.16, 0.085, 0.16), (0.46, 0.1, 0.36), (168, 118, 78), 0), ((0.29, 0, 0.24), (0.33, 0.085, 0.28), (110, 78, 54), 0), ((0.28, 0.3, 0.23), (0.34, 0.34, 0.29), (255, 214, 140), 2.2)]
        out += [((x, 0, z), (x + 0.06, 0.075, z + 0.06), c(), 0) for x, z in ((0.2, 0.08), (0.36, 0.08), (0.2, 0.38), (0.36, 0.38))]
    if kind in ("living", "office", "library") and rng.random() < 0.55:          # somebody home
        x, z = rng.uniform(0.1, w - 0.16), rng.uniform(0.08, 0.3)
        out += [((x, 0, z), (x + 0.055, 0.17, z + 0.04), c(), 0), ((x + 0.01, 0.17, z), (x + 0.045, 0.215, z + 0.035), (196, 146, 116), 0)]
    return out


@kept
def rooms(seed: int = 0, bay_px: int = 64, high_px: int = 96, lit: float = 0.86, down: int = ROOMS[1]):
    """Rooms seen through the tower's windows, furnished and lit: (what the glass looks like, the light coming out).

    The game always looks at the tower from the same corner, so each room is drawn in true perspective for that one
    direction. The picture is for a wall whose right-hand end is the near one; the other wall shows it mirrored."""
    rng = np.random.default_rng(seed + 40)
    across = ROOMS[0]
    w, h, deep = 2 * BAY, GLASS, 0.56
    pw, ph = 2 * bay_px, high_px
    y, x = np.mgrid[0:ph, 0:pw].astype(F32)
    o = np.stack([(x + 0.5) / pw * w, (1 - (y + 0.5) / ph) * h, np.zeros_like(x)], axis=-1)
    d = np.asarray(LOOKING, F32)
    ray = (o[:1, :, 0], o[:, :1, 1], F32(0.0))
    light = np.zeros((down * ph, across * pw, 3), F32)
    kinds = ("living", "bed", "office", "library", "garden", "dining", "office", "living")
    for r in range(down):
        for q in range(across):
            on = rng.random() < lit
            t, side = np.full((ph, pw), np.inf, F32), np.zeros((ph, pw), int)
            for k, wall in ((0, 0.0), (1, 0.0), (2, deep)):                       # the wall at the side, the floor, the back
                far = (wall - o[..., k]) / d[k]
                near = far < t
                t, side = np.where(near, far, t), np.where(near, k, side)
            paint, boards = colour(WALLS[rng.integers(len(WALLS))]), colour(FLOORS[rng.integers(len(FLOORS))])
            p = o + d * t[..., None]
            c = np.where((side == 1)[..., None], boards * (0.9 + 0.1 * np.sign(np.sin(p[..., :1] * 150))), paint)
            if rng.random() < 0.6:                                               # a rug
                on_rug = (side == 1) & (np.abs(p[..., 0] - w * 0.45) < 0.19) & (np.abs(p[..., 2] - 0.24) < 0.13)
                c = np.where(on_rug[..., None], colour(CLOTH[rng.integers(len(CLOTH))]), c)
            glow = np.zeros((ph, pw), F32)
            for lo, hi, tone, g in _furniture(rng, kinds[rng.integers(len(kinds))], w, h, deep):
                far, s = _box(ray, d, lo, hi)
                near = far < t
                t, side = np.where(near, far, t), np.where(near, s, side)
                c = np.where(near[..., None], colour(tone), c)
                glow = np.where(near, g, glow)
            p = o + d * t[..., None]
            lamp = np.array((w * rng.uniform(0.35, 0.65), h * 0.92, deep * 0.45), F32)
            to = lamp - p
            far = np.linalg.norm(to, axis=-1)
            n = np.zeros((ph, pw, 3), F32)
            np.put_along_axis(n, side[..., None], -np.sign(d)[side][..., None], axis=-1)
            falls = np.clip((n * to).sum(axis=-1) / far, 0, 1)
            shade = 0.3 + 1.05 * falls / (1 + (far / 0.34) ** 2) + 0.12 * (side == 1)
            tint = np.asarray(LIGHTS[rng.integers(len(LIGHTS))], F32)
            power = rng.uniform(0.75, 1.25) if on else rng.uniform(0.09, 0.17)
            room = c * shade[..., None] * tint * power + c * glow[..., None] * tint * (1.0 if on else 0.0)
            if on and rng.random() < 0.3:                                       # curtains, half drawn
                edge = w * rng.uniform(0.2, 0.5)
                folds = 0.72 + 0.28 * np.sin(o[..., 0] * 120)
                drawn = o[..., 0] < edge if rng.random() < 0.5 else o[..., 0] > w - edge
                room = np.where(drawn[..., None], colour(CLOTH[rng.integers(len(CLOTH))]) * tint * folds[..., None] * 0.62 * power, room)
            elif rng.random() < 0.22:                                           # a blind, part way down
                low = h * rng.uniform(0.45, 0.75)
                slats = 0.5 + 0.5 * np.sign(np.sin(o[..., 1] * 210))
                room = np.where((o[..., 1] > low)[..., None], tint * (0.16 + 0.42 * slats[..., None]) * power, room)
            light[r * ph:(r + 1) * ph, q * pw:(q + 1) * pw] = room
    base = np.full(light.shape, 1.0, F32) * colour((66, 82, 108))
    return rgba(base), rgba(np.clip(light, 0, 1) ** 0.85)


@kept
def opened(seed: int = 3, px: int = 96):
    """What a cut shows: rooms sliced open between their floor and their ceiling. Four units of it, and one floor high.
    (colour, light)"""
    wide = int(4 * px / 0.62) * 1
    high = px
    _glass, light = rooms(seed + 7, bay_px=round(wide / 12), high_px=round(px * 0.73), lit=1.0, down=1)
    row = light[: round(px * 0.73), :, :3].astype(F32) / 255
    reps = math.ceil(wide / row.shape[1])
    row = np.tile(row, (1, reps, 1))[:, :wide]
    grit = rough(wide, high, 40, 3, seed)
    con = colour((178, 172, 164)) * (0.75 + 0.35 * grit[..., None])
    rgb, glow = con.copy(), np.zeros((high, wide, 3), F32)
    top = round(px * 0.18)
    rgb[top:top + row.shape[0]] = colour((70, 62, 54))
    glow[top:top + row.shape[0]] = row
    x = np.arange(wide) / wide * 4
    wall = np.abs((x / (2 * BAY) + 0.5) % 1 - 0.5) * 2 * BAY < 0.018           # the walls between the rooms, cut through
    rgb[top:top + row.shape[0]][:, wall] = colour((206, 200, 190))
    glow[:, wall] = 0
    y = np.arange(high)[:, None]
    for level in (round(px * 0.09), round(px * 0.955)):                        # the ends of the steel in the concrete
        dot = (((x * 9) % 1 - 0.5) / 9 * px / 0.62) ** 2 + (y - level) ** 2 < 2.6
        rgb[dot] = colour((72, 58, 52))
    return rgba(rgb), rgba(glow)


@kept
def deck(size: int = 512):
    """The roof of a floor, as light and dark: its colour comes from the floor. Two units across. (colour, normals)"""
    tiles, height = procedural.stone_tiles(size, size, 6, 0.045, (214, 214, 214), 11)
    grain = procedural.fbm(size, size, 70, 2, 0.6, 12)
    k = tiles[..., :3].astype(F32) / 255
    return rgba(np.clip(0.42 + 0.62 * k + 0.08 * (grain[..., None] - 0.5), 0, 1)), textures.normal_map_from_height(height + 0.12 * grain, 2.0)


# ---------------------------------------------------------------------------- the city
STYLES = ("brick", "glass", "stone", "bands")
_WALL = {"brick": (118, 74, 60), "glass": (44, 60, 78), "stone": (150, 138, 122), "bands": (120, 122, 126)}


@kept
def facade(style: str, seed: int = 0, cell: int = 64):
    """The wall of a city building: eight windows across and eight floors up, repeating. (colour, light, roughness)"""
    rng = np.random.default_rng(seed + 70 + STYLES.index(style))
    n = 8
    size = n * cell
    y, x = np.mgrid[0:size, 0:size]
    u, v = (x % cell) / cell, (y % cell) / cell
    edge = {"brick": (0.24, 0.2, 0.2), "glass": (0.035, 0.05, 0.16), "stone": (0.3, 0.14, 0.12), "bands": (0.0, 0.3, 0.16)}[style]
    pane = (u > edge[0]) & (u < 1 - edge[0]) & (v > edge[1]) & (v < 1 - edge[2])
    if style in ("brick", "stone"):
        pane &= np.abs(u - 0.5) > 0.02
    grit = procedural.fbm(size, size, 24, 4, 0.6, seed + 5)
    wall = colour(_WALL[style]) * (0.72 + 0.5 * grit[..., None])
    if style == "brick":
        row = (y / 4).astype(int)
        joint = (y % 4 == 0) | ((x + (row % 2) * 5) % 10 == 0)
        wall = wall * np.where(joint, 0.72, 1.0)[..., None]
    sill = (np.abs(v - (1 - edge[2]) - 0.03) < 0.03) & (u > edge[0] - 0.05) & (u < 1.05 - edge[0])
    wall = np.where(sill[..., None], np.clip(wall * 1.4 + 0.05, 0, 1), wall)
    glass = colour((22, 30, 44))
    rgb = np.where(pane[..., None], glass, wall)
    light = np.zeros((size, size, 3), F32)
    warm = np.array([(1.0, 0.72, 0.42), (1.0, 0.8, 0.55), (1.0, 0.62, 0.32), (0.8, 0.9, 1.0), (0.6, 0.78, 1.0)], F32)
    busy = {"brick": 0.42, "glass": 0.5, "stone": 0.36, "bands": 0.46}[style]
    for r in range(n):
        whole = style in ("glass", "bands") and rng.random() < 0.28                     # a floor of offices, all on or all off
        on_floor = rng.random() < 0.6
        for q in range(n):
            if (on_floor if whole else rng.random() < busy):
                tint = warm[3 if whole and style == "glass" else rng.choice(5, p=(0.36, 0.28, 0.2, 0.11, 0.05))]
                at = (slice(r * cell, (r + 1) * cell), slice(q * cell, (q + 1) * cell))
                inside = 0.35 + 0.65 * np.clip(1.2 - v[at] * 1.1, 0, 1)
                inside = inside * (0.75 + 0.25 * (np.abs(u[at] - rng.uniform(0.3, 0.7)) > 0.1))
                light[at] = tint * (inside * rng.uniform(0.35, 1.0))[..., None]
    light *= pane[..., None]
    rough_ = np.where(pane, 0.12, 0.85)
    return rgba(rgb), rgba(light), _roughness(rough_)


PITCH = 18.0                                         # from one block of the city to the next
BLOCK = 7.0                                          # half of the ground between the streets


@kept
def street(size: int = 1536, seed: int = 0):
    """One block's ground with half of each street round it, seen from above: the middle of the picture is the middle of the
    block. (colour, light of the lamps, roughness: the ground is wet)"""
    grit, stain = procedural.fbm(size, size, 200, 2, 0.6, seed + 1), procedural.fbm(size, size, 9, 5, 0.55, seed + 2)
    at = (np.arange(size, dtype=F32) + 0.5) / size * PITCH - PITCH / 2
    paint_, yellow, kerb = colour((214, 214, 208)), colour((226, 176, 60)), colour((176, 172, 166))
    lamps = [(p, q) for k in range(-2, 3) for p, q in ((BLOCK - 0.25, k * 2.8), (-BLOCK + 0.25, k * 2.8), (k * 2.8, BLOCK - 0.25), (k * 2.8, -BLOCK + 0.25))]
    pools = []                                                                                       # each lamp's light is the same along x as along z
    for spread, tone in ((0.5, np.array((1.0, 0.66, 0.34), F32) * 0.55), (3.2, np.array((1.0, 0.56, 0.28), F32) * 0.16)):
        falls = lambda c, spread=spread: np.exp(-(at[:, None] - F32(c)) ** 2 / spread)  # noqa: E731
        pools.append((falls([q for _p, q in lamps]), falls([p for p, _q in lamps]).T, tone))

    def paint(y0: int, y1: int) -> tuple:
        x, z, dirt, damp = at[None], at[y0:y1, None], grit[y0:y1], stain[y0:y1]
        ax, az = np.abs(x), np.abs(z)
        out = np.maximum(ax, az)
        asphalt = colour((44, 46, 52)) * (0.7 + 0.45 * dirt + 0.3 * (damp - 0.5))[..., None]
        slab = ((np.abs((x * 2.2) % 1 - 0.5) > 0.47) | (np.abs((z * 2.2) % 1 - 0.5) > 0.47))
        walk = colour((132, 130, 128)) * (0.75 + 0.25 * dirt + 0.35 * (damp - 0.5) - 0.24 * slab)[..., None]
        rgb = np.where((out > BLOCK)[..., None], asphalt, walk)
        rgb[np.abs(out - BLOCK) < 0.035] = kerb
        road_x, road_z = (ax > BLOCK) & (az <= BLOCK), (az > BLOCK) & (ax <= BLOCK)
        worn = damp * 0.5 + dirt * 0.6 > 0.36
        for road, across, along in ((road_x, ax, z), (road_z, az, x)):
            road = road & worn
            rgb[road & (np.abs(across - (PITCH / 2 - 0.07)) < 0.022) & (np.abs(along) < BLOCK - 0.95)] = yellow
            rgb[road & (np.abs(across - 8.0) < 0.018) & ((along * 0.8) % 1 < 0.45) & (np.abs(along) < BLOCK - 1.0)] = paint_
            rgb[road & (np.abs(np.abs(along) - (BLOCK - 0.45)) < 0.26) & ((across * 3.6) % 1 < 0.5) & (across > BLOCK + 0.1)] = paint_
        light = sum((a[y0:y1] @ b)[..., None] * tone for a, b, tone in pools)                       # a lamp every few metres of kerb
        wet = step(0.42, 0.62, damp + 0.12 * dirt)
        rough_ = np.where(out > BLOCK, F32(0.5), F32(0.62)) * (1 - 0.78 * wet) + 0.05
        return rgba(rgb * (1 - 0.35 * wet[..., None])), rgba(light * (0.35 + rgb * 1.6)), _roughness(rough_)

    return in_strips(size, paint)


def _roughness(k) -> np.ndarray:
    """A picture of how rough a surface is, as the renderer reads it."""
    return rgba(np.stack([np.ones_like(k), k, np.zeros_like(k)], axis=-1))


SITE = 6.5                                           # half of the square the tower stands on, inside its pavement


@kept
def plaza(size: int = 2048, seed: int = 9):
    """The square the tower stands on: rings of paving that open out from its foot, wet from the rain.
    (colour, normals, roughness)"""
    grit, stain = procedural.fbm(size, size, 220, 2, 0.6, seed + 1), procedural.fbm(size, size, 6, 5, 0.55, seed + 2)
    at = ((np.arange(size, dtype=F32) + 0.5) / size * 2 - 1) * SITE
    height = np.empty((size, size), F32)

    def paint(y0: int, y1: int) -> tuple:
        x, z, dirt, damp = at[None], at[y0:y1, None], grit[y0:y1], stain[y0:y1]
        r = np.maximum(np.abs(x), np.abs(z))                                                        # square rings, like the tower
        along = np.where(np.abs(x) > np.abs(z), z, x)
        ring = np.floor(r / 0.5)
        joint = np.minimum((r / 0.5) % 1, 1 - (r / 0.5) % 1) * 0.5
        cut = ((along + ring * 0.37) / 0.8) % 1
        side = np.minimum(cut, 1 - cut) * 0.8
        gap = step(0.0, 0.02, np.minimum(joint, side))
        stone = np.floor((along + ring * 0.37) / 0.8)
        tone = (np.sin(ring * 12.9898 + stone * 78.233) * 43758.5453) % 1
        base = np.where((ring % 4 == 3)[..., None], colour((74, 78, 90)), colour((150, 146, 142)))
        k = (0.72 + 0.22 * tone + 0.16 * dirt + 0.26 * (damp - 0.5)) * (0.42 + 0.58 * gap)
        wet = step(0.45, 0.62, damp + 0.1 * dirt)
        height[y0:y1] = (gap * 0.5 + dirt * 0.1) * (1 - 0.8 * wet)
        return rgba(base * (k * (1 - 0.32 * wet))[..., None]), _roughness((0.5 - 0.1 * tone) * (1 - 0.86 * wet) + 0.04)

    colours, rough_ = in_strips(size, paint)
    return colours, textures.normal_map_from_height(height, 1.6), rough_


# ---------------------------------------------------------------------------- lights and far things
def glow(size: int = 128, tight: float = 5.0) -> np.ndarray:
    """A soft round light on black."""
    y, x = np.mgrid[0:size, 0:size].astype(F32)
    d = np.hypot(x - (size - 1) / 2, y - (size - 1) / 2) / (size / 2)
    return rgba(np.exp(-d * d * tight) * step(1.0, 0.7, d))


def beam(size: int = 128) -> np.ndarray:
    """The light a car throws on the road: bright at its lamps, fading ahead (towards the top of the picture)."""
    y, x = np.mgrid[0:size, 0:size].astype(F32) / size
    ahead = 1 - y
    wide = 0.08 + 0.36 * ahead
    return rgba(np.exp(-((x - 0.5) / wide) ** 2 * 2.2) * step(1.0, 0.25, ahead) * step(0.0, 0.06, ahead))


@kept
def earth(size: int = 1536, seed: int = 60):
    """The Earth at night from high above, with towns glowing along its coasts: (picture, how lit each point is, 0-1). The top
    of the picture is the far edge."""
    land = rough(size, size, 2.6, 6, seed + 1, gain=0.55)
    ground = step(0.43, 0.455, land)
    hills = rough(size, size, 26, 4, seed + 2, ridged=True)
    sea = mix(np.broadcast_to(colour((7, 18, 52)), (size, size, 3)), colour((22, 52, 108)), rough(size, size, 6, 3, seed + 3))
    soil = mix(np.broadcast_to(colour((18, 26, 40)), (size, size, 3)), colour((56, 64, 80)), hills * 0.8)
    rgb = mix(sea, soil, ground)
    shore = np.exp(-((land - 0.45) / 0.012) ** 2) * 0.12
    rgb = rgb + shore[..., None] * colour((60, 110, 150))
    crowd = step(0.5, 0.86, rough(size, size, 9, 4, seed + 6)) * ground * (0.35 + 0.65 * np.exp(-((land - 0.47) / 0.07) ** 2))
    fine = rough(size, size, 90, 2, seed + 7) ** 2
    rgb = rgb + (crowd * (0.12 + 1.1 * fine))[..., None] * colour((255, 170, 84)) * 0.8
    swirl = rough(size, size, 5, 6, seed + 8, gain=0.58)
    veil = step(0.52, 0.78, swirl) * 0.7
    rgb = mix(rgb, np.broadcast_to(colour((110, 132, 182)), rgb.shape) * (0.55 + 0.7 * step(0.5, 0.85, swirl))[..., None], veil)
    return rgba(np.clip(rgb, 0, 1)), crowd * (1 - veil * 0.9)


@kept
def limb(size=(1024, 256)) -> np.ndarray:
    """The air along the edge of the Earth: a thin bright line that thins out into black, warm at the left end where the day
    begins. The bottom of the picture lies on the edge."""
    w, h = size
    up = (1 - (np.arange(h, dtype=F32) + 0.5) / h)[:, None] * 4.0                                     # degrees above the edge
    x = ((np.arange(w, dtype=F32) + 0.5) / w)[None, :]
    day = np.exp(-(x / 0.42) ** 2)
    line = np.exp(-(up / 0.16) ** 2)[..., None] * (colour((150, 210, 255)) * (1 - day[..., None]) + colour((255, 214, 170)) * day[..., None])
    air = np.exp(-up / 0.55)[..., None] * (colour((30, 96, 230)) * (0.75 + 0.6 * day[..., None]) + colour((255, 120, 60)) * (day * np.exp(-up / 0.22))[..., None] * 0.9)
    green = np.exp(-((up - 1.5) / 0.2) ** 2)[..., None] * colour((60, 130, 80)) * 0.16
    return rgba(np.clip(line * (0.5 + 0.7 * day[..., None]) + air * 0.8 + green, 0, 1))
