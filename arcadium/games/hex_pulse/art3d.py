"""Hex Pulse's shaft, made in code: a six-sided funnel of black lacquer, the walls that slide down it, the beating
core they fall into and the small white craft.

The game measures in its own units from the centre; ``UNIT`` of them make a metre. ``height`` is how far up the funnel
a place is. Everything a wall is made of stands in one sector's own frame, x outwards and z along its side, and
``Kit.place`` puts many such pieces into the world in one go.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import mesh, textures
from ...engine.environment import Environment, _float_texture
from ...engine.material import Material
from .render import HEX_A, ORBIT, SECTOR

UNIT = 40.0
TAN30 = math.tan(math.pi / 6)
RIM = 25.0                       # where the funnel ends, in metres: beyond the corner of the widest screen
CURVE = 0.034                    # how fast it gets steeper
STEEP = 0.34                     # and how steep it gets at most
WALL_H = 0.85                    # a wall's height
BANDS = 20                       # the floor is laid in rings, so that a new level can spread outwards
CORE = HEX_A / UNIT
ORBIT_M = ORBIT / UNIT


def height(x):
    """How high the floor is ``x`` metres from the middle (measured square to a side): a bowl, then a straight funnel."""
    d = np.maximum(np.asarray(x, np.float64) - CORE, 0.0)
    bend = STEEP / (2 * CURVE)
    return np.where(d < bend, CURVE * d * d, STEEP * d - STEEP * bend / 2)


def slope(x):
    return np.minimum(2 * CURVE * np.maximum(np.asarray(x, np.float64) - CORE, 0.0), STEEP)


def place(theta, x, y, z, sx, sy, sz, turn=0.0, lean=None):
    """Matrices for pieces in their sectors' frames: middles at (x, y, z), sized (sx, sy, sz), turned about y by
    ``turn``, sheared so that they lie along the floor (``lean``: its slope there), then turned to face ``theta``."""
    got = [np.atleast_1d(np.asarray(v, np.float64)) for v in (theta, x, y, z, sx, sy, sz, turn)]
    n = max(map(len, got))
    theta, x, y, z, sx, sy, sz, turn = (v if len(v) == n else np.repeat(v, n) for v in got)
    k = slope(x) if lean is None else np.asarray(lean, np.float64)
    ct, st, ca, sa = np.cos(theta), np.sin(theta), np.cos(turn), np.sin(turn)
    m = np.zeros((len(x), 4, 4))
    # the piece's own axes in the sector's frame, lifted by how far out they reach
    for col, (ax, ay, az, size) in enumerate(((ca, 0.0, sa, sx), (0.0, 1.0, 0.0, sy), (-sa, 0.0, ca, sz))):
        up = ay + k * ax
        m[:, 0, col] = (ct * ax - st * az) * size
        m[:, 1, col] = up * size
        m[:, 2, col] = (st * ax + ct * az) * size
    m[:, 0, 3], m[:, 1, 3], m[:, 2, 3] = ct * x - st * z, y, st * x + ct * z
    m[:, 3, 3] = 1.0
    return m


def point(angle: float, r: float, y: float = 0.0) -> tuple:
    """A place in the world, ``r`` metres from the middle at ``angle`` and ``y`` above the floor there."""
    phi = (angle % SECTOR) - SECTOR / 2
    return (math.cos(angle) * r, float(height(r * math.cos(phi))) + y, math.sin(angle) * r)


# ---------------------------------------------------------------------------- meshes
def floor_band(i: int) -> mesh.MeshData:
    """Ring ``i`` of the funnel's floor: six flat-sided wedges. u runs along a side, v outwards, both in metres."""
    edges = np.linspace(CORE * 0.9, RIM, BANDS + 1)
    xs = np.linspace(edges[i], edges[i + 1], 3)
    parts = []
    for s in range(6):
        t = (s + 0.5) * SECTOR
        ct, st = math.cos(t), math.sin(t)
        pos, nor, uv = [], [], []
        for x in xs:
            y, k = float(height(x)), float(slope(x))
            n = np.array([-k * ct, 1.0, -k * st]) / math.sqrt(1 + k * k)
            for side in (-1, 1):
                z = side * x * TAN30
                pos.append((ct * x - st * z, y, st * x + ct * z))
                nor.append(n)
                uv.append((z, x))
        idx = []
        for r in range(len(xs) - 1):
            a, b, c, d = 2 * r, 2 * r + 1, 2 * r + 2, 2 * r + 3
            idx += [a, b, c, b, d, c]
        parts.append(mesh.MeshData(np.array(pos), np.array(nor), np.array(uv), np.array(idx, np.uint32)))
    return mesh.merge(parts)


def facing_up(data: mesh.MeshData) -> mesh.MeshData:
    """The same surface with every triangle's front on its normals' side."""
    p, n, i = data.positions, data.normals, np.asarray(data.indices).reshape(-1, 3).copy()
    face = np.cross(p[i[:, 1]] - p[i[:, 0]], p[i[:, 2]] - p[i[:, 0]])
    back = (face * n[i[:, 0]]).sum(axis=1) < 0
    i[back] = i[back][:, ::-1]
    return mesh.MeshData(p, n, data.uvs, i.reshape(-1))


def wedge(side: int) -> mesh.MeshData:
    """The end of a wall: a prism one across (x 0 to 1) whose far side runs along the line between two sectors."""
    a, b, c = (0.0, 0.0), (1.0, 0.0), (1.0, side * TAN30)
    tris, norm = [], []

    def tri(p, q, r):
        n = np.cross(np.subtract(q, p), np.subtract(r, p))
        tris.extend((p, q, r))
        norm.extend([n / np.linalg.norm(n)] * 3)

    def at(p, y):
        return (p[0], y, p[1])

    loop = (a, b, c) if side < 0 else (a, c, b)
    tri(at(loop[0], 0.5), at(loop[1], 0.5), at(loop[2], 0.5))
    tri(at(loop[0], -0.5), at(loop[2], -0.5), at(loop[1], -0.5))
    for p, q in zip(loop, (*loop[1:], loop[0]), strict=True):
        tri(at(p, -0.5), at(q, -0.5), at(q, 0.5))
        tri(at(p, -0.5), at(q, 0.5), at(p, 0.5))
    pos, nor = np.array(tris), np.array(norm)
    out = mesh.MeshData(pos, nor, pos[:, [2, 0]], np.arange(len(pos), dtype=np.uint32))
    middle = pos.mean(axis=0)
    i = np.arange(len(pos), dtype=np.uint32).reshape(-1, 3)
    away = (nor[::3] * (pos.reshape(-1, 3, 3).mean(axis=1) - middle)).sum(axis=1) < 0
    if away.any():
        nor.reshape(-1, 3, 3)[away] *= -1
        i[away] = i[away][:, ::-1]
        out = mesh.MeshData(pos, nor, pos[:, [2, 0]], i.reshape(-1))
    return out


def hexagon(r_in: float, r_out: float, y0: float, y1: float, bevel: float = 0.05) -> mesh.MeshData:
    """A six-sided ring standing on y0, its corners where the sectors meet; the radii are measured square to a side."""
    k = 1 / math.cos(math.pi / 6)
    prof = [(r_in, y0), (r_in, y1 - bevel), (r_in + bevel, y1), (r_out - bevel, y1), (r_out, y1 - bevel), (r_out, y0)]
    pos, uv, idx = [], [], []
    for s in range(6):
        for (ra, ya), (rb, yb) in zip(prof[:-1], prof[1:], strict=True):
            base = len(pos)
            for r, y in ((ra, ya), (rb, yb)):
                for c in (s, s + 1):
                    a = c * SECTOR
                    pos.append((math.cos(a) * r * k, y, math.sin(a) * r * k))
                    uv.append((float(c - s), y))
            idx += [base, base + 2, base + 1, base + 1, base + 2, base + 3]
    pos, idx = np.array(pos), np.array(idx, np.uint32)
    return mesh.MeshData(pos, mesh.flat_normals(pos, idx), np.array(uv), idx)


def gem(r: float, h: float) -> mesh.MeshData:
    """The core's crystal: a six-sided cut stone, flat on top."""
    k = 1 / math.cos(math.pi / 6)
    rings = [[(math.cos(-c * SECTOR) * q * k, y, math.sin(-c * SECTOR) * q * k) for c in range(6)]
             for q, y in ((r * 0.55, 0.0), (r, h * 0.45), (r * 0.62, h))]
    return mesh.loft(rings)


CRAFT = ((0.36, 0.0), (-0.21, 0.255), (-0.075, 0.0), (-0.21, -0.255))       # the arrow of the launcher's picture


# ---------------------------------------------------------------------------- pictures
def _white(a) -> np.ndarray:
    rgba = np.zeros((*a.shape, 4), np.uint8)
    rgba[..., :3] = (np.clip(a, 0, 1) * 255).astype(np.uint8)[..., None]
    rgba[..., 3] = 255
    return rgba


def _line(d, w: float, soft: float = 0.012):
    return np.clip((w - d) / soft + 0.5, 0, 1)


def inlay(kind: int, size: int = 512) -> np.ndarray:
    """What is let into the floor of a level's chamber, as light: one metre by one, repeating (u along a side, v out)."""
    v, u = (np.mgrid[0:size, 0:size] + 0.5) / size
    if kind == 0:                                             # rings of thin line, one bright, one faint
        return _line(np.abs(v - 0.5), 0.010) + 0.35 * _line(np.minimum(v, 1 - v), 0.006)
    if kind == 1:                                             # a grid of points
        d = np.hypot((u * 2) % 1 - 0.5, (v * 2) % 1 - 0.5) / 2
        return _line(d, 0.022)
    if kind == 2:                                             # arrows that point at the core
        d = np.abs(((v * 2 - np.abs(u - 0.5) * 1.2) % 1) - 0.5) / 2
        return _line(d, 0.009) * (np.abs(u - 0.5) < 0.36)
    if kind == 3:                                             # bricks
        row = np.floor(v * 2)
        d = np.minimum(np.abs((v * 2) % 1 - 0.5) / 2, np.abs(((u + row * 0.5) % 1) - 0.5))
        return _line(np.abs(d - 0.0), 0.007)
    if kind == 4:                                             # triangles
        a = np.abs(((v * 2 + u * 2) % 1) - 0.5) / 2.8
        b = np.abs(((v * 2 - u * 2) % 1) - 0.5) / 2.8
        return np.maximum(np.maximum(_line(a, 0.006), _line(b, 0.006)), _line(np.abs((v * 2) % 1 - 0.5) / 2, 0.006))
    dash = (np.abs(((v * 2 + np.floor(u * 4) * 0.5) % 1) - 0.5) < 0.3)          # rain falling inwards
    return _line(np.abs((u * 4) % 1 - 0.5) / 4, 0.008) * dash


def studio(size=(1024, 512)) -> np.ndarray:
    """What the lacquer mirrors: a black room with long soft lights in the ceiling, as for a photograph of a watch."""
    w, h = size
    v, u = np.mgrid[0:h, 0:w]
    az, el = (u + 0.5) / w * math.tau, (0.5 - (v + 0.5) / h) * math.pi
    x, y, z = np.cos(el) * np.cos(az), np.sin(el), np.cos(el) * np.sin(az)
    out = np.zeros((h, w, 4), np.float32)
    out[..., 3] = 1.0
    base = 0.010 + 0.02 * np.clip(y, 0, 1)
    out[..., 0], out[..., 1], out[..., 2] = base * 0.8, base * 0.85, base * 1.35
    up = np.maximum(y, 1e-3)
    px, pz = x / up, z / up                                   # where the direction meets a ceiling one metre up

    def soft(d, half, blur):
        return 1 / (1 + np.exp(np.clip((np.abs(d) - half) / blur, -40, 40)))

    # they are far longer than what the floor can show of them: a light's end would look like something lying there
    for cx, cz, turn, hw, hl, col in ((0.46, 0.0, 0.10, 0.05, 6.0, (5.5, 6.2, 10.0)), (-0.62, 0.0, -0.16, 0.10, 6.0, (2.6, 2.6, 5.6))):
        dx, dz = px - cx, pz - cz
        a, b = dx * math.cos(turn) + dz * math.sin(turn), -dx * math.sin(turn) + dz * math.cos(turn)
        k = soft(a, hw, 0.045) * soft(b, hl, 0.3) * (y > 0.05)
        for c in range(3):
            out[..., c] += k * col[c]
    return out


def spill(size: int = 64, floor: float = 0.0, power: float = 2.6) -> np.ndarray:
    """Light that a bright edge throws on what lies beside it: full at one side, down to ``floor`` at the other."""
    v = (np.arange(size) + 0.5) / size
    return np.repeat((floor + (1 - floor) * v ** power)[:, None], 8, axis=1)


# ---------------------------------------------------------------------------- everything together
class Art:
    """The meshes, materials and light shared by every run in one window."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.floor = [mesh.Mesh(ctx, facing_up(floor_band(i))) for i in range(BANDS)]
        self.box = mesh.Mesh(ctx, mesh.box(1.0, 1.0, 1.0))
        self.ends = [mesh.Mesh(ctx, wedge(-1)), mesh.Mesh(ctx, wedge(1))]
        self.collar = mesh.Mesh(ctx, facing_out(hexagon(CORE - 0.30, CORE, -0.4, 0.86)))
        self.inner = mesh.Mesh(ctx, facing_out(hexagon(CORE - 0.62, CORE - 0.44, -0.4, 0.62, 0.03)))
        self.well = mesh.Mesh(ctx, facing_out(hexagon(0.0, CORE - 0.2, -0.5, -0.05, 0.001)))
        self.gem = mesh.Mesh(ctx, gem(0.56, 0.62))
        self.heart = mesh.Mesh(ctx, facing_out(hexagon(0.0, 0.33, 0.0, 0.64, 0.012)))
        faces, edge = mesh.extrude(CRAFT, 0.11, 0.03)
        flat = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], np.float64)      # drawn on x and y; it lies on x and z
        self.craft = mesh.Mesh(ctx, mesh.merge([faces, edge]).transformed(flat))
        self.shard = mesh.Mesh(ctx, mesh.box(1.0, 0.35, 0.6))
        t = np.array([[-0.5, 0, -0.5], [0.5, 0, -0.5], [0.5, 0, 0.5], [-0.5, 0, 0.5]])
        deck = mesh.MeshData(t, np.tile([[0.0, 1.0, 0.0]], (4, 1)), np.array([[0.5, 0], [0.5, 1], [0.5, 1], [0.5, 0]]), np.array([0, 1, 2, 0, 2, 3], np.uint32))
        self.deck = mesh.Mesh(ctx, facing_up(deck))
        self.deck_ends = [mesh.Mesh(ctx, facing_up(mesh.MeshData(np.array([(0, 0, 0), (1, 0, 0), (1, 0, k * TAN30)], np.float64), np.tile([[0.0, 1.0, 0.0]], (3, 1)),
                                                                 np.array([[0.5, 0], [0.5, 1], [0.5, 1]]), np.arange(3, dtype=np.uint32)))) for k in (-1, 1)]
        self.inlays = [textures.Later(ctx, _white(inlay(k)), repeat=True) for k in range(6)]
        self.spill = textures.Later(ctx, _white(spill()))
        self.floors = [Material(f"floor{k}", base_color=(9, 9, 13), roughness=0.17, metallic=0.0, emissive=(255, 255, 255),
                                emissive_strength=1.0, emissive_tex=self.inlays[k]) for k in range(6)]
        self.lacquer = Material("lacquer", base_color=(15, 15, 21), roughness=0.12)
        self.sheen = textures.Later(ctx, _white(spill(floor=0.34, power=1.6)[::-1]))
        self.top = Material("top", base_color=(10, 10, 14), roughness=0.12, emissive=(255, 255, 255), emissive_strength=1.0,
                            emissive_tex=self.sheen)
        self.neon = Material("neon", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=1.0)
        self.light = Material("light", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=1.0,
                              emissive_tex=self.spill, base_color_tex=self.spill, alpha_mode="add")
        self.echo = Material("echo", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=1.0, alpha_mode="add")
        self.crystal = Material("crystal", base_color=(20, 20, 26), roughness=0.08, emissive=(255, 255, 255), emissive_strength=1.0)
        self.white = Material("white", base_color=(244, 246, 255), roughness=0.22, emissive=(230, 238, 255), emissive_strength=0.85)
        self.env = Environment(ctx, _float_texture(ctx, (1024, 512), studio()), sun=(0.3, 0.9, 0.2), sun_color=(0.0, 0.0, 0.0),      # a sun would be a round blot in every side
                               samples=64)
        self.env.sun_disc = False

    def release(self) -> None:
        for m in (*self.floor, self.box, *self.ends, self.collar, self.inner, self.well, self.gem, self.heart, self.craft, self.shard, self.deck, *self.deck_ends):
            m.release()
        for t in (*self.inlays, self.spill, self.sheen):
            t.release()
        self.env.release()


def facing_out(data: mesh.MeshData) -> mesh.MeshData:
    """A ring with its triangles' fronts outwards: up on top, away from the middle outside, towards it inside."""
    p, i = data.positions, np.asarray(data.indices).reshape(-1, 3).copy()
    n = np.cross(p[i[:, 1]] - p[i[:, 0]], p[i[:, 2]] - p[i[:, 0]])
    if n[:, 1].sum() < 0:                                     # they were all wound the same way
        i = i[:, ::-1]
    flat = i.reshape(-1)
    pos = p[flat]
    idx = np.arange(len(flat), dtype=np.uint32)
    return mesh.MeshData(pos, mesh.flat_normals(pos, idx), data.uvs[flat], idx)
