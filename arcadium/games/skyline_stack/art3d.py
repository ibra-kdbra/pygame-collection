"""Skyline Stack's look in 3D: one evening's climb from the street to the edge of space.

The tower is real: floors of glass and enamel with lit rooms behind the windows, as wide and as deep as the game's slabs
(``tower3d``). It stands on a wet square in a city (``city3d``). As it grows, the city falls away under it much faster than
the tower really rises, clouds close over it, and in the end the edge of the Earth comes down into the picture.

``LOOKS`` holds the five heights, ``Kit`` the tower's meshes and materials, ``Block`` one floor (or one piece cut off) and
``Section`` eight settled ones in one piece. What lies round and under the tower, and how one height becomes the next, is
in ``world3d``. All of it can be made on another thread: nothing reaches OpenGL until it is first drawn.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.material import Material, srgb_to_linear
from ...engine.renderer3d import Camera
from . import city3d, floor_color, rules
from . import surfaces3d as sf
from . import tower3d as t3

F32 = np.float32


@dataclass(frozen=True)
class Look:
    """One height of the climb: its light and its air."""

    key: str
    name: str
    sun: tuple                                       # height and direction in degrees (0: from the right, 90: from the left, towards the player)
    sunlight: tuple                                  # colour, strength
    sky: dict                                        # how the night sky that lights everything is made
    air: float                                       # how strong its light is
    fog: tuple                                       # colour, density, most it hides
    clouds: tuple = ((255, 214, 200), (110, 92, 150))   # sunny side, shady side
    rooms: float = 1.0                               # how bright the lit rooms look
    city: float = 1.0                                # and the city's windows
    post: dict = field(default_factory=dict)

    @property
    def floor(self) -> int:
        """Where it begins."""
        return rules.HEIGHTS[self.key]


LOOKS = {
    "street": Look(
        "street", rules.NAMES["street"], sun=(44.0, 112.0), sunlight=((255, 202, 172), 3.4),
        sky=dict(zenith=(70, 92, 186), horizon=(236, 160, 170), glow=(255, 160, 120), brightness=2.2, stars=0.0), air=3.6,
        fog=((74, 70, 124), 0.006, 0.9), rooms=2.3, city=1.9, post=dict(exposure=1.05, saturation=1.08, contrast=1.05)),
    "rooftops": Look(
        "rooftops", rules.NAMES["rooftops"], sun=(40.0, 114.0), sunlight=((255, 196, 136), 5.6),
        sky=dict(zenith=(48, 104, 184), horizon=(226, 172, 150), glow=(255, 164, 104), brightness=2.0, stars=0.0), air=3.2,
        fog=((72, 84, 146), 0.015, 0.86), rooms=2.3, city=1.8, post=dict(exposure=1.02, saturation=1.06, contrast=1.06)),
    "clouds": Look(
        "clouds", rules.NAMES["clouds"], sun=(38.0, 118.0), sunlight=((255, 180, 144), 5.6),
        sky=dict(zenith=(70, 76, 178), horizon=(240, 146, 160), glow=(255, 140, 120), brightness=2.3, stars=0.0), air=3.0,
        fog=((78, 56, 118), 0.006, 0.93), clouds=((255, 188, 150), (112, 84, 160)), rooms=2.2, city=2.6, post=dict(exposure=1.03, saturation=1.08, contrast=1.06)),
    "high": Look(
        "high", rules.NAMES["high"], sun=(48.0, 116.0), sunlight=((206, 216, 255), 4.6),
        sky=dict(zenith=(28, 34, 104), horizon=(92, 96, 190), glow=(120, 110, 200), brightness=2.0, stars=0.6), air=4.0,
        fog=((44, 52, 122), 0.0075, 0.9), clouds=((132, 154, 226), (18, 22, 70)), rooms=2.2, city=2.0, post=dict(exposure=1.1, saturation=1.08, contrast=1.05)),
    "space": Look(
        "space", rules.NAMES["space"], sun=(42.0, 118.0), sunlight=((255, 250, 240), 5.6),
        sky=dict(zenith=(5, 7, 20), horizon=(16, 28, 70), glow=(40, 80, 170), brightness=1.8, stars=1.0), air=10.0,
        fog=((6, 8, 22), 0.0, 0.0), rooms=2.2, post=dict(exposure=1.08, saturation=1.06, contrast=1.06)),
}
PLACES = tuple(LOOKS)
POST = dict(bloom=0.08, threshold=1.0, vignette=0.3)


def place_at(floors: int) -> Look:
    """Which of the five heights a tower of so many floors has reached."""
    return LOOKS[rules.place(floors)]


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


def camera(top_y: float, centre=(0.0, 0.0), sway: float = 0.0, distance: float = DISTANCE, pitch: float = PITCH) -> Camera:
    """The view of a tower whose roof is at ``top_y`` and whose top floor has its middle at ``centre``."""
    target = np.array(t3.place((centre[0] * FOLLOW, centre[1] * FOLLOW), top_y + rules.ABOVE))
    return aimed(target, distance, pitch, YAW + sway)


def aimed(target, distance: float, pitch: float, yaw: float = YAW) -> Camera:
    ahead = np.array((math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch)))
    return Camera(position=tuple(np.asarray(target) - ahead * distance), target=tuple(target), fov=FOV, near=1.0, far=4000.0)


def tower_view(floors: int, yaw: float = YAW) -> Camera:
    """The whole tower, as the game shows it when a run is over."""
    top = floors * rules.SLAB_H
    return aimed((0.0, top * 0.5 + 1.2, 0.0), 14.0 + top * 2.0, -0.46, yaw)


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
        self.leaf = Material("leaves", roughness=0.7, translucency=0.35, base_color_tex=tex(_leaves(), repeat=False, mipmaps=False), double_sided=True, sway=0.085)
        self.body = Material("lifter", base_color=(236, 238, 242), roughness=0.32, metallic=0.1)
        self.trim = Material("lifter_trim", base_color=(38, 42, 52), roughness=0.45, metallic=0.5)
        self.lamp = Material("lifter_lamp", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), emissive_strength=4.0, casts_shadow=False)
        self.blur = Material("fan", base_color=(190, 200, 214), alpha=0.22, roughness=0.5, alpha_mode="blend", casts_shadow=False, base_color_tex=tex(_fan(), repeat=False))
        coat, glow_ = _coats()
        opts = dict(repeat=False, nearest=True)
        self.shell = Material("shell", roughness=0.34, metallic=0.1, base_color_tex=tex(coat, **opts), emissive=(255, 255, 255), emissive_strength=1.7, emissive_tex=tex(glow_, **opts))
        self.parts = {"glass": self.glass, "band": self.band, "frame": self.frame, "light": self.light, "deck": self.deck, "open": self.open}
        self.shrubs = [mk(t3.shrub(i)) for i in range(3)]
        self.far_shrub = mk(t3.shrub(5, 34, 1.0, 0.235))
        self.lifter = {k: mk(d) for k, d in t3.lifter().items()}
        self.fan = mk(t3.fan())
        self.square = mk(mesh.plane(1.0, 1.0))
        self.rod = mk(mesh.box(1.0, 1.0, 1.0))

    def set_light(self, rooms: float) -> None:
        """How bright the lit rooms look."""
        self.glass.emissive_strength = rooms

    def draw_shade(self, r, below, at, size, y: float) -> None:
        """The shadow of the slab in the air, straight under it on the roof ``below`` (its centre and size): what will stay."""
        lo = [max(at[k] - size[k] / 2, below[0][k] - below[1][k] / 2) for k in (0, 1)]
        hi = [min(at[k] + size[k] / 2, below[0][k] + below[1][k] / 2) for k in (0, 1)]
        if min(hi[0] - lo[0], hi[1] - lo[1]) > 0.02:
            x, _y, z = t3.place(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2))
            r.draw(self.square, self.shade, m3.translate(x, y + 0.004, z) @ m3.scale(hi[0] - lo[0], 1.0, hi[1] - lo[1]))

    def draw_lifters(self, r, at, size, y: float, t: float, colour, lift: float = 0.0, away: float = 0.0, frame=None, bank=None) -> None:
        """The four lifters of a floor whose foot is at ``y``; ``lift`` and ``away``: how far they have let go and flown off.
        ``frame``: where the floor is instead, if it leans, and ``bank`` how far they lean more than it does (both matrices)."""
        x, _y, z = t3.place(at)
        frame = m3.translate(x, y, z) if frame is None else frame
        mats = []
        for k, (lx, ly, lz, turn) in enumerate(t3.lifters(*size)):
            bob = 0.012 * math.sin(t * 5.1 + k * 1.7)
            m = frame @ m3.translate(lx * (1 + away), ly + lift + bob, lz * (1 + away))
            if bank is not None:
                m = m @ bank
            if away:                                     # they bank to get away from one another
                m = m @ m3.rotate_z(-math.copysign(min(0.5, 2.4 * away), lx)) @ m3.rotate_x(math.copysign(min(0.5, 2.4 * away), lz))
            mats.append(m @ m3.rotate_y(turn) @ m3.rotate_z(0.05 * math.sin(t * 2.3 + k)))
        for part, mat in (("body", self.body), ("trim", self.trim)):
            r.draw_instanced(self.lifter[part], mat, mats)
        r.draw_instanced(self.lifter["lamp"], self.lamp, mats, np.tile(F32([(*lin(colour), 1.0)]), (4, 1)))
        r.draw_instanced(self.fan, self.blur, mats)

    def draw_bushes(self, r, gardens: list, far: bool = False) -> None:
        """The bushes of many floors, each floor's as three lists of matrices (or None), one for each kind of bush. ``far``: from so
        far off that all kinds look alike."""
        for k in range(3):
            mats = [g[k] for g in gardens if g[k] is not None]
            if mats:
                r.draw_instanced(self.far_shrub if far else self.shrubs[k], self.leaf, np.concatenate(mats) if len(mats) > 1 else mats[0])

    def draw_ripple(self, r, at, size, y: float, k: float) -> None:
        """A square ring of light running outwards from a perfect landing: ``k`` runs from 0 to 1."""
        self.draw_rings(r, [(at, size, y, 0.12 + 2.6 * (1 - (1 - k) ** 2), 0.05 * (1 - k) + 0.008, 0.012, (1 - k, 1 - k, 1 - k))])

    def draw_rings(self, r, rings) -> None:
        """Square rings of light round floors: (its centre and size, how high, how far out, how thick, how tall, how bright)."""
        mats, tints = [], []
        for at, size, y, e, thick, tall, tint in rings:
            x, _y, z = t3.place(at)
            w, d = size[0] + 2 * e, size[1] + 2 * e
            mats += [m3.translate(x, y, z + s * d / 2) @ m3.scale(w, tall, thick) for s in (-1, 1)]
            mats += [m3.translate(x + s * w / 2, y, z) @ m3.scale(thick, tall, d) for s in (-1, 1)]
            tints += [(*tint, 1.0)] * 4
        if mats:
            r.draw_instanced(self.rod, self.gold, mats, F32(tints))

    @property
    def things(self) -> list:
        """Every picture and mesh, each once."""
        out = {}
        for m in vars(self).values():
            if isinstance(m, Material):
                out.update({id(p): p for p in (m.base_color_tex, m.normal_tex, m.emissive_tex, m.metal_rough_tex) if p is not None})
        return [*out.values(), *self.shrubs, self.far_shrub, *self.lifter.values(), self.fan, self.square, self.rod]

    def release(self) -> None:
        if self.ctx is not None:
            for thing in self.things:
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
def tints(floor: int) -> dict:
    """What each part of a floor is tinted with: the game's colour for it, more or less of it."""
    tint = lin(floor_color(floor))
    grey = sum(tint) / 3
    soft = lambda k, b: (*(b * (c * k + (grey * 0.6 + 0.3) * (1 - k)) for c in tint), 1.0)  # noqa: E731
    return {"band": soft(0.84, 1.0), "light": (*tint, 1.0), "deck": soft(0.6, 0.85), "frame": soft(0.18, 0.95)}


class Block:
    """One floor of the tower, or a piece cut off it: its meshes, and where it stands."""

    def __init__(self, kit: Kit, centre, size, floor: int, offset=(0.0, 0.0), cuts=()):
        """``offset``: how far its middle is from the middle of the floor as it was carried in, in the game's (x, z); ``cuts``:
        the walls that are cuts, as (axis, side)."""
        self.kit, self.centre, self.size, self.floor = kit, tuple(centre), tuple(size), floor
        self.plan = t3.Plan(size[0], size[1], offset[0], -offset[1], tuple(t3.side_of(*c) for c in cuts), floor)
        self.shape = t3.storey(self.plan)
        self.meshes = {k: kit.mk(d) for k, d in self.shape.items()}
        self.tints = tints(floor)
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

    def draw(self, r, matrix=None, flash: float = 0.0, lit: float = 1.0) -> None:
        """``lit``: how bright its lights are (0-1), the ones in its rooms and the strips round them."""
        m = self.matrix() if matrix is None else matrix
        for part, data in self.meshes.items():
            tint = self.tints.get(part, (1.0, 1.0, 1.0, 1.0))
            if lit < 1.0 and part in ("glass", "light", "open"):
                tint = (*(c * lit for c in tint[:3]), 1.0)
            if flash and part != "open":
                tint = (*(c + (1.6 - c) * flash * 0.7 for c in tint[:3]), 1.0)
            r.draw(data, self.kit.parts[part], m, tint)
        if matrix is None and self.bushes:
            self.kit.draw_bushes(r, [self.bushes])

    def release(self) -> None:
        if self.kit.ctx is not None:
            for data in self.meshes.values():
                data.release()


# ---------------------------------------------------------------------------- floors that are here to stay
JOINED = 8                                           # floors to a section
CYCLE = 250                                          # the colours of the floors come round again after so many
COATS = ("band", "frame", "deck", "light")
PAINTED = {"band": (232, 232, 236), "frame": (222, 224, 232), "deck": (218, 218, 218)}  # what each part is made of, without its paving


def _coats() -> tuple:
    """The colours of every floor: across, which floor; down, which part (``COATS``). (what light falls on, what glows)"""
    base, glows = np.zeros((len(COATS), CYCLE, 3), F32), np.zeros((len(COATS), CYCLE, 3), F32)
    for n in range(CYCLE):
        for row, (part, tint) in enumerate((k, tints(n)[k]) for k in COATS):
            if part == "light":
                glows[row, n] = [linear_to_srgb(c) for c in tint[:3]]
            else:
                base[row, n] = [linear_to_srgb(min(1.0, c * k)) for c, k in zip(tint, lin(PAINTED[part]), strict=False)]
    return sf.rgba(base / 255), sf.rgba(glows / 255)


class Section:
    """Settled floors in one piece, so that a tower of a hundred is no more work to draw than one of twenty."""

    def __init__(self, kit: Kit, blocks: list):
        self.kit, self.first, self.count = kit, blocks[0].floor, len(blocks)
        parts: dict = {"glass": [], "open": [], "shell": []}
        for b in blocks:
            x, _y, z = t3.place(b.centre)
            at = m3.translate(x, (b.floor - self.first) * rules.SLAB_H, z)
            for part, data in b.shape.items():
                if part in COATS:
                    uv = np.broadcast_to(F32([((b.floor % CYCLE) + 0.5) / CYCLE, (COATS.index(part) + 0.5) / len(COATS)]), data.uvs.shape)
                    data = mesh.MeshData(data.positions, data.normals, uv, data.indices, data.tangents)
                parts[part if part in parts else "shell"].append(data.transformed(at))
        self.meshes = {k: kit.mk(mesh.merge(v)) for k, v in parts.items() if v}
        self.bushes = [np.concatenate(some) if some else None for some in ([b.bushes[k] for b in blocks if b.bushes and b.bushes[k] is not None] for k in range(3))]

    def draw(self, r) -> None:
        for part, data in self.meshes.items():
            r.draw(data, getattr(self.kit, part), m3.translate(0, self.first * rules.SLAB_H, 0))

    def draw_under(self, r, deep: float) -> None:
        """The same floors again and again below it, ``deep`` units down: what a tower stands on when its city has fallen away."""
        tall = self.count * rules.SLAB_H
        n = min(40, math.ceil(deep / tall))
        if n > 0:
            for part, data in self.meshes.items():
                r.draw_instanced(data, getattr(self.kit, part), [m3.translate(0, (self.first - (k + 1) * self.count) * rules.SLAB_H, 0) for k in range(n)])

    def release(self) -> None:
        if self.kit.ctx is not None:
            for data in self.meshes.values():
                data.release()
