"""Meshes: vertex data on the CPU (``MeshData``), built-in shapes, and GPU meshes.

Every vertex has a position, a normal, a texture coordinate and a tangent
(xyz plus handedness in w) so normal maps work on any mesh. The size of w is a
shade baked into the vertex (1 by default, see ``MeshData.shaded``). Indices are
32-bit. Shapes are centred on the origin, sized in metres, with UVs laid out
for tiling textures.
"""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

F32 = np.float32
FORMAT = "3f 3f 2f 4f"
ATTRIBUTES = ("in_position", "in_normal", "in_uv", "in_tangent")
STRIDE = 12                      # floats per vertex


class MeshData:
    """Vertex arrays for one mesh (positions N x 3, normals N x 3, uvs N x 2, tangents N x 4, indices M)."""

    def __init__(self, positions, normals=None, uvs=None, indices=None, tangents=None):
        self.positions = np.ascontiguousarray(positions, F32).reshape(-1, 3)
        n = len(self.positions)
        self.indices = (np.arange(n, dtype=np.uint32) if indices is None
                        else np.ascontiguousarray(indices, np.uint32).reshape(-1))
        self.normals = (flat_normals(self.positions, self.indices) if normals is None
                        else np.ascontiguousarray(normals, F32).reshape(-1, 3))
        self.uvs = np.zeros((n, 2), F32) if uvs is None else np.ascontiguousarray(uvs, F32).reshape(-1, 2)
        self.tangents = (compute_tangents(self.positions, self.normals, self.uvs, self.indices) if tangents is None
                         else np.ascontiguousarray(tangents, F32).reshape(-1, 4))

    @property
    def vertex_count(self) -> int:
        return len(self.positions)

    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        if not len(self.positions):
            z = np.zeros(3, F32)
            return z, z
        return self.positions.min(axis=0), self.positions.max(axis=0)

    def bounding_sphere(self) -> tuple[np.ndarray, float]:
        lo, hi = self.bounds()
        c = (lo + hi) * 0.5
        r = float(np.sqrt(((self.positions - c) ** 2).sum(axis=1).max())) if len(self.positions) else 0.0
        return c, r

    def interleaved(self) -> np.ndarray:
        return np.ascontiguousarray(np.concatenate([self.positions, self.normals, self.uvs, self.tangents], axis=1),
                                    F32)

    def shaded(self, shade) -> MeshData:
        """A copy with its light scaled per vertex: a number, an array, or a function of the positions (N x 3).

        For darkness no light would give by itself: walls fading into the ground, the inside of a hood.
        Shades multiply, so shading twice darkens twice. The glow a surface gives off itself is left alone.
        """
        k = shade(self.positions) if callable(shade) else shade
        t = self.tangents.copy()
        t[:, 3] *= np.maximum(np.broadcast_to(np.asarray(k, F32), (len(t),)), 1e-4)
        return MeshData(self.positions, self.normals, self.uvs, self.indices, t)

    def transformed(self, m) -> MeshData:
        """A copy moved by a 4x4 matrix (normals and tangents turned with it)."""
        m = np.asarray(m, F32)
        if (m[:3, :3] == np.eye(3, dtype=F32)).all():                       # only moved: nothing turns
            return MeshData(self.positions + m[:3, 3], self.normals, self.uvs, self.indices, self.tangents)
        p = self.positions @ m[:3, :3].T + m[:3, 3]
        nm = np.linalg.inv(m[:3, :3]).T
        n = self.normals @ nm.T
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        t = self.tangents.copy()
        t3 = t[:, :3] @ m[:3, :3].T
        t[:, :3] = t3 / np.maximum(np.linalg.norm(t3, axis=1, keepdims=True), 1e-12)
        if np.linalg.det(m[:3, :3]) < 0:
            idx = self.indices.reshape(-1, 3)[:, ::-1].reshape(-1)
            return MeshData(p, n, self.uvs, idx, t)
        return MeshData(p, n, self.uvs, self.indices, t)


def merge(parts) -> MeshData:
    """Join several MeshData into one."""
    pos, nor, uv, tan, idx = [], [], [], [], []
    base = 0
    for m in parts:
        pos.append(m.positions)
        nor.append(m.normals)
        uv.append(m.uvs)
        tan.append(m.tangents)
        idx.append(m.indices + base)
        base += m.vertex_count
    return MeshData(np.concatenate(pos), np.concatenate(nor), np.concatenate(uv), np.concatenate(idx),
                    np.concatenate(tan))


def _cross(a, b) -> np.ndarray:
    """Row by row cross product (N x 3): several times quicker than np.cross on the small arrays shapes are made of."""
    ax, ay, az = a[:, 0], a[:, 1], a[:, 2]
    bx, by, bz = b[:, 0], b[:, 1], b[:, 2]
    return np.stack([ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx], axis=1)


def _gather(corners, values, n: int) -> np.ndarray:
    """Adds each triangle's value (T x 3) to its three corners; ``corners`` is the T x 3 indices, laid out by column."""
    return np.stack([np.bincount(corners, np.tile(values[:, k], 3), n) for k in range(3)], axis=1)


def _length(v) -> np.ndarray:
    return np.sqrt((v * v).sum(axis=1, keepdims=True))


def _perpendicular(n) -> np.ndarray:
    """Any unit vector at right angles to each normal."""
    f = _cross(n, np.where(np.abs(n[:, 1:2]) < 0.9, [[0.0, 1.0, 0.0]], [[1.0, 0.0, 0.0]]))
    return f / np.maximum(_length(f), 1e-12)


def flat_normals(positions, indices) -> np.ndarray:
    """Area-weighted vertex normals from the triangles."""
    p = np.asarray(positions, np.float64)
    tri = np.asarray(indices, np.int64).reshape(-1, 3)
    n = np.zeros_like(p)
    if len(tri):
        a = p[tri[:, 0]]
        n = _gather(tri.T.reshape(-1), _cross(p[tri[:, 1]] - a, p[tri[:, 2]] - a), len(p))
    length = _length(n)
    return np.where(length > 1e-12, n / np.maximum(length, 1e-12), np.array([0, 1, 0], F32)).astype(F32)


def compute_tangents(positions, normals, uvs, indices) -> np.ndarray:
    """Per-vertex tangents (xyz, handedness w) from triangle UV directions, orthogonal to the normals."""
    p = np.asarray(positions, np.float64)
    n = np.asarray(normals, np.float64)
    uv = np.asarray(uvs, np.float64)
    tri = np.asarray(indices, np.int64).reshape(-1, 3)
    t_acc = np.zeros_like(p)
    b_acc = np.zeros_like(p)
    if len(tri):
        e1 = p[tri[:, 1]] - p[tri[:, 0]]
        e2 = p[tri[:, 2]] - p[tri[:, 0]]
        d1 = uv[tri[:, 1]] - uv[tri[:, 0]]
        d2 = uv[tri[:, 2]] - uv[tri[:, 0]]
        det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
        r = np.where(np.abs(det) > 1e-12, 1.0 / np.where(np.abs(det) > 1e-12, det, 1.0), 0.0)[:, None]
        t = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * r
        b = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) * r
        corners = tri.T.reshape(-1)
        t_acc, b_acc = _gather(corners, t, len(p)), _gather(corners, b, len(p))
    # Gram-Schmidt against the normal; fall back to any perpendicular where UVs give nothing
    t = t_acc - n * (n * t_acc).sum(axis=1, keepdims=True)
    length = _length(t)
    known = length > 1e-9
    t = t / np.maximum(length, 1e-12)
    if not known.all():
        t = np.where(known, t, _perpendicular(n))
    # glTF convention: bitangent = cross(normal, tangent) * w points to the top of the image
    # (decreasing v, as the UV origin is top-left), where normal maps keep +Y (green up)
    w = np.where((_cross(n, t) * b_acc).sum(axis=1) > 0.0, -1.0, 1.0)
    return np.concatenate([t, w[:, None]], axis=1).astype(F32)


# ---------------------------------------------------------------------------- shapes
def plane(width: float = 1.0, depth: float = 1.0, segments: int = 1, uv_scale: float = 1.0) -> MeshData:
    """A flat square facing +Y."""
    s = max(1, int(segments))
    xs = np.linspace(-width / 2, width / 2, s + 1, dtype=F32)
    zs = np.linspace(-depth / 2, depth / 2, s + 1, dtype=F32)
    gx, gz = np.meshgrid(xs, zs)
    pos = np.stack([gx, np.zeros_like(gx), gz], axis=-1).reshape(-1, 3)
    uv = np.stack([(gx / width + 0.5) * width * uv_scale, (gz / depth + 0.5) * depth * uv_scale],
                  axis=-1).reshape(-1, 2)
    nor = np.tile(np.array([0, 1, 0], F32), (len(pos), 1))
    idx = []
    for j in range(s):
        for i in range(s):
            a = j * (s + 1) + i
            b, c, d = a + 1, a + s + 1, a + s + 2
            idx += [a, c, b, b, c, d]
    return MeshData(pos, nor, uv, np.array(idx, np.uint32))


def _box_parts():
    """A box's 24 corners as signs, with the normal, UV corner, UV size and tangent of each."""
    faces = [  # normal, u axis, v axis, which half sizes run along u and v
        ((1, 0, 0), (0, 0, -1), (0, -1, 0), (2, 1)),
        ((-1, 0, 0), (0, 0, 1), (0, -1, 0), (2, 1)),
        ((0, 1, 0), (1, 0, 0), (0, 0, 1), (0, 2)),
        ((0, -1, 0), (1, 0, 0), (0, 0, -1), (0, 2)),
        ((0, 0, 1), (1, 0, 0), (0, -1, 0), (0, 1)),
        ((0, 0, -1), (-1, 0, 0), (0, -1, 0), (0, 1)),
    ]
    signs, normals, corners, along, tangents, idx = [], [], [], [], [], []
    for f, (n, u, v, sizes) in enumerate(faces):
        n, u, v = np.array(n, F32), np.array(u, F32), np.array(v, F32)
        for cu, cv in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            signs.append(n + u * cu + v * cv)
            normals.append(n)
            corners.append(((cu + 1) / 2, (cv + 1) / 2))
            along.append(sizes)
            tangents.append((*u, 1.0))
        b = f * 4
        idx += [b, b + 2, b + 1, b + 1, b + 2, b + 3]
    return (np.array(signs, F32), np.array(normals, F32), np.array(corners, F32), np.array(along),
            np.array(tangents, F32), np.array(idx, np.uint32))


_BOX = _box_parts()


def box(width: float = 1.0, height: float = 1.0, depth: float = 1.0, uv_scale: float | None = None) -> MeshData:
    """A box with flat faces. UVs run 0..1 per face, or ``uv_scale`` per metre."""
    signs, normals, corners, along, tangents, idx = _BOX
    size = np.array((width, height, depth), F32)
    uv = corners.copy() if uv_scale is None else corners * size[along] * uv_scale
    if min(width, height, depth) <= 0.0:                     # inside out or flat: work the tangents out in full
        return MeshData(signs * size / 2, normals.copy(), uv, idx.copy())
    return MeshData(signs * size / 2, normals.copy(), uv, idx.copy(), tangents.copy())


@lru_cache(maxsize=64)
def _grid_indices(rows: int, cols: int) -> np.ndarray:
    """The triangles of a grid of ``rows`` x ``cols`` quads as rows of (a, b, c, b, d, c): a and b side by side in
    one row of points, c and d in the next. Row by row, quad by quad."""
    j, i = np.mgrid[0:rows, 0:cols]
    a = (j * (cols + 1) + i).reshape(-1)
    b, c, d = a + 1, a + cols + 1, a + cols + 2
    out = np.stack([a, b, c, b, d, c], axis=1).astype(np.uint32)
    out.setflags(write=False)
    return out


def rounded_box(width: float = 1.0, height: float = 1.0, depth: float = 1.0, radius: float = 0.05, steps: int = 3, uv_scale: float = 1.0) -> MeshData:
    """A box whose edges and corners are rounded off by ``radius``: cushions, furniture, anything that hands have worn. ``steps``:
    how finely each edge turns its corner. UVs run ``uv_scale`` per metre over every face."""
    half = np.array((width, height, depth), np.float64) / 2
    r = min(float(radius), float(half.min()) * 0.9999)
    turn = np.tan(np.linspace(0, math.pi / 4, steps + 1)) * r              # even steps round the edge, up to where the next face takes over
    pos, nor, uv, idx = [], [], [], []
    for axis in range(3):
        a, b = (axis + 1) % 3, (axis + 2) % 3
        u, v = (np.concatenate([-(half[k] - r) - turn[::-1], half[k] - r + turn]) for k in (a, b))
        n, m = len(u), len(v)
        for side in (-1, 1):
            p = np.empty((m, n, 3))
            p[..., axis], p[..., a], p[..., b] = side * half[axis], u[None], v[:, None]
            inner = np.clip(p, -(half - r), half - r)
            way = p - inner
            way /= np.linalg.norm(way, axis=2, keepdims=True)
            grid = np.arange(n * m).reshape(m, n) + 2 * n * m * axis + (n * m if side > 0 else 0)
            quads = [grid[:-1, :-1], grid[:-1, 1:], grid[1:, 1:], grid[1:, :-1]]
            if side < 0:
                quads = quads[::-1]
            i, j, k, o = (q.reshape(-1) for q in quads)
            idx.append(np.stack([i, j, k, i, k, o], axis=1).reshape(-1))
            pos.append((inner + way * r).reshape(-1, 3))
            nor.append(way.reshape(-1, 3))
            # the long way along u of the picture, for boards and cloth
            across, up = (p[..., a], p[..., b]) if half[a] >= half[b] else (p[..., b], p[..., a])
            uv.append(np.stack([across, up], axis=2).reshape(-1, 2) * uv_scale)
    return MeshData(np.concatenate(pos), np.concatenate(nor), np.concatenate(uv), np.concatenate(idx))


def sphere(radius: float = 0.5, segments: int = 48, rings: int = 24) -> MeshData:
    """A UV sphere."""
    seg, rng = max(3, segments), max(2, rings)
    v, u = np.mgrid[0:rng + 1, 0:seg + 1].astype(np.float64)
    v, u = v.reshape(-1) / rng, u.reshape(-1) / seg
    th, ph = v * math.pi, u * math.tau
    nor = np.stack([np.sin(th) * np.cos(ph), np.cos(th), -np.sin(th) * np.sin(ph)], axis=1)
    quads = _grid_indices(rng, seg).reshape(rng, seg, 6)
    first, rest = quads[..., [0, 2, 1]].copy(), quads[..., 3:][..., [0, 2, 1]].copy()
    keep = np.stack([np.arange(rng) > 0, np.arange(rng) < rng - 1], axis=1)      # no slivers at the poles
    tri = np.stack([first, rest], axis=2)[np.broadcast_to(keep[:, None, :], (rng, seg, 2))]
    return MeshData(nor * radius, nor, np.stack([u, v], axis=1), tri.reshape(-1))


@lru_cache(maxsize=8)
def icosphere(cuts: int = 3) -> tuple:
    """A ball of even triangles, with no poles: (N x 3 points on the unit sphere, T x 3 corners). Every cut makes four triangles of
    each: 20, 80, 320, 1280, 5120. It is what to start from for boulders, bubbles and anything else pushed into shape."""
    g = (1 + math.sqrt(5)) / 2
    p = np.array([(-1, g, 0), (1, g, 0), (-1, -g, 0), (1, -g, 0), (0, -1, g), (0, 1, g), (0, -1, -g), (0, 1, -g), (g, 0, -1), (g, 0, 1), (-g, 0, -1), (-g, 0, 1)],
                 np.float64)
    t = np.array([(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
                  (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)], np.int64)
    p /= np.linalg.norm(p, axis=1, keepdims=True)
    for _ in range(max(0, int(cuts))):
        sides = np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
        pairs, which = np.unique(sides[:, 0] * len(p) + sides[:, 1], return_inverse=True)
        mid = p[pairs // len(p)] + p[pairs % len(p)]
        a, b, c = which.reshape(3, -1) + len(p)
        p = np.concatenate([p, mid / np.linalg.norm(mid, axis=1, keepdims=True)])
        t = np.concatenate([np.stack(q, axis=1) for q in ((t[:, 0], a, c), (t[:, 1], b, a), (t[:, 2], c, b), (a, b, c))])
    p.setflags(write=False)
    t.setflags(write=False)
    return p, t


def cylinder(radius: float = 0.5, height: float = 1.0, segments: int = 32, caps: bool = True) -> MeshData:
    """An upright cylinder with smooth sides and flat caps."""
    seg = max(3, segments)
    pos, nor, uv, idx = [], [], [], []
    for i in range(seg + 1):
        a = i / seg * math.tau
        c, s = math.cos(a), -math.sin(a)
        for y, v in ((-height / 2, 1.0), (height / 2, 0.0)):
            pos.append((c * radius, y, s * radius))
            nor.append((c, 0.0, s))
            uv.append((i / seg * math.tau * radius, v * height))
    for i in range(seg):
        a = i * 2
        idx += [a, a + 2, a + 1, a + 1, a + 2, a + 3]
    parts = [MeshData(np.array(pos), np.array(nor), np.array(uv), np.array(idx, np.uint32))]
    if caps:
        for sign in (1, -1):
            cp, cn, cu, ci = [(0.0, sign * height / 2, 0.0)], [(0.0, sign, 0.0)], [(0.5, 0.5)], []
            for i in range(seg + 1):
                a = i / seg * math.tau
                cp.append((math.cos(a) * radius, sign * height / 2, -math.sin(a) * radius))
                cn.append((0.0, sign, 0.0))
                cu.append((0.5 + math.cos(a) * 0.5, 0.5 + math.sin(a) * 0.5))
            for i in range(1, seg + 1):
                ci += [0, i, i + 1] if sign > 0 else [0, i + 1, i]
            parts.append(MeshData(np.array(cp), np.array(cn), np.array(cu), np.array(ci, np.uint32)))
    return merge(parts)


def torus(radius: float = 0.5, tube: float = 0.18, segments: int = 64, sides: int = 24) -> MeshData:
    """A ring lying flat (around the Y axis)."""
    j, i = np.mgrid[0:segments + 1, 0:sides + 1].astype(np.float64)
    j, i = j.reshape(-1) / segments, i.reshape(-1) / sides
    cu, su, cv, sv = np.cos(j * math.tau), -np.sin(j * math.tau), np.cos(i * math.tau), np.sin(i * math.tau)
    pos = np.stack([(radius + tube * cv) * cu, tube * sv, (radius + tube * cv) * su], axis=1)
    idx = _grid_indices(segments, sides)[:, [0, 2, 1, 1, 2, 4]]
    return MeshData(pos, np.stack([cv * cu, sv, cv * su], axis=1), np.stack([j * 4.0, i], axis=1), idx.reshape(-1))


def loft(rings, caps: bool = True, u_repeat: float = 1.0) -> MeshData:
    """A smooth closed body through cross-section rings (each an N x 3 array, all the same N, in order).

    Consecutive rings are joined with quads; ``caps`` closes both ends. Rings should run
    counter-clockwise when seen from the end the loft heads towards. Used for car bodies, hulls,
    tubes and anything shaped by sections.
    """
    rings = [np.asarray(r, F32).reshape(-1, 3) for r in rings]
    n = len(rings[0])
    if any(len(r) != n for r in rings) or len(rings) < 2 or n < 3:
        raise ValueError("loft needs at least two rings of the same length (3 points or more)")
    closed = np.stack(rings)
    closed = np.concatenate([closed, closed[:, :1]], axis=1)                 # a seam column for the UVs
    k = len(rings)
    seg = np.sqrt((np.diff(closed, axis=1).astype(np.float64) ** 2).sum(axis=2))
    along = np.concatenate([np.zeros((k, 1)), np.cumsum(seg, axis=1)], axis=1)
    uv = np.empty((k, n + 1, 2), F32)
    uv[..., 0] = along / np.maximum(seg.sum(axis=1, keepdims=True), 1e-9) * u_repeat
    uv[..., 1] = (np.arange(k) / (k - 1))[:, None]
    parts = [MeshData(closed.reshape(-1, 3), None, uv.reshape(-1, 2), _grid_indices(k - 1, n).reshape(-1))]
    if caps:
        i = np.arange(n)
        for ring, flip in ((rings[0], True), (rings[-1], False)):
            points = np.concatenate([ring.mean(axis=0)[None], ring])
            a, b = 1 + i, 1 + (i + 1) % n
            idx = np.stack([np.zeros(n, int), b, a] if flip else [np.zeros(n, int), a, b], axis=1).reshape(-1)
            # flat caps: one normal for the whole face, and any tangent at right angles to it
            normal = flat_normals(points, idx)[:1]
            tangent = np.concatenate([_perpendicular(normal), [[1.0]]], axis=1)
            parts.append(MeshData(points, np.repeat(normal, n + 1, 0), None, idx, np.repeat(tangent, n + 1, 0)))
    return merge(parts)


def ring(rx: float, rz: float, y: float, sides: int, turn: float = 0.0, wobble=None):
    """A ring of ``sides`` points round the y axis at height ``y`` (``wobble``: a radius factor per point)."""
    pts = []
    for i, a in enumerate(np.linspace(0, math.tau, sides, endpoint=False)):
        k = 1.0 if wobble is None else wobble[i]
        pts.append((rx * k * math.cos(a + turn), y, -rz * k * math.sin(a + turn)))
    return pts


def tube(profile, sides: int = 8, caps: bool = True, turn: float = 0.0) -> MeshData:
    """A tube along +y through ``profile``: (y, radius across, radius in depth) from bottom to top."""
    return loft([ring(rx, rz, y, sides, turn) for y, rx, rz in profile], caps=caps)


def sweep(points, radius, sides: int = 8, caps: bool = True, closed: bool = False) -> MeshData:
    """A round rod bent along a path (N x 3): ropes, wires, handles, hems. ``radius`` is a number or one per point;
    ``closed`` joins the end to the start."""
    p = np.asarray(points, np.float64).reshape(-1, 3)
    n = len(p)
    r = np.broadcast_to(np.asarray(radius, np.float64), (n,))
    d = (np.roll(p, -1, 0) - np.roll(p, 1, 0)) if closed else np.gradient(p, axis=0)
    d /= np.maximum(_length(d), 1e-12)
    # carry one sideways direction along the path, so the rod never twists
    side = np.empty_like(p)
    s = _perpendicular(d[:1])[0]
    for i in range(n):
        s = s - d[i] * (s @ d[i])
        s = s / max(math.sqrt(s @ s), 1e-9)
        side[i] = s
    up = _cross(d, side)
    a = np.linspace(0, math.tau, sides, endpoint=False)
    if closed:                                              # share out what twist is left between start and end
        end = side[-1] - d[0] * (side[-1] @ d[0])
        turn = math.atan2(end @ up[0], end @ side[0])
        a = a[None, :] - turn * np.arange(n + 1)[:, None] / n
        p, r, side, up = (np.concatenate([v, v[:1]]) for v in (p, r, side, up))
        ca, sa = np.cos(a)[..., None], np.sin(a)[..., None]
    else:
        ca, sa = np.cos(a)[None, :, None], np.sin(a)[None, :, None]
    ring = p[:, None] + r[:, None, None] * (side[:, None] * ca + up[:, None] * sa)
    return loft(list(ring), caps=caps and not closed)


def revolve(profile, seg: int = 64, crisp: float = 0.75):
    """A ring turned round y from a closed outline of (radius, height) points, anticlockwise with y up. Edges that
    meet at more than an angle of cosine ``crisp`` stay sharp."""
    p = np.asarray(profile, np.float64)
    n = len(p)
    d = np.roll(p, -1, 0) - p
    size = np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    normal = np.stack([d[:, 1], -d[:, 0]], axis=1) / size
    a = np.linspace(0, math.tau, seg + 1)
    ca, sa = np.cos(a), -np.sin(a)
    pos, nor, uv, idx = [], [], [], []
    run = np.concatenate([[0], np.cumsum(size[:, 0])])
    for i in range(n):
        ends = []
        for j, k in ((i, i - 1), ((i + 1) % n, (i + 1) % n)):
            v = normal[i] + normal[k] if normal[i] @ normal[k] > crisp else normal[i]
            ends.append((p[j], v / np.linalg.norm(v)))
        b = sum(len(q) for q in pos)
        for (r, y), (nr, ny) in ends:
            pos.append(np.stack([ca * r, np.full(seg + 1, y), sa * r], axis=1))
            nor.append(np.stack([ca * nr, np.full(seg + 1, ny), sa * nr], axis=1))
        for v in (run[i], run[i + 1]):
            uv.append(np.stack([a * p[:, 0].mean() / 0.5, np.full(seg + 1, -v / 0.5)], axis=1))
        s = np.arange(seg)
        idx.append(np.stack([b + s, b + s + 1, b + s + seg + 2, b + s, b + s + seg + 2, b + s + seg + 1], axis=1).reshape(-1))
    return MeshData(np.concatenate(pos), np.concatenate(nor), np.concatenate(uv), np.concatenate(idx))


def triangulate(points) -> np.ndarray:
    """Triangles (T x 3 indices) filling a simple polygon given counter-clockwise, by clipping its ears."""
    pts = [(float(x), float(y)) for x, y in points]
    left = list(range(len(pts)))
    out = []

    def turn(a, b, c) -> float:
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    hollow = [turn(pts[i - 1], pts[i], pts[(i + 1) % len(pts)]) <= 0 for i in left]
    k = misses = 0
    while len(left) > 3:
        n = len(left)
        k %= n
        ia, ib, ic = left[k - 1], left[k], left[(k + 1) % n]
        a, b, c = pts[ia], pts[ib], pts[ic]
        ear = turn(a, b, c) > 0
        if ear:
            x0, x1 = min(a[0], b[0], c[0]), max(a[0], b[0], c[0])
            y0, y1 = min(a[1], b[1], c[1]), max(a[1], b[1], c[1])
            for j in left:                                  # only a hollow corner can poke into an ear
                if hollow[j] and j not in (ia, ib, ic):
                    p = pts[j]
                    if (x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and turn(a, b, p) >= 0 and turn(b, c, p) >= 0
                            and turn(c, a, p) >= 0):
                        ear = False
                        break
        if ear or misses > n:                               # a flat or crossed outline: take the corner anyway
            if ear or abs(turn(a, b, c)) > 1e-12:
                out.append((ia, ib, ic))
            del left[k]
            for j in (ia, ic):
                m = left.index(j)
                hollow[j] = turn(pts[left[m - 1]], pts[j], pts[left[(m + 1) % len(left)]]) <= 0
            misses = 0
            k = max(k - 1, 0) if len(left) < 24 else k      # keeps the slivers short on long outlines
        else:
            k += 1
            misses += 1
    out.append(tuple(left))
    return np.array(out, np.uint32)


def extrude(points, depth: float = 0.02, bevel: float = 0.0, smooth: float = 0.7):
    """A flat shape cut from board: an outline in x and y (either way round), ``depth`` thick from z = 0 to its face.

    Returns (faces, edge) as two MeshData, so the cut edge can take another colour. ``bevel`` softens the front
    corner; outline corners sharper than ``smooth`` radians stay sharp. The faces' UVs are the outline's box, v down.
    """
    p = np.asarray(points, np.float64).reshape(-1, 2)
    keep = np.abs(p - np.roll(p, 1, axis=0)).max(axis=1) > 1e-9
    p = p[keep]
    n = len(p)
    if n < 3:
        raise ValueError("an outline needs at least three points")
    q = np.roll(p, -1, axis=0)
    if (p[:, 0] * q[:, 1] - q[:, 0] * p[:, 1]).sum() < 0:
        p = p[::-1]
        q = np.roll(p, -1, axis=0)
    e = q - p
    e /= np.maximum(np.sqrt((e * e).sum(axis=1, keepdims=True)), 1e-12)
    out = np.stack([e[:, 1], -e[:, 0]], axis=1)              # each side's outward normal
    before = np.roll(out, 1, axis=0)
    dot = (out * before).sum(axis=1, keepdims=True)
    mid = out + before
    mitre = mid / np.maximum(1.0 + dot, 0.5)                 # moves both sides in by one, held back at sharp points
    tri = triangulate(p)
    lo, size = p.min(axis=0), np.maximum(np.ptp(p, axis=0), 1e-9)
    uv = (p - lo) / size
    uv[:, 1] = 1.0 - uv[:, 1]
    top = p - mitre * bevel
    z = np.zeros((n, 1))
    up = np.tile(np.array([[0.0, 0.0, 1.0]]), (n, 1))
    tan = np.tile(np.array([[1.0, 0.0, 0.0, 1.0]]), (n, 1))
    faces = MeshData(np.concatenate([np.hstack([top, z + depth]), np.hstack([p, z])]), np.concatenate([up, -up]),
                     np.concatenate([uv, uv]), np.concatenate([tri.reshape(-1), tri[:, ::-1].reshape(-1) + n]),
                     np.concatenate([tan, tan]))
    # the cut edge: each side has its own corners, whose normals are shared where the outline bends gently
    round_ = dot > math.cos(smooth)
    vertex = mid / np.maximum(np.sqrt((mid * mid).sum(axis=1, keepdims=True)), 1e-9)
    na, nb = np.where(round_, vertex, out), np.where(np.roll(round_, -1, axis=0), np.roll(vertex, -1, axis=0), out)
    rings = [(p, 0.0, 0.0), (p, depth - bevel, 0.0)] + ([(p, depth - bevel, 1.0), (top, depth, 1.0)] if bevel > 0 else [])
    pos, nor, idx, base = [], [], [], 0
    for r in range(0, len(rings), 2):
        (pa, za, lift), (pb, zb, _l) = rings[r], rings[r + 1]
        quad = [np.hstack([pa, z + za]), np.hstack([np.roll(pa, -1, 0), z + za]),
                np.hstack([np.roll(pb, -1, 0), z + zb]), np.hstack([pb, z + zb])]
        k = 1.0 / math.sqrt(1.0 + lift * lift)
        norms = [np.hstack([m * k, z + lift * k]) for m in (na, nb, nb, na)]
        pos += quad
        nor += norms
        i = np.arange(n)
        a, b, c, d = i + base, i + base + n, i + base + 2 * n, i + base + 3 * n
        idx.append(np.stack([a, b, c, a, c, d], axis=1).reshape(-1))
        base += 4 * n
    nor = np.concatenate(nor)
    side_tan = np.hstack([-nor[:, 1:2], nor[:, 0:1], np.zeros((base, 1)), np.ones((base, 1))])
    side_tan[:, :3] /= np.maximum(np.sqrt((side_tan[:, :3] ** 2).sum(axis=1, keepdims=True)), 1e-9)
    edge = MeshData(np.concatenate(pos), nor, np.zeros((base, 2)), np.concatenate(idx), side_tan)
    return faces, edge


# ---------------------------------------------------------------------------- GPU
class Mesh:
    """A mesh for the GPU: uploaded the first time it is drawn, with a vertex array per shader program.

    Making one uses no OpenGL, so scenery can be built ahead of time on another thread (``ahead.Ahead``).
    """

    def __init__(self, ctx, data: MeshData, name: str = ""):
        self.ctx = ctx
        self.name = name
        self.vbo = self.ibo = None
        self.index_count = len(data.indices)
        self.center, self.radius = data.bounding_sphere()
        self.bounds = data.bounds()
        self._vaos: dict[int, object] = {}
        self._waiting = (data.interleaved(), np.ascontiguousarray(data.indices, np.uint32))

    @property
    def uploaded(self) -> bool:
        return self._waiting is None

    def upload(self) -> None:
        """Send it to the GPU now, if it isn't there yet."""
        if self._waiting is not None:
            vertices, indices = self._waiting
            self.vbo, self.ibo = self.ctx.buffer(vertices.tobytes()), self.ctx.buffer(indices.tobytes())
            self._waiting = None

    def vao(self, prog):
        v = self._vaos.get(id(prog))
        if v is None:
            self.upload()
            used = [name in prog for name in ATTRIBUTES]        # a shadow needs no colour: what a program leaves out is stepped over
            layout = " ".join(part if on else f"{int(part[0]) * 4}x" for part, on in zip(FORMAT.split(), used, strict=True))
            names = [name for name, on in zip(ATTRIBUTES, used, strict=True) if on]
            v = self.ctx.vertex_array(prog, [(self.vbo, layout, *names)], self.ibo, index_element_size=4)
            self._vaos[id(prog)] = v
        return v

    def release(self) -> None:
        for v in self._vaos.values():
            v.release()
        self._vaos.clear()
        self._waiting = None
        for buffer in (self.vbo, self.ibo):
            if buffer is not None:
                buffer.release()
        self.vbo = self.ibo = None


class Moving(Mesh):
    """A mesh that is another one in every frame: a snake, a rope, a flag. ``rewrite`` gives it its new shape, which may have more points
    than the last one, or fewer. It grows when it has to, and never shrinks."""

    def __init__(self, ctx, data: MeshData, name: str = "", room: int = 0):
        super().__init__(ctx, data, name)
        self.room = [max(len(data.positions), int(room)), max(len(data.indices), int(room) * 6)]
        self.index_count = self.room[1]
        self._waiting, self._woven = self._padded(data), data.indices

    def _padded(self, data: MeshData) -> tuple:
        """What is not needed just now are triangles without any size."""
        idx = np.zeros(self.room[1], np.uint32)
        idx[:len(data.indices)] = data.indices
        return data.interleaved(), idx

    def rewrite(self, data: MeshData) -> None:
        lo, hi = self.bounds = data.bounds()
        self.center = (lo + hi) * 0.5
        self.radius = float(np.sqrt(((data.positions - self.center) ** 2).sum(axis=1).max())) if len(data.positions) else 0.0
        if len(data.positions) > self.room[0] or len(data.indices) > self.room[1]:
            self.release()
            self.room = [max(self.room[0], len(data.positions) * 3 // 2), max(self.room[1], len(data.indices) * 3 // 2)]
            self.index_count = self.room[1]
        if self.vbo is None:
            self._waiting, self._woven = self._padded(data), data.indices
            return
        self.vbo.orphan()                                       # (the last frame may still be drawing from it)
        self.vbo.write(data.interleaved().tobytes())
        old, new = (i.__array_interface__["data"] for i in (self._woven, data.indices))
        if old != new or len(self._woven) != len(data.indices):                                 # (the very same array means the same triangles)
            self._woven = data.indices
            self.ibo.orphan()
            self.ibo.write(self._padded(data)[1].tobytes())

    def upload(self) -> None:
        if self._waiting is not None:
            vertices, indices = self._waiting
            self.vbo, self.ibo = self.ctx.buffer(reserve=self.room[0] * STRIDE * 4, dynamic=True), self.ctx.buffer(indices.tobytes(), dynamic=True)
            self.vbo.write(vertices.tobytes())
            self._waiting = None
