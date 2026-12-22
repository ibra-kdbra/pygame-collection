"""Spectre Hunter's world for the engine: six looks, and stages built in 3D from the game's own tile maps.

The game stays a side view on the line z = 0: x runs along the stage, y is up and the camera looks from +z. One
tile is one metre (40 of the classic window's pixels), so the hunter stands 1.85 m tall to the top of the hat, runs
7.3 m/s and jumps 3.5 m. Solid tiles become blocks 3.2 m deep round the play line, with their tops lit by the moon
behind them; each stage's town, crypt or hall stands further back (``backdrops3d``), and the figures are in
``cast3d``.

A moon behind the scene is the point of the lighting: every edge you can stand on catches it, the fronts stay dark,
and the warm colours on screen are the lamps, the hunter's lantern and what it hits.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.material import Material, srgb_to_linear
from . import levels as L
from .surfaces3d import SPAN

M = float(L.TILE)              # classic pixels per metre: one tile is one metre
BACK, FRONT = -2.2, 1.0        # solid tiles reach from here to here in depth; the play line is z = 0
WALL = -6.4                    # the back wall of the indoor stages
VIEW_W, VIEW_H = 32.0, 18.0    # metres of stage on screen, as in the classic window (1280 x 720)
CAM_DIST = 28.0


def lin(c, k: float = 1.0) -> tuple:
    return (srgb_to_linear(c[0]) * k, srgb_to_linear(c[1]) * k, srgb_to_linear(c[2]) * k, 1.0)


def world(m, x: float, y: float) -> tuple[float, float]:
    """A point of a stage in the game's pixels (y down from the top row), in metres (y up from the bottom row)."""
    return x / M, m.rows - y / M


# ---------------------------------------------------------------------------- looks
@dataclass(frozen=True)
class Look:
    """A stage's light and colours. ``theme`` is its name in levels.STAGES."""

    theme: str
    name: str
    interior: bool
    zenith: tuple               # the painted sky (sRGB): overhead, at the horizon, and haze glowing along it
    horizon: tuple
    glow: tuple
    brightness: float           # of the sky and the light it gives
    stars: float
    moon: tuple                 # the moon on screen: across 0..1, down 0..1, and its size as a share of the height
    moonlight: tuple            # its light: colour, strength, degrees up, degrees round (-90 is straight behind)
    fill: tuple                 # soft light on what faces you: colour and strength
    fog: tuple
    density: float
    lamp: tuple                 # the colour of the stage's lamps, and of its lit windows
    side: tuple                 # (surface, colour) of what the ground is made of, seen from the front
    top: tuple                  # (surface, colour) of what you walk on
    trim: tuple                 # (surface, colour) of the lip along every edge
    wood: tuple                 # colour of platforms and ladders
    accent: tuple               # the stage's second colour: its menu card, crystals, glass
    mist: float                 # how thick the mist cards are
    post: dict = field(default_factory=dict)


LOOKS = (
    Look("town", "Lamplit streets", False, (16, 20, 66), (88, 64, 132), (150, 92, 140), 2.0, 1.2,
         (0.76, 0.2, 0.2), ((196, 210, 255), 4.6, 46, -62), ((166, 166, 206), 0.95), (70, 62, 122), 0.02, (255, 180, 92),
         ("masonry", (150, 152, 188)), ("cobble", (150, 154, 188)), ("masonry", (170, 174, 208)), (150, 100, 66),
         (255, 190, 90), 0.5, dict(exposure=1.2, saturation=1.08, tint=(1.0, 0.98, 1.05))),
    Look("graveyard", "Whispering graves", False, (6, 24, 40), (48, 104, 100), (90, 150, 128), 1.8, 0.9,
         (0.76, 0.22, 0.2), ((206, 238, 232), 4.4, 44, -62), ((150, 176, 176), 0.95), (50, 92, 86), 0.024, (255, 196, 110),
         ("earth", (190, 164, 142)), ("turf", (132, 168, 108)), ("turf", (120, 160, 100)), (126, 104, 82),
         (140, 240, 180), 0.9, dict(exposure=1.2, saturation=1.02, tint=(0.96, 1.03, 0.99))),
    Look("manor", "Hollow manor", True, (30, 22, 48), (92, 70, 104), (110, 70, 90), 1.15, 0.0,
         (0.7, 0.2, 0.0), ((190, 200, 255), 1.3, 40, 118), ((196, 168, 172), 0.62), (62, 34, 50), 0.016, (255, 176, 96),
         ("masonry", (150, 118, 116)), ("planks", (168, 118, 84)), ("planks", (150, 100, 72)), (156, 92, 58),
         (255, 150, 90), 0.25, dict(exposure=1.2, saturation=1.1, tint=(1.05, 0.98, 0.98))),
    Look("roofs", "Clockwork roofs", False, (8, 16, 56), (64, 98, 168), (110, 140, 200), 2.1, 1.6,
         (0.8, 0.16, 0.18), ((210, 224, 255), 4.6, 48, -58), ((150, 168, 204), 0.95), (58, 84, 142), 0.018, (255, 198, 110),
         ("masonry", (146, 158, 178)), ("slate", (128, 164, 172)), ("slate", (140, 176, 182)), (146, 110, 74),
         (110, 230, 220), 0.7, dict(exposure=1.2, saturation=1.06, tint=(0.97, 1.0, 1.05))),
    Look("vaults", "The deep vaults", True, (10, 24, 36), (40, 78, 92), (40, 90, 100), 1.0, 0.0,
         (0.7, 0.2, 0.0), ((170, 214, 236), 1.2, 42, 115), ((142, 172, 184), 0.62), (24, 54, 66), 0.022, (110, 220, 255),
         ("masonry", (150, 160, 162)), ("flags", (160, 166, 160)), ("masonry", (166, 172, 166)), (122, 108, 88),
         (120, 230, 255), 0.6, dict(exposure=1.25, saturation=1.04, tint=(0.95, 1.02, 1.04))),
    Look("finale", "Moonlit reckoning", False, (30, 16, 84), (150, 84, 164), (210, 120, 190), 2.2, 1.6,
         (0.7, 0.25, 0.42), ((236, 224, 255), 4.2, 44, -66), ((190, 164, 208), 0.8), (112, 72, 156), 0.018, (255, 206, 240),
         ("masonry", (176, 170, 204)), ("marble", (214, 206, 226)), ("marble", (222, 214, 232)), (178, 162, 208),
         (255, 170, 230), 0.7, dict(exposure=1.2, saturation=1.06, tint=(1.02, 0.97, 1.05))),
)
BY_THEME = {look.theme: look for look in LOOKS}


# the floors that mirror what stands on them: roughness, and how much of the mirror shows
MIRROR = {"town": (0.3, 0.9), "manor": (0.22, 0.8), "vaults": (0.26, 0.9), "finale": (0.16, 0.9)}


def soften(c, k: float = 0.3) -> tuple:
    """A lamp's light: its colour washed towards white, as flames look warmer than what they light."""
    return tuple(int(v + (255 - v) * k) for v in c)


def environment(ctx, look: Look, size=(1024, 512), samples: int = 64):
    """A look's painted sky and the light it gives; the moon you see is drawn apart (``Stage.sky``), lower than the
    light it casts, so shadows stay short."""
    from ...engine.environment import Environment

    colour, strength, up, around = look.moonlight
    env = Environment.night(ctx, zenith=look.zenith, horizon=look.horizon, glow=look.glow,
                            ground=tuple(int(c * 0.35) for c in look.side[1]), moon_elevation=math.radians(up),
                            moon_azimuth=math.radians(around), moon_color=colour, moon_intensity=strength,
                            stars=look.stars, brightness=look.brightness, size=size, samples=samples)
    env.sun_disc = False
    # the fill: light with no source of its own, strongest from above the camera, so fronts keep their relief
    tone, k = look.fill
    c = np.array(lin(tone, k)[:3], np.float32)
    env.sh[0] += c * 1.9
    env.sh[1] += c * 0.45
    env.sh[2] += c * 0.8
    env.sh[3] -= c * 0.25
    return env


# ---------------------------------------------------------------------------- building
@lru_cache(maxsize=512)
def _tube(profile: tuple, sides: int, caps: bool = True, turn: float = 0.0) -> mesh.MeshData:
    """The same few tubes come up again and again (every spike, every rung): made once, then moved into place."""
    return mesh.tube(profile, sides, caps, turn)


@lru_cache(maxsize=64)
def _ball(r: float, seg: int) -> mesh.MeshData:
    return mesh.sphere(r, seg, max(6, seg // 2))


class Build:
    """Collects boxes, roofs, tubes and other pieces by material name, then merges each into one mesh."""

    def __init__(self):
        self.parts: dict[str, list] = {}

    def add(self, mat: str, data, matrix=None, shade=None) -> None:
        if matrix is not None:
            data = data.transformed(matrix)
        if shade is not None:
            data = data.shaded(shade)
        self.parts.setdefault(mat, []).append(data)

    def box(self, mat: str, x0, x1, y0, y1, z0, z1, shade=None, turn: float = 0.0) -> None:
        """A box between two corners, its texture laid out in metres (``turn``: rolled about its middle)."""
        d = mesh.box(x1 - x0, y1 - y0, z1 - z0, uv_scale=1.0)
        d.uvs += np.float32((x0 * 0.37 + z0 * 0.61, y0 * 0.53))          # so neighbours don't look stamped
        at = m3.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
        self.add(mat, d, at @ m3.rotate_z(turn) if turn else at, shade)

    def beam(self, mat: str, a, b, w: float, d: float) -> None:
        """A square beam from one point to another in the plane facing you, ``w`` wide and ``d`` deep."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        v = b - a
        box = mesh.box(w, float(np.linalg.norm(v)), d, uv_scale=1.0)
        self.add(mat, box, m3.translate(*((a + b) / 2)) @ m3.rotate_z(math.atan2(-v[0], v[1])))

    def tube(self, mat: str, profile, x=0.0, y=0.0, z=0.0, sides: int = 8, turn: float = 0.0, caps=True) -> None:
        self.add(mat, _tube(tuple(profile), sides, caps, turn), m3.translate(x, y, z))

    def ball(self, mat: str, r: float, x, y, z, seg: int = 12) -> None:
        self.add(mat, _ball(r, seg), m3.translate(x, y, z))

    def rod(self, mat: str, a, b, r: float, r1: float | None = None, sides: int = 6) -> None:
        """A round bar between two points (tapering to ``r1``)."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        v = b - a
        n = float(np.linalg.norm(v))
        r1 = r if r1 is None else r1
        self.add(mat, _tube(((0, r, r), (n, r1, r1)), sides), m3.translate(*a) @ aim_y(v / max(n, 1e-9)))

    def roof(self, mat: str, gable: str, x0, x1, y, z0, z1, h: float, along_x: bool, over: float = 0.3) -> None:
        """A pitched roof on a box from (x0, z0) to (x1, z1) at height ``y``: its ridge runs along x or towards
        you, its two slopes overhang by ``over``, and ``gable`` fills the two ends."""
        if along_x:
            w, d = x1 - x0 + over * 1.2, (z1 - z0) / 2
        else:
            w, d = z1 - z0 + over * 1.2, (x1 - x0) / 2
        slope = math.hypot(d, h)
        down = (d + over) / d
        parts = []
        for side in (1.0, -1.0):
            # a slab leaning from the ridge (0, h) down past the eaves (d, 0)
            s = mesh.box(w, 0.12, slope * down, uv_scale=1.0)
            ang = math.atan2(h, d)
            mid = down * 0.5
            place = m3.translate(0, h * (1 - mid) + 0.06, d * mid) @ m3.rotate_x(ang)
            parts.append(s.transformed(m3.rotate_y(0.0 if side > 0 else math.pi) @ place))
        roof = mesh.merge(parts)
        tri = mesh.MeshData([(0, 0, d), (0, 0, -d), (0, h, 0)], None, [(0, 0), (2 * d, 0), (d, h)], [0, 1, 2])
        ends = [tri.transformed(m3.translate((w - over * 1.2) / 2, 0, 0)),
                tri.transformed(m3.rotate_y(math.pi) @ m3.translate((w - over * 1.2) / 2, 0, 0))]
        at = m3.translate((x0 + x1) / 2, y, (z0 + z1) / 2) @ (m3.identity() if along_x else m3.rotate_y(math.pi / 2))
        self.add(mat, roof, at)
        for e in ends:
            self.add(gable, e, at)

    def quad(self, mat: str, a, b, c, d, uv=((0, 1), (1, 1), (1, 0), (0, 0)), shade=None) -> None:
        """A flat four-cornered sheet, corners anticlockwise from the bottom left as seen from its front."""
        self.add(mat, mesh.MeshData([a, b, c, d], None, uv, [0, 1, 2, 0, 2, 3]), None, shade)

    def meshes(self) -> dict:
        return {k: mesh.merge(v) for k, v in self.parts.items()}


def aim_y(d) -> np.ndarray:
    """A turn that points the +y axis along the unit vector ``d``."""
    return lay((0.0, 0.0, 0.0), d)


def lay(a, d) -> np.ndarray:
    """The matrix that stands the +y axis along the unit vector ``d`` at the point ``a``. (Plain arithmetic: every
    limb and ribbon of every figure goes through it each frame.)"""
    x, y, z = float(d[0]), float(d[1]), float(d[2])
    if abs(z) < 0.9:                                        # d x (0, 0, 1)
        n = math.hypot(x, y)
        p, q, r = y / n, -x / n, 0.0
    else:                                                   # d x (1, 0, 0)
        n = math.hypot(y, z)
        p, q, r = 0.0, z / n, -y / n
    return np.array([[p, x, q * z - r * y, a[0]], [q, y, r * x - p * z, a[1]], [r, z, p * y - q * x, a[2]],
                     [0.0, 0.0, 0.0, 1.0]], np.float32)


# ---------------------------------------------------------------------------- terrain from the tile map
def _solid(m) -> np.ndarray:
    """rows x cols: which cells are solid stone (crumbling floors are drawn on their own)."""
    return np.array([np.frombuffer(bytes(row), np.uint8) for row in m.grid]) == L.T_STONE


def _near_air(solid: np.ndarray, reach: int = 5) -> np.ndarray:
    """(rows + 1) x (cols + 1) corners: how many cells each is from open air (0 on a surface), up to ``reach``.
    Cells beyond the map count as solid."""
    r, c = solid.shape
    air = np.zeros((r + 2, c + 2), bool)
    air[1:-1, 1:-1] = ~solid
    touch = air[:-1, :-1] | air[1:, :-1] | air[:-1, 1:] | air[1:, 1:]
    dist = np.where(touch, 0, reach).astype(np.float32)
    for k in range(1, reach):
        grown = touch.copy()
        grown[1:] |= touch[:-1]
        grown[:-1] |= touch[1:]
        wide = grown.copy()
        wide[:, 1:] |= grown[:, :-1]
        wide[:, :-1] |= grown[:, 1:]
        dist[wide & ~touch & (dist > k)] = k
        touch = wide
    return dist


def ceiling(solid: np.ndarray) -> np.ndarray:
    """Which solid cells hang from the top of the map: the indoor stages' roof, which reaches back to the wall."""
    return np.logical_and.accumulate(solid, axis=0)


class _Quads:
    """Gathers unlinked quads quickly: one material's faces of a stage."""

    def __init__(self):
        self.p, self.n, self.uv, self.k = [], [], [], []

    def add(self, corners, normal, uvs, shades) -> None:
        """Corners anticlockwise from the bottom left, seen from the front."""
        self.p.append(corners)
        self.n.append(normal)
        self.uv.append(uvs)
        self.k.append(shades)

    def data(self) -> mesh.MeshData | None:
        if not self.p:
            return None
        n = len(self.p)
        idx = (np.arange(n)[:, None] * 4 + np.array([0, 1, 2, 0, 2, 3])[None]).reshape(-1)
        return mesh.MeshData(np.array(self.p, np.float32).reshape(-1, 3), np.repeat(np.array(self.n, np.float32), 4, 0),
                             np.array(self.uv, np.float32).reshape(-1, 2), idx).shaded(
                                 np.array(self.k, np.float32).reshape(-1))


def depth_shade(d, interior: bool = False) -> np.ndarray:
    """How bright a front face is ``d`` metres in from the open air: full at an edge, near black deep inside."""
    d = np.asarray(d, np.float32)
    return 0.2 + 0.8 * np.exp(-d * 0.3) if interior else 0.14 + 0.86 * np.exp(-d * 0.42)


def terrain_data(m, c0: int, c1: int, interior: bool) -> dict:
    """Columns ``c0``..``c1`` of a stage's solid tiles: {"side", "top", "street", "trim", "pit"} meshes, in metres from the
    stage's bottom left corner.

    "street" is the ground line's own surface: every stage's main floor, which may shine and mirror what stands on it.
    Fronts fade to black away from the open air, so the masses you can't enter stay quiet. A pit shows its back
    wall falling away into the dark.
    """
    solid = _solid(m)
    rows, cols = solid.shape
    near = _near_air(solid, 9)
    roof = ceiling(solid) if interior else np.zeros_like(solid)
    side, top, street, pit = _Quads(), _Quads(), _Quads(), _Quads()
    b = Build()
    at = lambda r, c: solid[r, c] if 0 <= r < rows and 0 <= c < cols else r >= rows or r < 0 and interior  # noqa: E731
    for c in range(max(0, c0), min(cols, c1)):
        for r in range(rows):
            x0, x1, y0, y1 = float(c), c + 1.0, float(rows - r - 1), float(rows - r)
            if not solid[r, c]:
                continue
            k = depth_shade([near[r + 1, c], near[r + 1, c + 1], near[r, c + 1], near[r, c]], interior)
            side.add([(x0, y0, FRONT), (x1, y0, FRONT), (x1, y1, FRONT), (x0, y1, FRONT)], (0, 0, 1),
                     [(x0, -y0), (x1, -y0), (x1, -y1), (x0, -y1)], k)
            back = WALL if roof[r, c] else BACK
            if not at(r - 1, c) and r > 0 or r == 0 and not interior:
                (street if y1 == L.GROUND_ROWS else top).add([(x0, y1, FRONT), (x1, y1, FRONT), (x1, y1, back), (x0, y1, back)], (0, 1, 0),
                                                             [(x0, FRONT), (x1, FRONT), (x1, back), (x0, back)],
                                                             (1.0, 1.0, 1.0, 1.0))
            if r + 1 < rows and not solid[r + 1, c]:
                side.add([(x0, y0, back), (x1, y0, back), (x1, y0, FRONT), (x0, y0, FRONT)], (0, -1, 0),
                         [(x0, back), (x1, back), (x1, FRONT), (x0, FRONT)], (0.4, 0.4, 0.9, 0.9))
            for dc, x, n in ((-1, x0, (-1, 0, 0)), (1, x1, (1, 0, 0))):
                if 0 <= c + dc < cols and not solid[r, c + dc]:
                    z0, z1 = (back, FRONT) if dc < 0 else (FRONT, back)
                    kk = [depth_shade(near_open(solid, rr, c + dc)) for rr in (r + 1, r)]
                    side.add([(x, y0, z0), (x, y0, z1), (x, y1, z1), (x, y1, z0)], n,
                             [(z0 * dc, -y0), (z1 * dc, -y0), (z1 * dc, -y1), (z0 * dc, -y1)],
                             (kk[0], kk[0], kk[1], kk[1]))
                    if r == rows - 1:           # and on down past the bottom of the map, into the dark
                        side.add([(x, -9.0, z0), (x, -9.0, z1), (x, y0, z1), (x, y0, z0)], n,
                                 [(z0 * dc, 9.0), (z1 * dc, 9.0), (z1 * dc, -y0), (z0 * dc, -y0)], (0, 0, kk[0], kk[0]))
    # the lip along every walkable edge, one piece per run of tiles
    for r in range(1, rows):
        c = max(0, c0)
        while c < min(cols, c1):
            if solid[r, c] and not solid[r - 1, c]:
                e = c
                while e < min(cols, c1) and solid[r, e] and not solid[r - 1, e]:
                    e += 1
                y = float(rows - r)
                left = c > 0 and not solid[r, c - 1]
                right = e < cols and not solid[r, e]
                b.box("trim", c - 0.07 * left, e + 0.07 * right, y - 0.2, y + 0.012, FRONT - 0.02, FRONT + 0.1)
                c = e
            else:
                c += 1
    # pits: a dark back wall under the street behind, and nothing below
    ground = rows - L.GROUND_ROWS
    for c in range(max(0, c0), min(cols, c1)):
        if not solid[ground:, c].any():
            y = float(L.GROUND_ROWS)
            z = BACK
            for k in range(12):                       # on past the bottom of the map, as you see down into it
                a0, a1 = 0.1 + max(0.02, 0.62 ** k - 0.1), 0.1 + max(0.02, 0.62 ** (k + 1) - 0.1)
                pit.add([(c, y - k - 1, z), (c + 1, y - k - 1, z), (c + 1, y - k, z), (c, y - k, z)], (0, 0, 1),
                        [(c, -(y - k - 1)), (c + 1, -(y - k - 1)), (c + 1, -(y - k)), (c, -(y - k))],
                        (a1 - 0.1, a1 - 0.1, a0 - 0.1, a0 - 0.1))
    out = {"side": side.data(), "top": top.data(), "street": street.data(), "pit": pit.data(), **b.meshes()}
    return {k: v for k, v in out.items() if v is not None}


def near_open(solid: np.ndarray, corner_row: int, c: int) -> float:
    """How far below the open air a point on the wall of a shaft is: 0 beside anything above ground level, growing
    down a pit so its walls fade as you look in."""
    rows = solid.shape[0]
    ground = rows - L.GROUND_ROWS
    return max(0.0, corner_row - ground) * (0.0 if solid[ground:, c].any() else 0.9)


def runs(m, tile_id: int, c0: int, c1: int):
    """Every horizontal run of one tile: (row, first column, one past the last), as (r, c, e)."""
    for r in range(m.rows):
        c = c0
        while c < c1:
            if m.get(c, r) == tile_id:
                e = c
                while e < c1 and m.get(e, r) == tile_id:
                    e += 1
                yield r, c, e
                c = e
            else:
                c += 1


def fittings_data(m, c0: int, c1: int, rail: bool) -> dict:
    """The platforms, ladders and spikes of columns ``c0``..``c1``: boards on brackets (with a rail behind, indoors
    and on the roofs), ladders and iron spikes, by material: {"wood", "iron", "spike"}."""
    b = Build()
    c0, c1 = max(0, c0), min(m.cols, c1)
    for r, c, e in runs(m, L.T_PLATFORM, c0, c1):
        y = float(m.rows - r)
        b.box("wood", c, e, y - 0.14, y, -1.25, 0.8)
        b.box("wood", c + 0.02, e - 0.02, y - 0.34, y - 0.14, 0.52, 0.72)
        b.box("wood", c + 0.02, e - 0.02, y - 0.34, y - 0.14, -1.1, -0.9)
        n = max(1, round((e - c) / 3))
        for k in range(n + 1):
            x = c + 0.18 + (e - c - 0.36) * k / n
            b.box("iron", x - 0.05, x + 0.05, y - 0.42, y - 0.3, -1.2, 0.74)
            b.rod("iron", (x, y - 0.4, 0.6), (x, y - 0.95, -0.7), 0.035)
            if rail:
                b.box("wood", x - 0.06, x + 0.06, y, y + 0.92, -1.2, -1.08)
                b.ball("wood", 0.085, x, y + 0.99, -1.14, 8)
        if rail:
            b.box("wood", c, e, y + 0.8, y + 0.89, -1.19, -1.09)
            for x in np.arange(c + 0.5, e, 0.5):
                b.box("wood", x - 0.025, x + 0.025, y, y + 0.8, -1.165, -1.115)
    for c in range(c0, c1):
        r = 0
        while r < m.rows:
            if m.get(c, r) in (L.T_LADDER, L.T_LADDER_TOP):
                e = r
                while e < m.rows and m.get(c, e) in (L.T_LADDER, L.T_LADDER_TOP):
                    e += 1
                top, foot, x = float(m.rows - r), float(m.rows - e), c + 0.5
                for dx in (-0.36, 0.36):
                    b.box("wood", x + dx - 0.05, x + dx + 0.05, foot, top + 0.02, -0.62, -0.5)
                for y in np.arange(foot + 0.18, top - 0.02, 0.28):
                    b.rod("wood", (x - 0.36, y, -0.56), (x + 0.36, y, -0.56), 0.035)
                # the ladder's head: a hatch you can stand on
                b.box("wood", c + 0.04, c + 0.96, top - 0.07, top, -0.8, 0.5)
                r = e
            else:
                r += 1
    for r, c, e in runs(m, L.T_SPIKE, c0, c1):
        y = float(m.rows - r - 1)
        b.box("iron", c + 0.05, e - 0.05, y, y + 0.07, -0.6, 0.55)
        for i, x in enumerate(np.arange(c + 0.17, e, 0.33)):
            for z, h in ((0.3, 0.74), (-0.02, 0.86), (-0.36, 0.72)):
                h *= 0.94 + 0.1 * ((i * 7 + int(z * 10)) % 3 - 1)
                b.tube("spike", [(0, 0.095, 0.095), (0.1, 0.07, 0.07), (h, 0.006, 0.006)], x + 0.08 * (z < 0), y + 0.05,
                       z, 6)
    return b.meshes()


def crumble_data() -> mesh.MeshData:
    """One tile of crumbling floor, its middle at the origin: a cracked slab in three loose pieces."""
    b = Build()
    for x0, x1, y0, turn in ((-0.49, -0.13, -0.42, 0.02), (-0.11, 0.2, -0.36, -0.015), (0.22, 0.49, -0.44, 0.025)):
        b.box("slab", x0, x1, y0 + 0.5, 0.49, -1.5, 0.9, turn=turn)
        b.box("slab", x0 + 0.05, x1 - 0.06, y0 + 0.24, 0.5 + y0, -1.2, 0.6, turn=-turn * 2)
    return b.meshes()["slab"]


def tuft_data(seed: int = 3, blades: int = 9) -> mesh.MeshData:
    """A tuft of grass, 0.25 m tall."""
    rng = np.random.default_rng(seed)
    parts = []
    for _ in range(blades):
        x, z, h, lean = rng.uniform(-0.16, 0.16), rng.uniform(-0.08, 0.08), rng.uniform(0.14, 0.3), rng.uniform(-0.1, 0.1)
        w = 0.022
        parts.append(mesh.MeshData([(x - w, 0, z), (x + w, 0, z), (x + lean, h, z + rng.uniform(-0.04, 0.06))],
                                   np.tile(np.float32((0, 0.8, 0.6)), (3, 1)), [(0, 1), (0.1, 1), (0.05, 0)], [0, 1, 2]))
    return mesh.merge(parts)


# ---------------------------------------------------------------------------- a stage's materials
def _tiled(surf, name: str, colour, **kw) -> Material:
    alb, nrm = surf.pair(name)
    k = 1.0 / SPAN[name]
    kw.setdefault("roughness", 0.86)
    return Material(name, base_color=colour, base_color_tex=alb, normal_tex=nrm, uv_scale=(k, k), **kw)


def _scale(c, k: float) -> tuple:
    return tuple(max(0, min(255, int(v * k))) for v in c)


def materials(surf, look: Look) -> dict:
    """Every material of a look, by the names the builders use."""
    wet = {"town": 0.42, "finale": 0.22, "manor": 0.34, "vaults": 0.4}.get(look.theme, 0.86)
    shine = dict(roughness=MIRROR[look.theme][0], planar_reflection=MIRROR[look.theme][1]) if look.theme in MIRROR else {}
    side, top, trim = look.side, look.top, look.trim
    lamp = look.lamp
    stone = {"graveyard": (150, 160, 158), "manor": (196, 172, 156)}.get(look.theme, side[1])
    m = {
        "side": _tiled(surf, side[0], side[1]),
        "top": _tiled(surf, top[0], top[1], roughness=wet),
        "trim": _tiled(surf, trim[0], trim[1], roughness=min(wet + 0.15, 0.86)),
        "pit": _tiled(surf, "masonry", _scale(side[1], 0.8)),
        "wood": _tiled(surf, "planks", look.wood, roughness=0.74),
        "crumble": _tiled(surf, "flags", _scale(top[1], 1.1), roughness=0.9),
        "iron": Material("iron", base_color=(40, 42, 56), metallic=0.7, roughness=0.42),
        "spike": Material("spike", base_color=(176, 184, 204), metallic=0.75, roughness=0.3, rim=(255, 110, 96),
                          rim_strength=0.55, rim_power=2.2),
        "brass": Material("brass", base_color=(214, 160, 74), metallic=0.85, roughness=0.3),
        "gold": Material("gold", base_color=(226, 176, 90), metallic=0.8, roughness=0.34),
        "wax": Material("wax", base_color=(238, 226, 200), roughness=0.5, emissive=lamp, emissive_strength=0.12),
        "flame": Material("flame", base_color=(0, 0, 0), emissive=lamp, emissive_strength=7.0),
        "lamp": Material("lamp_glass", base_color=(40, 30, 20), emissive=lamp, emissive_strength=4.5, roughness=0.3),
        "lit": Material("lit_window", base_color=(30, 22, 16), emissive=lamp, emissive_strength=1.5, roughness=0.3),
        "dim": Material("dim_window", base_color=(24, 20, 20), emissive=_scale(lamp, 0.8), emissive_strength=0.4,
                        roughness=0.25),
        "dark": Material("dark_window", base_color=(16, 20, 38), metallic=0.2, roughness=0.12),
        "wall": _tiled(surf, "plaster", (214, 196, 190)),
        "beam": _tiled(surf, "planks", (92, 68, 66)),
        "stone": _tiled(surf, "masonry", stone),
        "carved": _tiled(surf, "plaster", _scale(stone, 1.16), roughness=0.78),
        "slates": _tiled(surf, "slate", {"roofs": (120, 146, 166), "graveyard": (108, 124, 128)}.get(
            look.theme, (122, 124, 168)), roughness=0.6),
        "street": _tiled(surf, top[0], _scale(top[1], 0.9), **shine),
        "turf": _tiled(surf, "turf", (74, 122, 78)),
        "earth": _tiled(surf, "earth", (96, 88, 82)),
        "bark": _tiled(surf, "bark", (76, 68, 74)),
        "leaf": _tiled(surf, "turf", (44, 84, 62)),
        "bone": _tiled(surf, "plaster", (206, 200, 180), roughness=0.6),
        "far": Material("far", base_color=_scale(look.fog, 0.6), roughness=1.0),
        "marble": _tiled(surf, "marble", (206, 200, 238), roughness=0.36),
        "cloth": _tiled(surf, "cloth", (150, 36, 50), roughness=0.9, double_sided=True),
        "paper": _tiled(surf, "damask", (58, 98, 104), roughness=0.8),
        "panel": _tiled(surf, "planks", (112, 74, 60), roughness=0.6),
        "crystal": Material("crystal", base_color=_scale(look.accent, 0.5), roughness=0.12, emissive=look.accent,
                            emissive_strength=0.16, rim=look.accent, rim_strength=1.2, rim_power=1.6),
        "glass": Material("moonlit_glass", base_color=(30, 40, 70), emissive=(140, 165, 255), emissive_strength=0.75,
                          roughness=0.5),
        "blade": Material("grass", base_color=(96, 160, 92), roughness=0.9, double_sided=True),
        "mist": Material("mist", base_color=look.fog, base_color_tex=surf.card("mist"), alpha=0.45, alpha_mode="blend",
                         roughness=1.0, double_sided=True, emissive=look.fog, emissive_strength=0.35),
        "shaft": Material("shaft", base_color=(0, 0, 0), base_color_tex=surf.card("shaft"), alpha=1.0, alpha_mode="add",
                          emissive=look.moonlight[0], emissive_strength=0.3, roughness=1.0, double_sided=True, fog=0.0),
        "halo": Material("halo", base_color=(0, 0, 0), base_color_tex=surf.card("halo"), alpha_mode="add",
                         emissive=(255, 255, 255), roughness=1.0, double_sided=True, fog=0.0),
        "moon": Material("moon", base_color=(0, 0, 0), emissive=(238, 238, 255), emissive_strength=2.0,
                         emissive_tex=surf.card("moon"), fog=0.0, roughness=1.0),
    }
    return m
