"""What stands about in Lantern Maze's halls: urns, barrels, sacks, roots, ferns, chains and fallen stones.

Every piece is built against a wall: x along it, y up from the floor and z out into the hall, with the wall at z = 0.
None reaches further out than ``REACH``, which is less than the explorer keeps from a wall, so nobody ever walks
through one. A piece is a list of (surface, mesh) pairs; the surfaces are named in ``art3d``.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, procedural
from . import stone3d as st

REACH = 0.6                    # the explorer's middle stays 0.66 m off a wall
F32 = np.float32


def _fit(data, tile: float = st.SPAN):
    """Lay a lofted body's picture round it at its true size."""
    p = data.positions
    r = max(float(np.hypot(p[:, 0] - p[:, 0].mean(), p[:, 2] - p[:, 2].mean()).max()), 1e-3)
    uv = np.stack([data.uvs[:, 0] * math.tau * r / tile, -p[:, 1] / tile], axis=1)
    return mesh.MeshData(p, data.normals, uv, data.indices)


def _at(data, x=0.0, y=0.0, z=0.0, turn=0.0, lean=0.0):
    m = m3.translate(x, y, z) @ m3.rotate_y(turn)
    return data.transformed(m @ m3.rotate_z(lean) if lean else m)


def _wiggle(rng, n: int, size: float) -> np.ndarray:
    """A smooth random walk that starts at nothing."""
    k = np.cumsum(np.cumsum(rng.normal(0, 1, (n, 3)), axis=0), axis=0)
    return k / max(np.abs(k).max(), 1e-6) * size


# ---------------------------------------------------------------------------- the undercroft
def urn(seed: int = 0, tall: float = 0.46):
    rng = np.random.default_rng(seed)
    k = tall
    belly, neck = rng.uniform(0.26, 0.34), rng.uniform(0.1, 0.14)
    out = [(0, 0.15), (0.03, 0.16), (0.06, 0.12), (0.2, belly * 0.8), (0.42, belly), (0.6, belly * 0.86), (0.76, neck * 1.15), (0.86, neck), (0.94, neck * 1.4), (0.97, neck * 1.45), (0.965, neck * 1.1), (0.8, neck * 0.8)]
    body = _fit(mesh.tube([(y * k, r * k, r * k) for y, r in out], 20))
    parts = [body]
    for s in (-1, 1):
        a = np.linspace(-0.2, 1.0, 9)
        x = neck * k + np.sin(a * math.pi) .clip(-0.1, 1) * 0.12 * k
        parts.append(mesh.sweep(np.stack([x * s, (0.62 + 0.27 * a) * k, a * 0], axis=1), 0.018 * k / 0.46, 6))
    return [("pot", mesh.merge(parts))]


def candles(seed: int = 0):
    """Stubs burnt out long ago, in their own wax."""
    rng = np.random.default_rng(seed)
    parts = []
    for x, z, r, h in ((-0.09, 0, 0.034, 0.17), (0.0, 0.03, 0.03, 0.08), (0.085, -0.02, 0.036, 0.12)):
        ring = 1 + rng.uniform(-0.25, 0.4, 12)
        foot = mesh.loft([mesh.ring(r * 1.9, r * 1.9, 0.0, 12, 0, ring), mesh.ring(r * 1.3, r * 1.3, 0.014, 12, 0, ring), mesh.ring(r, r, 0.03, 12), mesh.ring(r, r, h, 12), mesh.ring(r * 0.6, r * 0.6, h - 0.012, 12)])
        parts.append(_at(foot, x, 0, z))
    wicks = [_at(mesh.tube([(0, 0.003, 0.003), (0.02, 0.002, 0.002)], 5), x, h - 0.012, z, lean=0.4) for x, z, h in ((-0.09, 0, 0.17), (0.0, 0.03, 0.08), (0.085, -0.02, 0.12))]
    return [("wax", mesh.merge(parts)), ("iron", mesh.merge(wicks))]


def rubble(seed: int = 0, count: int = 9, wide: float = 0.8):
    """Stones that have come down, heaped against the wall."""
    rng = np.random.default_rng(seed)
    blocks = []
    for i in range(count):
        k = i / max(count - 1, 1)
        s = 0.3 * (1 - 0.62 * k) * rng.uniform(0.8, 1.2)
        size = np.array([s * rng.uniform(0.9, 1.5), s * rng.uniform(0.6, 0.9), s * rng.uniform(0.8, 1.1)])
        z = min(rng.uniform(0.1, 0.4) + 0.1 * k, REACH - size.max() * 0.62)
        c = st.box_corners((0, 0, 0), size, 0)
        turn = (m3.rotate_y(rng.uniform(0, 6)) @ m3.rotate_z(rng.uniform(-0.3, 0.3)) @ m3.rotate_x(rng.uniform(-0.3, 0.3)))[:3, :3]
        c = c @ turn.T + rng.uniform(-0.025, 0.025, (8, 3))
        c += (rng.uniform(-1, 1) * wide * (0.4 + 0.6 * k), size[1] * 0.42 + (0.16 if 1 < i < 4 else 0.0), z)
        blocks.append(c)
    blocks = np.array(blocks)
    blocks[..., 2] = blocks[..., 2].clip(-0.2, REACH - 0.01)
    return [("stone", st.hewn(blocks, rng, 0.02, rng.uniform(0.7, 1.0, count)))]


def cobweb(seed: int = 0):
    """An old web across the top corner of a bay (its picture is ``web_picture``)."""
    pos = np.array([(-0.66, 0.0, 0.62), (0, 0, 0), (0, -0.7, 0.03), (-0.36, -0.16, 0.36)], F32)
    uv = np.array([(0, 0), (1, 0), (1, 1), (0.42, 0.3)], F32)
    return [("web", mesh.MeshData(pos + np.float32((1.3, 3.0, 0.02)) * (1, 0.72, 1), None, uv, [0, 3, 1, 1, 3, 2]))]


def web_picture(size: int = 256) -> np.ndarray:
    y, x = np.mgrid[0:size, 0:size].astype(F32) / size
    x, y = 1 - x, y
    r, a = np.hypot(x, y), np.arctan2(y, x)
    spokes = np.abs(((a / (math.pi / 2)) * 6.0) % 1 - 0.5) * 2
    sag = r * (1 + 0.10 * np.cos(((a / (math.pi / 2)) * 6.0 % 1 - 0.5) * math.tau))
    rings = np.abs((sag * 11) % 1 - 0.5) * 2
    k = np.maximum(np.clip((spokes - 1 + 0.05 / np.maximum(r, 0.05)) * 12, 0, 1), np.clip((rings - 0.86) * 9, 0, 1))
    k *= np.clip((0.97 - r) * 9, 0, 1) * (0.55 + 0.45 * procedural.fbm(size, size, 6, 3, 0.5, 5))
    out = np.full((size, size, 4), 255, np.uint8)
    out[..., 3] = (np.clip(k, 0, 1) * 255).astype(np.uint8)
    return out


# ---------------------------------------------------------------------------- the cellars
def _staves(r: float, h: float, n: int = 14, bulge: float = 1.18):
    rows = [(0.0, 1.0), (0.12, 1.06), (0.32, bulge * 0.985), (0.5, bulge), (0.68, bulge * 0.985), (0.88, 1.06), (1.0, 1.0)]
    parts = []
    for i in range(n):
        a = np.linspace(i / n, (i + 1) / n, 3) * math.tau + np.array([0.012, 0, -0.012])
        deep = [0.96, 1.0, 0.96]
        pos = [(math.cos(t) * r * k * d, y * h, -math.sin(t) * r * k * d) for y, k in rows for t, d in zip(a, deep, strict=True)]
        uv = [((i * 0.37 + j * 0.06), -y * h / 1.1) for y, _k in rows for j in range(3)]
        idx = []
        for row in range(len(rows) - 1):
            for j in range(2):
                b = row * 3 + j
                idx += [b, b + 1, b + 4, b, b + 4, b + 3]
        parts.append(mesh.MeshData(np.array(pos, F32), None, np.array(uv, F32), idx).shaded(0.8 + 0.2 * ((i * 7) % 5) / 4))
    return mesh.merge(parts)


def barrel(seed: int = 0, r: float = 0.215, h: float = 0.66):
    """An oak barrel, hooped with iron."""
    rng = np.random.default_rng(seed)
    disc = mesh.cylinder(r * 0.95, 0.03, 18)
    heads = [_at(mesh.MeshData(disc.positions, disc.normals, disc.positions[:, [0, 2]] / 0.7, disc.indices), 0, y, 0) for y in (0.05, h - 0.05)]
    wood = mesh.merge([_staves(r, h), *heads])
    hoops = []
    for y, k in ((0.07, 1.055), (0.24, 1.15), (0.76, 1.15), (0.93, 1.055)):
        hoops.append(mesh.tube([(y * h - 0.021, r * k, r * k), (y * h - 0.02, r * k + 0.008, r * k + 0.008), (y * h + 0.02, r * k + 0.008, r * k + 0.008), (y * h + 0.021, r * k, r * k)], 24, caps=False))
    turn = rng.uniform(0, 6)
    return [("oak", _at(wood, turn=turn)), ("iron", mesh.merge(hoops))]


def _moved(piece, m):
    return [(name, data.transformed(m)) for name, data in piece]


def barrels(seed: int = 0):
    """Three barrels: two standing, one on its side."""
    a, b, c = barrel(seed), barrel(seed + 1), barrel(seed + 2, 0.2, 0.6)
    out = _moved(a, m3.translate(-0.62, 0, 0.31)) + _moved(b, m3.translate(-0.06, 0, 0.3))
    out += _moved(c, m3.translate(0.36, 0.24, 0.29) @ m3.rotate_z(-math.pi / 2))
    return join(out)


def crates(seed: int = 0):
    """Slatted boxes, stacked askew."""
    rng = np.random.default_rng(seed)
    slats = []

    def crate(cx, cy, cz, size, turn):
        w, t = size, 0.022
        local = []
        for s in (-1, 1):
            for i in range(4):
                y = (i + 0.5) / 4 * w - w / 2
                local.append(((0, y, s * (w / 2 - t / 2)), (w, w / 4 - 0.012, t)))
                local.append(((s * (w / 2 - t / 2), y, 0), (t, w / 4 - 0.012, w - 2 * t)))
            for x in (-1, 1):
                local.append(((x * (w / 2 - 0.03), 0, s * (w / 2 + t * 0.35)), (0.06, w, t)))
        for i in range(4):
            local.append((((i + 0.5) / 4 * w - w / 2, w / 2 - t / 2, 0), (w / 4 - 0.01, t, w - 0.03)))
        m = m3.rotate_y(turn)[:3, :3]
        for c, s in local:
            slats.append(st.box_corners((0, 0, 0), s) @ np.eye(3) + np.array(c))
            slats[-1] = slats[-1] @ m.T + np.array((cx, cy, cz))

    crate(-0.34, 0.24, 0.3, 0.46, 0.08)
    crate(0.26, 0.21, 0.29, 0.4, -0.13)
    crate(-0.2, 0.655, 0.29, 0.36, 0.3)
    n = len(slats)
    return [("oak", st.hewn(np.array(slats), rng, 0.005, rng.uniform(0.7, 1.05, n), tile=1.1))]


def sacks(seed: int = 0):
    """Three full sacks leaning on each other."""
    rng = np.random.default_rng(seed)
    parts, ties = [], []
    for x, z, lean, k in ((-0.42, 0.27, 0.1, 1.0), (0.12, 0.28, -0.08, 1.08), (-0.14, 0.34, 0.02, 0.8)):
        wob = [1 + rng.uniform(-0.07, 0.07, 14) for _ in range(9)]
        prof = [(0.0, 0.16), (0.03, 0.21), (0.14, 0.24), (0.3, 0.235), (0.42, 0.19), (0.5, 0.1), (0.53, 0.052), (0.56, 0.06), (0.62, 0.1)]
        s = mesh.loft([mesh.ring(r * k, r * k * 0.86, y * k, 14, 0, w) for (y, r), w in zip(prof, wob, strict=True)])
        turn = rng.uniform(0, 6)
        parts.append(_at(_fit(s, 0.7), x, 0, z, turn, lean))
        ties.append(_at(mesh.torus(0.056 * k, 0.008, 14, 6), x - lean * 0.53 * k, 0.53 * k, z))
    return [("sacking", mesh.merge(parts)), ("rope", mesh.merge(ties))]


def coil(seed: int = 0):
    """A coil of rope hung on a peg."""
    parts = []
    for i in range(6):
        a = np.linspace(0, math.tau, 26, endpoint=False)
        r = 0.17 + 0.012 * (i % 3)
        line = np.stack([np.sin(a) * r * 0.8, 1.42 - 0.22 + np.cos(a) * r * 1.3 - 0.01 * i, 0.075 + 0.02 * (i // 3) + 0.012 * np.sin(a * 2 + i)], axis=1)
        parts.append(mesh.sweep(line, 0.013, 6, closed=True))
    peg = mesh.cylinder(0.02, 0.2, 10).transformed(m3.translate(0, 1.415, 0.06) @ m3.rotate_x(math.pi / 2 - 0.2))
    return [("rope", mesh.merge(parts)), ("iron", peg)]


# ---------------------------------------------------------------------------- the rootways
def roots(seed: int = 0, height: float = 2.75, count: int = 9):
    """Roots that have come through the vault and crept down the wall, winding over each other."""
    rng = np.random.default_rng(seed)
    parts = []
    trunk = rng.uniform(-0.6, 0.6)
    for i in range(count):
        n = 26
        t = np.linspace(0, 1, n)
        x0, x1 = trunk + rng.normal(0, 0.22), trunk + rng.uniform(-1.05, 1.05)
        low = -0.06 if i < 4 else rng.uniform(0.1, 1.7)
        thick = 0.062 if i == 0 else rng.uniform(0.016, 0.042)
        w = _wiggle(rng, n, 0.17)
        snake = 0.05 * np.sin(t * rng.uniform(9, 17) + rng.uniform(0, 6)) * np.clip(t * 3, 0, 1)
        line = np.stack([x0 + (x1 - x0) * t ** 1.7 + w[:, 0] + snake, height + 0.2 + (low - height - 0.2) * t, thick * 0.7 + 0.03 + 0.035 * np.abs(np.sin(t * 8 + i * 1.7)) + 0.007 * i], axis=1)
        line[:, 0] = line[:, 0].clip(-1.4, 1.4)
        knots = 1 + 0.16 * np.sin(t * 23 + i) + 0.1 * np.sin(t * 41 + 2 * i)
        parts.append(mesh.sweep(line, thick * (1.0 - 0.72 * t) * knots + 0.003, 8))
        for _ in range(3):                                            # finer ones branch off
            k = rng.integers(6, 21)
            m = 9
            u = np.linspace(0, 1, m)
            tip = line[k] + np.array([rng.uniform(-0.45, 0.45), -rng.uniform(0.2, 0.7), 0.0])
            tip[1], tip[2] = max(tip[1], -0.04), 0.035
            side = line[k][None] * (1 - u[:, None]) + tip[None] * u[:, None] + _wiggle(rng, m, 0.09) * (1, 0.6, 0.2)
            side[:, 2] = side[:, 2].clip(0.02, 0.2)
            parts.append(mesh.sweep(side, 0.013 * (1 - 0.85 * u) + 0.0015, 5))
    data = mesh.merge(parts)
    return [("bark", mesh.MeshData(data.positions, data.normals, data.uvs * (0.25, 1.4), data.indices))]


def danglers(seed: int = 0, height: float = 3.2):
    """Fine roots hanging out of the vault, well above anyone's head."""
    rng = np.random.default_rng(seed)
    parts = []
    for _ in range(16):
        x, z = rng.uniform(-1.1, 1.1), rng.uniform(-1.1, 1.1)
        top = st.SPRING + math.sqrt(max(0.0, st.HALF ** 2 - min(abs(x), abs(z)) ** 2)) + 0.05
        long = min(rng.gamma(2.0, 0.22), top - 2.05)
        n = 7
        t = np.linspace(0, 1, n)
        line = np.stack([np.full(n, x), top - long * t, np.full(n, z)], axis=1) + _wiggle(rng, n, 0.05) * (1, 0.2, 1)
        parts.append(mesh.sweep(line, 0.013 * (1 - 0.85 * t) + 0.001, 5))
    data = mesh.merge(parts)
    return [("bark", mesh.MeshData(data.positions, data.normals, data.uvs * (0.2, 1.5), data.indices))]


def fern(seed: int = 0):
    """A fern: a fountain of fronds, each a stem with pairs of leaflets."""
    rng = np.random.default_rng(seed)
    pos, uv, idx = [], [], []
    count = 13
    for i in range(count):
        a = math.pi * (0.04 + 0.92 * i / (count - 1)) + rng.normal(0, 0.08)
        long = rng.uniform(0.5, 0.74) * (0.72 + 0.28 * abs(math.cos(a)))
        up = rng.uniform(0.9, 1.35)
        flat = np.array([math.cos(a), 0.0, math.sin(a)])
        side = np.array([-math.sin(a), 0.0, math.cos(a)])
        steps = 15
        for s in range(steps):
            t = s / (steps - 1)
            bend = up * (1 - 1.9 * t * 0.75)
            at = flat * long * t * (0.92 if t < 1 else 1) + np.array([0, long * (up * t - 0.85 * t * t), 0])
            d = np.array([*(flat * 1.0)]) + np.array([0, bend, 0])
            d /= np.linalg.norm(d)
            wide = 0.115 * long / 0.5 * math.sin(math.pi * min(1.0, 0.12 + t * 0.9)) ** 0.8
            for k in (-1, 1):
                tip = at + side * k * wide + d * wide * 0.5 - np.array([0, wide * 0.28, 0])
                b = len(pos)
                e = d * 0.016 * (1 - 0.5 * t)
                pos += [at - e, tip, at + e]
                uv += [(0.0, t), (1.0, t), (0.0, t)]
                idx += [b, b + 1, b + 2] if k > 0 else [b, b + 2, b + 1]
    p = np.array(pos, F32)
    p[:, 2] = (p[:, 2] + 0.06).clip(0.02, REACH - 0.01)
    n = np.tile(np.float32((0, 0.86, 0.5)), (len(p), 1))
    shade = 0.45 + 0.55 * np.array(uv, F32)[:, 1]
    return [("leaf", mesh.MeshData(p, n, np.array(uv, F32), idx).shaded(shade))]


def toadstools(seed: int = 0):
    """A family of toadstools at the foot of the wall: pale stalks, ochre caps."""
    rng = np.random.default_rng(seed)
    caps, stalks = [], []
    for i in range(6):
        x, z = rng.uniform(-0.34, 0.34), rng.uniform(0.08, 0.42)
        h, r = (0.2, 0.1) if i == 0 else (rng.uniform(0.06, 0.15), rng.uniform(0.03, 0.065))
        lean = rng.uniform(-0.25, 0.25)
        stalk = mesh.tube([(-0.02, r * 0.34, r * 0.34), (h * 0.5, r * 0.22, r * 0.22), (h, r * 0.2, r * 0.2)], 9, caps=False)
        cap = mesh.tube([(h - r * 0.1, r * 0.2, r * 0.2), (h - r * 0.16, r * 0.95, r * 0.95), (h - r * 0.08, r, r), (h + r * 0.2, r * 0.86, r * 0.86), (h + r * 0.42, r * 0.5, r * 0.5), (h + r * 0.5, r * 0.12, r * 0.12)], 14)
        stalks.append(_at(stalk, x, 0, z, 0, lean))
        caps.append(_at(cap, x, 0, z, 0, lean))
    return [("wax", mesh.merge(stalks)), ("cap", mesh.merge(caps))]


# ---------------------------------------------------------------------------- the cisterns
def chain(seed: int = 0, links: int = 17):
    """A chain on a ring high in the wall."""
    rng = np.random.default_rng(seed)
    parts = []
    link = mesh.torus(0.034, 0.0085, 14, 6)
    link = mesh.MeshData(link.positions * (1.0, 1.0, 1.55), None, link.uvs, link.indices)
    y = 2.36
    for i in range(links):
        parts.append(link.transformed(m3.translate(0.006 * math.sin(i * 0.8), y - 0.02 - i * 0.078, 0.1) @ m3.rotate_y(math.pi / 2 * (i % 2) + rng.uniform(-0.2, 0.2)) @ m3.rotate_x(math.pi / 2)))
    parts.append(mesh.torus(0.07, 0.014, 18, 8).transformed(m3.translate(0, y + 0.06, 0.09) @ m3.rotate_z(math.pi / 2)))
    parts.append(mesh.box(0.16, 0.16, 0.03).transformed(m3.translate(0, y + 0.1, 0.01)))
    return [("iron", mesh.merge(parts))]


def spout(seed: int = 0):
    """The mouth of a drain: a clay pipe out of a ring of stones."""
    rng = np.random.default_rng(seed)
    y = 1.3
    blocks = []
    for i in range(9):
        wedge = np.array(st.box_corners((math.tau * i / 9, 0.215, 0.05), (math.tau / 9 * 0.95, 0.13, rng.uniform(0.15, 0.2))), F32)
        turn, far = wedge[:, 0].copy(), wedge[:, 1].copy()
        wedge[:, 0], wedge[:, 1] = np.sin(turn) * far, y + np.cos(turn) * far
        blocks.append(wedge)
    pipe = _fit(mesh.tube([(0.0, 0.138, 0.138), (0.25, 0.132, 0.132), (0.26, 0.15, 0.15), (0.33, 0.15, 0.15), (0.332, 0.112, 0.112), (0.02, 0.108, 0.108), (0.018, 0.001, 0.001)], 24))
    return [("stone", st.hewn(np.array(blocks), rng, 0.014, 0.9)),
            ("pot", pipe.transformed(m3.translate(0, y, 0) @ m3.rotate_x(math.pi / 2 + 0.06)))]


# ---------------------------------------------------------------------------- the Deep
def stumps(seed: int = 0):
    """Broken basalt columns standing out of the floor by the wall."""
    rng = np.random.default_rng(seed)
    r = 0.12
    d = r * math.sqrt(3)
    c, tops = [], []
    for row in range(3):
        for i in range(-3, 4):
            x, z = (i + 0.5 * (row % 2)) * d, 0.02 + row * r * 1.5
            keep = 1.0 - 0.22 * abs(i) - 0.24 * row
            if rng.random() < keep + 0.1 and z + r < REACH:
                c.append((x, -z))
                tops.append(0.12 + max(0.0, keep) * rng.uniform(0.3, 1.1))
    return [("slate", st.prisms(np.array(c), r, tops, rng, base=-0.1, bevel=0.012).transformed(m3.rotate_x(-math.pi / 2)))]


def spires(seed: int = 0):
    """Pale stone that has dripped from the roof for ages, and grown up to meet itself."""
    rng = np.random.default_rng(seed)
    parts = []
    for i in range(6):
        x, z = rng.uniform(-0.6, 0.6), rng.uniform(0.12, 0.38)
        h = (0.85 if i == 0 else rng.uniform(0.16, 0.5))
        r = min(0.05 + 0.1 * h, REACH - 0.02 - z)
        n = 9
        rows = []
        for k in range(n):
            t = k / (n - 1)
            rows.append(mesh.ring(r * (1 - t) ** 0.8 * (1 + 0.1 * math.sin(k * 2.3 + i)) + 0.004, r * (1 - t) ** 0.8 * (1 + 0.1 * math.sin(k * 2.3 + i)) + 0.004, h * t, 12, 0, 1 + rng.uniform(-0.05, 0.05, 12)))
        parts.append(_at(_fit(mesh.loft(rows)), x, -0.02, z))
    return [("calcite", mesh.merge(parts))]


def join(pieces) -> list:
    """Parts of the same surface as one mesh each."""
    by: dict = {}
    for name, data in pieces:
        by.setdefault(name, []).append(data)
    return [(name, mesh.merge(parts)) for name, parts in by.items()]


def niche_urn(seed: int = 0):
    """An urn on the sill of a niche, with a candle or two beside it."""
    y, z = 0.935, -0.17
    out = _moved(urn(seed, 0.5), m3.translate(0, y, z))
    return out


def niche_candles(seed: int = 0):
    return _moved(candles(seed), m3.translate(0, 0.935, -0.1))
