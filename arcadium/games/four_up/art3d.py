"""Four Up's place in 3D: a potter's workshop, and on its bench a frame of charred ash that glazed discs are dropped into.

Everything is made here, in metres. The table's top is y = 0, the middle of the frame stands at x = z = 0, and the player sits at +z.
The sun comes in behind the frame, through its holes: every empty one puts a circle of light on the table, and a disc puts it out.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.environment import Environment, _clamp_sun, _float_texture, equirect_dirs, sun_direction
from ...engine.frame import Focus
from ...engine.material import Material, srgb_to_linear
from ...engine.painting import rgba, step
from ...engine.procedural import fbm
from ...engine.renderer3d import Camera, Fog, PointLight
from ..blockfall import surfaces3d as sf
from . import logic as L

F32 = np.float32
CELL = 0.1                                           # metres from one hole to the next
FLOOR = 0.200                                        # how high the middle of the lowest row is
HOLE, DISC, THICK = 0.0385, 0.0465, 0.028            # what can be seen of a disc, how large it is, and how thick
GAP, BOARD, RAIL = 0.0155, 0.010, 0.014              # half the room a disc has, how thick the board is, and how wide the rails behind it
HALF_W = L.W * CELL / 2
TOP = FLOOR + (L.H - 0.5) * CELL + 0.022             # where the boards end and a disc goes in
PILES = 0.545                                        # how far out the discs wait that have not been played
NARROW = 1.15                                        # a window of less than this shape has no room beside the frame: they wait before it
FRONT, ASIDE = 0.42, 0.19                            # where then: how far towards the player, and how far to either side

POST = {"bloom": 0.05, "threshold": 1.1, "contrast": 1.03, "saturation": 1.04, "vignette": 0.22}
RED, GREEN = (206, 30, 30), (172, 214, 190)          # oxblood and celadon, the two oldest glazes there are


GHOSTS = ((176, 22, 24), (62, 128, 104))             # the sign alone, where the waiting disc would come to lie


def lin(c, k: float = 1.0) -> tuple:
    return tuple(srgb_to_linear(v) * k for v in c[:3])


def spot(c: float, r: float) -> tuple[float, float]:
    """The middle of a cell, across and up. Row 0 is the lowest."""
    return (c - (L.W - 1) / 2) * CELL, FLOOR + r * CELL


@dataclass(frozen=True)
class Hour:
    """One of the workshop's hours: what comes in from outside, and what burns inside."""

    key: str
    name: str
    sun: tuple                                       # up, round (degrees), colour, strength
    sky: tuple                                       # what the window shows, and how bright it is
    window: float
    room: tuple                                      # what light there is in the room itself
    level: float
    kiln: float                                      # how hard it is fired
    lamp: float
    exposure: float = 1.0


HOURS = {h.key: h for h in (
    Hour("morning", "Morning", (50, 258, (255, 236, 206), 9.0), (214, 226, 236), 4.2, (244, 232, 214), 1.05, 0.0, 0.0),
    Hour("night", "Firing night", (54, 280, (255, 214, 164), 5.5), (52, 70, 118), 0.5, (226, 206, 190), 0.30, 1.0, 1.0, 1.15),
    Hour("evening", "Evening", (46, 250, (255, 200, 138), 7.5), (255, 214, 170), 3.4, (240, 218, 196), 0.80, 0.0, 0.2),
)}


# ---------------------------------------------------------------------------- what things are painted with
def symbol(u: np.ndarray, v: np.ndarray, player: int) -> np.ndarray:
    """How far a point of a disc's face is from the middle of its groove, in disc radii: a cross for the first player, a ring for the second."""
    if player:
        return np.abs(np.hypot(u, v) - 0.43)
    a, b = (u + v) / math.sqrt(2), (u - v) / math.sqrt(2)
    return np.minimum(np.hypot(np.maximum(np.abs(a) - 0.52, 0), b), np.hypot(a, np.maximum(np.abs(b) - 0.52, 0)))


def glaze(player: int, px: int = 512) -> tuple:
    """A disc's face as it comes out of the kiln: (colour, surface, bumps). Glaze runs off every edge, where the clay shows through,
    and stands deep and dark in the groove that the symbol was pressed with."""
    v, u = (np.mgrid[0:px, 0:px].astype(F32) + 0.5) / px * 2 - 1
    u, v = u * 1.04, -v * 1.04
    r, far = np.hypot(u, v), symbol(u, v, player)
    cloud, fine = fbm(px, px, 3, 5, 0.55, 11 + player).astype(F32), fbm(px, px, 24, 3, 0.5, 5 + player).astype(F32)
    groove = step(0.125, 0.055, far)
    lip = step(0.055, 0.0, np.abs(far - 0.135)) * (1 - groove)
    rim = step(0.055, 0.0, np.abs(r - 0.885))
    thin = np.clip(0.75 * lip + 1.0 * rim + 0.5 * step(0.93, 1.0, r), 0, 1) * (0.55 + 0.9 * (cloud - 0.3))
    deep, body, clay = ((58, 4, 8), RED, (232, 128, 92)) if player == 0 else ((38, 84, 70), GREEN, (236, 232, 206))
    c = np.array(body, F32) * (0.80 + 0.42 * cloud)[..., None]
    c += (np.array(clay, F32) - c) * np.clip(thin, 0, 1)[..., None]
    c += (np.array(deep, F32) - c) * (groove * 0.93)[..., None]
    rng = np.random.default_rng(3 + player)
    for x, y, s in zip(rng.uniform(-1, 1, 70), rng.uniform(-1, 1, 70), rng.uniform(0.004, 0.013, 70), strict=True):      # iron in the clay
        k = np.exp(-(((u - x) ** 2 + (v - y) ** 2) / s ** 2))
        c *= (1 - 0.55 * k)[..., None]
    up = 1.0 - 0.95 * groove - 0.25 * step(0.90, 1.0, r) ** 2 + 0.07 * cloud + 0.015 * fine
    bumps = textures.normal_map_from_height(up, 9.0)
    surface = np.zeros((px, px, 3), F32)
    surface[..., 1] = 0.30 + 0.25 * np.clip(thin, 0, 1)
    return rgba(np.clip(c / 255, 0, 1)), rgba(surface), bumps


def token(face: np.ndarray, px: int = 128) -> np.ndarray:
    """A small picture of a disc, lit from above, for what is written over the bench."""
    n = face.shape[0] // px
    small = face[..., :3].reshape(px, n, px, n, 3).mean(axis=(1, 3)) / 255
    v, u = (np.mgrid[0:px, 0:px].astype(F32) + 0.5) / px * 2 - 1
    r = np.hypot(u, v)
    light = 0.90 - 0.18 * v + 0.30 * step(0.10, 0.0, np.abs(r - 0.90)) * np.clip(-v, 0, 1)
    return rgba(np.clip(small * light[..., None], 0, 1), step(0.985, 0.955, r))


def timber(dark, light, seed: int, boards: int = 0, contrast: float = 1.0, px: int = 1024) -> sf.Skin:
    """Planed wood, with its grain running up the picture: fine straight lines, slow bands of growth, and here and there a board's
    edge (``boards`` of them side by side). It repeats in both directions."""
    def drawn_out(cells, octaves, k, n):
        f = fbm(px, px, cells, octaves, 0.55, seed + n).astype(F32)[:: k]                         # k times as long as it is wide
        y = np.arange(px) * len(f) / px
        a, w = y.astype(int), (y % 1)[:, None].astype(F32)
        return f[a % len(f)] * (1 - w) + f[(a + 1) % len(f)] * w
    x = (np.arange(px, dtype=F32)[None] + 0.5) / px
    slow, fine, pores = drawn_out(3, 3, 8, 0), drawn_out(48, 3, 64, 1), drawn_out(170, 2, 64, 2)
    own = np.zeros((1, px), F32)
    line = np.zeros((1, px), F32)
    if boards:
        rng = np.random.default_rng(seed)
        which = np.floor(x * boards).astype(int)
        own = rng.uniform(-0.5, 0.5, boards).astype(F32)[which]
        edge = np.abs((x * boards + 0.5) % 1 - 0.5) / boards * px
        line = np.clip(1.6 - edge, 0, 1)
        slow = slow[(np.arange(px)[:, None] + rng.integers(0, px, boards)[which]) % px, np.arange(px)[None]]
    bands = 0.5 + 0.5 * np.sin((x * (boards or 1) * 5 + slow * 3.2) * math.tau)
    k = 0.5 + contrast * (0.26 * (bands - 0.5) + 0.80 * (fine - 0.5) + 0.30 * own + 0.22 * (slow - 0.5))
    hole = step(0.60, 0.74, pores) * 0.30 * contrast
    a, b = np.array(dark, F32) / 255, np.array(light, F32) / 255
    rgb = (a + (b - a) * np.clip(k, 0, 1)[..., None]) * (1 - 0.35 * hole - 0.6 * line)[..., None]
    return sf._skin(rgb, 0.46 + 0.16 * (1 - k) + 0.1 * hole, 0.6 + 0.10 * k - 0.25 * hole - 0.6 * line, depth=0.0016, span=1.0)


def outside(hour: Hour, px: int = 256) -> np.ndarray:
    """What the window shows: sky over a garden. It is out of focus, so it is painted that way."""
    y = (np.arange(px, dtype=F32) + 0.5)[:, None] / px
    leaves = fbm(px, px, 7, 4, 0.55, 21).astype(F32)
    sky = np.array(hour.sky, F32) * (1.0 - 0.10 * y)[..., None]
    green = np.array((172, 182, 150), F32) * np.array(hour.sky, F32) / 255 * (0.75 + 0.6 * leaves)[..., None]
    k = step(-0.10, 0.10, y - 0.56 + 0.5 * (leaves - 0.5))[..., None]
    return rgba(np.clip((sky * (1 - k) + green * k) / 255, 0, 1))


# ---------------------------------------------------------------------------- shapes
def block(w, h, d, x=0.0, y=0.0, z=0.0, r=0.006, span=0.55, turn=False) -> mesh.MeshData:
    """A piece of wood with its edges broken. ``y`` is its lower side. ``turn``: the grain lies instead of standing."""
    data = mesh.rounded_box(w, h, d, min(r, w / 2.01, h / 2.01, d / 2.01), 3).transformed(m3.translate(x, y + h / 2, z))
    return sf.boxed(data, span, turn)


def holes(far: float = GAP, near: float = GAP + BOARD) -> mesh.MeshData:
    """The board with a hole for every cell, from ``far`` to ``near``, where the edges of the holes are broken."""
    n, b = 56, 0.0045
    a = np.arange(n) * math.tau / n                  # (56 rays: one of them into every corner, so that the cells meet)
    c, s = np.cos(a), np.sin(a)
    k = (CELL / 2) / np.maximum(np.abs(c), np.abs(s))
    j = np.roll(np.arange(n), -1)
    parts = []
    rings = [(k, near, (0, 0, 1)), (np.full(n, HOLE + b), near, (0, 0, 1)), (np.full(n, HOLE + b * 0.3), near - b * 0.3, None), (np.full(n, HOLE), near - b, 1),
             (np.full(n, HOLE), far, 1), (k, far, (0, 0, -1))]
    for (r0, za, na), (r1, zb, nb) in zip(rings, rings[1:], strict=False):
        p0, p1 = np.stack([c * r0, s * r0, np.full(n, za)], 1), np.stack([c * r1, s * r1, np.full(n, zb)], 1)
        inward = np.stack([-c, -s, np.zeros(n)], 1)

        def way(w, inward=inward):
            return inward if w == 1 else (inward + (0, 0, 1)) / math.sqrt(2) if w is None else np.tile(w, (n, 1))
        if zb == far and za == far:
            na = nb
        n0, n1 = way(na), way(nb) if not (za != far and zb == far and nb != 1) else way(1)
        i = np.arange(n)
        idx = np.stack([j + n, i + n, i, j, j + n, i], 1).reshape(-1)
        parts.append(mesh.MeshData(np.concatenate([p0, p1]), np.concatenate([n0, n1]), np.zeros((2 * n, 2)), idx))
    one = mesh.merge(parts)
    return sf.boxed(mesh.merge([one.transformed(m3.translate(*spot(col, row), 0)) for col in range(L.W) for row in range(L.H)]), 0.55, True)


def stand() -> dict:
    """The frame: the board, rails behind it that keep the discs in, posts, a deep box for a foot, and the slat that lets everything
    fall into it. Behind the holes it is open: with a second board there, the sun would go in by one row and come out by the next, and
    the light on the table would not be the board."""
    low, edge = FLOOR - CELL / 2, 0.030
    wood, z = [holes()], GAP + BOARD / 2
    wood += [block(RAIL, TOP - low + 0.01, 0.008, (i - L.W / 2) * CELL, low - 0.01, -GAP - 0.004, 0.003) for i in range(1, L.W)]
    wood.append(block(2 * HALF_W, 0.010, 0.008, 0, TOP - 0.010, -GAP - 0.004, 0.003, turn=True))
    wood.append(block(2 * HALF_W, TOP - (FLOOR + (L.H - 0.5) * CELL) + 0.006, BOARD + 0.002, 0, FLOOR + (L.H - 0.5) * CELL - 0.006, z, 0.004, turn=True))
    for s in (1, -1):
        wood.append(block(2 * HALF_W, edge + 0.005, BOARD + 0.002, 0, low - edge, s * z, 0.002, turn=True))
        wood.append(block(0.040, TOP - 0.10 + 0.022, 0.088, s * (HALF_W + 0.020), 0.10, 0, 0.007))
    y0 = low - edge
    wide = 2 * HALF_W + 0.13
    wood.append(block(wide - 0.05, 0.014, 0.16, 0, 0, 0, 0.003, turn=True))                                 # (it seems to float over the table)
    oak = [block(wide, y0 - 0.016, 0.19, 0, 0.012, 0, 0.006, turn=True), block(0.10, 0.016, 0.030, HALF_W + 0.085, low - 0.022, 0, 0.005, turn=True)]
    return {"ash": mesh.merge(wood), "oak": mesh.merge(oak[:1]), "slat": mesh.merge(oak[1:])}


def disc() -> dict:
    """One glazed disc, facing +z: its two faces, a little domed so that they catch the windows, and the bare clay between them where the glaze stops."""
    h, r = THICK / 2, DISC
    line = [(r * k, h - 0.0044 * k ** 2.2) for k in (0.0, 0.2, 0.4, 0.55, 0.7, 0.8, 0.88)] + [(r * 0.945, h - 0.0058), (r * 0.985, h - 0.0086), (r, h - 0.0100)]
    n, rings = 64, len(line)
    a = np.linspace(0, math.tau, n + 1)
    p = np.array([[(q * math.cos(t), q * math.sin(t), z) for t in a] for q, z in line], F32)
    slope = np.gradient(np.array(line), axis=0)
    nr, nz = -slope[:, 1], slope[:, 0]
    k = np.hypot(nr, nz)
    nor = np.array([[(nr[i] / k[i] * math.cos(t), nr[i] / k[i] * math.sin(t), nz[i] / k[i]) for t in a] for i in range(rings)], F32)
    uv = np.stack([p[..., 0] / r / 2.08 + 0.5, 0.5 - p[..., 1] / r / 2.08], -1)
    face = mesh.MeshData(p.reshape(-1, 3), nor.reshape(-1, 3), uv.reshape(-1, 2), mesh._grid_indices(rings - 1, n))
    if (mesh.flat_normals(face.positions, face.indices)[:, 2]).mean() < 0:
        face.indices = np.asarray(face.indices).reshape(-1, 3)[:, ::-1].reshape(-1)
    edge = mesh.cylinder(r - 0.0006, THICK - 0.0196, 64, caps=False).transformed(m3.rotate_x(math.pi / 2))
    return {"glaze": mesh.merge([face, face.transformed(m3.rotate_y(math.pi))]), "clay": edge}


POTS = {  # outlines from the foot up to the lip, as shares of how wide and how high a pot is
    "jar": ((0.0, 0.0), (0.55, 0.0), (0.62, 0.05), (0.96, 0.42), (1.0, 0.62), (0.80, 0.86), (0.50, 0.92), (0.54, 1.0), (0.46, 1.0), (0.44, 0.92), (0.0, 0.90)),
    "bowl": ((0.0, 0.0), (0.36, 0.0), (0.38, 0.12), (0.70, 0.40), (0.93, 0.78), (1.0, 1.0), (0.94, 1.0), (0.62, 0.45), (0.0, 0.25)),
    "bottle": ((0.0, 0.0), (0.72, 0.0), (0.90, 0.08), (1.0, 0.30), (0.82, 0.50), (0.30, 0.66), (0.24, 0.92), (0.34, 1.0), (0.22, 1.0), (0.0, 0.95)),
    "cup": ((0.0, 0.0), (0.70, 0.0), (0.84, 0.08), (0.94, 0.5), (1.0, 1.0), (0.92, 1.0), (0.84, 0.4), (0.0, 0.2)),
    "pitcher": ((0.0, 0.0), (0.70, 0.0), (0.95, 0.20), (1.0, 0.40), (0.72, 0.74), (0.66, 0.90), (0.78, 1.0), (0.68, 1.0), (0.56, 0.88), (0.0, 0.8)),
}


def pot(kind: str, wide: float, high: float, x: float, y: float, z: float) -> mesh.MeshData:
    return mesh.revolve([(r * wide / 2, h * high) for r, h in POTS[kind]], 36, 0.3).transformed(m3.translate(x, y, z))


WALL = -3.3
CLEAR = 1.0
SHELVES = (0.62, 1.10, 1.58)    # how high each is


def workshop() -> dict:
    """Everything behind the frame. It is out of focus and only has to be right from a distance: by material. What can be seen through
    the holes (``CLEAR`` metres to either side) is wall and wood and nothing else, or a pot back there would look like a disc."""
    rng = np.random.default_rng(12)
    out: dict = {k: [] for k in ("oak", "dark oak", "celadon", "white", "slate", "bisque", "steel", "brick", "plaster", "glow", "grey clay")}
    wall = mesh.plane(1, 1).transformed(m3.rotate_x(math.pi / 2))
    out["plaster"] += [sf.boxed(wall.transformed(m3.translate(0, 1.2, WALL) @ m3.scale(16, 5, 1)), 2.0)]
    out["oak"] += [block(9.0, 0.06, 0.62, 1.2, -0.06, WALL + 0.34, 0.01, 1.2, True)]                       # a bench along the wall
    out["dark oak"] += [sf.boxed(mesh.plane(16, 7).transformed(m3.translate(0, -0.86, 0)), 1.6)]
    for y in SHELVES:
        out["dark oak"].append(block(3.3, 0.035, 0.30, 2.35, y, WALL + 0.17, 0.006, 1.2, True))
    for x in (0.78, 2.35, 3.92):
        out["dark oak"].append(block(0.04, 1.75, 0.28, x, 0.0, WALL + 0.16, 0.006, 1.2))
    kinds, glazes = list(POTS), ("celadon", "white", "slate", "bisque", "bisque", "white")
    for y in (0.0, *(y + 0.035 for y in SHELVES)):
        x = 0.92
        while x < 3.85:
            kind = kinds[int(rng.integers(len(kinds)))]
            w = float(rng.uniform(0.12, 0.24)) * (1.3 if kind == "bowl" else 1.0)
            h = {"bowl": 0.45, "cup": 1.0, "jar": 1.05, "bottle": 1.7, "pitcher": 1.35}[kind] * w
            glaze_ = glazes[int(rng.integers(len(glazes)))]
            for i in range(int(rng.integers(1, 4)) if kind == "bowl" else 1):                              # bowls stand in one another
                out[glaze_].append(pot(kind, w, min(h, 0.40), x + w / 2, y + i * h * 0.34, WALL + 0.18))
            x += w + float(rng.uniform(0.03, 0.12))
    for x, y, w, h in ((1.62, -0.86, 0.42, 0.26), (2.08, -0.86, 0.40, 0.24), (1.84, -0.60, 0.38, 0.22), (3.1, -0.86, 0.5, 0.4)):      # clay in blocks, under the bench
        out["grey clay"].append(block(w, h, 0.34, x, y, WALL + 0.35, 0.03, 1.2))
    for x, k in ((-1.95, "white"), (-1.58, "slate"), (-1.22, "celadon")):                                    # and buckets of glaze
        out[k].append(pot("cup", 0.34, 0.36, x, -0.86, WALL + 0.36))
    for i in range(5):                                                                                     # thrown this morning, and drying
        out["bisque"].append(pot("bowl", 0.25, 0.12, -2.55 + 0.29 * i, 0.0, WALL + 0.36))
    wx, wy, ww, wh = WINDOW                                                                                # the window's bars and its sill
    for x in np.linspace(-ww / 2, ww / 2, 4):
        out["white"].append(block(0.055, wh + 0.05, 0.07, wx + x, wy - wh / 2, WALL + 0.05, 0.006, 1.2))
    for y in np.linspace(-wh / 2, wh / 2, 4):
        out["white"].append(block(ww + 0.05, 0.05, 0.07, wx, wy + y - 0.025, WALL + 0.05, 0.006, 1.2, True))
    out["oak"].append(block(ww + 0.3, 0.05, 0.24, wx, wy - wh / 2 - 0.06, WALL + 0.12, 0.008, 1.2, True))
    out["celadon"].append(pot("jar", 0.26, 0.28, wx - 0.55, wy - wh / 2 - 0.01, WALL + 0.14))
    out["slate"].append(pot("bottle", 0.18, 0.34, wx + 0.10, wy - wh / 2 - 0.01, WALL + 0.14))
    kx, kz = KILN                                                                                          # the kiln, left of the window
    out["brick"].append(sf.boxed(mesh.rounded_box(1.15, 2.1, 0.9, 0.02, 2).transformed(m3.translate(kx, 0.10, kz)), 1.1))
    out["steel"] += [block(0.74, 0.86, 0.06, kx, 0.12, kz + 0.47, 0.02), block(0.30, 2.0, 0.30, kx - 0.2, 1.1, kz, 0.02)]
    out["glow"].append(mesh.cylinder(0.075, 0.02, 32).transformed(m3.translate(kx, 0.62, kz + 0.51) @ m3.rotate_x(math.pi / 2)))
    for s in (-1, 1):
        out["glow"].append(block(0.012, 0.80, 0.012, kx + s * 0.385, 0.15, kz + 0.46, 0.003))
    return {k: mesh.merge(v) for k, v in out.items() if v}


WINDOW = (-1.05, 1.22, 1.55, 1.75)                   # where its middle is, how wide and how high
KILN = (-3.0, WALL + 0.5)


# ---------------------------------------------------------------------------- light
def surroundings(hour: Hour, wide: int = 1024) -> np.ndarray:
    """The room as the glaze sees it, in linear light: plain walls, and two tall windows behind whoever plays."""
    d = equirect_dirs(wide, wide // 2).astype(F32)
    x, y, z = d[..., 0], d[..., 1], d[..., 2]
    room = np.array(lin(hour.room, hour.level), F32)
    rgb = room * (0.52 + 0.40 * np.clip(y, -1, 1))[..., None]
    wood = np.array(lin((168, 124, 84), hour.level * 0.75), F32)
    k = step(-0.04, -0.20, y)[..., None]
    rgb = rgb * (1 - k) + wood * k
    day = np.array(lin(hour.sky, hour.window * (1.5 if hour.kiln == 0 else 1.0)), F32)
    for turn, half, strong in ((-0.60, 0.34, 1.0), (0.62, 0.26, 0.6)):                    # (0 is behind the player)
        a = np.arctan2(x, z) - turn
        up = y / np.maximum(np.hypot(x, z), 1e-4)
        pane = step(half, half - 0.02, np.abs(a)) * step(0.10, 0.13, up) * step(1.25, 1.20, up)
        bars = step(0.010, 0.016, np.abs(a)) * step(0.012, 0.020, np.abs(up - 0.66))
        rgb = rgb + day * (pane * bars * strong)[..., None]
    front = np.arctan2(x, -z)                                                               # the window behind the frame
    pane = step(0.25, 0.23, np.abs(front + 0.30)) * step(0.05, 0.08, y) * step(0.60, 0.57, y)
    rgb = rgb + day * (0.8 * pane)[..., None]
    fire = np.exp(-(((front + 0.75) / 0.20) ** 2 + ((y - 0.04) / 0.16) ** 2))[..., None]
    rgb = rgb + np.array(lin((255, 120, 36), 9.0 * hour.kiln), F32) * fire
    bulb = np.exp(-(((d @ np.array((0.25, 0.88, 0.40), F32)) - 1) / 0.006) ** 2)[..., None]
    rgb = rgb + np.array(lin((255, 206, 150), 26.0 * hour.lamp), F32) * bulb
    return rgb.astype(F32)


def environment(ctx, hour: Hour, rgb: np.ndarray | None = None) -> Environment:
    """``rgb``: its ``surroundings``, if they have been painted already."""
    sun = sun_direction(math.radians(hour.sun[0]), math.radians(hour.sun[1]))
    rgb = surroundings(hour) if rgb is None else rgb

    def send(p):
        t = _float_texture(ctx, (p.shape[1], p.shape[0]), np.dstack([p, np.ones(p.shape[:2], F32)]).astype(F32))
        t.build_mipmaps()
        return t

    env = Environment(ctx, send(_clamp_sun(rgb[::2, ::2])), sun=sun, sun_color=lin(hour.sun[2], hour.sun[3]), background=send(rgb), samples=64)
    env.sun_disc = False
    return env


PITCH = math.radians(15.0)


def camera(aspect: float, sway=(0.0, 0.0)) -> Camera:
    """From the chair: a little above the frame, so that the table in front of it can be seen. A narrow screen steps back."""
    fov = 26.0
    high = max(1.33, (2 * HALF_W + 0.30) / aspect)                # metres the picture shows from top to bottom, at the frame (the slat's handle counts)
    back = high / 2 / math.tan(math.radians(fov / 2))
    aim = np.array((0.0, 0.325, 0.02))
    eye = aim + np.array((sway[0], back * math.sin(PITCH) + sway[1], back * math.cos(PITCH)))
    return Camera(position=tuple(eye), target=tuple(aim), fov=fov, near=0.2, far=40.0)


def focus(cam: Camera) -> Focus:
    far = float(np.linalg.norm(np.subtract(cam.position, cam.target)))
    return Focus(far + 0.18, far + 3.2, 0.013, cam.near, cam.far)


def fog(hour: Hour) -> Fog:
    return Fog(density=0.0, height_falloff=0.0, color=hour.room, start=20.0)


# ---------------------------------------------------------------------------- the whole place
class Workshop:
    """The shapes and materials. ``scene`` queues the place, ``discs`` what is played with."""

    def __init__(self, ctx):
        self.ctx, self.made, self.token = ctx, [], []          # ``token``: a small picture of each player's disc
        mk = self._mk
        self.stand = {k: mk(d) for k, d in stand().items()}
        self.disc = {k: mk(d) for k, d in disc().items()}
        self.room = {k: mk(d) for k, d in workshop().items()}
        self.table = mk(block(6.4, 0.05, 1.9, 0, -0.05, 0.575, 0.008, 1.1, True))                  # (wider and nearer than any window sees)
        self.tray = mk(mesh.merge([block(0.120, 0.012, 0.44, 0, 0, 0, 0.004, turn=False), block(0.008, 0.026, 0.44, 0.058, 0.0, 0, 0.003), block(0.008, 0.026, 0.44, -0.058, 0.0, 0, 0.003)]))
        self.rail = mk(block(0.150, 0.016, 0.050, 0, 0, 0, 0.005, 0.3, True))
        self.seat = mk(mesh.cylinder(0.0135, 0.0015, 28))
        self.bead = mk(mesh.sphere(0.0125, 28, 16))
        self.eye = mk(mesh.torus(HOLE + 0.0045, 0.0042, 56, 12).transformed(m3.rotate_x(math.pi / 2)))      # what is laid round a winning four
        self.hoop = mk(mesh.torus(HOLE + 0.0036, 0.0024, 56, 10).transformed(m3.rotate_x(math.pi / 2)))     # round the disc that was dropped last
        bar = mesh.cylinder(0.0052, 0.043, 14).transformed(m3.rotate_z(math.pi / 4))
        self.sign = (mk(mesh.merge([bar, bar.transformed(m3.rotate_z(math.pi / 2))])), mk(mesh.torus(0.43 * DISC, 0.0052, 48, 12).transformed(m3.rotate_x(math.pi / 2))))
        self.link = mk(mesh.cylinder(0.0042, 1.0, 12).transformed(m3.rotate_z(-math.pi / 2)))
        self.pane = mk(mesh.MeshData([(-0.5, -0.5, 0), (0.5, -0.5, 0), (0.5, 0.5, 0), (-0.5, 0.5, 0)], [(0, 0, 1)] * 4, [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3]))
        black, oak, dark = timber((20, 19, 20), (62, 57, 54), 61, 0, 1.1), timber((158, 108, 66), (210, 160, 108), 62), timber((96, 66, 44), (150, 110, 74), 63)
        beech = timber((186, 136, 90), (236, 198, 150), 64, 5, 0.9)
        wall, brick = sf.plaster((250, 244, 232), (232, 222, 206), 64), sf.bricks((150, 120, 96), (206, 176, 146), (176, 164, 150), 65, 14, 5)
        gloss = dict(coat=1.0, coat_roughness=0.06)
        self.mat = {
            "ash": self._skin("ash", black, normal_scale=1.6), "oak": self._skin("oak", oak), "dark oak": self._skin("dark oak", dark),
            "table": self._skin("table", beech),
            "plaster": self._skin("plaster", wall, casts_shadow=False), "brick": self._skin("brick", brick, casts_shadow=False),
            "steel": Material("steel", base_color=(120, 122, 126), metallic=0.9, roughness=0.34, brushed=0.5, casts_shadow=False),
            "celadon": Material("celadon", base_color=(124, 158, 138), roughness=0.3, casts_shadow=False, **gloss),
            "white": Material("white", base_color=(232, 228, 216), roughness=0.4, casts_shadow=False, **gloss),
            "slate": Material("slate", base_color=(58, 76, 98), roughness=0.35, casts_shadow=False, **gloss),
            "bisque": Material("bisque", base_color=(206, 148, 112), roughness=0.85, casts_shadow=False),
            "grey clay": Material("grey clay", base_color=(150, 142, 132), roughness=0.85, casts_shadow=False),
            "clay": Material("clay", base_color=(196, 146, 112), roughness=0.8),
            "seat": Material("seat", base_color=(16, 20, 34), roughness=0.9),
            "brass": Material("brass", base_color=(255, 206, 110), metallic=1.0, roughness=0.28, emissive=(255, 190, 90), emissive_strength=0.22, casts_shadow=False),
            "bone": Material("bone", base_color=(246, 238, 220), roughness=0.5, emissive=(246, 238, 220), emissive_strength=0.45, casts_shadow=False),
            "glow": Material("glow", base_color=(40, 20, 12), roughness=0.9, emissive=(255, 108, 30), emissive_strength=0.0, casts_shadow=False),
            "red bead": Material("red bead", base_color=RED, roughness=0.3, **gloss), "green bead": Material("green bead", base_color=GREEN, roughness=0.3, **gloss),
        }
        for k in (0, 1):
            col, surf, bump = glaze(k)
            self.token.append(self._pic(token(col), repeat=False))
            self.mat["glaze", k] = Material(f"glaze {k}", roughness=1.0, base_color_tex=self._pic(col, repeat=False), metal_rough_tex=self._pic(surf, srgb=False, repeat=False),
                                            normal_tex=self._pic(bump, srgb=False, repeat=False), **gloss)
            self.mat["ghost", k] = Material(f"ghost {k}", base_color=GHOSTS[k], roughness=0.5, emissive=GHOSTS[k], emissive_strength=0.25, casts_shadow=False)
        for h in HOURS.values():
            self.mat["view", h.key] = Material(f"view {h.key}", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=h.window, casts_shadow=False,
                                               emissive_tex=self._pic(outside(h), repeat=False))

    def _mk(self, data):
        self.made.append(out := mesh.Mesh(self.ctx, data))
        return out

    def _pic(self, img, **kw):
        self.made.append(out := textures.Later(self.ctx, img, **{"repeat": True, "bleed": False, "mipmaps": True, **kw}))
        return out

    def _skin(self, name: str, s, **kw) -> Material:
        return Material(name, **{"metallic": 1.0, "roughness": 1.0, "base_color_tex": self._pic(s.colour), "metal_rough_tex": self._pic(s.surface, srgb=False),
                                 "normal_tex": self._pic(s.normal, srgb=False), **kw})

    def release(self) -> None:
        for thing in self.made:
            thing.release()

    # ------------------------------------------------------------------------ drawing
    def lights(self, hour: Hour, t: float) -> list:
        fire = hour.kiln * (1 + 0.05 * math.sin(t * 5.1) + 0.04 * math.sin(t * 8.7 + 1))
        near = hour.kiln                                       # at night the lamp hangs close: bright on the discs, and gone before it reaches the wall
        out = [PointLight((-0.9 + 0.35 * near, 1.5 - 0.5 * near, 1.7 - 0.5 * near), hour.room, 1.9 * hour.level + 2.6 * hour.lamp * near, 5.0 - 1.4 * near, soft=0.5, seen=False)]
        out.append(PointLight((1.6, 2.1, WALL + 1.5), hour.room, 2.6 * hour.level * (1 - hour.kiln), 5.0, soft=0.6, seen=False))       # (the far wall has daylight of its own; at night it stays dark, so that the pale discs stand out from the holes)
        if fire > 0:
            out.append(PointLight((KILN[0] + 0.3, 0.5, KILN[1] + 1.1), (255, 128, 48), 4.0 * fire, 2.6, soft=0.4, seen=False))
        return out

    def scene(self, r, hour: Hour, t: float, wins=(0, 0), pulled: float = 0.0, narrow: bool = False, fresh: tuple = (-1, 0.0)) -> None:
        """``fresh``: whose last bead is still in the air, and how high. ``wins``: the rounds each has; ``pulled``: how far the bar is out (1: everything falls); ``narrow``: an upright window."""
        m = self.mat
        m["glow"].emissive_strength = 0.0 + 14.0 * hour.kiln * (1 + 0.06 * math.sin(t * 5.1))
        for k, shape in self.room.items():
            r.draw(shape, m[k])
        x, y, w, h = WINDOW
        r.draw(self.pane, m["view", hour.key], m3.translate(x, y, WALL + 0.02) @ m3.scale(w, h, 1))
        r.draw(self.table, m["table"])
        r.draw(self.stand["ash"], m["ash"])
        out = m3.translate(0.085 * pulled, 0, 0)
        r.draw(self.stand["oak"], m["oak"])
        r.draw(self.stand["slat"], m["oak"], out)
        for p, s in ((0, -1), (1, 1)):
            if narrow:                                # before the frame, lying across
                r.draw(self.tray, m["oak"], m3.translate(s * ASIDE, 0, FRONT) @ m3.rotate_y(math.pi / 2) @ m3.scale(1, 1, 0.72))
                at = m3.translate(s * ASIDE, 0, FRONT + 0.12)
            else:
                r.draw(self.tray, m["oak"], m3.translate(s * PILES, 0, 0.02))
                at = m3.translate(s * PILES, 0, 0.300)
            r.draw(self.rail, m["ash"], at)
            for i in range(3):
                q = at @ m3.translate((i - 1) * 0.042, 0.0160, 0)
                r.draw(self.seat, m["seat"], q)
                if i < wins[p]:
                    r.draw(self.bead, m["red bead" if p == 0 else "green bead"], q @ m3.translate(0, 0.006 + (fresh[1] if p == fresh[0] and i == wins[p] - 1 else 0.0), 0))

    def discs(self, r, pieces, left=(21, 21), narrow: bool = False) -> None:
        """``pieces``: (player, across, up, towards us, turn round its own middle[, how brightly]). ``left``: how many each still has beside the frame."""
        by: tuple = ([], [])
        lit: tuple = ([], [])
        for p, x, y, z, turn, *shade in pieces:
            by[p].append(m3.translate(x, y, z) @ m3.rotate_z(turn))
            lit[p].append(shade[0] if shade else 1.0)
        for p, s in ((0, -1), (1, 1)):
            for i in range(left[p]):                          # three piles of seven, the front one first to go
                pile, high = divmod(i, 7)
                wob = math.sin(i * 12.9 + p) * 0.0016
                x, z = (s * ASIDE + (pile - 1) * 0.1, FRONT) if narrow else (s * PILES, -0.125 + 0.128 * pile)
                by[p].append(m3.translate(x + wob, 0.012 + THICK * (high + 0.5), z + wob) @ m3.rotate_y(i * 2.4) @ m3.rotate_x(-math.pi / 2))
                lit[p].append(1.0)
            if by[p]:
                ms = np.array(by[p], F32)
                tints = np.array([(k, k, k, 1.0) for k in lit[p]], F32)
                r.draw_instanced(self.disc["glaze"], self.mat["glaze", p], ms, tints)
                r.draw_instanced(self.disc["clay"], self.mat["clay"], ms, tints)

    def ghost(self, r, player: int, c: int, row: int) -> None:
        """Where the waiting disc would come to lie: its sign, standing in the empty hole."""
        r.draw(self.sign[player], self.mat["ghost", player], m3.translate(*spot(c, row), 0.0))

    def last(self, r, c: int, row: int) -> None:
        """A thin pale hoop round the disc the other side has just dropped."""
        r.draw(self.hoop, self.mat["bone"], m3.translate(*spot(c, row), GAP + BOARD + 0.002))

    def four(self, r, line, shown) -> None:
        """A brass ring round every disc of a winning line, each joined to the next. ``shown``: 0 to 1 for each, as it is laid on."""
        z = GAP + BOARD + 0.004
        for (c, row), k in zip(line, shown, strict=True):
            if k > 0:
                size = 1.0 + 0.3 * (1 - k) ** 2
                r.draw(self.eye, self.mat["brass"], m3.translate(*spot(c, row), z) @ m3.scale(size, size, 1))
        for (a, b), k in zip(zip(line, line[1:], strict=False), shown[1:], strict=True):
            (x0, y0), (x1, y1) = spot(*a), spot(*b)
            far = math.hypot(x1 - x0, y1 - y0) - 2 * (HOLE + 0.0045)
            if k > 0:
                r.draw(self.link, self.mat["brass"], m3.translate((x0 + x1) / 2, (y0 + y1) / 2, z) @ m3.rotate_z(math.atan2(y1 - y0, x1 - x0)) @ m3.scale(far * k + 0.002, 1, 1))
