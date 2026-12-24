"""Marble Garden's five gardens in 3D: their plants, light and sky, the camera, and the class that draws a course.

A garden is a real piece of ground hanging above the clouds: a mown lawn with clipped hedges and a low stone wall,
cut from the course's own grid (``ground3d``). The holes go right through it. The whole of it is tilted, a few degrees
at most, and the marble is a glass ball under the game's own physics.

``Common`` holds what every garden shares (the cast, the stone and the shapes of the clouds), ``Kit`` what every course
of one garden does (its colours and the country below) and ``Plot`` one course's meshes. All of them can be made on
another thread: nothing reaches OpenGL until it is first drawn.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np

from ...engine import fx3d, mesh, textures
from ...engine import math3d as m3
from ...engine.material import Material, srgb_to_linear
from ...engine.renderer3d import Camera, PointLight
from . import cast3d, physics
from . import ground3d as gd
from . import surfaces3d as sf

F32 = np.float32


@dataclass(frozen=True)
class Look:
    """One of the five worlds: its plants' colours (each with how common it is), its light and its sky."""

    key: str
    name: str
    grass: tuple
    soil: tuple                                      # the ground colour the grass stands on
    hedge: tuple
    flowers: tuple                                   # in the border: (petals, heart, how common)
    sun: tuple                                       # height and direction in degrees (0: from the right, 90: from the player)
    sunlight: tuple                                  # colour, strength
    sky: dict                                        # how the environment is made
    air: float                                       # how strong the light of the sky is
    land: str
    haze: tuple                                      # what the distance fades into, how much, and how bright it all is
    clouds: tuple                                    # sunny colour, shady colour, how many, how solid
    stone: tuple = (238, 230, 214)
    bits: tuple = ()                                 # among the hedges' leaves: (colour, how many a square metre, size)
    litter: tuple = ()                               # on the lawn: (colours, how many a square metre)
    snow: bool = False
    lanterns: bool = False
    curtains: tuple = ()                             # the colours of the northern lights and where they fall
    water: tuple = ((70, 156, 178), 0.42)            # its colour, and how much of the bed it hides
    tall: float = 0.055                              # how high the lawn is left standing
    wind: tuple = (0.5, 0.15)                        # which way it blows over the garden (x, z), and how hard (1: a full wind)
    springs: float = 3.2                             # seconds until the grass has stood up again behind the marble
    trail: tuple = (34, 62, 20, 0.5)                 # and what shows between its blades until then, how much
    post: dict = field(default_factory=dict)


LOOKS = {
    "meadow": Look(
        "meadow", "Meadow",
        grass=(((104, 158, 54), 5), ((122, 178, 64), 4), ((86, 140, 50), 3), ((156, 192, 84), 1)), soil=(92, 142, 48),
        hedge=(((40, 92, 40), 5), ((54, 112, 46), 4), ((34, 76, 38), 3), ((92, 148, 60), 2)),
        flowers=(((255, 255, 250), (255, 208, 70), 5), ((255, 214, 72), (214, 140, 40), 3), ((232, 64, 60), (60, 30, 30), 2), ((126, 140, 240), (250, 240, 180), 2)),
        sun=(47.0, -146.0), sunlight=((255, 244, 220), 7.6), sky=dict(kind="sky", haze=1.0), air=1.7,
        land="valley", haze=((170, 206, 234), 0.36, 0.95), clouds=((255, 253, 246), (150, 178, 214), 13, 0.96),
        litter=(((255, 255, 250),), 1.4), wind=(0.5, 0.16), post=dict(exposure=1.0, saturation=1.06, contrast=1.04)),
    "dusk": Look(
        "dusk", "Dusk",
        grass=(((146, 148, 158), 5), ((180, 160, 204), 4), ((126, 134, 142), 3), ((214, 178, 210), 2)), soil=(152, 148, 166),
        hedge=(((52, 92, 100), 5), ((66, 110, 114), 4), ((44, 76, 90), 3), ((104, 120, 150), 1)),
        flowers=(((178, 128, 236), (240, 220, 255), 6), ((244, 156, 190), (255, 230, 160), 3), ((255, 236, 214), (240, 170, 90), 2)),
        sun=(29.0, -150.0), sunlight=((255, 188, 144), 7.5), sky=dict(kind="night", zenith=(74, 70, 150), horizon=(255, 170, 160), glow=(255, 150, 110), brightness=3.0, stars=0.0), air=2.6,
        land="coast", haze=((232, 158, 156), 0.2, 1.1), clouds=((255, 190, 164), (118, 84, 150), 12, 0.94), stone=(236, 212, 206),
        bits=(((182, 122, 244), 90, 0.055), ((222, 178, 255), 40, 0.05)), water=((30, 104, 196), 0.52), wind=(0.7, 0.1), trail=(74, 68, 96, 0.5), post=dict(exposure=1.0, saturation=1.08, tint=(1.03, 0.98, 1.02))),
    "orchard": Look(
        "orchard", "Orchard",
        grass=(((152, 160, 66), 5), ((178, 174, 80), 4), ((128, 146, 60), 3), ((212, 190, 104), 2)), soil=(164, 162, 74),
        hedge=(((92, 116, 44), 5), ((116, 130, 50), 4), ((164, 124, 46), 1), ((72, 96, 40), 3)),
        flowers=(((255, 150, 60), (120, 60, 30), 4), ((206, 70, 62), (250, 200, 80), 3), ((255, 224, 130), (190, 110, 40), 3)),
        sun=(36.0, -148.0), sunlight=((255, 212, 152), 8.4), sky=dict(kind="sky", haze=2.2), air=1.6,
        land="woods", haze=((246, 214, 180), 0.2, 1.0), clouds=((255, 240, 216), (196, 164, 158), 13, 0.92), stone=(238, 222, 198),
        bits=(((206, 34, 30), 9, 0.1),), litter=(((226, 112, 36), (196, 62, 34), (240, 178, 60)), 5.0), wind=(0.8, 0.24), trail=(78, 74, 24, 0.5),
        post=dict(exposure=1.0, saturation=1.05, tint=(1.03, 1.0, 0.95))),
    "lantern": Look(
        "lantern", "Lantern",
        grass=(((58, 104, 92), 5), ((70, 120, 104), 4), ((48, 90, 86), 3), ((96, 142, 124), 1)), soil=(56, 104, 92),
        hedge=(((34, 78, 66), 5), ((44, 94, 78), 4), ((28, 64, 60), 3), ((66, 118, 98), 1)),
        flowers=(((226, 236, 255), (190, 220, 255), 5), ((150, 176, 255), (230, 240, 255), 3)),
        sun=(50.0, -140.0), sunlight=((168, 192, 255), 4.4), sky=dict(kind="night", zenith=(10, 14, 40), horizon=(30, 40, 90), glow=(60, 60, 120), brightness=1.4, stars=1.0), air=2.4,
        land="lake", haze=((34, 48, 100), 0.16, 0.9), clouds=((92, 112, 176), (26, 34, 74), 9, 0.86), stone=(196, 204, 226),
        lanterns=True, wind=(0.3, 0.1), trail=(18, 46, 46, 0.55), post=dict(exposure=1.25, saturation=1.06, bloom=0.12)),
    "aurora": Look(
        "aurora", "Aurora",
        grass=(((178, 182, 204), 5), ((202, 206, 224), 4), ((152, 156, 186), 3), ((226, 230, 242), 2)), soil=(186, 190, 210),
        hedge=(((30, 82, 84), 5), ((42, 98, 98), 4), ((24, 66, 74), 3), ((150, 196, 206), 2)),
        flowers=(((206, 244, 255), (255, 255, 255), 4), ((150, 214, 255), (240, 255, 255), 3)),
        sun=(58.0, -138.0), sunlight=((222, 220, 255), 3.6), sky=dict(kind="night", zenith=(84, 112, 176), horizon=(86, 84, 170), glow=(90, 210, 180), brightness=2.0, stars=1.0), air=1.25,
        land="peaks", haze=((66, 88, 144), 0.18, 0.62), clouds=((150, 206, 214), (52, 62, 122), 9, 0.84), stone=(206, 218, 236), snow=True,
        curtains=(((60, 255, 160), -0.42, -0.3), ((150, 90, 255), 0.46, 0.2), ((70, 230, 220), 0.02, 0.6)),
        water=((16, 92, 132), 0.62), tall=0.045, wind=(0.6, -0.16), springs=45.0, trail=(70, 88, 108, 0.75), post=dict(exposure=1.1, saturation=1.05, bloom=0.09)),
}
WORLDS = tuple(LOOKS)                                # in the order of the courses' ``world``


def lin(colour, k: float = 1.0) -> tuple:
    return tuple(srgb_to_linear(c) * k for c in colour[:3])


def environment(ctx, look: Look, size=(1024, 512), samples: int = 64):
    """The sky a garden hangs in, with its sun or moon."""
    from ...engine.environment import Environment

    up, round_ = (math.radians(a) for a in look.sun)
    opts = dict(look.sky)
    colour, strength = look.sunlight
    if opts.pop("kind") == "sky":
        env = Environment.sky(ctx, elevation=up, azimuth=round_, ground=look.haze[0], size=size, samples=samples, **opts)
    else:
        env = Environment.night(ctx, moon_elevation=up, moon_azimuth=round_, ground=look.haze[0], size=size, samples=samples, **opts)
    env.sun_color = lin(colour, strength)
    env.intensity = look.air
    return env


# ---------------------------------------------------------------------------- the camera
FOV, PITCH = 30.0, math.radians(57.0)
TILT = math.radians(10.0)                            # the most the garden leans, as in the game
STAGE = (640.0, 386.0, 1130.0, 494.0)                # where the board goes in a 1280 x 720 window: middle, width, height


def camera(course, aspect: float = 16 / 9, stage=STAGE) -> Camera:
    """The classic window's view, from above and as near as the course fits: straight on, or from beside it where the
    ``stage`` is off the middle of the window."""
    cx, cy, wide, high = stage
    w, h = course.w / 2 + gd.KERB, course.h / 2 + gd.KERB
    pts = np.array([(x, y, z) for x in (-w, w) for z in (-h, h) for y in (0.0, 0.3)])
    s, c = math.sin(PITCH), math.cos(PITCH)
    t = math.tan(math.radians(FOV / 2))
    wide, high = wide / 1280, high / 720

    shape = min(aspect, 16 / 9)

    def box(dist, x0, z0):
        d = pts - (x0, 0, z0) - np.array((0, s, c)) * dist
        away = -(d[:, 1] * s + d[:, 2] * c)
        u = d[:, 0] / away / t / shape / 2
        v = (d[:, 1] * c - d[:, 2] * s) / away / t / 2
        return np.ptp(u), np.ptp(v), (u.min() + u.max()) / 2, (v.min() + v.max()) / 2

    lo, hi, x0, z0 = 4.0, 120.0, 0.0, 0.0
    for _ in range(3 if cx == 640.0 else 5):
        a, b = lo, hi
        for _ in range(26):
            mid = (a + b) / 2
            u, v, *_m = box(mid, x0, z0)
            a, b = (mid, b) if u > wide or v > high else (a, mid)
        _u, _v, across, middle = box(b, x0, z0)
        x0 += (across - (cx / 1280 - 0.5) * aspect / shape) * 2 * t * shape * b if cx != 640.0 else 0.0
        z0 -= (middle - (0.5 - cy / 720)) * 2 * t * b / s
    return Camera(position=(x0, s * b, z0 + c * b), target=(x0, 0, z0), fov=FOV, near=1.0, far=260.0)


def lean(tilt_x: float, tilt_z: float) -> np.ndarray:
    """The matrix of a garden tilted by the game's two angles (radians): towards +x, and towards the player."""
    return m3.rotate_x(tilt_z) @ m3.rotate_z(-tilt_x)


# ---------------------------------------------------------------------------- what the gardens share
def _pictures(ctx):
    """How a picture gets into a material: on its way to the GPU, or left out when there is none."""
    return lambda img, **k: None if ctx is None else textures.Later(ctx, img, **{"repeat": True, "bleed": False, **k})


class Common:
    """What is the same in all five gardens: the things on the lawns, the ground's pictures and the clouds' shapes."""

    def __init__(self, ctx):
        self.ctx = ctx
        tex = _pictures(ctx)
        pair = lambda maker, *a: dict(zip(("base_color_tex", "normal_tex"), (lambda q: (tex(q[0]), tex(q[1], srgb=False)))(maker(*a)), strict=True))  # noqa: E731
        self.stone, self.turf, self.earth, self.rock = pair(sf.limestone), pair(sf.turf), pair(sf.earth), pair(sf.rock)
        self.ripples, self.foam = tex(sf.ripples(), srgb=False), tex(sf.foam())
        self.halo = tex(cast3d._dark(sf.halo()))
        self.clouds = [sf.cloud(i) for i in range(4)]
        self.cast = {"marble": cast3d.Marble(ctx), "gem": cast3d.Gem(ctx), "toadstool": cast3d.Toadstool(ctx), "flags": cast3d.Flags(ctx), "cup": cast3d.Cup(ctx), "plates": cast3d.Plates(ctx)}
        mk = (lambda d: mesh.Mesh(ctx, d)) if ctx is not None else (lambda d: d)
        self.ground = mk(country())
        self.card = mk(mesh.MeshData(F32([(-0.5, -0.325, 0), (0.5, -0.325, 0), (0.5, 0.325, 0), (-0.5, 0.325, 0)]), F32([(0, 0, 1)] * 4), F32([(0, 1), (1, 1), (1, 0), (0, 0)]), np.uint32([0, 1, 2, 0, 2, 3])))
        self.lamp = tuple(mk(d) for d in paper_lantern())

    def things(self) -> list:
        """Every mesh and picture, to send to the GPU ahead of time."""
        out = [self.ground, self.card, *self.lamp, *(t for p in (self.stone, self.turf, self.earth, self.rock) for t in p.values()), self.ripples, self.foam, self.halo]
        for part in self.cast.values():
            out += part.pieces + _textures(v for v in vars(part).values() if isinstance(v, Material))
        return out

    def release(self) -> None:
        for part in self.cast.values():
            part.release()
        if self.ctx is not None:
            for thing in self.things():
                thing.release()


def _textures(materials) -> list:
    """The pictures some materials use, each once."""
    return list({id(t): t for m in materials for t in (m.base_color_tex, m.normal_tex, m.emissive_tex) if t is not None}.values())


class Kit:
    """The pictures and materials of one garden."""

    def __init__(self, ctx, look: Look, common: Common | None = None):
        self.ctx, self.look = ctx, look
        self._own_common = common is None
        self.common = w = common or Common(ctx)
        self.cast = w.cast
        tex = _pictures(ctx)
        self.turf = Material("turf", base_color=look.soil, roughness=0.95, uv_scale=(0.5, 0.5), **w.turf)
        self.stone = Material("stone", base_color=look.stone, roughness=0.72, uv_scale=(0.7, 0.7), **w.stone)
        self.earth = Material("earth", roughness=0.95, **w.earth)
        self.rock = Material("rock", roughness=0.92, uv_scale=(1 / 3.5, 1 / 3.5), normal_scale=0.8, **w.rock)
        self.bed = Material("bed", base_color=tuple(int(a * b / 255) for a, b in zip(look.stone, (170, 196, 190), strict=True)), roughness=0.8, uv_scale=(1.3, 1.3), **w.stone)
        self.water = Material("water", base_color=look.water[0], alpha=look.water[1], roughness=0.05, alpha_mode="blend", casts_shadow=False, normal_tex=w.ripples, normal_scale=0.5)
        self.foam = Material("foam", base_color=(246, 252, 255), alpha=0.9, roughness=0.6, alpha_mode="blend", casts_shadow=False, base_color_tex=w.foam)
        self.core = Material("hedge_core", base_color=tuple(int(c * 0.42) for c in look.hedge[2][0]), roughness=1.0, casts_shadow=False)
        self.shade = Material("hedge_shade", shadow_only=True)
        blades, leaves = tex(sf.shades(look.grass, 1, root=0.72), mipmaps=False), tex(sf.shades(look.hedge, 2, root=0.7), mipmaps=False)
        self.grass = Material("grass", roughness=0.75, translucency=0.35, casts_shadow=False, base_color_tex=blades, sway=0.035, trodden=0.3 if look.snow else 0.16)
        self.leaf = Material("leaves", roughness=0.62, translucency=0.35, casts_shadow=False, base_color_tex=leaves, sway=0.014)
        self.petal = Material("petals", roughness=0.75, translucency=0.4, casts_shadow=False, sway=0.03)
        self.snow = Material("snow", base_color=(236, 244, 255), roughness=0.6, casts_shadow=False, normal_tex=self.turf.normal_tex, normal_scale=0.9)
        self.paper = Material("paper", base_color=(255, 196, 120), roughness=0.8, emissive=(255, 150, 62), emissive_strength=3.4, casts_shadow=False)
        self.iron = Material("iron", base_color=(52, 48, 52), metallic=0.7, roughness=0.5)
        self.halo = Material("lantern_glow", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 160, 80), emissive_strength=0.42, emissive_tex=w.halo, alpha_mode="add")
        self.brass = Material("rail", base_color=(206, 156, 78), metallic=0.95, roughness=0.34)
        self.slot = Material("slot", base_color=(38, 30, 24), roughness=0.9)
        haze, much, bright = look.haze
        far = getattr(sf, look.land)()
        far = far[..., :3] * (1 - much) + np.asarray(haze) * much
        land = tex(far.astype(np.uint8), repeat=False)
        self.land = Material("land", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=bright, fog=0.0, casts_shadow=False, emissive_tex=land)
        sunny, shady, _n, solid = look.clouds
        sky = [tex(sf.cloud_picture(*shape, sunny, shady), repeat=False, bleed=True) for shape in w.clouds]
        self.clouds = [Material("cloud", base_color=(0, 0, 0), alpha=solid, roughness=1.0, alpha_mode="blend", casts_shadow=False, fog=0.0, emissive=(255, 255, 255), emissive_strength=1.0 if look.lanterns or look.snow else 1.25,
                                base_color_tex=pic, emissive_tex=pic) for pic in sky]
        self._mine = [t for t in (blades, leaves, land, *sky) if t is not None]
        self.ground, self.card, self.lamp = w.ground, w.card, w.lamp
        rng = np.random.default_rng(5)
        n = look.clouds[2]
        # x, y, z, width, picture, drift: they lie anywhere under the garden, on both sides of the view
        self.drift = [(rng.uniform(-46, 46), -rng.uniform(16, 46), 0.0, rng.uniform(11, 23), i % 4, rng.uniform(0.25, 0.6), rng.uniform(-1, 1)) for i in range(n)]

    def things(self) -> list:
        """This garden's own pictures, to send to the GPU ahead of time."""
        return list(self._mine)

    def draw_sky(self, r, cam: Camera, t: float, wide: float = 1.0, aspect: float = 16 / 9) -> None:
        """The country and the clouds under the garden, as far as a window of this shape shows."""
        s, c = math.sin(PITCH), math.cos(PITCH)
        eye = np.asarray(cam.position, np.float64)
        d = np.asarray(cam.target, np.float64) - eye
        d /= np.linalg.norm(d)
        at = eye + d * ((-72.0 - eye[1]) / d[1])
        r.draw(self.ground, self.land, m3.translate(at[0], at[1], at[2]) @ m3.scale(wide))
        right, up, back = np.array((1.0, 0, 0)), np.array((0, c, -s)), np.array((0, s, c))
        for x, y, _z, size, pic, speed, off in self.drift:
            far = (y - eye[1]) / d[1]
            span = 2 * math.tan(math.radians(FOV / 2)) * far
            half = span * max(0.95, aspect / 2 + 0.06) + size / 2
            px = (x / 46 * half + speed * t + half) % (2 * half) - half
            p = eye + d * far + up * (off * span * 0.5) + right * px
            m = fx3d.card_matrices(p[None], np.array([size]), right, up, back, np.zeros(3))[0]
            r.draw(self.card, self.clouds[pic], m)

    def release(self) -> None:
        for t in self._mine:
            t.release()
        if self._own_common:
            self.common.release()


def country() -> mesh.MeshData:
    """The ground far below: the painted country in the middle, and its mirror image on every side for wide windows."""
    pos, uv, idx = [], [], []
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            x, z, n = 160.0 * i, 120.0 * j, len(pos)
            pos += [(x - 80, 0, z + 60), (x + 80, 0, z + 60), (x + 80, 0, z - 60), (x - 80, 0, z - 60)]
            uv += [(1 - u if i else u, 1 - v if j else v) for u, v in ((0, 1), (1, 1), (1, 0), (0, 0))]
            idx += [n, n + 1, n + 2, n, n + 2, n + 3]
    return mesh.MeshData(F32(pos), np.tile(F32([[0, 1, 0]]), (len(pos), 1)), F32(uv), np.uint32(idx))


def paper_lantern() -> tuple:
    """A ribbed paper ball, its two wooden ends, and the pool of light round it."""
    ribs = [(y, 0.125 * math.sqrt(max(0.0, 1 - ((y - 0.17) / 0.17) ** 2)) + 0.028 + (0.006 if k % 2 else 0.0)) for k, y in enumerate(np.linspace(0.04, 0.3, 17))]
    ends = (mesh.tube([(0.0, 0.05, 0.05), (0.045, 0.062, 0.062)], 14), mesh.tube([(0.295, 0.062, 0.062), (0.325, 0.045, 0.045), (0.35, 0.012, 0.012)], 14))
    return mesh.tube([(y, a, a) for y, a in ribs], 20), mesh.merge(ends), cast3d.disc(1.05)


# ---------------------------------------------------------------------------- one course
def _tone(x, z) -> np.ndarray:
    """The mower's stripes: every other cell lighter, both ways, with a soft change between them."""
    band = lambda v: np.tanh(np.sin(math.pi * v) * 6)  # noqa: E731
    return 1.0 + 0.12 * band(x) * band(z)


class Plot:
    """One course as a garden: its ground, hedges and plants, and everything that stands on it."""

    clear: tuple = ()                                                # more places to keep the grass off

    def __init__(self, kit: Kit, course, seed: int = 0, thick: float = 1.0):
        """``thick``: how dense the plants are (1: as painted for)."""
        self.kit, self.course = kit, course
        look = self.look = kit.look
        ctx = kit.ctx
        rng = np.random.default_rng(seed + 100)
        self.plan = plan = gd.Plan(course, seed)
        self.parts: list = []                                        # (mesh, material)
        add = lambda data, mat: data is not None and self.parts.append((mesh.Mesh(ctx, data) if ctx is not None else data, mat))  # noqa: E731
        W, H = plan.W, plan.H
        ox, oz = W / 2, H / 2
        lawn = gd.lawn(plan)
        x, z = lawn.positions[:, 0], lawn.positions[:, 2]
        self.near = self._shade_map()
        lawn.tangents[:, 3] *= _tone(x + ox, z + oz) * self._shaded(x, z)
        add(lawn, kit.turf)
        add(gd.edging(plan), kit.stone)
        add(gd.shafts(plan), kit.earth)
        add(gd.cliff(plan, seed), kit.rock)
        add(gd.kerb(plan, seed), kit.stone)
        add(gd.bed(plan), kit.bed)
        body = gd.hedge_body(plan)
        add(body, kit.core)
        add(body, kit.shade)
        self._hedges(add, rng, thick)
        self._lawn(add, rng, thick)
        self._border(add, rng, thick)
        self._topiary(add, rng, thick)
        self._rails(add)
        self.streams = self._streams()
        self.lamps = self._lanterns(rng) if look.lanterns else []
        self.triangles = sum(len(p.indices) // 3 for p, _m in self.parts) if ctx is None else 0

    # ---------------------------------------------------------------- plants
    def _shade_map(self) -> np.ndarray:
        """How much of the sky the ground sees, darker at the foot of hedges and walls: sampled as the plan is."""
        c = self.course
        full = np.zeros((self.plan.nz, self.plan.nx))
        i, j = np.floor(self.plan.x + c.w / 2).astype(int), np.floor(self.plan.z + c.h / 2).astype(int)
        for a, b in c.walls:
            full[np.ix_(j == b, i == a)] = 1.0
        return 1.0 - 0.62 * np.clip(gd._blur(full, 2.2), 0, 1)

    def _shaded(self, x, z) -> np.ndarray:
        p = self.plan
        i = np.clip(np.round((np.asarray(x) - p.x[0]) * gd.FINE).astype(int), 0, p.nx - 1)
        j = np.clip(np.round((np.asarray(z) - p.z[0]) * gd.FINE).astype(int), 0, p.nz - 1)
        return self.near[j, i]

    def _hedges(self, add, rng, thick: float) -> None:
        look, kit = self.look, self.kit
        pos, out = gd.hedge_skin(self.plan, int(620 * thick), rng)
        if not len(pos):
            return
        low = np.clip(pos[:, 1] / gd.HEDGE_H, 0, 1)
        clump = 0.86 + 0.28 * _wave(pos, 5.0, 3)
        add(gd.leaves(pos, out, rng, size=(0.092, 0.056), shade=(0.45 + 0.6 * low) * clump), kit.leaf)
        for colour, many, size in look.bits:
            pos, out = gd.hedge_skin(self.plan, many, rng)
            if size > 0.06:                                          # fruit
                ball = mesh.sphere(size / 2, 10, 7)
                add(_scatter(ball, pos + out * size * 0.25, rng, turn=False), replace(_coloured(kit.petal, colour, roughness=0.3, casts=True), sway=0.0))
            else:
                add(gd.leaves(pos, out, rng, size=(size, size * 0.8), stand=0.035), _coloured(kit.petal, colour))
        if look.snow:
            add(self._snow(), kit.snow)

    def _snow(self):
        """A pillow of snow on every hedge."""
        plan = self.plan
        if not self.course.walls:
            return None
        d = -plan._from_cells(self.course.walls, 0.13) - 0.15 + 0.24 * _wave(np.stack([plan.gx, plan.gz * 0, plan.gz], -1).reshape(-1, 3), 3.0, 9).reshape(plan.gx.shape)
        tri, _ = gd.region(plan, d)
        plan.drift, plan.grad["drift"] = d, np.gradient(d, plan.z, plan.x)
        p = tri.reshape(-1, 2)
        k = np.clip(plan.sample("drift", p[:, 0], p[:, 1]) / 0.16, 0, 1)
        away = gd._slope(plan, "drift", p)
        fall = 2 * 0.07 / 0.16 * (1 - k)
        n = np.column_stack([-away[:, 0] * fall, np.ones(len(p)), -away[:, 1] * fall])
        return gd.flat(tri, gd.HEDGE_H - 0.03 + 0.07 * (1 - (1 - k) ** 2), n / np.linalg.norm(n, axis=1, keepdims=True))

    def _keep_off(self) -> list:
        """Where nothing grows: the stones and plates let into the lawn."""
        c, at = self.course, self.plan.at
        out = list(self.clear)
        out += [(*at(cell), 0.445, None) for cell in c.pads]
        out += [(*at(cell), 0.405) for cell in c.flags]
        out.append((*at(c.start), 0.41))
        out.append((*at(c.exit), 0.485))
        for bx, bz, opt in c.bumper_defs:
            x, z = bx - self.plan.W / 2, bz - self.plan.H / 2
            amp = opt.get("amp", 0.0) if opt.get("axis") else 0.0
            for k in np.linspace(-amp, amp, max(1, int(amp * 24) + 1)):
                out.append((x + (k if opt.get("axis") == "x" else 0), z + (k if opt.get("axis") == "z" else 0), 0.055 if amp else 0.15))
        return out

    def _lawn(self, add, rng, thick: float) -> None:
        look, kit, plan = self.look, self.kit, self.plan
        W, H = plan.W, plan.H
        off = self._keep_off()
        at, edge, wild = gd.grass_places(plan, int(620 * thick), rng, off)
        inside = at[~wild]
        cx, cz = inside[:, 0] + W / 2, inside[:, 1] + H / 2
        tone = _tone(cx, cz)
        # each stripe is laid the way the mower went
        way = np.sign(np.sin(math.pi * cx) * np.sin(math.pi * cz))
        pos = np.column_stack([inside[:, 0], np.zeros(len(inside)), inside[:, 1]])
        shade = tone * self._shaded(inside[:, 0], inside[:, 1]) * (0.9 + 0.2 * _wave(pos, 1.3, 5))
        add(gd.blades(pos, rng, look.tall, np.column_stack([way * 0.2, np.zeros(len(way))]), wide=0.021, shade=shade), kit.grass)
        for colours, many in (look.litter,) if look.litter else ():
            spots, _e, wild = gd.grass_places(plan, 60, rng, off)
            spots = spots[~wild]
            spots = spots[: int(len(spots) * many / 60)]
            if look.key == "meadow":                                 # daisies, in little drifts
                spots = spots[_wave(np.column_stack([spots[:, 0], spots[:, 0] * 0, spots[:, 1]]), 0.9, 8) > 0.35]
                self._flowers(add, spots, rng, ((colours[0], (255, 208, 70), 1),), size=0.032, height=look.tall)
            else:
                k = rng.integers(0, len(colours), len(spots))
                for i, colour in enumerate(colours):
                    p = spots[k == i]
                    pos = np.column_stack([p[:, 0], np.full(len(p), look.tall * 0.9), p[:, 1]])
                    add(gd.leaves(pos, np.tile([[0.0, 1.0, 0.0]], (len(p), 1)), rng, size=(0.13, 0.085), wild=0.5, stand=0.01), _coloured(kit.petal, colour))

    def _border(self, add, rng, thick: float) -> None:
        """Outside the wall nobody mows."""
        look, kit, plan = self.look, self.kit, self.plan
        at, edge, wild = gd.grass_places(plan, int(420 * thick), rng)
        at, edge = at[wild], edge[wild]
        drop = -0.13 * (1 - np.clip(edge / 0.3, 0, 1)) ** 2
        away = gd._slope(plan, "edge", at)
        over = np.clip(1 - edge / 0.25, 0, 1)[:, None]
        pos = np.column_stack([at[:, 0], drop, at[:, 1]])
        front = at[:, 1] > plan.H / 2                                # never so high that it hides the board
        tall = np.where(front, 0.12, 0.2) * (0.7 + 0.7 * _wave(pos, 1.7, 6))
        add(gd.blades(pos, rng, tall, -away * over * 1.3, wide=0.03, wild=0.4, shade=0.72 + 0.4 * _wave(pos, 1.7, 6), bend=True), kit.grass)
        spots, edge, wild = gd.grass_places(plan, int(26 * thick), rng)
        spots = spots[wild & (edge > 0.1)]
        spots = spots[_wave(np.column_stack([spots[:, 0], spots[:, 0] * 0, spots[:, 1]]), 1.1, 7) > 0.42]
        self._flowers(add, spots, rng, look.flowers, size=0.07, height=0.15)

    def _flowers(self, add, spots, rng, kinds, size: float, height: float) -> None:
        if not len(spots):
            return
        share = np.array([k[2] for k in kinds], np.float64)
        pick = rng.choice(len(kinds), len(spots), p=share / share.sum())
        for i, (petals, heart, _n) in enumerate(kinds):
            p = spots[pick == i]
            if not len(p):
                continue
            pos = np.column_stack([p[:, 0], height + rng.uniform(-0.02, 0.05, len(p)) * (size / 0.07), p[:, 1]])
            add(_scatter(_daisy(size), pos, rng, tip=0.35), _coloured(self.kit.petal, petals))
            add(_scatter(mesh.sphere(size * 0.32, 6, 4).transformed(m3.scale(1, 0.6, 1)), pos + (0, size * 0.1, 0), rng), _coloured(self.kit.petal, heart))

    def _topiary(self, add, rng, thick: float) -> None:
        """A clipped ball on each of the wall's far corners: at the near ones it would hide the lawn."""
        plan, kit = self.plan, self.kit
        for x in (-1, 1):
            at = np.array((x * (plan.W / 2 + 0.16), gd.KERB_H + 0.36, -plan.H / 2 - 0.16))
            r = 0.3
            ball = mesh.sphere(r * 0.9, 20, 12).transformed(m3.translate(*at))
            add(ball, kit.core)
            add(ball, kit.shade)
            n = gd._unit(rng.normal(0, 1, (int(760 * thick), 3)))
            add(gd.leaves(at + n * r, n, rng, size=(0.088, 0.054), shade=0.62 + 0.42 * np.clip(n[:, 1] + 0.4, 0, 1)), kit.leaf)

    def _rails(self, add) -> None:
        """The slots the moving toadstools slide along."""
        for bx, bz, opt in self.course.bumper_defs:
            if not opt.get("axis"):
                continue
            long = 2 * opt["amp"] + 0.12
            at = m3.translate(bx - self.plan.W / 2, 0, bz - self.plan.H / 2) @ (m3.identity() if opt["axis"] == "x" else m3.rotate_y(math.pi / 2))
            add(mesh.merge([mesh.box(long, 0.06, 0.035).transformed(at @ m3.translate(0, 0.008, s * 0.055)) for s in (-1, 1)]), self.kit.brass)
            add(mesh.box(long, 0.03, 0.07).transformed(at @ m3.translate(0, 0.002, 0)), self.kit.slot)

    def _streams(self) -> list:
        """The water over the one-way ramps, a mesh for each way it runs: (surface mesh, direction)."""
        if not self.course.ramps:
            return []
        plan, out = self.plan, []
        tri, _ = gd.region(plan, -plan.water)
        mid = tri.mean(axis=1)
        cell = np.floor(mid + (plan.W / 2, plan.H / 2)).astype(int)
        ways = self.course.ramps
        for way in sorted(set(ways.values())):
            pick = np.array([ways.get((int(i), int(j)), _nearest(ways, i, j)) == way for i, j in cell], bool)
            if not pick.any():
                continue
            m = gd.flat(tri[pick], gd.WATER_Y)
            x, z = m.positions[:, 0], m.positions[:, 2]
            dx, dz = way
            m.uvs = np.column_stack([x * -dz + z * dx, -(x * dx + z * dz)]).astype(F32)
            m.tangents = np.tile(F32([[-dz, 0, dx, 1]]), (len(x), 1))
            out.append((mesh.Mesh(self.kit.ctx, m) if self.kit.ctx is not None else m, way))
        return out

    def _lanterns(self, rng) -> list:
        """Where paper lanterns stand: along the hedges, no two near each other."""
        spots = []
        for i, j in sorted(self.course.walls, key=lambda c: (c[0] * 7 + c[1] * 13) % 11):
            p = self.plan.at((i, j))
            if all(math.hypot(p[0] - q[0], p[1] - q[1]) > 3.3 for q in spots):
                spots.append(p)
        out = [(x, gd.HEDGE_H + 0.02, z) for x, z in spots[:12]]
        # and on the wall round the board, where no hedge is near enough to light it
        w, h = self.plan.W / 2 + 0.15, self.plan.H / 2 + 0.15
        wall = [(-w, h), (w, h)] + [(x * w, z) for x in (-1, 1) for z in (0.0,)] + [(x * w, z * h) for x in (-0.5, 0.5, 0.0) for z in (-1, 1)]
        for x, z in wall:
            if all(math.hypot(x - q[0], z - q[2]) > 3.0 for q in out):
                out.append((x, gd.KERB_H + 0.01, z))
        return out

    # ---------------------------------------------------------------- drawing
    def things(self) -> list:
        """Every mesh of the course, to send to the GPU ahead of time."""
        return [part for part, _mat in self.parts] + [part for part, _way in self.streams]

    def lights(self, board, t: float = 0.0, home: float = 0.0, flare: float = 0.0) -> list:
        """The lamps of the garden and the glow of the cup, brighter when it is time to go ``home``. ``flare``: how much
        brighter the northern lights are just now."""
        ex, ez = self.plan.at(self.course.exit)
        put = lambda p: tuple(float(v) for v in (board @ np.array([*p, 1.0]))[:3])  # noqa: E731
        k = 1.0 if self.look.lanterns or self.look.snow else 0.6
        out = [PointLight(put((ex, 0.35, ez)), cast3d.CUP, 1.6 * k * (1.0 + 2.0 * home), 2.6 + 0.8 * home, soft=0.4)]
        for colour, x, z in self.look.curtains:                      # the northern lights sweep over the snow
            sway = math.sin(t * 0.31 + x)
            out.append(PointLight((x * self.plan.W + 1.5 * sway, 5.5, z * self.plan.H), colour, 46.0 * (1.0 + flare), 14.0, soft=4.0))
        for i, p in enumerate(self.lamps):
            flick = 1 + 0.05 * math.sin(t * 7.0 + i * 2.1) + 0.03 * math.sin(t * 13.0 + i)
            out.append(PointLight(put((p[0], p[1] + 0.42, p[2])), (255, 160, 84), 9.0 * flick, 5.0, soft=0.8))
        return out

    def draw(self, r, board, t: float = 0.0, gems=None, lit=None, marble=None, sun=(0.0, 1.0, 0.0), bumpers=None, taken=None, bend=(0.0, 0.0), home: float = 0.0) -> None:
        """Queue the course. ``gems``: cells still holding one (default: all), and ``taken``: how far each of the others
        has gone (cell: 0..1). ``lit``: how open each checkpoint's buds are (cell: 0..1). ``marble``: its matrix in the
        board's frame, how it has rolled and how bright the light in its shadow is, or None. ``bumpers``: (x, z, squash,
        lean) in the course's own coordinates. ``bend``: how far the masts and the lanterns lean (radians: x, z).
        ``home``: how much the cup calls."""
        kit, c, at = self.kit, self.course, self.plan.at
        put = lambda pieces, m: [r.draw(p, mat, board @ m @ q, **({} if tint is None else {"tint": tint})) for p, mat, q, tint in pieces]  # noqa: E731
        for part, mat in self.parts:
            r.draw(part, mat, board)
        if self.streams:
            kit.water.uv_shift = (0.0, t * 0.55 % 1.0)
            kit.foam.uv_shift = (0.0, t * 0.8 % 1.0)
            for part, _way in self.streams:
                r.draw(part, kit.water, board)
                r.draw(part, kit.foam, board @ m3.translate(0, 0.004, 0))
        cast = kit.cast
        for cell, way in c.ramps.items():
            x, z = at(cell)
            put(cast["plates"].under_water(way, gd.BED_Y + 0.004), m3.translate(x, 0, z))
        for cell, way in c.pads.items():
            x, z = at(cell)
            put(cast["plates"].pose(way, t), m3.translate(x, 0, z))
        for i, cell in enumerate(sorted(c.gems)):
            gone = 0.0 if gems is None or cell in gems else (taken or {}).get(cell, 1.0)
            if gone < 1.0:
                x, z = at(cell)
                put(cast["gem"].pose(t, i * 1.7, gone), m3.translate(x, 0, z))
        for cell in c.flags:
            x, z = at(cell)
            put(cast["flags"].checkpoint(t + cell[0], (lit or {}).get(cell, 0.0), bend), m3.translate(x, 0, z))
        x, z = at(c.exit)
        put(cast["cup"].pose(t, home), m3.translate(x, 0, z))
        put(cast["flags"].cup(t, bend), m3.translate(x, 0, z))
        x, z = at(c.start)
        put([(cast["flags"].slab, cast["flags"].stone, m3.translate(0, -0.012, 0), None)], m3.translate(x, 0, z))
        for x, z, squash, push in (bumpers if bumpers is not None else [(b[0], b[1], 0.0, (0, 0)) for b in c.bumper_defs]):
            put(cast["toadstool"].pose(squash, push), m3.translate(x - self.plan.W / 2, 0, z - self.plan.H / 2))
        for i, (x, y, z) in enumerate(self.lamps):               # paper: the least breath rocks them, each in its own time
            k = 0.5 + 0.06 * (i % 4)
            stir = 0.05 * math.sin(t * (1.1 + 0.13 * (i % 5)) + i) if t else 0.0
            m = board @ m3.translate(x, y, z) @ m3.rotate_x(bend[1] * k + 0.5 * stir) @ m3.rotate_z(-bend[0] * k - stir)
            ball, ends, pool = kit.lamp
            r.draw(ball, kit.paper, m)
            r.draw(ends, kit.iron, m)
            r.draw(pool, kit.halo, m @ m3.translate(0, 0.38, 0))
        if marble is not None:
            where, turn, *spot = marble
            put(cast["marble"].pose(turn, sun, *spot), where)

    def release(self) -> None:
        if self.kit.ctx is not None:
            for part in self.things():
                part.release()


def _nearest(ways: dict, i: int, j: int):
    return ways[min(ways, key=lambda c: (c[0] - i) ** 2 + (c[1] - j) ** 2)]


def _wave(pos, f: float, seed: int) -> np.ndarray:
    """Slow, uneven variation over the ground (0..1)."""
    rng = np.random.default_rng(seed)
    w = rng.normal(0, 1, (5, 3)) * f
    ph = rng.uniform(0, math.tau, 5)
    return 0.5 + 0.5 * np.clip(np.sin(np.asarray(pos) @ w.T + ph).sum(axis=1) / 2.4, -1, 1)


def _coloured(material: Material, colour, roughness: float | None = None, casts: bool = False) -> Material:
    return replace(material, base_color=colour, roughness=material.roughness if roughness is None else roughness, casts_shadow=casts)


def _daisy(size: float, petals: int = 6) -> mesh.MeshData:
    """A flower from above: a star of petals, cupped a little."""
    pos, idx = [], []
    for i in range(petals):
        a = i * math.tau / petals
        w = math.tau / petals * 0.42
        b = len(pos)
        pos += [(0, 0, 0), (math.cos(a - w) * size * 0.62, size * 0.1, math.sin(a - w) * size * 0.62), (math.cos(a) * size, size * 0.2, math.sin(a) * size), (math.cos(a + w) * size * 0.62, size * 0.1, math.sin(a + w) * size * 0.62)]
        idx += [b, b + 2, b + 1, b, b + 3, b + 2]
    return mesh.MeshData(np.array(pos), np.tile([[0.0, 1.0, 0.0]], (len(pos), 1)), None, np.array(idx, np.uint32))


def _scatter(data: mesh.MeshData, places, rng, turn: bool = True, tip: float = 0.0) -> mesh.MeshData:
    """Copies of a small mesh at each of ``places``, each turned its own way, as one mesh."""
    n, k = len(places), len(data.positions)
    a = rng.uniform(0, math.tau, n) if turn else np.zeros(n)
    c, s = np.cos(a), np.sin(a)
    x, y, z = data.positions.T
    size = rng.uniform(0.8, 1.2, (n, 1))
    px, pz = c[:, None] * x + s[:, None] * z, c[:, None] * z - s[:, None] * x
    lx, lz = rng.normal(0, tip, (2, n, 1)) if tip else np.zeros((2, n, 1))
    pos = np.stack([px * size, (y + px * lx + pz * lz) * size, pz * size], axis=-1) + np.asarray(places)[:, None, :]
    nx, ny, nz = data.normals.T
    nor = np.stack([c[:, None] * nx + s[:, None] * nz - lx * ny, np.broadcast_to(ny, (n, k)), c[:, None] * nz - s[:, None] * nx - lz * ny], axis=-1).reshape(-1, 3)
    nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)
    idx = (np.arange(n)[:, None] * k + np.asarray(data.indices)[None]).reshape(-1)
    return mesh.MeshData(pos.reshape(-1, 3), nor, None, idx.astype(np.uint32))


def marble_at(plan: gd.Plan, x: float, z: float, drop: float = 0.0) -> np.ndarray:
    """Where the marble is, from the game's own coordinates."""
    return m3.translate(x - plan.W / 2, physics.R - drop, z - plan.H / 2)


POST = dict(bloom=0.07, threshold=1.0, vignette=0.28)


class Bench(Plot):
    """A strip of lawn with one of everything on it, to look at them side by side."""

    PLACES = (("Marble", -3.2), ("Gem", -2.3), ("Bumper", -1.34), ("Speed plate", -0.3), ("Checkpoint", 0.78), ("Reached", 1.86), ("Exit", 2.96))
    Z = 0.3
    clear = ((PLACES[3][1], Z, 0.445, None), (PLACES[4][1], Z, 0.405), (PLACES[5][1], Z, 0.405), (PLACES[6][1], Z, 0.485), (PLACES[2][1], Z, 0.15))

    def __init__(self, kit: Kit):
        course = physics.Course("Bench", "\n".join(["." * 9] * 3), 60)
        course.exit = (self.PLACES[6][1] + 4.0, self.Z + 1.0)
        super().__init__(kit, course, seed=3)

    def draw(self, r, t: float, sun) -> None:
        cast = self.kit.cast
        put = lambda pieces, m: [r.draw(p, mat, m @ q, **({} if tint is None else {"tint": tint})) for p, mat, q, tint in pieces]  # noqa: E731
        for part, mat in self.parts:
            r.draw(part, mat)
        pieces = (cast["marble"].pose(m3.rotate_y(0.7) @ m3.rotate_x(0.5), sun), cast["gem"].pose(t, 0.4), cast["toadstool"].pose(), cast["plates"].pose((1, 0), t),
                  cast["flags"].checkpoint(t, 0.0), cast["flags"].checkpoint(t + 0.4, 1.0), cast["cup"].pose(t) + cast["flags"].cup(t))
        for i, (_name, x) in enumerate(self.PLACES):
            put(pieces[i], m3.translate(x, physics.R if i == 0 else 0.0, self.Z))
