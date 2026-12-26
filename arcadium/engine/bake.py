"""Still things in as few draws as possible: whatever is drawn into a ``Baked`` becomes one mesh for each material and tint.

A model made of forty parts costs forty draws in every pass; the same model standing still costs one for each of its materials.
"""

from __future__ import annotations

import numpy as np

from .mesh import Mesh, MeshData, merge


class Baked:
    """Stands in for the renderer while something draws itself once (``Baked(ctx, lambda r: thing.draw(r))``), and then draws all
    of it. The meshes must not have been on the GPU yet: their corners are read from memory."""

    def __init__(self, ctx, paint):
        self.wind = (0.0, 0.0)
        self._parts: dict = {}
        self._data: dict = {}
        paint(self)
        self.rows = [(Mesh(ctx, merge(parts)), mat, tint) for (_id, tint), (mat, parts) in self._parts.items()]
        del self._parts, self._data

    def draw(self, mesh, material, matrix=None, tint=(1.0, 1.0, 1.0, 1.0)) -> None:
        if matrix is not None and abs(np.linalg.det(np.asarray(matrix)[:3, :3])) < 1e-12:
            return                                   # shrunk to nothing
        if id(mesh) not in self._data:
            if mesh.uploaded:
                raise ValueError("a mesh can only be baked before it is first drawn")
            v, idx = mesh._waiting
            self._data[id(mesh)] = mesh, MeshData(v[:, :3], v[:, 3:6], v[:, 6:8], idx, v[:, 8:12])       # the mesh too: its id stays its own
        data = self._data[id(mesh)][1]
        tint = (1.0,) * 4 if tint is None else tuple(round(float(c), 3) for c in tint)
        part = data if matrix is None else data.transformed(matrix)
        self._parts.setdefault((id(material), tint), (material, []))[1].append(part)

    def draw_instanced(self, mesh, material, matrices, tints=None) -> None:
        mats = np.asarray(matrices, np.float32).reshape(-1, 4, 4)
        # plants that differ a little in shade are sorted into a few, so they still share a draw
        shades = [None] * len(mats) if tints is None else np.round(np.asarray(tints) * 5) / 5
        for m, tint in zip(mats, shades, strict=True):
            self.draw(mesh, material, m, tint)

    def put(self, r, matrix=None) -> None:
        for mesh, mat, tint in self.rows:
            r.draw(mesh, mat, matrix, tint)

    def release(self) -> None:
        for mesh, _mat, _tint in self.rows:
            mesh.release()
