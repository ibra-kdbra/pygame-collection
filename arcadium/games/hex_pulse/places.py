"""The five places of Hex Pulse, made in code: the same six-sided floor everywhere, and each time another world round it.

``Place`` holds what one is made of and how it is lit, and can be made on a background thread; ``Walls`` builds the rings that close in, which change their shape
in every frame. Lengths are metres; the game's own units come in through ``UNIT``.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.environment import Environment, _float_texture, equirect_dirs
from ...engine.material import Material
from ...engine.renderer3d import Fog, PointLight
from .render import ORBIT
from .track import PLACES

T = math.tan(math.pi / 6)
SIXTH = math.pi / 3
FLOOR = 10.0                     # from the middle to a side of the floor
UNIT = ORBIT / 2.05              # so many of the game's units make a metre


# ---------------------------------------------------------------------------- shapes
def noise(n: int, power: float, seed: int, stretch: float = 1.0) -> np.ndarray:
    """Seamless noise from 0 to 1; the higher ``power``, the softer."""
    rng = np.random.default_rng(seed)
    f = np.hypot(np.fft.fftfreq(n)[:, None] * stretch, np.fft.rfftfreq(n)[None]) * n
    f[0, 0] = 1
    x = np.fft.irfft2(np.fft.rfft2(rng.normal(size=(n, n))) / f ** power, (n, n))
    x = (x - x.mean()) / x.std()
    return np.clip(x * 0.2 + 0.5, 0, 1)


def oriented(p, n, uv) -> mesh.MeshData:
    """Loose triangles, each turned so that its front is where its normal points."""
    p, n, uv = (np.asarray(v, np.float64) for v in (p, n, uv))
    i = np.arange(len(p), dtype=np.uint32).reshape(-1, 3)
    face = np.cross(p[i[:, 1]] - p[i[:, 0]], p[i[:, 2]] - p[i[:, 0]])
    back = (face * n[i[:, 0]]).sum(axis=1) < 0
    i[back] = i[back][:, ::-1]
    return mesh.MeshData(p, n, uv, i.reshape(-1))


def band(profile, kinds, sides, turn: float = 0.0, cut: int = 1, rough=None, caps: str | None = None, lift=None, flat: bool = False) -> dict:
    """A moulding laid along sides of a hexagon and mitred at its corners: ``profile`` is (distance from the middle,
    height) from its inner foot over the top to its outer foot, ``kinds`` the material of each stretch.

    ``cut`` divides a side into that many blocks and ``rough`` (metres, seed) knocks them about. Where the next side
    has none, the end is closed with ``caps``. ``flat``: level parts take their picture straight from
    above, so that it runs on from side to side. Returns the triangles by material."""
    prof = np.asarray(profile, np.float64)
    out: dict = {}
    along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(prof, axis=0).T))])
    us = np.linspace(-1, 1, cut + 1)
    for s in sides:
        a = (s + 0.5) * SIXTH + turn
        c, d = math.cos(a), math.sin(a)
        up = 0.0 if lift is None else lift[s]
        r = np.repeat(prof[:, 0:1], cut + 1, 1)
        y = np.repeat(prof[:, 1:2], cut + 1, 1) + up
        z = r * T * us[None]
        if rough:
            rng = np.random.default_rng(rough[1] * 7 + s)
            j = rng.normal(0, rough[0], (3, *r.shape))
            j[:, :, 0] = j[:, :, -1] = 0                       # the ends stay where the rules have them
            j[:, 0] = j[:, -1] = 0
            r, y, z = r + j[0] * 0.5, y + j[1], z + j[2]
        world = np.stack([c * r - d * z, y, d * r + c * z], -1)
        for k, kind in enumerate(kinds):
            if kind is None:
                continue
            p00, p01, p10, p11 = world[k, :-1], world[k, 1:], world[k + 1, :-1], world[k + 1, 1:]
            tri = np.stack([p00, p01, p11, p00, p11, p10], 1).reshape(-1, 3)
            z0, z1, w0, w1 = z[k, :-1], z[k, 1:], z[k + 1, :-1], z[k + 1, 1:]
            v0, v1 = np.full(cut, along[k] + prof[0, 0]), np.full(cut, along[k + 1] + prof[0, 0])
            uv = np.stack([np.stack(q, -1) for q in ((z0, v0), (z1, v0), (w1, v1), (z0, v0), (w1, v1), (w0, v1))], 1).reshape(-1, 2)
            dr, dy = prof[k + 1] - prof[k]
            if flat and dy == 0:
                uv = tri[:, [0, 2]]
            want = np.array([-dy * c, dr, -dy * d])
            e = tri.reshape(-1, 3, 3)
            n = np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0])
            n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
            n *= np.where((n @ want) < 0, -1, 1)[:, None]
            out.setdefault(kind, []).append((tri, np.repeat(n, 3, 0), uv))
        if caps:
            for side, col in ((-1, 0), (1, -1)):
                if (s + side) % 6 in sides:
                    continue
                edge = world[:, col]
                mid = edge.mean(0)
                tri = np.stack([np.repeat(mid[None], len(edge), 0), edge, np.roll(edge, -1, 0)], 1).reshape(-1, 3)
                n = np.array([c * -T - d * side, 0, d * -T + c * side])
                n /= np.linalg.norm(n)
                q = np.stack([np.hypot(tri[:, 0], tri[:, 2]), tri[:, 1]], -1)
                out.setdefault(caps, []).append((tri, np.repeat(n[None], len(tri), 0), q))
    return {k: oriented(*(np.concatenate(q) for q in zip(*v, strict=True))) for k, v in out.items()}


def wheel(teeth: int, r: float, thick: float, spokes: int = 6, hole: float = 0.18) -> mesh.MeshData:
    """A clock's wheel lying flat, its teeth, rim and spokes one piece."""
    parts = []
    t = np.arange(teeth * 4) / (teeth * 4) * math.tau
    rad = np.where(np.arange(teeth * 4) % 4 < 2, r, r * (1 - 5.0 / teeth))
    outer = np.stack([np.cos(t + (np.arange(teeth * 4) % 2) * 0.0) * rad, np.sin(t) * rad], -1)
    inner = r * (1 - 5.0 / teeth) * 0.84
    n = len(outer)
    ring = np.stack([np.cos(t), np.sin(t)], -1) * inner
    tri, nor = [], []

    def quad(a, b, c, d, nn):
        tri.extend((a, b, c, a, c, d))
        nor.extend([nn] * 6)

    h = thick / 2
    for i in range(n):
        k = (i + 1) % n
        a, b, c, d = outer[i], outer[k], ring[k], ring[i]
        quad((a[0], h, a[1]), (b[0], h, b[1]), (c[0], h, c[1]), (d[0], h, d[1]), (0, 1, 0))
        e = np.array([b[1] - a[1], 0, a[0] - b[0]])
        e = e / max(np.linalg.norm(e), 1e-9)
        if e[0] * (a[0] + b[0]) + e[2] * (a[1] + b[1]) < 0 and i % 4 != 1 and i % 4 != 3:
            e = -e
        quad((a[0], h, a[1]), (b[0], h, b[1]), (b[0], -h, b[1]), (a[0], -h, a[1]), tuple(e))
        m = -np.array([d[0] + c[0], 0, d[1] + c[1]])
        m = m / np.linalg.norm(m)
        quad((d[0], h, d[1]), (c[0], h, c[1]), (c[0], -h, c[1]), (d[0], -h, d[1]), tuple(m))
    parts.append(oriented(tri, nor, np.array(tri)[:, [0, 2]]))
    for i in range(spokes):
        a = i / spokes * math.tau
        w = r * 0.07
        parts.append(mesh.box(inner, thick * 0.6, w).transformed(m3.rotate_y(a) @ m3.translate(inner / 2, 0, 0)))
    parts.append(mesh.cylinder(r * hole, thick * 1.5, 48))
    parts.append(mesh.torus(r * hole * 0.98, thick * 0.12, 48, 10).transformed(m3.translate(0, thick * 0.75, 0)))
    return mesh.merge(parts)


# ---------------------------------------------------------------------------- the places
class Place:
    """What a place is made of. ``wall`` is a profile over one metre of thickness: (across, height), and its materials."""

    def __init__(self, ctx, name: str):
        self.name = name
        self.rng = np.random.default_rng(PLACES.index(name) + 3)
        self.ctx = ctx
        self.mat: dict = {}
        self.still: list = []            # (mesh, material name)
        self.many: list = []             # (mesh, material name, matrices, tints)
        self.wheels: list = []           # (mesh, material name, place, turns a second, start)
        self.lights: list = []
        self.cut, self.rough = 1, None
        self.mirror = None
        self.fog = Fog(density=0.0)
        self.post: dict = {}
        self.shine = 0.0                 # how much light a wall sheds, as a share of ``glow``
        self.shadow = 0
        getattr(self, name)()

    # ---- helpers
    def pic(self, rgb, srgb=True):
        return textures.Later(self.ctx, np.clip(np.asarray(rgb) * 255 + 0.5, 0, 255).astype(np.uint8), srgb=srgb, repeat=True, bleed=False)

    def bumps(self, h, k):
        return textures.Later(self.ctx, textures.normal_map_from_height(h, k), srgb=False, repeat=True, bleed=False)

    def grain(self, lo, hi, n, metal=0.0):
        """How rough it is from place to place."""
        g = lo + (hi - lo) * n
        return self.pic(np.stack([g * 0, g, np.full_like(g, metal)], -1), srgb=False)

    def lay(self, *a, **kw):
        for k, d in band(*a, **kw).items():
            self.still.append((mesh.Mesh(self.ctx, d), k))

    def tiles(self, edges, kinds, groove="groove", deep=0.05, lip=0.03, y=0.0):
        """The floor: six-sided rings of stone or metal with a fine joint between them."""
        for i, (a, b) in enumerate(zip(edges, edges[1:], strict=False)):
            k = kinds[i % len(kinds)]
            self.lay([(a, y - deep), (a + lip, y - deep), (a + lip, y - 0.012), (a + lip + 0.012, y), (b - 0.012, y), (b, y - 0.012), (b, y - deep)],
                     (groove, k, k, k, k, k), range(6), flat=True)

    def panorama(self, paint, sun=(0.3, 0.9, 0.2), sun_color=(0, 0, 0), **kw):
        d = equirect_dirs(512, 256).astype(np.float32)
        rgb = np.asarray(paint(d[..., 0], d[..., 1], d[..., 2]), np.float32)
        out = np.ones((256, 512, 4), np.float32)
        out[..., :3] = np.moveaxis(rgb, 0, -1)
        return lambda: Environment(self.ctx, _float_texture(self.ctx, (512, 256), out), sun=sun, sun_color=sun_color, samples=64, **kw)

    @property
    def env(self):
        if callable(self._env):                          # the only part that needs the GPU at once: made at first use
            self._env = self._env()
            self._env.sun_disc = False
        return self._env

    def send(self):
        """Send everything to the GPU bit by bit: a step each time this is asked for more."""
        for m in (*(q[0] for q in self.still), *(q[0] for q in self.many), *(q[0] for q in self.wheels)):
            if not m.uploaded:
                m.upload()
                yield
        for m in self.mat.values():
            for tex in (m.base_color_tex, m.metal_rough_tex, m.normal_tex, m.emissive_tex):
                if tex is not None and not tex.uploaded:
                    tex.upload()
                    yield
        _ = self.env
        yield

    def release(self):
        for m in (*(q[0] for q in self.still), *(q[0] for q in self.many), *(q[0] for q in self.wheels)):
            m.release()
        for m in self.mat.values():
            for tex in (m.base_color_tex, m.metal_rough_tex, m.normal_tex, m.emissive_tex):
                if tex is not None:
                    tex.release()
        if not callable(self._env):
            self._env.release()

    @staticmethod
    def lamp(x, y, z, cx, cz, turn, hw, hl, blur=0.05):
        """A long soft light in the ceiling, one metre up."""
        up = np.maximum(y, 1e-3)
        dx, dz = x / up - cx, z / up - cz
        a, b = dx * math.cos(turn) + dz * math.sin(turn), -dx * math.sin(turn) + dz * math.cos(turn)

        def soft(v, h, w):
            return 1 / (1 + np.exp(np.clip((np.abs(v) - h) / w, -40, 40)))
        return soft(a, hw, blur) * soft(b, hl, blur * 3) * (y > 0.04)

    def columns(self, kinds, r0, r1, size, height, seed, sink=6.0):
        """Six-sided pillars standing close together all round, like cooled lava: ``height(distance, rng)``."""
        rng = np.random.default_rng(seed)
        step = size * math.sqrt(3) * 1.02
        rows = {k: ([], []) for k in kinds}
        reach = int(r1 / (size * 1.5)) + 1
        for i in range(-reach, reach + 1):
            for j in range(-reach, reach + 1):
                x, z = size * 1.5 * i, step * (j + 0.5 * (i % 2))
                a = math.atan2(z, x)
                h = math.hypot(x, z) * math.cos((a % SIXTH) - SIXTH / 2)
                if r0 < h < r1:
                    top = height(h, rng)
                    k = kinds[int(rng.integers(len(kinds)))]
                    rows[k][0].append(m3.translate(x, (top - sink) / 2, z) @ m3.rotate_x(rng.normal(0, 0.012)) @ m3.scale(size * 0.985, top + sink, size * 0.985))
                    v = rng.uniform(0.72, 1.1)
                    rows[k][1].append((v, v, v, 1.0))
        shape = mesh.Mesh(self.ctx, mesh.cylinder(1.0, 1.0, 6))
        for k, (ms, ts) in rows.items():
            if ms:
                self.many.append((shape, k, np.array(ms), np.array(ts)))

    # ---- 1: the way in
    def lacquer(self):
        n = noise(512, 1.6, 1)
        rough = self.grain(0.06, 0.20, n)
        self._env = self.panorama(lambda x, y, z: [0.05 * e + 0.16 * e * np.clip(y, 0, 1) ** 2 + self.lamp(x, y, z, 0.55, 0, 0.12, 0.05, 9) * c + self.lamp(x, y, z, -0.8, 0, -0.18, 0.13, 9) * d + self.lamp(x, y, z, 0.05, 0, -0.5, 0.03, 2.2) * c * 0.5
                                                  for c, d, e in ((7.5, 2.6, 1.0), (6.6, 1.7, 0.45), (8.6, 4.2, 1.5))])
        pink = (255, 40, 120)
        self.mat = {
            "black": Material("black", base_color=(58, 30, 62), roughness=1.0, metal_rough_tex=rough),
            "floor": Material("floor", base_color=(30, 14, 34), roughness=0.9, metal_rough_tex=rough, planar_reflection=0.9),
            "groove": Material("groove", base_color=(0, 0, 0), emissive=pink, emissive_strength=0.9),
            "dim": Material("dim", base_color=(0, 0, 0), emissive=pink, emissive_strength=0.8),
            "neon": Material("neon", base_color=(0, 0, 0), emissive=(255, 44, 122), emissive_strength=4.2),
            "face": Material("face", base_color=(96, 14, 46), roughness=0.10, emissive=(255, 30, 105), emissive_strength=0.42),
            "core": Material("core", base_color=(0, 0, 0), emissive=(255, 120, 170), emissive_strength=6.0)}
        self.mirror = 0.0
        self.tiles([1.0, 2.9, 4.8, 7.2, FLOOR], ("floor",), lip=0.02)
        for k in range(9):                                       # a hall of black steps, each with its line of light
            a, y = FLOOR + 0.5 + 1.7 * k, 0.45 * k
            lift = [0.0 if k < 2 else 0.45 * ((s * 5 + k * 3) % 4 == 0) * (k - 1) for s in range(6)]
            self.lay([(a, y - 1.5), (a, y + 0.42), (a + 0.05, y + 0.47), (a + 1.7, y + 0.47)], ("black", "dim", "black"), range(6), lift=lift)
        self.wall = [(0, 0), (0, 0.62), (0.07, 0.72), (0.93, 0.72), (1, 0.62), (1, 0)], ("face", "neon", "face", "neon", "face")
        self.glow = pink, 30.0
        self.shine = 0.24
        self.post = {"bloom": 0.10, "contrast": 1.03, "vignette": 0.28, "exposure": 1.15}

    # ---- 2: brass and green enamel
    def clockwork(self):
        n, fine = noise(512, 1.2, 2), noise(512, 0.5, 3, 14.0)
        self._env = self.panorama(lambda x, y, z: [0.05 * c * (0.6 + 0.6 * y) + self.lamp(x, y, z, 0.5, -0.3, 0.5, 0.22, 1.4, 0.10) * a + self.lamp(x, y, z, -1.3, 0.4, 0.2, 0.30, 2.0, 0.14) * b
                                                  for c, a, b in ((1.0, 9.0, 3.0), (0.72, 6.6, 2.4), (0.45, 3.6, 1.9))], sun=(0.45, 0.8, -0.35), sun_color=(3.2, 2.5, 1.6))
        brushed = self.grain(0.22, 0.42, fine * 0.6 + n * 0.4, 1.0)
        self.mat = {
            "brass": Material("brass", base_color=(226, 172, 88), metallic=1.0, roughness=1.0, metal_rough_tex=brushed, uv_scale=(0.35, 0.35)),
            "dark": Material("dark", base_color=(98, 66, 38), metallic=1.0, roughness=1.0, metal_rough_tex=brushed, uv_scale=(0.35, 0.35)),
            "steel": Material("steel", base_color=(120, 124, 132), metallic=1.0, roughness=1.0, metal_rough_tex=brushed, uv_scale=(0.35, 0.35)),
            "floor": Material("floor", base_color=(10, 24, 52), roughness=0.13, normal_tex=self.bumps(noise(512, 2.4, 4), 1.2), uv_scale=(0.3, 0.3)),
            "groove": Material("groove", base_color=(226, 172, 88), metallic=1.0, roughness=0.25),
            "enamel": Material("enamel", base_color=(236, 222, 192), roughness=0.16),
            "ivory": Material("ivory", base_color=(238, 228, 206), roughness=0.3),
            "glass": Material("glass", base_color=(0, 0, 0), emissive=(255, 190, 110), emissive_strength=6.0),
            "core": Material("core", base_color=(40, 20, 5), emissive=(255, 170, 70), emissive_strength=5.0)}
        self.tiles([1.0, 2.9, 4.8, 7.2, FLOOR], ("floor",), lip=0.09, deep=0.01)
        self.lay([(FLOOR, -1.6), (FLOOR, 0.16), (FLOOR + 0.12, 0.26), (FLOOR + 0.6, 0.26), (FLOOR + 0.72, 0.16), (FLOOR + 0.72, -0.5), (FLOOR + 0.5, -1.6)],
                 ("brass", "brass", "brass", "brass", "dark", "dark"), range(6))
        marks = [m3.rotate_y(-(i / 60 * math.tau)) @ m3.translate((9.35 if i % 5 else 9.2) / math.cos(((i / 60 * math.tau) % SIXTH) - SIXTH / 2) * 0.985, 0.012, 0)
                 @ m3.scale(0.28 if i % 5 else 0.62, 0.02, 0.05 if i % 5 else 0.11) for i in range(60)]
        self.many.append((mesh.Mesh(self.ctx, mesh.box()), "ivory", np.array(marks), None))
        big = [(40, 6.2, -2.0, 17.0, 0.42, "brass"), (28, 4.4, -1.1, 15.6, 1.30, "dark"), (52, 8.2, -3.4, 18.5, 2.30, "dark"), (34, 5.2, -1.6, 16.2, 3.22, "brass"),
               (44, 6.8, -2.6, 17.2, 4.12, "steel"), (30, 4.7, -1.2, 15.8, 4.98, "brass"), (38, 5.9, -2.9, 17.8, 5.72, "dark"), (22, 3.0, -0.5, 14.2, 0.92, "steel"),
               (20, 2.7, -0.6, 14.0, 2.72, "steel"), (20, 2.7, -0.5, 13.8, 4.55, "brass"), (60, 11.0, -5.5, 24.0, 0.9, "dark"), (60, 11.5, -5.8, 25.0, 3.7, "dark"), (64, 11.0, -5.4, 24.5, 5.3, "steel")]
        for i, (teeth, r, y, far, a, k) in enumerate(big):
            self.wheels.append((mesh.Mesh(self.ctx, wheel(teeth, r, 0.5 + 0.03 * r, 5 + i % 3)), k, (math.cos(a) * far, y, math.sin(a) * far), (1 if i % 2 else -1) * 9.0 / teeth, i))
        self.lay([(9.0, -9.0), (60.0, -9.0)], ("dark",), range(6))
        self.wall = ([(0, 0), (0, 0.16), (0.05, 0.22), (0.05, 0.50), (0.0, 0.56), (0.03, 0.68), (0.12, 0.74), (0.22, 0.74), (0.24, 0.68), (0.76, 0.68), (0.78, 0.74), (0.88, 0.74), (0.97, 0.68), (1, 0.56), (0.95, 0.5), (0.95, 0.2), (1, 0.14), (1, 0)],
                     ("brass",) * 8 + ("enamel",) + ("brass",) * 8)
        for a in range(6):
            q = a * SIXTH
            self.lamps(q, FLOOR / math.cos(SIXTH / 2) + 0.25, 1.5, (255, 180, 100), 26.0)
        self.glow = (255, 170, 80), 10.0
        self.shadow = 2
        self.fog = Fog(density=0.020, height_falloff=0.0, color=(38, 22, 12), sun_scatter=0.0, start=14.0)
        self.post = {"bloom": 0.06, "contrast": 1.05, "exposure": 0.95}

    def lamps(self, q, far, up, colour, power):
        x, z = math.cos(q) * far, math.sin(q) * far
        self.many.append((mesh.Mesh(self.ctx, mesh.cylinder(0.09, 1.0, 20)), "brass", np.array([m3.translate(x, up / 2, z) @ m3.scale(1, up, 1)]), None))
        self.many.append((mesh.Mesh(self.ctx, mesh.sphere(0.24, 32, 16)), "glass", np.array([m3.translate(x, up + 0.18, z)]), None))
        self.lights.append(PointLight((x, up + 0.5, z), colour, power, 11.0, soft=0.6))

    # ---- 3: under the ice
    def ice(self):
        n, veins = noise(512, 2.2, 5), noise(1024, 2.0, 6)
        crack = np.clip(1 - np.abs(veins - 0.5) * 110, 0, 1) ** 2 + 0.6 * np.clip(1 - np.abs(noise(1024, 1.9, 16) - 0.5) * 90, 0, 1) ** 2
        cloud = np.clip((noise(1024, 2.2, 7) - 0.42) * 2.2, 0, 1)
        sun = (-0.62, 0.42, -0.66)

        def paint(x, y, z):
            up = np.clip(y, 0, 1)
            near = np.clip(x * sun[0] + y * sun[1] + z * sun[2], 0, 1)
            base = [(0.95, 0.10), (0.80, 0.24), (0.78, 0.55)]
            return [(a * np.exp(-up * 4.5) + b * (1 - np.exp(-up * 3))) * (y > 0) + (y <= 0) * b * 0.8 + near ** 60 * 6 * c for (a, b), c in zip(base, (1.0, 0.75, 0.5), strict=True)]
        self._env = self.panorama(paint, sun=sun, sun_color=(5.4, 3.9, 2.7))
        ice = np.stack([0.05 + 0.55 * crack + 0.20 * cloud, 0.20 + 0.60 * crack + 0.34 * cloud, 0.34 + 0.6 * crack + 0.36 * cloud], -1)
        self.mat = {
            "floor": Material("floor", base_color=(255, 255, 255), base_color_tex=self.pic(ice), roughness=0.11, normal_tex=self.bumps(n, 1.6), uv_scale=(0.075, 0.075), planar_reflection=0.5),
            "groove": Material("groove", base_color=(200, 232, 250), roughness=0.6),
            "snow": Material("snow", base_color=(236, 243, 252), roughness=0.9, normal_tex=self.bumps(noise(512, 2.0, 9), 9.0), uv_scale=(0.4, 0.4)),
            "pillar": Material("pillar", base_color=(120, 184, 220), roughness=0.28, normal_tex=self.bumps(n, 5.0)),
            "wall": Material("wall", base_color=(120, 212, 240), roughness=0.06, alpha=0.62, alpha_mode="blend", refraction=1.31, thickness=0.7, emissive=(40, 170, 225), emissive_strength=0.28, normal_tex=self.bumps(n, 3.0)),
            "thin": Material("thin", base_color=(214, 244, 255), roughness=0.25, alpha=0.34, alpha_mode="blend", emissive=(255, 255, 255), emissive_strength=0.9,
                             emissive_tex=self.pic(crack[..., None] * [0.75, 0.95, 1.0]), double_sided=True, casts_shadow=False, uv_scale=(0.5, 0.5)),
            "edge": Material("edge", base_color=(240, 250, 255), roughness=0.35, emissive=(150, 225, 255), emissive_strength=0.55),
            "core": Material("core", base_color=(10, 60, 90), emissive=(90, 215, 255), emissive_strength=5.0)}
        self.mirror = 0.0
        self.tiles([1.0, FLOOR], ("floor",))
        self.lay([(FLOOR, -0.3), (FLOOR + 0.1, 0.22), (FLOOR + 0.5, 0.42), (FLOOR + 1.4, 0.5), (FLOOR + 2.4, 0.3)], ("snow",) * 4, range(6), cut=10, rough=(0.06, 4))
        self.columns(("pillar", "snow", "snow"), FLOOR + 1.0, 34.0, 0.95, lambda h, r: 0.3 + (h - FLOOR) * 0.20 + r.uniform(0, 1.0) + max(0, h - 19) * 0.30 * r.uniform(0.4, 1.3), 8)
        self.wall = [(0.04, 0), (0, 0.34), (0.16, 0.80), (0.42, 0.98), (0.78, 0.74), (1, 0.36), (0.97, 0)], ("wall", "wall", "edge", "wall", "wall", "wall")
        self.cut, self.rough = 6, (0.055, 3)
        self.glow = (110, 215, 255), 12.0
        self.shine = 0.16
        self.shadow = 3
        self.fog = Fog(density=0.012, height_falloff=0.03, color=(196, 206, 226), start=16.0)
        self.post = {"bloom": 0.07, "contrast": 1.04, "exposure": 0.82}

    # ---- 4: iron and fire
    def foundry(self):
        n, soft = noise(512, 1.8, 11), noise(512, 2.4, 12)
        crack = np.clip(1 - np.abs(noise(512, 2.0, 13) - 0.5) * 38, 0, 1) ** 2 * np.clip(soft * 2.2 - 0.6, 0, 1)
        crust = np.clip((noise(512, 1.9, 14) - 0.36) * 2.6, 0, 1)
        self._env = self.panorama(lambda x, y, z: [0.055 * c + 0.42 * c * np.exp(-np.abs(y) * 5) + self.lamp(x, y, z, 0.7, 0, 0.1, 0.10, 5, 0.12) * d
                                                  for c, d in ((1.0, 2.6), (0.42, 2.8), (0.30, 3.6))])
        hot = np.stack([0.85 + 0 * n, 0.12 + 0.42 * soft, 0.01 + 0.10 * soft], -1) * (0.10 + 0.90 * crust)[..., None]
        glow = np.stack([crack, crack * 0.26, crack * 0.03], -1)
        self.mat = {
            "floor": Material("floor", base_color=(78, 68, 66), metallic=0.75, roughness=1.0, metal_rough_tex=self.grain(0.34, 0.75, n, 0.75), normal_tex=self.bumps(n, 5.0),
                              emissive=(255, 255, 255), emissive_strength=3.0, emissive_tex=self.pic(glow), uv_scale=(0.16, 0.16)),
            "groove": Material("groove", base_color=(0, 0, 0), emissive=(255, 80, 10), emissive_strength=2.0),
            "iron": Material("iron", base_color=(120, 108, 106), metallic=0.9, roughness=1.0, metal_rough_tex=self.grain(0.35, 0.7, n, 0.9), normal_tex=self.bumps(n, 5.0), uv_scale=(0.3, 0.3)),
            "rock": Material("rock", base_color=(120, 100, 96), roughness=0.55, normal_tex=self.bumps(n, 7.0)),
            "melt": Material("melt", base_color=(10, 4, 2), roughness=0.5, emissive=(255, 255, 255), emissive_strength=3.4, emissive_tex=self.pic(hot), uv_scale=(0.07, 0.07)),
            "hot": Material("hot", base_color=(30, 10, 6), roughness=0.6, emissive=(255, 255, 255), emissive_strength=3.6, emissive_tex=self.pic(np.stack([0.62 + 0.38 * soft, 0.06 + 0.30 * soft ** 1.5, 0.01 + 0.04 * soft], -1)), normal_tex=self.bumps(n, 4.0), uv_scale=(0.35, 0.35)),
            "white": Material("white", base_color=(20, 8, 4), emissive=(255, 176, 74), emissive_strength=5.5),
            "core": Material("core", base_color=(20, 8, 4), emissive=(255, 150, 50), emissive_strength=8.0)}
        self.tiles([1.0, 4.0, 7.0, FLOOR], ("floor",), lip=0.04, deep=0.08)
        for a, y in ((FLOOR, 0.0), (FLOOR + 1.1, -0.5)):         # a rim of cast iron, stepping down to the melt
            self.lay([(a, y - 0.4), (a + 0.02, y + 0.22), (a + 0.12, y + 0.32), (a + 0.9, y + 0.32), (a + 1.02, y + 0.2), (a + 1.1, y - 1.8)], ("iron",) * 5, range(6))
        bolts = [m3.rotate_y(-(s + 0.5) * SIXTH) @ m3.translate(FLOOR + 0.5, 0.33, z) for s in range(6) for z in np.linspace(-5.2, 5.2, 9)]
        self.many.append((mesh.Mesh(self.ctx, mesh.cylinder(0.13, 0.12, 6)), "iron", np.array(bolts), None))
        self.lay([(FLOOR + 1.0, -1.5), (44.0, -1.5)], ("melt",), range(6))
        self.columns(("rock",), FLOOR + 3.4, 36.0, 1.0, lambda h, r: -1.2 + (h - FLOOR - 3) * 0.26 + r.uniform(-1.6, 1.2), 21)
        self.wall = [(0, 0), (0, 0.5), (0.10, 0.70), (0.90, 0.70), (1, 0.5), (1, 0)], ("hot", "white", "hot", "white", "hot")
        self.cut, self.rough = 5, (0.018, 5)
        for a in range(6):
            q = (a + 0.5) * SIXTH
            self.lights.append(PointLight((math.cos(q) * 13, -0.4, math.sin(q) * 13), (255, 90, 20), 46.0, 15.0, soft=1.5, seen=True))
        self.glow = (255, 110, 30), 26.0
        self.shine = 0.16
        self.fog = Fog(density=0.016, height_falloff=0.0, color=(50, 14, 6), start=15.0)
        self.post = {"bloom": 0.10, "contrast": 1.05, "vignette": 0.36}

    # ---- 5: above everything
    def above(self):
        n = noise(512, 1.4, 31)
        sun = (0.55, 0.50, -0.67)

        def paint(x, y, z):
            up = np.clip(np.abs(y), 0, 1)
            near = np.clip(x * sun[0] + y * sun[1] + z * sun[2], 0, 1)
            far = np.exp(-up * 3.6)
            return [far * a + (1 - far) * b + near ** 40 * 5 * c + near ** 4 * 0.25 * c for a, b, c in ((0.95, 0.02, 1.0), (0.56, 0.10, 0.74), (0.46, 0.34, 0.46))]
        self._env = self.panorama(paint, sun=sun, sun_color=(6.2, 4.7, 3.3))
        high = noise(1024, 1.75, 33)
        puff = np.clip((high - 0.52) * 4.6, 0, 1)
        lit = np.clip(0.62 + (high - np.roll(high, (12, -10), (0, 1))) * 5.0 + (high - 0.6) * 1.2, 0, 1)[..., None]
        veil = np.ones((1024, 1024, 4))
        veil[..., :3] = np.array([0.36, 0.42, 0.66]) * (1 - lit) + np.array([1.0, 0.93, 0.84]) * lit
        veil[..., 3] = puff ** 0.8
        vein = np.clip(1 - np.abs(noise(512, 2.0, 34) - 0.5) * 60, 0, 1)[..., None] ** 2
        marble = np.array([0.03, 0.10, 0.27]) + noise(512, 2.4, 36)[..., None] * np.array([0.03, 0.10, 0.22]) + vein * np.array([0.60, 0.44, 0.18])
        self.mat = {
            "floor": Material("floor", base_color=(255, 255, 255), base_color_tex=self.pic(marble), roughness=0.10, uv_scale=(0.12, 0.12), planar_reflection=0.35),
            "groove": Material("groove", base_color=(240, 190, 104), metallic=1.0, roughness=0.18),
            "gold": Material("gold", base_color=(246, 196, 110), metallic=1.0, roughness=0.16),
            "white": Material("white", base_color=(250, 250, 252), roughness=0.18),
            "blue": Material("blue", base_color=(22, 58, 122), roughness=0.10),
            "cloud": Material("cloud", fog=0.0, base_color=(40, 40, 44), base_color_tex=self.pic(veil), roughness=1.0, alpha_mode="blend", double_sided=True, casts_shadow=False, emissive=(255, 255, 255), emissive_strength=1.35, emissive_tex=self.pic(veil[..., :3]), uv_scale=(0.017, 0.017)),
            "core": Material("core", base_color=(60, 40, 10), emissive=(255, 206, 120), emissive_strength=6.0)}
        self.mirror = 0.0
        self.tiles([1.0, 2.9, 4.8, 7.2, FLOOR], ("floor",), lip=0.05, deep=0.008)
        self.lay([(FLOOR, -0.02), (FLOOR + 0.02, 0.10), (FLOOR + 0.16, 0.18), (FLOOR + 0.34, 0.18), (FLOOR + 0.48, 0.08), (FLOOR + 0.5, -0.4), (FLOOR - 0.6, -1.4), (FLOOR - 3.0, -2.6)],
                 ("gold",) * 4 + ("white",) * 3, range(6))
        for far, y, wide, k in ((13.4, -1.4, 0.7, "white"), (20.5, -5.0, 1.0, "white")):       # rings that keep it in the air
            self.lay([(far, y - 0.25), (far, y + 0.1), (far + 0.1, y + 0.18), (far + wide - 0.1, y + 0.18), (far + wide, y + 0.1), (far + wide, y - 0.25), (far + wide * 0.5, y - 0.6)],
                     (k, "gold", k, "gold", k, k), range(6))
            self.lay([(far + wide * 0.35, y + 0.19), (far + wide * 0.65, y + 0.19)], ("blue",), range(6))
        beams = [m3.rotate_y(-s * SIXTH) @ m3.translate(17.5, -2.4, 0) @ m3.rotate_z(-0.30) @ m3.scale(13.0, 0.10, 0.16) for s in range(6)]
        self.many.append((mesh.Mesh(self.ctx, mesh.box()), "gold", np.array(beams), None))
        for k, y in enumerate((-15.0,)):
            d = mesh.plane(340, 340, 1, 1.0)
            self.still.append((mesh.Mesh(self.ctx, d.transformed(m3.translate(40.0 * k, y, 27.0 * k))), "cloud"))
        a = np.linspace(math.pi, 0, 9)
        arc = [(0, 0), (0, 0.40)] + [(0.5 + 0.5 * math.cos(q), 0.40 + 0.34 * math.sin(q)) for q in a[1:-1]] + [(1, 0.40), (1, 0)]
        self.wall = arc, ("white", "gold", "white", "white", "white", "white", "white", "white", "gold", "white")
        self.glow = (255, 214, 150), 8.0
        self.shadow = 3
        self.fog = Fog(density=0.0)
        self.post = {"bloom": 0.06, "contrast": 1.03, "exposure": 0.92}


def craft() -> mesh.MeshData:
    """The small white craft, its nose outwards along x: a folded dart."""
    nose, tail = (0.40, 0.0, 0.0), (-0.12, 0.02, 0.0)
    left, right, top = (-0.24, 0.0, 0.25), (-0.24, 0.0, -0.25), (-0.10, 0.17, 0.0)
    tri = [nose, left, top, nose, top, right, top, left, tail, top, tail, right, nose, tail, left, nose, right, tail]
    p = np.array(tri)
    e = p.reshape(-1, 3, 3)
    n = np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    n *= np.where(((e.mean(1) - np.array([-0.02, 0.05, 0])) * n).sum(1) < 0, -1, 1)[:, None]
    return oriented(p, np.repeat(n, 3, 0), p[:, [0, 2]])


# ---------------------------------------------------------------------------- the rings that close in
class _Live(mesh.Mesh):
    """Triangles that are written anew every frame."""

    def __init__(self, ctx, most: int):
        super().__init__(ctx, mesh.MeshData(np.zeros((3, 3))))
        self.most = most

    def upload(self) -> None:
        if self._waiting is not None:
            self.vbo = self.ctx.buffer(reserve=self.most * 48, dynamic=True)
            self.ibo = self.ctx.buffer(np.arange(self.most, dtype=np.uint32).tobytes())
            self._waiting = None

    def vao(self, prog):
        v = super().vao(prog)
        v.vertices = self.index_count                         # else it draws what earlier frames left in the buffer too
        return v

    def write(self, v: np.ndarray) -> None:
        self.upload()
        self.index_count = n = min(len(v), self.most)
        self.vbo.orphan()
        self.vbo.write(v[:n].astype(np.float32).tobytes())
        self.center, self.radius = np.zeros(3), FLOOR * 1.25


# a corner of a wall's triangle: how far through the wall, its height, where along the side (-1 to 1), knocks (3), normal (3), v
def _template(p: Place, seed: int) -> dict:
    prof, kinds = p.wall
    prof = np.asarray(prof, np.float64)
    along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(prof * [0.75, 1.0], axis=0).T))])
    us, n = np.linspace(-1, 1, p.cut + 1), len(prof)
    j = np.zeros((3, n, p.cut + 1))
    if p.rough:
        j = np.random.default_rng(p.rough[1] * 7 + seed).normal(0, p.rough[0], j.shape) * np.array([0.5, 1.0, 1.0])[:, None, None]
        j[:, :, 0] = j[:, :, -1] = 0                       # the ends stay where the rules have them
        j[:, 0] = j[:, -1] = 0
    out: dict = {}
    for k, kind in enumerate(kinds):
        for c in range(p.cut):
            at = [(k, c), (k, c + 1), (k + 1, c + 1), (k, c), (k + 1, c + 1), (k + 1, c)]
            for tri in (at[:3], at[3:]):
                q = np.array([[5 + prof[a, 0] * 0.75 + j[0, a, b], prof[a, 1] + j[1, a, b], 5 * T * us[b] + j[2, a, b]] for a, b in tri])
                nor = np.cross(q[1] - q[0], q[2] - q[0])
                nor /= max(np.linalg.norm(nor), 1e-9)
                dr, dy = (prof[k + 1] - prof[k]) * [0.75, 1.0]
                if nor @ (-dy, dr, 0.0) < 0:
                    nor, tri = -nor, (tri[0], tri[2], tri[1])
                out.setdefault(kind, []).extend([[prof[a, 0], prof[a, 1], us[b], *j[:, a, b], *nor, along[a]] for a, b in tri])
    return {k: np.array(v) for k, v in out.items()}


def _cap(p: Place, side: int) -> np.ndarray:
    """What closes a wall's end where the next side is open."""
    prof = np.asarray(p.wall[0], np.float64)
    mid = prof.mean(0)
    nor = np.array([-T, 0.0, side]) / math.hypot(T, 1)
    out = []
    for a, b in zip(prof, np.roll(prof, -1, 0), strict=True):
        tri = [mid, a, b]
        q = [np.array([v[0], v[1], side * T * v[0]]) for v in tri]
        if np.cross(q[1] - q[0], q[2] - q[0]) @ nor < 0:
            tri = [mid, b, a]
        out += [[v[0], v[1], side, 0, 0, 0, *nor, v[1]] for v in tri]
    return np.array(out)


class Walls:
    """Builds every side of every ring in one go. A side is (inner distance, thickness, how far it has risen, the angle it
    faces, a number that picks its knocks, thin ice or not, open to its left, open to its right)."""

    MOST = 24000

    def __init__(self, ctx, p: Place):
        self.ctx, self.p = ctx, p
        self.bodies = [_template(p, i) for i in range(4 if p.rough else 1)]
        self.caps = [_cap(p, -1), _cap(p, 1)]
        self.live: dict = {}

    def draw(self, r, sides: list) -> None:
        if not sides:
            return
        s = np.array(sides, np.float64)
        thin = s[:, 5] > 0
        for kind, v in self.triangles(s, thin).items():
            if kind not in self.live:
                self.live[kind] = _Live(self.ctx, self.MOST)
            self.live[kind].write(v)
            r.draw(self.live[kind], self.p.mat[kind])

    def release(self) -> None:
        for m in self.live.values():
            m.release()

    def triangles(self, s: np.ndarray, thin: np.ndarray) -> dict:
        """The vertices by material, as the engine wants them: place, normal, picture, tangent."""
        out: dict = {}
        which = s[:, 4].astype(int) % len(self.bodies)
        for i, body in enumerate(self.bodies):
            for ice in (False, True):
                rows = s[(which == i) & (thin == ice)]
                if len(rows):
                    for kind, t in body.items():
                        out.setdefault("thin" if ice else kind, []).append(self._place(t, rows))
        for col, t in ((6, self.caps[0]), (7, self.caps[1])):
            for ice in (False, True):
                rows = s[(s[:, col] > 0) & (thin == ice)]
                if len(rows):
                    out.setdefault("thin" if ice else self.p.wall[1][0], []).append(self._place(t, rows))
        return {k: np.concatenate(v) for k, v in out.items()}

    @staticmethod
    def _place(t: np.ndarray, s: np.ndarray) -> np.ndarray:
        a, th, up, q = (s[:, i:i + 1] for i in range(4))
        r = a + t[:, 0] * th + t[:, 3]
        y = (t[:, 1] + t[:, 4]) * up
        z = r * T * t[:, 2] + t[:, 5]
        c, d = np.cos(q), np.sin(q)
        out = np.empty((len(s), len(t), 12))
        out[..., 0], out[..., 1], out[..., 2] = c * r - d * z, y, d * r + c * z
        out[..., 3], out[..., 4], out[..., 5] = c * t[:, 6] - d * t[:, 8], t[:, 7], d * t[:, 6] + c * t[:, 8]
        out[..., 6], out[..., 7] = z, t[:, 9] + t[:, 0] * (th - 0.75)
        out[..., 8], out[..., 9], out[..., 10], out[..., 11] = -d, 0.0, c, 1.0
        return out.reshape(-1, 12)
