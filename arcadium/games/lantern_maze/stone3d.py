"""What Lantern Maze's halls are built from: cut blocks, vaults, columns, floors, timber and basalt, and their surfaces.

Everything is built for one cell of the maze, ``CELL`` metres square, and used over and over: a wall is one side of a
cell, a vault or a ceiling covers one cell, a column stands wherever four cells meet and an arch spans the way from
one cell to the next. The stones are real blocks with rounded edges, not a picture of them, because the only light is
a lantern held close: every joint has to have its own shadow. The textures only carry the grain.

Units are metres, y is up. A wall piece stands on y = 0 with its face on z = 0, looking towards +z.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import mesh, procedural, textures
from ...engine import math3d as m3
from ...engine.masonry import bend, box_corners, course, courses, grain_along, hewn, hex_grid, parcel, prisms, rects, sheet, slabs

CELL = 3.0                     # one cell of the maze: the way is this wide, and so are the walls between
SPRING = 1.9                   # where the vaults begin
CROWN = SPRING + CELL / 2      # and how high they go
HALF = CELL / 2
SPAN = 1.5                     # metres one copy of a surface's picture covers
F32 = np.float32


# ---------------------------------------------------------------------------- surfaces
def _pack(rgb) -> np.ndarray:
    out = np.empty(rgb.shape[:2] + (4,), np.uint8)
    out[..., :3] = np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
    out[..., 3] = 255
    return out


def _tone(k, lo, hi):
    return np.asarray(lo, F32) + (np.asarray(hi, F32) - np.asarray(lo, F32)) * np.clip(k, 0, 1)[..., None]


def stone(size: int = 1024, seed: int = 3):
    """Dressed stone: broad stains, fine grain, pits and the marks of the chisel. Returns (colour, normals)."""
    fb = procedural.fbm
    broad, stain = fb(size, size, 3, 5, 0.55, seed), fb(size, size, 5, 4, 0.5, seed + 9)
    grain = fb(size, size, 48, 3, 0.6, seed + 1)
    pits = procedural.value_noise(size, size, 83, seed + 2) * procedural.value_noise(size, size, 131, seed + 3)
    pits = np.clip((pits - 0.62) * 6, 0, 1) * np.clip(stain * 2.4 - 0.7, 0, 1)
    marks = np.clip(np.abs(procedural.value_noise(size, size * 8, 26, seed + 4)[::8] - 0.5) * 2, 0, 1)
    k = 0.52 + 0.3 * (broad - 0.5) + 0.26 * (grain - 0.5) - 0.3 * pits
    rgb = _tone(k, (0.42, 0.40, 0.40), (1.0, 0.98, 0.94))
    rgb = rgb * (1 - 0.22 * np.clip(stain * 2.2 - 1.2, 0, 1)[..., None] * np.array([0.4, 0.8, 1.2], F32))
    height = 0.45 * broad + 0.34 * grain - 0.5 * pits + 0.07 * marks
    return _pack(rgb), textures.normal_map_from_height(height, 5.5)


def clay(size: int = 512, seed: int = 31):
    """Fired brick, worn soft."""
    fb = procedural.fbm
    broad, grain = fb(size, size, 5, 4, 0.5, seed), fb(size, size, 40, 3, 0.6, seed + 1)
    soot = np.clip(fb(size, size, 3, 4, 0.5, seed + 2) * 2 - 1.1, 0, 1)
    k = 0.5 + 0.5 * (broad - 0.5) + 0.4 * (grain - 0.5)
    rgb = _tone(k, (0.52, 0.47, 0.44), (1.0, 0.95, 0.91)) * (1 - 0.35 * soot[..., None])
    return _pack(rgb), textures.normal_map_from_height(0.4 * broad + 0.6 * grain, 5.0)


def moss(size: int = 512, seed: int = 51):
    """A cushion of moss: many short tufts."""
    fb = procedural.fbm
    broad, tufts = fb(size, size, 6, 4, 0.55, seed), fb(size, size, 56, 3, 0.7, seed + 1)
    rgb = _tone(0.3 * broad + 0.9 * tufts - 0.12, (0.20, 0.25, 0.12), (0.92, 1.0, 0.55))
    rgb = rgb * (0.7 + 0.6 * broad[..., None])
    return _pack(rgb), textures.normal_map_from_height(0.3 * broad + 0.8 * tufts, 10.0)


def wood(size: int = 512, seed: int = 71):
    """Old oak, the grain running along v."""
    fb = procedural.fbm
    warp = fb(size, size, 3, 3, 0.5, seed)
    x = np.arange(size, dtype=F32)[None, :] / size
    rings = 0.5 + 0.5 * np.sin((x * 14 + warp * 1.6) * math.tau)
    fine = procedural.value_noise(size * 6, size, 540, seed + 1)[:, ::6]
    fine = 0.5 * fine + 0.5 * procedural.value_noise(size, size, 96, seed + 2)[:1].repeat(size, 0)
    cracks = np.clip((procedural.value_noise(size, size, 64, seed + 5)[:1] - 0.86) * 8, 0, 1) * np.clip(warp * 3 - 1, 0, 1)
    k = 0.24 * rings + 0.76 * fine - 0.6 * cracks
    rgb = _tone(k, (0.44, 0.38, 0.33), (1.0, 0.92, 0.82))
    return _pack(rgb), textures.normal_map_from_height(0.2 * rings + 0.6 * fine - 0.9 * cracks, 4.0)


def earth(size: int = 512, seed: int = 91):
    """Trodden earth with grit in it."""
    fb = procedural.fbm
    broad, grain = fb(size, size, 5, 5, 0.55, seed), fb(size, size, 60, 2, 0.6, seed + 1)
    grit = np.clip((procedural.value_noise(size, size, 70, seed + 2) - 0.78) * 6, 0, 1)
    rgb = _tone(0.55 * broad + 0.5 * grain - 0.05, (0.34, 0.29, 0.25), (0.92, 0.82, 0.72))
    rgb = rgb * (1 - grit[..., None]) + np.array([0.66, 0.62, 0.56], F32) * (0.6 + 0.5 * grain[..., None]) * grit[..., None]
    return _pack(rgb), textures.normal_map_from_height(0.5 * broad + 0.3 * grain + 0.5 * grit, 6.0)


def slate(size: int = 1024, seed: int = 111):
    """Basalt: near black, close grained, polished here and there where water has run. Colour, normals and roughness."""
    fb = procedural.fbm
    broad, grain = fb(size, size, 4, 5, 0.5, seed), fb(size, size, 70, 3, 0.6, seed + 1)
    glints = np.clip((procedural.value_noise(size, size, 240, seed + 2) - 0.93) * 14, 0, 1)
    rgb = _tone(0.5 * broad + 0.4 * grain, (0.34, 0.35, 0.42), (0.92, 0.94, 1.0)) + 0.5 * glints[..., None]
    rough = np.zeros((size, size, 3), F32)
    rough[..., 1] = np.clip(0.45 + 0.8 * broad - 0.5 * glints, 0.25, 1.0)
    rough[..., 2] = 1.0
    return _pack(rgb), textures.normal_map_from_height(0.6 * broad + 0.3 * grain, 5.0), _pack(rough)


def ripples(size: int = 512, seed: int = 131):
    """The skin of still water: long, low swells."""
    h = 0.7 * procedural.fbm(size, size, 4, 3, 0.45, seed) + 0.3 * procedural.fbm(size, size, 11, 2, 0.5, seed + 1)
    return textures.normal_map_from_height(h, 2.2)


# ---------------------------------------------------------------------------- walls
def ashlar(seed: int, height: float = CROWN, niche: bool = False, rough: float = 1.0):
    """A wall of dressed stone in courses, on a plinth. ``niche`` leaves an arched recess in the middle."""
    rng = np.random.default_rng(seed)
    gap = 0.009
    quads, front, dark = [], [], []
    ys = courses(rng, height - 0.34, 0.3, 0.46) + 0.34
    nx, ny0, ny1 = 0.6, 0.92, 2.12
    for y0, y1 in zip(ys[:-1], ys[1:], strict=True):
        spans = [(-HALF, HALF)]
        if niche and y1 > ny0 + 0.02 and y0 < ny1 - 0.02:
            spans = [(-HALF, -nx), (nx, HALF)]
            pieces = [(y0, y1)]
            if y0 < ny0:
                quads += list(rects([(-nx + gap, y0 + gap, nx - gap, ny0 - gap)]))
            if y1 > ny1:
                quads += list(rects([(-nx + gap, ny1 + gap, nx - gap, y1 - gap)]))
        else:
            pieces = [(y0, y1)]
        for a, b in spans:
            xs = course(rng, a, b, 0.42, 0.95) if b - a > 1.5 else course(rng, a, b, 0.4, 0.8)
            for x0, x1 in zip(xs[:-1], xs[1:], strict=True):
                for p0, p1 in pieces:
                    quads.append(rects([(x0 + gap, p0 + gap, x1 - gap, p1 - gap)])[0])
    n = len(quads)
    front = rng.uniform(0.0, 0.032, n) * rough
    sunk = rng.random(n) < 0.06 * rough                             # here and there one has settled back
    front = np.where(sunk, -0.012, front)
    dark = rng.uniform(0.74, 1.06, n)
    parts = [slabs(np.array(quads), front, rng, 0.02, dark)]
    if niche:
        parts += _niche(rng, nx, ny0, ny1)
        for x0, y0, x1, y1 in ((-HALF, 0, HALF, ny0 + 0.01), (-HALF, ny0, -nx + 0.01, ny1), (nx - 0.01, ny0, HALF, ny1),
                               (-HALF, ny1 - 0.01, HALF, height)):
            parts.append(sheet(x0, y0, x1, y1, -0.03))
    else:
        parts.append(sheet(-HALF, 0, HALF, height, -0.03))
    parts.append(_plinth(rng))
    return mesh.merge(parts)


def _plinth(rng, high: float = 0.34, deep: float = 0.09):
    """The stones a wall stands on: wider, and worn round along the top."""
    xs = course(rng, -HALF, HALF, 0.7, 1.1)
    blocks = [box_corners(((a + b) / 2, high / 2 - 0.02, deep / 2 - 0.05), (b - a - 0.014, high + 0.03, deep + 0.1)) for a, b in zip(xs[:-1], xs[1:], strict=True)]
    return hewn(blocks, rng, 0.028, rng.uniform(0.62, 0.86, len(blocks)))


def _niche(rng, nx: float, y0: float, y1: float) -> list:
    """An arched recess: its sill, back, sides and the ring of stones round its head."""
    r_in, r_out, deep = 0.4, nx - 0.012, 0.42
    spring = y1 - 0.012 - r_out
    parts = []
    # the jambs and the ring of stones
    for s in (-1, 1):
        ys = np.linspace(y0, spring, 3)
        for a, b in zip(ys[:-1], ys[1:], strict=True):
            c = ((r_in + r_out) / 2 * s, (a + b) / 2, -0.06)
            parts.append(hewn([box_corners(c, (r_out - r_in - 0.008, b - a - 0.012, 0.22))], rng, 0.016, rng.uniform(0.85, 1.05)))
    parts.append(hewn(_ring(0, math.pi, 9, r_in, r_out, -0.17, 0.055, spring), rng, 0.014, rng.uniform(0.82, 1.08, 9)))
    # the corners of the opening the ring leaves: the wall goes on behind it
    a = np.linspace(0, math.pi / 2, 8)
    for s in (-1, 1):
        rim = [(math.cos(t) * r_out * s, spring + math.sin(t) * r_out) for t in a]
        fan = np.array([(nx * s, y1, 0.004)] + [(x, y, 0.004) for x, y in rim], F32)
        idx = [v for i in range(1, len(a)) for v in ((0, i, i + 1) if s < 0 else (0, i + 1, i))]
        parts.append(mesh.MeshData(fan, np.tile(np.float32((0, 0, 1)), (len(fan), 1)), fan[:, :2] / SPAN, idx).shaded(0.8))
    # the inside: a half-round back with a bed to stand things on
    seg = 10
    arc = [(math.cos(t) * r_in, spring + math.sin(t) * r_in) for t in np.linspace(0, math.pi, seg + 1)]
    line = [(r_in, y0)] + arc + [(-r_in, y0)]
    pos, uv, idx = [], [], []
    run = 0.0
    for i, (x, y) in enumerate(line):
        if i:
            run += math.dist((x, y), line[i - 1])
        for z in (0.0, -deep):
            pos.append((x, y, z))
            uv.append((run / SPAN, z / SPAN))
    for i in range(len(line) - 1):
        a = i * 2
        idx += [a, a + 2, a + 1, a + 1, a + 2, a + 3]
    lining = mesh.MeshData(np.array(pos, F32), None, np.array(uv, F32), idx)
    if (lining.normals[4] @ np.array([-1, 0, 0])) < 0:
        lining = mesh.MeshData(lining.positions, None, lining.uvs, np.array(idx).reshape(-1, 3)[:, ::-1])
    parts.append(lining.shaded(lambda p: 0.85 + 1.0 * p[:, 2]))
    centre = np.array([(0.0, (y0 + spring) / 2, -deep)] + [(x, y, -deep) for x, y in line], F32)
    idx = [v for i in range(1, len(line)) for v in (0, i, i + 1)] + [0, len(line), 1]
    parts.append(mesh.MeshData(centre, np.tile(np.float32((0, 0, 1)), (len(centre), 1)), centre[:, :2] / SPAN, idx).shaded(0.42))
    parts.append(hewn([box_corners((0, y0 - 0.035, -deep / 2 + 0.05), (r_in * 2 + 0.36, 0.08, deep + 0.16))], rng, 0.016, 1.0))
    return parts


def _ring(a0: float, a1: float, n: int, r_in: float, r_out: float, z0: float, z1: float, y: float, gap: float = 0.008) -> np.ndarray:
    """The wedge stones of an arch in the xy plane, for ``hewn``; angles from +x."""
    out = []
    for a, b in zip(np.linspace(a0, a1, n + 1)[:-1], np.linspace(a0, a1, n + 1)[1:], strict=True):
        ga, gb = gap / 2 / r_in, gap / 2 / r_in
        p = [(math.cos(t) * r, math.sin(t) * r + y) for t, r in ((b - gb, r_in), (a + ga, r_in), (a + ga, r_out), (b - gb, r_out))]
        out.append([(*q, z0) for q in p] + [(*q, z1) for q in p])
    return np.array(out)


def bricks(seed: int, height: float = CROWN, sooty: float = 0.0):
    """A wall of long bricks in running bond, a few pushed back or gone, over a stone footing."""
    rng = np.random.default_rng(seed)
    rows = max(1, round((height - 0.2) / 0.142))
    h, w, gap = (height - 0.2) / rows, CELL / 8, 0.0075
    quads, front, dark = [], [], []
    for r in range(rows):
        y = 0.2 + r * h
        off = (w / 2 if r % 2 else 0.0)
        for i in range(-1, 9):
            a, b = max(-HALF, -HALF + i * w + off), min(HALF, -HALF + (i + 1) * w + off)
            if b - a < 0.05:
                continue
            quads.append(rects([(a + gap, y + gap, b - gap, y + h - gap)])[0])
            k = rng.random()
            front.append(-0.022 if k < 0.02 else 0.02 if k > 0.975 else rng.uniform(0.0, 0.007))
            dark.append(rng.uniform(0.66, 1.1) * (1 - sooty * max(0.0, y / height - 0.4)))
    parts = [slabs(np.array(quads), front, rng, 0.009, dark, back=-0.028, tilt=0.03), sheet(-HALF, 0, HALF, height, -0.02, 0.5),
             _plinth(rng, 0.2, 0.05)]
    return mesh.merge(parts)


def growth(seed: int, height: float = CROWN, amount: float = 0.0, thick: float = 0.075, floor: bool = False, cells: int = 34):
    """Moss (or earth, or ooze) lying over the stones: a cushion whose thin places sink out of sight behind them."""
    rng = np.random.default_rng(seed)
    nx, ny = cells, round(cells * height / CELL)
    x, y = np.meshgrid(np.linspace(-HALF, HALF, nx + 1), np.linspace(0, height, ny + 1))
    big = procedural.fbm(nx + 1, ny + 1, 3, 3, 0.55, seed)
    small = procedural.value_noise(nx + 1, ny + 1, 14, seed + 1)
    k = big * 0.85 + small * 0.3 - 0.62 + amount
    if not floor:                                                    # it climbs from the damp foot, and runs down in tongues
        tongues = procedural.value_noise(nx + 1, 4, 7, seed + 2)[1]
        k += 0.55 * np.exp(-y / 0.38) + 0.38 * np.clip(tongues[None, :] - 0.5, 0, 1) * np.clip(y / height * 2 - 0.4, 0, 1) - 0.08
    z = thick * np.clip(k * 2.6, -0.5, 1.0) * (0.75 + 0.5 * small) + rng.uniform(-0.002, 0.002, k.shape)
    pos = np.stack([x, y, z + 0.004], axis=2).reshape(-1, 3).astype(F32)
    uv = np.stack([x, -y], axis=2).reshape(-1, 2) / 0.9
    a = (np.arange(ny)[:, None] * (nx + 1) + np.arange(nx)[None, :]).reshape(-1)
    quads = np.stack([a, a + 1, a + nx + 2, a + nx + 1], axis=1)
    keep = z.reshape(-1)[quads].max(axis=1) > -0.012
    quads = quads[keep]
    idx = np.stack([quads[:, 0], quads[:, 1], quads[:, 2], quads[:, 0], quads[:, 2], quads[:, 3]], axis=1).reshape(-1)
    used, idx = np.unique(idx, return_inverse=True)
    nor = mesh.flat_normals(pos[used], idx)
    full = mesh.MeshData(pos[used], nor, uv[used], idx, grain_along(nor, (1, 0, 0)))
    return full.shaded(0.7 + 0.3 * np.clip(z.reshape(-1)[used] / thick, 0, 1))


def organ(seed: int, height: float = CROWN + 0.2):
    """A wall of standing basalt columns, like organ pipes, some broken off short."""
    rng = np.random.default_rng(seed)
    r = 0.16
    dx = r * math.sqrt(3)
    c, tops = [], []
    n = math.ceil(CELL / dx)
    for row, z in enumerate((-0.42, -0.18, 0.06)):
        for i in range(-1, n + 1):
            x = -HALF + (i + 0.5 * (row % 2) + 0.25) * dx
            if abs(x) > HALF + 0.02:
                continue
            c.append((x, z + rng.uniform(-0.03, 0.03)))
            tops.append(height if row < 2 else rng.choice((0.25, 0.5, 0.9, 1.5, 2.2, height), p=(0.14, 0.16, 0.16, 0.14, 0.14, 0.26)) + rng.uniform(-0.12, 0.12))
    up = prisms(np.array(c) * (1, -1), r, tops, rng, base=-0.1, bevel=0.014)
    return up.transformed(m3.rotate_x(-math.pi / 2))


# ---------------------------------------------------------------------------- overhead
def _web(rng, courses: int = 10, sag: float = 0.0):
    """One of a groined vault's four webs in flat coordinates: x out to the wall, y along the curve."""
    quads = []
    step = math.pi / courses
    for i in range(courses):
        a, b = -math.pi / 2 + i * step, -math.pi / 2 + (i + 1) * step
        xa, xb = abs(math.sin(a)) * HALF, abs(math.sin(b)) * HALF
        longest = HALF - min(xa, xb)
        if longest < 0.08:
            continue
        cuts = 1 if longest < 0.6 else 2 if longest < 1.15 else 3
        stops = np.linspace(0, 1, cuts + 1) + np.concatenate([[0], rng.uniform(-0.1, 0.1, cuts - 1), [0]])
        for s0, s1 in zip(stops[:-1], stops[1:], strict=True):
            g, k = 0.006, 0.006 / HALF
            p = [(xa + (HALF - xa) * s0 + g, a + k), (xa + (HALF - xa) * s1 - g, a + k), (xb + (HALF - xb) * s1 - g, b - k), (xb + (HALF - xb) * s0 + g, b - k)]
            quads.append([(x, t * HALF) for x, t in p])
    return np.array(quads)


def _over(p, spring: float = SPRING):
    """Flat vault coordinates (out, along, inwards) to the cell: a half barrel of radius HALF along x."""
    t, r = p[:, 1] / HALF, HALF - p[:, 2]
    return np.stack([p[:, 0], spring + r * np.cos(t), r * np.sin(t)], axis=1)


def vault(seed: int, ribs: bool = True, spring: float = SPRING):
    """A groined vault over one cell, in cut stone, with ribs along the groins that meet at a boss."""
    rng = np.random.default_rng(seed)
    parts = []
    for k in range(4):
        quads = _web(rng)
        web = [slabs(quads, rng.uniform(0.0, 0.018, len(quads)), rng, 0.014, rng.uniform(0.72, 1.0, len(quads)), back=-0.02)]
        steps = np.linspace(-math.pi / 2, math.pi / 2, 17)
        back = [[(abs(math.sin(t)) * HALF * 0.98, t * HALF), (HALF, t * HALF)] for t in steps]
        pos = np.array([(*q, -0.012) for pair in back for q in pair], F32)
        idx = [v for i in range(16) for v in (2 * i, 2 * i + 1, 2 * i + 3, 2 * i, 2 * i + 3, 2 * i + 2)]
        web.append(mesh.MeshData(pos, np.tile(np.float32((0, 0, 1)), (len(pos), 1)), pos[:, :2] / SPAN, idx).shaded(0.4))
        parts.append(bend(mesh.merge(web), lambda p: _over(p, spring)).transformed(m3.rotate_y(k * math.pi / 2)))
    if ribs:
        parts.append(groins(rng, spring))
    return mesh.merge(parts)


def groins(rng, spring: float = SPRING, radius: float = 0.075, boss: bool = True):
    """The ribs along a vault's two groins, in lengths of moulded stone, and the boss where they cross."""
    parts = []
    for k in range(2):
        cuts = np.linspace(-math.pi / 2, math.pi / 2, 12)
        for a, b in zip(cuts[:-1], cuts[1:], strict=True):
            t = np.linspace(a + 0.006, b - 0.006, 4)
            r = HALF - 0.035
            line = np.stack([np.sin(t) * r, spring + np.cos(t) * r, np.sin(t) * r * (1 if k else -1)], axis=1)
            rib = mesh.sweep(line, radius * rng.uniform(0.95, 1.05), sides=8)
            parts.append(mesh.MeshData(rib.positions, rib.normals, rib.uvs * (0.4, 0.3) + rng.random(2), rib.indices).shaded(rng.uniform(0.82, 1.08)))
    if boss:
        y = spring + HALF
        parts.append(mesh.tube([(y - 0.2, 0.02, 0.02), (y - 0.19, 0.09, 0.09), (y - 0.13, 0.14, 0.14), (y - 0.09, 0.15, 0.15), (y - 0.08, 0.2, 0.2), (y - 0.03, 0.21, 0.21), (y, 0.18, 0.18)], 12))
    return mesh.merge(parts)


def arch(seed: int, inner: float = 1.3, outer: float = HALF + 0.05, deep: float = 0.36, spring: float = SPRING, stones: int = 15):
    """The arch between two cells: wedge stones over the way (which runs along z)."""
    rng = np.random.default_rng(seed)
    ring = hewn(_ring(0, math.pi, stones, inner, outer, -deep / 2, deep / 2, spring), rng, 0.016, rng.uniform(0.78, 1.08, stones))
    return mesh.merge([ring, _mortar(inner + 0.022, outer - 0.03, deep - 0.044, spring)])


def _mortar(r0: float, r1: float, deep: float, spring: float, steps: int = 18):
    """What shows in the joints of an arch: a plain ring inside its stones."""
    a = np.linspace(0, math.pi, steps + 1)
    c, s = np.cos(a), np.sin(a)
    pos, nor, idx = [], [], []
    for z in (1, -1):
        for r in (r0, r1):
            pos.append(np.stack([c * r, spring + s * r, np.full(steps + 1, z * deep / 2)], axis=1))
            nor.append(np.tile([0.0, 0.0, float(z)], (steps + 1, 1)))
    for z in (1, -1):
        pos.append(np.stack([c * r0, spring + s * r0, np.full(steps + 1, z * deep / 2)], axis=1))
        nor.append(np.stack([-c, -s, c * 0], axis=1))
    i = np.arange(steps)
    n = steps + 1
    for a0, b0, flip in ((0, n, False), (2 * n, 3 * n, True), (4 * n, 5 * n, True)):
        q = np.stack([a0 + i, b0 + i, b0 + i + 1, a0 + i, b0 + i + 1, a0 + i + 1], axis=1)
        idx.append((q[:, ::-1] if flip else q).reshape(-1))
    pos, nor = np.concatenate(pos), np.concatenate(nor)
    return mesh.MeshData(pos, nor, (pos[:, :2] + pos[:, 2:]) / SPAN, np.concatenate(idx), grain_along(nor, (1, 0, 0))).shaded(0.42)


def joists(seed: int, height: float = 2.86):
    """A cellar's ceiling: boards on three oak joists (they run along x)."""
    rng = np.random.default_rng(seed)
    boards = []
    xs = np.linspace(-HALF, HALF, 9)
    for a, b in zip(xs[:-1], xs[1:], strict=True):
        boards.append(box_corners(((a + b) / 2, height + 0.03 + rng.uniform(-0.008, 0.008), 0), (b - a - 0.012, 0.05, CELL)))
    planks = hewn(boards, rng, 0.007, rng.uniform(0.55, 0.85, len(boards)), tile=1.1)
    beams = [box_corners((0, height - 0.09, z), (CELL, 0.18, 0.15)) for z in (-1.0, 0.0, 1.0)]
    beams = _grain(hewn(beams, rng, 0.02, rng.uniform(0.8, 1.0, 3), tile=1.1))
    roof = sheet(-HALF, -HALF, HALF, HALF, 0.0, 0.05).transformed(m3.translate(0, height + 0.06, 0) @ m3.rotate_x(math.pi / 2))
    return mesh.merge([planks, beams, roof])


def _grain(data):
    """Turn the picture a quarter, so wood grain runs along x."""
    t = data.tangents.copy()
    t[:, :3] = np.cross(data.normals, t[:, :3])                    # what ran up now runs along, and the other way about
    return mesh.MeshData(data.positions, data.normals, data.uvs[:, ::-1] * (-1, 1), data.indices, t)


def lintel(seed: int, height: float = 2.86):
    """The great beam between two cells of a cellar (the way runs along z), and its braces."""
    rng = np.random.default_rng(seed)
    top = height - 0.02
    beam = _grain(hewn([box_corners((0, top - 0.13, 0), (CELL, 0.3, 0.26))], rng, 0.03, 1.0, tile=1.1))
    parts = [beam]
    for s in (-1, 1):
        a, b = np.array([s * (HALF - 0.12), top - 0.95]), np.array([s * (HALF - 0.78), top - 0.24])
        d = (b - a) / np.linalg.norm(b - a)
        side = np.array([-d[1], d[0]]) * 0.065
        p = [a - side, a + side, b + side, b - side]
        if s > 0:
            p = p[::-1]
        corners = [[(*q, -0.06) for q in p] + [(*q, 0.06) for q in p]]
        parts.append(hewn(corners, rng, 0.014, 0.95, tile=1.1))
    return mesh.merge(parts)


def hanging(seed: int):
    """The Deep's roof: basalt columns seen from below, some hanging lower."""
    rng = np.random.default_rng(seed)
    c = hex_grid(-HALF, HALF, -HALF, HALF, 0.2)
    edge = np.abs(c).max(axis=1) / HALF
    drop = CROWN - 0.05 - rng.gamma(1.4, 0.07, len(c)) - 0.55 * np.clip(edge - 0.55, 0, 1) ** 1.5 * rng.uniform(0.3, 1.5, len(c))
    # built growing towards +z, then turned to hang from above
    roof = prisms(c, 0.2, -drop, rng, base=-CROWN - 0.5, bevel=0.02)
    lid = sheet(-HALF, -HALF, HALF, HALF, 0.0, 0.05).transformed(m3.translate(0, CROWN + 0.3, 0) @ m3.rotate_x(math.pi / 2))
    return mesh.merge([roof.transformed(m3.rotate_x(math.pi / 2)), lid])


# ---------------------------------------------------------------------------- uprights
def column(radius: float = 0.165, spring: float = SPRING, seed: int = 0):
    """A round column on a moulded base, with a spreading capital."""
    r = radius
    sides = 20
    base = mesh.tube([(-0.05, r * 1.75, r * 1.75), (0.13, r * 1.75, r * 1.75), (0.145, r * 1.68, r * 1.68), (0.15, r * 1.5, r * 1.5), (0.185, r * 1.56, r * 1.56),
                      (0.22, r * 1.5, r * 1.5), (0.235, r * 1.25, r * 1.25), (0.26, r * 1.22, r * 1.22), (0.29, r * 1.28, r * 1.28), (0.315, r * 1.2, r * 1.2), (0.33, r * 1.0, r * 1.0)], sides)
    drums = []
    ys = np.linspace(0.33, spring - 0.3, 4)
    for a, b in zip(ys[:-1], ys[1:], strict=True):
        drums.append(mesh.tube([(a, r * 0.94, r * 0.94), (a + 0.006, r, r), (b - 0.006, r * 0.985, r * 0.985), (b, r * 0.93, r * 0.93)], sides))
    y = spring - 0.3
    cap = mesh.tube([(y, r, r), (y + 0.012, r * 1.17, r * 1.17), (y + 0.035, r * 1.2, r * 1.2), (y + 0.05, r * 1.05, r * 1.05), (y + 0.12, r * 1.12, r * 1.12), (y + 0.2, r * 1.5, r * 1.5),
                     (y + 0.225, r * 1.74, r * 1.74), (y + 0.23, r * 1.86, r * 1.86), (y + 0.3, r * 1.9, r * 1.9), (y + 0.31, r * 1.84, r * 1.84)], sides)
    rng = np.random.default_rng(seed + 5)
    out = []
    for part, k in [(base, 0.85), *((d, rng.uniform(0.86, 1.05)) for d in drums), (cap, 1.0)]:
        uv = np.stack([part.uvs[:, 0] * math.tau * r / SPAN, -part.positions[:, 1] / SPAN], axis=1) + rng.random(2)
        out.append(mesh.MeshData(part.positions, part.normals, uv, part.indices).shaded(k))
    return mesh.merge(out)


def pier(radius: float = 0.27, spring: float = SPRING):
    """A cistern's squat eight-sided pier with a plain block for a capital."""
    turn = math.pi / 8
    r = radius
    parts = [mesh.tube([(y0, r * a, r * a), (y1, r * b, r * b)], 8, caps=True, turn=turn)
             for y0, y1, a, b in ((-0.1, 0.24, 1.3, 1.3), (0.24, 0.3, 1.3, 1.02), (0.3, spring - 0.34, 1.0, 0.97), (spring - 0.34, spring - 0.2, 1.0, 1.28), (spring - 0.2, spring + 0.02, 1.3, 1.3))]
    out = []
    for p in parts:                                               # flat faces, not a round column
        tri = p.indices
        pos = p.positions[tri]
        flat = mesh.MeshData(pos, None, None, np.arange(len(pos)))
        n = flat.normals
        u = np.where(np.abs(n[:, 1]) > 0.7, pos[:, 0], pos[:, 0] * -n[:, 2] + pos[:, 2] * n[:, 0])
        v = np.where(np.abs(n[:, 1]) > 0.7, pos[:, 2], -pos[:, 1])
        out.append(mesh.MeshData(pos, n, np.stack([u, v], axis=1) / SPAN, np.arange(len(pos))))
    return mesh.merge(out).shaded(lambda p: 0.62 + 0.38 * np.clip(p[:, 1] / 0.5, 0, 1))


def post(seed: int = 0, height: float = 2.86):
    """An oak post on a stone pad."""
    rng = np.random.default_rng(seed + 11)
    return hewn([box_corners((0, height / 2 + 0.06, 0), (0.25, height - 0.12, 0.25))], rng, 0.03, 1.0, tile=1.1)


def pad(seed: int = 0):
    rng = np.random.default_rng(seed + 13)
    return hewn([box_corners((0, 0.04, 0), (0.46, 0.2, 0.46), 0.1)], rng, 0.03, 0.9)


def cluster(seed: int = 0):
    """Basalt columns grown together where four cells meet."""
    rng = np.random.default_rng(seed + 17)
    r = 0.15
    d = r * math.sqrt(3)
    c = [(0.0, 0.0)] + [(math.cos(a) * d, math.sin(a) * d) for a in np.arange(6) / 6 * math.tau]
    tops = [CROWN + 0.2] + [CROWN + 0.2 if rng.random() < 0.4 else rng.uniform(0.35, 2.4) for _ in range(6)]
    return prisms(c, r, tops, rng, base=-0.1, bevel=0.014).transformed(m3.rotate_x(-math.pi / 2))


# ---------------------------------------------------------------------------- underfoot
_DOWN = m3.rotate_x(-math.pi / 2)


def flags(seed: int, small: float = 0.62, uneven: float = 0.012, level: float = 0.0, gap: float = 0.011, bevel: float = 0.02):
    """Flagstones over one cell, every one lying a little differently. Their tops are about y = ``level``."""
    rng = np.random.default_rng(seed)
    cut: list = []
    parcel(rng, -HALF, -HALF, HALF, HALF, small, cut)
    b = np.array(cut) + np.array([gap, gap, -gap, -gap]) / 2
    n = len(b)
    front = level + rng.normal(0, uneven, n).clip(-2.2 * uneven, 1.4 * uneven)
    stones = slabs(rects(b), front, rng, bevel, rng.uniform(0.7, 1.05, n), back=min(-0.05, level - 0.06), tilt=0.02)
    bed = sheet(-HALF, -HALF, HALF, HALF, level - 0.03, 0.35)
    return mesh.merge([stones, bed]).transformed(_DOWN)


def setts(seed: int):
    """A cellar floor of bricks laid flat."""
    rng = np.random.default_rng(seed)
    rows, cols = 16, 8
    h, w = CELL / rows, CELL / cols
    quads = []
    for r in range(rows):
        off = w / 2 if r % 2 else 0.0
        for i in range(-1, cols + 1):
            a, b = max(-HALF, -HALF + i * w + off), min(HALF, -HALF + (i + 1) * w + off)
            if b - a > 0.05:
                y = -HALF + r * h
                quads.append((a + 0.006, y + 0.006, b - 0.006, y + h - 0.006))
    n = len(quads)
    worn = slabs(rects(quads), rng.normal(0, 0.005, n), rng, 0.012, rng.uniform(0.62, 1.0, n), tilt=0.035)
    return mesh.merge([worn, sheet(-HALF, -HALF, HALF, HALF, -0.018, 0.4)]).transformed(_DOWN)


def litter(seed: int, amount: float = 0.06, thick: float = 0.05):
    """Earth or moss lying over a floor in drifts (``growth``, laid down)."""
    g = growth(seed, CELL, amount, thick, floor=True, cells=26)
    return g.transformed(_DOWN @ m3.translate(0, -HALF, 0))


def causeway(seed: int):
    """The Deep's floor: the tops of basalt columns, worn almost level."""
    rng = np.random.default_rng(seed)
    c = hex_grid(-HALF, HALF, -HALF, HALF, 0.2)
    tiles = prisms(c, 0.2, rng.normal(-0.012, 0.012, len(c)).clip(-0.04, 0.012), rng, base=-0.12, bevel=0.016)
    return mesh.merge([tiles, sheet(-HALF, -HALF, HALF, HALF, -0.07, 0.2)]).transformed(_DOWN)


def pool():
    """A sheet of water over one cell."""
    s = mesh.plane(CELL, CELL)
    return mesh.MeshData(s.positions, s.normals, s.uvs / 3.0, s.indices, s.tangents)


# ---------------------------------------------------------------------------- stand-ins that cast the shadows
def block_wall(height: float = CROWN):
    """What a wall is to a lamp: one flat sheet, a little behind the stones' faces."""
    return sheet(-HALF - 0.05, -0.2, HALF + 0.05, height + 0.3, -0.035)


def block_niche(height: float = CROWN):
    """The same with a hole in it, so a lamp shines into the niche."""
    x, y0, y1 = 0.45, 0.95, 2.05
    w, h = HALF + 0.05, height + 0.3
    return mesh.merge([sheet(-w, -0.2, w, y0, -0.035), sheet(-w, y1, w, h, -0.035), sheet(-w, y0, -x, y1, -0.035), sheet(x, y0, w, y1, -0.035)])


def block_arch(inner: float = 1.3, deep: float = 0.36, spring: float = SPRING, steps: int = 12):
    """An arch and the wall above it, just inside the stones."""
    d, r = deep / 2 - 0.02, inner + 0.02
    a = np.linspace(0, math.pi, steps + 1)
    low = [(math.cos(t) * r, spring + math.sin(t) * r) for t in a]
    pos, idx = [], []
    for z in (d, -d):
        for x, y in low:
            pos += [(x, y, z), (x * (HALF + 0.02) / r, CROWN + 0.2, z)]
    n = 2 * (steps + 1)
    for i in range(steps):
        for b in (0, n):
            j = b + 2 * i
            idx += [j, j + 2, j + 3, j, j + 3, j + 1]
        idx += [2 * i, 2 * i + 2, n + 2 * i + 2, 2 * i, n + 2 * i + 2, n + 2 * i]
    return mesh.MeshData(np.array(pos, F32), None, None, idx)


def block_post(rows, sides: int = 10):
    """A column's outline: (height, radius) rows."""
    return mesh.tube([(y, r, r) for y, r in rows], sides)
