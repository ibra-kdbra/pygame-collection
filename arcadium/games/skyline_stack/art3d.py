"""Skyline Stack's look in 3D: one evening's climb from the street to the edge of space.

The tower is real: floors of glass and enamel with lit rooms behind the windows, as wide and as deep as the game's slabs
(``tower3d``). It stands on a wet square in a city (``city3d``). As it grows, the city falls away under it much faster than
the tower really rises, clouds close over it, and in the end the edge of the Earth comes down into the picture.

``LOOKS`` holds the five heights, ``Kit`` every mesh and material, ``World`` what lies round and under the tower at a given
height, and ``Block`` one floor (or one piece cut off). All of them can be made on another thread: nothing reaches OpenGL
until it is first drawn.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import cache

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.material import Material, srgb_to_linear
from ...engine.renderer3d import Camera, Fog, PointLight
from . import city3d, floor_color, rules
from . import surfaces3d as sf
from . import tower3d as t3

F32 = np.float32


@dataclass(frozen=True)
class Look:
    """One height of the climb: from which floor, its light and its air."""

    key: str
    name: str
    floor: int                                       # where it begins
    sun: tuple                                       # height and direction in degrees (0: from the right, 90: from the left, towards the player)
    sunlight: tuple                                  # colour, strength
    sky: dict                                        # how the night sky that lights everything is made
    air: float                                       # how strong its light is
    fog: tuple                                       # colour, density, most it hides
    clouds: tuple = ((255, 214, 200), (110, 92, 150))   # sunny side, shady side
    rooms: float = 1.0                               # how bright the lit rooms look
    city: float = 1.0                                # and the city's windows
    post: dict = field(default_factory=dict)


LOOKS = {
    "street": Look(
        "street", "Street", 0, sun=(44.0, 112.0), sunlight=((255, 202, 172), 3.4),
        sky=dict(zenith=(70, 92, 186), horizon=(236, 160, 170), glow=(255, 160, 120), brightness=2.2, stars=0.0), air=3.6,
        fog=((74, 70, 124), 0.006, 0.9), rooms=2.3, city=1.9, post=dict(exposure=1.05, saturation=1.08, contrast=1.05)),
    "rooftops": Look(
        "rooftops", "Rooftops", 8, sun=(40.0, 114.0), sunlight=((255, 196, 136), 5.6),
        sky=dict(zenith=(48, 104, 184), horizon=(226, 172, 150), glow=(255, 164, 104), brightness=2.0, stars=0.0), air=3.2,
        fog=((72, 84, 146), 0.015, 0.86), rooms=2.3, city=1.8, post=dict(exposure=1.02, saturation=1.06, contrast=1.06)),
    "clouds": Look(
        "clouds", "Clouds", 18, sun=(38.0, 118.0), sunlight=((255, 180, 144), 5.6),
        sky=dict(zenith=(70, 76, 178), horizon=(240, 146, 160), glow=(255, 140, 120), brightness=2.3, stars=0.0), air=3.0,
        fog=((78, 56, 118), 0.006, 0.93), clouds=((255, 188, 150), (112, 84, 160)), rooms=2.2, city=2.6, post=dict(exposure=1.03, saturation=1.08, contrast=1.06)),
    "high": Look(
        "high", "High air", 30, sun=(48.0, 116.0), sunlight=((206, 216, 255), 4.6),
        sky=dict(zenith=(28, 34, 104), horizon=(92, 96, 190), glow=(120, 110, 200), brightness=2.0, stars=0.6), air=4.0,
        fog=((44, 52, 122), 0.0075, 0.9), clouds=((132, 154, 226), (18, 22, 70)), rooms=2.2, city=2.0, post=dict(exposure=1.1, saturation=1.08, contrast=1.05)),
    "space": Look(
        "space", "Edge of space", 46, sun=(42.0, 118.0), sunlight=((255, 250, 240), 5.6),
        sky=dict(zenith=(5, 7, 20), horizon=(16, 28, 70), glow=(40, 80, 170), brightness=1.8, stars=1.0), air=10.0,
        fog=((6, 8, 22), 0.0, 0.0), rooms=2.2, post=dict(exposure=1.08, saturation=1.06, contrast=1.06)),
}
PLACES = tuple(LOOKS)
POST = dict(bloom=0.08, threshold=1.0, vignette=0.3)


def place_at(floors: int) -> Look:
    """Which of the five heights a tower of so many floors has reached."""
    return [k for k in LOOKS.values() if k.floor <= max(0, floors)][-1]


def linear_to_srgb(v: float) -> float:
    return 255.0 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055)


def lin(rgb, k: float = 1.0) -> tuple:
    return tuple(srgb_to_linear(c) * k for c in rgb[:3])


def environment(ctx, look: Look, size=(512, 256), samples: int = 64):
    """The light of one height: its sky, and the last sun or the moon."""
    from ...engine.environment import Environment

    up, round_ = (math.radians(a) for a in look.sun)
    env = Environment.night(ctx, moon_elevation=up, moon_azimuth=round_, ground=tuple(c * 0.5 for c in look.fog[0]), size=size, samples=samples, **look.sky)
    env.sun_color = lin(*look.sunlight)
    env.intensity = look.air
    return env


# ---------------------------------------------------------------------------- the camera: the classic game's own
FOV, DISTANCE, PITCH, YAW = 30.0, 19.0, -0.56, -math.pi / 4
FOLLOW = 0.55                                        # how much of the top floor's drift the view follows
ABOVE = 1.25                                         # how far above the roof it aims
CLOSE = 24.0                                         # what grows further from the square than this has fewer leaves


def camera(top_y: float, centre=(0.0, 0.0), sway: float = 0.0, distance: float = DISTANCE, pitch: float = PITCH) -> Camera:
    """The view of a tower whose roof is at ``top_y`` and whose top floor has its middle at ``centre``."""
    target = np.array(t3.place((centre[0] * FOLLOW, centre[1] * FOLLOW), top_y + ABOVE))
    return aimed(target, distance, pitch, YAW + sway)


def aimed(target, distance: float, pitch: float, yaw: float = YAW) -> Camera:
    ahead = np.array((math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch)))
    return Camera(position=tuple(np.asarray(target) - ahead * distance), target=tuple(target), fov=FOV, near=1.0, far=1100.0)


def tower_view(floors: int, yaw: float = YAW) -> Camera:
    """The whole tower, as the game shows it when a run is over."""
    top = floors * rules.SLAB_H
    return aimed((0.0, top * 0.5 + 1.2, 0.0), 14.0 + top * 2.0, -0.46, yaw)


def sink(floors: float) -> float:
    """How much further the city has fallen away than the tower has really risen, once its foot is out of the picture."""
    return 0.5 * max(0.0, floors - 9.0) ** 2


# ---------------------------------------------------------------------------- what everything is made of
def _pictures(ctx):
    """How a picture gets into a material: on its way to the GPU, or left out when there is none."""
    return lambda img, **k: None if ctx is None else textures.Later(ctx, img, **{"repeat": True, "bleed": False, **k})


class Kit:
    """The pictures, materials and small meshes of the tower."""

    def __init__(self, ctx):
        self.ctx = ctx
        tex = self.tex = _pictures(ctx)
        self.mk = mk = (lambda d: mesh.Mesh(ctx, d)) if ctx is not None else (lambda d: d)
        dark, lit = sf.rooms()
        self.glass = Material("glass", roughness=0.07, base_color_tex=tex(dark), emissive=(255, 255, 255), emissive_tex=tex(lit), metallic=0.6)
        self.band = Material("band", base_color=(232, 232, 236), roughness=0.3)
        self.frame = Material("frame", base_color=(222, 224, 232), roughness=0.4, metallic=0.3)
        self.light = Material("strip", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=1.7)
        paving, bumps = sf.deck()
        self.deck = Material("deck", roughness=0.62, base_color_tex=tex(paving), normal_tex=tex(bumps, srgb=False), normal_scale=0.7)
        cut, inside = sf.opened()
        self.open = Material("open", roughness=0.9, base_color_tex=tex(cut), emissive=(255, 255, 255), emissive_strength=1.3, emissive_tex=tex(inside))
        self.shade = Material("shade", base_color=(0, 0, 0), alpha=0.5, roughness=1.0, alpha_mode="blend", casts_shadow=False)
        self.gold = Material("gold", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 212, 110), emissive_strength=3.2, casts_shadow=False)
        self.leaf = Material("leaves", roughness=0.7, translucency=0.35, base_color_tex=tex(_leaves(), repeat=False, mipmaps=False), double_sided=True)
        self.body = Material("lifter", base_color=(236, 238, 242), roughness=0.32, metallic=0.1)
        self.trim = Material("lifter_trim", base_color=(38, 42, 52), roughness=0.45, metallic=0.5)
        self.lamp = Material("lifter_lamp", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=4.0, casts_shadow=False)
        self.blur = Material("fan", base_color=(190, 200, 214), alpha=0.22, roughness=0.5, alpha_mode="blend", casts_shadow=False, base_color_tex=tex(_fan(), repeat=False))
        self.parts = {"glass": self.glass, "band": self.band, "frame": self.frame, "light": self.light, "deck": self.deck, "open": self.open}
        self.shrubs = [mk(t3.shrub(i)) for i in range(3)]
        self.lifter = {k: mk(d) for k, d in t3.lifter().items()}
        self.fan = mk(t3.fan())
        self.square = mk(mesh.plane(1.0, 1.0))
        self.rod = mk(mesh.box(1.0, 1.0, 1.0))

    def set_look(self, look: Look) -> None:
        self.glass.emissive_strength = look.rooms

    def draw_shade(self, r, below, at, size, y: float) -> None:
        """The shadow of the slab in the air, straight under it on the roof ``below`` (its centre and size): what will stay."""
        lo = [max(at[k] - size[k] / 2, below[0][k] - below[1][k] / 2) for k in (0, 1)]
        hi = [min(at[k] + size[k] / 2, below[0][k] + below[1][k] / 2) for k in (0, 1)]
        if min(hi[0] - lo[0], hi[1] - lo[1]) > 0.02:
            x, _y, z = t3.place(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2))
            r.draw(self.square, self.shade, m3.translate(x, y + 0.004, z) @ m3.scale(hi[0] - lo[0], 1.0, hi[1] - lo[1]))

    def draw_lifters(self, r, at, size, y: float, t: float, colour, lift: float = 0.0, away: float = 0.0) -> None:
        """The four lifters of a floor whose foot is at ``y``; ``lift`` and ``away``: how far they have let go and flown off."""
        x, _y, z = t3.place(at)
        mats, fans = [], []
        for k, (lx, ly, lz, turn) in enumerate(t3.lifters(*size)):
            bob = 0.012 * math.sin(t * 5.1 + k * 1.7)
            m = m3.translate(x + lx * (1 + away), y + ly + lift + bob, z + lz * (1 + away)) @ m3.rotate_y(turn) @ m3.rotate_z(0.05 * math.sin(t * 2.3 + k))
            mats.append(m)
            fans.append(m)
        for part, mat in (("body", self.body), ("trim", self.trim)):
            r.draw_instanced(self.lifter[part], mat, mats)
        r.draw_instanced(self.lifter["lamp"], self.lamp, mats, np.tile(F32([(*lin(colour), 1.0)]), (4, 1)))
        r.draw_instanced(self.fan, self.blur, fans)

    def draw_ripple(self, r, at, size, y: float, k: float) -> None:
        """A square ring of light running outwards from a perfect landing: ``k`` runs from 0 to 1."""
        x, _y, z = t3.place(at)
        e = 0.12 + 2.6 * (1 - (1 - k) ** 2)
        w, d, thick = size[0] + 2 * e, size[1] + 2 * e, 0.05 * (1 - k) + 0.008
        mats = [m3.translate(x, y, z + s * d / 2) @ m3.scale(w, 0.012, thick) for s in (-1, 1)]
        mats += [m3.translate(x + s * w / 2, y, z) @ m3.scale(thick, 0.012, d) for s in (-1, 1)]
        r.draw_instanced(self.rod, self.gold, mats, np.tile(F32([(1 - k, 1 - k, 1 - k, 1.0)]), (4, 1)))

    def pictures(self) -> list:
        out = {}
        for m in vars(self).values():
            if isinstance(m, Material):
                out.update({id(p): p for p in (m.base_color_tex, m.normal_tex, m.emissive_tex, m.metal_rough_tex) if p is not None})
        return list(out.values())

    def release(self) -> None:
        if self.ctx is not None:
            for thing in [*self.pictures(), *self.shrubs, *self.lifter.values(), self.fan, self.square, self.rod]:
                thing.release()


def _leaves() -> np.ndarray:
    """The greens of the bushes: across, the kind of leaf; down, from its tip to its stalk."""
    kinds = np.array([(64, 122, 52), (84, 146, 62), (48, 98, 50), (112, 160, 74), (70, 130, 80), (150, 176, 84), (58, 112, 46), (196, 120, 150)], F32) / 255
    down = np.linspace(1.12, 0.62, 16)[:, None, None]
    return sf.rgba(np.clip(np.repeat(kinds, 8, axis=0)[None] * down, 0, 1))


def _fan(size: int = 96) -> np.ndarray:
    """A spinning fan: blades smeared into a disc, denser near the hub."""
    y, x = (np.mgrid[0:size, 0:size] + 0.5) / size * 2 - 1
    d, a = np.hypot(x, y), np.arctan2(y, x)
    blades = 0.55 + 0.45 * np.cos(a * 3 + d * 2.5) ** 2
    return sf.rgba(np.ones((size, size, 3), F32), np.clip(blades * sf.step(1.0, 0.94, d), 0, 1))


# ---------------------------------------------------------------------------- one floor
class Block:
    """One floor of the tower, or a piece cut off it: its meshes, and where it stands."""

    def __init__(self, kit: Kit, centre, size, floor: int, offset=(0.0, 0.0), cuts=()):
        """``offset``: how far its middle is from the middle of the floor as it was carried in, in the game's (x, z); ``cuts``:
        the walls that are cuts, as (axis, side)."""
        self.kit, self.centre, self.size, self.floor = kit, tuple(centre), tuple(size), floor
        self.plan = t3.Plan(size[0], size[1], offset[0], -offset[1], tuple(t3.side_of(*c) for c in cuts), floor)
        self.meshes = {k: kit.mk(d) for k, d in t3.storey(self.plan).items()}
        tint = lin(floor_color(floor))
        grey = sum(tint) / 3
        soft = lambda k, b: (*(b * (c * k + (grey * 0.6 + 0.3) * (1 - k)) for c in tint), 1.0)  # noqa: E731
        self.tints = {"band": soft(0.84, 1.0), "light": (*tint, 1.0), "deck": soft(0.6, 0.85), "frame": soft(0.18, 0.95)}
        self.bushes: list = []

    def matrix(self, y: float | None = None, squash: float = 0.0) -> np.ndarray:
        x, _y, z = t3.place(self.centre)
        m = m3.translate(x, self.floor * rules.SLAB_H if y is None else y, z)
        return m @ m3.scale(1 + squash * 0.23, 1 - squash, 1 + squash * 0.23) if squash else m

    def grow(self, above) -> None:
        """Plant what the next floor (its centre and size) leaves open."""
        y = (self.floor + 1) * rules.SLAB_H - 0.015
        rows = t3.garden(t3.ledges((self.centre, self.size), above), y, self.floor + 1)
        self.bushes = [city3d.turned([r[:5] for r in rows if r[5] == k]) if any(r[5] == k for r in rows) else None for k in range(3)]

    def draw(self, r, matrix=None, flash: float = 0.0) -> None:
        m = self.matrix() if matrix is None else matrix
        for part, data in self.meshes.items():
            tint = self.tints.get(part, (1.0, 1.0, 1.0, 1.0))
            if flash and part != "open":
                tint = (*(c + (1.6 - c) * flash * 0.7 for c in tint[:3]), 1.0)
            r.draw(data, self.kit.parts[part], m, tint)
        if matrix is None:
            for k, mats in enumerate(self.bushes):
                if mats is not None:
                    r.draw_instanced(self.kit.shrubs[k], self.kit.leaf, mats)

    def release(self) -> None:
        if self.kit.ctx is not None:
            for data in self.meshes.values():
                data.release()


# ---------------------------------------------------------------------------- what lies round and under it
class World:
    """The city, the clouds and the Earth, shown as they are from a tower of a given height."""

    def __init__(self, ctx, kit: Kit):
        self.ctx, self.kit = ctx, kit
        self._own: list = []
        self._skies: dict = {}
        self._made: set = set()

    def _keep(self, thing):
        if thing is not None:
            self._own.append(thing)
        return thing

    def _img(self, picture, **opts):
        return self._keep(self.kit.tex(picture, **opts))

    def _obj(self, data):
        return self._keep(self.kit.mk(data))

    def need(self, *what: str) -> None:
        """Make some of it now ("city", "clouds", "earth"), if that hasn't been done: it can be on another thread."""
        for part in what:
            if part not in self._made:
                getattr(self, "_make_" + part)()
                self._made.add(part)

    def _make_city(self) -> None:
        img, obj = self._img, self._obj
        plan = self.plan = city3d.Plan()
        self.walls = []
        for style, data in plan.walls.items():
            colour_, light, rough_ = sf.facade(style)
            self.walls.append((obj(data), Material("wall_" + style, base_color_tex=img(colour_), metal_rough_tex=img(rough_, srgb=False), metallic=0.0, roughness=1.0,
                                                   emissive=(255, 255, 255), emissive_tex=img(light))))
        base, glows = city3d.paint_pictures()
        opts = dict(nearest=True, repeat=False)
        self.paint = Material("paint", roughness=0.7, base_color_tex=img(base, **opts), emissive=(255, 255, 255), emissive_strength=2.4, emissive_tex=img(glows, **opts))
        self.parts = obj(plan.parts)
        ground, light, rough_ = sf.street()
        self.road = Material("road", roughness=1.0, metallic=0.0, base_color_tex=img(ground), metal_rough_tex=img(rough_, srgb=False), emissive=(255, 255, 255), emissive_strength=1.3, emissive_tex=img(light), planar_reflection=0.8)
        self.ground = obj(_ground())
        paving, bumps, rough_ = sf.plaza()
        self.paving = Material("plaza", roughness=1.0, metallic=0.0, base_color_tex=img(paving, repeat=False), normal_tex=img(bumps, srgb=False, repeat=False), metal_rough_tex=img(rough_, srgb=False, repeat=False), planar_reflection=0.9)
        self.plaza = obj(mesh.plane(2 * city3d.SITE, 2 * city3d.SITE, uv_scale=0.5 / city3d.SITE))
        self.post = obj(city3d.lamp_post())
        self.trunk = obj(city3d.tree_trunk())
        # what grows, with fewer and larger leaves on what is too far off to tell
        self.crowns = [obj(t3.shrub(20 + i, 300, 1.1, 0.085)) for i in range(2)]
        self.far_crown, self.far_bush = obj(t3.shrub(22, 110, 1.1, 0.142)), obj(t3.shrub(5, 34, 1.0, 0.235))
        self.lamps = np.array([m3.translate(x, y, z) @ m3.rotate_y(a) for x, y, z, a in plan.lamps])
        self.trunks = city3d.turned(plan.trees)
        crowns = np.array([(x, y + 0.4 * s, z, s * 0.86, a) for x, y, z, s, a in plan.trees])
        greens = np.array(plan.greens)
        close = [np.hypot(q[:, 0], q[:, 2]) < CLOSE for q in (crowns, greens)]
        self.crown_at = [city3d.turned(crowns[close[0]][k::2]) for k in (0, 1)] + [city3d.turned(crowns[~close[0]])]
        self.greens = [city3d.turned(greens[close[1]]), city3d.turned(greens[~close[1]])]
        coat, dome = city3d.walker()
        self.coat, self.dome = obj(coat), obj(dome)
        rng = np.random.default_rng(6)
        self.folk = city3d.turned([(x, y, z, rng.uniform(0.9, 1.05), a) for x, y, z, a in plan.folk])
        self.folk_tints = F32([(*lin(city3d.UMBRELLAS[k]), 1.0) for k in rng.integers(len(city3d.UMBRELLAS), size=len(plan.folk))])
        self.cloth = Material("umbrella", base_color=(255, 255, 255), roughness=0.4, double_sided=True)
        self.traffic = city3d.Traffic()
        body, dark, lamps = city3d.car()
        self.car = (obj(body), obj(dark), obj(lamps))
        self.lacquer = Material("lacquer", base_color=(255, 255, 255), roughness=0.22, metallic=0.2)
        self.car_tints = F32([(*lin(city3d.CARS[k][0]), 1.0) for k in self.traffic.kind])
        self.beam = Material("beam", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 226, 180), emissive_strength=0.6, emissive_tex=img(sf.beam(), repeat=False), alpha_mode="add")
        self.beam_card = obj(_beam_card())

    def _make_clouds(self) -> None:
        self.card = self._obj(_card(1.0, 0.65))
        self.shapes = [sf.cloud(10 + i, light=(-0.86, -0.42, 0.3)) for i in range(4)]

    def _make_earth(self) -> None:
        img, obj = self._img, self._obj
        picture, crowd = sf.earth()
        self.globe, self.edge, self.dot = obj(_cap()), obj(_edge()), obj(_card(1.0, 1.0))
        self.soil = Material("earth", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=1.0, emissive_tex=img(picture, repeat=False), fog=0.0, casts_shadow=False)
        self.air = Material("air", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=2.2, emissive_tex=img(sf.limb(), repeat=False), fog=0.0, alpha_mode="add", double_sided=True)
        self.spark = Material("spark", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=1.6, emissive_tex=img(sf.glow(32), repeat=False), fog=0.0, alpha_mode="add")
        self.towns = _towns(crowd)

    # ------------------------------------------------------------ light
    def lights(self, look: Look) -> list:
        """The street lamps nearest to the tower."""
        if look.key != "street":
            return []
        out = []
        for s, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
            for k in (-1, 0, 1):
                u, v = k * 4.2, s * 6.55
                x, z = (v, u) if axis == 0 else (u, v)
                out.append(PointLight((x, 0.8, z), (255, 176, 104), 1.1, 5.0, soft=0.3))
        return out

    def fog(self, look: Look, cam: Camera, whole: bool = False) -> Fog:
        """The haze, exactly as bright as the look says (the renderer lights fog by the sky). It begins beyond the tower."""
        tone, density, most = look.fog
        tone = tuple(linear_to_srgb(srgb_to_linear(c) / look.air) for c in tone)
        return Fog(density=density * (1.15 if whole else 1.0), height_falloff=0.0, color=tone, max_opacity=most, sun_scatter=0.0, start=math.dist(cam.position, cam.target) + 4.0)

    # ------------------------------------------------------------ drawing
    def draw(self, r, look: Look, cam: Camera, floors: float, t: float, whole: bool = False) -> None:
        """``floors``: how high the tower has grown. ``whole``: the view of the whole tower, back in its city."""
        r.reflection_plane = None
        if whole or look.key in ("street", "rooftops", "clouds"):
            self.draw_city(r, look, 0.0 if whole else sink(floors), t, near=whole or floors < 12, whole=whole)
        if look.key in ("clouds", "high") and not whole:
            self.draw_clouds(r, look, cam, t)
        if look.key == "space" and not whole:
            self.draw_earth(r, cam, floors, t)

    def draw_city(self, r, look: Look, down: float, t: float, near: bool, whole: bool = False) -> None:
        self.need("city")
        m = m3.translate(0.0, -down, 0.0)
        for data, mat in self.walls:
            mat.emissive_strength = look.city
            r.draw(data, mat, m)
        r.draw(self.parts, self.paint, m)
        r.draw(self.ground, self.road, m)
        shift = lambda mats: mats if not down else m @ mats  # noqa: E731
        if near:
            r.reflection_plane = 0.0
        r.draw(self.plaza, self.paving, m3.translate(0, 0.004 - down, 0))
        cars = shift(self.traffic.matrices(t))
        r.draw_instanced(self.car[0], self.lacquer, cars, self.car_tints)
        r.draw_instanced(self.car[1], self.paint, cars)
        r.draw_instanced(self.car[2], self.paint, cars)
        r.draw_instanced(self.beam_card, self.beam, cars)
        r.draw_instanced(self.trunk, self.paint, shift(self.trunks))
        fine = near and not whole
        for data, mats in ((self.crowns[0] if fine else self.far_crown, self.crown_at[0]), (self.crowns[1] if fine else self.far_crown, self.crown_at[1]), (self.far_crown, self.crown_at[2]),
                           (self.kit.shrubs[0] if fine else self.far_bush, self.greens[0]), (self.far_bush, self.greens[1])):
            r.draw_instanced(data, self.kit.leaf, shift(mats))
        r.draw_instanced(self.post, self.paint, shift(self.lamps))
        if down < 30:
            r.draw_instanced(self.coat, self.paint, shift(self.folk))
            r.draw_instanced(self.dome, self.cloth, shift(self.folk), self.folk_tints)

    def _sky_kit(self, look: Look) -> list:
        """The clouds in the light of one height."""
        if look.key not in self._skies:
            out = []
            for shape in self.shapes:
                pic = self.kit.tex(sf.cloud_picture(*shape, *look.clouds), repeat=False, bleed=True)
                self._own.append(pic)
                out.append(Material("cloud", base_color=(0, 0, 0), alpha=0.97, roughness=1.0, alpha_mode="blend", casts_shadow=False, fog=0.2 if look.key == "clouds" else 0.35, emissive=(255, 255, 255), emissive_strength=1.75 if look.key == "clouds" else 1.15,
                                    base_color_tex=pic, emissive_tex=pic))
            self._skies[look.key] = out
        return self._skies[look.key]

    def draw_clouds(self, r, look: Look, cam: Camera, t: float) -> None:
        self.need("clouds")
        eye, to = np.asarray(cam.position, float), np.asarray(cam.target, float)
        ahead = (to - eye) / np.linalg.norm(to - eye)
        right = np.cross(ahead, (0, 1, 0))
        right /= np.linalg.norm(right)
        up = np.cross(right, ahead)
        flat = np.array((ahead[0], 0, ahead[2])) / math.hypot(ahead[0], ahead[2])
        mats = self._sky_kit(look)
        rows = _billows(look.key)
        for x, y, far, size, pic, drift, lit in rows:                 # across, height against the view's middle, how far beyond the tower
            p = to + flat * far + right * (x + drift * math.sin(t * 0.05 + pic) * 2) + (0, y, 0)
            m = np.eye(4, dtype=F32)
            m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = right * size, up * size, -ahead, p
            r.draw(self.card, mats[pic], m, (lit, lit, lit, 1.0))

    def draw_earth(self, r, cam: Camera, floors: float, t: float) -> None:
        self.need("earth")
        eye = np.asarray(cam.position, float)
        dip = horizon(floors)
        height = RADIUS * (1 / math.cos(dip) - 1)
        middle = eye - (0, RADIUS + height, 0)
        r.draw(self.globe, self.soil, m3.translate(*middle))
        r.draw(self.edge, self.air, m3.translate(*eye) @ m3.rotate_y(math.pi / 4) @ _dipped(dip))
        for (at, size, tint), base in ((self.towns, middle), (_stars(), eye)):
            p = at + base
            away = p - eye
            far = np.linalg.norm(away, axis=1)
            away /= far[:, None]
            right = np.cross(away, (0, 1, 0))
            right /= np.linalg.norm(right, axis=1, keepdims=True)
            up = np.cross(right, away)
            k = (size * far)[:, None]
            m = np.zeros((len(p), 4, 4), F32)
            m[:, :3, 0], m[:, :3, 1], m[:, :3, 2], m[:, :3, 3], m[:, 3, 3] = right * k, up * k, -away, p, 1
            keep = away[:, 1] > -math.sin(dip) + 0.012 if base is eye else np.ones(len(p), bool)                # stars only over the edge
            r.draw_instanced(self.dot, self.spark, m[keep], tint[keep])

    def release(self) -> None:
        if self.ctx is not None:
            for thing in self._own:
                thing.release()
        self._own.clear()


def _ground() -> mesh.MeshData:
    """The ground of every block but the one the tower stands on, far enough out to fade away."""
    n, half = city3d.FAR + 9, sf.PITCH / 2
    pos, idx = [], []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            x, z, k = i * sf.PITCH, j * sf.PITCH, len(pos)
            pos += [(x - half, 0, z - half), (x + half, 0, z - half), (x + half, 0, z + half), (x - half, 0, z + half)]
            idx += [k, k + 2, k + 1, k, k + 3, k + 2]
    uv = np.tile(F32([(0, 0), (1, 0), (1, 1), (0, 1)]), (len(pos) // 4, 1))
    return mesh.MeshData(F32(pos), np.tile(F32([[0, 1, 0]]), (len(pos), 1)), uv, np.uint32(idx))


def _card(w: float, h: float) -> mesh.MeshData:
    """A picture standing upright, facing +z."""
    return mesh.MeshData(F32([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)]), F32([(0, 0, 1)] * 4), F32([(0, 1), (1, 1), (1, 0), (0, 0)]), np.uint32([0, 1, 2, 0, 2, 3]))


def _beam_card() -> mesh.MeshData:
    """The pool of light in front of a car."""
    return mesh.MeshData(F32([(0.3, 0.012, 0.32), (1.5, 0.012, 0.5), (1.5, 0.012, -0.5), (0.3, 0.012, -0.32)]), F32([(0, 1, 0)] * 4), F32([(0, 1), (0, 0), (1, 0), (1, 1)]), np.uint32([0, 1, 2, 0, 2, 3]))


@cache
def _billows(key: str) -> list:
    """Where the clouds lie round the view of one height: (across, up, beyond the tower, size, picture, drift, how light)."""
    rng = np.random.default_rng(12 if key == "clouds" else 13)
    out = []
    if key == "clouds":                                               # towers of cloud all round, with the city in the gaps
        for k in range(64):
            far = 10 + 190 * rng.random() ** 1.3
            wide = (19 + far) * 0.6
            y = -(19 + far) * rng.uniform(0.3, 0.95) * 0.62 - 6
            out.append((rng.uniform(-1, 1) * wide, y, far, rng.uniform(12, 26) * (0.8 + far / 80), k % 4, rng.uniform(-1, 1), rng.uniform(0.7, 1.0)))
        for k in range(34):                                           # closing over it in the distance
            far = rng.uniform(150, 260)
            out.append((rng.uniform(-1, 1) * far * 0.62, 10 - (16 + far) * rng.uniform(0.29, 0.62), far, rng.uniform(80, 130), k % 4, 0.0, rng.uniform(0.62, 0.9)))
        for k in range(8):                                            # and some between the player and the foot of the picture
            out.append((rng.uniform(-9, 9), -rng.uniform(8.5, 12), rng.uniform(-7, 4), rng.uniform(7, 12), k % 4, rng.uniform(-1, 1), 0.92))
    else:                                                             # a sea of them: a dark swell, and the crests the moon catches
        for k in range(70):
            far = rng.uniform(0, 250)
            out.append((rng.uniform(-1, 1) * (40 + far) * 0.62, -62 + rng.normal(0, 2), far, rng.uniform(56, 96), k % 4, rng.uniform(-1, 1), rng.uniform(0.3, 0.5)))
        for k in range(90):
            far = rng.uniform(6, 230)
            crest = rng.random() < 0.3
            out.append((rng.uniform(-1, 1) * (34 + far) * 0.62, -52 + rng.normal(0, 2) + 5 * crest, far, rng.uniform(22, 40) * (1.25 if crest else 1.0), k % 4, rng.uniform(-1, 1), rng.uniform(0.62, 0.8) + 0.25 * crest))
    return out


# ---------------------------------------------------------------------------- the Earth
RADIUS = 1000.0
SEEN = (math.radians(2.5), math.radians(29.0), math.radians(17.0))    # the patch of it that is painted: from, to, and to either side


def horizon(floors: float) -> float:
    """How far under the level line the edge of the Earth lies: it comes down into the picture as the tower climbs."""
    return math.radians(19.0 + 6.0 * min(1.0, max(0.0, (floors - 46) / 24)))


def _on_globe(along, across) -> np.ndarray:
    """A point of the globe, by how far round it lies from the point under the player: ahead, and to the right."""
    a, b = np.asarray(along), np.asarray(across)
    up, ahead, side = np.cos(a) * np.cos(b), np.sin(a) * np.cos(b), np.sin(b)
    q = math.sqrt(0.5)
    return np.stack([-ahead * q + side * q, up, -ahead * q - side * q], axis=-1) * RADIUS


def _cap() -> mesh.MeshData:
    n = 72
    v, u = np.mgrid[0:n + 1, 0:n + 1] / n
    lo, hi, half = SEEN
    p = _on_globe(lo + (hi - lo) * v, (u * 2 - 1) * half).reshape(-1, 3)
    k = np.arange(n)[:, None] * (n + 1) + np.arange(n)
    idx = np.stack([k, k + 1, k + n + 2, k, k + n + 2, k + n + 1], axis=-1).reshape(-1)
    uv = np.stack([u, 1 - v], axis=-1).reshape(-1, 2)
    return mesh.MeshData(F32(p), F32(p / RADIUS), F32(uv), np.uint32(idx))


def _edge() -> mesh.MeshData:
    """A band of sky just over the edge of the Earth, a unit away: 4 degrees tall and 100 wide, ahead along -z. ``_dipped``
    lays it on the horizon."""
    n = 40
    pos, uv, idx = [], [], []
    for i in range(n + 1):
        a = math.radians(-50 + 100 * i / n)
        for j in (0, 1):
            pos.append((math.sin(a), float(j), -math.cos(a)))
            uv.append((i / n, 1 - j))
        if i < n:
            k = i * 2
            idx += [k, k + 2, k + 3, k, k + 3, k + 1]
    return mesh.MeshData(F32(pos), F32([(0, 0, 1)] * len(pos)), F32(uv), np.uint32(idx))


def _dipped(dip: float, far: float = 600.0) -> np.ndarray:
    lo, hi = math.tan(-dip), math.tan(-dip + math.radians(4.0))
    m = np.eye(4, dtype=F32) * far
    m[1, 1], m[1, 3], m[3, 3] = (hi - lo) * far, lo * far, 1.0
    return m


def _towns(crowd, seed: int = 8, count: int = 5200) -> tuple:
    """The lights of the towns and of the roads between them, as points on the globe: (where, how big, colour)."""
    rng = np.random.default_rng(seed)
    n = crowd.shape[0]
    lo, hi, half = SEEN
    small = crowd[::4, ::4]
    p = small.ravel() ** 1.6
    pick = rng.choice(p.size, count, p=p / p.sum())
    v, u = np.divmod(pick, small.shape[1])
    v, u = (v * 4 + rng.uniform(0, 4, count)) / n, (u * 4 + rng.uniform(0, 4, count)) / n
    towns = np.stack([u, v], axis=1)[:140]
    roads = []
    for a in towns:                                                    # each town's two nearest neighbours
        d = np.hypot(*(towns - a).T)
        for b in towns[np.argsort(d)[1:3]]:
            m = max(3, int(np.hypot(*(b - a)) * 520))
            s = np.linspace(0, 1, m)[:, None]
            bend = rng.normal(0, 0.12)
            line = a + (b - a) * s + np.array([-(b - a)[1], (b - a)[0]]) * bend * np.sin(s * math.pi)
            roads.append(line + rng.normal(0, 0.0004, (m, 2)))
    roads = np.concatenate(roads)
    pts = np.concatenate([np.stack([u, v], axis=1), roads])
    lit = crowd[np.clip((pts[:, 1] * n).astype(int), 0, n - 1), np.clip((pts[:, 0] * n).astype(int), 0, n - 1)]
    keep = lit > 0.02
    pts, lit = pts[keep], lit[keep]
    at = _on_globe(lo + (hi - lo) * (1 - pts[:, 1]), (pts[:, 0] * 2 - 1) * half) * 1.0004
    warm = np.array([lin((255, 176, 92)), lin((255, 206, 140)), lin((255, 236, 206))])[rng.choice(3, len(pts), p=(0.6, 0.3, 0.1))]
    bright = (0.3 + 2.0 * lit * rng.random(len(pts)) ** 2)[:, None] * np.clip(pts[:, 1:] * 2.6, 0.12, 1.0)     # thick air dims the far ones
    return at, rng.uniform(0.0013, 0.0034, len(pts)), np.concatenate([warm * bright, np.ones((len(pts), 1))], axis=1).astype(F32)


_STARS: list = []


def _stars() -> tuple:
    """The stars over the edge of the Earth, as directions from the player."""
    if not _STARS:
        rng = np.random.default_rng(31)
        n = 7000
        a, y = rng.uniform(0, math.tau, n), rng.uniform(-0.45, 0.2, n)
        c = np.sqrt(1 - y * y)
        tone = np.array([(1.0, 1.0, 1.0), (0.7, 0.82, 1.0), (1.0, 0.86, 0.7)])[rng.choice(3, n, p=(0.5, 0.35, 0.15))]
        _STARS.append((np.stack([c * np.cos(a), y, c * np.sin(a)], axis=1) * 800, rng.uniform(0.0011, 0.0026, n),
                       np.concatenate([tone * (0.12 + 1.4 * rng.random((n, 1)) ** 5), np.ones((n, 1))], axis=1).astype(F32)))
    return _STARS[0]
