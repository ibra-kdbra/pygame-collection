"""Building in cut stone: blocks with rounded edges, for walls, floors, steps and arches lit from close by.

A lamp held near a wall shows every joint, so the stones are real blocks and not a picture of them: ``slabs`` stand out of a
flat wall (or lie in a floor), ``hewn`` ones are loose, with all their edges taken off, and ``bend`` carries a finished piece
through any curve. Each block takes its grain from a place of its own, so no two look alike.
"""

from __future__ import annotations

import math

import numpy as np

from . import math3d as m3
from . import mesh

F32 = np.float32
SPAN = 1.5                     # metres one copy of a surface's picture covers


def grain_along(normals, way) -> np.ndarray:
    """Tangents for a surface whose picture runs along ``way`` and stands upright on it. (Worked out from the way each
    face was laid out: joined up from its triangles they would turn over at the edges, where two pictures meet.)"""
    n = np.asarray(normals, np.float64)
    t = np.broadcast_to(np.asarray(way, np.float64), n.shape)
    t = t - n * (n * t).sum(axis=1, keepdims=True)
    size = np.linalg.norm(t, axis=1, keepdims=True)
    t = np.where(size > 1e-3, t / np.maximum(size, 1e-9), np.roll(n, 1, 1))
    return np.concatenate([t, np.ones((len(t), 1))], axis=1).astype(F32)


def slabs(quads, front, rng, bevel=0.018, shade=None, back: float = -0.03, tilt: float = 0.035, tile: float = SPAN):
    """Blocks standing out of a wall: ``quads`` (N x 4 x 2, counter-clockwise) are their outlines, ``front`` how far
    each stands out. The edges are rounded, every face leans a little its own way, and each takes the grain from
    another place, so no two look alike. ``shade`` darkens a block (one number each)."""
    q = np.asarray(quads, np.float64).reshape(-1, 4, 2)
    n = len(q)
    front = np.broadcast_to(np.asarray(front, np.float64), (n,))
    bevel = np.broadcast_to(np.asarray(bevel, np.float64), (n,))
    shade = np.ones(n) if shade is None else np.broadcast_to(np.asarray(shade, np.float64), (n,))
    along = np.roll(q, -1, 1) - q
    size = np.maximum(np.linalg.norm(along, axis=2, keepdims=True), 1e-6)
    along = along / size
    inward = along - np.roll(along, 1, 1)                          # both edges of a corner, as unit vectors
    out = -inward / np.maximum(np.linalg.norm(inward, axis=2, keepdims=True), 1e-9)
    b = np.minimum(bevel, size.min(axis=(1, 2)) * 0.3)[:, None, None]
    lean = rng.normal(0, tilt, (n, 1, 2))
    mid = q.mean(axis=1, keepdims=True)
    face = q + inward * b
    z_face = front[:, None] + ((face - mid) * lean).sum(axis=2) * 0.4
    rings = [(q, np.full((n, 4), back), out, np.zeros((n, 4)), 0.3),
             (q + inward * b * 0.12, z_face - b[..., 0] * 1.0, out * 0.94, np.full((n, 4), 0.34), 0.72),
             (q + inward * b * 0.42, z_face - b[..., 0] * 0.32, out * 0.62, np.full((n, 4), 0.78), 0.95),
             (face, z_face, -lean.repeat(4, 1), np.ones((n, 4)), 1.0)]
    pos, nor, uv, dark = [], [], [], []
    shift = rng.random((n, 1, 2)) * 7.0
    for xy, z, side, up, k in rings:
        pos.append(np.concatenate([xy, z[..., None]], axis=2))
        v = np.concatenate([side, up[..., None]], axis=2)
        nor.append(v / np.linalg.norm(v, axis=2, keepdims=True))
        uv.append((xy + out * (front[:, None] - z)[..., None]) * (1, -1) / tile + shift)
        dark.append(np.broadcast_to(shade[:, None] * k, (n, 4)))
    ring = len(rings)
    pos, nor, uv = (np.stack(a, axis=1).reshape(n, ring * 4, -1) for a in (pos, nor, uv))
    idx = []
    for r in range(ring - 1):
        for i in range(4):
            j = (i + 1) % 4
            a, c = r * 4, (r + 1) * 4
            idx += [a + i, a + j, c + j, a + i, c + j, c + i]
    top = (ring - 1) * 4
    idx += [top, top + 1, top + 2, top, top + 2, top + 3]
    idx = (np.array(idx)[None] + np.arange(n)[:, None] * ring * 4).reshape(-1)
    nor = nor.reshape(-1, 3)
    data = mesh.MeshData(pos.reshape(-1, 3), nor, uv.reshape(-1, 2), idx, grain_along(nor, (1, 0, 0)))
    return data.shaded(np.stack(dark, axis=1).reshape(-1))


def rects(boxes) -> np.ndarray:
    """(x0, y0, x1, y1) rows as counter-clockwise outlines."""
    b = np.asarray(boxes, np.float64).reshape(-1, 4)
    return np.stack([b[:, [0, 1]], b[:, [2, 1]], b[:, [2, 3]], b[:, [0, 3]]], axis=1)


_CUBE = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]], np.float64)
_FACES = ((4, 5, 6, 7), (1, 0, 3, 2), (5, 1, 2, 6), (0, 4, 7, 3), (7, 6, 2, 3), (0, 1, 5, 4))


def _hewn_topology():
    """How the 24 face corners of a chamfered block join: its faces, the strips along its edges, the corners."""
    at = {(f, c): f * 4 + i for f, face in enumerate(_FACES) for i, c in enumerate(face)}
    tri = []
    edges: dict = {}
    for f, face in enumerate(_FACES):
        tri += [at[f, face[0]], at[f, face[1]], at[f, face[2]], at[f, face[0]], at[f, face[2]], at[f, face[3]]]
        for i in range(4):
            a, b = face[i], face[(i + 1) % 4]
            edges.setdefault(frozenset((a, b)), []).append((f, a, b))
    for (f, a, b), (g, _c, _d) in edges.values():
        tri += [at[f, b], at[f, a], at[g, a], at[f, b], at[g, a], at[g, b]]
    mid = np.array([_CUBE[list(face)].mean(axis=0) for face in _FACES])
    for c in range(8):
        fs = [f for f, face in enumerate(_FACES) if c in face]
        a, b, d = (mid[f] for f in fs)
        order = fs if np.dot(np.cross(b - a, d - a), _CUBE[c]) > 0 else fs[::-1]
        tri += [at[f, c] for f in order]
    return np.array(tri)


_HEWN = _hewn_topology()


def hewn(corners, rng, bevel: float = 0.012, shade=None, tile: float = SPAN):
    """Loose blocks with every edge taken off: ``corners`` is N x 8 x 3, in the order of a cube's corners (the back
    face anticlockwise from bottom left as seen from the front, then the front face)."""
    c = np.asarray(corners, np.float64).reshape(-1, 8, 3)
    n = len(c)
    pos, nor, uv, way = [], [], [], []
    shift = rng.random((n, 1, 2)) * 5.0
    for face in _FACES:
        p = c[:, list(face)]
        u, w = np.roll(p, -1, 1) - p, np.roll(p, 1, 1) - p
        lu, lw = np.linalg.norm(u, axis=2, keepdims=True), np.linalg.norm(w, axis=2, keepdims=True)
        u, w = u / np.maximum(lu, 1e-9), w / np.maximum(lw, 1e-9)
        pos.append(p + (u + w) * np.minimum(bevel, np.minimum(lu, lw) * 0.35))
        normal = np.cross(u, w)
        normal /= np.maximum(np.linalg.norm(normal, axis=2, keepdims=True), 1e-9)
        nor.append(normal)
        s, t = u[:, :1], np.cross(normal[:, :1], u[:, :1])
        rel = p - p[:, :1]
        way.append(s.repeat(4, 1))
        uv.append(np.stack([(rel * s).sum(axis=2), -(rel * t).sum(axis=2)], axis=2) / tile + shift + rng.random((n, 1, 2)))
    idx = (_HEWN[None] + np.arange(n)[:, None] * 24).reshape(-1)
    pos, nor, uv, way = (np.stack(a, axis=1).reshape(n * 24, -1) for a in (pos, nor, uv, way))
    data = mesh.MeshData(pos, nor, uv, idx, grain_along(nor, way))
    return data if shade is None else data.shaded(np.repeat(np.broadcast_to(np.asarray(shade, np.float64), (n,)), 24))


def box_corners(center, size, turn: float = 0.0) -> np.ndarray:
    """A box's eight corners for ``hewn``, turned about y."""
    m = m3.rotate_y(turn)[:3, :3]
    return (_CUBE * np.asarray(size, np.float64) / 2) @ m.T + np.asarray(center, np.float64)


def bend(data, fn, eps: float = 1e-3):
    """A mesh carried through ``fn`` (points N x 3 to points N x 3), its normals and tangents turned with it."""
    p = data.positions.astype(np.float64)
    j = np.stack([(fn(p + e) - fn(p - e)) / (2 * eps) for e in np.eye(3) * eps], axis=2)
    cof = np.stack([np.cross(j[:, :, 1], j[:, :, 2]), np.cross(j[:, :, 2], j[:, :, 0]), np.cross(j[:, :, 0], j[:, :, 1])], axis=2)
    n = np.einsum("nij,nj->ni", cof, data.normals)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    t = data.tangents.copy()
    t3 = np.einsum("nij,nj->ni", j, t[:, :3])
    t[:, :3] = t3 / np.maximum(np.linalg.norm(t3, axis=1, keepdims=True), 1e-12)
    return mesh.MeshData(fn(p), n, data.uvs, data.indices, t)


def sheet(x0, y0, x1, y1, z, shade: float = 0.4):
    """A flat backing seen between the blocks."""
    p = np.array([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], F32)
    return mesh.MeshData(p, np.tile(np.float32((0, 0, 1)), (4, 1)), p[:, :2] * (1, -1) / SPAN, [0, 1, 2, 0, 2, 3]).shaded(shade)


def courses(rng, height: float, lo: float, hi: float) -> np.ndarray:
    """Heights of the joints between courses, from the floor up."""
    hs = []
    while sum(hs) < height:
        hs.append(rng.uniform(lo, hi))
    return np.concatenate([[0.0], np.cumsum(hs) * height / sum(hs)])


def course(rng, x0: float, x1: float, lo: float, hi: float) -> np.ndarray:
    """Where the joints fall along one course, from ``x0`` to ``x1``."""
    ws = []
    while sum(ws) < x1 - x0 - lo * 0.4:
        ws.append(rng.uniform(lo, hi))
    return x0 + np.concatenate([[0.0], np.cumsum(ws) / sum(ws)]) * (x1 - x0)


def parcel(rng, x0, y0, x1, y1, small: float, out: list) -> None:
    """Split a rectangle into uneven smaller ones."""
    w, h = x1 - x0, y1 - y0
    if max(w, h) < small * 1.45 or (max(w, h) < small * 2.0 and rng.random() < 0.35):
        out.append((x0, y0, x1, y1))
        return
    k = rng.uniform(0.38, 0.62)
    if w > h * rng.uniform(0.85, 1.15):
        parcel(rng, x0, y0, x0 + w * k, y1, small, out)
        parcel(rng, x0 + w * k, y0, x1, y1, small, out)
    else:
        parcel(rng, x0, y0, x1, y0 + h * k, small, out)
        parcel(rng, x0, y0 + h * k, x1, y1, small, out)


def hex_grid(x0, x1, y0, y1, radius) -> np.ndarray:
    """The middles of six-sided columns that fill a rectangle."""
    dx, dy = radius * math.sqrt(3), radius * 1.5
    out = []
    for j in range(math.floor(y0 / dy), math.ceil(y1 / dy) + 1):
        for i in range(math.floor(x0 / dx) - 1, math.ceil(x1 / dx) + 1):
            x, y = (i + 0.5 * (j % 2)) * dx, j * dy
            if x0 <= x <= x1 and y0 <= y <= y1:
                out.append((x, y))
    return np.array(out)


def prisms(centers, radius: float, tops, rng, base: float = -0.4, bevel: float = 0.02, shade=None, tile: float = SPAN):
    """Six-sided columns of basalt standing side by side, each cut off at its own height (along +z for a wall)."""
    c = np.asarray(centers, np.float64).reshape(-1, 2)
    n = len(c)
    tops = np.broadcast_to(np.asarray(tops, np.float64), (n,))
    shade = rng.uniform(0.7, 1.08, n) if shade is None else np.broadcast_to(np.asarray(shade, np.float64), (n,))
    a = np.arange(6) / 6 * math.tau + math.pi / 6
    d = np.stack([np.cos(a), np.sin(a)], axis=1)
    mid = np.stack([np.cos(a + math.pi / 6), np.sin(a + math.pi / 6)], axis=1)       # the way each side faces
    r = radius * 0.985
    pos, nor, uv, dark, way = [], [], [], [], []
    shift = rng.random((n, 1, 2)) * 6
    lean = rng.normal(0, 0.05, (n, 1, 2))
    z_at = lambda xy: tops[:, None] + (xy * lean).sum(axis=2)  # noqa: E731
    for i in range(6):                                                # the sides
        j = (i + 1) % 6
        e = np.stack([d[i], d[j], d[j], d[i]])[None].repeat(n, 0) * r
        z = np.concatenate([np.full((n, 2), base), z_at(e[:, 2:]) - bevel], axis=1)
        pos.append(np.concatenate([e + c[:, None], z[..., None]], axis=2))
        nor.append(np.broadcast_to(np.array([*mid[i], 0.0]), (n, 4, 3)))
        way.append(np.broadcast_to(np.array([*(d[j] - d[i]), 0.0]), (n, 4, 3)))
        run = np.array([i, i + 1, i + 1, i])[None] * radius
        uv.append(np.stack([np.broadcast_to(run, (n, 4)), -z], axis=2) / tile + shift)
        dark.append(np.stack([shade * 0.35, shade * 0.35, shade, shade], axis=1))
    top = d[None].repeat(n, 0) * (r - bevel)
    pos.append(np.concatenate([top + c[:, None], z_at(top)[..., None]], axis=2))
    up = np.concatenate([-lean, np.ones((n, 1, 1))], axis=2)
    nor.append((up / np.linalg.norm(up, axis=2, keepdims=True)).repeat(6, 1))
    way.append(np.broadcast_to(np.array([1.0, 0.0, 0.0]), (n, 6, 3)))
    uv.append(top * (1, -1) / tile + shift)
    dark.append(np.repeat(shade[:, None], 6, 1))
    idx = []
    for i in range(6):
        j = (i + 1) % 6
        b = i * 4
        idx += [b, b + 1, b + 2, b, b + 2, b + 3, b + 3, b + 2, 24 + j, b + 3, 24 + j, 24 + i]
    idx += [v for i in range(1, 5) for v in (24, 24 + i, 24 + i + 1)]
    idx = (np.array(idx)[None] + np.arange(n)[:, None] * 30).reshape(-1)
    pos, nor, uv, dark, way = (np.concatenate(v, axis=1) for v in (pos, nor, uv, dark, way))
    nor = nor.reshape(-1, 3)
    return mesh.MeshData(pos.reshape(-1, 3), nor, uv.reshape(-1, 2), idx, grain_along(nor, way.reshape(-1, 3))).shaded(dark.reshape(-1))
