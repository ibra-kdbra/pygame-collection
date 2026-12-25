"""Meshes, palettes and cached geometry for Tumble Block.

Static platforms are merged into a few meshes per bridge state, so a frame costs a handful of
``Renderer.add`` calls no matter how many tiles a level has.
"""

from __future__ import annotations

import math
import random

from ...core.tween import lerp_color
from ...gfx import three as T
from .rules import BRIDGE, FRAGILE, GOAL, HARD, SOFT, TELE

TH = 0.34          # tile thickness
SEAM = 0.035       # gap between neighbouring tile tops (shows the darker base as a seam)
Y_BASE = -0.03
Y_DECAL = 0.006

# name, tile tops (checker), side, seam/base, fragile, goal-tile, teleporter-tile, sky top, sky bottom, glow, accent
PALETTES = [
    dict(name="Meadow", top=((104, 204, 146), (92, 190, 134)), side=(54, 120, 92), seam=(34, 84, 66),
         frag=(226, 188, 130), tele=(150, 110, 230), sky=((22, 54, 100), (118, 196, 194)), glow=(150, 230, 200),
         accent=(96, 226, 160)),
    dict(name="Dusk", top=((172, 142, 228), (158, 128, 216)), side=(88, 66, 152), seam=(58, 44, 108),
         frag=(238, 192, 150), tele=(110, 200, 230), sky=((34, 18, 78), (232, 116, 140)), glow=(255, 160, 150),
         accent=(255, 128, 160)),
    dict(name="Frost", top=((178, 224, 246), (162, 210, 238)), side=(86, 128, 182), seam=(58, 92, 140),
         frag=(238, 202, 160), tele=(170, 120, 240), sky=((10, 24, 66), (96, 156, 214)), glow=(160, 210, 255),
         accent=(120, 214, 255)),
    dict(name="Neon", top=((90, 100, 176), (76, 86, 162)), side=(38, 42, 92), seam=(22, 24, 58),
         frag=(222, 150, 176), tele=(70, 220, 210), sky=((8, 6, 26), (74, 24, 100)), glow=(200, 90, 230),
         accent=(200, 120, 255)),
]
GROUP = [(255, 96, 150), (252, 212, 72), (110, 160, 255)]
CUBE_COL = [(86, 222, 255), (255, 150, 206)]
BLOCK_BODY = (255, 168, 64)
BLOCK_CAP = (255, 214, 124)
BLOCK_BAND = (226, 112, 44)
GOAL_RIM = (255, 214, 100)


class Builder:
    """Collects faces with explicitly oriented normals into one Mesh."""

    def __init__(self):
        self.v: list = []
        self.f: list = []
        self.c: list = []

    def quad(self, pts, color, normal=(0, 1, 0)):
        if T.dot(T._newell(pts), normal) < 0:
            pts = pts[::-1]
        b = len(self.v)
        self.v.extend(pts)
        self.f.append(tuple(range(b, b + len(pts))))
        self.c.append(color)

    def mesh(self):
        return T.Mesh(self.v, self.f, self.c, orient=None)


def _rect(cx, cz, hx, hz, y):
    return [(cx - hx, y, cz - hz), (cx + hx, y, cz - hz), (cx + hx, y, cz + hz), (cx - hx, y, cz + hz)]


def _ngon(cx, cz, r, y, n, rot=0.0):
    return [(cx + math.cos(rot + i * math.tau / n) * r, y, cz + math.sin(rot + i * math.tau / n) * r)
            for i in range(n)]


def _segment(b, p0, p1, w, y, color):
    dx, dz = p1[0] - p0[0], p1[1] - p0[1]
    ln = math.hypot(dx, dz) or 1.0
    nx, nz = -dz / ln * w / 2, dx / ln * w / 2
    b.quad([(p0[0] + nx, y, p0[1] + nz), (p1[0] + nx, y, p1[1] + nz), (p1[0] - nx, y, p1[1] - nz),
            (p0[0] - nx, y, p0[1] - nz)], color)


def _sides(b, cx, cz, color, neighbours=(True, True, True, True), hw=0.5):
    """Four side walls of a tile; ``neighbours`` flags (+z, -z, -x, +x) skip walls hidden by another tile."""
    y0, y1 = -TH, 0.0
    walls = (
        ((cx - hw, y0, cz + hw), (cx + hw, y0, cz + hw), (cx + hw, y1, cz + hw), (cx - hw, y1, cz + hw), (0, 0, 1)),
        ((cx - hw, y0, cz - hw), (cx + hw, y0, cz - hw), (cx + hw, y1, cz - hw), (cx - hw, y1, cz - hw), (0, 0, -1)),
        ((cx - hw, y0, cz - hw), (cx - hw, y0, cz + hw), (cx - hw, y1, cz + hw), (cx - hw, y1, cz - hw), (-1, 0, 0)),
        ((cx + hw, y0, cz - hw), (cx + hw, y0, cz + hw), (cx + hw, y1, cz + hw), (cx + hw, y1, cz - hw), (1, 0, 0)),
    )
    for have, w in zip(neighbours, walls, strict=True):
        if have:
            b.quad(list(w[:4]), color, w[4])


def tile_top_color(pal, kind, g, x, z):
    base = pal["top"][(x + z) % 2]
    if kind == FRAGILE:
        return pal["frag"]
    if kind == BRIDGE:
        return lerp_color(GROUP[g], base, 0.3)
    if kind == TELE:
        return pal["tele"]
    if kind == GOAL:
        return lerp_color(base, (255, 240, 200), 0.18)
    return base


def pips(b, cx, cz, n, color, y=Y_DECAL + 0.002, row_z=-0.34, spacing=0.17, size=0.055):
    for i in range(n):
        px = cx + (i - (n - 1) / 2) * spacing
        b.quad(_rect(px, cz + row_z, size, size, y), color)


def cracks(b, cx, cz, seed, color=(88, 60, 44)):
    rnd = random.Random(seed)
    x0, z0 = cx + rnd.uniform(-0.3, -0.1), cz + rnd.uniform(0.2, 0.4)
    pts = [(x0, z0)]
    for _ in range(3):
        pts.append((pts[-1][0] + rnd.uniform(0.1, 0.25), pts[-1][1] - rnd.uniform(0.15, 0.3)))
    for a, c in zip(pts, pts[1:], strict=False):
        _segment(b, a, c, 0.045, Y_DECAL, color)
    mid = pts[2]
    _segment(b, mid, (mid[0] - rnd.uniform(0.15, 0.3), mid[1] - rnd.uniform(0.05, 0.2)), 0.04, Y_DECAL, color)


def decor_for(b, level, pal, x, z, kind, g, cx, cz):
    """Flat painted details on top of a tile."""
    if kind == FRAGILE:
        cracks(b, cx, cz, x * 31 + z * 17)
        cracks(b, cx + 0.05, cz - 0.1, x * 13 + z * 7 + 5)
    elif kind == BRIDGE:
        col = GROUP[g]
        b.quad(_rect(cx, cz, 0.36, 0.36, Y_DECAL), lerp_color(col, (255, 255, 255), 0.25))
        b.quad(_rect(cx, cz, 0.3, 0.3, Y_DECAL + 0.002), lerp_color(col, pal["top"][0], 0.15))
        pips(b, cx, cz, g + 1, (255, 255, 255), row_z=0.0, spacing=0.17, size=0.06)
    elif kind == GOAL:
        b.quad(_ngon(cx, cz, 0.43, Y_DECAL, 12, math.pi / 12), GOAL_RIM)
        b.quad(_ngon(cx, cz, 0.36, Y_DECAL + 0.002, 12, math.pi / 12), (10, 8, 20))
        b.quad(_ngon(cx, cz, 0.24, Y_DECAL + 0.004, 12, math.pi / 12), (2, 2, 8))
    elif kind == TELE:
        b.quad(_ngon(cx, cz, 0.44, Y_DECAL, 4, 0.0), (240, 224, 255))
        b.quad(_ngon(cx, cz, 0.37, Y_DECAL + 0.002, 4, 0.0), pal["tele"])
        b.quad(_ngon(cx, cz, 0.26, Y_DECAL + 0.004, 4, 0.0), (40, 24, 96))
        b.quad(_ngon(cx, cz, 0.12, Y_DECAL + 0.006, 4, 0.0), (240, 224, 255))
    elif kind in (SOFT, HARD):
        pips(b, cx, cz, g + 1, (255, 255, 255), row_z=-0.38)


class Grid:
    """Where a level's cells are, round the middle of the whole grid: x to the right, z up the screen. Both windows use it."""

    def __init__(self, level):
        self.level = level
        self.ox = -level.width / 2.0
        self.oz = -level.height / 2.0
        xs = [c[0] for c in level.tiles]
        zs = [c[1] for c in level.tiles]
        self.cx = (min(xs) + max(xs) + 1) / 2.0 + self.ox
        self.cz = (min(zs) + max(zs) + 1) / 2.0 + self.oz
        self.radius = max(math.hypot(x + 0.5 + self.ox - self.cx, z + 0.5 + self.oz - self.cz)
                          for x, z in level.tiles) + 0.7

    def center(self, cell):
        return (cell[0] + 0.5 + self.ox, 0.0, cell[1] + 0.5 + self.oz)


class LevelView(Grid):
    """Everything the classic window's renderer needs for one level: merged platform meshes per bridge mask."""

    def __init__(self, level, index):
        super().__init__(level)
        self.index = index
        self.pal = PALETTES[level.world % len(PALETTES)]
        self._cache: dict = {}
        self._unit: dict = {}
        self.deco = self._make_deco()

    # ------------------------------------------------------------------ static platform
    def static(self, mask, broken=None):
        """(under, tops, decals) merged for a bridge mask; ``mask`` bits of animating groups are left out."""
        key = (mask, broken)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        lv, pal = self.level, self.pal
        under, top, dec = Builder(), Builder(), Builder()

        def present(c):
            return c != broken and lv.has_floor(c, mask)

        for (x, z), (kind, g) in lv.tiles.items():
            if not present((x, z)):
                continue
            cx, _, cz = self.center((x, z))
            under.quad(_rect(cx, cz, 0.5, 0.5, Y_BASE), pal["seam"])
            _sides(under, cx, cz, pal["side"], (not present((x, z + 1)), not present((x, z - 1)),
                                                not present((x - 1, z)), not present((x + 1, z))))
            top.quad(_rect(cx, cz, 0.5 - SEAM, 0.5 - SEAM, 0.0), tile_top_color(pal, kind, g, x, z))
            decor_for(dec, lv, pal, x, z, kind, g, cx, cz)
        for i, cell in enumerate(lv.cube_spawn):
            cx, _, cz = self.center(cell)
            col = CUBE_COL[i]
            for hx, hz, dx, dz in ((0.4, 0.03, 0, 0.37), (0.4, 0.03, 0, -0.37), (0.03, 0.4, 0.37, 0), (0.03, 0.4, -0.37, 0)):
                dec.quad(_rect(cx + dx, cz + dz, hx, hz, Y_DECAL + 0.003), col)
        out = (under.mesh(), top.mesh(), dec.mesh())
        self._cache[key] = out
        return out

    def unit_tile(self, g):
        """Unit bridge tile (under, top, decals) for slide animations."""
        hit = self._unit.get(g)
        if hit is None:
            pal = self.pal
            under, top, dec = Builder(), Builder(), Builder()
            under.quad(_rect(0, 0, 0.5, 0.5, Y_BASE), pal["seam"])
            _sides(under, 0, 0, pal["side"])
            top.quad(_rect(0, 0, 0.5 - SEAM, 0.5 - SEAM, 0.0), lerp_color(GROUP[g], pal["top"][0], 0.3))
            dec.quad(_rect(0, 0, 0.36, 0.36, Y_DECAL), lerp_color(GROUP[g], (255, 255, 255), 0.25))
            dec.quad(_rect(0, 0, 0.3, 0.3, Y_DECAL + 0.002), lerp_color(GROUP[g], pal["top"][0], 0.15))
            hit = self._unit[g] = (under.mesh(), top.mesh(), dec.mesh())
        return hit

    # ------------------------------------------------------------------ distant scenery
    def _make_deco(self):
        """A ring of small floating rocks under and around the platform; seeded so a level always looks the same."""
        rnd = random.Random(self.index * 7919 + 3)
        pal = self.pal
        items = []
        for _i in range(9):
            a = rnd.uniform(0, math.tau)
            r = self.radius + rnd.uniform(5.0, 12.0)
            s = rnd.uniform(0.6, 1.6)
            col = lerp_color(pal["side"], pal["seam"], rnd.random() * 0.6)
            rock = T.pyramid(1.0, 1.1, col, 5).transformed(rot=(0, math.pi, 0), pos=(0, 0.9, 0))
            top = T.pyramid(1.0, 0.25, lerp_color(pal["top"][0], pal["seam"], 0.35), 5).transformed(pos=(0, 0.9, 0))
            items.append((T.merge(rock, top), (self.cx + math.cos(a) * r, rnd.uniform(-7.5, -2.5),
                                              self.cz + math.sin(a) * r), s, rnd.uniform(0, 6), rnd.uniform(0.1, 0.4)))
        return items


# --------------------------------------------------------------------------- bodies


def body_mesh(length, body, cap, band, half=0.47):
    """Chamfered block of the given length with end caps and a darker belt; symmetrical so flips never show."""
    hl = length / 2
    if length < 1.5:
        # a cube is too short for a belt
        prof = [(half - 0.07, -hl), (half, -hl + 0.08), (half, hl - 0.08), (half - 0.07, hl)]
        pair_cols = (cap, body, cap)
    else:
        e = 0.09
        prof = [(half - 0.07, -hl), (half, -hl + 0.08), (half, -e), (half - 0.025, -e + 0.02),
                (half - 0.025, e - 0.02), (half, e), (half, hl - 0.08), (half - 0.07, hl)]
        pair_cols = (cap, body, band, band, band, body, cap)
    b = Builder()
    rings = [[(r, y, r), (-r, y, r), (-r, y, -r), (r, y, -r)] for r, y in prof]
    for i in range(len(rings) - 1):
        a, c = rings[i], rings[i + 1]
        for j in range(4):
            n = (j + 1) % 4
            b.quad([a[j], a[n], c[n], c[j]], pair_cols[i], ((a[j][0] + a[n][0]) / 2, 0.0, (a[j][2] + a[n][2]) / 2))
    b.quad(list(reversed(rings[0])), cap, (0, -1, 0))
    b.quad(list(rings[-1]), lerp_color(cap, (255, 255, 255), 0.25), (0, 1, 0))
    return b.mesh()
