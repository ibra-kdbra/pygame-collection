"""Posing things built from parts: figures, limbs, ropes and rods.

A ``Figure`` keeps the meshes a model is made of. Its ``pose`` (in each game) returns pieces as (mesh, material,
matrix, tint) ready for ``Renderer3D.draw``. Without a GL context the parts are plain ``MeshData``, so tests can
measure a pose. The arithmetic is plain Python because every limb of every figure goes through it each frame.
"""

from __future__ import annotations

import math

import numpy as np

from . import mesh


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


def limb(a, b, l1: float, l2: float, pole) -> np.ndarray:
    """The elbow (or knee) of a two-bone limb from ``a`` reaching for ``b``, bending towards ``pole``."""
    ax, ay, az = float(a[0]), float(a[1]), float(a[2])
    x, y, z = float(b[0]) - ax, float(b[1]) - ay, float(b[2]) - az
    d = math.sqrt(x * x + y * y + z * z)
    k = max(d, 1e-6)
    x, y, z = x / k, y / k, z / k
    d = min(d, l1 + l2 - 1e-4)
    along = (l1 * l1 - l2 * l2 + d * d) / (2 * max(d, 1e-6))
    px, py, pz = float(pole[0]), float(pole[1]), float(pole[2])
    k = px * x + py * y + pz * z
    px, py, pz = px - x * k, py - y * k, pz - z * k
    n = math.sqrt(px * px + py * py + pz * pz)
    px, py, pz = (px / n, py / n, pz / n) if n > 1e-6 else (0.0, 0.0, 1.0)
    out = math.sqrt(max(0.0, l1 * l1 - along * along))
    return np.array([ax + x * along + px * out, ay + y * along + py * out, az + z * along + pz * out])


def between(a, b, length: float | None = None) -> np.ndarray:
    """The matrix that lays a piece built from y = 0 to y = ``length`` between two points (as it is, or stretched
    to reach when ``length`` is given)."""
    x, y, z = float(b[0]) - float(a[0]), float(b[1]) - float(a[1]), float(b[2]) - float(a[2])
    n = max(math.sqrt(x * x + y * y + z * z), 1e-6)
    m = lay(a, (x / n, y / n, z / n))
    if length is not None:
        m[:, 1] *= n / length
    return m


def drape(top, hem, height: float, arc=(0.0, math.tau), folds: int = 9, depth: float = 0.08, rows: int = 10,
          sides: int = 48, flare: float = 1.6, wave: float = 0.0) -> mesh.MeshData:
    """Hanging cloth from radii ``top`` (x, z) at y = 0 down to ``hem`` at y = -``height``, pleated more the lower
    it falls. ``arc`` leaves it open (a coat's front); ``wave`` lifts the hem in scallops. UV v runs 0 (top) to 1."""
    pos, uv, idx = [], [], []
    closed = arc[1] - arc[0] >= math.tau - 1e-6
    for j in range(rows + 1):
        v = j / rows
        k = v ** flare
        for i in range(sides + 1):
            u = i / sides
            a = arc[0] + (arc[1] - arc[0]) * u
            fold = 1.0 + depth * k * math.cos(a * folds)
            rx = (top[0] + (hem[0] - top[0]) * k) * fold
            rz = (top[1] + (hem[1] - top[1]) * k) * fold
            y = -height * v + wave * k * math.cos(a * folds)
            pos.append((rx * math.cos(a), y, -rz * math.sin(a)))
            uv.append((u, 0.004 + 0.988 * v))              # off the very edge, where the hem texture wraps
    n = sides + 1
    for j in range(rows):
        for i in range(sides):
            a, b, c, d = j * n + i, j * n + i + 1, (j + 1) * n + i, (j + 1) * n + i + 1
            idx += [a, c, b, b, c, d]
    data = mesh.MeshData(pos, None, uv, idx)
    if closed:                                              # the seam's two columns share a normal
        nrm = data.normals.reshape(rows + 1, n, 3)
        s = nrm[:, 0] + nrm[:, -1]
        s /= np.maximum(np.linalg.norm(s, axis=1, keepdims=True), 1e-9)
        nrm[:, 0] = nrm[:, -1] = s
        data = mesh.MeshData(data.positions, nrm.reshape(-1, 3), data.uvs, data.indices)
    return data


class Figure:
    """Shared bookkeeping: pieces are GPU meshes with a context, plain data without."""

    def __init__(self, ctx=None):
        self.ctx = ctx
        self.pieces: list = []

    def mk(self, data):
        part = mesh.Mesh(self.ctx, data) if self.ctx is not None else data
        self.pieces.append(part)
        return part

    def tube(self, profile, sides: int = 10, turn: float = 0.0, caps: bool = True):
        return self.mk(mesh.tube(profile, sides, caps, turn))

    def ball(self, r: float = 1.0, seg: int = 16, rings: int = 10):
        return self.mk(mesh.sphere(r, seg, rings))

    def release(self) -> None:
        if self.ctx is not None:
            for p in self.pieces:
                p.release()
        self.pieces = []
