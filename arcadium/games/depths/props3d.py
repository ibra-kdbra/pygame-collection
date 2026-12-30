"""What stands and hangs about in the Depths, and what can be picked up there.

Each maker returns (surface, mesh) pairs. Things that lie on a tile stand on y = 0 round its middle; things that belong to a wall
hang on z = 0 and stick out towards +z, as in ``stone3d``. What can be taken is always drawn larger than life, bright and in the
middle of its tile; what is only there for the look of it is small, dull and pushed against a wall. A weapon is built along +y
from the grip, so the same one lies on the floor and is carried in the hand.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.figure import between
from ...engine.masonry import box_corners, hewn
from .art3d import lin
from .stone3d import HALF, SPAN

F32 = np.float32


def _at(data, x=0.0, y=0.0, z=0.0, turn=0.0, lean=0.0, tip=0.0) -> mesh.MeshData:
    return data.transformed(m3.translate(x, y, z) @ m3.rotate_y(turn) @ m3.rotate_x(lean) @ m3.rotate_z(tip))


def moved(parts, m) -> list:
    return [(s, d.transformed(m)) for s, d in parts]


def join(parts) -> list:
    """One mesh for each surface."""
    by: dict = {}
    for s, d in parts:
        by.setdefault(s, []).append(d)
    return [(s, mesh.merge(ds) if len(ds) > 1 else ds[0]) for s, ds in by.items()]


def facets(data) -> mesh.MeshData:
    """The same with every facet flat: cut, not turned."""
    p = data.positions[data.indices]
    return mesh.MeshData(p, None, data.uvs[data.indices], np.arange(len(p)))


def _bar(a, b, r: float, sides: int = 7) -> mesh.MeshData:
    n = math.dist(a, b)
    return mesh.tube([(0, r, r), (n, r, r)], sides).transformed(between(a, b))


def _block(c, size, rng, bevel=0.012, turn=0.0, shade=1.0, tile=1.1) -> mesh.MeshData:
    return hewn([box_corners(c, size, turn)], rng, bevel, shade, tile=tile)


# ---------------------------------------------------------------------------- on the walls
def dead_lamp(seed: int = 0) -> list:
    """An iron lantern on a bracket, its glass broken and its flame long gone. Somebody ate it."""
    rng = np.random.default_rng(seed)
    y, z = 1.16, 0.26
    lean = rng.uniform(-0.12, 0.12)
    iron = [_bar((0, y + 0.12, -0.02), (0, y + 0.12, z + 0.03), 0.014), _bar((0, y - 0.08, 0.0), (0, y + 0.11, z - 0.06), 0.010),
            mesh.box(0.07, 0.24, 0.02).transformed(m3.translate(0, y + 0.03, 0.005))]
    cage = [mesh.tube([(0.0, 0.075, 0.075), (0.02, 0.082, 0.082), (0.03, 0.06, 0.06)], 10), mesh.tube([(0.20, 0.07, 0.07), (0.215, 0.088, 0.088), (0.27, 0.03, 0.03), (0.30, 0.02, 0.02)], 10)]
    cage += [_bar((math.cos(a) * 0.066, 0.02, math.sin(a) * 0.066), (math.cos(a) * 0.066, 0.21, math.sin(a) * 0.066), 0.007, 5) for a in np.arange(5) / 5 * math.tau]
    m = m3.translate(0, y - 0.19, z) @ m3.rotate_z(lean)
    return [("iron", mesh.merge(iron + [c.transformed(m) for c in cage]))]


def shelf(seed: int = 0) -> list:
    """A stone bracket with an urn on it."""
    rng = np.random.default_rng(seed)
    slab = hewn([box_corners((0, 0.80, 0.13), (0.52, 0.07, 0.28)), box_corners((-0.16, 0.71, 0.07), (0.09, 0.13, 0.14)), box_corners((0.16, 0.71, 0.07), (0.09, 0.13, 0.14))], rng, 0.014, 1.0, tile=SPAN)
    return [("trim", slab), *moved(urn(seed, 0.40), m3.translate(0, 0.835, 0.14))]


def banner(seed: int = 0) -> list:
    """The Warden's red: a cloth on a rod, its foot in rags."""
    rng = np.random.default_rng(seed)
    w, top, tall = 0.66, 1.30, rng.uniform(0.82, 0.98)
    nx, ny = 12, 10
    x, v = np.meshgrid(np.linspace(-w / 2, w / 2, nx + 1), np.linspace(0, 1, ny + 1))
    rag = np.interp(np.linspace(0, 1, nx + 1), np.linspace(0, 1, 6), rng.uniform(0.0, 0.16, 6)) + 0.10 * (1 - np.abs(np.linspace(-1, 1, nx + 1)))
    y = top - v * (tall - 0.12 + rag[None] * 1.0)
    z = 0.075 + 0.018 * np.sin(x * 17 + rng.uniform(0, 6)) * (0.3 + v) + 0.02 * v
    pos = np.stack([x, y, z], axis=2).reshape(-1, 3).astype(F32)
    a = (np.arange(ny)[:, None] * (nx + 1) + np.arange(nx)[None, :]).reshape(-1)
    idx = np.stack([a, a + nx + 1, a + nx + 2, a, a + nx + 2, a + 1], axis=1).reshape(-1)
    cloth = mesh.MeshData(pos, None, np.stack([x / w + 0.5, v], axis=2).reshape(-1, 2), idx)
    sign = mesh.merge([facets(mesh.extrude([(math.cos(t) * r, math.sin(t) * r) for t, r in zip(np.arange(16) / 16 * math.tau, [0.135, 0.075] * 8, strict=True)], 0.006)[0])])
    rod = mesh.merge([_bar((-w / 2 - 0.05, top + 0.005, 0.07), (w / 2 + 0.05, top + 0.005, 0.07), 0.016), _bar((-w / 2, top, 0.0), (-w / 2, top, 0.07), 0.012), _bar((w / 2, top, 0.0), (w / 2, top, 0.07), 0.012)])
    return [("cloth", cloth), ("brass", sign.transformed(m3.translate(0, top - 0.36, 0.105))), ("iron", rod)]


def chains(seed: int = 0) -> list:
    """Two chains from a ring, and what they held."""
    rng = np.random.default_rng(seed)
    link = mesh.torus(0.030, 0.0085, 12, 5)
    out = [mesh.torus(0.05, 0.012, 14, 6).transformed(m3.translate(0, 1.18, 0.04))]
    for s in (-1, 1):
        n = int(rng.integers(8, 13))
        for i in range(n):
            y = 1.14 - i * 0.050
            out.append(link.transformed(m3.translate(s * (0.03 + 0.17 * (1 - math.exp(-i * 0.35))), y, 0.045) @ m3.rotate_y(math.pi / 2 * (i % 2)) @ m3.rotate_x(math.pi / 2) @ m3.scale(1.0, 1.0, 1.25)))
        out.append(mesh.torus(0.055, 0.014, 14, 6).transformed(m3.translate(s * 0.2, 1.14 - n * 0.05 - 0.03, 0.06) @ m3.rotate_x(0.5)))
    return [("iron", mesh.merge(out))]


def spout(seed: int = 0) -> list:
    """A carved mouth in the wall with water still running out of it."""
    rng = np.random.default_rng(seed)
    face = [_at(mesh.sphere(1.0, 16, 10).transformed(m3.scale(0.17, 0.2, 0.09)), 0, 0.98, 0.01)]
    face += [_at(mesh.sphere(1.0, 10, 8).transformed(m3.scale(0.032, 0.026, 0.03)), s * 0.066, 1.04, 0.085) for s in (-1, 1)]
    face.append(_at(mesh.torus(0.05, 0.02, 14, 7), 0, 0.92, 0.09, 0, math.pi / 2))
    slab = hewn([box_corners((0, 0.98, -0.005), (0.50, 0.56, 0.06))], rng, 0.02, 0.9, tile=SPAN)
    stream = mesh.sweep([(0, 0.92, 0.09), (0, 0.915, 0.15), (0, 0.84, 0.20), (0, 0.5, 0.245), (0, 0.0, 0.27)], [0.022, 0.024, 0.022, 0.018, 0.026], 7)
    return [("stone", mesh.merge([slab, *face])), ("stream", stream)]


# ---------------------------------------------------------------------------- at the foot of the walls (the wall is on z = 0, the floor runs to +z)
def urn(seed: int = 0, tall: float = 0.46) -> list:
    rng = np.random.default_rng(seed)
    k = rng.uniform(0.9, 1.12)
    p = [(0.0, 0.10), (0.02, 0.115), (0.10, 0.15 * k), (0.30, 0.215 * k), (0.46, 0.20 * k), (0.62, 0.11), (0.70, 0.085), (0.78, 0.095), (0.82, 0.125), (0.85, 0.12), (0.83, 0.075), (0.72, 0.05)]
    body = mesh.tube([(y * tall / 0.85, r * tall / 0.60, r * tall / 0.60) for y, r in p], 18)
    return [("pot", mesh.MeshData(body.positions, body.normals, body.uvs * (2, 1), body.indices).shaded(rng.uniform(0.8, 1.05)))]


def urns(seed: int = 0) -> list:
    rng = np.random.default_rng(seed)
    out = moved(urn(seed, 0.50), m3.translate(-0.30, 0, 0.22)) + moved(urn(seed + 1, 0.36), m3.translate(0.02, 0, 0.19))
    if rng.random() < 0.6:
        out += moved(urn(seed + 2, 0.34), m3.translate(0.34, 0.10, 0.24) @ m3.rotate_y(rng.uniform(0, 3)) @ m3.rotate_x(1.45))
    return join(out)


def rubble(seed: int = 0, count: int = 9, surface: str = "stone") -> list:
    """What fell off the wall."""
    rng = np.random.default_rng(seed)
    blocks = []
    for i in range(count):
        s = rng.uniform(0.07, 0.24) * (1.0 - 0.45 * i / count)
        size = np.array([s, s * rng.uniform(0.5, 0.8), s * rng.uniform(0.7, 1.0)])
        c = box_corners((0, 0, 0), size) * rng.uniform(0.82, 1.12, (8, 3))
        turn = (m3.rotate_y(rng.uniform(0, 6)) @ m3.rotate_x(rng.normal(0, 0.25)))[:3, :3]
        z = abs(rng.normal(0.0, 0.15)) + 0.10
        blocks.append(c @ turn.T + np.array([rng.normal(0, 0.25), size[1] * 0.42, z]))
    return [(surface, hewn(np.array(blocks), rng, 0.018, rng.uniform(0.7, 1.05, count), tile=SPAN))]


def bottles(seed: int = 0) -> list:
    """Old bottles, no two of one size, and none with anything left in it."""
    rng = np.random.default_rng(seed)
    glass, cork = [], []
    for x, z in ((-0.12, 0.16), (0.02, 0.22), (0.13, 0.15), (0.05, 0.10)):
        r, h = rng.uniform(0.026, 0.036), rng.uniform(0.10, 0.17)
        body = [(0, r * 0.9, r * 0.9), (0.008, r, r), (h * 0.62, r, r), (h * 0.74, r * 0.62, r * 0.62), (h * 0.80, r * 0.36, r * 0.36), (h, r * 0.34, r * 0.34)]
        glass.append(_at(mesh.tube(body, 12), x, 0, z))
        if rng.random() < 0.6:
            cork.append(_at(mesh.tube([(h - 0.004, r * 0.30, r * 0.30), (h + 0.014, r * 0.34, r * 0.34)], 8), x, 0, z))
    return [("bottle", mesh.merge(glass))] + ([("cork", mesh.merge(cork))] if cork else [])


def web_picture(size: int = 256) -> np.ndarray:
    """A cobweb in a corner: threads from the top left, and the rungs between them."""
    y, x = np.mgrid[0:size, 0:size].astype(F32) / size
    r, a = np.hypot(x, y), np.arctan2(y, x) / (math.pi / 2)
    k = a * 7
    thread = np.clip(1 - np.abs(k - np.round(k)) * r * size / 7 / 1.4, 0, 1)
    sag = r * (1 + 0.10 * np.abs(np.sin(k * math.pi)))
    rung = np.clip(1 - np.abs(sag * 10 - np.round(sag * 10)) * size / 10 / 1.3, 0, 1) * (sag > 0.12)
    alpha = np.clip(np.maximum(thread, rung * 0.8), 0, 1) * np.clip((0.98 - r) * 9, 0, 1)
    out = np.full((size, size, 4), 255, np.uint8)
    out[..., 3] = (alpha * 255).astype(np.uint8)
    return out


def web(seed: int = 0) -> list:
    """Hung from the wall's top to the floor, a little proud of it."""
    s = 0.78
    p = np.array([(-HALF, 1.28, 0.05), (-HALF + s, 1.28, 0.03), (-HALF, 1.28 - s, 0.03), (-HALF + s, 1.28 - s, 0.10)], F32)
    return [("web", mesh.MeshData(p, None, [(0, 0), (1, 0), (0, 1), (1, 1)], [0, 2, 3, 0, 3, 1]))]


def _bone(a, b, r: float) -> mesh.MeshData:
    n = math.dist(a, b)
    return mesh.merge([mesh.tube([(0, r, r), (n * 0.5, r * 0.72, r * 0.72), (n, r, r)], 6).transformed(between(a, b)),
                       *[_at(mesh.sphere(r * 1.5, 7, 5), *p) for p in (a, b)]])


def skull(at=(0.0, 0.0, 0.0), turn: float = 0.0, size: float = 1.0) -> list:
    m = m3.translate(*at) @ m3.rotate_y(turn) @ m3.scale(size)
    head = mesh.merge([_at(mesh.sphere(1.0, 14, 10).transformed(m3.scale(0.085, 0.082, 0.10)), 0, 0.09, 0), mesh.box(0.085, 0.05, 0.05).transformed(m3.translate(0, 0.03, 0.065))])
    holes = mesh.merge([_at(mesh.sphere(0.021, 8, 6), s * 0.034, 0.088, 0.084) for s in (-1, 1)])
    return [("bone", head.transformed(m)), ("soot", holes.transformed(m))]


def bones(seed: int = 0) -> list:
    """Whoever came before: a skull, some ribs, and the rest anyhow."""
    rng = np.random.default_rng(seed)
    out = skull((rng.uniform(-0.3, -0.1), 0.0, 0.20), rng.uniform(-0.6, 0.6), 1.12)
    ribs = []
    for i in range(4):
        x = 0.06 + i * 0.075
        ribs.append(mesh.sweep([(x + 0.02 * math.sin(t * 2), 0.12 * math.sin(t) + 0.01, 0.20 + 0.11 * math.cos(t)) for t in np.linspace(0.1, 2.6, 7)], 0.011, 5))
    for _ in range(4):
        a, n = rng.uniform(0, math.pi), rng.uniform(0.16, 0.3)
        x, z = rng.uniform(-0.4, 0.3), rng.uniform(0.18, 0.40)
        ribs.append(_bone((x, 0.02, z), (x + math.cos(a) * n, 0.03, z + math.sin(a) * n * 0.6), 0.013))
    return join(out + [("bone", mesh.merge(ribs))])


def cage(seed: int = 0) -> list:
    """An iron cage, empty now."""
    r, h, z = 0.27, 0.92, 0.36
    bars = [_bar((math.cos(a) * r, 0.02, z + math.sin(a) * r), (math.cos(a) * r, h, z + math.sin(a) * r), 0.011, 6) for a in np.arange(9) / 9 * math.tau]
    bars += [_at(mesh.torus(r, 0.016, 24, 6), 0, y, z) for y in (0.03, 0.48, h)]
    bars += [mesh.sweep([(math.cos(a) * r * k, h + 0.17 * math.sin(math.acos(k)), z + math.sin(a) * r * k) for k in (1.0, 0.86, 0.5, 0.06)], 0.010, 5) for a in np.arange(5) / 5 * math.tau]
    return [("iron", mesh.merge(bars)), *skull((0.06, 0.02, z), 0.5, 1.0)]


def reeds(seed: int = 0) -> list:
    """Pale reeds standing in the water: nothing green grows without a sun."""
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(15):
        x, z = rng.normal(0, 0.24), abs(rng.normal(0.05, 0.12)) + 0.08
        h, lean = rng.uniform(0.3, 0.85), rng.normal(0, 0.15)
        p = [(x + lean * k * k, h * k, z + 0.10 * k * k) for k in np.linspace(0, 1, 5)]
        out.append(mesh.sweep(p, [0.014, 0.013, 0.011, 0.008, 0.002], 4))
    return [("reed", mesh.merge(out))]


def shells(seed: int = 0) -> list:
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(5):
        r = rng.uniform(0.04, 0.08)
        coil = [(math.cos(t) * r * (1 - t / 13), 0.03 + r * 0.14 * t, math.sin(t) * r * (1 - t / 13)) for t in np.linspace(0, 11, 22)]
        out.append(_at(mesh.sweep(coil, np.linspace(r * 0.75, 0.004, 22), 6), rng.normal(0, 0.2), 0, 0.18 + abs(rng.normal(0, 0.12)), rng.uniform(0, 6), rng.uniform(-0.6, 0.6)))
    return [("bone", mesh.merge(out))]


def cinders(seed: int = 0) -> list:
    """Clinker that has not gone out."""
    rng = np.random.default_rng(seed)
    hot = []
    for _ in range(7):
        s = rng.uniform(0.03, 0.07)
        c = box_corners((0, 0, 0), (s, s * 0.7, s)) * rng.uniform(0.7, 1.2, (8, 3))
        hot.append(c + np.array([rng.normal(0, 0.24), s * 0.3, abs(rng.normal(0, 0.13)) + 0.12]))
    return [*rubble(seed + 1, 7, "basalt"), ("hot", hewn(np.array(hot), rng, 0.008, rng.uniform(0.4, 1.0, 7)))]


def needles(seed: int = 0) -> list:
    """Glass-black spikes growing out of the foot of the wall."""
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(6):
        h, r = rng.uniform(0.2, 0.7), rng.uniform(0.05, 0.10)
        spike = facets(mesh.tube([(-0.05, r, r), (h * 0.6, r * 0.62, r * 0.62), (h, 0.004, 0.004)], 5, turn=rng.uniform(0, 1)))
        out.append(spike.shaded(rng.uniform(0.7, 1.05)).transformed(m3.translate(rng.normal(0, 0.25), 0, abs(rng.normal(0, 0.10)) + 0.07) @ m3.rotate_z(rng.normal(0, 0.22)) @ m3.rotate_x(rng.uniform(0.05, 0.4))))
    return [("obsidian", mesh.merge(out))]


# ---------------------------------------------------------------------------- what can be taken
def coins(seed: int = 0) -> list:
    """A heap of gold."""
    rng = np.random.default_rng(seed)
    coin = mesh.tube([(-0.011, 0.070, 0.070), (0.007, 0.072, 0.072), (0.011, 0.062, 0.062)], 12)
    out = []
    for i in range(30):
        far = rng.uniform(0, 1) ** 0.6 * 0.34
        a = i * 2.4 + rng.uniform(0, 0.5)
        y = 0.016 + 0.155 * max(0.0, 1 - far / 0.30) ** 0.8
        out.append(coin.transformed(m3.translate(math.cos(a) * far, y, math.sin(a) * far) @ m3.rotate_y(rng.uniform(0, 6)) @ m3.rotate_x(rng.normal(0, 0.16) + far * 0.5)))
    heap = mesh.tube([(0.0, 0.24, 0.24), (0.06, 0.19, 0.19), (0.13, 0.06, 0.06)], 14)
    return [("gold", mesh.merge([heap, *out]))]


def flask() -> list:
    """Lamp oil: a round amber bottle in a wicker foot, with a loop to carry it by."""
    glass = mesh.tube([(0.10, 0.13, 0.13), (0.15, 0.185, 0.185), (0.25, 0.205, 0.205), (0.34, 0.175, 0.175), (0.40, 0.09, 0.09), (0.43, 0.062, 0.062)], 20)
    foot = mesh.tube([(0.0, 0.15, 0.15), (0.03, 0.17, 0.17), (0.12, 0.185, 0.185), (0.16, 0.18, 0.18)], 16)
    neck = mesh.merge([mesh.tube([(0.42, 0.066, 0.066), (0.43, 0.078, 0.078), (0.475, 0.078, 0.078), (0.485, 0.066, 0.066), (0.52, 0.045, 0.045), (0.535, 0.03, 0.03)], 14),
                       mesh.sweep([(math.cos(t) * 0.155, 0.40 + math.sin(t) * 0.22, 0) for t in np.linspace(0.0, math.pi, 13)], 0.012, 6)])
    return [("oil", glass), ("leather", foot), ("brass", neck)]


SHAPES = ("round", "tall", "square", "triangle", "gem", "drop")


def bottle(shape: str) -> list:
    """A potion in one of the six shapes. The colour is a tint: ``potion`` is a white that glows."""
    if shape == "round":
        body, top = mesh.tube([(0.0, 0.10, 0.10), (0.05, 0.18, 0.18), (0.16, 0.235, 0.235), (0.26, 0.22, 0.22), (0.35, 0.14, 0.14), (0.385, 0.06, 0.06)], 22), 0.38
    elif shape == "tall":
        body, top = mesh.tube([(0.0, 0.115, 0.115), (0.02, 0.13, 0.13), (0.46, 0.13, 0.13), (0.52, 0.10, 0.10), (0.54, 0.055, 0.055)], 20), 0.535
    elif shape == "square":
        body, top = facets(mesh.tube([(0.0, 0.27, 0.27), (0.02, 0.285, 0.285), (0.31, 0.285, 0.285), (0.34, 0.26, 0.26), (0.36, 0.08, 0.08)], 4, turn=math.pi / 4)), 0.355
    elif shape == "triangle":
        body, top = mesh.tube([(0.0, 0.24, 0.24), (0.025, 0.26, 0.26), (0.06, 0.25, 0.25), (0.40, 0.065, 0.065), (0.42, 0.05, 0.05)], 22), 0.415
    elif shape == "gem":
        body, top = facets(mesh.tube([(0.0, 0.03, 0.03), (0.24, 0.235, 0.235), (0.30, 0.235, 0.235), (0.44, 0.05, 0.05)], 6)), 0.435
    else:
        body, top = mesh.tube([(0.0, 0.12, 0.12), (0.04, 0.19, 0.19), (0.12, 0.215, 0.215), (0.21, 0.185, 0.185), (0.32, 0.105, 0.105), (0.43, 0.05, 0.05), (0.50, 0.042, 0.042)], 22), 0.495
    glass = mesh.tube([(top - 0.01, 0.052, 0.052), (top + 0.055, 0.047, 0.047), (top + 0.06, 0.068, 0.068), (top + 0.085, 0.068, 0.068), (top + 0.09, 0.045, 0.045)], 14)
    cork = mesh.tube([(top + 0.08, 0.036, 0.036), (top + 0.13, 0.044, 0.044), (top + 0.137, 0.036, 0.036)], 10)
    return [("potion", body), ("glass", glass), ("cork", cork)]


def scroll() -> list:
    """A roll of parchment, half open; its seal (a tint) says which one it is."""
    paper, w = [], 0.40
    for s in (-1, 1):
        spiral = [(0.058 - 0.0035 * t) for t in np.linspace(0, 9, 28)]
        pts = [(s * 0.17 + math.cos(t) * r * s, 0.06 + math.sin(t) * r) for t, r in zip(np.linspace(-math.pi / 2, 7.4, 28), spiral, strict=True)]
        paper.append(_ribbon(pts, w))
    flat = [(x, 0.006 + 0.012 * math.cos(x * 9)) for x in np.linspace(-0.17, 0.17, 9)]
    paper.append(_ribbon(flat, w))
    ink = [mesh.box(0.19 - 0.05 * (i % 2), 0.004, 0.012).transformed(m3.translate(-0.012 * (i % 2), 0.026, -0.11 + i * 0.042)) for i in range(5)]
    seal = _at(facets(mesh.tube([(0, 0.052, 0.052), (0.018, 0.058, 0.058), (0.024, 0.045, 0.045)], 11)), 0.05, 0.02, 0.12)
    return [("parchment", mesh.merge(paper)), ("soot", mesh.merge(ink)), ("seal", seal)]


def _ribbon(pts, wide: float) -> mesh.MeshData:
    """A strip of paper following (x, y) points, ``wide`` metres along z, with both its sides."""
    n = len(pts)
    p = np.array([(x, y, z) for x, y in pts for z in (-wide / 2, wide / 2)], F32)
    i = np.arange(n - 1) * 2
    idx = np.stack([i, i + 1, i + 3, i, i + 3, i + 2], axis=1).reshape(-1)
    d = np.gradient(np.array(pts, np.float64), axis=0)
    nor = np.stack([-d[:, 1], d[:, 0], np.zeros(n)], axis=1).repeat(2, 0)
    nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)
    uv = np.array([(k / n, z) for k in range(n) for z in (0.0, 1.0)], F32)
    return mesh.MeshData(p, nor, uv, idx)


def _blade(rows, thick: float) -> mesh.MeshData:
    """A blade with a ridge down each side: (height, half its width) from the hilt to the point, in the xy plane."""
    rings = [[(w, y, 0.0), (0.0, y, -thick * min(1.0, w / 0.03)), (-w, y, 0.0), (0.0, y, thick * min(1.0, w / 0.03))] for y, w in rows]
    return facets(mesh.loft(rings))


def _guard(wide: float, r: float = 0.016, sag: float = 0.0) -> mesh.MeshData:
    return mesh.sweep([(x * wide, sag * x * x, 0) for x in np.linspace(-1, 1, 7)], [r * 1.25, r, r, r * 1.2, r, r, r * 1.25], 7)


def weapon(tier: int) -> list:
    """One of the six, from its grip at the origin up along +y; the pommel hangs below."""
    grip = mesh.tube([(-0.10, 0.017, 0.017), (0.0, 0.021, 0.021), (0.07, 0.018, 0.018)], 8)
    if tier == 0:                                                     # a rusty dagger, its point gone
        return [("rust", mesh.merge([_blade([(0.09, 0.030), (0.30, 0.028), (0.38, 0.020), (0.41, 0.004)], 0.008), _guard(0.075)])), ("leather", grip)]
    if tier == 1:
        return [("steel", _blade([(0.09, 0.034), (0.52, 0.030), (0.62, 0.022), (0.69, 0.002)], 0.010)), ("brass", mesh.merge([_guard(0.12, 0.016, 0.05).transformed(m3.translate(0, 0.075, 0)), _at(mesh.sphere(0.03, 10, 8), 0, -0.12, 0)])), ("leather", grip)]
    if tier == 2:                                                     # a hand axe
        shape = [(0.0, 0.47), (0.02, 0.60), (0.10, 0.65), (0.22, 0.70), (0.255, 0.56), (0.22, 0.42), (0.10, 0.49)]
        head = mesh.merge(mesh.extrude(shape, 0.034, 0.012)).transformed(m3.translate(0, 0, -0.017))
        shaft_ = mesh.tube([(-0.14, 0.022, 0.018), (0.2, 0.017, 0.014), (0.68, 0.020, 0.017)], 8)
        return [("steel", mesh.merge([facets(head), mesh.box(0.06, 0.13, 0.05).transformed(m3.translate(0, 0.56, 0))])), ("oak", shaft_), ("leather", mesh.tube([(-0.09, 0.026, 0.022), (0.08, 0.023, 0.019)], 8))]
    if tier == 3:                                                     # a war mace: seven flanges
        flange = mesh.merge(mesh.extrude([(0.03, 0.46), (0.115, 0.55), (0.115, 0.61), (0.03, 0.70)], 0.018, 0.005)).transformed(m3.translate(0, 0, -0.009))
        head = [flange.transformed(m3.rotate_y(a)) for a in np.arange(7) / 7 * math.tau]
        head += [mesh.tube([(0.45, 0.026, 0.026), (0.47, 0.044, 0.044), (0.69, 0.044, 0.044), (0.72, 0.03, 0.03), (0.76, 0.006, 0.006)], 12)]
        rod = mesh.tube([(-0.12, 0.030, 0.030), (-0.10, 0.018, 0.018), (0.46, 0.019, 0.019)], 10)
        return [("iron", mesh.merge([facets(mesh.merge(head)), rod])), ("leather", mesh.tube([(-0.08, 0.025, 0.025), (0.08, 0.025, 0.025)], 8))]
    if tier == 4:                                                     # the glass blade: it holds some light of its own
        return [("icy", _blade([(0.09, 0.024), (0.16, 0.046), (0.58, 0.038), (0.70, 0.05), (0.88, 0.002)], 0.013)), ("silver", mesh.merge([_guard(0.12, 0.014, -0.06).transformed(m3.translate(0, 0.085, 0)), _at(mesh.sphere(0.026, 10, 8), 0, -0.12, 0)])), ("leather", grip)]
    fuller = _blade([(0.17, 0.018), (0.72, 0.012), (0.86, 0.002)], 0.020)      # the dread greatsword
    return [("black", mesh.merge([_blade([(0.10, 0.05), (0.18, 0.075), (0.22, 0.056), (0.92, 0.050), (1.02, 0.036), (1.14, 0.002)], 0.015), _guard(0.19, 0.022, 0.16).transformed(m3.translate(0, 0.09, 0))])),
            ("blood", mesh.merge([fuller, _at(mesh.sphere(0.036, 10, 8), 0, -0.2, 0)])), ("leather", mesh.tube([(-0.18, 0.019, 0.019), (0.0, 0.024, 0.024), (0.08, 0.02, 0.02)], 8))]


ARMOUR = (("rag",), ("quilt",), ("leather",), ("mail",), ("steel",), ("warden",))      # what each tier's body is made of


def armour(tier: int) -> list:
    """A breastplate (or what serves for one), leaning back so that it shows its front."""
    rows = [(0.0, 0.215, 0.135), (0.08, 0.20, 0.13), (0.22, 0.225, 0.15), (0.36, 0.25, 0.155), (0.44, 0.235, 0.13), (0.49, 0.15, 0.09)]
    body = mesh.tube(rows, 22, caps=False)
    body = mesh.MeshData(body.positions, body.normals, body.uvs * (3, 1.5), body.indices)
    lining = mesh.tube([(y, rx * 0.93, rz * 0.90) for y, rx, rz in rows][::-1], 18, caps=False)
    hole = mesh.merge([lining, mesh.tube([(0.02, 0.17, 0.11), (0.03, 0.17, 0.11)], 14)])
    out = [(ARMOUR[tier][0], body), ("soot", hole)]
    pad = lambda r, k=1.0: [_at(mesh.sphere(1.0, 14, 9).transformed(m3.scale(r, r * 0.72 * k, r * 0.95)), s * 0.255, 0.42, 0.0, 0, 0, -s * 0.35) for s in (-1, 1)]  # noqa: E731
    if tier == 1:
        out.append(("leather", mesh.merge([_at(mesh.torus(1.0, 0.055, 22, 6).transformed(m3.scale(rx * 1.0, 0.2, rz * 1.0)), 0, y, 0) for y, rx, rz in ((0.10, 0.205, 0.137), (0.20, 0.222, 0.15), (0.30, 0.243, 0.158))])))
    elif tier == 2:
        out += [("leather", mesh.merge(pad(0.105))), ("brass", mesh.merge([mesh.box(0.05, 0.05, 0.02).transformed(m3.translate(0, y, 0.152)) for y in (0.10, 0.22, 0.34)]))]
    elif tier == 3:
        out += [("mail", mesh.merge(pad(0.115))), ("leather", mesh.tube([(0.07, 0.212, 0.142), (0.115, 0.214, 0.144)], 20, caps=False))]
    elif tier == 4:
        ridge = _blade([(0.03, 0.02), (0.26, 0.05), (0.44, 0.012)], 0.03).transformed(m3.translate(0, 0, 0.145))
        out += [("steel", mesh.merge(pad(0.125) + [ridge])), ("leather", mesh.tube([(0.05, 0.212, 0.142), (0.095, 0.21, 0.141)], 20, caps=False))]
    elif tier == 5:
        spikes = [facets(mesh.tube([(0, 0.05, 0.05), (0.20, 0.004, 0.004)], 6)).transformed(m3.translate(s * 0.30, 0.46, 0) @ m3.rotate_z(-s * 0.7)) for s in (-1, 1)]
        sun = mesh.extrude([(math.cos(t) * r, math.sin(t) * r) for t, r in zip(np.arange(16) / 16 * math.tau, [0.10, 0.055] * 8, strict=True)], 0.012)[0]
        out += [("warden", mesh.merge(pad(0.14))), ("gold", mesh.merge([*spikes, sun.transformed(m3.translate(0, 0.27, 0.155)), _at(mesh.torus(1.0, 0.07, 22, 6).transformed(m3.scale(0.212, 0.2, 0.14)), 0, 0.03, 0)]))]
    elif tier == 0:
        out.append(("rag", mesh.merge([facets(mesh.tube([(0, 0.06, 0.02), (0.14, 0.05, 0.02), (0.2, 0.02, 0.01)], 5)).transformed(m3.translate(x, -0.02, 0.10) @ m3.rotate_x(2.6)) for x in (-0.12, 0.0, 0.13)])))
    lean = m3.translate(0, 0.045, 0.10) @ m3.rotate_x(-0.62) @ m3.scale(1.12)
    return join(moved(out, lean))


# the chest, and the thing that looks exactly like one
CHEST = (0.78, 0.30, 0.52)     # wide, high (to the lid), deep
HINGE = (0.0, CHEST[1], -CHEST[2] / 2)


def chest_box() -> list:
    """The lower half: boards, iron and a black inside."""
    w, h, d = CHEST
    rng = np.random.default_rng(4)
    boards = [box_corners((0, h * (k + 0.5) / 2 + 0.015, s * (d / 2 - 0.02)), (w, h / 2 - 0.006, 0.04)) for k in range(2) for s in (-1, 1)]
    boards += [box_corners((s * (w / 2 - 0.02), h * (k + 0.5) / 2 + 0.015, 0), (0.04, h / 2 - 0.006, d - 0.08)) for k in range(2) for s in (-1, 1)]
    boards += [box_corners((0, 0.03, 0), (w - 0.06, 0.04, d - 0.06))]
    iron = [box_corners((x, h / 2 + 0.012, 0), (0.06, h + 0.012, d + 0.022)) for x in (-w * 0.36, w * 0.36)]
    iron += [box_corners((0, h - 0.012, s * (d / 2 + 0.002)), (w + 0.014, 0.036, 0.02)) for s in (-1, 1)] + [box_corners((s * (w / 2 + 0.002), h - 0.012, 0), (0.02, 0.036, d)) for s in (-1, 1)]
    well_ = mesh.box(w - 0.10, 0.01, d - 0.10).transformed(m3.translate(0, h - 0.03, 0))
    return [("chestwood", hewn(np.array(boards), rng, 0.008, rng.uniform(0.75, 1.05, len(boards)), tile=1.1)), ("brass", hewn(np.array(iron), rng, 0.007, 1.0)), ("soot", well_)]


def chest_lid() -> list:
    """The upper half, from its hinge at the origin: it lies towards +z."""
    w, _h, d = CHEST
    rng = np.random.default_rng(5)
    r, n = d / 2, 7
    arc = lambda r_, t: (r + -math.cos(t) * r_, math.sin(t) * r_ * 0.78)  # noqa: E731
    planks, bands = [], []
    for i in range(n):
        t0, t1 = math.pi * i / n + 0.008, math.pi * (i + 1) / n - 0.008
        for x0, x1, ri, ro, into in ((-w / 2, w / 2, r - 0.045, r, planks), (-w * 0.36 - 0.03, -w * 0.36 + 0.03, r, r + 0.013, bands), (w * 0.36 - 0.03, w * 0.36 + 0.03, r, r + 0.013, bands)):
            (az, ay), (bz, by), (cz, cy), (ez, ey) = arc(ri, t0), arc(ri, t1), arc(ro, t1), arc(ro, t0)
            into.append(_outward([(x, y, z) for x in (x0, x1) for y, z in ((ay, az), (ey, ez), (cy, cz), (by, bz))]))
    ends = [mesh.extrude([arc(r - 0.02, t) for t in np.linspace(0, math.pi, 14)], 0.03)[0].transformed(m3.translate(s * (w / 2 - 0.02) - 0.015, 0, 0) @ m3.rotate_y(-math.pi / 2) @ m3.scale(1, 1, -1)) for s in (-1, 1)]
    ends = [_both(e) for e in ends]
    lock = hewn([box_corners((0, 0.02, d + 0.018), (0.12, 0.13, 0.03))], rng, 0.01, 1.0)
    return [("chestwood", mesh.merge([hewn(np.array(planks), rng, 0.007, rng.uniform(0.8, 1.05, n), tile=1.1), *ends])), ("brass", mesh.merge([hewn(np.array(bands), rng, 0.004, 1.0)])), ("gold", lock)]


def _outward(c) -> np.ndarray:
    """Eight corners put in the order ``hewn`` wants, whichever way round they came."""
    c = np.asarray(c, np.float64)
    vol = np.dot(np.cross(c[1] - c[0], c[3] - c[0]), c[4] - c[0])
    return c if vol > 0 else np.concatenate([c[4:], c[:4]])


def _both(data) -> mesh.MeshData:
    """A thin sheet seen from both its sides."""
    back = mesh.MeshData(data.positions, -data.normals, data.uvs, data.indices.reshape(-1, 3)[:, ::-1].reshape(-1), data.tangents)
    return mesh.merge([data, back])


def fangs() -> tuple:
    """What the thing has under its lid: the teeth of its lower jaw, those of the upper one (from the hinge), and a tongue."""
    w, h, d = CHEST
    rng = np.random.default_rng(6)

    def row(y, z0, up):
        out = []
        for i in range(8):
            x = -w / 2 + 0.07 + i * (w - 0.14) / 7
            t = rng.uniform(0.09, 0.145)
            out.append(facets(mesh.tube([(0, 0.036, 0.024), (t, 0.002, 0.002)], 5)).transformed(m3.translate(x, y, z0) @ m3.rotate_x(0.0 if up else math.pi)))
        for z in np.linspace(z0 - 0.09, z0 - d + 0.12, 4):
            for s in (-1, 1):
                out.append(facets(mesh.tube([(0, 0.022, 0.03), (rng.uniform(0.06, 0.1), 0.002, 0.002)], 5)).transformed(m3.translate(s * (w / 2 - 0.05), y, z) @ m3.rotate_x(0.0 if up else math.pi)))
        return mesh.merge(out)

    path = np.array([(0, h - 0.03, -0.08), (0, h + 0.03, 0.10), (0, h + 0.02, 0.28), (0, h - 0.10, 0.40), (0, h - 0.24, 0.44)])
    rings = []
    for k, (rx, rz) in enumerate(((0.10, 0.03), (0.125, 0.032), (0.12, 0.03), (0.09, 0.026), (0.04, 0.016))):
        d_ = np.gradient(path, axis=0)[k]
        a = math.atan2(d_[1], d_[2])
        rings.append([(path[k][0] + x, path[k][1] + z * math.cos(a), path[k][2] - z * math.sin(a)) for x, _y, z in mesh.ring(rx, rz, 0, 12)])
    return row(h - 0.01, d / 2 - 0.03, True), row(0.02, d - 0.03, False), mesh.loft(rings[::-1])


WALLS = {"lamp": (3, dead_lamp), "niche": (3, shelf), "banner": (4, banner), "chains": (3, chains), "spout": (2, spout)}
FEET = {"urns": (3, urns), "rubble": (4, rubble), "bottles": (3, bottles), "web": (1, web), "bones": (4, bones), "cage": (1, cage), "reeds": (4, reeds), "shells": (3, shells), "cinders": (4, cinders), "needles": (4, needles)}
ALL = {**WALLS, **FEET}


def loot(k: str, d: dict, look=None) -> tuple:
    """What lies on the floor for the game's item ``k`` with its details ``d`` (``look``: what this run's potion looks like).
    Returns a name to keep it under, its maker and the tint of each surface that has one."""
    from .data import COLOURS

    if k == "chest":
        return "chest", lambda: join(chest_box() + moved(chest_lid(), m3.translate(*HINGE))), {}
    if k == "potion":
        colour, shape = look
        c = tuple(float(v) for v in lin(COLOURS[colour][1])) + (1.0,)
        return f"potion {shape}", lambda: bottle(shape), {"potion": c}
    if k == "scroll":
        return "scroll", scroll, {"seal": tuple(float(v) for v in lin(SEALS[d["id"]])) + (1.0,)}
    if k == "weapon":
        return f"weapon {d['tier']}", lambda: _laid(d["tier"]), {}
    if k == "armour":
        return f"armour {d['tier']}", lambda: moved(armour(d["tier"]), m3.translate(0, 0.042, 0)), {}
    return ("coins", coins, {}) if k == "gold" else ("flask", flask, {})


def _laid(tier: int) -> list:
    """A weapon as it lies: across the tile, propped a little so that its flat side shows."""
    parts = weapon(tier)
    lo, hi = (f([d.positions[:, 1] for _s, d in parts]) for f in (lambda v: min(a.min() for a in v), lambda v: max(a.max() for a in v)))
    flat = moved(parts, m3.rotate_y(-0.9) @ m3.rotate_x(math.pi / 2 - 0.22) @ m3.scale(1.12) @ m3.translate(0, -(lo + hi) / 2, 0))
    return moved(flat, m3.translate(0, -min(float(d.positions[:, 1].min()) for _s, d in flat), 0))


SEALS = {"teleport": (150, 130, 255), "map": (90, 200, 160), "fire": (255, 120, 70)}
