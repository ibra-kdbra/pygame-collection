"""Who flies over Astro Drift's field: your tug, the saucers, and what they fire at each other.

The tug is painted by hand in warm white and orange, with chequers across its tail, so it is found at a glance on any sky. The
large saucer is old brass under a green dome; the small one, which aims, is black and chrome with a red eye. What you fire is a
long white-blue dart, what they fire a round red ball: told apart by shape as well as by colour.

Each is exactly as big as its classic outline (``shapes.py``), because that is what the rules hit. Shapes lie in the x-z plane
with their nose along +x, as the game's angle 0 has it.
"""

from __future__ import annotations

import functools
import math

import numpy as np

from ...engine import fx3d, mesh, textures
from ...engine import math3d as m3
from ...engine.material import Material
from ...engine.renderer3d import PointLight
from . import field3d as fd
from . import motion3d, rocks3d
from .art3d import DOWN, lin
from .sky3d import light_only

F32 = np.float32
M = fd.METRE
BIG, SMALL = 24.0 / M, 15.0 / M                      # the saucers' radii
WHITE, ORANGE, INK = (240, 232, 214), (244, 96, 24), (34, 40, 58)
DART, BALL = (150, 226, 255), (255, 62, 74)          # your shots, and theirs
WING = (-0.30, 0.06, 0.31)                           # where the tug's lights are: forwards, up, sideways
TAIL = 1.5                                           # metres the light of your shots is drawn out behind them
DEEP = 60.0                                          # metres under the field where a rock on its way up is first to be seen
COME, GO = 0.4, 24.0                                 # a saucer takes these seconds to come out of nowhere, and these pixels to be gone again
HOTTER = 2.6                                         # how much brighter the heart of a new piece glows, at first
PLAN = 512                                           # pixels a metre of the tug's paintwork


# ---------------------------------------------------------------------------- the tug
@functools.lru_cache(maxsize=1)
def paintwork() -> np.ndarray:
    """The tug's paint, seen from above: a metre square, its nose to the right."""
    import pygame

    s = pygame.Surface((PLAN, PLAN))
    s.fill(WHITE)

    def at(x, z):
        return (x + 0.42) * PLAN, (z + 0.5) * PLAN

    def shape(colour, *pts):
        pygame.draw.polygon(s, colour, [at(*p) for p in pts])

    for k in (-1, 1):
        shape(ORANGE, (0.06, 0.09 * k), (-0.06, 0.09 * k), (-0.40, 0.21 * k), (-0.40, 0.40 * k), (-0.33, 0.40 * k))          # a broad band down each wing
        shape(WHITE, (-0.02, 0.09 * k), (-0.045, 0.09 * k), (-0.40, 0.235 * k), (-0.40, 0.262 * k))                          # and a thin one left out of it
        for i in range(7):                                                                                                 # chequers across the tail
            for j in range(2):
                x, z = -0.372 + j * 0.036, (0.105 + i * 0.030) * k
                shape(INK if (i + j) % 2 else WHITE, (x, z), (x + 0.036, z), (x + 0.036, z + 0.030 * k), (x, z + 0.030 * k))
        shape(INK, (0.33, 0.03 * k), (-0.24, 0.052 * k), (-0.24, 0.066 * k), (0.33, 0.042 * k))                              # a line along the body
    shape(ORANGE, (0.60, -0.1), (0.405, -0.1), (0.405, 0.1), (0.60, 0.1))                                                    # the nose
    shape(INK, (0.405, -0.1), (0.388, -0.1), (0.388, 0.1), (0.405, 0.1))
    for x in (-0.12, 0.02):                                                                                                # seams between the plates
        pygame.draw.line(s, (168, 158, 144), at(x, -0.4), at(x, 0.4), 2)
    return textures.surface_to_rgba(s)


def _plan(data: mesh.MeshData) -> mesh.MeshData:
    """Its paint laid on from above."""
    p = data.positions
    return mesh.MeshData(p, data.normals, np.stack([p[:, 0] + 0.42, p[:, 2] + 0.5], axis=1), data.indices)


def _flat(points, thick: float, y: float, bevel: float = 0.012) -> mesh.MeshData:
    """A plate lying in the x-z plane, its middle ``y`` high."""
    parts = mesh.extrude([(x, -z) for x, z in points], thick, bevel)
    return mesh.merge(parts).transformed(m3.translate(0, y - thick / 2, 0) @ m3.rotate_x(-math.pi / 2))


def _along(profile, sides: int = 20) -> mesh.MeshData:
    """A body along +x through ``profile``: (x, half its width, half its height, how high its middle is)."""
    t = -np.arange(sides) * math.tau / sides
    rings = [np.stack([np.full(sides, x), y + np.sin(t) * h, np.cos(t) * w], axis=1) for x, w, h, y in profile]
    return mesh.loft(rings)


@functools.lru_cache(maxsize=1)
def tug() -> dict:
    """The ship in its parts, by what they are made of."""
    body = _along([(-0.27, 0.070, 0.055, 0.02), (-0.22, 0.100, 0.082, 0.025), (0.0, 0.104, 0.092, 0.03), (0.2, 0.086, 0.078, 0.02), (0.36, 0.056, 0.050, 0.008),
                   (0.48, 0.030, 0.028, 0.0), (0.535, 0.013, 0.013, 0.0), (0.55, 0.003, 0.003, 0.0)])
    wing = [(0.30, 0.0), (0.24, 0.10), (-0.32, 0.300), (-0.372, 0.325), (-0.372, 0.235), (-0.23, 0.09)]
    wing = _flat(wing + [(x, -z) for x, z in reversed(wing[1:])], 0.046, 0.0)
    pods, tips, dark = [], [], []
    for k in (-1, 1):
        pods.append(_along([(-0.31, 0.030, 0.030, 0.032), (-0.29, 0.040, 0.040, 0.032), (-0.05, 0.040, 0.040, 0.032), (0.0, 0.028, 0.028, 0.032), (0.022, 0.006, 0.006, 0.032)], 14)
                    .transformed(m3.translate(0, 0, 0.175 * k)))
        tips.append(mesh.box(0.13, 0.085, 0.016).transformed(m3.translate(-0.31, 0.045, 0.309 * k)))
        dark.append(_along([(-0.345, 0.026, 0.026, 0.032), (-0.30, 0.022, 0.022, 0.032)], 14).transformed(m3.translate(0, 0, 0.175 * k)))
    bell = mesh.revolve([(0.030, 0.0), (0.040, 0.0), (0.050, 0.03), (0.078, 0.11), (0.070, 0.11), (0.040, 0.03)], 24).transformed(
        m3.translate(-0.25, 0.02, 0) @ m3.rotate_z(math.pi / 2))
    hatch = mesh.box(0.075, 0.012, 0.075).transformed(m3.translate(-0.09, 0.122, 0))
    return {
        "paint": _plan(mesh.merge([body, wing] + pods)),
        "fin": mesh.merge(tips),
        "metal": mesh.merge([bell, hatch] + dark),
        "glass": mesh.sphere(1.0, 24, 14).transformed(m3.translate(0.155, 0.078, 0) @ m3.scale(0.125, 0.052, 0.054)),
        "hot": mesh.sphere(0.036, 14, 8).transformed(m3.translate(-0.30, 0.02, 0) @ m3.scale(0.4, 1, 1)),
    }


# ---------------------------------------------------------------------------- the saucers
@functools.lru_cache(maxsize=1)
def big_saucer() -> dict:
    """Old brass, riveted together from twelve plates, with lamps running round its rim."""
    r = BIG
    hull = mesh.revolve([(0.0, -0.12), (0.18, -0.12), (0.30, -0.085), (r * 0.94, -0.012), (r, 0.0), (r * 0.94, 0.018), (0.34, 0.075), (0.25, 0.10), (0.0, 0.10)], 72)
    ribs = []
    for i in range(12):
        rib = mesh.box(0.215, 0.014, 0.015).transformed(m3.rotate_z(-0.24) @ m3.translate(0, 0, 0))
        ribs.append(rib.transformed(m3.rotate_y(i * math.tau / 12) @ m3.translate(0.445, 0.052, 0)))
    trim = [mesh.torus(r - 0.014, 0.014, 72, 10), mesh.torus(0.235, 0.022, 48, 10).transformed(m3.translate(0, 0.10, 0)), mesh.torus(0.345, 0.010, 60, 8).transformed(m3.translate(0, 0.076, 0))]
    return {"brass": hull, "copper": mesh.merge(ribs + trim), "dome": _dome(0.215, 0.17, 0.10)}


@functools.lru_cache(maxsize=1)
def small_saucer() -> dict:
    """Black and chrome: a dish slung in a ring by three struts."""
    r = SMALL
    hull = mesh.revolve([(0.0, -0.075), (0.12, -0.07), (0.255, -0.008), (0.262, 0.0), (0.255, 0.010), (0.15, 0.055), (0.0, 0.062)], 48)
    ring_ = mesh.torus(r - 0.017, 0.017, 64, 10)
    struts = [mesh.box(0.13, 0.018, 0.034).transformed(m3.rotate_y(i * math.tau / 3) @ m3.translate(0.31, 0, 0)) for i in range(3)]
    return {"black": hull, "chrome": mesh.merge([ring_, mesh.torus(0.14, 0.011, 40, 8).transformed(m3.translate(0, 0.058, 0))] + struts), "eye": _dome(0.115, 0.10, 0.058)}


def _dome(radius: float, high: float, y: float) -> mesh.MeshData:
    t = np.linspace(math.pi / 2, 0.02, 9)
    return mesh.revolve([(0.0, 0.0)] + [(math.sin(v) * radius, math.cos(v) * high) for v in t] + [(0.0, high)], 36).transformed(m3.translate(0, y, 0))


def flame_picture(size: int = 96) -> np.ndarray:
    """A jet of fire, from its root on the left: white and blue where it is hottest, orange where it goes out."""
    x = np.linspace(0, 1, size * 2, dtype=F32)[None]
    y = np.linspace(-1, 1, size, dtype=F32)[:, None]
    wide = 0.62 * (1 - x) ** 0.7 * (0.55 + 0.45 * np.minimum(x * 7, 1)) + 1e-3
    body = np.clip(1 - (np.abs(y) / wide) ** 1.6, 0, 1) * np.clip(1.15 - x, 0, 1) ** 1.2
    core = np.clip(1 - np.abs(y) / (wide * 0.5), 0, 1) * np.clip(1 - x * 1.7, 0, 1)
    out = np.zeros((size, size * 2, 3), F32)
    out[..., 0] = np.clip(body * (0.55 + 0.5 * x) + core, 0, 1)
    out[..., 1] = np.clip(body * (0.42 - 0.18 * x) + core, 0, 1)
    out[..., 2] = np.clip(body * np.clip(0.95 - 1.7 * x, 0.05, 1) + core, 0, 1)
    return light_only(out)


# ---------------------------------------------------------------------------- everything that moves
def turned(x, z, angle: float, y: float = 0.0, roll: float = 0.0, scale: float = 1.0, lift: float = 0.0) -> np.ndarray:
    """A thing at a place of the field (metres), its nose at the game's ``angle`` and lifted by ``lift``, rolled over its own length."""
    return m3.translate(x, y, z) @ m3.rotate_y(-angle) @ m3.rotate_z(lift) @ m3.rotate_x(roll) @ m3.scale(scale)


def banked(x, z, vx: float, vy: float, spin: float, lean: float) -> np.ndarray:
    """A saucer: turning on the spot, tipped the way it flies."""
    a = math.atan2(vy, vx)
    return m3.translate(x, 0, z) @ m3.rotate_y(-a) @ m3.rotate_z(-lean) @ m3.rotate_y(a + spin)


def here(g) -> bool:
    """Whether your ship is on the field: not lost, and not in the middle of a jump."""
    return g.alive and getattr(g, "jump_t", 0.0) <= 0


def arrived(s) -> float:
    """How much of a saucer is there, 0 to 1: it comes out of nowhere at one side of the field, and is gone again past the other."""
    out = (s.x - fd.WIDTH) if s.vx > 0 else -s.x
    k = min(1.0, max(0.0, s.t / COME)) * min(1.0, max(0.0, (60.0 - out) / GO))
    return k * k * (3 - 2 * k)


class Cast:
    """Everything on the field, drawn from the game's state and nothing else. ``view`` is what of the sky the picture shows.
    Making it uses no OpenGL. ``wear`` dresses it for another place."""

    def __init__(self, ctx, look, rocks=None):
        def up(data):
            return data if ctx is None else mesh.Mesh(ctx, data)

        self.ctx = ctx
        self.known: dict = {}                        # each rock's shape and tumble, for as long as it is on the field
        self.depth: dict = {}                        # rocks that are on their way up to the field: id -> how deep they are, 1 to 0
        self.tug, self.big, self.small = ({k: up(v) for k, v in parts.items()} for parts in (tug(), big_saucer(), small_saucer()))
        self.bulb, self.dart = up(mesh.sphere(1.0, 12, 8)), up(mesh.sphere(1.0, 12, 8))
        self.card = up(mesh.plane(1.0, 1.0, uv_scale=1.0))
        self.hoop = up(fx3d.hoop(72, 0.16).transformed(m3.rotate_x(-math.pi / 2)))
        paint = None if ctx is None else textures.Later(ctx, paintwork())
        fire = None if ctx is None else textures.Later(ctx, flame_picture())
        soft = None if ctx is None else fx3d.soft_disc(ctx, later=True)
        self.pictures = [t for t in (paint, fire, soft) if t is not None]
        add = dict(base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), alpha_mode="add", double_sided=True, casts_shadow=False, fog=0.0)
        rim = dict(rim_strength=0.12, rim_power=2.5, fog=0.0)
        self.mats = {
            "paint": Material("paint", roughness=0.42, base_color_tex=paint, emissive=(255, 255, 255), emissive_strength=0.12, emissive_tex=paint, **rim),        # (its own lamps light it a little)
            "fin": Material("fin", base_color=ORANGE, roughness=0.42, emissive=ORANGE, emissive_strength=0.12, **rim),
            "metal": Material("metal", base_color=(120, 122, 130), roughness=0.35, metallic=0.9, **rim),
            "glass": Material("glass", base_color=(10, 26, 48), roughness=0.07, emissive=(30, 110, 210), emissive_strength=0.30, rim=(150, 215, 255), rim_strength=0.5, rim_power=2.0, fog=0.0),
            "hot": Material("hot", base_color=(20, 20, 24), roughness=1.0, emissive=(130, 200, 255), emissive_strength=1.0, casts_shadow=False, fog=0.0),
            "brass": Material("brass", base_color=(255, 190, 88), roughness=0.32, metallic=0.30, **rim),
            "copper": Material("copper", base_color=(142, 62, 34), roughness=0.36, metallic=0.35, **rim),
            "dome": Material("dome", base_color=(8, 60, 30), roughness=0.08, emissive=(60, 255, 130), emissive_strength=0.42, rim=(190, 255, 210), rim_strength=0.7, rim_power=1.8, fog=0.0),
            "black": Material("black", base_color=(84, 90, 116), roughness=0.26, metallic=0.2, **rim),
            "chrome": Material("chrome", base_color=(226, 230, 240), roughness=0.18, metallic=0.55, emissive=(255, 30, 40), emissive_strength=0.22, rim=(255, 120, 110), rim_strength=0.5, rim_power=1.6, fog=0.0),
            "eye": Material("eye", base_color=(70, 4, 8), roughness=0.10, emissive=(255, 26, 34), emissive_strength=1.3, rim=(255, 170, 160), rim_strength=0.7, rim_power=1.8, fog=0.0),
            "bulb": Material("bulb", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False, fog=0.0),
            "gas": Material("gas", base_color_tex=fire, **{**add, "emissive": (196, 224, 255)}),
            "glow": Material("glow", base_color_tex=soft, **add),
        }
        self.lights: list = []
        self.blaze = None
        self.flight, self.sway, self.fresh = motion3d.Flight(), motion3d.Sway(), motion3d.Fresh()       # how they move (the game's view has its own)
        self.flight.came = 9.0
        self.calm = False
        self.made = [] if ctx is None else [*self.tug.values(), *self.big.values(), *self.small.values(), self.bulb, self.dart, self.card, self.hoop, *self.pictures]
        self.own = rocks is None                     # (whether the rocks go when it goes)
        self.wear(look, rocks or rocks3d.Rocks(ctx, look))

    def wear(self, look, rocks) -> None:
        """Another place: its rocks, and its light along everybody's edges."""
        self.look, self.rocks = look, rocks
        for name in ("paint", "fin", "metal", "brass", "copper", "black"):
            self.mats[name].rim = look.rim

    def release(self) -> None:
        for part in self.made + ([self.rocks] if self.own else []):
            part.release()

    # ---- what is where
    def everything(self, g) -> tuple:
        """(x, y, radius) of all that may come through the edge: rocks, saucers and the ship."""
        things = [(r.x, r.y, r.r) for r in g.rocks] + [(s.x, s.y, s.r) for s in g.saucers]
        if here(g):
            things.append((g.sx, g.sy, 14.0))
        p = np.array(things, np.float64).reshape(-1, 3)
        return p[:, 0], p[:, 1], p[:, 2]

    def lie(self, r, before: float = 0.0) -> tuple:
        """(which shape, 3 x 3 turned and sized) of a rock just now, or ``before`` some seconds."""
        if self.known.get(id(r), (None,))[0] is not r:
            self.known[id(r)] = (r, *rocks3d.character(r))
        _r, which, axis, q = self.known[id(r)]
        turn = m3.quat_matrix(m3.quat_axis(axis, before * r.spin - r.ang - self.fresh.turn(r, self.calm))) @ m3.quat_matrix(q)
        return which, turn[:3, :3] * (r.r / M)

    def draw(self, r, g, view, time: float, blaze=None) -> None:
        """``blaze``: what paints fire in this picture (none: engines and shots have no light of their own in it)."""
        self.lights, self.blaze = [], blaze
        self._rocks(r, g, view)
        self._saucers(r, g, view, time)
        self._shots(r, g, view)
        if here(g):
            self._ship(r, g, view, time)

    def _rocks(self, r, g, view) -> None:
        """Those on the field, and those of the next wave on their way up to it."""
        coming = [k for k in getattr(g, "coming", ()) if self.depth.get(id(k), 1.0) < 1.0]
        rocks = [*g.rocks, *coming]
        if not rocks:
            self.known.clear()
            return
        before = np.array([0.0] * len(g.rocks) + [g.wave_t if coming else 0.0] * len(coming))       # (they drift into place as they will drift on)
        lain = [self.lie(k, t) for k, t in zip(rocks, before, strict=True)]
        if len(self.known) > 4 * len(rocks) + 40:
            live = {id(k) for k in rocks}
            self.known = {k: v for k, v in self.known.items() if k in live}
        which, px, py, light = fd.copies(np.array([k.x for k in rocks]) - before * [k.vx for k in rocks], np.array([k.y for k in rocks]) - before * [k.vy for k in rocks],
                                         [k.r for k in rocks], view)
        x, z = fd.place(px, py)
        deep = np.array([self.depth.get(id(k), 0.0) for k in rocks])[which]
        light[len(rocks):] *= (1.0 - deep[len(rocks):]) ** 8                  # (what the sky repeats of one is seen once it is up: they would look twice as many)
        m = np.zeros((len(which), 4, 4), F32)
        m[:, :3, :3] = np.stack([q for _w, q in lain])[which]
        m[:, 0, 3], m[:, 2, 3], m[:, 3, 3] = x, z, 1.0
        m[:, :3, 3] += deep[:, None] * DEEP * DOWN
        flash = np.array([1 + 2.5 * max(0.0, k.flash) for k in rocks])
        tint = np.ones((len(which), 4), F32)
        tint[:, :3] = (light * flash[which] * (1.0 - deep) ** 2)[:, None]
        heat = self.fresh.heat(rocks)[which]
        hearts, crusts = tint.copy(), tint
        hearts[:, :3] *= (1.0 + HOTTER * heat)[:, None]
        crusts[:, :3] *= 1.0 + 0.5 * heat[:, None]
        keys = np.array([k.size * 10 + w for k, (w, _q) in zip(rocks, lain, strict=True)])[which]
        self.rocks.draw(r, {(int(k) // 10, int(k) % 10): (m[keys == k], crusts[keys == k], hearts[keys == k]) for k in np.unique(keys)})

    def _saucers(self, r, g, view, time) -> None:
        for s in g.saucers:
            _w, px, py, light = fd.copies(s.x, s.y, s.r, view, sideways=False)
            parts = self.big if s.big else self.small
            lean = 0.30 + 0.06 * math.sin(time * 2.1 + s.x * 0.01) + self.sway.lean(s)
            there, gathers = arrived(s), self.sway.gathers(s, getattr(g, "started", True))
            back_x, back_z = self.sway.pushed(s)
            if there <= 0.0:
                continue
            for x, y, k in zip(px, py, light, strict=True):
                wx, wz = fd.place(x, y)
                wx, wz = wx + back_x, wz + back_z
                m = banked(wx, wz, s.vx, s.vy, time * (0.9 if s.big else -2.6), lean)
                if there < 1.0:                      # it comes and goes as a streak of light
                    k *= 1.0 + 5.0 * (1.0 - there)
                    m = m3.translate(wx, 0, wz) @ m3.scale(1.0 + 7.0 * (1.0 - there), there, there) @ m3.translate(-wx, 0, -wz) @ m
                for name, data in parts.items():
                    glow = k * (1.0 + 3.0 * gathers) if name in ("dome", "eye") else k
                    r.draw(data, self.mats[name], m, (glow, glow, glow, 1.0))
                n = 12 if s.big else 3               # the lamps run round the rim against its turn
                a = (np.arange(n) + 0.5) * math.tau / n
                on = (0.5 + 0.5 * np.cos(a * (2 if s.big else 1) + time * 7)) ** 3 * k
                on = on + (1.3 - on) * gathers       # (all of them at once, just before it fires)
                far, high = (0.515, 0.036) if s.big else (SMALL - 0.017, 0.016)
                spot = np.tile(m, (n, 1, 1)) @ np.stack([m3.translate(math.cos(t) * far, high, math.sin(t) * far) @ m3.scale(0.026 if s.big else 0.024) for t in a])
                tint = np.ones((n, 4), F32)
                tint[:, :3] = lin((255, 214, 130) if s.big else (255, 60, 60)) * (0.35 + 5.0 * on)[:, None] * k
                r.draw_instanced(self.bulb, self.mats["bulb"], spot, tint)
                if self.blaze is not None:
                    self.blaze.halo((wx, 0.0, wz), 1.5 if s.big else 1.05, lin((60, 255, 140) if s.big else (255, 40, 50), (0.10 + 0.5 * gathers) * k), 0.45 * k * there, 0.7)
                if k > 0.9:
                    self.lights.append(PointLight((wx, 0.35, wz), (90, 255, 150) if s.big else (255, 50, 50), 0.35 + 2.4 * gathers, 2.6, 0.3))

    def _shots(self, r, g, view) -> None:
        for shots, colour, long, wide in ((g.bullets, DART, 0.26, 0.036), (g.ebullets, BALL, 0.088, 0.088)):
            if not shots:
                continue
            p = np.array([b[:4] for b in shots], np.float64)
            which, px, py, light = fd.copies(p[:, 0], p[:, 1], 14.0, view)
            x, z = fd.place(px, py)
            a = np.arctan2(p[:, 3], p[:, 2])[which]
            m = np.zeros((len(which), 4, 4), F32)
            m[:, 0, 0], m[:, 2, 0], m[:, 1, 1], m[:, 0, 2], m[:, 2, 2] = np.cos(a) * long, np.sin(a) * long, wide, -np.sin(a) * wide, np.cos(a) * wide
            m[:, 0, 3], m[:, 2, 3], m[:, 3, 3] = x, z, 1.0
            tint = np.ones((len(which), 4), F32)
            tint[:, :3] = (lin(colour, 3.4) + 0.8) * light[:, None]
            r.draw_instanced(self.dart, self.mats["bulb"], m, tint)
            halo = m.copy()
            halo[:, :3, 0] *= 4.4 if long > wide else 5.6
            halo[:, :3, 2] *= 9.0 if long > wide else 5.6
            halo[:, 1, 1] = 1.0
            tint = tint.copy()
            tint[:, :3] = lin(colour, 0.55) * light[:, None]
            r.draw_instanced(self.card, self.mats["glow"], halo, tint)
            if self.blaze is not None:
                mine = long > wide
                hot, cool = lin(colour, 5.0) + 2.0, lin(colour, 1.5)
                for wx, wz, i, k in zip(x, z, which, light, strict=True):
                    v = p[i, 2:4] / max(float(np.hypot(*p[i, 2:4])), 1e-6) * (TAIL if mine else 0.62)
                    head = v / np.hypot(*v) * (long if mine else 0.0)
                    self.blaze.bolt((wx + head[0], 0.0, wz + head[1]), (v[0], 0.0, v[1]), 0.34 if mine else 0.44, hot * k, cool * k)
            self.lights += [PointLight((float(wx), 0.25, float(wz)), colour, 4.5, 4.0, 0.25) for wx, wz, k in zip(x[:12], z[:12], light[:12], strict=True) if k > 0.9]

    def _ship(self, r, g, view, time) -> None:
        f, calm = self.flight, self.calm
        shown = g.invuln <= 0 or int(g.invuln * 12) % 2 == 0 or g.invuln < 0.02
        there = 1.0 if calm else max(0.02, f.shape())
        long = f.length(time, calm)
        _w, px, py, light = fd.copies(g.sx, g.sy, 24.0, view)
        for x, y, k in zip(px, py, light, strict=True):
            wx, wz = fd.place(x, y)
            m = turned(wx - math.cos(g.sang) * f.back, wz - math.sin(g.sang) * f.back, g.sang, roll=f.roll, lift=f.lift)
            if there < 1.0:                          # it comes out of nowhere as a streak of light
                m = m @ m3.scale(1.0 + 5.0 * (1.0 - there), there, there)
            full = (k if shown else k * 0.35) * (1.0 + 4.0 * (1.0 - there))
            for name, data in self.tug.items():
                push = 1.0 + 6.0 * f.flame + 1.5 * f.heat if name == "hot" else 1.0
                r.draw(data, self.mats[name], m, (full * push, full * push * (1.0 - 0.45 * f.heat * (1.0 - f.flame) * (name == "hot")), full * push * (1.0 - 0.8 * f.heat * (1.0 - f.flame) * (name == "hot")), 1.0))
            if self.blaze is not None:
                self.blaze.halo((wx, 0.0, wz), 1.35, lin((150, 205, 255), 0.16 * full), 0.50 * k * there, 0.6)
                beat = 0.25 + 0.75 * (calm or time * 1.1 % 1.0 < 0.14)
                for side, colour in ((-1.0, (255, 40, 40)), (1.0, (60, 255, 110))):         # port and starboard, as on anything that flies
                    spot = (m @ np.array((*WING[:2], WING[2] * side, 1.0)))[:3]
                    self.blaze.halo(spot, 0.13, lin(colour, 5.0 * beat * full * there))
            if long > 0.03:
                at, end = (m @ np.array((v, 0.02, 0.0, 1.0)) for v in (-0.30, -0.30 - 1.55 * long))
                push = k * min(1.0, 2.0 * f.flame)
                if self.blaze is not None:
                    self.blaze.flame(at[:3], end[:3] - at[:3], 0.40, lin((206, 230, 255), 5.0 * push), lin((255, 122, 46), 2.4 * push), 3.0)
                tail = m @ np.array((-0.62, 0.15, 0, 1.0))
                if k > 0.9:
                    self.lights.append(PointLight(tuple(float(v) for v in tail[:3]), (255, 170, 90), 10.0 * f.flame, 5.0, 0.3))
            if not calm:
                for at, way, hard in f.jets():       # cold gas: white, and gone at once
                    self._jet(r, m, at, way, 0.30 * hard, 0.10, 0.9 * hard * k)
                if f.flare > 0.0:
                    q = f.flare / motion3d.FLARE
                    spot = (m @ np.array((0.62, 0.02, 0, 1.0)))[:3]
                    r.draw(self.card, self.mats["glow"], m3.translate(*spot) @ m3.scale(0.62), (*(lin(DART, 2.2) * q * k), 1.0))
            if g.invuln > 0:                         # what keeps the ship safe is a thin shell that fades with it
                left = min(1.0, g.invuln / 1.0) * k
                r.draw(self.hoop, self.mats["glow"], m3.translate(wx, 0.02, wz) @ m3.scale(0.82), (*(lin(DART, 1.4) * left), 1.0))

    def _jet(self, r, m, at, way, long: float, wide: float, glow: float) -> None:
        """Gas from a place on the hull (forwards, sideways), blowing one way (the same)."""
        size = math.hypot(*way)
        x, z = way[0] / size, way[1] / size
        there = m @ m3.translate(at[0] + x * long / 2, 0.02, at[1] + z * long / 2) @ m3.rotate_y(-math.atan2(z, x)) @ m3.scale(long, 1, wide)
        r.draw(self.card, self.mats["gas"], there, (glow, glow, glow, 1.0))
