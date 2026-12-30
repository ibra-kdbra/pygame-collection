"""What the hotel's upholsterer has made: cushions with buttons drawn into them, piping along their seams, and nails with brass heads.

Everything faces +z, stands on y = 0, and is measured in metres.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh

F32 = np.float32
SOFT = 5.0                                           # how square a cushion is: 2 is a ball, 20 a box


def _on_a_cube(n: int):
    """Points all over a cube from -1 to 1, a grid of ``n`` squares on either side, and the triangles between them."""
    g = np.tan(np.linspace(-1, 1, n + 1) * math.pi / 4)
    v, u = np.meshgrid(g, g, indexing="ij")
    pts, idx = [], []
    a = np.arange(n * (n + 1)).reshape(n, n + 1)[:, :-1].ravel()
    grid = np.stack([a, a + 1, a + n + 2, a, a + n + 2, a + n + 1], axis=1).ravel()
    for axis in range(3):
        for side in (-1, 1):
            p = np.empty((*u.shape, 3))
            p[..., axis], p[..., (axis + 1) % 3], p[..., (axis + 2) % 3] = side, u * side, v
            idx.append(grid + len(pts) * u.size)
            pts.append(p.reshape(-1, 3))
    return np.concatenate(pts), np.concatenate(idx)


def cushion(w: float, h: float, d: float, buttons=(), face: str = "z", deep: float = 0.030, puff: float = 0.0, creases: float = 0.0, seed: int = 0, n: int = 26, soft: float = SOFT) -> mesh.MeshData:
    """A stuffed cushion round the origin. ``buttons``: where on its ``face`` ("z": the front, "y": the top) they hold it down,
    ``deep`` metres each, with a pleat from every one to its neighbours. ``puff``: how far that face swells between its edges.
    ``creases``: how deep the folds are that sitting has left."""
    half = np.array((w, h, d)) / 2
    axis = 1 if face == "y" else 2
    a, b = (0, 2) if face == "y" else (0, 1)
    at = np.array(buttons, float).reshape(-1, 2)
    rng = np.random.default_rng(seed)
    folds = [(rng.uniform(0, math.tau), rng.uniform(18, 46), rng.uniform(0, math.tau), rng.uniform(0.4, 1.0)) for _ in range(5)] if creases else []
    # a pleat runs from each button to those next to it
    pairs = []
    if len(at) > 1:
        far = np.linalg.norm(at[:, None] - at[None], axis=2)
        near = far[far > 1e-6].min() * 1.35
        pairs = [(at[i], at[j]) for i in range(len(at)) for j in range(i + 1, len(at)) if far[i, j] <= near]

    def shape(q):
        """The point of the cushion that lies in the direction ``q``."""
        p = q / (np.abs(q) ** soft).sum(axis=1, keepdims=True) ** (1 / soft)
        out = p * half
        on = np.clip((p[:, axis] - 0.35) / 0.5, 0, 1)                             # how much this is the face
        if not (puff or len(at) or folds):
            return out
        x, y = out[:, a], out[:, b]
        lift = puff * (1 - (x / half[a]) ** 2) * (1 - (y / half[b]) ** 2)
        if len(at):
            r = np.linalg.norm(out[:, None, (a, b)] - at[None], axis=2).min(axis=1)
            lift = lift - deep * np.exp(-(r / 0.034) ** 1.4)
            for one, two in pairs:
                way = two - one
                t = np.clip(((x - one[0]) * way[0] + (y - one[1]) * way[1]) / (way @ way), 0, 1)
                off = np.hypot(x - one[0] - t * way[0], y - one[1] - t * way[1])
                lift = lift - deep * 0.34 * np.exp(-(off / 0.009) ** 1.2)
        for turn, often, start, much in folds:
            wave = np.sin((x * math.cos(turn) + y * math.sin(turn)) * often + start + 1.7 * np.sin(y * 13 + start) + 1.2 * np.sin(x * 17 - start))
            lift = lift - creases * much * np.clip(wave - 0.55, 0, 1)
        out[:, axis] += lift * on
        return out

    q, idx = _on_a_cube(n)
    pos = shape(q)
    # its normals come from the shape itself, so no seam shows where two sides of the cube met
    unit = q / np.linalg.norm(q, axis=1, keepdims=True)
    t1 = np.cross(unit, np.where(np.abs(unit[:, 1:2]) < 0.8, (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)))
    t1 /= np.linalg.norm(t1, axis=1, keepdims=True)
    t2 = np.cross(unit, t1)
    e = 0.012
    nor = np.cross(shape(unit + t1 * e) - shape(unit - t1 * e), shape(unit + t2 * e) - shape(unit - t2 * e))
    nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-12)
    nor *= np.sign((nor * unit).sum(axis=1, keepdims=True))
    side = np.abs(q).argmax(axis=1)
    uv = np.where((side == 0)[:, None], pos[:, (2, 1)], np.where((side == 1)[:, None], pos[:, (0, 2)], pos[:, (0, 1)]))
    return mesh.MeshData(pos.astype(F32), nor.astype(F32), uv.astype(F32), idx)


def _round(w: float, h: float, r: float, n: int = 6) -> np.ndarray:
    """The outline of a rectangle with round corners, once round."""
    pts = []
    for cx, cy, start in ((w / 2 - r, h / 2 - r, 0.0), (r - w / 2, h / 2 - r, 0.5), (r - w / 2, r - h / 2, 1.0), (w / 2 - r, r - h / 2, 1.5)):
        pts += [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in np.linspace(start * math.pi, (start + 0.5) * math.pi, n)]
    return np.array(pts)


def piping(w: float, h: float, r: float = 0.03, thick: float = 0.0055, face: str = "z") -> mesh.MeshData:
    """A cord sewn into a seam: once round a cushion of this size, as seen on its ``face``."""
    p = _round(w, h, r)
    path = np.stack([p[:, 0], p[:, 1], np.zeros(len(p))] if face == "z" else [p[:, 0], np.zeros(len(p)), -p[:, 1]], axis=1)
    return mesh.sweep(path, thick, 6, closed=True)


def nails(points, r: float = 0.0062) -> mesh.MeshData:
    """Upholstery nails: domes of brass, at (x, y, z) each, their heads towards +z."""
    head = mesh.sphere(r, 10, 6).transformed(m3.scale(1, 1, 0.55))
    return mesh.merge([head.transformed(m3.translate(*p)) for p in points])


def buttons_on(w: float, h: float, across: int, rows: int) -> list:
    """Buttons in diamonds: every other row holds one fewer, and stands between those of the last."""
    out = []
    for j in range(rows):
        n = across - j % 2
        y = (j + 0.5) / rows * h - h / 2
        out += [((i - (n - 1) / 2) * w / across, y) for i in range(n)]
    return out


def club_chair(seed: int = 0) -> dict:
    """A club chair in deco steps: its leather or velvet, the piping and buttons, and its brass."""
    put = lambda data, x=0.0, y=0.0, z=0.0, tip=0.0: data.transformed(m3.translate(x, y, z) @ m3.rotate_x(tip))  # noqa: E731
    back = buttons_on(0.50, 0.30, 5, 3)
    cloth = [put(mesh.rounded_box(0.86, 0.17, 0.80, 0.02, 2, 1.0), y=0.135), put(cushion(0.80, 0.34, 0.19, soft=8.0, n=12), y=0.36, z=-0.315),
             put(cushion(0.72, 0.20, 0.17, soft=5.0, n=16, creases=0.004, seed=seed + 1), y=0.575, z=-0.325),
             put(cushion(0.55, 0.19, 0.61, puff=0.030, creases=0.0075, face="y", seed=seed + 2, n=34), y=0.285, z=0.075),
             put(cushion(0.54, 0.34, 0.15, back, deep=0.026, puff=0.022, n=40), y=0.51, z=-0.215, tip=-0.10)]
    cords = [put(piping(0.545, 0.60, 0.05, face="y"), y=0.335, z=0.075), put(piping(0.545, 0.60, 0.05, face="y"), y=0.232, z=0.075),
             put(piping(0.53, 0.335, 0.05), y=0.516, z=-0.155, tip=-0.10)]
    brass = []
    for s in (-1, 1):
        cloth += [put(cushion(0.155, 0.27, 0.78, soft=8.0, n=12), s * 0.355, 0.325), put(cushion(0.150, 0.115, 0.70, soft=4.0, n=18, creases=0.004, face="y", seed=seed + 5 + s), s * 0.355, 0.475, 0.030)]
        cords.append(put(piping(0.150, 0.33, 0.050), s * 0.355, 0.365, 0.385))
        edge = _round(0.112, 0.295, 0.036, 5)
        brass.append(nails([(s * 0.355 + px, 0.363 + py, 0.390) for px, py in _along(edge, 0.021)]))
    tilt = m3.translate(0, 0.51, -0.215) @ m3.rotate_x(-0.10)
    knobs = mesh.merge([mesh.sphere(0.011, 12, 8).transformed(tilt @ m3.translate(px, py, 0.074) @ m3.scale(1, 1, 0.5)) for px, py in back])
    brass += [mesh.box(0.875, 0.012, 0.815).transformed(m3.translate(0, y, 0)) for y in (0.075, 0.115)]
    brass += [mesh.rounded_box(0.06, 0.05, 0.06, 0.005, 1).transformed(m3.translate(x, 0.025, z)) for x in (-0.36, 0.36) for z in (-0.33, 0.33)]
    return {"cloth": mesh.merge(cloth), "cord": mesh.merge([*cords, knobs]), "brass": mesh.merge(brass)}


def _along(path: np.ndarray, step: float) -> np.ndarray:
    """Points ``step`` apart along a closed line."""
    p = np.concatenate([path, path[:1]])
    far = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    t = np.linspace(0, far[-1], max(3, round(far[-1] / step)), endpoint=False)
    return np.stack([np.interp(t, far, p[:, 0]), np.interp(t, far, p[:, 1])], axis=1)


def seat_pad(w: float = 0.54, d: float = 0.50, seed: int = 0) -> tuple:
    """A loose cushion for a garden chair: (its cloth, the piping round it), lying on y = 0."""
    held = [(0.0, 0.0), *((x * w * 0.26, z * d * 0.26) for x in (-1, 1) for z in (-1, 1))]
    pad = cushion(w, 0.095, d, held, face="y", deep=0.020, puff=0.026, creases=0.003, seed=seed, n=30, soft=4.0)
    cord = piping(w - 0.004, d - 0.004, 0.07, 0.0048, face="y").transformed(m3.translate(0, 0.048, 0))
    dots = [mesh.sphere(0.010, 10, 6).transformed(m3.translate(x, 0.087, z) @ m3.scale(1, 0.5, 1)) for x, z in held]
    return pad.transformed(m3.translate(0, 0.048, 0)), mesh.merge([cord, *dots])
