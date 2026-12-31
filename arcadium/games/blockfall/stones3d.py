"""The seven kinds of stones, and the metal that holds them.

Everything here is made for a cell of 1 by 1 and drawn as large as it is needed: in the window, and smaller in the side lights
where the stone that is held and the next ones wait. A stone in the window sits in dark lead. The piece in hand has its settings in
gold, with pins from cell to cell, so that it is always clear which stones belong together. Where it would land, its settings are
there already, empty and glowing in its colour.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import gems, mesh
from ...engine.material import Material
from ...engine.painting import colour, rgba, step
from . import art3d
from .art3d import STONES

F32 = np.float32
KINDS = tuple(STONES)
LEAD = (0.085, 0.080, 0.095, 1.0)                    # linear tints of the same metal
DEEP = -0.02                                         # where a stone's middle is, seen from the pane's face
OUTLINES = {"step": 5.6, "cushion": 4.0, "princess": 16.0, "hexagon": 5.0, "trillion": 3.4, "brilliant": 2.0, "rose": 3.0}


# ---------------------------------------------------------------------------- shapes
def bands(loops, crisp: float = 0.82, closed: bool = True) -> mesh.MeshData:
    """Strips between closed lines of as many points each (N x 3), one after the other: mouldings, collars, frames. Round corners
    stay smooth along a line where they bend less than ``crisp`` (a cosine) says; from strip to strip every edge is sharp."""
    pos, nor, idx, at = [], [], [], 0
    for a, b in zip(loops[:-1], loops[1:], strict=True):
        a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
        a1, b1 = np.roll(a, -1, 0), np.roll(b, -1, 0)
        if not closed:
            a, b, a1, b1 = a[:-1], b[:-1], a1[:-1], b1[:-1]
        n = np.cross(a1 - a, b - a) + np.cross(b1 - b, b1 - a1)
        size = np.linalg.norm(n, axis=1, keepdims=True)
        n = np.where(size > 1e-12, n / np.maximum(size, 1e-12), 0.0)
        ends = []
        for way in (1, -1):                          # each quad's start and end: shared with its neighbour, or its own
            other = np.roll(n, way, 0)
            v = np.where((n * other).sum(1, keepdims=True) > crisp, n + other, n)
            ends.append(v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12))
        k = len(a)
        pos += [a, a1, b1, b]
        nor += [ends[0], ends[1], ends[1], ends[0]]
        i = np.arange(k) + at
        idx.append(np.stack([i, i + k, i + 2 * k, i, i + 2 * k, i + 3 * k], axis=1).reshape(-1))
        at += 4 * k
    pos = np.concatenate(pos)
    return mesh.MeshData(pos, np.concatenate(nor), pos[:, :2], np.concatenate(idx))


def outline(square: float, half: float = 0.5, n: int = 48) -> np.ndarray:
    """A line between a circle (``square`` 2) and a square (a lot more), ``n`` points of it."""
    t = np.linspace(0, math.tau, n, endpoint=False)
    c, s = np.cos(t), np.sin(t)
    r = (np.abs(c) ** square + np.abs(s) ** square) ** (-1.0 / square)
    return np.stack([c * r, s * r], axis=1) * half


def _loop(xy, z: float) -> np.ndarray:
    return np.concatenate([xy, np.full((len(xy), 1), z)], axis=1)


def collar(cut: str) -> mesh.MeshData:
    """The metal round a stone: square outside, so that its neighbours close up to it, and as the stone is inside. Where the two
    leave a corner, a bead sits in it."""
    square = OUTLINES[cut]
    near = lambda half, z, sq=square: _loop(outline(sq, half), z)                     # noqa: E731
    far = lambda half, z: _loop(outline(18.0, half), z)                               # noqa: E731
    parts = [bands([far(0.498, -0.24), far(0.498, 0.018), far(0.486, 0.040), near(0.476, 0.040), near(0.462, 0.052), near(0.444, 0.036), near(0.436, -0.06)])]
    gap = (0.486 - 0.476 * 2 ** (-1.0 / square) * 1.0) * 0.5
    if gap > 0.03:
        c = 0.476 * 2 ** (-1.0 / square) + gap * 0.96
        bead = mesh.sphere(gap * 0.66, 10, 6)
        for x, y in ((c, c), (-c, c), (-c, -c), (c, -c)):
            p = bead.positions.copy()
            p[:, 2] = p[:, 2] * 0.8 + 0.040
            p[:, 0] += x
            p[:, 1] += y
            parts.append(mesh.MeshData(p, bead.normals, bead.uvs, bead.indices))
    return mesh.merge(parts)


def hollow(cut: str) -> mesh.MeshData:
    """A setting without its stone: a bright line round it, and the four claws that wait."""
    square = OUTLINES[cut]
    near = lambda half, z: _loop(outline(square, half), z)                            # noqa: E731
    parts = [bands([near(0.470, 0.0), near(0.462, 0.030), near(0.414, 0.030), near(0.406, 0.0)])]
    for i in range(4):
        a = math.tau * (i + 0.5) / 4
        r = 2 ** (0.5 - 1.0 / square) * 0.43
        x, y = math.cos(a) * r, math.sin(a) * r
        d = np.array([math.cos(a), math.sin(a)])
        s = np.array([-d[1], d[0]])
        xy = np.array([(x, y)] * 4) + np.array([-0.120 * d - 0.012 * s, 0.02 * d - 0.045 * s, 0.02 * d + 0.045 * s, -0.120 * d + 0.012 * s])
        parts.append(bands([_loop(xy, 0.0), _loop(xy, 0.034), np.repeat(np.append(xy.mean(0), 0.040)[None], 4, axis=0)]))
    return mesh.merge(parts)


def pin() -> mesh.MeshData:
    """The bridge between two settings of one piece, from this cell to the next one on its right."""
    s = mesh.rounded_box(0.30, 0.15, 0.09, 0.035, 2)
    p = s.positions + np.float32((0.5, 0.0, 0.040))
    return mesh.MeshData(p, s.normals, s.uvs, s.indices)


def glow_picture(px: int = 64) -> np.ndarray:
    """The light in an empty setting: strongest at its rim."""
    a = (np.arange(px) + 0.5) / px * 2 - 1
    far = np.maximum(np.abs(a[None]), np.abs(a[:, None]))
    k = 0.10 + 0.50 * step(0.35, 0.98, far)
    return rgba(np.ones((px, px, 3), F32), k * step(1.0, 0.97, far))


def moved(x: float, y: float, z: float = 0.0, size: float = 1.0) -> np.ndarray:
    m = np.zeros((4, 4), F32)
    m[0, 0] = m[1, 1] = m[2, 2] = size
    m[3, 3] = 1.0
    m[:3, 3] = x, y, z
    return m


QUARTER = np.float32([[0, -1, 0, 0], [1, 0, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])


def shine(look: art3d.Look, kind: str) -> float:
    """How much a kind shines by itself in this hall. Not much more for any of them: it is flat light, and hides how they are cut."""
    return look.glow * min(STONES[kind].bright, 1.5)


class Stones:
    """Every shape and material of them, for one hall. ``draw`` takes lists of places, so a whole window is a few draws."""

    def __init__(self, ctx, look: art3d.Look):
        from ...engine import textures

        self.look = look
        self.cuts = {k: gems.CUTS[s.cut]() for k, s in STONES.items()}
        self.gem = {k: mesh.Mesh(ctx, c.mesh()) for k, c in self.cuts.items()}
        self.collar = {k: mesh.Mesh(ctx, collar(s.cut)) for k, s in STONES.items()}
        self.hollow = {k: mesh.Mesh(ctx, hollow(s.cut)) for k, s in STONES.items()}
        self.pin = mesh.Mesh(ctx, pin())
        self.card = mesh.Mesh(ctx, mesh.MeshData([(-0.5, -0.5, 0.004), (0.5, -0.5, 0.004), (0.5, 0.5, 0.004), (-0.5, 0.5, 0.004)],
                                                 np.repeat(np.float32([[0, 0, 1]]), 4, 0), [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3]))
        self.metal = Material("setting", base_color=(255, 255, 255), metallic=1.0, roughness=0.26, casts_shadow=False)
        self.empty = Material("empty setting", base_color=(0, 0, 0), roughness=0.5, emissive=(255, 255, 255), emissive_strength=1.0, casts_shadow=False)
        self.glow_tex = textures.Later(ctx, glow_picture(), srgb=True, bleed=False)
        self.glow = Material("light in an empty setting", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_strength=0.55, base_color_tex=self.glow_tex,
                             alpha_mode="add", casts_shadow=False)
        self.body = {k: Material(s.name, base_color=s.colour, cut=self.cuts[k], refraction=1.72, fire=0.014, thickness=0.62, roughness=0.04,
                                 glow=shine(look, k), brilliance=2.6 * s.bright, casts_shadow=False) for k, s in STONES.items()}
        # (the stones of a full row are lit up by what they hold, and no others)
        self.hot = {k: Material(f"{s.name}, burning", base_color=s.colour, cut=self.cuts[k], refraction=1.72, fire=0.014, thickness=0.62, roughness=0.04,
                                brilliance=2.6 * s.bright, casts_shadow=False) for k, s in STONES.items()}
        self.gold = (*art3d.lin(look.metal), 1.0)
        self.light = {k: art3d.lin(s.light) for k, s in STONES.items()}

    def draw(self, r, places, metal=None, size: float = art3d.CELL, turn=None, shade: float = 1.0) -> None:
        """Stones in their settings. ``places``: kind -> [(x, y, z), ...] or [(x, y, z, size), ...], or with a linear tint for each
        after that: how much brighter it is than usual. ``metal``: what holds them, as a linear tint (lead, unless told otherwise).
        ``turn``: moves all of them together. ``shade``: how much light is still in them: one that has gone out is as dark as the glass."""
        metal = LEAD if metal is None else metal
        for kind, at in places.items():
            if not at:
                continue
            m = np.stack([moved(p[0], p[1], p[2], p[3] if len(p) > 3 else size) for p in at])
            if turn is not None:
                m = turn @ m
            tints, lead = None if shade >= 1.0 else np.repeat(np.float32([(shade, shade, shade, 1.0)]), len(m), 0), np.repeat(np.float32([metal]), len(m), 0)
            if len(at[0]) > 4:                       # something runs through them
                tints = np.float32([(*p[4], 1.0) for p in at])
                lead[:, :3] *= tints[:, :3] ** 2
            r.draw_instanced(self.gem[kind], self.body[kind], m @ moved(0, 0, DEEP), tints)
            r.draw_instanced(self.collar[kind], self.metal, m, lead)

    def draw_burning(self, r, places, heat: float, left: float, size: float = art3d.CELL) -> None:
        """The stones of a full row, that let their light go (``heat``) and are used up (``left`` of them, 1-0)."""
        for kind, at in places.items():
            m = np.stack([moved(*p[:3], size) for p in at])
            if left > 0.02:
                self.hot[kind].glow = shine(self.look, kind) + heat
                r.draw_instanced(self.gem[kind], self.hot[kind], m @ moved(0, 0, DEEP, left))
            r.draw_instanced(self.collar[kind], self.metal, m, np.repeat(np.float32([(*LEAD[:3], min(1.0, left * 2.0))]), len(m), 0))

    def draw_pins(self, r, cells, metal=None, size: float = art3d.CELL, turn=None) -> None:
        """What joins the settings of one piece: ``cells`` are the middles of its cells (x, y, z)."""
        metal = self.gold if metal is None else metal
        out = []
        for x, y, z in cells:
            for a, b, z2 in cells:
                if abs(z - z2) < 1e-6 and abs(b - y) < size * 0.1 and abs(a - x - size) < size * 0.1:
                    out.append(moved(x, y, z, size))
                elif abs(z - z2) < 1e-6 and abs(a - x) < size * 0.1 and abs(b - y - size) < size * 0.1:
                    out.append(moved(x, y, z, size) @ QUARTER)
        if out:
            r.draw_instanced(self.pin, self.metal, np.stack(out) if turn is None else turn @ np.stack(out), np.repeat(np.float32([metal]), len(out), 0))

    def draw_ghost(self, r, kind: str, cells, power: float = 1.0, size: float = art3d.CELL) -> None:
        """Where a piece would land: its settings, still without their stones."""
        if not cells:
            return
        m = np.stack([moved(*p, size) for p in cells])
        light = np.repeat(np.float32([[c * 0.85 * power + 0.10 * power for c in self.light[kind]] + [1.0]]), len(m), 0)
        r.draw_instanced(self.hollow[kind], self.empty, m, light)
        r.draw_instanced(self.card, self.glow, m, light)

    @property
    def shapes(self) -> list:
        return [*self.gem.values(), *self.collar.values(), *self.hollow.values(), self.pin, self.card]

    def release(self) -> None:
        for shape in self.shapes:
            shape.release()
        if self.glow_tex.uploaded:
            self.glow_tex.release()


def average(kinds) -> np.ndarray:
    """The light of several stones together, linear."""
    if not kinds:
        return np.zeros(3, F32)
    return np.mean([colour(STONES[k].light) ** 2.2 for k in kinds], axis=0).astype(F32)
