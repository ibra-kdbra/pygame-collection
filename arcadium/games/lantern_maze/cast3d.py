"""The things that move in Lantern Maze: the lantern in its hand, the crystals and the portal.

Each has a ``pose`` that gives its pieces as (mesh, material, matrix, tint), ready for ``Renderer3D.draw``. Without an
OpenGL context the meshes are plain data, so tests can measure them. Units are metres.

The lantern is the gauge: its glass tank shows how much oil is left and the flame shrinks with it. The portal is an
armillary: three rings turning round a ball of light, so it looks the same from every side and throws the shadows of
its rings round the corner before it can be seen.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, procedural, textures
from ...engine.figure import Figure
from ...engine.material import Material

F32 = np.float32
AMBER, CYAN = (255, 196, 70), (70, 214, 255)            # as in the classic window: large and small crystals
PORTAL = (118, 178, 255)
FLAME = (255, 172, 84)
FLAME_AT = (0.0, -0.232, 0.0)                           # the flame, below the grip
HANGS = 0.43                                            # and how far the lantern reaches down from it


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
    return mesh.MeshData(np.concatenate(pos), np.concatenate(nor), np.concatenate(uv), np.concatenate(idx))


def _band(radius: float, wide: float, thick: float, edge: float = 0.012):
    """A flat hoop with its corners taken off."""
    w, t, e = wide / 2, thick / 2, edge
    return revolve([(radius - t, -w + e), (radius - t + e, -w), (radius + t - e, -w), (radius + t, -w + e), (radius + t, w - e), (radius + t - e, w), (radius - t + e, w), (radius - t, w - e)][::1])


# ---------------------------------------------------------------------------- the lantern
def _weave(size: int = 256):
    """Coarse wool: threads over and under. Returns its colour and its normals."""
    y, x = np.mgrid[0:size, 0:size] / size * math.tau
    over = np.sin(x * 32) * np.sin(y * 32)
    fuzz = procedural.fbm(size, size, 24, 3, 0.6, 5)
    worn = procedural.fbm(size, size, 3, 3, 0.5, 6)
    k = np.clip(0.72 + 0.1 * over + 0.3 * (fuzz - 0.5) + 0.3 * (worn - 0.5), 0, 1)
    rgb = np.full((size, size, 4), 255, np.uint8)
    rgb[..., :3] = (k[..., None] * 255).astype(np.uint8)
    return rgb, textures.normal_map_from_height((0.4 * over + 0.6 * fuzz).astype(F32), 3.0)


class Lantern(Figure):
    """A brass storm lantern held out by a gloved hand. The origin is the grip the hand is closed round; the lantern
    hangs below it, x is right, y up and -z ahead."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        cloth = _weave()
        of = lambda img, **k: None if ctx is None else textures.Later(ctx, img, repeat=True, bleed=False, name="cloth", **k)  # noqa: E731
        self.brass = Material("brass", base_color=(196, 142, 66), metallic=0.95, roughness=0.34)
        self.dark = Material("blackened", base_color=(62, 54, 48), metallic=0.8, roughness=0.5)
        self.glass = Material("glass", base_color=(255, 214, 150), alpha=0.1, roughness=0.05, alpha_mode="blend", casts_shadow=False,
                              rim=(255, 206, 140), rim_strength=0.55, rim_power=2.4, emissive=(255, 170, 80), emissive_strength=0.16)
        self.oil = Material("oil", base_color=(214, 120, 20), roughness=0.12, emissive=(255, 142, 24), emissive_strength=0.62)
        self.flame = Material("flame", base_color=(0, 0, 0), emissive=(255, 138, 44), emissive_strength=9.0, casts_shadow=False)
        self.heart = Material("flame_heart", base_color=(0, 0, 0), emissive=(255, 226, 168), emissive_strength=22.0, casts_shadow=False)
        self.grip = Material("grip", base_color=(158, 104, 62), roughness=0.55)
        self.wick = Material("wick", base_color=(40, 32, 28), roughness=0.9)
        self.ember = Material("ember", base_color=(0, 0, 0), emissive=(255, 92, 26), emissive_strength=5.0, casts_shadow=False)
        self.leather = Material("glove", base_color=(168, 118, 80), roughness=0.62)
        self.wool = Material("sleeve", base_color=(128, 136, 108), roughness=0.95, base_color_tex=of(cloth[0]), normal_tex=of(cloth[1], srgb=False))
        self.hem = Material("hem", base_color=(188, 140, 70), roughness=0.8)
        for m in (self.brass, self.dark, self.grip, self.oil, self.wick, self.leather, self.wool, self.hem):
            m.casts_shadow = False                           # so near the flame, their shadows would cover the halls
        tube = lambda pts, sides=24, caps=True: self.mk(mesh.tube([(y, r, r) for y, r in pts], sides, caps))  # noqa: E731
        # from the bottom: foot, tank (glass, with the oil in it), burner, chimney, cap
        self.foot = tube([(-0.43, 0.066), (-0.427, 0.071), (-0.414, 0.071), (-0.408, 0.062), (-0.402, 0.057), (-0.398, 0.057)])
        self.tank = tube([(-0.398, 0.055), (-0.392, 0.062), (-0.37, 0.066), (-0.346, 0.062), (-0.33, 0.046), (-0.326, 0.036)])
        self.fill = tube([(0.0, 0.0535), (0.12, 0.0595), (0.46, 0.0625), (0.8, 0.058), (1.0, 0.049)])          # full: 0 to 1
        self.burner = tube([(-0.328, 0.037), (-0.322, 0.04), (-0.312, 0.04), (-0.306, 0.034), (-0.302, 0.034), (-0.298, 0.052), (-0.288, 0.056), (-0.284, 0.05), (-0.283, 0.014), (-0.27, 0.011), (-0.27, 0.006)])
        self.chimney = tube([(-0.288, 0.05), (-0.262, 0.057), (-0.228, 0.058), (-0.19, 0.05), (-0.152, 0.043)], caps=False)
        self.cap = tube([(-0.156, 0.046), (-0.154, 0.066), (-0.148, 0.07), (-0.143, 0.066), (-0.134, 0.05), (-0.13, 0.042), (-0.116, 0.042), (-0.113, 0.05), (-0.108, 0.05), (-0.098, 0.03), (-0.092, 0.012), (-0.088, 0.009)])
        posts = []
        for i in range(4):
            a = math.pi / 4 + i * math.pi / 2
            c, s = math.cos(a), math.sin(a)
            posts.append(mesh.sweep([(c * r, y, s * r) for y, r in ((-0.41, 0.069), (-0.36, 0.077), (-0.3, 0.075), (-0.22, 0.072), (-0.15, 0.066))], 0.0042, 8))
        hoop = mesh.torus(0.0765, 0.0032, 40, 8).transformed(m3.translate(0, -0.306, 0))
        self.cage = self.mk(mesh.merge([*posts, hoop]))
        a = np.linspace(-0.12, math.pi + 0.12, 21)
        bail = np.stack([np.cos(a) * 0.069, -0.148 + np.sin(a) * 0.148, a * 0], axis=1)
        self.bail = self.mk(mesh.sweep(bail, 0.0036, 8))
        self.handle = self.mk(mesh.cylinder(0.0105, 0.088, 14).transformed(m3.rotate_z(math.pi / 2)))
        self.tongue = self.mk(mesh.tube([(0.0, 0.006, 0.006), (0.1, 0.0125, 0.0125), (0.3, 0.016, 0.016), (0.55, 0.0115, 0.0115), (0.8, 0.005, 0.005), (1.0, 0.0008, 0.0008)], 14))
        self.wickm = self.mk(mesh.tube([(-0.272, 0.005, 0.005), (-0.262, 0.004, 0.004)], 8))
        self.tip = self.mk(mesh.tube([(-0.266, 0.0048, 0.0048), (-0.2605, 0.0046, 0.0046)], 8))
        self._hand()

    def _hand(self) -> None:
        """A right fist seen from behind: knuckles up, the fingers closed over the grip, the thumb along its near side."""
        parts = []
        # the back of the hand, from the wrist up to the knuckles
        rows = []
        for _t, wide, deep, y, z in ((0.0, 0.03, 0.025, -0.012, 0.108), (0.25, 0.035, 0.0255, -0.003, 0.08), (0.55, 0.043, 0.026, 0.006, 0.05), (0.8, 0.046, 0.0225, 0.0105, 0.022), (0.95, 0.046, 0.014, 0.0165, -0.004), (1.0, 0.043, 0.008, 0.0165, -0.0165)):
            a = np.linspace(0, math.tau, 18, endpoint=False)
            c, s = np.cos(a), np.sin(a)
            box = (np.abs(c) ** 2.6 + np.abs(s) ** 2.6) ** (-1 / 2.6)
            rows.append(np.stack([c * box * wide + 0.004, y + s * box * deep, np.full(18, z)], axis=1))
        parts.append(mesh.loft(rows))
        for i, x in enumerate((-0.031, -0.0095, 0.012, 0.0325)):          # four fingers over the top and round under
            r = (0.0115, 0.0122, 0.0118, 0.0102)[i]
            path = [(x, 0.0165, 0.008), (x, 0.0195, -0.008), (x, 0.0165, -0.0235), (x, 0.001, -0.031), (x, -0.0165, -0.0255), (x, -0.0245, -0.007), (x, -0.0195, 0.012)]
            p = np.array(path)
            t = np.linspace(0, len(p) - 1, 19)
            k = np.arange(len(p))
            smooth = np.stack([np.interp(t, k, p[:, j]) for j in range(3)], axis=1)
            smooth[1:-1] = (smooth[:-2] + smooth[1:-1] * 2 + smooth[2:]) / 4
            girth = r * (1 + 0.1 * np.exp(-((t - 1.1) / 0.35) ** 2) + 0.07 * np.exp(-((t - 3.0) / 0.3) ** 2) - 0.12 * np.clip(t - 5, 0, 1))
            girth[0], girth[-1] = r * 0.8, r * 0.45
            parts.append(mesh.sweep(smooth, girth, 12))
        thumb = np.array([(-0.026, -0.006, 0.07), (-0.043, -0.008, 0.05), (-0.0535, -0.0135, 0.03), (-0.052, -0.021, 0.01), (-0.041, -0.027, -0.006), (-0.026, -0.0295, -0.016)])
        parts.append(mesh.sweep(thumb, np.array([0.014, 0.0155, 0.0135, 0.013, 0.012, 0.006]), 12))
        self.fist = self.mk(mesh.merge(parts))
        # the glove's cuff, then the sleeve, going back and down out of the picture
        way = np.array([(0.004, -0.013, 0.1), (0.007, -0.022, 0.13), (0.016, -0.052, 0.175), (0.055, -0.2, 0.31), (0.12, -0.46, 0.5)])
        self.cuff = self.mk(mesh.sweep(way[:3] + (0, 0, -0.004), np.array([0.032, 0.0375, 0.0455]), 20))
        self.band = self.mk(mesh.sweep(np.array([way[2] - (0.004, -0.004, 0.014), way[2] + (0.0035, -0.0045, 0.012)]), np.array([0.0545, 0.056]), 22))
        self.sleeve = self.mk(self._sleeve(way[2:]))

    @staticmethod
    def _sleeve(way):
        """The coat's sleeve: gathered at the band, creased where the arm bends."""
        rows, seg = 44, 40
        t = np.linspace(0, 1, rows)
        k = np.linspace(0, 1, len(way))
        line = np.stack([np.interp(t, k, way[:, j]) for j in range(3)], axis=1)
        for _ in range(10):
            line[1:-1] = (line[:-2] + 2 * line[1:-1] + line[2:]) / 4
        ahead = np.gradient(line, axis=0)
        ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
        side = np.cross(ahead, (0.0, 1.0, 0.0))
        side /= np.linalg.norm(side, axis=1, keepdims=True)
        up = np.cross(side, ahead)
        a = np.linspace(0, math.tau, seg + 1)
        r = np.interp(t, (0, 0.06, 0.2, 0.6, 1), (0.049, 0.06, 0.063, 0.074, 0.09))[:, None] * np.ones((1, seg + 1))
        creases = np.sin(t[:, None] * 46 + 1.5 * np.sin(a)[None] + 0.8 * np.sin(2 * a + 1)[None])
        r = r * (1 + 0.045 * creases * np.exp(-((t[:, None] - 0.34) / 0.3) ** 2) + 0.03 * np.sin(a * 9)[None] * np.exp(-t[:, None] / 0.12))
        pos = line[:, None] + (np.cos(a)[None, :, None] * side[:, None] + np.sin(a)[None, :, None] * up[:, None]) * r[..., None]
        uv = np.stack(np.broadcast_arrays(a[None] / math.tau * 2, t[:, None] * 2.6), axis=2)
        i = (np.arange(rows - 1)[:, None] * (seg + 1) + np.arange(seg)[None]).reshape(-1)
        idx = np.stack([i, i + 1, i + seg + 2, i, i + seg + 2, i + seg + 1], axis=1).reshape(-1)
        data = mesh.MeshData(pos.reshape(-1, 3), None, uv.reshape(-1, 2), idx)
        p = data.positions[data.indices[:3]]
        n, out = np.cross(p[1] - p[0], p[2] - p[0]), p[0] - line[0]
        return data if n @ out > 0 else mesh.MeshData(data.positions, None, data.uvs, data.indices.reshape(-1, 3)[:, ::-1].reshape(-1))

    def pose(self, fuel: float = 1.0, t: float = 0.0, swing: float = 0.0, sway: float = 0.0, hand: bool = True, lit: float = 1.0, rush: tuple = (0.0, 0.0), ember: float = 0.0) -> list:
        """``fuel`` 0..1 is the oil left, ``swing`` and ``sway`` how far the lantern hangs out of true (ahead, to the
        right) and ``rush`` how fast that is changing: the oil stays level and the flame trails behind. ``lit`` is how
        much flame there is besides (0 puts it out), ``ember`` how much the wick still glows."""
        fuel = min(1.0, max(0.0, fuel))
        hang = m3.rotate_x(swing) @ m3.rotate_z(sway)
        out = [(m, mat, hang, None) for m, mat in ((self.foot, self.brass), (self.burner, self.brass), (self.cap, self.brass), (self.cage, self.brass), (self.bail, self.dark), (self.handle, self.grip), (self.wickm, self.wick))]
        if fuel > 0.004:
            # level oil in a leaning tank: its top is cut askew, and so is its foot, down inside the brass
            level = m3.identity()
            level[1, 0], level[1, 2] = -math.tan(sway) * 0.9, math.tan(swing) * 0.9
            under = min(0.024, 0.06 * math.hypot(level[1, 0], level[1, 2]))
            out.append((self.fill, self.oil, hang @ m3.translate(0, -0.396 - under, 0) @ level @ m3.scale(1, 0.066 * fuel + under, 1), None))
        size = lit * (0.42 + 0.58 * fuel ** 0.6)
        if size > 0.02:
            low = max(0.0, 1.0 - fuel / 0.2)                                      # with little oil left it gulps
            flick = 1 + 0.07 * math.sin(t * 13.1) + 0.05 * math.sin(t * 29.7 + 1) + 0.3 * low * math.sin(t * 17.0) * math.sin(t * 5.3 + 1.0)
            ahead, aside = (max(-0.7, min(0.7, 0.085 * v)) for v in rush)
            lean = m3.rotate_z(0.07 * math.sin(t * 7.3) - sway * 0.8 + aside) @ m3.rotate_x(-swing * 0.8 + ahead)
            at = hang @ m3.translate(0, -0.265, 0) @ lean
            out.append((self.tongue, self.flame, at @ m3.scale(1.0 * size, 0.074 * size * flick, 1.0 * size), None))
            out.append((self.tongue, self.heart, at @ m3.translate(0, 0.004, 0) @ m3.scale(0.56 * size, 0.046 * size * flick, 0.56 * size), None))
        if ember > 0.01:
            out.append((self.tip, self.ember, hang, (ember, ember, ember, 1.0)))
        out += [(self.tank, self.glass, hang, None), (self.chimney, self.glass, hang, None)]
        if hand:
            out += [(self.fist, self.leather, m3.identity(), None), (self.cuff, self.leather, m3.identity(), None),
                    (self.band, self.hem, m3.identity(), None), (self.sleeve, self.wool, m3.identity(), None)]
        return out


# ---------------------------------------------------------------------------- the crystals
def _gem(r: float, h: float, tip: float, seed: int, foot: float = 0.0):
    """One six-sided crystal, not quite regular, pointed at the top (and at the foot, if it has one)."""
    rng = np.random.default_rng(seed)
    a = np.arange(6) / 6 * math.tau + rng.uniform(-0.12, 0.12, 6)
    k = rng.uniform(0.86, 1.1, 6)
    ring = lambda y, s: np.stack([np.cos(a) * r * k * s, y + rng.uniform(-0.05, 0.05, 6) * tip, -np.sin(a) * r * k * s], axis=1)  # noqa: E731
    low, high = ring(foot, 0.92), ring(h - tip, 1.0)
    top, bottom = np.array([rng.uniform(-0.2, 0.2) * r, h, rng.uniform(-0.2, 0.2) * r]), np.array([0.0, 0.0, 0.0])
    tri = []
    for i in range(6):
        j = (i + 1) % 6
        tri += [low[i], low[j], high[j], low[i], high[j], high[i], high[i], high[j], top, low[j], low[i], bottom]
    p = np.array(tri, F32)
    return mesh.MeshData(p, None, p[:, :2] / 0.4, np.arange(len(p)))


class Crystals(Figure):
    """Small ones are a single cyan crystal; large ones a cluster in amber, so their shape tells them apart too. The
    origin is the middle of the crystal, which floats."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.shell, self.core = [], []
        one = _gem(0.115, 0.52, 0.17, 3, 0.13).transformed(m3.translate(0, -0.26, 0))
        heart = _gem(0.058, 0.36, 0.14, 4, 0.09).transformed(m3.translate(0, -0.18, 0))
        big, hearts = [_gem(0.125, 0.66, 0.2, 7, 0.1)], [_gem(0.066, 0.5, 0.16, 8, 0.1)]
        for i, (lean, h, r) in enumerate(((0.62, 0.42, 0.075), (0.75, 0.36, 0.07), (0.56, 0.47, 0.082), (0.85, 0.3, 0.06), (0.7, 0.38, 0.072))):
            m = m3.translate(0, 0.08, 0) @ m3.rotate_y(i / 5 * math.tau + 0.3) @ m3.rotate_z(-lean)
            big.append(_gem(r, h, h * 0.32, 20 + i, 0.05).transformed(m))
            hearts.append(_gem(r * 0.5, h * 0.72, h * 0.26, 30 + i, 0.05).transformed(m))
        drop = m3.translate(0, -0.3, 0)
        self.shells = [self.mk(one), self.mk(mesh.merge(big).transformed(drop))]
        self.hearts = [self.mk(heart), self.mk(mesh.merge(hearts).transformed(drop))]
        chips = [_gem(0.022, 0.085, 0.034, 40 + i, 0.02).transformed(m3.rotate_y(i / 3 * math.tau) @ m3.translate(0.27, 0, 0) @ m3.rotate_z(0.4 * (i - 1))) for i in range(3)]
        self.chips = self.mk(mesh.merge(chips))
        self.shell, self.core = [], []
        for c, deep in ((CYAN, (10, 92, 150)), (AMBER, (190, 88, 8))):
            pale = tuple(int(255 - (255 - v) * 0.35) for v in c)
            self.shell.append(Material("crystal", base_color=deep, alpha=0.46, roughness=0.07, alpha_mode="blend", casts_shadow=False, emissive=c, emissive_strength=0.42,
                                       rim=pale, rim_strength=2.1, rim_power=2.2))
            self.core.append(Material("crystal_heart", base_color=(0, 0, 0), emissive=c, emissive_strength=2.1, casts_shadow=False))

    def pose(self, kind: int, t: float = 0.0, seed: float = 0.0, wake: float = 0.0, spun: float = 0.0) -> list:
        """``kind`` 0 is small and 1 large; ``seed`` sets where it is in its slow bob and turn. One that has noticed
        you (``wake``, 0 to 1) shines brighter and flings its chips out; ``spun`` is how far it has turned besides."""
        bob = m3.translate(0, 0.05 * math.sin(t * 1.9 + seed * 3) + 0.04 * wake, 0)
        turn = bob @ m3.rotate_y(t * 0.55 + seed + spun) @ m3.rotate_z(0.1)
        chips = bob @ m3.rotate_y(-t * 0.9 + seed - spun * 1.6) @ m3.scale(1 + 0.3 * wake, 1.0, 1 + 0.3 * wake)
        k = 1 + 0.55 * wake
        glow = None if wake <= 0 else (k, k, k, 1.0)
        return [(self.hearts[kind], self.core[kind], turn, glow), (self.chips, self.core[kind], chips, glow), (self.shells[kind], self.shell[kind], turn, None)]


# ---------------------------------------------------------------------------- the portal
_GLYPHS = (((0, -1, 0, 1), (0, 1, 0.7, 0.4)), ((-0.5, -1, -0.5, 1), (0.5, -1, 0.5, 1), (-0.5, 0.2, 0.5, -0.2)), ((-0.5, -1, 0, 1), (0, 1, 0.5, -1)), ((0, -1, 0, 1), (-0.6, 0.5, 0, 0), (0.6, 0.5, 0, 0)),
           ((-0.5, -1, 0.5, 0), (0.5, 0, -0.5, 1)), ((-0.5, 0.9, 0.5, 0.9), (0, 0.9, 0, -1)), ((-0.5, -1, 0.5, 1), (-0.5, 1, 0.5, -1)), ((0, -1, 0, 1), (0, 0.2, 0.6, -0.4), (0, 0.8, 0.6, 0.2)))


def _runes(radius: float, count: int, size: float, seed: int, wide: float):
    """Glyphs cut into both flat sides of a hoop lying round y."""
    rng = np.random.default_rng(seed)
    parts = []
    for i in range(count):
        a = (i + 0.5) / count * math.tau
        for x0, y0, x1, y1 in _GLYPHS[rng.integers(len(_GLYPHS))]:
            p, q = np.array([x0, y0]) * size * (0.55, 0.5), np.array([x1, y1]) * size * (0.55, 0.5)
            long = float(np.linalg.norm(q - p))
            at = (p + q) / 2
            bar = mesh.box(long + 0.006, wide + 0.006, 0.0085)
            m = m3.rotate_y(a) @ m3.translate(radius, 0, 0) @ m3.rotate_y(math.pi / 2) @ m3.translate(at[0], 0, at[1]) @ m3.rotate_y(-math.atan2(q[1] - p[1], q[0] - p[0]))
            parts.append(bar.transformed(m))
    return mesh.merge(parts)


def swirl(size: int = 512, seed: int = 9) -> np.ndarray:
    """The light in the portal: bright threads winding round a ball."""
    w, h = size, size // 2
    a = procedural.fbm(w, h, 4, 4, 0.55, seed)
    y, x = np.mgrid[0:h, 0:w]
    xx = (x + (a * 130 + 60 * np.sin(y / h * math.pi * 2)).astype(int)) % w
    yy = np.clip(y + (procedural.fbm(w, h, 5, 3, 0.5, seed + 1) * 50 - 25).astype(int), 0, h - 1)
    b = procedural.fbm(w, h, 7, 4, 0.5, seed + 2)[yy, xx]
    thread = np.clip(1 - np.abs(b - 0.5) * 9, 0, 1) ** 1.6
    k = np.clip(0.02 + 0.5 * a + 0.8 * thread, 0, 1)
    return procedural.colorize(k, [(0.0, (8, 22, 96)), (0.35, (36, 92, 214)), (0.65, (126, 190, 255)), (1.0, (248, 252, 255))])


CORE_Y = 1.42                  # the middle of the portal, above the floor
RING = 0.98                    # its outer ring


def _lean(m: np.ndarray, way: tuple, k: float) -> np.ndarray:
    """A turned ring (its axle along y), turned the share ``k`` of the way until its axle lies along ``way``."""
    axle = m[:3, 1] / np.linalg.norm(m[:3, 1])
    way = np.asarray(way) / np.linalg.norm(way)
    way = way if axle @ way >= 0 else -way                  # either end will do: the nearer one
    pivot = np.cross(axle, way)
    s = float(np.linalg.norm(pivot))
    return m if s < 1e-6 else m3.rotate_axis(pivot / s, math.atan2(s, float(axle @ way)) * k) @ m


class Portal(Figure):
    """An armillary on a round stone step. The origin is on the floor, in the middle of its cell. ``stone`` is the
    step's own surface: (colour, normals, ...) textures, as ``art3d.Kit.picture`` gives them."""

    def __init__(self, ctx=None, stone=(None, None)):
        super().__init__(ctx)
        self.bronze = Material("bronze", base_color=(186, 142, 88), metallic=0.45, roughness=0.42)
        self.rune = Material("rune", base_color=(20, 40, 80), emissive=(96, 168, 255), emissive_strength=2.6, casts_shadow=False)
        self.step = Material("step", base_color=(150, 152, 166), roughness=0.7, base_color_tex=stone[0], normal_tex=stone[1])
        light = textures.Later(ctx, swirl(), repeat=True, bleed=False, name="swirl") if ctx is not None else None
        self.ball = Material("portal", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_tex=light, emissive_strength=2.5, casts_shadow=False)
        self.veil = Material("veil", base_color=(20, 50, 130), alpha=0.16, alpha_mode="blend", roughness=0.1, casts_shadow=False, emissive=PORTAL, emissive_tex=light, emissive_strength=0.5,
                             rim=(176, 212, 255), rim_strength=2.4, rim_power=2.0)
        sizes = ((RING, 0.105, 0.05), (0.8, 0.09, 0.04), (0.64, 0.075, 0.034))
        self.rings, self.runes = [], []
        for i, (r, wide, thick) in enumerate(sizes):
            pins = [mesh.cylinder(0.022, 0.12, 12).transformed(m3.rotate_y(a) @ m3.translate(r - 0.06, 0, 0) @ m3.rotate_z(math.pi / 2)) for a in (math.pi / 2 * (i % 2), math.pi / 2 * (i % 2) + math.pi)]
            self.rings.append(self.mk(mesh.merge([_band(r, thick, wide), *pins])))
            self.runes.append(self.mk(_runes(r, (26, 21, 16)[i], wide * 0.8, 60 + i, thick)))
        self.core = self.mk(mesh.sphere(0.36, 40, 20))
        self.shell = self.mk(mesh.sphere(0.43, 40, 20))
        self.dais = self.mk(mesh.merge([revolve([(0.0001, -0.05), (0.96, -0.05), (0.96, 0.045), (0.945, 0.06), (0.0001, 0.06)][::1]), revolve([(0.0001, 0.0), (0.76, 0.0), (0.76, 0.125), (0.745, 0.14), (0.0001, 0.14)])]))
        arms = []
        for i in range(3):
            a = np.linspace(-1.15, -0.32, 9)
            r = RING + 0.075
            line = np.stack([np.cos(a) * r, CORE_Y + np.sin(a) * r, a * 0], axis=1)
            line = np.concatenate([[[0.52, 0.1, 0]], line])
            arms.append(mesh.sweep(line, np.array([0.05, 0.042, *np.linspace(0.036, 0.018, 8)]), 10).transformed(m3.rotate_y(i / 3 * math.tau + 0.4)))
        self.arms = self.mk(mesh.merge(arms))

    def turns(self, t: float) -> list:
        """How each ring stands at a time: slow, each about its own axis, carried by the one outside it."""
        a = m3.rotate_y(t * 0.22) @ m3.rotate_x(math.pi / 2 + 0.34 * math.sin(t * 0.31))
        b = a @ m3.rotate_x(t * 0.47)
        c = b @ m3.rotate_z(t * 0.63 + 1.0)
        return [a, b, c]

    def pose(self, t: float = 0.0, power: float = 1.0, opening: float = 0.0, toward: tuple = (1.0, 0.0), pulse: float = 0.0) -> list:
        """``pulse`` (0 to 1) is a breath of light, as it calls. ``opening`` (0 to 1) turns the rings square to someone coming in along ``toward`` (x, z), and lets them grow
        until there is room to go through."""
        up = m3.translate(0, CORE_Y, 0)
        out = [(self.dais, self.step, m3.identity(), None), (self.arms, self.bronze, m3.identity(), None)]
        turns = self.turns(t)
        if opening > 0:
            grow = m3.scale(1 + 0.9 * opening)
            turns = [_lean(m, (toward[0], 0.0, toward[1]), opening) @ grow for m in turns]
        for ring, runes, m in zip(self.rings, self.runes, turns, strict=True):
            out += [(ring, self.bronze, up @ m, None), (runes, self.rune, up @ m, None if pulse <= 0.01 else (1 + 0.8 * pulse,) * 3 + (1.0,))]
        k = power * (1 + 0.05 * math.sin(t * 2.3) + 0.4 * pulse)
        size = 1 + 0.02 * math.sin(t * 1.7) + 0.06 * pulse
        out.append((self.core, self.ball, up @ m3.rotate_x(0.4) @ m3.rotate_y(t * 0.8) @ m3.scale(size), (k, k, k, 1.0)))
        out.append((self.shell, self.veil, up @ m3.rotate_z(-0.5) @ m3.rotate_y(-t * 0.5) @ m3.scale(size), None))
        return out
