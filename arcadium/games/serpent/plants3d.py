"""What grows in the Glasshouse. Every plant is made of a few kinds of leaves, and a leaf is a strip that bends, with its picture cut out.

Plants stand at the origin with y up. A leaf's picture runs from its tip to its root, which is where the wind takes hold
(``Material.sway``). Light comes through them, so that they are brightest where the sun is behind.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import mesh

F32 = np.float32


def strip(way, up, half, rows: int | None = None, cols: int = 4, fold: float = 0.0, curl: float = 0.0) -> mesh.MeshData:
    """A leaf along ``way`` (N x 3, from its root to its tip) whose upper side faces ``up`` (one direction, or one per point), ``half`` as wide
    (a number, or one per point). ``fold``: how far its two halves are lifted along the middle, ``curl``: how far its edges hang."""
    p = np.asarray(way, np.float64)
    if rows:
        at = np.linspace(0, len(p) - 1, rows + 1)
        p = np.stack([np.interp(at, np.arange(len(p)), p[:, k]) for k in range(3)], axis=1)
    n = len(p)
    d = np.gradient(p, axis=0)
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    up = np.broadcast_to(np.asarray(up, np.float64), (n, 3))
    side = np.cross(d, up)
    side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-9)
    top = np.cross(side, d)
    half = np.broadcast_to(np.asarray(half, np.float64), (n,))
    x = np.linspace(-1, 1, cols + 1)
    lift = fold * np.abs(x) - curl * x * x
    pos = p[:, None] + side[:, None] * (x[None, :] * half[:, None])[..., None] + top[:, None] * (lift[None, :] * half[:, None])[..., None]
    slope = fold * np.sign(x) - 2 * curl * x
    nor = top[:, None] - side[:, None] * slope[None, :, None]
    nor = nor / np.linalg.norm(nor, axis=2, keepdims=True)
    uv = np.empty((n, cols + 1, 2))
    uv[..., 0], uv[..., 1] = (x + 1) / 2, np.linspace(1, 0, n)[:, None]
    tan = np.concatenate([np.repeat(side[:, None], cols + 1, 1), np.ones((n, cols + 1, 1))], axis=2)
    return mesh.MeshData(pos.reshape(-1, 3), nor.reshape(-1, 3), uv.reshape(-1, 2), mesh._grid_indices(n - 1, cols).reshape(-1), tan.reshape(-1, 4))


def bow(root, turn: float, rise: float, long: float, droop: float, n: int = 9) -> np.ndarray:
    """The way of a leaf that springs from ``root`` towards ``turn`` (radians round y), at ``rise`` radians from level, and hangs over by ``droop``
    radians along its length."""
    a = rise - droop * np.linspace(0, 1, n) ** 1.3
    step = long / (n - 1)
    run = np.concatenate([[0], np.cumsum(np.cos((a[1:] + a[:-1]) / 2) * step)])
    high = np.concatenate([[0], np.cumsum(np.sin((a[1:] + a[:-1]) / 2) * step)])
    return np.stack([root[0] + math.sin(turn) * run, root[1] + high, root[2] + math.cos(turn) * run], axis=1)


def _joined(parts: dict) -> dict:
    return {k: mesh.merge(v) for k, v in parts.items() if v}


def monstera(seed: int, leaves: int = 9, size: float = 0.42, high: float = 0.55) -> dict:
    """Big leaves on long stalks, that all turn to the light."""
    rng = np.random.default_rng(seed)
    out: dict = {"monstera": [], "stalk": []}
    for i in range(leaves):
        turn = i * 2.399 + rng.uniform(-0.3, 0.3)
        out_ = (0.25 + 0.75 * (i / leaves) ** 0.7) * high * rng.uniform(0.75, 1.1)
        top = high * rng.uniform(0.75, 1.15) * (1.15 - 0.7 * i / leaves)
        end = np.array((math.sin(turn) * out_, top, math.cos(turn) * out_))
        stalk = np.array([(0, 0, 0), end * (0.35, 0.65, 0.35), end * (0.80, 1.0, 0.80), end])
        t = np.linspace(0, 1, 8)[:, None]
        way = (1 - t) ** 3 * stalk[0] + 3 * (1 - t) ** 2 * t * stalk[1] + 3 * (1 - t) * t * t * stalk[2] + t ** 3 * stalk[3]
        out["stalk"].append(mesh.sweep(way, np.linspace(0.013, 0.008, 8), 5, caps=False))
        s = size * rng.uniform(0.75, 1.15)
        blade = bow(end - np.array((math.sin(turn), 0, math.cos(turn))) * s * 0.10, turn, rng.uniform(-0.1, 0.35), s, rng.uniform(0.5, 1.0), 8)
        out["monstera"].append(strip(blade, (0, 1, 0.12), s * 0.50, cols=6, fold=0.10, curl=0.22))
    return _joined(out)


def banana(seed: int, leaves: int = 8, size: float = 1.0) -> dict:
    """A bundle of paddles that open out like a fountain."""
    rng = np.random.default_rng(seed)
    out: dict = {"banana": [], "stalk": []}
    for i in range(leaves):
        turn = i * 2.399 + rng.uniform(-0.35, 0.35)
        rise = 1.35 - 0.75 * (i / leaves) + rng.uniform(-0.1, 0.1)
        s = size * rng.uniform(0.8, 1.1)
        foot = np.array((0.0, 0.22 * size, 0.0))
        neck = bow(foot, turn, rise, 0.30 * s, 0.1, 5)
        out["stalk"].append(mesh.sweep(neck, 0.018 * size, 6, caps=False))
        way = bow(neck[-1], turn, rise - 0.1, 0.85 * s, 1.0 + 0.5 * rng.random(), 11)
        out["banana"].append(strip(way, (0, 1, 0), s * 0.155, cols=6, fold=0.20, curl=0.12))
    out["stalk"].append(mesh.tube([(0, 0.07 * size, 0.07 * size), (0.14 * size, 0.055 * size, 0.055 * size), (0.30 * size, 0.030 * size, 0.030 * size)], 12))
    return _joined(out)


def fern(seed: int, leaves: int = 15, size: float = 0.55) -> dict:
    """A nest of fronds."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(leaves):
        turn = i * 2.399 + rng.uniform(-0.2, 0.2)
        ring = i / leaves
        s = size * rng.uniform(0.75, 1.1)
        way = bow((0, 0.02, 0), turn, 1.30 - 0.85 * ring + rng.uniform(-0.1, 0.1), s, 1.05 + 0.4 * rng.random(), 9)
        out.append(strip(way, (0, 1, 0), s * 0.17, cols=2, fold=0.14))
    return {"fern": mesh.merge(out)}


def striped(seed: int, leaves: int = 13, size: float = 0.30, kind: str = "striped") -> dict:
    """Low, with oval leaves that lie over each other."""
    rng = np.random.default_rng(seed)
    out: dict = {kind: [], "stalk": []}
    for i in range(leaves):
        turn = i * 2.399 + rng.uniform(-0.3, 0.3)
        ring = i / leaves
        s = size * rng.uniform(0.8, 1.15)
        neck = bow((0, 0, 0), turn, 1.35 - 0.7 * ring, s * (0.55 + 0.35 * ring), 0.35, 5)
        out["stalk"].append(mesh.sweep(neck, 0.006, 4, caps=False))
        way = bow(neck[-1], turn, 0.75 - 0.6 * ring, s, 0.75, 7)
        out[kind].append(strip(way, (0, 1, 0), s * 0.31, cols=4, fold=0.16, curl=0.10))
    return _joined(out)


def frond(long: float = 1.3, pairs: int = 26, seed: int = 0, droop: float = 1.2, rise: float = 0.7) -> dict:
    """One feather of a palm, that springs from the origin along z."""
    rng = np.random.default_rng(seed)
    way = bow((0, 0, 0), 0.0, rise, long, droop, 24)
    d = np.gradient(way, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    blades = []
    for i in range(pairs):
        t = 0.16 + 0.82 * i / (pairs - 1)
        k = t * (len(way) - 1)
        at = np.array([np.interp(k, np.arange(len(way)), way[:, j]) for j in range(3)])
        along = np.array([np.interp(k, np.arange(len(way)), d[:, j]) for j in range(3)])
        s = long * 0.34 * (math.sin(math.pi * (0.10 + 0.86 * t)) ** 0.7) * rng.uniform(0.9, 1.08)
        for side in (-1, 1):
            out_ = np.array((side * 1.0, 0.0, 0.0)) + along * (0.45 + 0.9 * t) + np.array((0.0, 0.32 * (1 - t), 0.0))
            out_ /= np.linalg.norm(out_)
            u = np.linspace(0, 1, 5)[:, None]
            tip = at + out_ * s * u + np.array((0.0, -0.42 * s, 0.0)) * u ** 2
            normal = np.cross(along, np.array((side * 1.0, 0, 0)))
            blades.append(strip(tip, normal * -side, 0.020 * (long / 1.3) + 0.004, cols=2, fold=0.45))
    rib = mesh.sweep(way, np.linspace(0.014, 0.003, len(way)) * long / 1.3, 5, caps=False)
    return {"blade": mesh.merge(blades), "stalk": rib}


def flower(seed: int, size: float = 0.13) -> dict:
    """Five petals round a long yellow stamen, facing up."""
    rng = np.random.default_rng(seed)
    petals = []
    for i in range(5):
        turn = math.tau * i / 5 + rng.uniform(-0.08, 0.08)
        way = bow((0, 0, 0), turn, 0.85, size, 1.15, 7)
        petals.append(strip(way, (0, 1, 0), size * 0.42, cols=4, fold=0.10, curl=-0.10))
    mast = [(0, 0, 0), (0.004, size * 0.45, 0.004), (0.014, size * 0.85, 0.010)]
    dust = [mesh.sphere(size * 0.045, 6, 4).transformed(_moved(np.array(mast[-1]) + rng.normal(size=3) * size * 0.05)) for _ in range(9)]
    return {"petal": mesh.merge(petals), "stamen": mesh.merge([mesh.sweep(np.array(mast), 0.004, 5), *dust])}


def _moved(p) -> np.ndarray:
    m = np.eye(4, dtype=F32)
    m[:3, 3] = p
    return m
