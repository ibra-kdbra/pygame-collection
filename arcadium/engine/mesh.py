"""Meshes: vertex data on the CPU (``MeshData``), built-in shapes, and GPU meshes.

Every vertex has a position, a normal, a texture coordinate and a tangent
(xyz plus handedness in w) so normal maps work on any mesh. The size of w is a
shade baked into the vertex (1 by default, see ``MeshData.shaded``). Indices are
32-bit. Shapes are centred on the origin, sized in metres, with UVs laid out
for tiling textures.
"""

from __future__ import annotations

import math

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


def flat_normals(positions, indices) -> np.ndarray:
    """Area-weighted vertex normals from the triangles."""
    p = np.asarray(positions, F32)
    tri = np.asarray(indices, np.int64).reshape(-1, 3)
    n = np.zeros_like(p)
    if len(tri):
        fn = np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]])
        for k in range(3):
            np.add.at(n, tri[:, k], fn)
    length = np.linalg.norm(n, axis=1, keepdims=True)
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
        for k in range(3):
            np.add.at(t_acc, tri[:, k], t)
            np.add.at(b_acc, tri[:, k], b)
    # Gram-Schmidt against the normal; fall back to any perpendicular where UVs give nothing
    t = t_acc - n * (n * t_acc).sum(axis=1, keepdims=True)
    length = np.linalg.norm(t, axis=1, keepdims=True)
    fallback = np.cross(n, np.where(np.abs(n[:, 1:2]) < 0.9, [[0.0, 1.0, 0.0]], [[1.0, 0.0, 0.0]]))
    fallback /= np.maximum(np.linalg.norm(fallback, axis=1, keepdims=True), 1e-12)
    t = np.where(length > 1e-9, t / np.maximum(length, 1e-12), fallback)
    # glTF convention: bitangent = cross(normal, tangent) * w points to the top of the image
    # (decreasing v, as the UV origin is top-left), where normal maps keep +Y (green up)
    w = np.where((np.cross(n, t) * b_acc).sum(axis=1) > 0.0, -1.0, 1.0)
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


def box(width: float = 1.0, height: float = 1.0, depth: float = 1.0, uv_scale: float | None = None) -> MeshData:
    """A box with flat faces. UVs run 0..1 per face, or ``uv_scale`` per metre."""
    hw, hh, hd = width / 2, height / 2, depth / 2
    faces = [  # normal, u axis, v axis, half sizes along (n, u, v)
        ((1, 0, 0), (0, 0, -1), (0, -1, 0), (hw, hd, hh)),
        ((-1, 0, 0), (0, 0, 1), (0, -1, 0), (hw, hd, hh)),
        ((0, 1, 0), (1, 0, 0), (0, 0, 1), (hh, hw, hd)),
        ((0, -1, 0), (1, 0, 0), (0, 0, -1), (hh, hw, hd)),
        ((0, 0, 1), (1, 0, 0), (0, -1, 0), (hd, hw, hh)),
        ((0, 0, -1), (-1, 0, 0), (0, -1, 0), (hd, hw, hh)),
    ]
    pos, nor, uv, idx = [], [], [], []
    for f, (n, u, v, (dn, du, dv)) in enumerate(faces):
        n, u, v = np.array(n, F32), np.array(u, F32), np.array(v, F32)
        for cu, cv in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            pos.append(n * dn + u * du * cu + v * dv * cv)
            nor.append(n)
            if uv_scale is None:
                uv.append(((cu + 1) / 2, (cv + 1) / 2))
            else:
                uv.append(((cu + 1) * du * uv_scale, (cv + 1) * dv * uv_scale))
        b = f * 4
        idx += [b, b + 2, b + 1, b + 1, b + 2, b + 3]
    return MeshData(np.array(pos), np.array(nor), np.array(uv), np.array(idx, np.uint32))


def sphere(radius: float = 0.5, segments: int = 48, rings: int = 24) -> MeshData:
    """A UV sphere."""
    seg, rng = max(3, segments), max(2, rings)
    pos, nor, uv = [], [], []
    for j in range(rng + 1):
        v = j / rng
        th = v * math.pi
        for i in range(seg + 1):
            u = i / seg
            ph = u * math.tau
            n = (math.sin(th) * math.cos(ph), math.cos(th), -math.sin(th) * math.sin(ph))
            nor.append(n)
            pos.append(tuple(c * radius for c in n))
            uv.append((u, v))
    idx = []
    for j in range(rng):
        for i in range(seg):
            a = j * (seg + 1) + i
            b, c, d = a + 1, a + seg + 1, a + seg + 2
            if j:
                idx += [a, c, b]
            if j < rng - 1:
                idx += [b, c, d]
    return MeshData(np.array(pos), np.array(nor), np.array(uv), np.array(idx, np.uint32))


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
    pos, nor, uv = [], [], []
    for j in range(segments + 1):
        u = j / segments * math.tau
        cu, su = math.cos(u), -math.sin(u)
        for i in range(sides + 1):
            v = i / sides * math.tau
            cv, sv = math.cos(v), math.sin(v)
            n = (cv * cu, sv, cv * su)
            nor.append(n)
            pos.append(((radius + tube * cv) * cu, tube * sv, (radius + tube * cv) * su))
            uv.append((j / segments * 4.0, i / sides))
    idx = []
    for j in range(segments):
        for i in range(sides):
            a = j * (sides + 1) + i
            b, c, d = a + sides + 1, a + 1, a + sides + 2
            idx += [a, b, c, c, b, d]
    return MeshData(np.array(pos), np.array(nor), np.array(uv), np.array(idx, np.uint32))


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
    pos = np.concatenate([np.concatenate([r, r[:1]]) for r in rings])       # seam column for the UVs
    m = n + 1
    uv = []
    for j, r in enumerate(rings):
        closed = np.concatenate([r, r[:1]])
        seg = np.linalg.norm(np.diff(closed, axis=0), axis=1)
        u = np.concatenate([[0.0], np.cumsum(seg)]) / max(float(seg.sum()), 1e-9) * u_repeat
        v = np.full(m, j / (len(rings) - 1))
        uv.append(np.stack([u, v], axis=1))
    idx = []
    for j in range(len(rings) - 1):
        for i in range(n):
            a = j * m + i
            b, c, d = a + 1, a + m, a + m + 1
            idx += [a, b, c, b, d, c]
    body = MeshData(pos, None, np.concatenate(uv), np.array(idx, np.uint32))
    parts = [body]
    if caps:
        for ring, flip in ((rings[0], True), (rings[-1], False)):
            centre = ring.mean(axis=0)
            cp = np.concatenate([centre[None], ring])
            ci = []
            for i in range(n):
                a, b = 1 + i, 1 + (i + 1) % n
                ci += [0, b, a] if flip else [0, a, b]
            cap = MeshData(cp, None, np.zeros((n + 1, 2), F32), np.array(ci, np.uint32))
            # flat caps: one normal for the whole face
            fn = cap.normals[0] if len(cap.normals) else np.zeros(3, F32)
            cap = MeshData(cp, np.tile(fn, (n + 1, 1)), cap.uvs, cap.indices)
            parts.append(cap)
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


# ---------------------------------------------------------------------------- GPU
class Mesh:
    """A mesh uploaded to the GPU. Vertex arrays are made per shader program on first use."""

    def __init__(self, ctx, data: MeshData, name: str = ""):
        self.ctx = ctx
        self.name = name
        self.vbo = ctx.buffer(data.interleaved().tobytes())
        self.ibo = ctx.buffer(np.ascontiguousarray(data.indices, np.uint32).tobytes())
        self.index_count = len(data.indices)
        self.center, self.radius = data.bounding_sphere()
        self.bounds = data.bounds()
        self._vaos: dict[int, object] = {}

    def vao(self, prog):
        v = self._vaos.get(id(prog))
        if v is None:
            v = self.ctx.vertex_array(prog, [(self.vbo, FORMAT, *ATTRIBUTES)], self.ibo, index_element_size=4,
                                      skip_errors=True)
            self._vaos[id(prog)] = v
        return v

    def release(self) -> None:
        for v in self._vaos.values():
            v.release()
        self._vaos.clear()
        self.vbo.release()
        self.ibo.release()
