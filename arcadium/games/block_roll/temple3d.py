"""The floors of Tumble Block: every one is the top of an old pillar that stands in the water.

A level's cell (x, z) is one metre square. The rules count z away from the player and the engine counts it towards them, so
``place`` is the only way from one to the other. The block walks on y = 0; the water lies at ``WATER``. Everything here is
built once, round the middle of its floor, and drawn wherever a level needs it. Nothing here uses OpenGL.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from .surfaces3d import FACES

F32 = np.float32
TH = 0.34                                            # how thick a floor is, as in the classic window
EDGE = 0.4825                                        # half the width of a floor: neighbours leave a seam of 3.5 cm
WATER = -4.6                                         # the lake
SUNK = 2.3                                           # how far a closed bridge has gone down
SHAFT = 0.476                                        # half the width of the goal: the block fits with a few millimetres to spare
TILE = 1.6                                           # metres one copy of the stone's picture covers
WIDE = 4                                             # different pillars


def place(level, cell, y: float = 0.0) -> tuple:
    """Where the middle of a cell is in the engine's world."""
    return cell[0] + 0.5 - level.width / 2, y, -(cell[1] + 0.5 - level.height / 2)


# ---------------------------------------------------------------------------- hewn blocks
_CORNERS = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]], np.float64)
_SIDES = {"+z": (4, 5, 6, 7), "-z": (1, 0, 3, 2), "+x": (5, 1, 2, 6), "-x": (0, 4, 7, 3), "+y": (7, 6, 2, 3), "-y": (0, 1, 5, 4)}


def _joints() -> dict:
    """How the 24 corners of a block's faces join: each face, and the strips and corners that round its edges."""
    names = list(_SIDES)
    at = {(f, c): i * 4 + k for i, f in enumerate(names) for k, c in enumerate(_SIDES[f])}
    out: dict = {f: [at[f, _SIDES[f][k]] for k in (0, 1, 2, 0, 2, 3)] for f in names}
    edges: dict = {}
    for f in names:
        for k in range(4):
            a, b = _SIDES[f][k], _SIDES[f][(k + 1) % 4]
            edges.setdefault(frozenset((a, b)), []).append((f, a, b))
    rest = []
    for (f, a, b), (g, _c, _d) in edges.values():
        rest += [at[f, b], at[f, a], at[g, a], at[f, b], at[g, a], at[g, b]]
    mid = {f: _CORNERS[list(_SIDES[f])].mean(axis=0) for f in names}
    for c in range(8):
        fs = [f for f in names if c in _SIDES[f]]
        a, b, d = (mid[f] for f in fs)
        rest += [at[f, c] for f in (fs if np.dot(np.cross(b - a, d - a), _CORNERS[c]) > 0 else fs[::-1])]
    return {**out, "rest": rest}


_JOINTS = _joints()


def hewn(w: float, h: float, d: float, bevel: float = 0.03, tile: float = TILE, shift=(0.0, 0.0), without=(), chips=None) -> mesh.MeshData:
    """A block with its edges taken off, round its middle. Its picture runs level and upright on every side. ``without``: sides
    to leave out ("+y" ...). ``chips``: how much more is broken off at each of the four corners of its top."""
    half = np.array((w, h, d)) / 2
    corner = _CORNERS * half
    cut = np.full(8, 1.0)
    if chips is not None:
        cut[[3, 2, 7, 6]] = chips
    pos, nor, uv, tan = [], [], [], []
    for face in _SIDES.values():
        p = corner[list(face)]
        u, v = p[1] - p[0], p[3] - p[0]
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        u, v = u / lu, v / lv
        inset = (np.array([(1, 1), (-1, 1), (-1, -1), (1, -1)]) * np.minimum(bevel * cut[list(face)], min(lu, lv) * 0.45)[:, None])
        q = p + inset[:, :1] * u + inset[:, 1:] * v
        pos.append(q)
        nor.append(np.tile(np.cross(u, v), (4, 1)))
        tan.append(np.tile((*u, 1.0), (4, 1)))
        uv.append(np.stack([(q - corner[0]) @ u, -((q - corner[0]) @ v)], axis=1) / tile + shift)
    idx = [i for k, tri in _JOINTS.items() if k not in without for i in tri]
    return mesh.MeshData(np.concatenate(pos), np.concatenate(nor), np.concatenate(uv), idx, np.concatenate(tan))


def flat(points, y: float = 0.0, box=None) -> mesh.MeshData:
    """A flat shape lying on y, seen from above: ``points`` are (x, z), anticlockwise from above or not. Its picture covers ``box``
    (x0, z0, x1, z1), the first row farthest away."""
    p = np.asarray(points, np.float64)
    x0, z0, x1, z1 = box or (*p.min(axis=0), *p.max(axis=0))
    tri = mesh.triangulate(p * (1, -1) if _area(p * (1, -1)) > 0 else (p * (1, -1))[::-1])
    p = p if _area(p * (1, -1)) > 0 else p[::-1]
    n = len(p)
    uv = (p - (x0, z0)) / (x1 - x0, z1 - z0)
    return mesh.MeshData(np.column_stack([p[:, 0], np.full(n, y), p[:, 1]]), np.tile((0.0, 1.0, 0.0), (n, 1)), uv, tri.reshape(-1), np.tile((1.0, 0.0, 0.0, 1.0), (n, 1)))


def _area(p) -> float:
    q = np.roll(p, -1, axis=0)
    return float((p[:, 0] * q[:, 1] - q[:, 0] * p[:, 1]).sum()) / 2


def raised(points, y: float, high: float, bevel: float = 0.0, tile: float = 1.0) -> mesh.MeshData:
    """A flat shape (x, z) standing ``high`` above y, with its top edge rounded: its picture is laid over it from above."""
    p = np.asarray(points, np.float64) * (1, -1)
    faces, edge = mesh.extrude(p, high, bevel)
    data = mesh.merge([faces, edge]).transformed(m3.translate(0, y, 0) @ m3.rotate_x(-math.pi / 2))
    uv = data.positions[:, [0, 2]] / tile
    return mesh.MeshData(data.positions, data.normals, uv, data.indices, np.tile((1.0, 0.0, 0.0, 1.0), (len(uv), 1)))


def _square(half: float):
    return [(-half, -half), (half, -half), (half, half), (-half, half)]


def _round(r: float, n: int = 40, a0: float = 0.0, a1: float = math.tau):
    full = a1 - a0 > math.tau - 1e-6
    return [(r * math.cos(a), r * math.sin(a)) for a in np.linspace(a0, a1, n, endpoint=not full)]


# ---------------------------------------------------------------------------- the pillars
def _wet(data: mesh.MeshData, shade: float = 1.0) -> mesh.MeshData:
    """Stone gets darker towards the water, and is black where it goes under."""
    y = data.positions[:, 1]
    deep = np.interp(y, (WATER - 0.4, WATER + 0.12, WATER + 0.6, -TH * 1.2, -TH * 0.8, 0.0), (0.4, 0.42, 0.82, 0.92, 1.0, 1.0))
    return data.shaded(F32(deep * shade))


def shaft(rng, top: float, bottom: float = WATER - 1.2, wide: float = 0.86, slim: float = 0.0) -> list:
    """The blocks a pillar is stacked from, no two set quite straight."""
    out, y = [], top
    while y > bottom:
        h = rng.uniform(0.55, 0.95)
        w = wide - slim * rng.random() + rng.uniform(-0.035, 0.03)
        turn = m3.rotate_y(rng.normal(0, 0.022))
        at = m3.translate(rng.uniform(-0.018, 0.018), y - h / 2, rng.uniform(-0.018, 0.018))
        out.append(hewn(w, h - 0.012, w * rng.uniform(0.97, 1.02), 0.035, shift=tuple(rng.random(2) * 4)).transformed(at @ turn).shaded(rng.uniform(0.84, 1.06)))
        y -= h
    return out


def pillar(kind: int) -> mesh.MeshData:
    """A floor's stone without its carved top: the slab, and the pillar that carries it down into the water."""
    rng = np.random.default_rng(700 + kind)
    chips = np.where(rng.random(4) < 0.3, rng.uniform(1.8, 3.2, 4), rng.uniform(0.8, 1.3, 4))
    slab = hewn(EDGE * 2, TH, EDGE * 2, 0.03, shift=tuple(rng.random(2) * 4), without=("+y",), chips=chips).transformed(m3.translate(0, -TH / 2, 0))
    neck = hewn(0.76, 0.12, 0.76, 0.03, shift=tuple(rng.random(2))).transformed(m3.translate(0, -TH - 0.05, 0)).shaded(0.75)
    return _wet(mesh.merge([slab, neck, *shaft(rng, -TH - 0.1)]))


def carved_top(kind: int) -> mesh.MeshData:
    """The walked-on face of a floor: one of the ``FACES`` x ``FACES`` in the carved picture."""
    rng = np.random.default_rng(700 + kind)
    chips = np.where(rng.random(4) < 0.3, rng.uniform(1.8, 3.2, 4), rng.uniform(0.8, 1.3, 4))
    e = EDGE - 0.03 * np.minimum(chips, 9)
    pts = np.array([(-e[0], -e[0]), (e[1], -e[1]), (e[3], e[3]), (-e[2], e[2])])             # the corners of ``pillar``'s slab
    data = flat(pts, 0.0, (-EDGE, -EDGE, EDGE, EDGE))
    i, j = kind % FACES, kind // FACES % FACES
    return mesh.MeshData(data.positions, data.normals, (data.uvs + (i, j)) / FACES, data.indices, data.tangents)


def stump(kind: int) -> mesh.MeshData:
    """What is left of a pillar nobody walks on any more: broken off, its top at y = 0."""
    rng = np.random.default_rng(800 + kind)
    parts = shaft(rng, -0.3, -4.0, 0.9)
    parts.append(broken(hewn(0.88, 0.5, 0.88, 0.05, chips=rng.uniform(1.0, 8.0, 4))).transformed(m3.translate(0, -0.3, 0) @ m3.rotate_x(rng.normal(0, 0.1)) @ m3.rotate_z(rng.normal(0, 0.1))))
    return mesh.merge(parts)


def fallen(kind: int) -> mesh.MeshData:
    """A block that fell off, lying about."""
    rng = np.random.default_rng(850 + kind)
    return broken(hewn(0.86, rng.uniform(0.5, 0.9), 0.84, 0.05, chips=rng.uniform(1.0, 5.0, 4)))


def broken(data: mesh.MeshData, tile: float = TILE) -> mesh.MeshData:
    """The same shape with every triangle a face of its own, its picture laid on from the side it looks to: broken stone."""
    q = data.positions[data.indices].reshape(-1, 3, 3).astype(np.float64)
    nor = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
    size = np.linalg.norm(nor, axis=1)
    q, nor = q[size > 1e-9], nor[size > 1e-9] / size[size > 1e-9][:, None]
    p, n = q.reshape(-1, 3), np.repeat(nor, 3, axis=0)
    uv, tan = laid_on(p, n, tile)
    return mesh.MeshData(p, n, uv, np.arange(len(p)), tan)


def laid_on(p, n, tile: float = TILE) -> tuple:
    """A picture laid on from whichever of the three sides a surface looks to most. (uv, tangents)"""
    axis = np.argmax(np.abs(n) * (1.0, 1.15, 1.0), axis=1)
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    u, v = np.choose(axis, [z, x, x]), np.choose(axis, [-y, z, -y])
    tan = np.zeros((len(p), 4))
    tan[:, 3] = 1.0
    tan[axis == 0, 2] = 1.0
    tan[axis != 0, 0] = 1.0
    return np.stack([u, v], axis=1) / tile + 0.37 * axis[:, None], tan


# ---------------------------------------------------------------------------- floors that do something
def shatter(rng, pieces: int = 7, gap: float = 0.013) -> list:
    """A square floor broken into pieces that still lie where they were: their outlines (x, z), each a little smaller."""
    parts = [np.array(_square(EDGE - 0.006))]
    while len(parts) < pieces:
        parts.sort(key=lambda p: -abs(_area(p)))
        big = parts.pop(0)
        mid = big.mean(axis=0) + rng.uniform(-0.05, 0.05, 2)
        a = rng.uniform(0, math.pi)
        spread = np.ptp(big, axis=0)
        if max(spread) > 1.5 * min(spread):          # not into slivers: across the long way
            a = (math.pi / 2 if spread[0] > spread[1] else 0.0) + rng.normal(0, 0.45)
        n = np.array((-math.sin(a), math.cos(a)))
        parts += [_clip(big, n, mid, s) for s in (1, -1)]
    return [_shrink(p, gap / 2) for p in parts]


def _clip(poly, normal, at, side: float):
    """The part of a convex shape on one side of a line."""
    out = []
    d = ((poly - at) @ normal) * side
    for k in range(len(poly)):
        j = (k + 1) % len(poly)
        if d[k] >= 0:
            out.append(poly[k])
        if d[k] * d[j] < 0:
            out.append(poly[k] + (poly[j] - poly[k]) * (d[k] / (d[k] - d[j])))
    return np.array(out)


def _shrink(poly, by: float):
    """A convex shape with every side moved in."""
    p = poly if _area(poly) > 0 else poly[::-1]
    out = p
    for k in range(len(p)):
        e = p[(k + 1) % len(p)] - p[k]
        n = np.array((-e[1], e[0])) / max(np.hypot(*e), 1e-9)
        out = _clip(out, n, p[k] + n * by, 1)
    return out


CLAY = 0.12                                          # a breaking floor is this thin


def shards(kind: int) -> list:
    """The pieces of a breaking floor: where each lies (a matrix), and the piece round its own middle."""
    rng = np.random.default_rng(900 + kind)
    out = []
    for p in shatter(rng):
        tilt = m3.rotate_x(rng.normal(0, 0.008)) @ m3.rotate_z(rng.normal(0, 0.008))
        c = p.mean(axis=0)
        piece = raised(p - c, -CLAY, CLAY, 0.012, 0.9)
        piece = mesh.MeshData(piece.positions, piece.normals, piece.uvs + rng.random(2), piece.indices, piece.tangents)
        out.append((m3.translate(c[0], -0.004 - 0.008 * rng.random(), c[1]) @ tilt, piece.shaded(rng.uniform(0.86, 1.08))))
    return out


def brittle(kind: int) -> dict:
    """A floor that breaks: a thin sheet of baked clay, cracked right through, on what is left of its pillar."""
    rng = np.random.default_rng(950 + kind)
    post = [hewn(0.5, 0.1, 0.5, 0.025).transformed(m3.translate(0, -CLAY - 0.06, 0))]
    post += shaft(rng, -CLAY - 0.1, wide=0.4, slim=0.08)
    return {"clay": mesh.merge([piece.transformed(at) for at, piece in shards(kind)]), "stone": _wet(mesh.merge(post), 0.9)}


def _pips(count: int, y: float, z: float = 0.0, r: float = 0.062, apart: float = 0.19) -> list:
    return [raised([(x + (i - (count - 1) / 2) * apart, w + z) for x, w in _round(r, 20)], y, 0.008, 0.004) for i in range(count)]


def soft_plate(count: int) -> dict:
    """A plate anything can press: round, of glazed bronze, with one to three studs that say which bridges it moves."""
    metal = mesh.revolve([(0.44, 0.0), (0.44, 0.02), (0.425, 0.034), (0.365, 0.034), (0.35, 0.024), (0.35, 0.0)], 56)
    dome = mesh.revolve([(0.35, 0.012), (0.33, 0.034), (0.2, 0.044), (0.0, 0.046)], 48)
    return {"bronze": metal, "enamel": dome, "ivory": mesh.merge(_pips(count, 0.04))}


def hard_plate(count: int) -> dict:
    """A plate only the upright block can press: square and heavy, held down by four bolts."""
    ring = []
    for k in range(4):
        ring.append(raised([(-0.44, -0.44), (0.44, -0.44), (0.32, -0.32), (-0.32, -0.32)], 0.0, 0.03, 0.006).transformed(m3.rotate_y(k * math.pi / 2)))
        ring.append(raised([(x + 0.38, z + 0.38) for x, z in _round(0.042, 14)], 0.03, 0.016, 0.008).transformed(m3.rotate_y(k * math.pi / 2)))
    return {"bronze": mesh.merge(ring), "enamel": raised(_square(0.312), 0.0, 0.048, 0.012), "ivory": mesh.merge(_pips(count, 0.048))}


def bridge(count: int) -> dict:
    """The top of a pillar that rises and sinks: the same bronze and glaze as the plates that move it."""
    ring = [raised([(-0.455, -0.455), (0.455, -0.455), (0.375, -0.375), (-0.375, -0.375)], 0.0, 0.012, 0.004).transformed(m3.rotate_y(k * math.pi / 2)) for k in range(4)]
    return {"bronze": mesh.merge(ring), "enamel": raised(_square(0.372), 0.0, 0.007, 0.003), "ivory": mesh.merge(_pips(count, 0.007))}


def gate() -> dict:
    """The teleporter: a violet ring round two halves, one for each cube the block comes apart into."""
    halves = [raised([(x + s * 0.012, z) for x, z in _round(0.3, 24, *((-math.pi / 2, math.pi / 2) if s > 0 else (math.pi / 2, math.pi * 1.5)))], 0.0, 0.012, 0.004) for s in (-1, 1)]
    seg = [raised([*_round(0.435, 12, a, a + 1.2), *_round(0.35, 12, a, a + 1.2)[::-1]], 0.0, 0.014, 0.004) for a in (0.185, 0.185 + math.pi / 2, 0.185 + math.pi, 0.185 + 1.5 * math.pi)]
    rims = [mesh.revolve([(r + 0.015, 0.0), (r + 0.015, 0.015), (r + 0.011, 0.019), (r + 0.004, 0.019), (r, 0.015), (r, 0.0)], 56) for r in (0.32, 0.44)]
    return {"violet": mesh.merge(seg), "first": halves[0], "second": halves[1], "bronze": mesh.merge([*rims, raised([(-0.009, -0.31), (0.009, -0.31), (0.009, 0.31), (-0.009, 0.31)], 0.0, 0.018, 0.003)])}


def landing() -> mesh.MeshData:
    """Where one of the two cubes comes out: four corners in its colour."""
    a, b, long = 0.455, 0.405, 0.17
    corner = [(-a, -a), (-a + long, -a), (-a + long, -b), (-b, -b), (-b, -a + long), (-a, -a + long)]
    return mesh.merge([raised(corner, 0.0, 0.01, 0.003).transformed(m3.rotate_y(k * math.pi / 2)) for k in range(4)])


def goal() -> dict:
    """The way out: a shaft exactly as wide as the block's foot, lined with gold and lit from below."""
    rng = np.random.default_rng(990)
    deep = 1.5
    walls = []
    for k in range(4):                               # seen from inside
        p = np.array([(-SHAFT, -deep, -SHAFT), (SHAFT, -deep, -SHAFT), (SHAFT, 0.0, -SHAFT), (-SHAFT, 0.0, -SHAFT)])
        uv = np.array([(0, 0.98), (1, 0.98), (1, 0.55), (0, 0.55)], np.float64)
        walls.append(mesh.MeshData(p, np.tile((0.0, 0.0, 1.0), (4, 1)), uv, [0, 1, 2, 0, 2, 3], np.tile((1.0, 0.0, 0.0, 1.0), (4, 1))).transformed(m3.rotate_y(k * math.pi / 2)))
    steps = []
    for y in (-0.14, -0.42, -0.78):                  # mouldings that catch the light
        for k in range(4):
            steps.append(hewn(SHAFT * 2, 0.04, 0.012, 0.004).transformed(m3.rotate_y(k * math.pi / 2) @ m3.translate(0, y, -SHAFT)))
    lip = [raised([(-0.5, -0.5), (0.5, -0.5), (SHAFT, -SHAFT), (-SHAFT, -SHAFT)], -0.05, 0.062, 0.008).transformed(m3.rotate_y(k * math.pi / 2)) for k in range(4)]
    slab = hewn(EDGE * 2, TH, EDGE * 2, 0.008, without=("+y", "-y")).transformed(m3.translate(0, -TH / 2 - 0.02, 0))
    pool = flat(_square(SHAFT), -deep)
    return {"gold": mesh.merge([*lip, *steps]), "lining": mesh.merge(walls), "pool": pool, "stone": _wet(mesh.merge([slab, hewn(0.976, deep, 0.976, 0.012, without=("+y",)).transformed(m3.translate(0, -TH - deep / 2, 0)), *shaft(rng, -TH - deep + 0.01, wide=0.9)]))}


def beam(half: float, high: float, foot: float = 0.0, flare: float = 0.0) -> mesh.MeshData:
    """Four upright sheets of light round a square, open above: ``flare`` is how much wider they are at the top."""
    out = []
    for k in range(4):
        w = half + flare
        p = np.array([(-half, foot, half), (half, foot, half), (w, foot + high, w), (-w, foot + high, w)])
        out.append(mesh.MeshData(p, np.tile((0.0, 0.0, 1.0), (4, 1)), np.array([(0, 1), (1, 1), (1, 0), (0, 0)], np.float64), [0, 1, 2, 0, 2, 3], np.tile((1.0, 0.0, 0.0, 1.0), (4, 1))).transformed(m3.rotate_y(k * math.pi / 2)))
    return mesh.merge(out)


# ---------------------------------------------------------------------------- the block and the cubes
HALF = 0.47                                          # half the block's width, and half its height when it lies down
CAP = 0.13                                           # how much of each end is gold
BELT = 0.1                                           # and how much of the middle, to either side


def _frame(half: float, h: float, y: float, bar: float) -> list:
    """Four bars round a square."""
    return [hewn(half * 2, h, bar, 0.012).transformed(m3.rotate_y(k * math.pi / 2) @ m3.translate(0, y, half - bar / 2)) for k in range(4)]


def half_block() -> dict:
    """One half of the block, standing on its gold foot at y = 0 and open at y = 1: its middle is where the two meet. The gold
    makes the outline: what the rules move is a solid 0.94 by 0.94 by 2."""
    gold, inner = [], HALF - 0.02
    gold += _frame(HALF, CAP, CAP / 2, 0.115)        # its end: a gold frame, and in it a pane with a stone of the half's own colour
    gold += [hewn(0.27, 0.026, 0.026, 0.006).transformed(m3.rotate_y(k * math.pi / 2) @ m3.translate(0, 0.013, 0) @ m3.rotate_y(math.pi / 4) @ m3.translate(0, 0, 0.135)) for k in range(4)]
    end = flat(_square(HALF - 0.1), 0.0).transformed(m3.rotate_x(math.pi) @ m3.translate(0, -0.022, 0))
    stone = raised([(0.0, -0.175), (0.175, 0.0), (0.0, 0.175), (-0.175, 0.0)], 0.0, 0.018, 0.012, 0.35).transformed(m3.rotate_x(math.pi) @ m3.translate(0, -0.022, 0))
    for sx in (-1, 1):                               # rails up the four edges
        for sz in (-1, 1):
            gold.append(hewn(0.062, 1.0 - CAP - BELT + 0.02, 0.062, 0.014).transformed(m3.translate(sx * (HALF - 0.031), (1 + CAP - BELT) / 2, sz * (HALF - 0.031))))
    belt = _frame(HALF, BELT, 1 - BELT / 2, 0.09)
    stud = [mesh.sphere(0.028, 10, 6).transformed(m3.rotate_y(k * math.pi / 2) @ m3.translate(x, 1 - BELT / 2, HALF - 0.008) @ m3.scale(1, 1, 0.45)) for k in range(4) for x in (-0.3, 0.3)]
    clasp = [hewn(0.2, BELT * 0.98, 0.03, 0.01).transformed(m3.rotate_y(k * math.pi / 2) @ m3.translate(0, 1 - BELT / 2, HALF - 0.012)) for k in range(4)]
    glass, inside = [], []
    for k in range(4):                               # the panes, and the far walls that are seen through them
        turn = m3.rotate_y(k * math.pi / 2)
        glass.append(_pane(inner, CAP, 1.0, False).transformed(turn))
        inside.append(_pane(inner - 0.03, CAP, 1.0, True).transformed(turn))
    ends = [flat(_square(inner - 0.03), CAP + 0.02), flat(_square(inner - 0.03), -1.0).transformed(m3.rotate_x(math.pi))]
    rim = mesh.merge([hewn(0.27, 0.026, 0.026, 0.006).transformed(m3.rotate_y(k * math.pi / 2) @ m3.translate(0, 0.988, 0) @ m3.rotate_y(math.pi / 4) @ m3.translate(0, 0, 0.135)) for k in range(4)])
    lid = [flat(_square(inner), 0.985), raised([(0.0, -0.175), (0.175, 0.0), (0.0, 0.175), (-0.175, 0.0)], 0.985, 0.018, 0.012, 0.35)]
    return {"gold": mesh.merge(gold), "lid": lid[0], "gem": lid[1], "belt": mesh.merge([*belt, *stud]), "clasp": mesh.merge(clasp), "glass": mesh.merge(glass), "inside": mesh.merge([*inside, *ends]), "end": end, "stone": stone, "rim": rim}


def _pane(z: float, y0: float, y1: float, inward: bool) -> mesh.MeshData:
    """An upright square, its middle over z, that faces away from the middle or towards it."""
    p = np.array([(-z, y0, z), (z, y0, z), (z, y1, z), (-z, y1, z)])
    uv = np.array([(0, 1), (1, 1), (1, 0), (0, 0)], np.float64)
    idx = [0, 2, 1, 0, 3, 2] if inward else [0, 1, 2, 0, 2, 3]
    return mesh.MeshData(p, np.tile((0.0, 0.0, -1.0 if inward else 1.0), (4, 1)), uv, idx, np.tile((1.0, 0.0, 0.0, 1.0), (4, 1)))


def thread() -> mesh.MeshData:
    """A line of light down one side of a pillar (towards +z), from its slab into the water. Its picture runs down with it."""
    out = []
    for y0, y1, z in ((-TH + 0.02, -0.03, EDGE + 0.003), (WATER, -TH - 0.02, 0.466)):
        w = 0.024
        p = np.array([(-w, y0, z), (w, y0, z), (w, y1, z), (-w, y1, z)])
        v = [y / WATER for y in (y0, y0, y1, y1)]
        out.append(mesh.MeshData(p, np.tile((0.0, 0.0, 1.0), (4, 1)), np.stack([(0, 1, 1, 0), v], axis=1).astype(np.float64), [0, 1, 2, 0, 2, 3], np.tile((1.0, 0.0, 0.0, 1.0), (4, 1))))
    return mesh.merge(out)


def heart(seed: int = 5) -> mesh.MeshData:
    """The light inside a half: a cut stone, wider than deep."""
    rows = [(-1.0, 0.0), (-0.55, 0.62), (0.1, 1.0), (0.55, 0.62), (0.8, 0.0)]
    pts, tri = [], []
    n = 8
    ring = [[(r * math.cos((i + 0.5 * k) * math.tau / n), y, r * math.sin((i + 0.5 * k) * math.tau / n)) for i in range(n)] for k, (y, r) in enumerate(rows)]
    for k in range(len(rows) - 1):
        for i in range(n):
            a, b = ring[k][i], ring[k][(i + 1) % n]
            c, d = ring[k + 1][i], ring[k + 1][(i + 1) % n]
            for t in (((a, c, b), (b, c, d)) if k % 2 else ((a, c, d), (a, d, b))):
                if max(np.linalg.norm(np.subtract(t[0], t[1])), 0) > 1e-6 and np.linalg.norm(np.cross(np.subtract(t[1], t[0]), np.subtract(t[2], t[0]))) > 1e-6:
                    tri.append(len(pts))
                    pts += t
    p = np.array(pts, np.float64)
    e1, e2 = p[1::3] - p[0::3], p[2::3] - p[0::3]
    nor = np.cross(e1, e2)
    out = (nor * p.reshape(-1, 3, 3).mean(axis=1)).sum(axis=1) < 0
    q = p.reshape(-1, 3, 3)
    q[out] = q[out][:, ::-1]
    nor = np.where(out[:, None], -nor, nor)
    nor /= np.linalg.norm(nor, axis=1, keepdims=True)
    return mesh.MeshData(q.reshape(-1, 3), np.repeat(nor, 3, axis=0), np.zeros((len(p), 2)), np.arange(len(p)))
