"""Neon Highway in 3D: the track generator's road as geometry, with its city, roadside and cars.

Game logic measures the road in world units along it (``SEG`` per segment) and
sideways in road units (``px``: -1 and 1 are the edge lines). Here those become
metres. Top speed (12000 units a second) is 86 m/s, the 310 km/h the
speedometer shows, and lanes are 3.96 m wide. Beyond the edge lines, where the
car is off road, the verge is narrower per road unit so the barriers stay close.

A stage is laid out once as a ``Stage``: the centre line, everything standing
along it as instance lists sorted by distance (so the visible stretch is one
slice of each), and the road surface, meshed in pieces as the car nears them.
Everything is made in code; no downloaded assets.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
import pygame

from ...engine import mesh, procedural, textures
from ...engine import math3d as m3
from ...engine.material import Material, srgb_to_linear
from .art import TRUCK
from .track import SEG

M = 0.0072                  # metres per world unit along the road
SEG_M = SEG * M             # one segment: 1.44 m
LAT = 6.0                   # metres per road unit on the road
VERGE = 3.6                 # metres per road unit beyond the edge lines
TURN = 0.0024               # radians of heading per unit of curve per segment (the sharpest bends: 100 m radius)
RISE = 0.0015               # metres of height per unit of the track's elevation (the steepest climbs: about 15 %)
ROAD_HALF = 6.4             # asphalt half width
KERB = (6.4, 7.0)           # rumble kerb, inner and outer edge
BARRIER = 12.9              # inner face of the barriers
LAMP_EVERY = 22             # segments between streetlights (32 m)
CHUNK = 96                  # segments per meshed piece of road (138 m)
EXTRA = 400                 # straight, level segments past the end of a stage, until the next one is known

PINK, CYAN, AMBER, RED = (255, 60, 170), (60, 220, 255), (255, 170, 60), (255, 30, 40)

# The cars' sizes decide when they touch: half the combined length (world units) and width (road units).
PLAYER_HALF = (0.92, 2.29)
SEDAN_HALF = (0.90, 2.20)
TRUCK_HALF = (1.23, 6.35)


CONTACT_GIVE = (0.8, 0.12)          # metres of overlap forgiven, along the road and sideways (playtested)


def hit_box(kind: int) -> tuple[float, float]:
    """How close a car of ``kind`` and the player can be before they touch: (along the road, sideways)."""
    w, ln = TRUCK_HALF if kind == TRUCK else SEDAN_HALF
    return ((ln + PLAYER_HALF[1] - CONTACT_GIVE[0]) / M, (w + PLAYER_HALF[0] - CONTACT_GIVE[1]) / LAT)


def lateral(px):
    """Metres right of the centre line for a sideways position in road units."""
    a = np.abs(px)
    return np.sign(px) * np.where(a <= 1.0, a * LAT, LAT + (a - 1.0) * VERGE)


def lin(c, k: float = 1.0) -> tuple:
    """An sRGB colour as a linear tint (r, g, b, 1)."""
    return (srgb_to_linear(c[0]) * k, srgb_to_linear(c[1]) * k, srgb_to_linear(c[2]) * k, 1.0)


# ---------------------------------------------------------------------------- stage moods
@dataclass(frozen=True)
class Look:
    key: str
    name: str
    sky: str                    # sunset, night, fog or dawn
    fog: tuple
    density: float
    windows: float              # how lit the towers are
    lamps: float                # streetlight brightness
    wet: float                  # 1: mirror-wet road, 0: dry
    shadows: bool               # the sun is up: cast shadows
    kerb: tuple                 # rumble kerb colours
    post: dict = field(default_factory=dict)
    boards: tuple = ()          # billboard lines
    rain: float = 0.0           # 1: steady rain, 0: dry


LOOKS = (
    Look("sunset", "Sunset Strip", "sunset", (150, 70, 90), 0.006, 0.45, 120.0, 0.0, True,
         ((255, 72, 164), (236, 238, 255)), dict(exposure=1.0, saturation=1.15, tint=(1.04, 0.98, 0.98)),
         ((("SUNSET", 100), ("STRIP", 70)), (("ARCADIUM", 110),), (("NEON", 96), ("HIGHWAY", 64)))),
    Look("downtown", "Neon Downtown", "night", (52, 24, 78), 0.011, 1.0, 280.0, 1.0, False,
         ((255, 60, 170), (236, 238, 255)), dict(exposure=1.35, saturation=1.12, tint=(1.0, 0.97, 1.04)),
         ((("NEON", 96), ("DOWNTOWN", 64)), (("ARCADIUM", 110),), (("OPEN", 100), ("ALL NIGHT", 64))), rain=1.0),
    Look("harbour", "Harbour Fog", "fog", (24, 60, 78), 0.03, 0.8, 320.0, 1.0, False,
         ((60, 232, 222), (240, 255, 255)), dict(exposure=1.45, saturation=1.0, tint=(0.95, 1.02, 1.05)),
         ((("HARBOUR", 100), ("LINE", 70)), (("ARCADIUM", 110),), (("PIER 9", 110),)), rain=0.4),
    Look("dawn", "Dawn Run", "dawn", (176, 150, 176), 0.005, 0.2, 40.0, 0.5, True,
         ((255, 174, 62), (255, 255, 255)), dict(exposure=0.95, saturation=1.08, tint=(1.0, 0.98, 1.02)),
         ((("DAWN", 110), ("RUN", 80)), (("ARCADIUM", 110),), (("GOOD", 96), ("MORNING", 70)))),
)


def look_for(stage: int) -> Look:
    """Stages go Sunset Strip, Neon Downtown, Harbour Fog, Dawn Run, then round again."""
    return LOOKS[(stage - 1) % len(LOOKS)]


# ---------------------------------------------------------------------------- the road's path
class Path:
    """A stage's centre line in world space: a point, heading and pitch at the start of each segment.

    ``start`` is (x, y, z, heading) where the stage begins, which is where the one before it ended.
    Heading 0 runs towards -z and grows turning right (forward is (sin h, 0, -cos h)).
    """

    def __init__(self, track, start=(0.0, 0.0, 0.0, 0.0)):
        self.n = track.n
        self.length = track.length
        curve = np.concatenate([np.asarray(track.curve, np.float64), np.zeros(EXTRA)])
        heads = np.empty(len(curve) + 1)
        heads[0] = start[3]
        heads[1:] = start[3] + np.cumsum(curve) * TURN
        mid = (heads[:-1] + heads[1:]) * 0.5
        xs = start[0] + np.concatenate([[0.0], np.cumsum(np.sin(mid) * SEG_M)])
        zs = start[2] + np.concatenate([[0.0], np.cumsum(-np.cos(mid) * SEG_M)])
        ys = start[1] + np.concatenate([np.asarray(track.y, np.float64), np.zeros(EXTRA)]) * RISE
        self.pos = np.stack([xs, ys, zs], axis=1)
        self.head = heads
        self.pitch = np.arctan(np.gradient(ys) / SEG_M)
        self.count = len(heads)
        self._grid = None

    @property
    def end(self) -> tuple:
        """(x, y, z, heading) where the stage ends: the next one starts here."""
        x, y, z = self.pos[self.n]
        return (float(x), float(y), float(z), float(self.head[self.n]))

    def sample(self, d):
        """Centre points, headings and pitches ``d`` world units along the stage (scalar or array)."""
        f = np.asarray(d, np.float64) / SEG
        i = np.clip(np.floor(f).astype(np.int64), 0, self.count - 2)
        t = f - i
        p = self.pos[i] + (self.pos[i + 1] - self.pos[i]) * t[..., None]
        h = self.head[i] + (self.head[i + 1] - self.head[i]) * t
        ph = self.pitch[i] + (self.pitch[i + 1] - self.pitch[i]) * t
        return p, h, ph

    def point(self, d: float, px: float = 0.0, up: float = 0.0) -> np.ndarray:
        p, h, _ = self.sample(d)
        lat = float(lateral(px))
        return p + np.array([math.cos(h) * lat, up, math.sin(h) * lat])

    # ------------------------------------------------------------------ room for the city
    def clear(self, x: float, z: float, radius: float) -> bool:
        """True when no part of the road (or its verges) comes within ``radius`` metres of (x, z)."""
        if self._grid is None:
            cell = 32.0
            grid: dict = {}
            for i in range(0, self.count, 3):
                px, _, pz = self.pos[i]
                grid.setdefault((int(px // cell), int(pz // cell)), []).append((px, pz))
            self._grid = (cell, grid)
        cell, grid = self._grid
        reach = radius + BARRIER + 2.0
        k = int(reach // cell) + 1
        cx, cz = int(x // cell), int(z // cell)
        r2 = reach * reach
        for gx in range(cx - k, cx + k + 1):
            for gz in range(cz - k, cz + k + 1):
                for px, pz in grid.get((gx, gz), ()):
                    if (px - x) ** 2 + (pz - z) ** 2 < r2:
                        return False
        return True


def poses(p, h, ph=None, lat=0.0, up=0.0, yaw=0.0, size=(1.0, 1.0, 1.0)) -> np.ndarray:
    """World matrices (N x 4 x 4) for objects ``lat`` metres right of centre points ``p`` (N x 3).

    They turn with the road's heading ``h`` (plus ``yaw``) and tilt with its pitch ``ph`` (None: stay upright).
    """
    p = np.atleast_2d(np.asarray(p, np.float64))
    n = len(p)
    h = np.broadcast_to(np.asarray(h, np.float64), (n,))
    lat = np.broadcast_to(np.asarray(lat, np.float64), (n,))
    up = np.broadcast_to(np.asarray(up, np.float64), (n,))
    hh = h + yaw
    ch, sh = np.cos(hh), np.sin(hh)
    if ph is None:
        cp, sp = np.ones(n), np.zeros(n)
    else:
        ph = np.broadcast_to(np.asarray(ph, np.float64), (n,))
        cp, sp = np.cos(ph), np.sin(ph)
    out = np.zeros((n, 4, 4))
    sx, sy, sz = (np.broadcast_to(np.asarray(s, np.float64), (n,)) for s in size)
    # rotate_y(-heading) @ rotate_x(pitch), columns scaled
    out[:, 0, 0], out[:, 0, 1], out[:, 0, 2] = ch * sx, -sh * sp * sy, -sh * cp * sz
    out[:, 1, 1], out[:, 1, 2] = cp * sy, -sp * sz
    out[:, 2, 0], out[:, 2, 1], out[:, 2, 2] = sh * sx, ch * sp * sy, ch * cp * sz
    out[:, 0, 3] = p[:, 0] + np.cos(h) * lat
    out[:, 1, 3] = p[:, 1] + up
    out[:, 2, 3] = p[:, 2] + np.sin(h) * lat
    out[:, 3, 3] = 1.0
    return out


# ---------------------------------------------------------------------------- meshes
def _strips(P, R, D, starts, length, a, b, u, v_scale, out) -> None:
    """Quads following the road: one piece per start row, ``length`` segments long.

    The cross-section runs from ``a`` to ``b`` (lateral, up); the face looks along (b - a) x forward, so
    left to right faces up and bottom to top faces left. Appends (positions, uvs, indices) to ``out``.
    """
    starts = np.asarray(starts, np.int64)
    if not len(starts):
        return
    rows = starts[:, None] + np.arange(length + 1)[None, :]                 # K x (L+1)
    p, r, d = P[rows], R[rows], D[rows]
    pa = p + r * a[0]
    pa[..., 1] += a[1]
    pb = p + r * b[0]
    pb[..., 1] += b[1]
    k, n = rows.shape
    pos = np.stack([pa, pb], axis=2).reshape(-1, 3)
    uv = np.empty((k, n, 2, 2))
    uv[:, :, 0, 0], uv[:, :, 1, 0] = u
    uv[:, :, 0, 1] = uv[:, :, 1, 1] = d * v_scale
    j = np.arange(length)
    quad = np.stack([j * 2, j * 2 + 1, j * 2 + 2, j * 2 + 1, j * 2 + 3, j * 2 + 2], axis=1).reshape(-1)
    base = sum(len(x[0]) for x in out)
    idx = (np.arange(k)[:, None] * n * 2 + quad[None, :]).reshape(-1) + base
    out.append((pos, uv.reshape(-1, 2), idx))


def _profile(P, R, D, start, length, points, side, u_scale, v_scale, out) -> None:
    """A cross-section (lateral, up pairs, written for the right side) swept along the road on ``side``."""
    pts = [(side * x, y) for x, y in points]
    if side < 0:
        pts.reverse()
    run = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
        seg = math.hypot(x1 - x0, y1 - y0)
        _strips(P, R, D, [start], length, (x0, y0), (x1, y1), (run * u_scale, (run + seg) * u_scale), v_scale, out)
        run += seg


def _join(parts) -> mesh.MeshData | None:
    if not parts:
        return None
    pos = np.concatenate([p for p, _, _ in parts])
    uv = np.concatenate([u for _, u, _ in parts])
    idx = np.concatenate([i for _, _, i in parts])
    return mesh.MeshData(pos, None, uv, idx)


def quad_mesh() -> mesh.MeshData:
    """A 1 x 1 card facing +z (towards drivers coming up behind it), texture upright."""
    pos = [(-0.5, -0.5, 0.0), (0.5, -0.5, 0.0), (0.5, 0.5, 0.0), (-0.5, 0.5, 0.0)]
    return mesh.MeshData(pos, [(0, 0, 1)] * 4, [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3])


def _ring(r: float, y: float, x: float = 0.0, sides: int = 10):
    return [(x + r * math.cos(a), y, -r * math.sin(a)) for a in np.linspace(0, math.tau, sides, endpoint=False)]


def palm_mesh() -> mesh.MeshData:
    trunk = mesh.loft([_ring(0.2 - 0.08 * t, 7.0 * t, 0.5 * t * t) for t in np.linspace(0, 1, 8)])
    parts = [trunk]
    leaf = mesh.box(0.42, 0.05, 3.2)
    for k in range(9):
        droop = -0.35 - 0.25 * (k % 3) / 2
        m = m3.translate(0.5, 7.0, 0.0) @ m3.rotate_y(k * math.tau / 9 + 0.2) @ m3.rotate_x(droop) \
            @ m3.translate(0, 0, -1.6)
        parts.append(leaf.transformed(m))
    return mesh.merge(parts)


def cone_mesh() -> mesh.MeshData:
    body = mesh.loft([_ring(0.2, 0.04, sides=14), _ring(0.12, 0.42, sides=14), _ring(0.025, 0.78, sides=14)])
    base = mesh.box(0.46, 0.04, 0.46).transformed(m3.translate(0, 0.02, 0))
    return mesh.merge([body, base])


# ---------------------------------------------------------------------------- cars
def car_rings(params, top: bool):
    """Cross-sections of a car body (``top`` False) or its glass cabin (True)."""
    rings = []
    for z, w, hb, hs, wc, hr in params:
        if not top:
            half = [(0.0, hb), (w * 0.9, hb), (w, hb + 0.12), (w, hs), (w * 0.95, hs + 0.05), (wc, hs + 0.08),
                    (wc * 0.5, hs + 0.1), (0.0, hs + 0.1)]
        else:
            base = hs + 0.06
            half = [(0.0, base), (wc * 0.98, base), (wc, base + 0.02), (wc * 0.8, hr), (0.0, hr)]
        left = [(-px, py) for px, py in reversed(half[1:-1])]
        rings.append([(px, py, z) for px, py in half + left])
    return rings


SPORT = [  # z, half width, bottom, shoulder, cabin half width, roof
    (-2.30, 0.72, 0.22, 0.44, 0.50, 0.50), (-2.05, 0.88, 0.20, 0.56, 0.62, 0.62), (-1.45, 0.95, 0.19, 0.64, 0.70, 0.70),
    (-0.85, 0.97, 0.19, 0.68, 0.72, 0.80), (-0.25, 0.99, 0.19, 0.70, 0.70, 1.13), (0.55, 1.00, 0.19, 0.72, 0.68, 1.12),
    (1.25, 1.00, 0.19, 0.75, 0.74, 0.92), (1.85, 0.99, 0.20, 0.79, 0.84, 0.84), (2.28, 0.94, 0.22, 0.77, 0.84, 0.79),
]
SEDAN = [
    (-2.20, 0.78, 0.25, 0.58, 0.60, 0.62), (-1.90, 0.88, 0.24, 0.70, 0.70, 0.74), (-1.10, 0.90, 0.24, 0.76, 0.76, 0.82),
    (-0.55, 0.90, 0.24, 0.78, 0.78, 1.32), (0.75, 0.90, 0.24, 0.80, 0.78, 1.34), (1.35, 0.90, 0.24, 0.82, 0.80, 1.00),
    (2.20, 0.86, 0.26, 0.82, 0.80, 0.86),
]
TRAFFIC_PAINT = [(200, 200, 210), (30, 34, 44), (150, 20, 30), (40, 70, 140), (220, 220, 225), (60, 64, 70),
                 (20, 96, 90)]


def cabin_params(params):
    return [p for p in params if p[5] > p[3] + 0.15]


class CarModel:
    """A lofted car: body and glass cabin, plus where its lamps and wheels go."""

    def __init__(self, ctx, params, width: float = 1.0, tail_w: float = 1.7):
        s = m3.scale(width, 1.0, 1.0)
        self.body = mesh.Mesh(ctx, mesh.loft(car_rings(params, False)).transformed(s))
        self.cabin = mesh.Mesh(ctx, mesh.loft(car_rings(cabin_params(params), True)).transformed(s))
        front, tail = params[0][0], params[-1][0]
        tail_y = params[-1][3] - 0.08
        wx = 0.86 * width
        self.wheels = [m3.translate(sx * wx, 0.34, zz) @ m3.rotate_z(math.pi / 2)
                       for sx in (-1, 1) for zz in (front + 0.75, tail - 0.7)]
        self.tail = m3.translate(0, tail_y, tail + 0.02) @ m3.scale(tail_w * width, 1, 1)
        self.heads = [m3.translate(sx * 0.62 * width, tail_y - 0.12, front - 0.01) for sx in (-1, 1)]
        # indicators at the four corners, by side (-1 left, 1 right)
        self.blinkers = {sx: [m3.translate(sx * 0.8 * width, tail_y, tail + 0.03) @ m3.scale(0.4, 1.4, 1.0),
                              m3.translate(sx * 0.74 * width, tail_y - 0.12, front - 0.02) @ m3.scale(0.4, 1.4, 1.0)]
                         for sx in (-1, 1)}
        self.rear_wheels = [np.array([sx * wx, 0.12, tail - 0.7]) for sx in (-1, 1)]
        self.tail_pos = np.array([0.0, tail_y, tail + 0.4])
        self.front_pos = np.array([0.0, tail_y - 0.1, front - 0.3])


# ---------------------------------------------------------------------------- textures and materials
@lru_cache(maxsize=16)
def _noise(n: int, cells: int, octaves: int, seed: int) -> np.ndarray:
    """Fractal noise, made once: every stage mood reuses it."""
    out = procedural.fbm(n, n, cells=cells, octaves=octaves, seed=seed)
    out.flags.writeable = False
    return out


def asphalt(ctx, wet: float) -> Material:
    """Asphalt: mirror-wet with drier patches (``wet`` 1), or dry and grippy (0)."""
    n = 512
    grain = _noise(n, 48, 3, 11)
    wear = _noise(n, 6, 4, 5)
    dry = np.clip((_noise(n, 2, 3, 21) - 0.58) * 2.5, 0.0, 1.0)
    dry = 1.0 - (1.0 - dry) * wet
    damp = 1.0 - dry
    shade = (30 + 14 * grain + 8 * wear) * (1 - 0.25 * damp) + 10 * (1 - wet)
    albedo = np.stack([shade, shade, shade * 1.04, np.full_like(shade, 255)], axis=-1).astype(np.uint8)
    rough = np.clip(0.42 + 0.22 * grain, 0, 1) * dry + (0.07 + 0.06 * grain) * damp
    mr = np.zeros((n, n, 4), np.uint8)
    mr[..., 0] = 255
    mr[..., 1] = (rough * 255).astype(np.uint8)
    mr[..., 3] = 255
    normal = textures.normal_map_from_height(grain * (0.25 + 0.75 * dry), 0.6)
    return Material("asphalt", base_color_tex=textures.from_array(ctx, albedo, repeat=True),
                    metal_rough_tex=textures.from_array(ctx, mr, srgb=False, repeat=True),
                    normal_tex=textures.from_array(ctx, normal, srgb=False, repeat=True),
                    roughness=1.0, planar_reflection=1.0 if wet > 0 else 0.0)


def verge(ctx, wet: float) -> Material:
    """The paved verge beyond the kerbs: pale concrete with seams, damp in the wet stages."""
    n = 256
    grain = _noise(n, 32, 3, 3)
    blot = _noise(n, 4, 3, 8)
    shade = 38 + 18 * grain + 10 * blot
    shade[:, :3] *= 0.55                                     # expansion joints across the slabs
    albedo = np.stack([shade, shade * 0.98, shade * 1.02, np.full_like(shade, 255)], axis=-1).astype(np.uint8)
    rough = np.clip(0.62 + 0.2 * grain - 0.38 * wet * (blot > 0.45), 0.1, 1)
    mr = np.zeros((n, n, 4), np.uint8)
    mr[..., 0] = 255
    mr[..., 1] = (rough * 255).astype(np.uint8)
    mr[..., 3] = 255
    normal = textures.normal_map_from_height(grain, 0.8)
    return Material("verge", base_color_tex=textures.from_array(ctx, albedo, repeat=True),
                    metal_rough_tex=textures.from_array(ctx, mr, srgb=False, repeat=True),
                    normal_tex=textures.from_array(ctx, normal, srgb=False, repeat=True),
                    roughness=1.0, planar_reflection=0.35 * wet)


MARK_KERB_A, MARK_KERB_B, MARK_PINK, MARK_CYAN, MARK_PAINT, MARK_SLOTS = 0, 1, 2, 3, 4, 8


def _u(slot: int) -> tuple[float, float]:
    u = (slot + 0.5) / MARK_SLOTS
    return (u, u)


def markings(ctx, look: Look) -> Material:
    """Kerbs, lane paint and the barriers' neon in one material: a swatch per kind of marking."""
    base = np.zeros((1, MARK_SLOTS, 4), np.uint8)
    glow = np.zeros((1, MARK_SLOTS, 4), np.uint8)
    base[..., 3] = glow[..., 3] = 255
    base[0, MARK_KERB_A, :3] = look.kerb[0]
    base[0, MARK_KERB_B, :3] = look.kerb[1]
    base[0, MARK_PAINT, :3] = (230, 232, 240)
    glow[0, MARK_KERB_A, :3] = [int(c * 0.42) for c in look.kerb[0]]
    glow[0, MARK_PINK, :3] = PINK
    glow[0, MARK_CYAN, :3] = CYAN
    glow[0, MARK_PAINT, :3] = (60, 60, 64)
    return Material("markings", base_color_tex=textures.from_array(ctx, base, nearest=True, bleed=False),
                    emissive_tex=textures.from_array(ctx, glow, nearest=True, bleed=False), emissive=(255, 255, 255),
                    emissive_strength=7.0, roughness=0.35)


def facade(ctx, seed: int, palette, wall=(18, 20, 28), glass=(34, 40, 56), busy=0.35, strength=1.4,
           metallic=0.4, rough=0.3) -> Material:
    """Towers: rows of windows by floor, some floors lit like offices, some scattered, most dark."""
    base, glow = facade_images(seed, tuple(map(tuple, palette)), wall, glass, busy)
    return Material(f"facade{seed}", base_color_tex=textures.from_array(ctx, base, repeat=True),
                    emissive_tex=textures.from_array(ctx, glow, repeat=True), emissive=(255, 255, 255),
                    emissive_strength=strength, metallic=metallic, roughness=rough)


def facade_images(seed: int, palette, wall=(18, 20, 28), glass=(34, 40, 56), busy=0.35):
    """A facade's wall colour and window light images."""
    rng = np.random.default_rng(seed)
    cells, px = 8, 32
    n = cells * px
    base = np.zeros((n, n, 4), np.uint8)
    base[..., :3] = wall
    base[..., 3] = 255
    glow = np.zeros((n, n, 4), np.uint8)
    glow[..., 3] = 255
    for j in range(cells):
        state = rng.random()
        colour = np.array(palette[rng.integers(len(palette))], np.float32)
        for i in range(cells):
            y0, x0 = j * px + 9, i * px + 5
            y1, x1 = y0 + px - 15, x0 + px - 10
            base[y0:y1, x0:x1, :3] = glass
            if state < busy * 0.35 or (state < busy and rng.random() < 0.35):
                glow[y0:y1, x0:x1, :3] = (colour * rng.uniform(0.6, 1.0)).astype(np.uint8)
    return base, glow


def sign_texture(ctx, lines, accent, size=(1024, 256)):
    """White lettering on a dark panel with a neon border."""
    from ...gfx.text import vtext

    w, h = size
    surf = pygame.Surface(size)
    surf.fill((6, 8, 14))
    pygame.draw.rect(surf, accent, surf.get_rect(), 10, border_radius=24)
    imgs = [vtext(text, sz, (255, 255, 255), 1.3) for text, sz in lines]
    y = (h - sum(i.get_height() for i in imgs) - 16 * (len(imgs) - 1)) // 2
    for img in imgs:
        if img.get_width() > w - 60:
            img = pygame.transform.smoothscale_by(img, (w - 60) / img.get_width())
        surf.blit(img, ((w - img.get_width()) // 2, y))
        y += img.get_height() + 16
    rgba = np.frombuffer(pygame.image.tobytes(surf, "RGBA"), np.uint8).reshape(h, w, 4)
    return textures.from_array(ctx, rgba)


def chevron_texture(ctx, direction: int):
    """Three amber chevrons on black, pointing into a bend."""
    w, h = 512, 256
    surf = pygame.Surface((w, h))
    surf.fill((8, 8, 10))
    pygame.draw.rect(surf, AMBER, surf.get_rect(), 8, border_radius=18)
    for k in range(3):
        x = 110 + k * 120
        pts = [(x - 40, 40), (x + 10, 40), (x + 70, 128), (x + 10, 216), (x - 40, 216), (x + 20, 128)]
        pygame.draw.polygon(surf, AMBER, pts)
    rgba = np.frombuffer(pygame.image.tobytes(surf, "RGBA"), np.uint8).reshape(h, w, 4)
    if direction < 0:
        rgba = rgba[:, ::-1]
    return textures.from_array(ctx, np.ascontiguousarray(rgba))


def glowing(tex, strength: float = 3.5) -> Material:
    return Material(base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=strength, emissive_tex=tex,
                    roughness=0.4)


# ---------------------------------------------------------------------------- the shared library
class Library:
    """Meshes and materials every stage uses; the per-mood ones are made when a mood first appears."""

    TOWER_SIZES = ((18, 34, 18), (24, 56, 22), (16, 92, 16), (30, 26, 26), (22, 140, 22), (26, 74, 30))

    def __init__(self, ctx):
        self.ctx = ctx
        box = mesh.box
        self.cube = mesh.Mesh(ctx, box(1.0, 1.0, 1.0))
        self.card = mesh.Mesh(ctx, quad_mesh())
        self.steel = Material("steel", base_color=(70, 72, 80), metallic=0.8, roughness=0.4)
        self.dark = Material("dark", base_color=(22, 23, 28), metallic=0.3, roughness=0.55)
        self.concrete = Material("concrete", base_color=(78, 76, 84), roughness=0.85)
        self.neon = Material("neon", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=7.0)
        self.lamp_head = mesh.Mesh(ctx, box(1.1, 0.14, 0.45))
        self.lamp_glow = Material("lamp", base_color=(0, 0, 0), emissive=(255, 214, 170), emissive_strength=14.0)
        self.palm = mesh.Mesh(ctx, palm_mesh())
        self.palm_mat = Material("palm", base_color=(30, 26, 30), roughness=0.9)
        self.cone = mesh.Mesh(ctx, cone_mesh())
        self.cone_mat = Material("cone", base_color=(255, 110, 30), roughness=0.5, emissive=(255, 80, 20),
                                 emissive_strength=0.5)
        self.chevrons = {d: glowing(chevron_texture(ctx, d), 4.0) for d in (-1, 1)}
        # cars
        self.wheel = mesh.Mesh(ctx, mesh.cylinder(0.34, 0.26, 20))
        self.tyre = Material("tyre", base_color=(16, 16, 18), roughness=0.8)
        self.bar = mesh.Mesh(ctx, box(1.0, 0.07, 0.05))
        self.tail = Material("tail", base_color=(0, 0, 0), emissive=(255, 30, 60), emissive_strength=9.0)
        self.brake = Material("brake", base_color=(0, 0, 0), emissive=(255, 30, 60), emissive_strength=16.0)
        self.lamp = mesh.Mesh(ctx, box(0.32, 0.07, 0.04))
        self.head = Material("head", base_color=(0, 0, 0), emissive=(230, 240, 255), emissive_strength=12.0)
        self.skirt = mesh.Mesh(ctx, box(1.7, 0.03, 4.2))
        self.underglow = Material("underglow", base_color=(0, 0, 0), emissive=PINK, emissive_strength=5.0)
        self.sport = CarModel(ctx, SPORT, width=0.92)
        self.sedan = CarModel(ctx, SEDAN, tail_w=1.5)
        self.player_paint = Material("player", base_color=(176, 20, 98), metallic=0.6, roughness=0.24)
        self.paint = Material("paint", base_color=(255, 255, 255), metallic=0.6, roughness=0.25)
        self.glass = Material("glass", base_color=(8, 10, 14), metallic=0.9, roughness=0.06)
        self.trailer = Material("trailer", base_color=(190, 194, 204), metallic=0.3, roughness=0.5)
        # towers: a few sizes, so their windows keep one scale
        self.towers = [mesh.Mesh(ctx, box(w, h, d, uv_scale=1 / 14)) for w, h, d in self.TOWER_SIZES]
        self.far_tower = mesh.Mesh(ctx, box(46, 1, 46, uv_scale=1 / 14))
        self._looks: dict = {}

    def release(self) -> None:
        for value in vars(self).values():
            for m in (value if isinstance(value, list) else [value]):
                if isinstance(m, mesh.Mesh):
                    m.release()

    # (seed, window colours, wall, glass, how busy, metallic, roughness) of the four kinds of tower
    FACADES = ((3, ((255, 196, 130), (255, 220, 170)), (18, 20, 28), (34, 40, 56), 0.4, 0.4, 0.3),     # offices
               (8, ((140, 200, 255), (200, 220, 255)), (24, 30, 44), (40, 56, 84), 0.3, 0.7, 0.15),    # blue glass
               (13, ((255, 120, 200), (120, 220, 255)), (14, 12, 20), (34, 40, 56), 0.25, 0.4, 0.3),   # neon district
               (21, ((255, 210, 160),), (70, 64, 60), (30, 30, 36), 0.3, 0.0, 0.7))                   # concrete

    def look(self, look: Look) -> dict:
        """The materials that change with the stage's mood."""
        for _ in self.look_steps(look):
            pass
        return self._looks[look.key]

    def look_steps(self, look: Look):
        """Make a mood's materials a piece at a time (a generator), so a stage change never stalls a frame."""
        if look.key in self._looks:
            return
        ctx = self.ctx
        got = dict(markings=markings(ctx, look), facades=[], boards=[])
        got["asphalt"] = asphalt(ctx, look.wet)
        yield
        got["verge"] = verge(ctx, look.wet)
        yield
        textures_ = self.__dict__.setdefault("_facade_tex", {})
        for seed, palette, wall, glass, busy, metallic, rough in self.FACADES:
            tex = textures_.get(seed)
            if tex is None:
                base, glow = facade_images(seed, palette, wall, glass, busy)
                tex = textures_[seed] = (textures.from_array(ctx, base, repeat=True),
                                         textures.from_array(ctx, glow, repeat=True))
                yield
            got["facades"].append(Material(f"facade{seed}", base_color_tex=tex[0], emissive_tex=tex[1],
                                           emissive=(255, 255, 255), emissive_strength=1.4 * look.windows,
                                           metallic=metallic, roughness=rough))
        for i, lines in enumerate(look.boards):
            got["boards"].append(glowing(sign_texture(ctx, lines, (PINK, CYAN, AMBER)[i % 3])))
            yield
        self._looks[look.key] = got


# ---------------------------------------------------------------------------- one stage
class Group:
    """Copies of one mesh in one material along a stage, sorted by distance so a stretch is a slice."""

    __slots__ = ("mesh", "material", "d", "mats", "tints", "ahead", "behind")

    def __init__(self, mesh_, material, d, mats, tints, ahead, behind):
        order = np.argsort(d, kind="stable")
        self.mesh, self.material = mesh_, material
        self.d = np.asarray(d, np.float64)[order]
        self.mats = np.asarray(mats, np.float64)[order]
        self.tints = None if tints is None else np.asarray(tints, np.float32)[order]
        self.ahead, self.behind = ahead, behind

    def between(self, lo: float, hi: float):
        a, b = np.searchsorted(self.d, (lo, hi))
        if b <= a:
            return None, None
        return self.mats[a:b], (None if self.tints is None else self.tints[a:b])


class _Collect:
    def __init__(self):
        self.items: dict = {}

    def add(self, mesh_, material, d, mats, tints=None, ahead=900.0, behind=60.0) -> None:
        mats = np.asarray(mats, np.float64).reshape(-1, 4, 4)
        d = np.broadcast_to(np.asarray(d, np.float64), (len(mats),))
        key = (id(mesh_), id(material), ahead, behind)
        slot = self.items.setdefault(key, [mesh_, material, [], [], [], ahead, behind])
        slot[2].append(d)
        slot[3].append(mats)
        slot[4].append(np.broadcast_to(np.asarray((1.0, 1.0, 1.0, 1.0) if tints is None else tints, np.float32),
                                       (len(mats), 4)))

    def groups(self) -> list[Group]:
        out = []
        for mesh_, material, ds, mats, tints, ahead, behind in self.items.values():
            t = np.concatenate(tints)
            out.append(Group(mesh_, material, np.concatenate(ds), np.concatenate(mats), None if (t == 1.0).all() else t,
                             ahead, behind))
        return out


class Stage:
    """One stage in 3D: its path, what stands along it and its road pieces (meshed on demand)."""

    def __init__(self, ctx, lib: Library, track, stage: int, start=(0.0, 0.0, 0.0, 0.0)):
        self.ctx = ctx
        self.lib = lib
        self.track = track
        self.number = stage
        self.look = look_for(stage)
        self.path = Path(track, start)
        self.length = track.length
        self.mats: dict = {}
        self.groups: list[Group] = []
        self.lamp_d = np.zeros(0)
        self.lamp_pos = np.zeros((0, 3))
        self.chunks: dict = {}
        self.bounds = sorted(set(list(range(0, self.path.n, CHUNK)) + [self.path.n] +
                                 list(range(self.path.n + CHUNK, self.path.count - 1, CHUNK)) + [self.path.count - 1]))
        self._gate_mats: list = []
        self.seed = (track.n * 7919 + int(abs(sum(track.curve)) * 1000) + stage * 104729) % (2 ** 32)

    def build(self):
        """Lay the stage out a piece at a time (a generator: one step per frame while driving)."""
        yield from self.lib.look_steps(self.look)
        self.mats = self.lib.look(self.look)
        c = _Collect()
        self._lamps(c)
        yield
        yield from self._props(c)
        yield from self._gates(c)
        yield from self._city(c)
        self._skyline(c)
        self.groups = c.groups()
        yield

    def build_now(self) -> Stage:
        for _ in self.build():
            pass
        return self

    # ------------------------------------------------------------------ layout
    def _sample_rows(self, rows):
        rows = np.asarray(rows, np.int64)
        return self.path.pos[rows], self.path.head[rows], self.path.pitch[rows]

    def _lamps(self, c: _Collect) -> None:
        lib = self.lib
        rows = np.arange(11, self.path.n + 1, LAMP_EVERY)
        p, h, _ = self._sample_rows(rows)
        d = rows * SEG
        lights_d, lights_p = [], []
        for side in (-1, 1):
            base = BARRIER + 0.38
            c.add(lib.cube, lib.steel, d, poses(p, h, None, side * base, 0.92 + 4.3, size=(0.22, 8.6, 0.22)), ahead=700)
            c.add(lib.cube, lib.steel, d, poses(p, h, None, side * (base - 3.35), 9.4, size=(6.7, 0.16, 0.16)),
                  ahead=700)
            heads = poses(p, h, None, side * (base - 6.6), 9.3)
            c.add(lib.lamp_head, lib.lamp_glow, d, heads, ahead=700)
            lights_d.append(d)
            lights_p.append(heads[:, :3, 3] - np.array([0.0, 0.4, 0.0]))
        order = np.argsort(np.concatenate(lights_d), kind="stable")
        self.lamp_d = np.concatenate(lights_d)[order]
        self.lamp_pos = np.concatenate(lights_p)[order]

    def _props(self, c: _Collect) -> None:
        lib, mats = self.lib, self.mats
        rng = np.random.default_rng(self.seed)
        for k, seg in enumerate(sorted(self.track.props)):
            if k % 150 == 149:
                yield
            for key, off, _solid in self.track.props[seg]:
                if key == "gate":
                    continue
                d = seg * SEG
                p, h, ph = self.path.sample(d)
                lat = float(lateral(off))
                side = 1.0 if off > 0 else -1.0
                if key == "palm":
                    c.add(lib.palm, lib.palm_mat, d, poses(p, h, None, lat, 0.0, yaw=rng.uniform(0, math.tau)))
                elif key == "post":
                    c.add(lib.cube, lib.steel, d, poses(p, h, None, lat, 1.5, size=(0.12, 3.0, 0.12)))
                    c.add(lib.cube, lib.neon, d, poses(p, h, None, lat, 3.3, size=(0.3, 0.9, 0.3)),
                          lin(CYAN if side > 0 else PINK))
                elif key == "pylon":
                    c.add(lib.cone, lib.cone_mat, d, poses(p, h, ph, lat, 0.0, yaw=rng.uniform(0, math.tau)),
                          ahead=400)
                elif key in ("chev_l", "chev_r"):
                    direction = 1 if key == "chev_r" else -1
                    c.add(lib.cube, lib.steel, d, poses(p, h, None, lat, 0.95, size=(0.14, 1.9, 0.14)), ahead=500)
                    c.add(lib.card, lib.chevrons[direction], d,
                          poses(p, h, None, lat, 2.3, yaw=-side * 0.2, size=(2.4, 1.2, 1.0)), ahead=500)
                elif key == "sign":
                    yaw = side * 0.42
                    anchor = poses(p, h, None, lat, 0.0, yaw=yaw)[0]
                    for x in (0.7, 8.5):
                        c.add(lib.cube, lib.steel, d, anchor @ m3.translate(side * x, 3.4, 0) @ m3.scale(0.3, 6.8, 0.3))
                    c.add(lib.cube, lib.dark, d, anchor @ m3.translate(side * 4.6, 6.6, 0.0) @ m3.scale(9.4, 3.8, 0.3))
                    board = mats["boards"][int(rng.integers(len(mats["boards"])))]
                    c.add(lib.card, board, d, anchor @ m3.translate(side * 4.6, 6.6, 0.16) @ m3.scale(9.0, 3.4, 1.0))

    def _gates(self, c: _Collect) -> None:
        lib, track = self.lib, self.track
        n = len(track.gates)
        reach = BARRIER - 0.5
        for k, g in enumerate(track.gates):
            final = k == n - 1
            d = g * SEG
            p, h, _ = self.path.sample(d)
            if final:
                lines = ((f"STAGE {self.number}", 64), ("FINISH", 104))
            else:
                lines = (("CHECKPOINT", 92), (f"{k + 1} OF {n}", 60))
            mat = glowing(sign_texture(self.ctx, lines, AMBER if final else CYAN), 4.0)
            self._gate_mats.append(mat)
            yield
            for side in (-1, 1):
                c.add(lib.cube, lib.steel, d, poses(p, h, None, side * reach, 4.0, size=(0.6, 8.0, 0.6)), ahead=1200)
            c.add(lib.cube, lib.steel, d, poses(p, h, None, 0.0, 7.75, size=(reach * 2 + 0.6, 0.7, 0.7)), ahead=1200)
            c.add(lib.cube, lib.neon, d, poses(p, h, None, 0.0, 7.32, size=(reach * 2, 0.12, 0.12)),
                  lin(AMBER if final else CYAN), ahead=1200)
            c.add(lib.cube, lib.dark, d, poses(p, h, None, 0.0, 6.0, size=(10.6, 3.0, 0.3)), ahead=1200)
            c.add(lib.card, mat, d, poses(p, h, None, 0.0, 6.0, size=(10.0, 2.5, 1.0)) @ m3.translate(0, 0, 0.32),
                  ahead=1200)

    def _city(self, c: _Collect) -> None:
        lib, mats = self.lib, self.mats
        rng = np.random.default_rng(self.seed + 1)
        sizes = lib.TOWER_SIZES
        step = 15
        for i in range(0, self.path.n, step):
            if i % 600 == 0 and i:
                yield
            for side in (-1, 1):
                if rng.random() < 0.3:
                    continue
                k = int(rng.integers(len(sizes)))
                w, ht, dp = sizes[k]
                d = (i + rng.uniform(0, step)) * SEG
                p, h, _ = self.path.sample(d)
                lat = side * (BARRIER + 26 + w / 2 + rng.uniform(0, 100))
                x, z = p[0] + math.cos(h) * lat, p[2] + math.sin(h) * lat
                if not self.path.clear(x, z, 0.72 * max(w, dp)):
                    continue
                base = p[1] - 3.0
                m = poses(p, h, None, lat, base - p[1] + ht / 2)[0]
                f = int(rng.integers(len(mats["facades"])))
                c.add(lib.towers[k], mats["facades"][f], d, m)
                # the highway is raised: the towers go on down to the streets far below
                c.add(lib.cube, lib.dark, d, m @ m3.translate(0, -ht / 2 - 20, 0) @ m3.scale(w, 40, dp))
                if ht > 60:
                    c.add(lib.cube, lib.neon, d, m @ m3.translate(0, ht / 2 + 0.4, 0) @ m3.scale(0.8), lin(RED, 1.4))
                if rng.random() < 0.35:
                    colour = lin(PINK if rng.random() < 0.5 else CYAN)
                    for dz in (-dp / 2, dp / 2):
                        c.add(lib.cube, lib.neon, d, m @ m3.translate(-side * w / 2, 0, dz) @ m3.scale(0.5, ht, 0.5),
                              colour)
                if rng.random() < 0.14:
                    board = mats["boards"][int(rng.integers(len(mats["boards"])))]
                    y = rng.uniform(10, min(24.0, ht - 4)) - ht / 2
                    c.add(lib.card, board, d, m @ m3.translate(-side * (w / 2 + 0.05), y, 0)
                          @ m3.rotate_y(-side * math.pi / 2) @ m3.scale(12.0, 4.0, 1.0))

    def _skyline(self, c: _Collect) -> None:
        lib, mats = self.lib, self.mats
        rng = np.random.default_rng(self.seed + 2)
        for i in range(0, self.path.n + EXTRA // 2, 110):
            for side in (-1, 1):
                d = i * SEG
                p, h, _ = self.path.sample(d)
                lat = side * rng.uniform(240, 640)
                x, z = p[0] + math.cos(h) * lat, p[2] + math.sin(h) * lat
                if not self.path.clear(x, z, 60.0):
                    continue
                ht = rng.uniform(90, 320)
                m = poses(p, h, None, lat, ht / 2 - 6.0, yaw=rng.uniform(0, 1.5), size=(rng.uniform(0.7, 1.3), ht, 1.0))
                f = int(rng.integers(len(mats["facades"])))
                c.add(lib.far_tower, mats["facades"][f], d, m, ahead=1700, behind=400)

    # ------------------------------------------------------------------ road pieces
    def chunk_range(self, lo: float, hi: float) -> list[int]:
        """Indices of the road pieces that overlap [lo, hi] (world units)."""
        b = self.bounds
        a = max(0, int(np.searchsorted(b, lo / SEG, side="right")) - 1)
        z = min(len(b) - 1, int(np.searchsorted(b, hi / SEG, side="left")))
        return list(range(a, z))

    def chunk(self, k: int):
        """Road piece ``k`` (built on first use): (origin, {mesh name: Mesh})."""
        got = self.chunks.get(k)
        if got is None:
            got = self.chunks[k] = self._mesh_chunk(self.bounds[k], self.bounds[k + 1])
        return got

    def drop_chunks(self, keep) -> None:
        for k in [k for k in self.chunks if k not in keep]:
            for m in self.chunks.pop(k)[1].values():
                m.release()

    def _mesh_chunk(self, i0: int, i1: int):
        origin, parts = self.chunk_data(i0, i1)
        return origin, {name: mesh.Mesh(self.ctx, data, name) for name, data in parts.items()}

    def chunk_data(self, i0: int, i1: int):
        """The road between segments ``i0`` and ``i1``: (origin, {name: MeshData}), positions relative to origin.

        ``road`` is the asphalt, ``verge`` the paved verges, ``barrier`` the concrete walls and ``marks`` the
        kerbs, lane paint and neon, which share one material.
        """
        path = self.path
        rows = np.arange(i0, i1 + 1)
        origin = path.pos[i0].copy()
        P = path.pos[rows] - origin
        h = path.head[rows]
        R = np.stack([np.cos(h), np.zeros_like(h), np.sin(h)], axis=1)
        D = rows * SEG_M
        L = i1 - i0
        road, side_, wall, marks = [], [], [], []
        _strips(P, R, D, [0], L, (-ROAD_HALF, 0.0), (ROAD_HALF, 0.0), (-ROAD_HALF / 8, ROAD_HALF / 8), 1 / 8, road)
        for s in (-1, 1):
            a, b = (s * KERB[1], 0.0), (s * BARRIER, 0.0)
            if s < 0:
                a, b = b, a
            _strips(P, R, D, [0], L, a, b, (a[0] / 6, b[0] / 6), 1 / 6, side_)
            _profile(P, R, D, 0, L, [(BARRIER, 0.0), (BARRIER + 0.08, 0.28), (BARRIER + 0.24, 0.92),
                                     (BARRIER + 0.52, 0.92), (BARRIER + 0.62, 0.0)], s, 0.5, 1 / 4, wall)
            # neon along the barrier top, pink on the left and cyan on the right
            slot = _u(MARK_CYAN if s > 0 else MARK_PINK)
            for (x0, y0), (x1, y1) in (((0.2, 0.84), (0.2, 0.94)), ((0.2, 0.94), (0.34, 0.94))):
                a, b = (s * (BARRIER + x0), y0), (s * (BARRIER + x1), y1)
                if s < 0:
                    a, b = b, a
                _strips(P, R, D, [0], L, a, b, slot, 0.0, marks)
            # edge line and kerb, alternating colours every three segments as on the classic road
            a, b = (s * (LAT - 0.1), 0.012), (s * (LAT + 0.1), 0.012)
            if s < 0:
                a, b = b, a
            _strips(P, R, D, [0], L, a, b, _u(MARK_PAINT), 0.0, marks)
            a, b = (s * KERB[0], 0.02), (s * KERB[1], 0.02)
            if s < 0:
                a, b = b, a
            for j in range(i0 - i0 % 3, i1, 3):        # whole blocks in one go, cut ones at the ends alone
                lo, hi = max(j, i0), min(j + 3, i1)
                if hi - lo < 3 and hi > lo:
                    _strips(P, R, D, [lo - i0], hi - lo, a, b, _u(MARK_KERB_A if (j // 3) % 2 == 0 else MARK_KERB_B),
                            0.0, marks)
            for parity, slot in ((0, MARK_KERB_A), (1, MARK_KERB_B)):
                full = [j - i0 for j in range(i0 - i0 % 3, i1, 3) if j >= i0 and j + 3 <= i1 and (j // 3) % 2 == parity]
                _strips(P, R, D, full, 3, a, b, _u(slot), 0.0, marks)
            # lane dashes: 2 segments of paint, 4 of gap
            x = LAT * 0.33
            starts = [j - i0 for j in range(i0 - i0 % 6, i1, 6) if j >= i0 and j + 2 <= i1]
            a, b = (s * x - 0.08, 0.012), (s * x + 0.08, 0.012)
            _strips(P, R, D, starts, 2, a, b, _u(MARK_PAINT), 0.0, marks)
        out = {}
        for name, parts in (("road", road), ("verge", side_), ("barrier", wall), ("marks", marks)):
            data = _join(parts)
            if data is not None:
                out[name] = data
        return origin, out

    def release(self) -> None:
        self.drop_chunks(())
        for mat in self._gate_mats:
            tex = mat.emissive_tex
            if tex is not None:
                getattr(tex, "gl", tex).release()
        self._gate_mats.clear()
