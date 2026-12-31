"""The salsabil, for the engine: a leaning wall of black stone with water running down it, in a niche of a courtyard, and six cut
gems that the water carries.

Metres. The wall leans back by ``LEAN``; ``wall()`` is where something on it stands: x across, y up along it, z out of it. Column 0 is
on the left and row 0 at the top, as in the rules. Nothing here is loaded from a file, and without a GL context the shapes are plain
data, so tests can measure them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from ...engine import cutstone, mesh, procedural, textures
from ...engine import math3d as m3
from ...engine.environment import Environment, _clamp_sun, _float_texture, equirect_dirs, sun_direction
from ...engine.material import Material, srgb_to_linear
from ...engine.painting import rgba, step
from ...engine.renderer3d import Camera, Fog, PointLight
from ..block_roll import lake3d as lk
from ..block_roll import surfaces3d as sf
from ..block_roll.pillars3d import hewn
from ..paddle_duel.surfaces3d import marble
from . import board as B

F32 = np.float32
CELL = 0.25
HALF = CELL * B.N / 2
LEAN = math.radians(13)
FOOT = 0.17                                          # how high the lowest row begins, above the water of the basin
ROOMY = 1.5                                          # windows wider than this have room for words beside the wall
POST = {"bloom": 0.07, "vignette": 0.30, "contrast": 1.03}
GEM = 0.105                                          # half a gem's width
FRAME = 0.15                                         # the marble round the wall
GAUGE = HALF + FRAME + 0.17                          # where the two glass columns stand
OPEN = GAUGE + 0.2                                   # half the niche's width
SPRING = 2.55                                        # where its arch begins

# the colour that is left of white light after one gem's width
COLOURS = [(0.88, 0.022, 0.21), (0.09, 0.58, 1.0), (1.0, 0.74, 0.07), (0.03, 0.74, 0.25), (0.46, 0.12, 0.94), (1.0, 0.315, 0.026)]
NAMES = ["Ruby", "Topaz", "Citrine", "Emerald", "Amethyst", "Sunstone"]
DIAMOND = (0.90, 0.95, 1.0)


def lin(c, k: float = 1.0) -> tuple:
    return tuple(srgb_to_linear(v) * k for v in c[:3])


WALL = m3.translate(0.0, FOOT, 0.0) @ m3.rotate_x(-LEAN)


def wall(x: float, y: float, z: float = 0.0) -> np.ndarray:
    return (WALL @ np.array((x, y, z, 1.0)))[:3]


def cell(col: float, row: float) -> tuple:
    """The middle of a cell, on the wall."""
    return (col + 0.5) * CELL - HALF, (B.N - 0.5 - row) * CELL


# ---------------------------------------------------------------------------- the stones
def _outline(kind: int) -> np.ndarray:
    def rim(n, r=1.0, turn=0.0):
        a = np.arange(n) * math.tau / n + turn
        return np.stack([np.cos(a), np.sin(a)], axis=1) * r

    if kind == 0:
        return rim(16, 0.99, math.tau / 32)
    if kind == 1:                                    # an upright lozenge
        return np.array([(-0.10, 1.12), (-0.86, 0.06), (-0.86, -0.06), (-0.10, -1.12), (0.10, -1.12), (0.86, -0.06), (0.86, 0.06), (0.10, 1.12)])
    if kind == 2:                                    # a trilliant: three sides that swell a little
        p = []
        for k in range(3):
            a = math.pi / 2 + k * math.tau / 3
            b = a + math.tau / 3
            u, v = np.array((math.cos(a), math.sin(a))), np.array((math.cos(b), math.sin(b)))
            out = (u + v) / np.linalg.norm(u + v)
            for t in (0.04, 0.35, 0.65, 0.96):
                p.append((u * (1 - t) + v * t) * 1.14 + out * 0.15 * math.sin(t * math.pi) + (0, -0.14))
        return np.array(p)
    if kind == 3:                                    # an emerald cut
        w, h, c = 0.76, 0.98, 0.27
        return np.array([(w - c, -h), (w, -h + c), (w, h - c), (w - c, h), (c - w, h), (-w, h - c), (-w, c - h), (c - w, -h)])
    if kind == 4:                                    # a hexagon lying down: told from the round one without its colour
        return rim(6, 1.12) * (1.0, 0.80)
    if kind == 5:                                    # a drop
        a = np.linspace(math.radians(-218), math.radians(38), 13)
        body = np.stack([np.cos(a), np.sin(a)], axis=1) * 0.80 + (0, -0.26)
        return np.concatenate([body, [(0.07, 1.14), (-0.07, 1.14)]])
    return rim(8, 1.0, math.tau / 16)


def _sides(o) -> list:
    """Which way each side of an outline (anticlockwise) faces."""
    e = np.roll(o, -1, 0) - o
    return np.arctan2(-e[:, 0], e[:, 1]).tolist()


@lru_cache(maxsize=None)
def stone(kind: int):
    """The cut of a kind of gem (6: the prism): its faces and its mesh, one unit from the middle to the rim, its table towards z."""
    o = _outline(kind)
    side = _sides(o)
    rim = cutstone.facets(o, side, 1.0, 0.0, 90)
    table = np.array([(0.0, 0.0, 1.0, 0.40)])
    g = 0.05                                         # half the thickness of the rim
    f = cutstone.facets
    if kind == 3:                                    # steps
        parts = [f(o, side, 1.0, g, 52), f(o, side, 0.86, 0.23, 38), f(o, side, 1.0, -g, 128), f(o, side, 0.80, -0.36, 138), f(o, side, 0.42, -0.70, 152)]
        table = np.array([(0.0, 0.0, 1.0, 0.36)])
    elif kind in (0, 6):
        n = 8
        a = [k * math.tau / n for k in range(n)]
        b = [(k + 0.5) * math.tau / n for k in range(n)]
        c = [(k + 0.25 + 0.5 * j) * math.tau / n for k in range(n) for j in range(2)]
        parts = [f(o, a, 1.0, g, 36), f(o, c, 1.0, g, 43), f(o, b, 0.80, 0.235, 24), f(o, b, 1.0, -g, 180 - 41.5), f(o, a, 1.0, -g, 180 - 44.0)]
    elif kind == 4:
        b = [math.atan2(*(o[(k + 1) % 6][::-1])) for k in range(6)]
        parts = [f(o, side, 1.0, g, 44), f(o, b, 0.93, 0.13, 30), f(o, side, 1.0, -g, 130), f(o, side, 0.72, -0.42, 141), f(o, b, 0.80, -0.36, 140)]
    elif kind == 1:
        long = [side[k] for k in (0, 2, 4, 6)]
        parts = [f(o, side, 1.0, g, 45), f(o, long, 0.80, 0.22, 30), f(o, side, 1.0, -g, 130), f(o, long, 0.62, -0.42, 143)]
    else:                                            # the trilliant and the drop
        parts = [f(o, side, 1.0, g, 42), f(o, side[::2], 0.82, 0.215, 27), f(o, side, 1.0, -g, 132), f(o, side[::2], 0.66, -0.42, 143)]
    return cutstone.cut(np.concatenate([rim, table, *parts]))


def light_below(kind: int, size: int = 96, rays: int = 24000) -> np.ndarray:
    """The light a stone gathers on the wall behind it, 0..1, on a square twice as wide as the stone: found by sending light through it."""
    planes, _m = stone(kind)
    rng = np.random.default_rng(kind)
    way = np.array((0.30, -0.42, -0.86))
    way /= np.linalg.norm(way)
    n = planes[:, :3]
    p = np.stack([rng.uniform(-1.5, 1.5, rays), rng.uniform(-1.5, 1.5, rays), np.full(rays, 1.5)], axis=1)
    p[:, :2] -= way[:2] / way[2] * 1.5 * -1
    # in through the last face it passes from outside
    k = n @ way
    t = (planes[None, :, 3] - p @ n.T) / np.where(np.abs(k) < 1e-9, 1e-9, k)
    enter = np.where(k < 0, t, -1e9)
    leave = np.where(k > 0, t, 1e9)
    i = enter.argmax(1)
    ok = enter.max(1) < leave.min(1)
    p, i = p[ok] + enter.max(1)[ok, None] * way, i[ok]

    def bent(d, m, eta):
        c = -(d * m).sum(1, keepdims=True)
        s = 1 - eta * eta * (1 - c * c)
        return eta * d + (eta * c - np.sqrt(np.maximum(s, 0))) * m, s[:, 0] > 0

    d, _ = bent(np.tile(way, (len(p), 1)), n[i], 1 / 1.77)
    hits = []
    for _ in range(4):
        k = d @ n.T
        t = np.where(k > 1e-6, (planes[None, :, 3] - p @ n.T) / np.where(np.abs(k) < 1e-9, 1e-9, k), 1e9)
        j = t.argmin(1)
        p = p + np.maximum(t.min(1), 0)[:, None] * d
        o, free = bent(d, -n[j], 1.77)
        down = free & (o[:, 2] < -0.05)
        q = p[down] + o[down] * ((-1.0 - p[down, 2]) / o[down, 2])[:, None]
        hits.append(q[:, :2])
        keep = ~free
        p, d, j = p[keep], d[keep], j[keep]
        d = d - 2 * (d * n[j]).sum(1, keepdims=True) * n[j]
        p = p - n[j] * 1e-6
        if not len(p):
            break
    h = np.concatenate(hits)
    pic, _x, _y = np.histogram2d(-h[:, 1], h[:, 0], bins=size, range=[[-2, 2], [-2, 2]])
    for ax in (0, 1):
        for _ in range(2):
            pic = (np.roll(pic, 1, ax) + 2 * pic + np.roll(pic, -1, ax)) / 4
    y, x = (np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1
    pic *= step(1.0, 0.7, np.hypot(x, y))
    return np.clip(pic / np.percentile(pic[pic > 0], 97), 0, 1).astype(F32)


def streaks(size: int = 512, seed: int = 5) -> np.ndarray:
    """Threads of water running down: long bright lines on black. It repeats."""
    rng = np.random.default_rng(seed)
    f = np.fft.fftfreq(size) * size
    fy, fx = np.meshgrid(f, f, indexing="ij")
    out = np.zeros((size, size))
    for thin, long in ((34.0, 2.2), (70.0, 5.0)):
        n = np.fft.ifft2(np.fft.fft2(rng.normal(0, 1, (size, size))) * np.exp(-((fx / thin) ** 2) - (fy / long) ** 2)).real
        n /= n.std()
        out += np.clip(1 - np.abs(n) * 3.2, 0, 1) ** 2 * step(-0.6, 1.2, np.roll(n, size // 3, 1))
    return rgba(np.repeat(np.clip(out * 0.75, 0, 1)[..., None], 3, 2).astype(F32))


def paving(size: int = 1024) -> np.ndarray:
    """The courtyard's floor: honey stone and black lozenges between white bands. 1.2 metres of it; it repeats."""
    y, x = (np.mgrid[0:size, 0:size] + 0.5) / size
    u, v = np.abs((x * 2) % 1 - 0.5), np.abs((y * 2) % 1 - 0.5)       # two tiles each way
    worn = procedural.fbm(size, size, 5, 5, 0.55, 23)[..., None]
    honey, white, black = (np.array(c, F32) / 255 for c in ((206, 176, 138), (232, 224, 210), (52, 48, 52)))
    d = u + v
    k = step(0.405, 0.411, d)[..., None]
    rgb = honey * (1 - k) + white * k
    k = (step(0.30, 0.306, d) * step(0.336, 0.330, d))[..., None]
    rgb = rgb * (1 - k) + black * k
    k = step(0.88, 0.888, d)[..., None]
    rgb = rgb * (1 - k) + black * k
    joint = step(0.004, 0.001, np.minimum(0.5 - u, 0.5 - v))[..., None]
    return rgba((rgb * (0.82 + 0.3 * worn) * (1 - 0.5 * joint)).astype(F32))


def goldwork() -> dict:
    """What marks a stone with a power: a bar with a point at each end for a row or a column, and a star for a burst."""
    bar = []
    for s in (-1, 1):
        bar.append(mesh.extrude([(s * 0.66, -0.38), (s * 1.26, 0.0), (s * 0.66, 0.38), (s * 0.80, 0.0)], 0.16, 0.05))
    rails = [mesh.sweep([(-0.95, y, 0.38), (-0.5, y * 1.0, 0.46), (0.5, y, 0.46), (0.95, y, 0.38)], 0.065, 8) for y in (-0.15, 0.15)]
    points = [p for pair in bar for p in pair]
    star = []
    for k in range(8):
        a = k * math.tau / 8
        for part in mesh.extrude([(0.90, -0.22), (1.27, 0.0), (0.90, 0.22)], 0.14, 0.04):
            star.append(part.transformed(m3.rotate_z(a)))
    ring = mesh.torus(0.96, 0.065, 48, 10).transformed(m3.rotate_x(math.pi / 2))
    return {"line": mesh.merge([p.transformed(m3.translate(0, 0, 0.28)) for p in points] + rails), "burst": mesh.merge([*star, ring]), "ring": ring}


# ---------------------------------------------------------------------------- the wall
def _octagon(r: float, z: float, k: float = 0.5858) -> np.ndarray:
    c = r * (1 - k)
    return np.array([(r, -c, z), (r, c, z), (c, r, z), (-c, r, z), (-r, c, z), (-r, -c, z), (-c, -r, z), (c, -r, z)])


def seat() -> mesh.MeshData:
    """One cell: an eight-sided hollow that a gem sits in, with its sloping edge."""
    h = CELL / 2
    rings = [_octagon(h * 0.985, 0.0), _octagon(h * 0.93, 0.0), _octagon(h * 0.86, -0.016), _octagon(h * 0.80, -0.019)]
    pos, idx = [], []
    for a, b in zip(rings, rings[1:], strict=False):
        for i in range(8):
            j = (i + 1) % 8
            n = len(pos)
            pos += [a[i], a[j], b[j], b[i]]
            idx += [n, n + 1, n + 2, n, n + 2, n + 3]
    n = len(pos)
    pos += list(rings[-1])
    idx += [v for i in range(1, 7) for v in (n, n + i, n + i + 1)]
    pos = np.array(pos)
    return mesh.MeshData(pos, _flat(pos, idx), pos[:, :2] / 1.6, idx)


def _flat(pos, idx) -> np.ndarray:
    tri = np.asarray(idx).reshape(-1, 3)
    out = np.zeros((len(pos), 3))
    n = np.cross(pos[tri[:, 1]] - pos[tri[:, 0]], pos[tri[:, 2]] - pos[tri[:, 0]])
    for k in range(3):
        np.add.at(out, tri[:, k], n)
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)


def _bar(x0, y0, x1, y1, z0, z1, bevel=0.012) -> mesh.MeshData:
    return hewn(x1 - x0, y1 - y0, z1 - z0, bevel, tile=1.2, shift=(x0 * 0.7, y0 * 0.7)).transformed(m3.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))


def frame() -> dict:
    """Round the wall: marble in three steps, and a band of black and gold laid into it."""
    a, b, top = HALF + 0.012, HALF + FRAME, 2 * HALF
    marble_, dark, gold = [], [], []
    for lo, hi, z in ((a - 0.012, a + 0.022, 0.034), (a + 0.022, b - 0.03, 0.018), (b - 0.03, b, 0.045)):
        marble_ += [_bar(-hi, -0.02, -lo, top + 0.02, -0.08, z), _bar(lo, -0.02, hi, top + 0.02, -0.08, z)]
        marble_ += [_bar(-hi, top + lo - HALF, hi, top + hi - HALF, -0.08, z)]
    mid, step_ = (a + b) / 2 - 0.004, 0.0862
    n = round(top / step_)
    spots = [(s * mid, (k + 0.5) * top / n) for s in (-1, 1) for k in range(n)]
    wide = round(2 * mid / step_)
    spots += [(-mid + k * 2 * mid / wide, top + mid - HALF) for k in range(wide + 1)]
    for x, y in spots:
        for r, z, into in ((0.034, 0.0172, dark), (0.012, 0.0195, gold)):
            corners = [(x + r * math.cos(k * math.pi / 2), y + r * math.sin(k * math.pi / 2)) for k in range(4)]
            into.append(mesh.extrude(corners, 0.005, 0.001)[0].transformed(m3.translate(0, 0, z)))
    return {"marble": mesh.merge(marble_), "basalt": mesh.merge(dark), "gold": mesh.merge(gold)}


def foot() -> dict:
    """Below the lowest row: a marble step, and black stone cut in scales that break the water up before it falls into the pool."""
    w, low = HALF + FRAME, -FOOT / math.cos(LEAN) - 0.3
    scales = []
    h = CELL * (1 - 0.5858) / 2 * 1.0
    squares = [mesh.extrude([(x + a, y + b) for a, b in ((CELL / 2 - h, 0), (0, CELL / 2 - h), (h - CELL / 2, 0), (0, h - CELL / 2))], 0.004, 0.002)[0].transformed(m3.translate(0, 0, -0.004)) for x, y in studs()]
    r = 0.0625
    for row in range(int(-low / (r * 0.8))):
        for k in range(round(2 * HALF / (2 * r)) + row % 2):
            x = -HALF + (2 * k + 1 - row % 2) * r
            a = np.linspace(math.pi, math.tau, 13)
            shape = [(x + math.cos(t) * r * 0.97, -0.075 - row * r * 0.8 + math.sin(t) * r * 0.97) for t in a]
            inside = [(min(HALF, max(-HALF, u)), v) for u, v in shape]
            if max(u for u, _v in inside) - min(u for u, _v in inside) > 0.02:
                scales += [d.transformed(m3.translate(0, 0, -0.006 * (row % 3)) @ m3.rotate_x(0.0)) for d in mesh.extrude(inside, 0.012, 0.005)]
    return {"marble": mesh.merge([_bar(-w, -0.062, w, -0.004, -0.08, 0.030, 0.012), _bar(-w, low, -HALF, -0.066, -0.08, 0.028), _bar(HALF, low, w, -0.066, -0.08, 0.028)]),
            "basalt": mesh.merge([_bar(-HALF, low, HALF, -0.05, -0.08, -0.008, 0.002), _bar(-HALF, -0.05, HALF, 2 * HALF, -0.10, -0.022, 0.002), *scales, *squares])}


def studs() -> np.ndarray:
    """Where the small lozenges between the seats are."""
    k = np.arange(1, B.N)
    x, y = np.meshgrid(k * CELL - HALF, k * CELL)
    return np.stack([x.ravel(), y.ravel()], axis=1)


def spout() -> dict:
    """The mouth the water comes from: a gold lip under a row of small niches."""
    top = 2 * HALF + FRAME
    lip = [(-HALF, top + 0.03), (HALF, top + 0.03)]
    out = mesh.sweep([(x, y, 0.05) for x, y in lip], 0.022, 12)
    return {"gold": mesh.merge([out, _bar(-HALF, top - 0.004, HALF, top + 0.022, -0.05, 0.062, 0.004)]), "marble": _bar(-HALF - FRAME, top + 0.045, HALF + FRAME, top + 0.13, -0.08, 0.06, 0.014)}


def front(seed: int = 5) -> dict:
    """The courtyard's wall with the niche in it: courses of honey and grey stone, and the stones of the arch, turn about."""
    rng = np.random.default_rng(seed)
    out: dict = {"light": [], "dark": []}
    course, z0, z1 = 0.212, -0.72, 0.10
    y, k = SPRING - 15 * course, 0
    while y < 7.4:
        for s in (-1, 1):
            x = OPEN if y + course <= SPRING + 0.02 else None
            inner = OPEN
            if x is None:                            # beside the arch the wall begins where its ring ends
                yy = y + course / 2
                xs = np.linspace(0, OPEN + 0.46, 200)
                r = OPEN * 1.28 + 0.44
                top = SPRING + np.sqrt(np.maximum(r * r - (xs + OPEN * 1.28 - OPEN) ** 2, 0))
                under = xs[(top > yy) & (top > SPRING)]
                inner = float(under.max()) if len(under) else 0.0
            cuts = [inner]
            while cuts[-1] < 6.6:
                cuts.append(cuts[-1] + rng.uniform(0.42, 0.72))
            for a, b in zip(cuts, cuts[1:], strict=False):
                m = hewn(b - a - 0.004, course - 0.004, z1 - z0 + rng.uniform(-0.002, 0.002), 0.004, shift=tuple(rng.random(2) * 4))
                out["dark" if k % 4 == 3 else "light"].append(m.transformed(m3.translate(s * (a + b) / 2, y + course / 2, (z0 + z1) / 2)).shaded(rng.uniform(0.93, 1.03)))
        y += course
        k += 1
    r, n = OPEN * 1.28, 15                           # the ring of the arch
    far = math.acos((r - OPEN) / r)
    for s in (-1, 1):
        for i in range(n):
            a = far * (i + 0.5) / n
            w = far / n * (r + 0.22)
            x, yy = -(r - OPEN) + math.cos(a) * (r + 0.22), SPRING + math.sin(a) * (r + 0.22)
            m = hewn(0.44, w - 0.008, z1 - z0 + 0.05, 0.012, shift=tuple(rng.random(2) * 4)).transformed(m3.rotate_z(a))
            m = m.transformed(m3.translate(x, yy, (z0 + z1) / 2 + 0.02))
            out["light" if (i + 1) % 2 else "dark"].append(m if s > 0 else _mirror(m))
    return {k: mesh.merge(v) for k, v in out.items()}


def _mirror(d: mesh.MeshData) -> mesh.MeshData:
    """The same thing seen in a mirror that stands at x = 0."""
    flip = np.array((-1.0, 1.0, 1.0))
    t = np.concatenate([d.tangents[:, :3] * flip, -d.tangents[:, 3:]], axis=1)
    return mesh.MeshData(d.positions * flip, d.normals * flip, d.uvs, np.asarray(d.indices).reshape(-1, 3)[:, ::-1].reshape(-1), t)


def basin() -> dict:
    """The pool at the wall's foot, and the paving before it."""
    w, d = OPEN + 0.35, 1.02
    rim = [_bar(-w - 0.16, -0.5, w + 0.16, 0.075, d, d + 0.17, 0.02), _bar(-w - 0.16, -0.5, -w, 0.075, 0.10, d, 0.02), _bar(w, -0.5, w + 0.16, 0.075, 0.10, d, 0.02)]
    floor = mesh.plane(16, 9).transformed(m3.translate(0, -0.42, d + 4.6))
    return {"marble": mesh.merge(rim), "bed": mesh.plane(2 * w, d + 0.9).transformed(m3.translate(0, -0.30, d / 2 - 0.45)), "water": mesh.plane(2 * w, d + 0.8).transformed(m3.translate(0, 0, d / 2 - 0.4)), "floor": floor}


def gauge() -> dict:
    """A column of glass in gold, for water: what has been gathered, or the time that is left."""
    r, h = 0.047, 2 * HALF
    ends = [mesh.revolve([(0, y), (0.040, y), (0.074, y + 0.012), (0.074, y + 0.03), (0.058, y + 0.045), (0.066, y + 0.06), (0.066, y + 0.075), (0.0, y + 0.075)], 40) for y in (-0.075, h)]
    marks = [mesh.torus(r + 0.004, 0.0035, 40, 8).transformed(m3.translate(0, h * k / 8, 0)) for k in range(1, 8)]
    return {"gold": mesh.merge([*ends, *marks]), "glass": mesh.cylinder(r, h, 40, caps=False).transformed(m3.translate(0, h / 2, 0)), "water": mesh.cylinder(r * 0.86, 1.0, 40).transformed(m3.translate(0, 0.5, 0))}


def lamp() -> dict:
    """A hanging lamp of pierced brass and glass."""
    glass = mesh.revolve([(0.0, -0.17), (0.05, -0.165), (0.088, -0.12), (0.092, -0.05), (0.07, 0.0), (0.055, 0.03), (0.0, 0.03)], 32)
    top = mesh.revolve([(0.0, 0.03), (0.075, 0.03), (0.082, 0.042), (0.05, 0.08), (0.022, 0.12), (0.012, 0.17), (0.0, 0.18)], 32)
    ribs = [mesh.sweep([(0.05 * math.cos(a), -0.172, 0.05 * math.sin(a)), (0.092 * math.cos(a), -0.12, 0.092 * math.sin(a)), (0.096 * math.cos(a), -0.05, 0.096 * math.sin(a)), (0.074 * math.cos(a), 0.034, 0.074 * math.sin(a))], 0.0045, 6)
            for a in np.arange(10) * math.tau / 10]
    chain = mesh.cylinder(0.004, 3.0, 6).transformed(m3.translate(0, 1.67, 0))
    drop = mesh.sphere(0.018, 12, 8).transformed(m3.translate(0, -0.19, 0))
    return {"gold": mesh.merge([top, *ribs, chain, drop]), "glass": glass}


# ---------------------------------------------------------------------------- the hours
@dataclass(frozen=True)
class Hour:
    key: str
    name: str
    zenith: tuple
    horizon: tuple
    sun: tuple                                       # up, round (degrees; 90 is behind you), colour, strength
    walls: tuple                                     # the other side of the courtyard, which the gems look at
    level: float
    lamps: float
    water: tuple = (214, 238, 255)                   # what the threads of water look like
    glow: float = 0.0                                # light the stones give off themselves
    stars: float = 0.0
    exposure: float = 1.0
    colours: tuple = tuple(COLOURS)                  # of the stones: warm lamps would make one of red and orange


HOURS = {h.key: h for h in (
    Hour("morning", "Morning", (70, 128, 205), (214, 226, 236), (50, 62, (255, 244, 226), 5.0), (226, 204, 172), 1.0, 0.25, glow=0.035),
    Hour("afternoon", "Afternoon", (58, 104, 178), (255, 222, 184), (40, 116, (255, 214, 162), 5.2), (222, 172, 118), 0.85, 0.55, glow=0.055),
    Hour("night", "Night", (9, 16, 42), (32, 48, 86), (44, 112, (150, 178, 240), 0.55), (62, 56, 70), 0.55, 1.6, (150, 200, 255), 0.13, 1.0, 1.15,
         colours=((0.86, 0.020, 0.36), *COLOURS[1:5], (1.0, 0.43, 0.030))),
)}


def surroundings(hour: Hour, wide: int = 1024) -> np.ndarray:
    """What stands round the fountain, in linear light: the sky over the court, and the arcade across it. The gems are full of it."""
    d = equirect_dirs(wide, wide // 2).astype(F32)
    x, y, z = d[..., 0], d[..., 1], d[..., 2]
    flat = np.maximum(np.hypot(x, z), 1e-4)
    up = y / flat                                    # how high above the eye, a metre away
    turn = np.arctan2(x, z)
    k = np.clip(y, 0, 1)[..., None] ** 0.55
    sky = np.array(lin(hour.horizon), F32) * (1 - k) + np.array(lin(hour.zenith), F32) * k
    sun = sun_direction(math.radians(hour.sun[0]), math.radians(hour.sun[1]))
    to = np.clip(d @ sun, 0, 1)[..., None]
    sky = sky * 1.35 + np.array(lin(hour.sun[2], hour.sun[3]), F32) * (0.30 * to ** 14 + 5.0 * to ** 900)
    cloud = step(0.52, 0.80, procedural.noise3(np.stack([x, y * 2.2, z], axis=2) * 2.6, 5, 0.55, 4))[..., None] * (0.9 if hour.key != "night" else 0.15)
    sky = sky * (1 - cloud * 0.6) + np.array(lin((255, 250, 242), 1.25 * hour.level), F32) * cloud * 0.6
    court = 0.86 + 0.10 * (np.abs(((turn / math.tau * 24) % 1) - 0.5) > 0.40)      # the far wall's top, with its merlons
    stone = np.array(lin(hour.walls), F32) * (0.62 + 0.5 * np.clip(np.cos(turn - 0.5), 0, 1))[..., None] * hour.level * 1.2
    band = np.where((up * 7 % 1) > 0.5, 1.0, 0.72)[..., None]
    stone = stone * band
    bay = ((turn / math.tau * 14) % 1) - 0.5
    arch = (np.abs(bay) < 0.30) & (up < 0.42 - 1.5 * np.maximum(np.abs(bay) - 0.06, 0) ** 1.5) & (up > -0.30)
    inside = np.array(lin((34, 26, 24)), F32) * hour.level
    glow = np.exp(-((bay * 3.4) ** 2 + ((up - 0.10) * 7) ** 2) * 6)[..., None] * np.array(lin((255, 172, 84), 7.0 * hour.lamps), F32)
    stone = np.where(arch[..., None], inside + glow, stone)
    rgb = np.where((up < court)[..., None], stone, sky)
    ground = np.array(lin((96, 78, 62)), F32) * hour.level * 0.8
    rgb = np.where((up < -0.42)[..., None], ground, rgb)
    return rgb.astype(F32)


def environment(ctx, hour: Hour, rgb: np.ndarray | None = None) -> Environment:
    """``rgb``: its ``surroundings``, if they have been painted already."""
    sun = sun_direction(math.radians(hour.sun[0]), math.radians(hour.sun[1]))
    rgb = surroundings(hour) if rgb is None else rgb
    small = 0.25 * (rgb[0::2, 0::2] + rgb[1::2, 0::2] + rgb[0::2, 1::2] + rgb[1::2, 1::2])

    def send(p):
        t = _float_texture(ctx, (p.shape[1], p.shape[0]), np.dstack([p, np.ones(p.shape[:2], F32)]).astype(F32))
        t.build_mipmaps()
        return t

    env = Environment(ctx, send(_clamp_sun(small)), sun=sun, sun_color=lin(hour.sun[2], hour.sun[3]), background=send(rgb), samples=64)
    env.sun_disc = False
    return env


def camera(aspect: float, sway=(0.0, 0.0)) -> Camera:
    """Straight at the wall, so that every cell is as wide and as high as the next. A narrow screen steps back."""
    fov = 27.0
    high = 2 * HALF * (1.40 if aspect >= ROOMY else 1.64)      # metres the picture shows from top to bottom, at the wall
    wide = 2 * (GAUGE + 0.15)
    if high * aspect < wide:
        high = wide / aspect
    back = high / 2 / math.tan(math.radians(fov / 2))
    mid = HALF - 0.070 * 2 * HALF - 0.02 * max(0.0, high - 2.8) + (0.0 if aspect >= ROOMY else 0.17)      # (room for the words above it)
    eye, at_ = wall(sway[0], mid + sway[1], back), wall(sway[0] * 0.2, mid + sway[1] * 0.2, 0.0)
    return Camera(position=tuple(eye), target=tuple(at_), fov=fov, near=0.3, far=80.0)


# ---------------------------------------------------------------------------- the whole place
class Fountain:
    """The shapes and materials of the salsabil. ``scene`` queues all but the gems, ``jewels`` those."""

    def __init__(self, ctx):
        self.ctx, self.made = ctx, []
        mk = self._mk
        self.seat, self.stud = mk(seat()), mk(mesh.merge(list(mesh.extrude([(0.030, 0), (0, 0.030), (-0.030, 0), (0, -0.030)], 0.009, 0.004))))
        self.frame = {k: mk(d) for k, d in frame().items()}
        self.foot = {k: mk(d) for k, d in foot().items()}
        self.spout = {k: mk(d) for k, d in spout().items()}
        self.front = {k: mk(d) for k, d in front().items()}
        self.basin = {k: mk(d) for k, d in basin().items()}
        self.gauge = {k: mk(d) for k, d in gauge().items()}
        self.lamp = {k: mk(d) for k, d in lamp().items()}
        self.gold = {k: mk(d) for k, d in goldwork().items()}
        self.back = mk(_bar(-OPEN - 0.05, -0.6, OPEN + 0.05, 4.6, -0.80, -0.70, 0.01))
        self.sheet = mk(mesh.plane(1.0, 1.0, 1).transformed(m3.rotate_x(math.pi / 2)))
        self.card = mk(mesh.MeshData([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [(0, 0, 1)] * 4, [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3], [(1, 0, 0, 1)] * 4))
        self.bead = mk(mesh.sphere(1.0, 12, 8))
        self.ring = mk(mesh.torus(0.127, 0.0034, 8, 8).transformed(m3.rotate_z(math.pi / 8) @ m3.rotate_x(math.pi / 2)))      # round a seat
        self.round = mk(mesh.torus(1.0, 0.045, 64, 8).transformed(m3.rotate_x(math.pi / 2)))
        self.crown, self.trunk = mk(lk.crown(7, 11, 0.075, 4200)), mk(lk.trunk(3, 1.0))
        self.pot = mk(mesh.revolve([(0, 0), (0.17, 0), (0.20, 0.03), (0.27, 0.30), (0.25, 0.36), (0.285, 0.38), (0.285, 0.43), (0.24, 0.43), (0.24, 0.36), (0, 0.36)], 40))
        self.still: list = [{}, {}, {}, {}]               # what the renderer has worked out about the copies that never move
        self.stones = cutstone.Gems(ctx, [stone(k) for k in range(7)], bend=[1.77] * 6 + [2.2], fire=[0.035] * 6 + [0.16])
        self.shades = [mk(stone(k)[1]) for k in range(7)]          # stand-ins that cast the gems' shadows
        paint, bumps = sf.stone(1024)
        soft = (paint * 0.62 + np.uint8(255) * 0.38).astype(np.uint8)
        soft[..., 3] = 255
        soft, bumps = self._pic(soft), self._pic(bumps, srgb=False)
        black = self._pic(rgba(marble((40, 43, 50), (110, 116, 126), 1024, 1024, 3, 0.35)))
        cream = self._pic(rgba(marble((240, 233, 221), (190, 172, 148), 1024, 1024, 8, 0.5)))
        dents = self._pic(sf.enamel(), srgb=False)
        waves = self._pic(sf.ripples(), srgb=False)
        self.halo = self._pic(np.dstack([np.full((64, 64, 3), 255, np.uint8), _disc(64)]), repeat=False)
        light = dict(base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False)
        self.mat = {
            "basalt": Material("basalt", base_color=(92, 106, 132), roughness=0.17, base_color_tex=black, uv_scale=(1.0, 1.0), casts_shadow=False),
            "marble": Material("marble", roughness=0.36, base_color_tex=cream),
            "gold": Material("gold", base_color=(246, 196, 108), metallic=0.92, roughness=0.24, normal_tex=dents, normal_scale=0.25),
            "light": Material("honey stone", base_color=(214, 198, 180), roughness=0.78, base_color_tex=soft, normal_tex=bumps, normal_scale=0.45, uv_scale=(1.8, 1.8)),
            "dark": Material("grey stone", base_color=(98, 88, 92), roughness=0.70, base_color_tex=soft, normal_tex=bumps, normal_scale=0.45, uv_scale=(1.8, 1.8)),
            "floor": Material("floor", base_color=(226, 212, 196), roughness=0.42, base_color_tex=self._pic(paving()), uv_scale=(1 / 1.2, 1 / 1.2)),
            "bed": Material("bed", base_color=(26, 96, 104), roughness=0.4, uv_scale=(5.0, 2.0), base_color_tex=soft),
            "pool": Material("pool", base_color=(16, 62, 70), alpha=0.42, alpha_mode="blend", roughness=0.10, normal_tex=waves, normal_scale=0.35, planar_reflection=0.95, uv_scale=(6.0, 3.0), sunlit=0.4, casts_shadow=False),
            "film": Material("film", base_color=(120, 170, 190), alpha=0.03, alpha_mode="blend", roughness=0.10, normal_tex=waves, normal_scale=0.95, uv_scale=(5.0, 2.4), casts_shadow=False),
            "run": Material("run", alpha_mode="add", uv_scale=(1.0, 1.0), emissive_tex=(st := self._pic(streaks())), **light),
            "sheen": Material("sheen", alpha_mode="add", uv_scale=(0.45, 0.16), emissive_tex=st, **light),
            "fall": Material("fall", alpha_mode="add", emissive_tex=st, **light), "foam": Material("foam", alpha_mode="add", base_color_tex=self.halo, soft=0.05, **light),
            "glass": Material("glass", base_color=(224, 240, 244), alpha=0.10, alpha_mode="blend", roughness=0.04, casts_shadow=False),
            "column": Material("column", base_color=(10, 110, 130), roughness=0.08, emissive=(40, 190, 210), emissive_strength=0.32, casts_shadow=False),
            "amber": Material("amber", base_color=(170, 78, 10), roughness=0.08, emissive=(255, 150, 40), emissive_strength=0.30, casts_shadow=False),
            "warm glass": Material("warm glass", base_color=(255, 214, 160), roughness=0.3, emissive=(255, 176, 88), emissive_strength=1.0, casts_shadow=False),
            "leaf": Material("leaf", roughness=0.55, translucency=0.5, double_sided=True, base_color_tex=self._pic(sf.shades((((44, 92, 44), 3), ((66, 118, 52), 2), ((98, 142, 66), 1)), 5), repeat=False, mipmaps=False)),
            "bark": Material("bark", base_color=(98, 78, 62), roughness=0.9), "clay": Material("clay", base_color=(176, 104, 72), roughness=0.7, base_color_tex=soft, normal_tex=bumps, normal_scale=0.5),
            "orange": Material("orange", base_color=(255, 138, 28), roughness=0.42, normal_tex=dents, normal_scale=0.3, uv_scale=(3.0, 2.0)),
            "shade": Material("shade", shadow_only=True), "drop": Material("drop", base_color=(210, 232, 240), roughness=0.05, emissive=(200, 230, 255), emissive_strength=0.25, casts_shadow=False),
            "wave": Material("wave", alpha_mode="add", double_sided=True, **light),
            "halo": Material("halo", alpha_mode="add", base_color_tex=self.halo, double_sided=True, fog=0.0, **light),
        }
        for k in range(7):
            pic = light_below(k)
            self.mat["cast", k] = Material(f"cast {k}", alpha_mode="add", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False,
                                           emissive_tex=self._pic(rgba(np.repeat(pic[..., None], 3, 2)), repeat=False))
        c, r = np.meshgrid(np.arange(B.N), np.arange(B.N))
        self.cells = np.array([WALL @ m3.translate(*cell(a, b), 0) for a, b in zip(c.ravel(), r.ravel(), strict=True)], F32)
        self.studs = np.array([WALL @ m3.translate(x, y, 0.0) for x, y in studs()], F32)
        rng = np.random.default_rng(6)
        d = rng.normal(0, 1, (22, 3)) * (1, 0.6, 1)
        d[:, 2] = np.abs(d[:, 2])
        d[:, 1] = np.abs(d[:, 1]) - 0.12
        self.fruit = d / np.linalg.norm(d, axis=1, keepdims=True) * (0.80, 0.44, 0.80) + (0, 0.02, 0)

    def _mk(self, data):
        self.made.append(out := mesh.Mesh(self.ctx, data))
        return out

    def _pic(self, img, **kw):
        self.made.append(out := textures.Later(self.ctx, img, **{"repeat": True, "bleed": False, "mipmaps": True, **kw}))
        return out

    def release(self) -> None:
        for thing in (*self.made, self.stones):
            thing.release()

    # ------------------------------------------------------------------------ drawing
    LAMPS = ((-1.93, 1.42, 0.40), (1.93, 1.42, 0.40))

    def lights(self, hour: Hour, t: float) -> list:
        out = []
        for i, p in enumerate(self.LAMPS):
            k = hour.lamps * (1 + 0.04 * math.sin(t * 7 + i * 2) + 0.03 * math.sin(t * 11.3 + i))
            out.append(PointLight(p, (255, 172, 92), 1.5 * k, 5.0, soft=0.25, seen=True))
        # from inside the niche's arch, so that the wall never drowns in shade
        out.append(PointLight(tuple(wall(0, 2 * HALF + 0.7, 1.9)), (255, 236, 212), 0.55 + 0.9 * hour.lamps, 6.0, soft=0.9, seen=True))
        return out

    def scene(self, r, hour: Hour, t: float, gathered: float = 0.5, left: float = 0.8, surge: float = 0.0, low: float = 0.0) -> None:
        """``gathered``: how much of the level there is; ``left``: of the time or the swaps, and ``low`` is how near they are to
        their end. ``surge``: more water than usual."""
        m = self.mat
        r.draw_instanced(self.seat, m["basalt"], self.cells, still=self.still[0])
        r.draw_instanced(self.stud, m["gold"], self.studs, still=self.still[1])
        for parts in (self.frame, self.spout, self.foot):
            for k, shape in parts.items():
                r.draw(shape, m[k], WALL)
        for k, shape in self.front.items():
            r.draw(shape, m[k])
        r.draw(self.back, m["dark"])
        b = self.basin
        r.draw(b["marble"], m["marble"])
        r.draw(b["bed"], m["bed"])
        r.draw(b["floor"], m["floor"])
        m["pool"].uv_shift = (0.0, -t * 0.03)
        r.draw(b["water"], m["pool"])
        m["film"].uv_shift = (0.012 * math.sin(t * 0.7), -t * 0.42)
        r.draw(self.sheet, m["film"], WALL @ m3.translate(0, HALF - 0.28, 0.012) @ m3.scale(2 * HALF, 2 * HALF + 0.66, 1))
        wet = (0.16 + 0.42 * hour.level) * (1 + 1.6 * surge)                 # threads of water that catch the light, some quicker than others
        c = lin(hour.water, wet)
        m["run"].uv_scale, m["run"].uv_shift = (1.6, 0.62), (0.0, -t * 0.34)
        r.draw(self.sheet, m["run"], WALL @ m3.translate(0, HALF, 0.004) @ m3.scale(2 * HALF, 2 * HALF, 1), tint=(*c, 1))
        m["sheen"].uv_shift = (0.37, -t * 0.21)         # and the sheet they run in, wide and soft
        r.draw(self.sheet, m["sheen"], WALL @ m3.translate(0, HALF, 0.006) @ m3.scale(2 * HALF, 2 * HALF, 1), tint=(*(v * 0.45 for v in c), 1))
        drop = FOOT / math.cos(LEAN)
        m["fall"].uv_scale, m["fall"].uv_shift = (2.3, 0.30), (0.31, -t * 0.55)
        for z, k in ((0.016, 1.8), (0.030, 1.1)):
            r.draw(self.sheet, m["fall"], WALL @ m3.translate(0.0, -0.03 - drop / 2, z) @ m3.scale(2 * HALF, drop - 0.02, 1), tint=(*(v * k for v in c), 1))
        x = (np.arange(26) + 0.5) / 26 * 2 * HALF - HALF         # and where it falls into the pool
        a = np.arange(26) * 2.4
        size = 0.045 + 0.018 * np.sin(t * 6.1 + a)
        ms = np.tile(m3.rotate_x(-1.2), (26, 1, 1))
        ms[:, :3, 0] *= 0.075
        ms[:, :3, 1] *= size[:, None]
        ms[:, 0, 3], ms[:, 1, 3], ms[:, 2, 3] = x, 0.012, 0.075 + 0.02 * np.sin(a)
        r.draw_instanced(self.card, m["foam"], ms, np.tile((*(v * 1.5 for v in c), 1.0), (26, 1)))
        m["column"].emissive_strength = 0.32 + 1.6 * surge
        m["amber"].emissive_strength = 0.30 + 0.9 * low * (0.6 + 0.4 * math.sin(t * 8))
        for s, full in ((-1, gathered), (1, left)):
            at = WALL @ m3.translate(s * GAUGE, 0, 0.02)
            r.draw(self.gauge["gold"], m["gold"], at)
            r.draw(self.gauge["water"], m["column" if s < 0 else "amber"], at @ m3.scale(1, max(0.004, 2 * HALF * full), 1))
            r.draw(self.gauge["glass"], m["glass"], at)
        m["warm glass"].emissive_strength = 0.5 + 2.0 * hour.lamps
        for i, p in enumerate(self.LAMPS):
            at = m3.translate(p[0], p[1] + 0.07, p[2]) @ m3.rotate_z(0.012 * math.sin(t * 0.9 + i))
            r.draw(self.lamp["gold"], m["gold"], at)
            r.draw(self.lamp["glass"], m["warm glass"], at)
        for s, turn, still in ((-1, 0.0, self.still[2]), (1, 2.1, self.still[3])):
            at = m3.translate(s * 1.96, -0.62, 1.05) @ m3.rotate_y(turn)
            r.draw(self.pot, m["clay"], at)
            r.draw(self.trunk, m["bark"], at @ m3.translate(0, 0.38, 0) @ m3.scale(0.8, 0.72, 0.8))
            r.draw(self.crown, m["leaf"], at @ m3.translate(0, 1.36, 0) @ m3.scale(0.56))
            fruit = [] if still else [at @ m3.translate(0, 1.36, 0) @ m3.translate(*(f * 0.56)) @ m3.scale(0.030) for f in self.fruit]
            r.draw_instanced(self.bead, m["orange"], fruit, still=still)

    def jet(self, r, across: bool, line: int, k: float) -> None:
        """A row or a column of water let go all at once; ``k`` runs from 0 to 1 while it lasts."""
        mid = cell(3.5, line) if across else cell(line, 3.5)
        at = WALL @ m3.translate(*mid, 0.16) @ (m3.rotate_z(math.pi / 2) if across else m3.identity())
        k = (1 - k) ** 0.7
        r.draw(self.card, self.mat["halo"], at @ m3.scale(0.03 + 0.10 * k, HALF * 1.2, 1), tint=(0.7 * k, 1.5 * k, 2.0 * k, 1))
        for s in (-1, 1):
            r.draw(self.sheet, self.mat["fall"], at @ m3.translate(0, s * HALF / 2, 0.01) @ m3.scale(0.05 + 0.15 * k, HALF, 1), tint=(1.8 * k, 2.6 * k, 3.0 * k, 1))

    def wave(self, r, col: float, row: float, far: float, k: float, colour) -> None:
        """A ring of water that runs outwards over ``far`` cells; ``k`` runs from 0 to 1 while it lasts."""
        size = CELL * (0.35 + (far - 0.35) * (1 - (1 - k) ** 2))
        at = WALL @ m3.translate(*cell(col, row), 0.15)
        c = tuple(v * 2.4 * (1 - k) ** 1.4 for v in colour)
        r.draw(self.round, self.mat["wave"], at @ m3.scale(size), tint=(*c, 1))
        r.draw(self.card, self.mat["halo"], at @ m3.scale(size * 0.9), tint=(*(v * 0.35 for v in c), 1))

    def ray(self, r, a, b, k: float, colour) -> None:
        """A line of light from the cell ``a`` to the cell ``b`` (column, row)."""
        (x0, y0), (x1, y1) = cell(*a), cell(*b)
        at = WALL @ m3.translate((x0 + x1) / 2, (y0 + y1) / 2, 0.16) @ m3.rotate_z(math.atan2(y1 - y0, x1 - x0))
        k = (1 - k) ** 0.8
        long = math.hypot(x1 - x0, y1 - y0) / 2
        for thick, power in ((0.030, 1.6), (0.008, 4.0)):
            r.draw(self.card, self.mat["halo"], at @ m3.scale(long * 1.25, thick, 1), tint=(*(v * power * k for v in colour), 1))

    def rings(self, r, rows) -> None:
        """Rings of light round seats: (column, row, how bright)."""
        if rows:
            r.draw_instanced(self.ring, self.mat["wave"], np.array([WALL @ m3.translate(*cell(c, y), 0.016) for c, y, _k in rows], F32),
                             np.array([(k, 0.95 * k, 0.82 * k, 1) for _c, _y, k in rows], F32))

    def jewels(self, r, hour: Hour, pieces, t: float) -> None:
        """``pieces``: (kind or -1 for a prism, special, column, row, size x, size y, how far out, how much it shines, turn)."""
        g = self.stones
        g.begin()
        q = np.array(pieces, F32).reshape(-1, 9)
        special = q[:, 1].astype(int)
        cut = np.where((special == B.PRISM) | (q[:, 0] < 0), 6, q[:, 0]).astype(int)
        x, y = cell(q[:, 2], q[:, 3])
        cos, sin, flat = np.cos(q[:, 8]), np.sin(q[:, 8]), np.tile(np.eye(4, dtype=F32), (len(q), 1, 1))
        flat[:, 0, 0], flat[:, 0, 1], flat[:, 0, 3] = cos * GEM * q[:, 4], -sin * GEM * q[:, 5], x
        flat[:, 1, 0], flat[:, 1, 1], flat[:, 1, 3] = sin * GEM * q[:, 4], cos * GEM * q[:, 5], y
        flat[:, 2, 2], flat[:, 2, 3] = GEM * 0.95 * (q[:, 4] + q[:, 5]) / 2, 0.066 + q[:, 6]
        every = WALL @ flat
        flat[:, :2, 0] = flat[:, :2, 1] = 0              # the light that has gone through each lies on the wall, a little below
        flat[:, 0, 0] = flat[:, 1, 1] = flat[:, 2, 2] = GEM * q[:, 4] * 2.0
        flat[:, 0, 3] -= 0.02 * math.cos(math.radians(hour.sun[1]))
        flat[:, 1, 3] -= 0.022
        flat[:, 2, 3] = -0.012
        under = WALL @ flat
        colours = np.empty((len(q), 4), F32)
        colours[:, :3] = np.array([*hour.colours, DIAMOND], F32)[cut]
        colours[:, 3] = q[:, 7] + hour.glow
        light = 0.55 * hour.sun[3] * hour.level + 0.55 * hour.lamps
        tints = np.ones((len(q), 4), F32)
        tints[:, :3] = colours[:, :3] ** 0.8 * light * (1 + 1.5 * colours[:, 3:])
        for k in range(7):
            of = cut == k
            g.put(k, every[of], colours[of])
            r.draw_instanced(self.shades[k], self.mat["shade"], every[of])
            r.draw_instanced(self.card, self.mat["cast", k], under[of], tints[of])
        lines = np.isin(special, (B.LINE_H, B.LINE_V))
        bars = every[lines]
        bars[special[lines] == B.LINE_V] = bars[special[lines] == B.LINE_V] @ m3.rotate_z(math.pi / 2)
        gold = {"line": bars, "burst": every[special == B.BOMB]}
        for k, ms in gold.items():
            r.draw_instanced(self.gold[k], self.mat["gold"], ms)
        g.lamps = [(p, lin((255, 172, 92), 9.0 * hour.lamps), 260.0) for p in self.LAMPS]
        g.lamps.append((tuple(wall(-1.2, 3.1, 2.4)), lin((255, 244, 226), 5.0 * hour.level), 90.0))
        g.lamps.append((tuple(wall(1.9, 2.6, 2.0)), lin((226, 238, 255), 3.0 * hour.level), 140.0))
        n = WALL[:3, 2]
        g.ground = (tuple(n), tuple(v * (0.6 * hour.level + 0.4 * hour.lamps) for v in (0.09, 0.085, 0.09)))
        r.draw_solid(g)


def _disc(size: int) -> np.ndarray:
    y, x = (np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1
    return (np.clip(1 - np.hypot(x, y), 0, 1) ** 1.8 * 255).astype(np.uint8)


def fog(hour: Hour) -> Fog:
    return Fog(density=0.004, height_falloff=0.0, color=hour.horizon, start=6.0)
