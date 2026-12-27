"""Tumble Block's look in 3D: a temple of pillars standing in a lake, at four times and in four places.

Every floor the rules know is the top of a pillar (``temple3d``), so the void between them has a depth that can be seen: water,
and what grows and lies in it (``lake3d``). The block is a case of gold and amber glass with two lights inside, a blue and a
pink one, which are the two cubes it comes apart into. The camera is the classic window's own.

``LOOKS`` holds the four places, ``Shared`` the shapes they have in common, ``Kit`` one place's materials, ``Board`` a level as
pillars, ``Lake`` what lies round it, and ``Block`` the thing that is rolled. Nothing reaches OpenGL until it is first drawn,
so all of it can be made on another thread.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.material import Material, srgb_to_linear
from ...engine.renderer3d import Camera, Fog, PointLight
from . import lake3d as lk
from . import surfaces3d as sf
from . import temple3d as tp
from .rules import BRIDGE, FRAGILE, GOAL, HARD, SOFT, TELE

F32 = np.float32


@dataclass(frozen=True)
class Look:
    """One of the four places: its light, its air, and what it is made of."""

    key: str
    name: str
    sun: tuple                                       # height and direction in degrees (0: from the right, 90: from the player's side)
    sunlight: tuple                                  # colour, strength
    sky: dict                                        # how the sky that lights everything is made
    air: float                                       # how strong its light is
    fog: tuple                                       # colour, density, how fast it thins upwards, most it hides
    floor: tuple                                     # the floors' two colours, in turn
    stone: tuple                                     # the pillars under them
    motif: str                                       # what is carved into some of the floors
    clay: tuple                                      # floors that break
    ground: dict                                     # turf, rock, bed
    water: dict                                      # how the lake is made
    greens: tuple                                    # colours of leaves and grass, and how common each is
    lamp: tuple = ((255, 190, 110), 5.0)             # the block's own light on the floors
    glow: float = 0.0                                # how bright the carved lines shine
    bright: float = 1.2                              # how much lighter the floors are than their pillars' stone
    post: dict = field(default_factory=dict)


LOOKS = {
    "meadow": Look(
        "meadow", "Meadow", sun=(47.0, 236.0), sunlight=((255, 236, 200), 9.6),
        sky=dict(zenith=(122, 170, 226), horizon=(214, 232, 244), glow=(255, 240, 214), brightness=2.4, stars=0.0), air=2.9,
        fog=((120, 190, 200), 0.004, 0.10, 0.5), floor=((240, 232, 206), (196, 202, 166)), stone=(180, 176, 150), motif="lily",
        clay=(226, 142, 92), ground=dict(turf=(98, 158, 62), rock=(178, 172, 150), bed=(226, 214, 172)),
        water=dict(color=(10, 138, 150), alpha=0.94, soft=4.6, roughness=0.07, ripple=1.4),
        greens=(((92, 160, 58), 4), ((126, 186, 70), 3), ((66, 132, 62), 3), ((164, 202, 82), 1)),
        post=dict(exposure=1.0, saturation=1.1, contrast=1.05)),
    "dusk": Look(
        "dusk", "Dusk", sun=(35.0, 252.0), sunlight=((255, 164, 112), 8.0),
        sky=dict(zenith=(88, 84, 164), horizon=(240, 146, 122), glow=(255, 150, 96), brightness=2.0, stars=0.0), air=7.0,
        fog=((134, 98, 156), 0.018, 0.3, 0.8), floor=((206, 180, 222), (172, 148, 200)), stone=(150, 120, 160), motif="moth",
        clay=(238, 146, 84), ground=dict(turf=(150, 112, 136), rock=(150, 110, 128), bed=(120, 92, 116)),
        water=dict(color=(134, 98, 156), alpha=0.95, soft=3.0, roughness=0.08, ripple=2.7, planar=0.7, metallic=0.4),
        greens=(((112, 104, 84), 3), ((146, 118, 88), 3), ((92, 84, 104), 3), ((186, 128, 92), 1)),
        lamp=((255, 176, 96), 9.0), post=dict(exposure=1.0, saturation=0.96, contrast=1.08)),
    "frost": Look(
        "frost", "Frost", sun=(38.0, 214.0), sunlight=((206, 224, 255), 4.8),
        sky=dict(zenith=(26, 58, 122), horizon=(92, 150, 200), glow=(90, 230, 190), brightness=2.2, stars=0.4), air=5.0,
        fog=((92, 140, 190), 0.008, 0.16, 0.6), floor=((226, 238, 250), (178, 204, 228)), stone=(112, 134, 166), motif="star",
        clay=(112, 250, 202), ground=dict(turf=(232, 240, 250), rock=(96, 116, 146), bed=(90, 120, 150)),
        water=dict(frozen=True, roughness=1.0, planar=0.55),
        greens=(((38, 82, 84), 4), ((52, 100, 92), 3), ((30, 66, 80), 3)),
        lamp=((255, 184, 104), 8.0), bright=1.5, post=dict(exposure=1.05, saturation=1.08, contrast=1.06)),
    "neon": Look(
        "neon", "Neon", sun=(52.0, 210.0), sunlight=((150, 150, 255), 2.4),
        sky=dict(zenith=(30, 14, 56), horizon=(84, 30, 120), glow=(150, 40, 170), brightness=2.2, stars=1.0), air=26.0,
        fog=((40, 18, 78), 0.012, 0.2, 0.75), floor=((104, 104, 164), (72, 70, 126)), stone=(92, 88, 146), motif="thread",
        clay=(214, 96, 84), ground=dict(turf=(74, 62, 122), rock=(92, 84, 148), bed=(40, 36, 70)),
        water=dict(color=(226, 220, 255), alpha=1.0, roughness=0.03, planar=1.0, metallic=0.8),
        greens=(((160, 220, 255), 1), ((220, 200, 255), 1)),
        lamp=((255, 184, 104), 7.0), glow=4.2, post=dict(exposure=1.12, saturation=1.1, contrast=1.06)),
}
PLACES = tuple(LOOKS)                                # in the order of the game's worlds
POST = dict(bloom=0.09, threshold=1.0, vignette=0.32)
GROUPS = ((255, 70, 128), (255, 196, 40), (64, 132, 255))             # the plates and their bridges
TWINS = ((64, 214, 255), (255, 118, 196))            # the two cubes, and the two lights in the block
INLAY = ((0, 124, 196), (214, 30, 122))              # their marks on pale floors
AMBER = (255, 158, 48)                               # what the block is made of


def lin(rgb, k: float = 1.0) -> tuple:
    return tuple(srgb_to_linear(c) * k for c in rgb[:3])


def _tint(rgb, k: float = 1.0) -> tuple:
    return (*lin(rgb, k), 1.0)


def environment(ctx, look: Look, size=(512, 256), samples: int = 64):
    """The light of one place: its sky, and the sun or the moon."""
    from ...engine.environment import Environment

    up, round_ = (math.radians(a) for a in look.sun)
    env = Environment.night(ctx, moon_elevation=up, moon_azimuth=round_, ground=tuple(c * 0.5 for c in look.fog[0]), size=size, samples=samples, **look.sky)
    env.sun_color = lin(*look.sunlight)
    env.intensity = look.air
    return env


def fog(look: Look) -> Fog:
    """Its air, thickest over the water: what is far below the floors is a little farther away than it is."""
    colour, density, falloff, most = look.fog
    return Fog(density=density, height_falloff=falloff, base_height=tp.WATER, color=lin(colour), max_opacity=most, sun_scatter=0.4)


# ---------------------------------------------------------------------------- the camera: the classic game's own, a step back at most
FOV, PITCH, YAW = 32.0, -0.84, 0.46
ROW = 340 / 720                                      # how far down the window the middle of the level is
FOLLOW = 0.16                                        # how much of the block's way from the middle the view goes along with
ROOM = (-0.96, 0.74)                                 # the rows of the picture (-1 to 1) that floors and block keep to: panels lie above


@functools.lru_cache(maxsize=64)
def framing(level) -> tuple:
    """(the middle of a level's floors in the engine's world, how far away the camera is, how far up the picture it looks).

    The classic view, as long as every floor and the block standing on any of them is in it from all four sides, below the panels
    at the top. Where it cuts something off the camera steps back, along the same line, only as far as it has to."""
    p = np.array([tp.place(level, c) for c in level.tiles])
    lo, hi = p.min(axis=0), p.max(axis=0)
    mid = (lo + hi) / 2
    radius = float(np.hypot(p[:, 0] - mid[0], p[:, 2] - mid[2]).max()) + 0.7
    classic, up = max(15.0, radius * 3.4), 2 * ROW - 1
    corners = np.array([(x, y, z) for x in (-0.5, 0.5) for y in (0.0, 2.0) for z in (-0.5, 0.5)])
    distance = classic
    while True:
        low, high = _rows(p, mid, distance, corners)
        if high - low <= ROOM[1] - ROOM[0] or distance > 1.5 * classic:
            break
        distance += 0.01 * classic
    return (float(mid[0]), 0.0, float(mid[2])), distance, float(min(max(up, high - ROOM[1]), low - ROOM[0]))


def _rows(p, mid, distance: float, corners) -> tuple:
    """The lowest and the highest row (-1 to 1, the middle of the view at 0) that floors or a block standing on one take up."""
    low, high = 0.0, 0.0
    for turn in range(4):
        yaw = YAW + turn * math.pi / 2
        flat = np.array((math.sin(yaw), 0.0, -math.cos(yaw)))
        ahead = flat * math.cos(PITCH) + (0.0, math.sin(PITCH), 0.0)
        above = flat * -math.sin(PITCH) + (0.0, math.cos(PITCH), 0.0)
        for at in p:
            eye = mid + (at - mid) * FOLLOW + (0.0, 0.35, 0.0) - ahead * distance
            q = np.concatenate([p + c for c in corners if c[1] == 0] + [at + corners]) - eye
            y = (q @ above) / (q @ ahead) / math.tan(math.radians(FOV) / 2)
            low, high = min(low, float(y.min())), max(high, float(y.max()))
    return low, high


def camera(level, turn: float = 0.0, at=None) -> Camera:
    """The view of a level, turned by so many quarters; ``at``: where the block is, in the engine's world."""
    mid, distance, up = framing(level)
    at = mid if at is None else at
    target = (mid[0] + (at[0] - mid[0]) * FOLLOW, 0.35, mid[2] + (at[2] - mid[2]) * FOLLOW)
    return aimed(target, distance, YAW + turn * math.pi / 2, up=up)


def aimed(target, distance: float, yaw: float = YAW, pitch: float = PITCH, up: float = 2 * ROW - 1, aside: float = 0.0) -> Camera:
    ahead = np.array((math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch)))
    return Camera(position=tuple(np.asarray(target) - ahead * distance), target=tuple(target), fov=FOV, near=1.0, far=300.0, shift=(aside, up))


@functools.lru_cache(maxsize=128)
def staged(level, stage: tuple, aspect: float, swing: float = 0.0) -> tuple:
    """(the middle of a level's floors, how far away the camera is, how far the picture is slid) to show all of it in one part of
    a window: ``stage`` is that part's middle and its size, each from 0 to 1. It still fits when the view swings by ``swing``."""
    p = np.array([tp.place(level, c) for c in level.tiles])
    mid = (p.min(axis=0) + p.max(axis=0)) / 2
    start = np.array(tp.place(level, level.start))
    around = np.array([(x, 0.0, z) for x in (-0.5, 0.5) for z in (-0.5, 0.5)])
    q = np.concatenate([*(p + c for c in around), *(start + c + (0.0, 2.0, 0.0) for c in around[:, None])]) - mid
    x, y, w, h = stage
    tall = math.tan(math.radians(FOV) / 2)
    distance, boxes = 24.0, []
    for _ in range(12):                              # nearer or farther until it just fits
        boxes = []
        for yaw in (YAW - swing, YAW, YAW + swing):
            ahead = np.array((math.sin(yaw) * math.cos(PITCH), math.sin(PITCH), -math.cos(yaw) * math.cos(PITCH)))
            right = np.array((math.cos(yaw), 0.0, math.sin(yaw)))
            far = q @ ahead + distance
            boxes.append((q @ right / far / tall / aspect, q @ np.cross(right, ahead) / far / tall))
        wide, high = (max(float(np.ptp(b[k])) for b in boxes) / 2 for k in (0, 1))
        distance *= max(wide / w, high / h)
    side, up = ((float(boxes[1][k].min()) + float(boxes[1][k].max())) / 2 for k in (0, 1))
    return tuple(float(v) for v in mid), distance, (side - (2 * x - 1), up - (1 - 2 * y))


# ---------------------------------------------------------------------------- what everything is made of
class Maker:
    """Makes shapes and pictures for the GPU, or the plain data without one, and gives back what it made."""

    def __init__(self, ctx=None):
        self.ctx = ctx
        self.made: list = []

    def mk(self, data):
        out = data if self.ctx is None else mesh.Mesh(self.ctx, data)
        self.made.append(out)
        return out

    def parts(self, pieces: dict) -> dict:
        return {k: self.mk(d) for k, d in pieces.items()}

    def picture(self, img, **kw):
        """A picture on its way to the GPU, or nothing without one."""
        if self.ctx is None:
            return None
        out = textures.Later(self.ctx, img, **{"repeat": True, "bleed": False, **kw})
        self.made.append(out)
        return out

    def release(self) -> None:
        if self.ctx is not None:
            for thing in self.made:
                thing.release()
        self.made = []


class Shared(Maker):
    """The shapes, and the pictures that all four places use."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        mk = self.mk
        self.pillars = [mk(tp.pillar(k)) for k in range(tp.WIDE)]
        self.tops = [mk(tp.carved_top(k)) for k in range(tp.WIDE)]
        self.brittle = [self.parts(tp.brittle(k)) for k in range(3)]
        self.shards = [[(at, mk(piece)) for at, piece in tp.shards(k)] for k in range(3)]        # the same clay, once it has broken
        self.soft = [self.parts(tp.soft_plate(k + 1)) for k in range(3)]
        self.hard = [self.parts(tp.hard_plate(k + 1)) for k in range(3)]
        self.bridges = [self.parts(tp.bridge(k + 1)) for k in range(3)]
        self.gate, self.landing, self.goal = self.parts(tp.gate()), mk(tp.landing()), self.parts(tp.goal())
        self.lift, self.beam = mk(tp.beam(0.44, 1.0)), mk(tp.beam(tp.SHAFT, 1.0, flare=0.06))
        self.half, self.heart = self.parts(tp.half_block()), mk(tp.heart())
        self.unit = mk(mesh.plane(1.0, 1.0))
        self.things: dict = {}
        pic = self.picture
        paint, bumps = sf.stone()
        self.stone = pic(paint), pic(bumps, srgb=False)
        paint, bumps = sf.clay()
        self.clay = pic(paint), pic(bumps, srgb=False)
        self.dents = pic(sf.enamel(), srgb=False)
        self.letters = [pic(sf.letter(c), repeat=False, bleed=False) for c in "AB"]
        self.halo, self.shine = pic(sf.glow(), repeat=False), pic(sf.beam(), repeat=False)
        self.gold = Material("gold", base_color=(255, 178, 74), metallic=0.4, roughness=0.32, emissive=(255, 146, 50), emissive_strength=0.2, normal_tex=self.dents, normal_scale=0.25)
        self.bronze = Material("bronze", base_color=(214, 156, 98), metallic=0.65, roughness=0.36, normal_tex=self.dents, normal_scale=0.5)
        self.enamel = Material("enamel", roughness=0.16, normal_tex=self.dents, normal_scale=0.35, emissive=(255, 255, 255), emissive_strength=0.0)
        self.ivory = Material("ivory", base_color=(255, 250, 238), roughness=0.4, emissive=(255, 250, 238), emissive_strength=0.25)
        self.light = Material("light", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=1.0, casts_shadow=False)
        self.lining = Material("lining", base_color=(255, 190, 90), metallic=0.6, roughness=0.5, emissive=(255, 176, 74), emissive_strength=4.0, emissive_tex=self.shine)
        self.halos = Material("halo", base_color=(0, 0, 0), roughness=1.0, alpha_mode="add", emissive=(255, 255, 255), emissive_strength=1.0, emissive_tex=self.halo, casts_shadow=False, double_sided=True, fog=0.0)
        self.beams = Material("beam", base_color=(0, 0, 0), roughness=1.0, alpha_mode="add", emissive=(255, 255, 255), emissive_strength=1.0, emissive_tex=self.shine, casts_shadow=False, double_sided=True, fog=0.0)
        thick, lit = sf.honey()
        self.pane = Material("pane", alpha_mode="blend", roughness=0.05, casts_shadow=False, base_color_tex=pic(thick, repeat=False), emissive=(255, 255, 255), emissive_strength=1.6, emissive_tex=pic(lit, repeat=False))
        self.honey = Material("honey", roughness=0.08, base_color_tex=self.pane.base_color_tex, emissive=(255, 255, 255), emissive_strength=1.6, emissive_tex=self.pane.emissive_tex)
        self.inside = Material("inside", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=1.0, emissive_tex=pic(sf.lit_wall(), repeat=False))
        self.jewel = Material("jewel", roughness=0.12, emissive=(255, 255, 255), emissive_strength=0.55, casts_shadow=False)
        self.letter = [Material(f"letter {c}", roughness=0.3, alpha_mode="blend", base_color_tex=t, casts_shadow=False, emissive=(255, 255, 255), emissive_strength=0.0) for c, t in zip("AB", self.letters, strict=True)]

    def thing(self, name: str, kind: int):
        """A shape from the lake, made when a lake first needs it: a mesh, or the parts of one."""
        if (name, kind) not in self.things:
            make = _THINGS[name]
            got = make(kind)
            self.things[name, kind] = self.parts(got) if isinstance(got, dict) else self.mk(got)
        return self.things[name, kind]


_THINGS = {
    "boulder": lambda k: lk.boulder(40 + k), "stump": tp.stump, "fallen": tp.fallen, "snowcap": lambda k: lk.snowcap(40 + k),
    "tuft": lambda k: lk.tuft(10 + k), "reed": lambda k: lk.tuft(20 + k, 13, 0.85, 0.16, 0.22, 0.034), "flower": lambda _k: lk.lotus(6, 0.7),
    "crown": lambda k: lk.crown(30 + k), "trunk": lk.trunk, "pad": lambda _k: lk.card(), "mist": lambda _k: lk.card(), "lotus": lambda _k: lk.lotus(),
    "lantern": lambda _k: lk.paper_lantern(), "fir": lk.fir, "shard": lambda k: lk.shards(50 + k), "ivy": lambda k: lk.ivy(60 + k),
    "fringe": lambda k: lk.fringe(70 + k), "icicles": lambda k: lk.icicles(80 + k), "drift": lambda k: lk.drift(90 + k), "moth": lambda _k: lk.moth(),
    "thread": lambda _k: tp.thread(),
}


DRESSING = {"meadow": ("ivy", "fringe"), "dusk": ("fringe",), "frost": ("drift", "icicles"), "neon": ("thread",)}


class Kit(Maker):
    """The materials of one place."""

    def __init__(self, shared: Shared, key: str):
        super().__init__(shared.ctx)
        self.shared, self.key, self.look = shared, key, LOOKS[key]
        look, pic = self.look, self.picture
        paint, bumps = shared.stone
        polished = key == "neon"
        rough = 0.3 if polished else 0.78
        self.stone = Material("stone", base_color=look.stone, roughness=0.42 if polished else 0.86, base_color_tex=paint, normal_tex=bumps, normal_scale=0.9)
        self.tops = []
        for kind in ("plain", look.motif):
            top, cut, lines = sf.carved(kind)
            shine = dict(emissive=(196, 226, 255), emissive_strength=look.glow, emissive_tex=pic(lines)) if look.glow else {}
            self.tops.append(Material(f"floor {kind}", roughness=rough, base_color_tex=pic(top), normal_tex=pic(cut, srgb=False), normal_scale=0.95, **shine))
        paint, bumps = shared.clay
        icy = key == "frost"
        self.clay = Material("clay", base_color=look.clay, roughness=0.12 if icy else 0.62, base_color_tex=paint, normal_tex=bumps, emissive=look.clay, emissive_strength=0.3 if icy else 0.05)
        self.leaf = Material("leaves", roughness=0.62, translucency=0.5, double_sided=True, sway=0.05, base_color_tex=pic(sf.shades(look.greens, 5), repeat=False, mipmaps=False))
        self.blade = Material("grass", roughness=0.7, translucency=0.5, double_sided=True, sway=0.09, base_color_tex=pic(sf.shades(look.greens, 6, tip=1.25), repeat=False, mipmaps=False))
        self.snow = Material("snow", base_color=(236, 244, 254), roughness=0.75, translucency=0.2)
        self.ice = Material("icicle", base_color=(176, 222, 246), roughness=0.08, emissive=(120, 200, 240), emissive_strength=0.12, double_sided=True)
        self.nature = _nature(self)
        for thing in DRESSING[key]:
            for k in range(3):
                shared.thing(thing, k)


def _nature(kit: Kit) -> dict:
    """What the things round the pillars are made of: (thing) or (thing, part) to material."""
    look, pic, sh = kit.look, kit.picture, kit.shared
    g = look.ground
    turf, turf_n = sf.snow() if kit.key == "frost" else sf.turf()
    bed, bed_n = sf.bed()
    stone, stone_n = sh.stone
    rock = Material("rock", base_color=g["rock"], roughness=0.9, base_color_tex=stone, normal_tex=stone_n, normal_scale=1.2)
    white = Material("shades", roughness=0.6)
    out = {
        "turf": Material("turf", base_color=g["turf"], roughness=0.9, base_color_tex=pic(turf), normal_tex=pic(turf_n, srgb=False)),
        "bed": Material("bed", base_color=g["bed"], roughness=0.95, base_color_tex=pic(bed), normal_tex=pic(bed_n, srgb=False)),
        "rock": rock, "boulder": rock, "stump": kit.stone, "fallen": kit.stone, "snowcap": kit.snow,
        "tuft": kit.blade, "reed": kit.blade, "crown": kit.leaf, "ivy": kit.leaf, "fringe": kit.blade, "drift": kit.snow, "icicles": kit.ice,
        "trunk": Material("bark", base_color=(112, 84, 62), roughness=0.9, base_color_tex=stone, normal_tex=stone_n),
        "moth": Material("moth", base_color=(255, 236, 210), roughness=0.8, translucency=0.7, double_sided=True, emissive=(255, 190, 130), emissive_strength=0.35, casts_shadow=False),
        "mist": Material("mist", base_color=look.fog[0], alpha=0.3, alpha_mode="blend", roughness=1.0, soft=0.8, base_color_tex=pic(sf.mist(), repeat=False), casts_shadow=False),
        "flower": Material("petals", roughness=0.6, translucency=0.5, double_sided=True, casts_shadow=False),
        "lotus": Material("lotus", roughness=0.5, translucency=0.5, double_sided=True, emissive=(255, 255, 255), emissive_strength=1.5 if look.glow else 0.06),
        "pad": Material("pad", base_color=(70, 146, 84) if kit.key == "meadow" else (84, 90, 96) if kit.key == "dusk" else (26, 40, 66), roughness=0.62, alpha_mode="mask", base_color_tex=pic(sf.pad(), repeat=False, bleed=True), double_sided=True),
        ("fir", "needles"): Material("needles", base_color=(40, 84, 84), roughness=0.85), ("fir", "snow"): kit.snow,
        ("lantern", "paper"): Material("paper", base_color=(255, 214, 160), roughness=0.8, translucency=0.6, emissive=(255, 150, 58), emissive_strength=2.6, emissive_tex=sh.shine, double_sided=True),
        ("lantern", "wood"): Material("wood", base_color=(70, 44, 36), roughness=0.8), ("lantern", "flame"): Material("flame", base_color=(0, 0, 0), emissive=(255, 210, 130), emissive_strength=7.0, casts_shadow=False),
        "shard": Material("shard", base_color=(150, 214, 246), roughness=0.1, emissive=(70, 170, 230), emissive_strength=0.16) if kit.key == "frost" else Material("crystal", base_color=(60, 54, 96), roughness=0.12, emissive=(255, 255, 255), emissive_strength=1.0, emissive_tex=pic(sf.shades((((255, 255, 255), 1),), 3, root=0.95, tip=0.32), repeat=False, mipmaps=False)),
    }
    if look.glow:                                    # at night the grass gives off light too
        out["thread"] = Material("thread", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_tex=pic(sf.shades((((255, 255, 255), 1),), 3, root=0.62, tip=1.0), repeat=False, mipmaps=False), casts_shadow=False)
        out["tuft"] = Material("glow grass", roughness=0.7, double_sided=True, sway=0.09, base_color=(40, 40, 70), emissive=(255, 255, 255), emissive_strength=0.5, emissive_tex=pic(sf.shades((((255, 255, 255), 1),), 3, root=0.0, tip=1.0), repeat=False, mipmaps=False), casts_shadow=False)
    if kit.key == "meadow":                          # the net of light that the ripples throw on the bed, only where the sun gets to
        out["net"] = Material("net", base_color=(255, 255, 255), roughness=1.0, alpha_mode="add", alpha=0.4, base_color_tex=pic(sf.caustics()), uv_scale=(1.5, 1.5), casts_shadow=False)
    w = look.water
    if w.get("frozen"):
        paint, bumps, rough = sf.ice()
        out["water"] = Material("ice", base_color_tex=pic(paint), normal_tex=pic(bumps, srgb=False), metal_rough_tex=pic(rough, srgb=False), roughness=w["roughness"], planar_reflection=w["planar"], uv_scale=(1 / 11, 1 / 11), casts_shadow=False)
        out["aurora"] = Material("aurora", base_color=(0, 0, 0), roughness=1.0, alpha_mode="add", emissive=(255, 255, 255), emissive_strength=1.3, emissive_tex=pic(sf.aurora()), uv_scale=(1 / 34, 1 / 34), casts_shadow=False, fog=0.0)
    else:
        kind = dict(alpha_mode="blend", alpha=w["alpha"], soft=w["soft"]) if w["alpha"] < 1 else {}
        out["water"] = Material("water", base_color=w["color"], roughness=w["roughness"], metallic=w.get("metallic", 0.0), normal_tex=pic(sf.ripples(), srgb=False), normal_scale=w.get("ripple", 0.8), planar_reflection=w.get("planar", 0.0), uv_scale=(1 / 7, 1 / 7), casts_shadow=False, **kind)
    out["plain"] = white
    return out


# ---------------------------------------------------------------------------- a level
class Board:
    """The floors of one level: which pillar stands where, and what each carries.

    ``order`` lists the cells; whatever can differ from floor to floor (how low it is, how brightly it is lit) is an array in
    that order."""

    def __init__(self, level, index: int = 0):
        self.level, self.index = level, index
        rng = np.random.default_rng(index * 131 + 7)
        self.order = sorted(level.tiles)
        self.where = {c: i for i, c in enumerate(self.order)}
        self.places = np.array([tp.place(level, c) for c in self.order])
        self.group = np.array([level.tiles[c][1] if level.tiles[c][0] == BRIDGE else -1 for c in self.order])
        pillars: dict = {}                           # (which pillar, which carving) -> [(cell, turn)]
        self.special: list = []                      # (cell, kind, group, turn)
        self.edges: list = []                        # (cell, side) where a floor has no neighbour
        spawn = set(level.cube_spawn)
        for cell in self.order:
            kind, group = level.tiles[cell]
            turn = int(rng.integers(0, 4))
            if kind not in (FRAGILE, GOAL):
                fancy = int(kind == 0 and cell not in spawn and rng.random() < 0.2)
                pillars.setdefault((int(rng.integers(0, tp.WIDE)), fancy), []).append((cell, turn))
            if kind != 0:
                self.special.append((cell, kind, group, turn))
            if kind not in (FRAGILE, GOAL, BRIDGE):
                for side, (dx, dz) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))):     # towards the player, right, away, left
                    if (cell[0] + dx, cell[1] + dz) not in level.tiles:
                        self.edges.append((cell, side))
        self.pillars = {key: self._row(spots) for key, spots in pillars.items()}
        self.even = {key: np.array([(c[0] + c[1]) % 2 for c, _t in spots]) for key, spots in pillars.items()}
        dressing = self._dress(rng)
        self.dressing = {thing: {k: self._row([(c, s) for kind, c, s in spots if kind == k]) for k in range(3)} for thing, spots in dressing.items()}

    def _dress(self, rng) -> dict:
        """What has settled along the outer edges of the floors: thing -> [(kind, cell, side)]."""
        out: dict = {}
        for cell, side in self.edges:
            for thing, share in (("ivy", 0.3), ("fringe", 0.55), ("drift", 0.75), ("icicles", 0.8), ("thread", 0.8)):
                if rng.random() < share:
                    out.setdefault(thing, []).append((int(rng.integers(0, 3)), cell, side))
        return out

    def _row(self, spots) -> tuple:
        """Many of one thing: which floors they are on, and their matrices."""
        return np.array([self.where[c] for c, _t in spots], int), F32([self.at(c, 0.0, t) for c, t in spots]).reshape(-1, 4, 4)

    def at(self, cell, y: float = 0.0, turn: int = 0) -> np.ndarray:
        """The matrix that puts something built round a floor's middle on a cell."""
        return m3.translate(*tp.place(self.level, cell, y)) @ m3.rotate_y(turn * math.pi / 2)

    def lows(self, rise=(1.0, 1.0, 1.0)) -> np.ndarray:
        """How far every floor has gone down: ``rise`` is how far each group of bridges is up (0-1)."""
        up = np.array([*rise, 1.0])[self.group]      # (floors that are no bridge look at the last one)
        return tp.SUNK * (1.0 - up)

    @staticmethod
    def _sunk(row: tuple, low) -> np.ndarray:
        which, mats = row
        down = low[which]
        if not down.any():
            return mats
        mats = mats.copy()
        mats[:, 1, 3] -= down
        return mats

    def draw(self, r, kit: Kit, rise=(0.0, 0.0, 0.0), t: float = 0.0, gone=(), pressed=(), low=None, lit=None, home: float = 0.0) -> None:
        """``gone``: cells whose floor has broken; ``pressed``: plates with something on them, or how far each of them is in (0-1);
        ``low``: how far down every floor is, if not only the bridges are; ``lit``: how many times brighter than usual every floor
        is; ``home``: how far the block has gone into the goal (0-1)."""
        pressed = pressed if isinstance(pressed, dict) else dict.fromkeys(pressed, 1.0)
        sh, look = kit.shared, kit.look
        low = self.lows(rise) if low is None else low
        tones = F32([_tint(c, look.bright) for c in look.floor])
        for (k, fancy), row in self.pillars.items():
            mats = self._sunk(row, low)
            tint = tones[self.even[k, fancy]]
            if lit is not None:
                tint = tint.copy()
                tint[:, :3] *= F32(lit[row[0]])[:, None]
            r.draw_instanced(sh.pillars[k], kit.stone, mats)
            r.draw_instanced(sh.tops[k], kit.tops[fancy], mats, tint)
        for cell, kind, group, turn in self.special:
            colour = _tint(GROUPS[group]) if group is not None and 0 <= group < 3 else (1.0, 1.0, 1.0, 1.0)
            down = float(low[self.where[cell]])
            m = self.at(cell, -down)
            if kind == FRAGILE and cell not in gone:
                b = sh.brittle[brittle_kind(cell)]
                m = self.at(cell, -down, turn)
                r.draw(b["clay"], kit.clay, m)
                r.draw(b["stone"], kit.stone, m)
            elif kind == GOAL:
                r.draw(sh.goal["gold"], sh.gold, m)
                r.draw(sh.goal["lining"], sh.lining, m)
                r.draw(sh.goal["pool"], sh.light, m, (*lin((255, 206, 120), 3.0), 1.0))
                r.draw(sh.goal["stone"], kit.stone, m)
                k = (0.62 + 0.06 * math.sin(t * 1.7)) * (1.0 + 2.2 * math.sin(math.pi * min(1.0, home)))
                if home < 1.0:
                    r.draw(sh.beam, sh.beams, m @ m3.scale(1.0, 1.7, 1.0), (*lin((255, 196, 104), k), 1.0))
            elif kind in (SOFT, HARD):
                p = (sh.soft if kind == SOFT else sh.hard)[group]
                m = self.at(cell, -down - 0.016 * pressed.get(cell, 0.0))
                for part, mat in (("bronze", sh.bronze), ("ivory", sh.ivory)):
                    r.draw(p[part], mat, m)
                r.draw(p["enamel"], sh.enamel, m, colour)
            elif kind == BRIDGE:
                p = sh.bridges[group]
                r.draw(p["bronze"], sh.bronze, m)
                r.draw(p["ivory"], sh.ivory, m)
                r.draw(p["enamel"], sh.enamel, m, colour)
                if 0.02 < down <= tp.SUNK * 1.01:    # it waits below, and light shows where it will come up
                    k = 0.8 * min(1.0, down / (0.5 * tp.SUNK)) * (0.9 + 0.1 * math.sin(t * 2.0 + cell[0]))
                    r.draw(sh.lift, sh.beams, m @ m3.scale(1.0, down, 1.0), (*(c * k for c in colour[:3]), 1.0))
            elif kind == TELE:
                pulse = 0.8 + 0.2 * math.sin(t * 2.4)
                r.draw(sh.gate["bronze"], sh.bronze, m)
                r.draw(sh.gate["violet"], sh.light, m, (*lin((150, 84, 255), 1.5 * pulse), 1.0))
                for part, c in zip(("first", "second"), TWINS, strict=True):
                    r.draw(sh.gate[part], sh.light, m, (*lin(c, 0.9 * pulse), 1.0))
        for i, cell in enumerate(self.level.cube_spawn):
            m = self.at(cell, -float(low[self.where[cell]]))
            mark = lin(TWINS[i], 1.3) if look.glow else lin(INLAY[i], 0.8)       # by day light would wash out on pale stone
            r.draw(sh.landing, sh.light, m, (*mark, 1.0))
            if self.level.tiles[cell][0] == 0:
                r.draw(sh.unit, sh.letter[i], m @ m3.translate(0, 0.006, 0) @ m3.scale(0.5, 1.0, 0.5), (*mark, 1.0))
        for thing in DRESSING[kit.key]:
            for k, row in self.dressing.get(thing, {}).items():
                if len(row[0]):
                    tints = np.tile(F32([(*(c * 1.6 for c in lk.NEON[k]), 1.0)]), (len(row[0]), 1)) if thing == "thread" else None
                    r.draw_instanced(sh.thing(thing, k), kit.nature[thing], self._sunk(row, low), tints)

    def lights(self, look: Look) -> list:
        """The light that comes out of the goal."""
        x, _y, z = tp.place(self.level, self.level.goal)
        return [PointLight((x, 0.5, z), (255, 190, 96), 2.4 if look.key == "meadow" else 4.0, 4.0, soft=0.7)]


def brittle_kind(cell) -> int:
    """Which of the three broken sheets lies on a cell."""
    return (cell[0] * 7 + cell[1] * 3) % 3


class Lake(Maker):
    """The water a level stands in, and everything round it."""

    def __init__(self, kit: Kit, level, index: int = 0):
        super().__init__(kit.ctx)
        self.kit = kit
        shape = {"meadow": dict(isles=0.6, banks=1.0, deep=2.0), "dusk": dict(isles=0.61, banks=0.8, deep=1.5),
                 "frost": dict(isles=0.6, banks=1.0, deep=1.0), "neon": dict(isles=0.64, banks=0.7, deep=1.0)}[kit.key]
        self.plan = lk.Plan(level, 300 + index * 17, **shape)
        self.ground = {k: self.mk(d) for k, d in lk.ground(self.plan).items()}
        self.things = lk.dress(self.plan, kit.key)
        self.surface = self.mk(mesh.plane(lk.SPREAD * 4, lk.SPREAD * 4))
        for thing, k in self.things:                 # what it needs is made with it, not when it is first seen
            kit.shared.thing(thing, k)
            if thing == "boulder" and kit.key == "frost":
                kit.shared.thing("snowcap", k)

    def draw(self, r, t: float = 0.0, life=None) -> None:
        """``life``: who is about (``life3d.Life``): it draws the moths itself, and says how lilies ride and crystals shine."""
        kit, sh, n = self.kit, self.kit.shared, self.kit.nature
        for kind, data in self.ground.items():
            if kind != "bed" or not self.kit.look.water.get("frozen"):
                r.draw(data, n[kind])
        if "net" in n:
            n["net"].uv_shift = (t * 0.03, t * 0.021)
            r.draw(self.ground["bed"], n["net"], m3.translate(0, 0.01, 0))
        x, z = self.plan.middle
        if not self.kit.look.water.get("frozen"):
            n["water"].uv_shift = (t * 0.012, t * 0.008)
        r.draw(self.surface, n["water"], m3.translate(x, tp.WATER, z))
        if "aurora" in n:
            n["aurora"].uv_shift = (t * 0.004, 0.0)
            r.draw(self.surface, n["aurora"], m3.translate(x, tp.WATER + 0.01, z) @ m3.rotate_y(0.5))
        r.reflection_plane = tp.WATER if n["water"].planar_reflection > 0 else None
        for (thing, k), (mats, tints) in self.things.items():
            got = sh.thing(thing, k)
            if life is not None:
                if thing == "moth":
                    continue
                if thing in ("pad", "lotus", "lantern"):
                    mats = life.bob(mats)
                if thing in ("shard", "lotus"):
                    tints = life.shine(mats, tints)
            if thing == "lantern":
                mats = mats.copy()
                mats[:, 1, 3] += 0.02 * np.sin(t * 1.3 + np.arange(len(mats)) * 1.9)
            for part, data in got.items() if isinstance(got, dict) else ((None, got),):
                r.draw_instanced(data, n[thing if part is None else (thing, part)], mats, tints)
            if thing == "boulder" and kit.key == "frost":
                r.draw_instanced(sh.thing("snowcap", k), n["snowcap"], mats)

    def lights(self, near, most: int = 10) -> list:
        """The lanterns nearest to a point."""
        got = self.things.get(("lantern", 0))
        if got is None:
            return []
        p = got[0][:, :3, 3]
        order = np.argsort(((p - np.asarray(near)) ** 2).sum(axis=1))[:most]
        return [PointLight((float(p[i, 0]), tp.WATER + 0.45, float(p[i, 2])), (255, 150, 64), 5.0, 6.0, soft=0.4, seen=True) for i in order]


# ---------------------------------------------------------------------------- the block
class Block:
    """The block, whole or as its two cubes. It is built round its own middle, standing."""

    def __init__(self, shared: Shared):
        self.shared = shared
        self.eye = None                              # where it is looked at from: glows turn towards it

    def halves(self, m) -> list:
        """The matrices of its two halves: the blue one is below when it stands as it was set down."""
        return [m @ m3.translate(0, -1, 0), m @ m3.translate(0, 1, 0) @ m3.rotate_x(math.pi)]

    def hearts(self, m, cube: bool = False) -> list:
        """Where the lights in it belong: two in the block, one in a cube."""
        if cube:
            return [np.asarray(m)[:3, 3] + np.asarray(m)[:3, 1] * (0.94 * 0.52 - tp.HALF)]
        return [h[:3, 3] + h[:3, 1] * 0.52 for h in self.halves(np.asarray(m))]

    def draw(self, r, m, t: float = 0.0, flare: float = 0.0, thrown=None) -> None:
        """``flare``: how much brighter than usual its two lights burn; ``thrown``: how far each is from where it belongs."""
        for i, h in enumerate(self.halves(np.asarray(m))):
            self._half(r, h, i, t, whole=True, flare=flare, thrown=None if thrown is None else thrown[i])

    def draw_cube(self, r, which: int, m, t: float = 0.0, on: bool = True, flare: float = 0.0, thrown=None) -> None:
        """One of the two cubes, round its middle (0.94 high): a half, pushed together."""
        self._half(r, np.asarray(m) @ m3.translate(0, -tp.HALF, 0) @ m3.scale(1, 0.94, 1), which, t, whole=False, on=on, flare=flare, thrown=None if thrown is None else thrown[0])

    def _half(self, r, m, i: int, t: float, whole: bool, on: bool = True, flare: float = 0.0, thrown=None) -> None:
        sh = self.shared
        for part in ("gold", "belt", "clasp"):
            r.draw(sh.half[part], sh.gold, m)
        k = (1.0 + 0.08 * math.sin(t * 2.2 + i * 2.0)) * (1.0 if on else 0.45) * (1.0 + flare)
        beat = m @ m3.translate(0, 0.52, 0) @ m3.rotate_y(t * 0.6 * (1 if i else -1)) @ m3.scale(0.24, 0.24, 0.24)
        if thrown is not None:
            beat[:3, 3] += thrown
        r.draw(sh.heart, sh.jewel, beat, (*lin(TWINS[i], 1.7 * k), 1.0))
        if self.eye is not None:                     # and the glow round it
            r.draw(sh.unit, sh.halos, _facing(beat[:3, 3], self.eye, 0.95), (*lin(TWINS[i], 0.8 * k), 1.0))
        body = AMBER if whole else tuple(0.25 * a + 0.75 * b for a, b in zip(AMBER, TWINS[i], strict=True))
        glass = (*lin(body, 1.0 if on else 0.5), 1.0)
        r.draw(sh.half["inside"], sh.inside, m, (*lin(body, 1.0 if on else 0.5), 1.0))
        r.draw(sh.half["end"], sh.honey, m, glass)
        r.draw(sh.half["stone"], sh.jewel, m, (*lin(TWINS[i], 1.5 * k), 1.0))
        r.draw(sh.half["glass"], sh.pane, m, glass)
        if not whole:                                # a cube is closed where the two were joined
            r.draw(sh.half["lid"], sh.pane, m, glass)
            r.draw(sh.half["rim"], sh.gold, m)
            r.draw(sh.half["gem"], sh.jewel, m, (*lin(TWINS[i], 1.5 * k), 1.0))

    def light(self, look: Look, at) -> list:
        colour, power = look.lamp
        return [PointLight((at[0], at[1] + 0.2, at[2]), colour, power * 0.5, 4.5, soft=0.8)]


def _facing(at, eye, size: float) -> np.ndarray:
    """The matrix that turns a flat square (facing up) towards ``eye``."""
    way = np.asarray(eye, np.float64) - at
    way /= np.linalg.norm(way)
    side = np.cross((0.0, 1.0, 0.0), way)
    side /= np.linalg.norm(side)
    m = np.eye(4, dtype=F32)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = side * size, way, np.cross(side, way) * size, at
    return m


def pose(level, state, which: int = 0) -> np.ndarray:
    """Where the block (or cube ``which``) is for a state of the rules, as a matrix in the engine's world."""
    from .rules import LIE_X, STAND

    if state[0] == 1:
        x, _y, z = tp.place(level, state[1 + 2 * which:3 + 2 * which])
        return m3.translate(x, tp.HALF, z)
    _b, cx, cz, o, _mask = state
    x, _y, z = tp.place(level, (cx, cz))
    if o == STAND:
        return m3.translate(x, 1.0, z)
    if o == LIE_X:
        return m3.translate(x + 0.5, tp.HALF, z) @ m3.rotate_z(-math.pi / 2)
    return m3.translate(x, tp.HALF, z - 0.5) @ m3.rotate_x(-math.pi / 2)


def rolling(level, before, after, d: int, k: float, which: int = 0) -> np.ndarray:
    """Part way (``k`` from 0 to 1 of the turn) from one state to the next, tipping over its edge as the classic window does."""
    from .rules import DIRS

    a, b = pose(level, before, which), pose(level, after, which)
    dx, dz = DIRS[d][0], -DIRS[d][1]                 # the way it goes, in the engine's world
    reach = tp.HALF
    if before[0] == 0:
        o = before[3]
        reach = 1.0 if (o == 1 and dx) or (o == 2 and dz) else tp.HALF
    edge = np.array((a[0, 3] + dx * reach, 0.0, a[2, 3] + dz * reach))
    turn = m3.rotate_z(-dx * k * math.pi / 2) if dx else m3.rotate_x(dz * k * math.pi / 2)
    at = m3.translate(*edge) @ turn @ m3.translate(*-edge) @ a
    end = m3.translate(*edge) @ (m3.rotate_z(-dx * math.pi / 2) if dx else m3.rotate_x(dz * math.pi / 2)) @ m3.translate(*-edge) @ a
    at = at.copy()
    at[:3, 3] += (b[:3, 3] - end[:3, 3]) * k         # the small difference between tipping over an edge and the next cell
    return at
