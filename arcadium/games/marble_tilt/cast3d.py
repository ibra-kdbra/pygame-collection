"""The things on Marble Garden's lawns: the marble, the gems, the toadstools, the flags, the cup and the plates.

Each has a ``pose`` that gives its pieces as (mesh, material, matrix, tint), ready for ``Renderer3D.draw``, standing on
a lawn at y = 0. Without an OpenGL context the meshes are plain data, so tests can measure them. Units are metres and
one cell of a course is one metre: everything is as big as the game's own physics says.

Colours carry the same meanings as in the classic window: the red ball is the player, cyan is a gem, amber hurries the
marble along, gold is the way out, and a checkpoint turns from pink to green.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, procedural, textures
from ...engine.figure import Figure, lay
from ...engine.material import Material, srgb_to_linear
from ...engine.mesh import revolve
from . import physics
from . import surfaces3d as sf

F32 = np.float32
CRIMSON, CREAM, GOLD = (214, 22, 52), (255, 238, 208), (255, 186, 62)
GEM, AMBER, CUP = (90, 226, 246), (255, 164, 40), (255, 206, 92)
PINK, GREEN = (240, 112, 184), (92, 232, 134)
CAP = (255, 126, 30)
R = physics.R                                       # the marble's radius
GEM_AT = 0.36                                       # how high a gem floats
BACK = 0.3                                          # how far the masts lean back, to show their flags to the camera
MAST, PIN = 0.95, 1.35                              # the height of a checkpoint's flag and of the cup's


def _tex(ctx, img, **kw):
    return None if ctx is None else textures.Later(ctx, img, **kw)


def disc(radius: float, y: float = 0.0, sides: int = 40, inner: float = 0.0) -> mesh.MeshData:
    """A flat disc (or ring) facing up, its picture fitted to it."""
    a = np.linspace(0, math.tau, sides + 1)
    c, s = np.cos(a), np.sin(a)
    rim = np.stack([c * radius, np.full(sides + 1, y), s * radius], axis=1)
    mid = np.stack([c * inner, np.full(sides + 1, y), s * inner], axis=1)
    p = np.concatenate([mid, rim])
    k = np.arange(sides)
    n = sides + 1
    idx = np.stack([k, k + n + 1, k + n, k, k + 1, k + n + 1], axis=1).reshape(-1)
    uv = p[:, [0, 2]] / radius * 0.5 + 0.5
    return mesh.MeshData(p, np.tile(F32([[0, 1, 0]]), (len(p), 1)), uv, idx.astype(np.uint32))


def _faceted(points, faces) -> mesh.MeshData:
    """A solid with flat faces, each a list of corners in order; three vertices to every triangle."""
    tri = np.array([[points[f[0]], points[f[k]], points[f[k + 1]]] for f in faces for k in range(1, len(f) - 1)], np.float64)
    wrong = (np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]) * (tri.mean(axis=1) - tri.mean(axis=(0, 1)))).sum(axis=1) < 0
    tri[wrong] = tri[wrong][:, [0, 2, 1]]
    pos = tri.reshape(-1, 3)
    return mesh.MeshData(pos, mesh.flat_normals(pos, np.arange(len(pos))))


# ---------------------------------------------------------------------------- the marble
def swirl(w: int = 512, h: int = 256) -> np.ndarray:
    """The marble's heart: crimson, with cream and gold drawn round it in twisted ribbons."""
    v, u = np.mgrid[0:h, 0:w].astype(F32)
    u, v = u / w * math.tau, (v / h - 0.5) * 2
    wander = (procedural.fbm(w, h, 5, 4, 0.5, 71) - 0.5) * 1.5
    turn = u * 3 + v * 3.4 + wander
    rgb = np.empty((h, w, 3), F32)
    rgb[...] = np.asarray(CRIMSON) / 255
    rgb *= (0.8 + 0.4 * procedural.fbm(w, h, 8, 3, 0.5, 72))[..., None]
    band = np.cos(turn)
    for lo, hi, colour in ((0.62, 0.7, GOLD), (0.74, 0.8, CREAM)):
        k = np.clip((band - lo) / (hi - lo), 0, 1)[..., None]
        rgb = rgb * (1 - k) + np.asarray(colour, F32) / 255 * k
    thread = np.exp(-(((np.cos(turn + 2.4) - 0.96) / 0.03) ** 2))[..., None]
    rgb = rgb * (1 - thread) + np.asarray(CREAM, F32) / 255 * thread
    return sf._rgba(rgb)


class Marble(Figure):
    """A ball of clear glass round a twisted heart. The origin is its middle."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.glass = Material("marble_glass", base_color=(255, 208, 206), alpha_mode="blend", roughness=0.03, refraction=1.5,
                              thickness=R * 2, casts_shadow=False, rim=(255, 226, 220), rim_strength=0.22, rim_power=3.0)
        self.heart = Material("marble_heart", roughness=0.42, base_color_tex=_tex(ctx, swirl(), repeat=True, bleed=False), casts_shadow=False,
                              emissive=CRIMSON, emissive_strength=0.3)
        self.shade = Material("marble_shade", shadow_only=True)
        self.light = Material("caustic", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 96, 84), emissive_strength=0.8,
                              emissive_tex=_tex(ctx, _dark(sf.caustic()), bleed=False), alpha_mode="add")
        self.skin = self.mk(mesh.sphere(R, 48, 28))
        self.core = self.mk(mesh.sphere(R * 0.67, 48, 28))
        self.stand_in = self.mk(mesh.sphere(R * 0.93, 24, 14))
        self.spot = self.mk(disc(R * 0.95))

    def pose(self, turn=None, sun=(0.0, 1.0, 0.0), glow: float = 1.0) -> list:
        """``turn``: how it has rolled (4 x 4). ``sun``: towards the light, for the bright spot in its shadow."""
        turn = m3.identity() if turn is None else turn
        up = max(float(sun[1]), 0.3)
        away = R / up
        spot = (m3.translate(-sun[0] * away, -R + 0.056, -sun[2] * away) @ m3.rotate_y(-math.atan2(sun[2], sun[0])) @ m3.scale(1 / up, 1, 1))
        k = glow
        return [(self.skin, self.glass, turn, None), (self.core, self.heart, turn, None), (self.stand_in, self.shade, m3.identity(), None),
                (self.spot, self.light, spot, (k, k, k, 1.0))]


def _dark(img) -> np.ndarray:
    """A see-through picture turned into light on black, for things that glow."""
    out = img.copy()
    out[..., :3] = (img[..., :3].astype(np.uint16) * img[..., 3:].astype(np.uint16) // 255).astype(np.uint8)
    out[..., 3] = 255
    return out


# ---------------------------------------------------------------------------- the gem
def brilliant(r: float = 0.23, sides: int = 8) -> mesh.MeshData:
    """A brilliant-cut stone: a flat table, a crown of kites, and a pavilion that runs down to a point."""
    a = np.arange(sides) * math.tau / sides
    b = a + math.pi / sides
    ring = lambda ang, rad, y: [(math.cos(t) * rad, y, math.sin(t) * rad) for t in ang]  # noqa: E731
    table, star = ring(a, r * 0.56, r * 0.42), ring(b, r * 0.8, r * 0.27)
    girdle, low = ring(a, r, r * 0.06), ring(a, r, -r * 0.0)
    half = ring(b, r * 0.62, -r * 0.42)
    pts = table + star + girdle + low + half + [(0, -r * 0.98, 0)]
    T, S_, G, L, P, tip = 0, sides, 2 * sides, 3 * sides, 4 * sides, 5 * sides
    faces = [list(range(sides))]
    for i in range(sides):
        j = (i + 1) % sides
        faces += [[T + i, S_ + i, T + j], [T + i, S_ + (i - 1) % sides, G + i, S_ + i], [S_ + i, G + i, G + j], [G + i, G + j, L + j, L + i],
                  [L + i, L + j, P + i], [P + (i - 1) % sides, L + i, P + i, tip]]
    return _faceted(pts, faces)


class Gem(Figure):
    """An aquamarine that turns in the air over the lawn."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.stone = Material("gem", base_color=(96, 232, 255), metallic=0.82, roughness=0.15, emissive=GEM, emissive_strength=0.2)
        self.glow = Material("gem_glow", base_color=(0, 0, 0), roughness=1.0, emissive=GEM, emissive_strength=0.5,
                             emissive_tex=_tex(ctx, _dark(sf.halo()), bleed=False), alpha_mode="add")
        cut = brilliant()
        # a cut stone sends each facet's light its own way: some flash, some go dark
        self.cut = self.mk(cut.shaded(np.repeat(np.random.default_rng(4).choice((0.45, 0.8, 1.1, 1.7), len(cut.positions) // 3 + 1), 3)[: len(cut.positions)]))
        self.pool = self.mk(disc(0.5))

    def pose(self, t: float = 0.0, phase: float = 0.0, taken: float = 0.0) -> list:
        """``taken``: 0 waiting, towards 1 as it is picked up."""
        up = GEM_AT + 0.035 * math.sin(t * 2.2 + phase) + 0.7 * taken
        k = 1.0 - taken
        m = m3.translate(0, up, 0) @ m3.rotate_x(0.42) @ m3.rotate_y(t * 1.5 + phase) @ m3.scale(max(k, 1e-3))
        return [(self.cut, self.stone, m, None), (self.pool, self.glow, m3.translate(0, 0.05, 0), (k, k, k, 1.0))]


# ---------------------------------------------------------------------------- the toadstool
class Toadstool(Figure):
    """A stout toadstool as wide as the game's bumpers, broadest where the marble meets it."""

    WIDE = 0.36

    def __init__(self, ctx=None):
        super().__init__(ctx)
        skin = _tex(ctx, _speckle(), repeat=True, bleed=False)
        self.cap = Material("cap", base_color=CAP, roughness=0.24, base_color_tex=skin, translucency=0.15)
        self.wart = Material("warts", base_color=(255, 248, 232), roughness=0.7)
        self.stalk = Material("stalk", base_color=(244, 228, 198), roughness=0.75)
        self.brass = Material("rail", base_color=(206, 156, 78), metallic=0.95, roughness=0.32)
        w = self.WIDE
        side = [(-1e-4, 0.545), (w * 0.3, 0.535), (w * 0.58, 0.5), (w * 0.82, 0.43), (w * 0.95, 0.35), (w, 0.285), (w * 0.985, 0.245), (w * 0.93, 0.225)]
        self.hat = self.mk(mesh.loft([mesh.ring(max(r, 1e-4), max(r, 1e-4), y, 40) for r, y in side[::-1]], caps=False))
        self.leg = self.mk(mesh.tube([(0.0, 0.17, 0.17), (0.06, 0.185, 0.185), (0.13, 0.15, 0.15), (0.2, 0.125, 0.125), (0.3, 0.125, 0.125)], 24))
        self.frill = self.mk(mesh.tube([(0.165, 0.2, 0.2), (0.178, 0.196, 0.196), (0.2, 0.13, 0.13)], 24))
        rng = np.random.default_rng(12)
        spots = []
        heights = [(0.0, 0.0, 0.085)] + [(0.52, i * math.tau / 5 + 0.3, 0.066) for i in range(5)] + [(0.84, i * math.tau / 9, 0.05) for i in range(9)]
        rs, ys = np.array([p[0] for p in side]) / w, np.array([p[1] for p in side])
        for far, a, size in heights:
            a += rng.uniform(-0.12, 0.12)
            y = float(np.interp(far, rs, ys))
            slope = float(np.interp(far + 0.03, rs, ys) - np.interp(max(far - 0.03, 0), rs, ys)) / (0.06 * w)
            n = np.array([-slope * math.cos(a), 1.0, -slope * math.sin(a)])
            n /= np.linalg.norm(n)
            size *= rng.uniform(0.85, 1.15)
            spots.append(mesh.sphere(1.0, 12, 7).transformed(lay((math.cos(a) * far * w, y, math.sin(a) * far * w), n) @ m3.scale(size, 0.022, size)))
        self.warts = self.mk(mesh.merge(spots))

    def pose(self, squash: float = 0.0, lean=(0.0, 0.0)) -> list:
        """``squash``: how far it is pressed flat by a hit; ``lean``: which way it was pushed."""
        m = m3.rotate_z(-lean[0] * 0.4) @ m3.rotate_x(lean[1] * 0.4) @ m3.scale(1 + 0.12 * squash, 1 - 0.2 * squash, 1 + 0.12 * squash)
        return [(self.hat, self.cap, m, None), (self.warts, self.wart, m, None), (self.leg, self.stalk, m, None), (self.frill, self.stalk, m, None)]


def _speckle(size: int = 128) -> np.ndarray:
    k = 0.82 + 0.3 * (procedural.fbm(size, size, 6, 4, 0.55, 81) - 0.3)
    return sf._rgba(np.clip(k, 0, 1))


# ---------------------------------------------------------------------------- flags
def pennant(long: float, high: float, phase: float, parts: int = 14, wave: float = 0.05) -> mesh.MeshData:
    """A tapering flag flying along +x from its mast, caught at one moment of its waving."""
    u = np.linspace(0, 1, parts + 1)
    push = wave * u ** 0.8 * np.sin(u * 7.0 - phase)
    sag = -0.06 * long * u * u
    half = high * 0.5 * (1 - u) + 0.004
    pos = np.concatenate([np.stack([u * long, sag + half, push], axis=1), np.stack([u * long, sag - half, push], axis=1)])
    slope = np.gradient(push, u * long)
    n = np.stack([-slope, np.zeros(parts + 1), np.ones(parts + 1)], axis=1)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    k = np.arange(parts)
    b = parts + 1
    idx = np.stack([k, k + b, k + 1, k + 1, k + b, k + b + 1], axis=1).reshape(-1)
    uv = np.concatenate([np.stack([u, np.zeros(b)], axis=1), np.stack([u, np.ones(b)], axis=1)])
    return mesh.MeshData(pos, np.tile(n, (2, 1)), uv, idx.astype(np.uint32))


class Flags(Figure):
    """The masts of the checkpoints and the pin by the cup, and the stones they stand on."""

    FRAMES = 16

    def __init__(self, ctx=None):
        super().__init__(ctx)
        cloth = dict(roughness=0.8, double_sided=True, translucency=0.7)
        self.off = Material("flag_pink", base_color=PINK, emissive=PINK, emissive_strength=0.12, **cloth)
        self.on = Material("flag_green", base_color=GREEN, emissive=GREEN, emissive_strength=0.4, **cloth)
        self.gold = Material("flag_gold", base_color=(255, 196, 66), emissive=CUP, emissive_strength=0.25, **cloth)
        self.wood = Material("mast", base_color=(250, 244, 230), roughness=0.45)
        self.brass = Material("knob", base_color=(236, 184, 92), metallic=0.95, roughness=0.25)
        stone, bumps = sf.limestone(256)
        self.stone = Material("roundel", base_color=(244, 238, 226), roughness=0.7, base_color_tex=_tex(ctx, stone, repeat=True, bleed=False), normal_tex=_tex(ctx, bumps, repeat=True, srgb=False, bleed=False))
        self.petal = Material("buds", base_color=(255, 255, 255), roughness=0.7, translucency=0.5, double_sided=True)
        self.heart = Material("bud_hearts", base_color=(255, 220, 110), roughness=0.7)
        self.glow = Material("flag_glow", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=0.4, emissive_tex=_tex(ctx, _dark(sf.halo()), bleed=False), alpha_mode="add")
        turns = [math.tau * i / self.FRAMES for i in range(self.FRAMES)]
        self.small = [self.mk(pennant(0.68, 0.46, p)) for p in turns]
        self.large = [self.mk(pennant(0.95, 0.62, p, wave=0.07)) for p in turns]
        self.mast = self.mk(mesh.tube([(0.0, 0.02, 0.02), (MAST, 0.013, 0.013)], 10))
        self.pin = self.mk(mesh.tube([(0.0, 0.026, 0.026), (PIN, 0.016, 0.016)], 12))
        self.knob = self.mk(mesh.sphere(0.036, 14, 10))
        self.slab = self.mk(mesh.merge([revolve([(0.0001, -0.03), (0.4, -0.03), (0.4, 0.018), (0.385, 0.03), (0.0001, 0.03)], 48),
                                        revolve([(0.25, 0.028), (0.29, 0.028), (0.29, 0.034), (0.285, 0.04), (0.255, 0.04), (0.25, 0.034)], 48)]))
        self.pool = self.mk(disc(0.62))
        petals = []
        for i in range(6):
            a = i * math.tau / 6
            leaf = mesh.sphere(1.0, 8, 5).transformed(m3.rotate_y(a) @ m3.translate(0.028, 0.008, 0) @ m3.rotate_z(0.35) @ m3.scale(0.03, 0.007, 0.017))
            petals.append(leaf)
        self.bloom = self.mk(mesh.merge(petals))
        self.eye = self.mk(mesh.sphere(0.014, 8, 6))

    def _flag(self, frames, material, t: float, height: float, high: float, turn: float) -> tuple:
        at = m3.translate(0, height - high * 0.62, 0) @ m3.rotate_y(turn)
        return frames[int(t * 14) % self.FRAMES], material, at, None

    def checkpoint(self, t: float = 0.0, lit: float = 0.0, bend=(0.0, 0.0)) -> list:
        """``lit``: 0 waiting, 1 reached. The buds round the stone open as it is."""
        lean = m3.translate(0, 0, -0.44) @ m3.rotate_x(bend[1] - BACK) @ m3.rotate_z(-bend[0])
        on = lit > 0.5
        out = [(self.slab, self.stone, m3.identity(), None), (self.mast, self.wood, lean, None), (self.knob, self.brass, lean @ m3.translate(0, MAST + 0.02, 0), None)]
        frame, mat, at, _ = self._flag(self.small, self.on if on else self.off, t, MAST, 0.46, -0.16 + 0.05 * math.sin(t * 1.3))
        out.append((frame, mat, lean @ at, None))
        colour = np.array(_lin(PINK)) * (1 - lit) + np.array(_lin((214, 255, 222))) * lit
        size = 0.75 + 0.75 * lit
        for i in range(12):
            a = (i + 0.5) * math.tau / 12
            m = m3.translate(math.cos(a) * 0.445, 0.05, math.sin(a) * 0.445) @ m3.rotate_y(a * 2.3) @ m3.scale(size)
            out += [(self.bloom, self.petal, m, (*colour, 1.0)), (self.eye, self.heart, m @ m3.translate(0, 0.012, 0), None)]
        k = 0.35 + 0.9 * lit
        glow = np.array(_lin(GREEN if on else PINK)) * k
        out.append((self.pool, self.glow, m3.translate(0, 0.055, 0), (*glow, 1.0)))
        return out

    def cup(self, t: float = 0.0, bend=(0.0, 0.0)) -> list:
        """The gold pennant on its pin at the back of the cup."""
        at = m3.translate(0, 0, -0.52) @ m3.rotate_x(bend[1] - BACK) @ m3.rotate_z(-bend[0])
        frame, mat, m, _ = self._flag(self.large, self.gold, t, PIN, 0.62, -0.14 + 0.05 * math.sin(t * 1.1))
        return [(self.pin, self.wood, at, None), (self.knob, self.brass, at @ m3.translate(0, PIN + 0.02, 0) @ m3.scale(1.25), None), (frame, mat, at @ m, None)]


def _lin(colour) -> tuple:
    return tuple(srgb_to_linear(c) for c in colour)


# ---------------------------------------------------------------------------- the cup, the plates, the start
class Cup(Figure):
    """The golden cup the marble has to drop into."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.gold = Material("cup", base_color=(255, 200, 92), metallic=1.0, roughness=0.2)
        self.inside = Material("cup_inside", base_color=(236, 160, 50), metallic=0.85, roughness=0.38, emissive=(255, 150, 40), emissive_strength=0.5)
        self.glow = Material("cup_glow", base_color=(0, 0, 0), roughness=1.0, emissive=CUP, emissive_strength=0.75, emissive_tex=_tex(ctx, _dark(sf.halo()), bleed=False), alpha_mode="add")
        r = 0.345
        self.lip = self.mk(revolve([(r, -0.05), (0.475, -0.05), (0.475, 0.012), (0.46, 0.03), (0.42, 0.045), (0.375, 0.04), (r + 0.004, 0.02), (r, 0.0)], 64))
        # the bowl, seen from above: down its side and across the bottom
        steps = [(r, 0.0), (r, -0.3), (r * 0.94, -0.4), (r * 0.8, -0.46), (r * 0.55, -0.49), (1e-4, -0.5)]
        a = np.linspace(0, math.tau, 49)
        pos, nor = [], []
        for i, (rad, y) in enumerate(steps):
            (r0, y0), (r1, y1) = steps[max(0, i - 1)], steps[min(len(steps) - 1, i + 1)]
            tan = np.array([r1 - r0, y1 - y0])
            n = np.array([tan[1], -tan[0]]) / np.linalg.norm(tan)
            pos.append(np.stack([np.cos(a) * rad, np.full(49, y), np.sin(a) * rad], axis=1))
            nor.append(np.stack([np.cos(a) * n[0], np.full(49, n[1]), np.sin(a) * n[0]], axis=1))
        pos, nor = np.concatenate(pos), np.concatenate(nor)
        k = (np.arange(len(steps) - 1)[:, None] * 49 + np.arange(48)[None]).reshape(-1)
        idx = np.stack([k, k + 1, k + 49, k + 1, k + 50, k + 49], axis=1).reshape(-1)
        self.bowl = self.mk(mesh.MeshData(pos, nor, None, _facing(pos, nor, idx)))
        self.pool = self.mk(disc(0.95))

    def pose(self, t: float = 0.0, home: float = 0.0) -> list:
        """``home``: 1 when there is nothing left to do but come here."""
        k = 0.85 + 0.15 * math.sin(t * 2.4) + home * (0.9 + 0.5 * math.sin(t * 4.8))
        return [(self.lip, self.gold, m3.identity(), None), (self.bowl, self.inside, m3.identity(), None),
                (self.pool, self.glow, m3.translate(0, 0.06, 0), (k, k, k, 1.0))]


def _facing(pos, nor, idx) -> np.ndarray:
    """The same triangles, each wound to face the way its normals point."""
    q = np.asarray(idx, np.uint32).reshape(-1, 3).copy()
    p = pos[q]
    wrong = (np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) * nor[q[:, 0]]).sum(axis=1) < 0
    q[wrong] = q[wrong][:, [0, 2, 1]]
    return q.reshape(-1)


def arrowhead(wide: float, thick: float, high: float, point: float = 0.55):
    """A chevron lying on the ground and pointing along +x."""
    w, p = wide / 2, wide * point / 2
    out = [(-p - thick / 2, w), (-p + thick / 2, w), (p + thick / 2, 0), (-p + thick / 2, -w), (-p - thick / 2, -w), (p - thick / 2, 0)]
    return mesh.merge(mesh.extrude(out, high, 0.004)).transformed(m3.rotate_x(-math.pi / 2))


class Plates(Figure):
    """The amber plates that hurry the marble along, and the brass arrows under the water."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.brass = Material("plate", base_color=(196, 146, 74), metallic=0.95, roughness=0.36)
        self.dark = Material("plate_bed", base_color=(58, 38, 26), metallic=0.4, roughness=0.55)
        self.lit = Material("plate_light", base_color=(255, 170, 60), roughness=0.4, emissive=AMBER, emissive_strength=2.4)
        frame = []
        o, i, y = 0.44, 0.385, 0.036
        for s in (-1, 1):
            frame += [mesh.box(2 * o, y + 0.02, o - i).transformed(m3.translate(0, (y - 0.02) / 2, s * (o + i) / 2)), mesh.box(o - i, y + 0.02, 2 * i).transformed(m3.translate(s * (o + i) / 2, (y - 0.02) / 2, 0))]
        self.frame = self.mk(mesh.merge(frame))
        self.bed = self.mk(mesh.box(2 * i, 0.04, 2 * i).transformed(m3.translate(0, 0.0, 0)))
        self.arrow = self.mk(arrowhead(0.5, 0.11, 0.022))
        self.sunk = self.mk(arrowhead(0.46, 0.12, 0.012))

    def pose(self, way, t: float = 0.0) -> list:
        """``way``: the direction (x, z) it pushes in."""
        turn = m3.rotate_y(-math.atan2(way[1], way[0]))
        out = [(self.frame, self.brass, m3.identity(), None), (self.bed, self.dark, m3.identity(), None)]
        for k in range(3):
            glow = 0.35 + 0.9 * max(0.0, math.sin(t * 7.0 - k * 1.5)) ** 2
            out.append((self.arrow, self.lit, turn @ m3.translate(-0.23 + 0.21 * k, 0.03, 0), (glow, glow, glow, 1.0)))
        return out

    def under_water(self, way, y: float) -> list:
        return [(self.sunk, self.brass, m3.translate(0, y, 0) @ m3.rotate_y(-math.atan2(way[1], way[0])), None)]
