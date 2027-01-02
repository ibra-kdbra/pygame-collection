"""The serpent: one body along the way it has come, a head that looks about, and a tongue.

The rules know a row of cells. What is seen is a curve through them: it cuts every corner a little, winds from side to side as it goes,
and lies where the head has been, so that the body follows the head and never slides over the floor. Every scale has one colour, and
the pattern on its back is made of whole ones, as it is on a real one.
"""

from __future__ import annotations

import functools
import math

import numpy as np

from ...engine import mesh
from ...engine import math3d as m3
from ...engine.material import Material
from . import art3d
from .art3d import CELL
from .layouts import COLS, ROWS

F32 = np.float32
SIDES = 18                                           # points round the body, and rings to a cell along it
RINGS = 8
THICK = 0.098                                        # half as thick as it is, in metres
SPAN = 0.50                                          # metres of it to a repeat of its pattern
WIND, WAVE = 0.075, 3.4                              # how far it winds to either side, and how long one bend is, in cells
NECK, TAIL = 1.5, 3.4                                # cells that it gets thicker over, and thinner
BEHIND = 0.34                                        # cells from the middle of the head to where the body begins
TIP = 0.30                                           # and from the middle of its last cell to the tip of its tail
ROUND = 0.95                                         # how round its corners are: over how many cells before and after them
_OFF = np.linspace(-1.0, 1.0, 17)
_MUCH = (1.0 + np.cos(math.pi * _OFF * 0.9)) / (1.0 + np.cos(math.pi * _OFF * 0.9)).sum()


# ---------------------------------------------------------------------------- the way it lies
def spine(cells, u, begin: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """A smooth curve along the middles of ``cells`` (N x 2, one step apart) at ``u`` cells from the first of them: the points, and which way
    it runs there (towards the tail).

    Its head is ``begin`` cells along, exactly on the straight way from cell to cell, where the rules have it. Behind it the corners get
    rounder with the distance, up to ``ROUND``. So a turn never makes anything jump, and nothing has to know what comes next."""
    p = np.asarray(cells, np.float64)
    p = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2], 3 * p[-1] - 2 * p[-2]]])          # (straight on beyond both ends)
    u = np.asarray(u, np.float64)
    s = np.clip(u[:, None] + np.clip(u - begin, 0.0, ROUND)[:, None] * _OFF + 1.0, 0.0, len(p) - 1.001)
    i = s.astype(int)
    leg = np.diff(p, axis=0)[i]
    at = ((p[i] + leg * (s - i)[..., None]) * _MUCH[:, None]).sum(axis=1)
    way = (leg * _MUCH[:, None]).sum(axis=1)
    return at, way / np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)


def lying(row, left, k: float, goes: bool = True) -> tuple[np.ndarray, float, float]:
    """How the rules' serpent lies, between two of its steps: (the cells of its way, where along that its head is, and the tip of its tail).
    ``row``: its cells from the head on, and ``left``: those that its tail has left, the last one first. Three of them are enough, and if they are
    missing its tail is only a little straighter. ``k``: how much of the step is done, and ``goes``: whether its tail moves in it (not while it grows).
    Where the floor has no edge the way goes on beyond it, instead of coming in again on the other side."""
    way = np.array([*row, *left][:len(row) + 3], np.float64)
    size = np.array((COLS, ROWS), np.float64)
    step = np.diff(way, axis=0)
    way[1:] = way[0] + np.cumsum(step - size * np.round(step / size), axis=0)
    return way, 1.0 - k, len(row) - 1 + (1.0 - k if goes else 0.0) + TIP


def girth(d, long: float) -> np.ndarray:
    """How thick it is ``d`` cells behind the head, as a share of its thickest, when it is ``long`` cells long."""
    k = min(1.0, long / 7.0)
    neck = np.clip(d / (NECK * k + 0.4), 0, 1)
    tail = np.clip((long - d) / (TAIL * k + 0.6), 0, 1)
    return (0.66 + 0.34 * neck * neck * (3 - 2 * neck)) * (0.04 + 0.96 * tail ** 0.72)


def body(cells, begin: float, end: float, head: float = 0.0, steps: float = 0.0, lift=None, lumps=(), wind: float = WIND, rattle=(0.0, 0.0), rings: bool = False):
    """Its skin, from ``begin`` to ``end`` cells along the way it lies, when its head is ``head`` cells along. ``steps``: how far it has come in all, so that its bends stay where
    they are on the floor. ``lift``: metres that it is raised by, a function of how far along that is. ``lumps``: (how far behind the head,
    how big) for what it has just swallowed. ``rattle``: how far the end of its tail shakes, in cells, and where in the shake it is. ``rings``: it comes
    together with the places on the floor (M x 2 cells) that its rings of points are over, if it didn't wind."""
    n = max(4, int(math.ceil((end - begin) * RINGS)) + 1)
    u = np.unique(np.concatenate([[begin, end], np.arange(math.ceil(begin * RINGS), math.floor(end * RINGS) + 1) / RINGS]))
    if len(u) < 4:
        u = np.linspace(begin, end, n)
    at, way = spine(cells, u, head)
    line, d = at, u - begin
    side = np.stack([-way[:, 1], way[:, 0]], axis=1)
    calm = np.clip(d / 1.6, 0, 1) * np.clip((end - u) / 0.5, 0, 1)
    phase = math.tau * (steps - u) / WAVE
    at = at + side * (wind * calm * np.sin(phase))[:, None]
    if rattle[0]:
        at = at + side * (rattle[0] * np.clip(1.0 - (end - u) / 1.7, 0, 1) ** 1.6 * np.sin(rattle[1] + (end - u) * 2.2))[:, None]
    # (its bends turn it a little as well)
    way = way - side * (wind * calm * np.cos(phase) * math.tau / WAVE)[:, None]
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    side = np.stack([-way[:, 1], way[:, 0]], axis=1)
    r = THICK * girth(d, end - begin)
    for where, big in lumps:
        r = r * (1.0 + big * np.exp(-((d - where) / 0.42) ** 2))
    if begin > head + BEHIND + 0.01:                 # its head is gone: it ends in a round stump there, for as long as there is any of it
        r = r * np.sqrt(np.clip(d / 0.5, 0.0, 1.0) * (2.0 - np.clip(d / 0.5, 0.0, 1.0)))
    y = r * 0.84 + (0.0 if lift is None else np.asarray(lift(u), np.float64))
    slope = np.gradient(r, u * CELL)
    a = np.linspace(-math.pi / 2, 1.5 * math.pi, SIDES + 1)                  # (from the middle of its belly, once round)
    ca, sa = np.cos(a), np.sin(a)
    flat = np.maximum(sa, -0.84)                                             # it lies on the floor
    m = len(u)
    pos = np.empty((m, SIDES + 1, 3))
    pos[..., 0] = at[:, :1] * 0 + (at[:, 0:1] + 0.5) * CELL - art3d.WIDE + side[:, 0:1] * r[:, None] * ca * 1.04
    pos[..., 2] = (at[:, 1:2] + 0.5) * CELL - art3d.DEEP + side[:, 1:2] * r[:, None] * ca * 1.04
    pos[..., 1] = y[:, None] + r[:, None] * flat
    nor = np.empty_like(pos)
    nor[..., 0] = side[:, 0:1] * ca - way[:, 0:1] * slope[:, None]
    nor[..., 2] = side[:, 1:2] * ca - way[:, 1:2] * slope[:, None]
    nor[..., 1] = sa
    nor /= np.linalg.norm(nor, axis=2, keepdims=True)
    tan = np.empty((m, SIDES + 1, 4))
    tan[..., 0], tan[..., 1], tan[..., 2], tan[..., 3] = -side[:, 0:1] * sa, ca, -side[:, 1:2] * sa, 1.0
    uv = np.empty((m, SIDES + 1, 2))
    uv[..., 0] = np.linspace(0, 1, SIDES + 1)
    uv[..., 1] = (d * CELL / SPAN)[:, None]
    out = mesh.MeshData(pos.reshape(-1, 3), nor.reshape(-1, 3), uv.reshape(-1, 2), _weave(m), tan.reshape(-1, 4))
    return (out, line) if rings else out


@functools.lru_cache(maxsize=32)
def _weave(m: int) -> np.ndarray:
    """How the points of ``m`` rings make a skin: the same for every serpent that is as long."""
    return np.ascontiguousarray(mesh._grid_indices(m - 1, SIDES)[:, [0, 2, 1, 3, 5, 4]].reshape(-1), np.uint32)


def moved(skin: mesh.MeshData, rings, shift, dive, some: slice = slice(None)) -> mesh.MeshData:
    """The same skin, or ``some`` of its rings, so many cells further on, and as high as ``dive`` says for the places where its ``rings`` are then."""
    n = len(rings)
    pos = np.asarray(skin.positions).reshape(n, -1, 3)[some] + np.array((shift[0] * CELL, 0.0, shift[1] * CELL), np.float32)
    pos[..., 1] += dive(rings[some] + shift)[:, None]
    nor, uv, tan = (np.asarray(v).reshape(n, SIDES + 1, -1)[some].reshape(-1, v.shape[1]) for v in (skin.normals, skin.uvs, skin.tangents))
    return mesh.MeshData(pos.reshape(-1, 3), nor, uv, _weave(len(pos)), tan)


def seen(at) -> np.ndarray:
    """Which of these places (N x 2 cells) are on the floor, or so near to it that what dives there can still be seen."""
    return (np.abs(at[:, 0] - (COLS - 1) / 2) < COLS / 2 + UNSEEN) & (np.abs(at[:, 1] - (ROWS - 1) / 2) < ROWS / 2 + UNSEEN)


def runs(there) -> list[slice]:
    """Where ``there`` is true, as pieces of at least two beside each other."""
    edge = np.flatnonzero(np.diff(np.concatenate([[False], there, [False]]).astype(np.int8)))
    return [slice(a, b) for a, b in zip(edge[::2], edge[1::2], strict=True) if b - a > 1]


def sleeve(skin: mesh.MeshData, middle: float, wide: float = 1.9, thick: float = 0.0025) -> mesh.MeshData | None:
    """Something that lies close around it, ``wide`` cells to both sides of a place ``middle`` cells behind its neck, with its picture once along it. None if there is nothing of it there."""
    row = SIDES + 1
    d = skin.uvs[::row, 1] * (SPAN / CELL)
    a, b = np.searchsorted(d, (middle - wide, middle + wide))
    if b - a < 3:
        return None
    part = slice(a * row, b * row)
    uv = skin.uvs[part].copy()
    uv[:, 1] = np.repeat((d[a:b] - middle) / (2 * wide) + 0.5, row)
    idx = mesh._grid_indices(b - a - 1, SIDES)[:, [0, 2, 1, 3, 5, 4]]
    return mesh.MeshData(skin.positions[part] + skin.normals[part] * thick, skin.normals[part], uv, idx.reshape(-1), skin.tangents[part])


# ---------------------------------------------------------------------------- its head
# from the neck to the nose: (how far ahead of the middle, half as wide, its top, its bottom), in cells
UNSEEN = 1.8                                         # cells beyond the edge where nothing can be seen of what has dived
BIG = 1.16                                           # it is a little bigger than it would be: this is where one looks
SKULL = ((-0.48, 0.236, 0.440, 0.010), (-0.32, 0.262, 0.455, 0.010), (-0.16, 0.335, 0.485, 0.012), (0.00, 0.392, 0.500, 0.020), (0.14, 0.392, 0.492, 0.030), (0.28, 0.350, 0.452, 0.045),
         (0.40, 0.296, 0.400, 0.060), (0.51, 0.236, 0.345, 0.075), (0.60, 0.170, 0.290, 0.092), (0.655, 0.096, 0.245, 0.120), (0.672, 0.020, 0.205, 0.165))
EYE = (0.285, 0.420, 0.170, 0.108)                   # beside, above and ahead of the middle, and how big, in cells
MOUTH = 0.185                                        # how high its mouth is


def skull(sides: int = 32) -> mesh.MeshData:
    """Its head, looking along z, in metres. The picture on it goes once round from under the chin, and from the neck to the nose."""
    z, w, top, low = (np.interp(np.linspace(0, 1, 34), np.linspace(0, 1, len(SKULL)), c) for c in np.array(SKULL).T)
    soft = np.array((1, 2, 3, 2, 1)) / 9.0
    w, top, low = (np.convolve(np.pad(v, 2, mode="edge"), soft, mode="valid") for v in (w, top, low))
    a = np.linspace(-math.pi / 2, 1.5 * math.pi, sides + 1)
    c, s = np.cos(a), np.sin(a)
    mid = np.minimum(np.full_like(z, MOUTH + 0.02), (top + low) / 2)
    pos = np.empty((len(z), sides + 1, 3))
    pos[..., 0] = w[:, None] * np.sign(c) * np.abs(c) ** 0.86
    pos[..., 1] = mid[:, None] + np.where(s > 0, (top - mid)[:, None] * np.abs(s) ** 0.92, -(mid - low)[:, None] * np.abs(s) ** 0.80)
    pos[..., 2] = z[:, None]
    # brows: a ridge over each eye
    for side in (-1, 1):
        far = ((pos[..., 0] - side * EYE[0] * 0.80) / 0.075) ** 2 + ((pos[..., 1] - 0.485) / 0.075) ** 2 + ((pos[..., 2] - EYE[2]) / 0.17) ** 2
        lump = np.exp(-far)
        pos[..., 0] += side * 0.030 * lump
        pos[..., 1] += 0.040 * lump
    uv = np.empty((len(z), sides + 1, 2))
    uv[..., 0], uv[..., 1] = np.linspace(0, 1, sides + 1), ((z - z[0]) / (z[-1] - z[0]))[:, None]
    idx = mesh._grid_indices(len(z) - 1, sides).reshape(-1)
    out = mesh.MeshData(pos.reshape(-1, 3) * CELL, None, uv.reshape(-1, 2), idx)
    n = out.normals.reshape(len(z), sides + 1, 3)
    n[:, 0] = n[:, -1] = (n[:, 0] + n[:, -1]) / 2                            # (no seam under its chin)
    return mesh.MeshData(out.positions, n / np.linalg.norm(n, axis=2, keepdims=True), out.uvs, idx)


HINGE = (MOUTH, -0.10)                               # how high the joint of its jaws is, and how far ahead of the middle, in cells
GAPE = (0.50, 0.20)                                  # how far the upper one goes up and the lower one down (radians)


def jaws(sides: int = 32) -> tuple[mesh.MeshData, mesh.MeshData, mesh.MeshData, mesh.MeshData]:
    """Its head in two halves that fit together while its mouth is shut, and what is seen when it is open: the roof of its mouth, and the floor of it."""
    whole = skull(sides)
    p, n, uv = (np.asarray(v).reshape(-1, sides + 1, k) for v, k in ((whole.positions, 3), (whole.normals, 3), (whole.uvs, 2)))
    rows, q = len(p), sides // 4                                              # (it begins under the chin: a quarter round is the corner of its mouth)
    out = []
    for cols in (np.arange(q, 3 * q + 1), np.arange(3 * q, 5 * q + 1) % sides):
        u = uv[:, cols].copy()
        if cols[0] > cols[-1]:
            u[:, cols < q + 1, 0] += 1.0
        out.append(mesh.MeshData(p[:, cols].reshape(-1, 3), n[:, cols].reshape(-1, 3), u.reshape(-1, 2), mesh._grid_indices(rows - 1, len(cols) - 1).reshape(-1)))
    left, right = p[:, 3 * q], p[:, q]
    t = np.linspace(0, 1, 7)[None, :, None]
    sheet = left[:, None] * (1 - t) + right[:, None] * t
    hollow = np.sin(math.pi * t[..., 0]) * 0.055 * CELL
    for s in (1, -1):
        part = sheet.copy()
        part[..., 1] += s * hollow
        part[..., 0] *= 0.94
        grid = mesh._grid_indices(rows - 1, 6).reshape(-1, 3)
        data = mesh.MeshData(part.reshape(-1, 3), None, None, grid.reshape(-1))
        if data.normals[:, 1].mean() * s > 0:                                 # (the roof looks down, and the floor looks up)
            data = mesh.MeshData(part.reshape(-1, 3), None, None, grid[:, ::-1].reshape(-1))
        out.append(data)
    return tuple(out)


def tongue() -> mesh.MeshData:
    """A forked tongue, one cell long, along z from where it leaves the mouth."""
    root = [(0.0, 0.0, 0.0), (0.0, 0.010, 0.25), (0.0, 0.0, 0.58)]
    parts = [mesh.sweep(np.array(root) * CELL, np.array((0.030, 0.034, 0.026)) * CELL, 6)]
    for side in (-1, 1):
        fork = [(0.0, 0.0, 0.56), (side * 0.05, 0.01, 0.74), (side * 0.13, 0.045, 0.92), (side * 0.17, 0.08, 1.0)]
        parts.append(mesh.sweep(np.array(fork) * CELL, np.array((0.024, 0.020, 0.013, 0.005)) * CELL, 6))
    return mesh.merge(parts)


def look_along(way, up=(0.0, 1.0, 0.0)) -> np.ndarray:
    """Turns an eyeball so that its pupil (at -x) looks that way, and its slit stands up."""
    f = -np.asarray(way, np.float64) / np.linalg.norm(way)
    s = np.cross(f, up)
    s /= np.linalg.norm(s)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2] = f, np.cross(s, f), s
    return m.astype(F32)


def boards(at) -> list:
    """By how many cells its way has to be moved, so that every part of it is on the floor in one of the copies. ``at``: points along it (N x 2)."""
    size = np.array((COLS, ROWS))
    return [tuple(-size * b) for b in np.unique(np.floor((np.asarray(at) + 0.5) / size).astype(int), axis=0)]


# ---------------------------------------------------------------------------- all of it
class Serpent:
    """The serpent on the graphics card. ``pose`` says how it lies, ``draw`` queues it."""

    def __init__(self, ctx, coat: art3d.Coat):
        from ...engine.textures import Later
        from . import surfaces3d as sf

        self.coat, self.pictures = coat, []

        def tex(picture, **kw):
            self.pictures.append(Later(ctx, picture, **{"repeat": True, "bleed": False, **kw}))
            return self.pictures[-1]

        def skin(name, s):
            glow = {} if s.glow is None else dict(emissive_tex=tex(s.glow), emissive=(255, 255, 255), emissive_strength=coat.power)
            return Material(name, metallic=1.0, roughness=1.0, normal_scale=0.9, coat=0.30, coat_roughness=0.16, shimmer=coat.shimmer, film=coat.film,
                            base_color_tex=tex(s.colour), metal_rough_tex=tex(s.surface, srgb=False), normal_tex=tex(s.normal, srgb=False), **glow)

        self.skin, self.face = skin("scales", sf.scales(coat)), skin("a serpent's head", sf.head_skin(coat))
        self.iris = Material("a serpent's eye", base_color_tex=tex(sf.eye(coat)), roughness=0.12, coat=1.0, coat_roughness=0.045, emissive=coat.eye, emissive_strength=0.06)
        self.red = Material("a tongue", base_color=(226, 34, 70), roughness=0.35)
        self.ctx, self.trunks, self.shown = ctx, [], 0
        self.gum = Material("inside its mouth", base_color=(206, 74, 96), roughness=0.3, double_sided=True)
        self.lid = Material("its eyelids", base_color=coat.back, roughness=0.5, metallic=0.3)
        self.crown, self.chin, self.roof, self.bed = (mesh.Mesh(ctx, half) for half in jaws())
        self.ball, self.fork = mesh.Mesh(ctx, mesh.sphere(EYE[3] * CELL, 24, 16)), mesh.Mesh(ctx, tongue())
        self.heads, self.out, self.gaze, self.gape, self.nod, self.shut, self.flick = [], 0.0, (0.0, 0.0), 0.0, 0.0, 0.0, 0.0
        self.band = Later(ctx, sf.band(), repeat=False, bleed=False)
        self.light = Material("light that runs along it", alpha_mode="add", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_tex=self.band, roughness=1.0, casts_shadow=False)
        self.sleeves, self.lit = [], []

    def pose(self, cells, begin: float, end: float, steps: float = 0.0, turn: float | None = None, lumps=(), out: float = 0.0, gaze=(0.0, 0.0), dive=None, gone: float = 0.0, twice: bool = True,
             gape: float = 0.0, nod: float = 0.0, shut: float = 0.0, flick: float = 0.0, rattle=(0.0, 0.0), gleams=()) -> None:
        """``cells``: the way it lies from the head on, one step apart. ``begin`` and ``end``: where along that its head and the tip of its tail are. ``turn``: where the
        head looks (radians, from z towards x), else along the way. ``out``: how far its tongue is out, 0 to 1. ``gaze``: where its eyes look, to the side and up.
        ``dive``: where the floor has no edge, its way goes on beyond it. How high it lies at a place out there (metres, for N x 2 cells): it is seen on both
        sides at once, going down on the one and coming up on the other, unless ``twice`` is False. ``gone``: how many cells of it aren't there any more, from its head on.
        ``gape``: how far its mouth is open, ``nod``: how far its head is bent down (radians), ``shut``: its eyes, ``flick``: how far its tongue is bent up. ``rattle``: see ``body``.
        ``gleams``: light that runs along it: (how far behind its head, linear colour) each."""
        at, way = spine(cells, [begin], begin)
        turn = math.atan2(-way[0, 0], -way[0, 1]) if turn is None else turn
        self.out, self.gaze, self.heads, self.shown, self.lit = out, gaze, [], 0, []
        self.gape, self.nod, self.shut, self.flick = gape, nod, shut, flick
        lumps, end = [(d - BEHIND, big) for d, big in lumps], max(end, begin + BEHIND + 0.6)
        skin, rings = body(cells, begin + max(BEHIND, gone), end, begin, steps, None, lumps if gone <= 0.0 else (), rattle=rattle, rings=True)
        # (it is worked out once; where the floor has no edge it is seen in several places, and only as high as it is there)
        for shift in [(0, 0)] if dive is None or not twice else boards(np.concatenate([at, rings])):
            x, z = art3d.at_cell(*(at[0] + shift))
            many = dive is not None and twice        # (each part of it is in one of these places only)
            if gone <= 0.0 and (not many or seen(at + shift)[0]):
                y = 0.0 if dive is None else float(dive(at + shift)[0])
                self.heads.append(m3.translate(x, y, z) @ m3.rotate_y(turn) @ m3.scale(BIG))
            for some in runs(seen(rings + shift)) if many else [slice(None)]:
                shape = skin if dive is None else moved(skin, rings, shift, dive, some)
                if self.shown == len(self.trunks):
                    self.trunks.append(mesh.Moving(self.ctx, shape, room=2600))
                else:
                    self.trunks[self.shown].rewrite(shape)
                self.shown += 1
                for d, colour in gleams if gone <= 0.0 else ():
                    ring = sleeve(shape, d - BEHIND)
                    if ring is None:
                        continue
                    if len(self.lit) == len(self.sleeves):
                        self.sleeves.append(mesh.Moving(self.ctx, ring, room=700))
                    else:
                        self.sleeves[len(self.lit)].rewrite(ring)
                    self.lit.append(colour)

    def draw(self, r) -> None:
        for trunk in self.trunks[:self.shown]:
            r.draw(trunk, self.skin)
        for sleeve, colour in zip(self.sleeves, self.lit, strict=False):
            r.draw(sleeve, self.light, None, (*colour, 1.0))
        for at in self.heads:
            if self.nod:
                at = at @ m3.translate(0, 0.2 * CELL, -0.35 * CELL) @ m3.rotate_x(self.nod) @ m3.translate(0, -0.2 * CELL, 0.35 * CELL)
            joint, back = m3.translate(0, HINGE[0] * CELL, HINGE[1] * CELL), m3.translate(0, -HINGE[0] * CELL, -HINGE[1] * CELL)
            low = at
            if self.gape > 0.005:
                low, at = at @ joint @ m3.rotate_x(GAPE[1] * self.gape) @ back, at @ joint @ m3.rotate_x(-GAPE[0] * self.gape) @ back
                r.draw(self.roof, self.gum, at)
                r.draw(self.bed, self.gum, low)
            r.draw(self.crown, self.face, at)
            r.draw(self.chin, self.face, low)
            for side in (-1, 1):
                where = m3.translate(side * EYE[0] * CELL, EYE[1] * CELL, EYE[2] * CELL)
                if self.shut > 0.5:
                    r.draw(self.ball, self.lid, at @ where)
                    continue
                r.draw(self.ball, self.iris, at @ where @ look_along((side * 0.80 + 0.4 * self.gaze[0], 0.62, 0.34 + 0.4 * self.gaze[1])))
            if self.out > 0.02:
                r.draw(self.fork, self.red, low @ m3.translate(0.0, MOUTH * CELL, 0.63 * CELL) @ m3.rotate_x(-self.flick) @ m3.scale(1.0, 1.0, 0.72 * self.out))

    @property
    def kept(self) -> list:
        return [*self.pictures, self.band, self.crown, self.chin, self.roof, self.bed, self.ball, self.fork]

    def release(self) -> None:
        for thing in (*self.kept, *self.trunks, *self.sleeves):
            thing.release()
