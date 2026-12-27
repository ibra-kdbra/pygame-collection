"""The yard of Neon Arena: where old signs end up, and where the net is stretched.

A floor of wet asphalt with an old sign's painted face on it, a frame of steel pipe that holds the net a good metre above
it, and behind the far edge the quarter's own sign, five letters that light up one by one. Broken letters lie about.

Everything here stands still, so it is built once for a quarter. Making a ``Yard`` uses no OpenGL until it is first drawn.
"""

from __future__ import annotations

import functools
import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.material import Material
from ...engine.renderer3d import PointLight
from ...gfx import typeface
from . import surfaces3d as sf
from .cast3d import DEAD, F32, glass, hot, lin, rod, tinted, tube_materials
from .net3d import D, W

FLOOR = -1.25                                        # the asphalt, below the net
GROUND = (64.0, 44.0)                                # how much of it one picture of the puddles covers, and where its middle lies
MIDDLE = -4.0
BEAM = 0.09                                          # half the frame's pipe
TALL = 1.75                                          # a letter of the sign, in metres
FACES_UP = math.radians(66)                          # how far back it leans: straight into the player's eye
SIGN_Z = -D / 2 - 0.42                               # where the sign's feet stand
RISE = 0.10
STEP_X = 2.2                                         # from one letter to the next


# ---------------------------------------------------------------------------- letters
def _board(stroke, half: float, depth: float) -> list:
    """The sheet steel behind one stroke, ``half`` a width to each side. In the typeface's units."""
    if stroke.closed:
        pts = np.asarray(stroke.pts)
        n = np.asarray(typeface._normals(stroke.pts, True))
        a, b = pts + n * half, pts - n * half
        k = len(pts)
        i = np.arange(k)
        j = (i + 1) % k
        front = np.concatenate([np.c_[a, np.full(k, depth)], np.c_[b, np.full(k, depth)]])
        tri = np.concatenate([np.stack([i, i + k, j], 1), np.stack([j, i + k, j + k], 1)])
        e1, e2 = front[tri[0, 1]] - front[tri[0, 0]], front[tri[0, 2]] - front[tri[0, 0]]
        if np.cross(e1, e2)[2] < 0:
            tri = tri[:, ::-1]
        parts = [mesh.MeshData(front, np.tile((0.0, 0.0, 1.0), (2 * k, 1)), None, tri.reshape(-1))]
        for ring in (a, b):                          # its two walls, seen from either side
            wall = np.concatenate([np.c_[ring, np.zeros(k)], np.c_[ring, np.full(k, depth)]])
            quad = np.concatenate([np.stack([i, j, i + k], 1), np.stack([j, j + k, i + k], 1)])
            out = np.concatenate([n, n]) * (1.0 if ring is a else -1.0)
            normal = np.c_[out, np.zeros(2 * k)]
            c = np.cross(wall[quad[0, 1]] - wall[quad[0, 0]], wall[quad[0, 2]] - wall[quad[0, 0]])
            if c @ normal[quad[0, 0]] < 0:
                quad = quad[:, ::-1]
            parts.append(mesh.MeshData(wall, normal, None, quad.reshape(-1)))
        return parts
    parts = []
    for contour in typeface.stroke_outline(stroke, half, half):
        parts += mesh.extrude(contour, depth=depth, bevel=0.0)
    return parts


@functools.lru_cache(maxsize=32)
def _rim(ch: str) -> np.ndarray:
    """The outline of a letter's board as one smooth path, in the typeface's units."""
    import pygame

    k = 0.5
    s = pygame.Surface((int(1000 * k), int(1000 * k)), pygame.SRCALPHA)
    for stroke in typeface.skeleton(ch)[1]:
        pts = [(x * k + 60, 860 * k - y * k) for x, y in stroke.pts]
        for a, b in zip(pts, pts[1:] + (pts[:1] if stroke.closed else []), strict=False):
            pygame.draw.line(s, (255, 255, 255), a, b, 3)
        for a, b in zip(pts, pts[1:] + (pts[:1] if stroke.closed else []), strict=False):
            for t in np.linspace(0, 1, max(2, int(math.dist(a, b) / 4))):
                pygame.draw.circle(s, (255, 255, 255), (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), (HALF - 16) * k)
    edge = np.array(pygame.mask.from_surface(s).outline(), np.float64)
    far = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(np.concatenate([edge, edge[:1]]), axis=0).T))])
    at = np.linspace(0, far[-1], int(far[-1] / 9), endpoint=False)
    path = np.stack([np.interp(at, far, np.append(edge[:, c], edge[0, c])) for c in (0, 1)], axis=1)
    for _ in range(3):
        path = (np.roll(path, 1, 0) + 2 * path + np.roll(path, -1, 0)) / 4
    return np.stack([(path[:, 0] - 60) / k, (860 * k - path[:, 1]) / k], axis=1)


HALF = 98.0                                          # half the width of a letter's strokes, in the typeface's units


@functools.lru_cache(maxsize=32)
def letter(ch: str) -> tuple:
    """One letter of a sign, standing on y = 0 and facing +z with its middle at x = 0: (board, inner gas, inner glass, outer gas,
    outer glass)."""
    k = TALL / typeface.CAP
    advance, strokes = typeface.skeleton(ch)
    put = m3.scale(k, k, k) @ m3.translate(-advance / 2, 0, 0)
    board = mesh.merge([p.transformed(put) for s in strokes for p in _board(s, HALF, 70.0)])

    def lift(pts, z):
        return [((x - advance / 2) * k, y * k, z) for x, y in pts]

    paths = []
    for s in strokes:
        for piece in [s.pts] if s.closed else typeface._split_corners(s.pts):
            if len(piece) > 1:
                paths.append((lift(piece, 70 * k + 0.07), s.closed))
    gas, skin = glass(paths, 0.062, sides=10)
    g2, s2 = glass([(lift(_rim(ch), 70 * k + 0.035), True)], 0.026, sides=6)
    return board, gas, skin, g2, s2


def lean(x: float, y: float, z: float, turn: float = 0.0, back: float = FACES_UP, roll: float = 0.0) -> np.ndarray:
    """Where a letter goes: its foot at (x, y, z), leaning ``back`` from upright, turned by ``turn`` round the vertical."""
    return m3.translate(x, y, z) @ m3.rotate_y(turn) @ m3.rotate_x(-back) @ m3.rotate_z(roll)


# ---------------------------------------------------------------------------- the frame
def frame() -> tuple:
    """(steel, (gas, glass)): the pipe round the net on its posts, and the tube that runs along it."""
    x, z = W / 2 + BEAM, D / 2 + BEAM
    steel = []
    for sz in (-1, 1):
        steel.append(mesh.box(2 * x + 2 * BEAM, 2 * BEAM, 2 * BEAM).transformed(m3.translate(0, -BEAM, sz * z)))
        for px in np.linspace(-x, x, 7):
            steel.append(mesh.box(0.12, -FLOOR - 2 * BEAM, 0.12).transformed(m3.translate(px, (FLOOR - 2 * BEAM) / 2, sz * z)))
            steel.append(mesh.box(0.42, 0.03, 0.42).transformed(m3.translate(px, FLOOR + 0.015, sz * z)))
    for sx in (-1, 1):
        steel.append(mesh.box(2 * BEAM, 2 * BEAM, 2 * z).transformed(m3.translate(sx * x, -BEAM, 0)))
        for pz in np.linspace(-z, z, 4)[1:-1]:
            steel.append(mesh.box(0.12, -FLOOR - 2 * BEAM, 0.12).transformed(m3.translate(sx * x, (FLOOR - 2 * BEAM) / 2, pz)))
    y = 0.075
    path = []
    for (ax, az), (bx, bz) in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
        a, b = np.array((ax * x, y, az * z)), np.array((bx * x, y, bz * z))
        u = (b - a) / np.linalg.norm(b - a)
        path += [a + u * 0.16, b - u * 0.16]
        nxt = {(1, -1): (0, 1), (1, 1): (-1, 0), (-1, 1): (0, -1), (-1, -1): (1, 0)}[(bx, bz)]
        path += [b - u * 0.05 + np.array((nxt[0], 0, nxt[1])) * 0.05]
    clips = [rod((px, 0.0, sz * z), (px, y, sz * z), 0.02) for sz in (-1, 1) for px in np.arange(-14, 15, 2)]
    clips += [rod((sx * x, 0.0, pz), (sx * x, y, pz), 0.02) for sx in (-1, 1) for pz in np.arange(-6, 7, 2)]
    return mesh.merge(steel + clips), glass([(path, True)], 0.05, sides=8)


FRAME_LAMPS = np.array([(px, 0.06, sz * (D / 2 + BEAM)) for sz in (-1, 1) for px in np.arange(-14.4, 14.5, 1.2)]
                       + [(sx * (W / 2 + BEAM), 0.06, pz) for sx in (-1, 1) for pz in np.arange(-6.6, 6.7, 1.2)], F32)


LAMPS = ((-9.0, 2.6, -11.0), (9.2, 2.6, -10.9), (-19.4, 2.4, -2.4), (19.4, 2.4, -1.4))          # old work lamps over the scrap
# where what is left of other signs lies: the first two can be seen in any window, and none is where the readouts are, in the two far corners
SPOTS = ((-8.2, -10.0), (8.3, -9.9), (-10.0, -12.6), (10.4, -12.4), (-18.6, -5.4), (18.6, -4.4), (-19.4, 1.4), (19.2, 2.6), (-20.4, -9.6), (20.6, -9.0),
         (-13.5, 10.8), (6.5, 10.7), (14.0, 10.9))


class Stock:
    """What all the quarters share, made once: the asphalt and the water on it, sheet steel, and the frame with its tube."""

    def __init__(self, ctx):
        later = functools.partial(textures.Later, ctx)
        flat = dict(srgb=False, bleed=False)
        rgb, normal, rough = sf.asphalt()
        self.asphalt = dict(base_color_tex=later(rgb, repeat=True, bleed=False), normal_tex=later(normal, repeat=True, **flat), metal_rough_tex=later(rough, repeat=True, **flat))
        rgb, normal, rough = sf.puddles()
        water = dict(base_color_tex=later(rgb, repeat=True, bleed=False), normal_tex=later(normal, repeat=True, **flat), metal_rough_tex=later(rough, repeat=True, **flat))
        self.water = Material("puddles", base_color=(255, 255, 255), metallic=1.0, roughness=1.0, alpha_mode="blend", planar_reflection=1.0, normal_scale=0.6,
                              uv_scale=(1 / GROUND[0], 1 / GROUND[1]), casts_shadow=False, **water)
        rgb, normal, rough = sf.sheet((255, 255, 255), rust=0.3)
        self.board = dict(base_color_tex=later(rgb, repeat=True, bleed=False), metal_rough_tex=later(rough, repeat=True, **flat))
        self.dead = Material("dead board", base_color=(92, 88, 86), roughness=1.0, metallic=0.0, double_sided=True, **self.board)
        self.steel = Material("pipe", base_color=(96, 100, 112), metallic=0.7, roughness=0.5)
        self.gas, self.skin = tube_materials()
        self.floor = mesh.Mesh(ctx, mesh.plane(GROUND[0] * 3, GROUND[1] * 3))         # (tall and very wide windows see far past the field)
        self.face = mesh.Mesh(ctx, mesh.plane(*sf.PAINT))
        steel, (gas, skin) = frame()
        self.frame, self.rail, self.rail_skin = (mesh.Mesh(ctx, m) for m in (steel, gas, skin))
        self.made = [*self.asphalt.values(), *water.values(), *self.board.values(), self.floor, self.face, self.frame, self.rail, self.rail_skin]

    def release(self) -> None:
        for thing in self.made:
            thing.release()


class Yard:
    """One quarter of the yard. ``stock`` is what it shares with the others (without one it makes its own)."""

    def __init__(self, ctx, look, stock: Stock | None = None):
        self.look = look
        self.own = stock is None
        k = self.stock = stock or Stock(ctx)
        later = functools.partial(textures.Later, ctx)
        self.asphalt = Material("asphalt", base_color=look.ground, roughness=1.0, metallic=0.0, normal_scale=1.0, ground_light=1.0, planar_reflection=0.55,
                                uv_scale=(1 / sf.ASPHALT, 1 / sf.ASPHALT), **k.asphalt)
        rgb, rough = sf.face(look.key, look.inks)
        paint = dict(base_color_tex=later(rgb), metal_rough_tex=later(rough, srgb=False, bleed=False))
        self.paint = Material("paint", base_color=(255, 255, 255), alpha=look.paint, roughness=1.0, alpha_mode="blend", ground_light=1.0, planar_reflection=0.25,
                              uv_scale=(1 / sf.PAINT[0], 1 / sf.PAINT[1]), casts_shadow=False, **paint)
        self.board = Material("board", base_color=look.board, roughness=1.0, metallic=0.0, double_sided=True, **k.board)
        self.gas, self.skin = k.gas, k.skin
        # the sign: its letters, and the bars they lie against
        self.letters = []
        for i, ch in enumerate(look.word):
            at = lean((i - (len(look.word) - 1) / 2) * STEP_X, RISE, SIGN_Z)
            self.letters.append((at, [mesh.Mesh(ctx, m) for m in letter(ch)]))
        wide = len(look.word) * STEP_X / 2 + 0.2
        up, back = TALL * math.cos(FACES_UP), TALL * math.sin(FACES_UP)
        bars = [rod((-wide, RISE + up * q - 0.06, SIGN_Z - back * q), (wide, RISE + up * q - 0.06, SIGN_Z - back * q), 0.05, 8) for q in (0.2, 0.8)]
        for px in np.linspace(-wide + 0.3, wide - 0.3, 6):
            for q in (0.2, 0.8):
                bars.append(rod((px, FLOOR, SIGN_Z - back * q), (px, RISE + up * q, SIGN_Z - back * q), 0.045, 8))
            bars.append(rod((px, FLOOR + 0.1, SIGN_Z - back * 0.2), (px, RISE + up * 0.7, SIGN_Z - back * 0.8), 0.03, 6))
        self.bars = mesh.Mesh(ctx, mesh.merge(bars))
        # what is left of other signs
        rng = np.random.default_rng(look.seed)
        self.scrap = []
        for (x, z), ch in zip(SPOTS, look.scrap, strict=False):
            m = lean(x + rng.uniform(-0.4, 0.4), FLOOR + 0.22, z + 0.8, rng.uniform(-0.7, 0.7), math.radians(rng.uniform(78, 88)), rng.uniform(-0.3, 0.3)) @ m3.scale(rng.uniform(1.1, 1.7))
            self.scrap.append((m, [mesh.Mesh(ctx, p) for p in letter(ch)[:3]]))
        self.made = [*paint.values(), self.bars, *(p for _, parts in [*self.letters, *self.scrap] for p in parts)]

    def release(self) -> None:
        for thing in self.made:
            thing.release()
        if self.own:
            self.stock.release()

    def lamps(self, lit, power: float = 1.0, feeds=None) -> list:
        """The sign's own light on its boards, and the yard's work lamps. ``lit``: how bright each letter is, 0 to 1, and
        ``power`` how much of its current the yard has. ``feeds``: that of each work lamp, and of the frame (last)."""
        sign = [PointLight(tuple(at @ (0.0, TALL * 0.5, 0.95, 1.0))[:3], self.look.tubes[0], 2.6 * k * power, 4.2, soft=0.5)
                for (at, _), k in zip(self.letters, lit, strict=True) if k * power > 0.01]
        return sign + [PointLight(at, self.look.lamp, 16.0 * k, 9.0, soft=1.6, seen=True) for at, k in zip(LAMPS, feeds or [power] * 4, strict=False) if k > 0.01]

    def shine(self, ground, lit, pulse: float = 0.0, power: float = 1.0, feeds=None, bad=(-1, 0.0)) -> None:
        """What the frame and the sign throw on the floor. ``bad``: a piece of scrap that has current, and how much."""
        feeds = feeds or [power] * 5
        ground.add(FRAME_LAMPS, lin(self.look.rail, (0.55 + 1.6 * pulse) * feeds[4]), 4.0)
        ground.add([(x, FLOOR + 1.2, z) for x, _y, z in LAMPS], lin(self.look.lamp, 1.6)[None] * np.array(feeds[:4], F32)[:, None], 6.5)
        if bad[1] > 0.0:
            ground.add([(self.scrap[bad[0]][0] @ (0.0, TALL * 0.5, 0.3, 1.0))[:3]], lin(self.look.tubes[1], 3.0 * bad[1]), 5.0)
        main, edge = (lin(c, 1.0) for c in self.look.tubes)
        for (at, _), k in zip(self.letters, lit, strict=True):
            ground.add([(at @ (0.0, TALL * 0.5, 0.2, 1.0))[:3]], (main * 5.0 + edge * 1.6) * k * power, 9.0)

    def draw(self, r, lit, pulse: float = 0.0, power: float = 1.0, feeds=None, bad=(-1, 0.0)) -> None:
        s = self.stock
        r.draw(s.floor, self.asphalt, m3.translate(0, FLOOR, MIDDLE))
        r.draw(s.face, self.paint, m3.translate(0, FLOOR + 0.004, 0))
        r.draw(s.floor, s.water, m3.translate(0, FLOOR + 0.008, MIDDLE))
        r.draw(s.frame, s.steel)
        rail = power if feeds is None else feeds[4]
        glow = (0.5 + 1.8 * pulse) * rail
        r.draw(s.rail, self.gas, tint=(*(hot(self.look.rail, glow) + DEAD * (1 - rail)), 1.0))
        r.draw(s.rail_skin, self.skin, tint=(*tinted(self.look.rail, glow), 1.0))
        r.draw(self.bars, s.steel)
        for (at, (board, gas, skin, g2, s2)), k in zip(self.letters, lit, strict=True):
            r.draw(board, self.board, at)
            for part, cover, colour, strong in ((gas, skin, self.look.tubes[0], 1.0), (g2, s2, self.look.tubes[1], 0.7)):
                r.draw(part, self.gas, at, tint=(*(hot(colour, strong * k * power) + DEAD), 1.0))
                r.draw(cover, self.skin, at, tint=(*(tinted(colour, strong * k * power) + 0.02), 1.0))
        for i, (at, (board, gas, skin)) in enumerate(self.scrap):
            k = 0.35 * bad[1] if i == bad[0] else 0.0
            r.draw(board, s.dead, at)
            r.draw(gas, self.gas, at, tint=(*(hot(self.look.tubes[1], k) + DEAD), 1.0))
            r.draw(skin, self.skin, at, tint=(*(tinted(self.look.tubes[1], k) + (0.02, 0.02, 0.024)), 1.0))
