"""How Astro Drift looks in the engine: the cover of a science fiction paperback from the seventies.

One hard sun, real rock with a side in the light and a side in the dark, little ships painted like racing tugs, and a world of
its own colour turning far below. Four places take turns, three waves each; Zen has one to itself, where the three minutes are
one sunrise over the planet everyone comes from.

This module says what each place looks like and where the camera is. ``worlds3d`` paints the worlds, ``sky3d`` hangs them under
the field, ``rocks3d`` and ``cast3d`` make what flies over it, and ``field3d`` knows how the sky repeats.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field

import numpy as np

from ...engine.material import srgb_to_linear
from ...engine.renderer3d import Camera
from . import field3d as fd

F32 = np.float32


def lin(rgb, k: float = 1.0) -> np.ndarray:
    return np.array([srgb_to_linear(c) * k for c in rgb[:3]], F32)


@dataclass(frozen=True)
class World:
    """What hangs under the field, given the way the picture shows it."""

    kind: str                                        # one of worlds3d.paint
    at: tuple                                        # its middle, across and up the picture, in half pictures' heights
    size: float                                      # its radius, in the same measure
    light: float = 0.5                               # how much of the sun's light it throws back: it is not to outshine the rocks
    lean: tuple = (0.0, 0.0)                         # its axis: tipped towards the player and to the right (degrees)
    turn: float = 0.0                                # which side it shows first (0 to 1)
    spin: float = 0.0006                             # turns a second
    air: tuple = (150, 190, 255)
    haze: float = 1.0                                # how thick its air glows along the edge
    glow: float = 1.0                                # of its lava, or its towns
    ring: tuple | None = None                        # (colour, from, to, in radii of the world)


@dataclass(frozen=True)
class Look:
    name: str
    sun: tuple                                       # (degrees above the field, degrees round from the right towards the player, colour, strength)
    crust: str                                       # which rock (rocks3d.crust_pictures), and its colours from dark to bright
    stops: tuple
    heart: tuple                                     # ((colour at a crystal's root, in its middle, at its tip), how much it glows)
    rim: tuple                                       # a thin light along the edges of rocks, so that none is lost in the dark
    edge: float
    world: World
    clouds: tuple                                    # three colours of the gas behind it all, and how much of it
    fill: tuple                                      # (colour from below, how strong, colour from above, how strong)
    lane: tuple                                      # the lamps along the field's edge
    seed: int = 1
    post: dict = field(default_factory=dict)


LOOKS = {
    "rings": Look("The Rings", sun=(34, 218, (255, 236, 208), 6.6), crust="stone",
                  stops=((0.0, (84, 70, 60)), (0.35, (138, 118, 100)), (0.6, (176, 156, 134)), (0.85, (206, 188, 166)), (1.0, (232, 218, 198))),
                  heart=(((104, 24, 0), (255, 138, 8), (255, 222, 130)), 0.42), rim=(255, 196, 140), edge=0.10,
                  world=World("ringed", (0.92, -0.46), 0.98, light=0.24, lean=(24, -20), turn=0.93, air=(255, 206, 150), haze=0.35, ring=((222, 196, 160), 1.34, 2.35)),
                  clouds=((46, 26, 64), (70, 38, 30), (150, 90, 70), 0.75), fill=((226, 150, 96), 0.55, (120, 140, 190), 0.16), lane=(255, 190, 110), seed=2),
    "thaw": Look("The Thaw", sun=(30, 322, (232, 244, 255), 6.4), crust="ice",
                 stops=((0.0, (72, 104, 124)), (0.35, (134, 170, 186)), (0.65, (196, 218, 226)), (1.0, (246, 252, 255))),
                 heart=(((0, 70, 96), (0, 206, 196), (170, 255, 236)), 0.42), rim=(150, 220, 255), edge=0.10,
                 world=World("frozen", (-0.95, -0.75), 1.62, light=0.22, lean=(30, 24), turn=0.42, air=(110, 210, 235), haze=0.55),
                 clouds=((14, 40, 74), (16, 70, 84), (70, 150, 170), 0.8), fill=((96, 176, 190), 0.55, (110, 140, 200), 0.16), lane=(120, 226, 255), seed=5),
    "forge": Look("The Forge", sun=(28, 150, (255, 206, 168), 7.0), crust="basalt",
                  stops=((0.0, (62, 56, 60)), (0.4, (112, 102, 102)), (0.7, (156, 144, 140)), (1.0, (204, 190, 180))),
                  heart=(((150, 8, 0), (255, 62, 0), (255, 214, 90)), 1.6), rim=(255, 120, 70), edge=0.14,
                  world=World("molten", (-0.35, -0.34), 1.22, light=0.50, lean=(14, 10), turn=0.10, air=(255, 90, 40), haze=0.45, glow=0.30),
                  clouds=((70, 14, 16), (60, 24, 10), (170, 60, 30), 0.8), fill=((255, 104, 52), 0.55, (120, 110, 150), 0.18), lane=(255, 120, 70), seed=9),
    "reef": Look("The Reef", sun=(38, 235, (255, 240, 224), 6.2), crust="moss",
                 stops=((0.0, (66, 54, 82)), (0.4, (116, 98, 134)), (0.7, (160, 142, 172)), (1.0, (212, 196, 214))),
                 heart=(((74, 6, 120), (190, 52, 255), (248, 190, 255)), 0.55), rim=(214, 150, 255), edge=0.12,
                 world=World("green", (0.55, -0.95), 1.75, light=0.34, lean=(16, -18), turn=0.62, air=(120, 255, 190), haze=0.34),
                 clouds=((86, 26, 118), (32, 40, 120), (220, 90, 190), 1.0), fill=((80, 200, 150), 0.5, (150, 110, 200), 0.2), lane=(190, 140, 255), seed=14),
    "home": Look("Home", sun=(20, 300, (255, 222, 188), 6.4), crust="iron",
                 stops=((0.0, (96, 88, 88)), (0.4, (150, 140, 136)), (0.7, (196, 186, 178)), (1.0, (236, 228, 220))),
                 heart=(((6, 36, 140), (30, 130, 255), (180, 232, 255)), 0.50), rim=(160, 205, 255), edge=0.10,
                 world=World("living", (-0.20, -1.30), 2.05, light=0.34, lean=(-14, 20), turn=0.78, air=(90, 160, 255), haze=0.9, glow=0.7),
                 clouds=((20, 26, 70), (40, 30, 80), (110, 110, 180), 0.7), fill=((90, 140, 220), 0.5, (130, 140, 190), 0.16), lane=(150, 205, 255), seed=20),
}
PLACES = ("rings", "thaw", "forge", "reef")
STAY = 3                                             # waves in each place
POST = dict(exposure=1.0, contrast=1.0, saturation=1.06, vignette=0.24, bloom=0.10, threshold=1.1)


def place_of(wave: int, zen: bool = False) -> str:
    """Where a wave is flown: a new place every ``STAY`` waves, and after the last one round again."""
    return "home" if zen else PLACES[max(0, int(wave) - 1) // STAY % len(PLACES)]


def sun_of(look: Look, day: float | None = None) -> tuple:
    """(direction to the sun, its colour in linear light). ``day``: how much of Zen's three minutes is over, 0 to 1. The sun
    comes up over the planet's edge with it: low, red and long-shadowed at first, high and white at the end."""
    up, round_, colour, strength = look.sun
    colour = lin(colour)
    if day is not None:
        k = min(1.0, max(0.0, day))
        k = k * k * (3 - 2 * k)
        up, round_ = 13.0 + 33.0 * k, round_ - 24.0 * (k - 0.35)
        low = lin((255, 168, 112))
        colour = low + (lin((255, 244, 232)) - low) * min(1.0, k * 1.5)
        strength *= 0.86 + 0.18 * k
    a, b = math.radians(up), math.radians(round_)
    return np.array((math.cos(a) * math.cos(b), math.sin(a), math.cos(a) * math.sin(b)), F32), tuple(float(v) for v in colour * strength)


def surroundings(look: Look, size=(128, 64)) -> np.ndarray:
    """What the rocks have about them, as a panorama of light: the glow of the world below, a little from the gas above, and a
    bright band low over the horizon for polished metal to show."""
    from ...engine.environment import equirect_dirs

    d = equirect_dirs(*size)
    below, k0, above, k1 = look.fill
    y = d[..., 1:2]
    out = lin(above, k1) * np.clip(0.55 + 0.45 * y, 0, 1)
    out = out + lin(below, k0) * np.clip((-y - 0.05) / 0.6, 0, 1) ** 1.2
    band = np.exp(-((y - 0.22) / 0.10) ** 2) * (0.5 + 0.5 * np.sin(np.arctan2(d[..., 2:3], d[..., 0:1]) * 3 + look.seed))
    return (out + lin(look.clouds[2], 1.0) * band * 0.8 + lin(above, 1.2 * k1) * band).astype(F32)


def environment(ctx, look: Look, day: float | None = None, samples: int = 64):
    """The light over one place. What is seen behind everything is black: worlds and stars are things of their own (``sky3d``)."""
    from ...engine.environment import Environment, _float_texture

    size = (128, 64)
    light = surroundings(look, size)
    tex = _float_texture(ctx, size, np.concatenate([light, np.ones(light.shape[:2] + (1,), F32)], axis=2))
    tex.build_mipmaps()
    dark = np.ones((8, 16, 4), F32)
    dark[..., :3] = lin(look.clouds[0], 0.10) + 0.0008
    night = _float_texture(ctx, (16, 8), dark)
    night.build_mipmaps()
    sun, colour = sun_of(look, day)
    env = Environment(ctx, tex, sun=sun, sun_color=colour, background=night, samples=samples)
    env.sun_disc = False
    return env


# ---------------------------------------------------------------------------- the camera
TILT = math.radians(20)                              # from straight above: enough to see that rocks are round
FOV = 17.0                                           # a long lens, so the far edge is hardly shorter than the near one
SIDES, TOP, BOTTOM = 0.955, 0.857, -0.857            # how much of the picture the field takes: what is all round it is the sky's other side, and has room for words
AWAY = 600.0                                         # how far below the field the worlds are, in metres: they hardly move when the camera does

DOWN = np.array((0.0, -math.cos(TILT), -math.sin(TILT)))          # which way the camera looks
UP = np.array((0.0, math.sin(TILT), -math.cos(TILT)))             # and what is up in the picture


def _look_down(far: float, shift: float = 0.0, at=(0.0, 0.0)) -> Camera:
    x, z = at
    return Camera(position=(x, far * math.cos(TILT), z + far * math.sin(TILT)), target=(x, 0.0, z), up=(0.0, 0.0, -1.0), fov=FOV, near=max(4.0, far - 30.0), far=far + 2400.0,
                  shift=(0.0, shift))


@functools.lru_cache(maxsize=32)
def framing(aspect: float) -> tuple:
    """(how far away the camera is, how far up the picture it slides the field) for a window ``aspect`` times as wide as high:
    as near as shows the whole field and a strip of sky round it."""
    x, z = fd.W / 2, fd.D / 2
    corners = np.array([(sx * x, 0.0, sz * z, 1.0) for sx in (-1, 1) for sz in (-1, 1)])
    near, far = 20.0, 500.0
    for _ in range(44):
        mid = (near + far) / 2
        cam = _look_down(mid)
        q = corners @ (cam.projection(aspect) @ cam.view()).T
        p = q[:, :2] / q[:, 3:]
        if np.abs(p[:, 0]).max() <= SIDES and np.ptp(p[:, 1]) <= TOP - BOTTOM:
            far = mid
        else:
            near = mid
    cam = _look_down(far)
    q = corners @ (cam.projection(aspect) @ cam.view()).T
    low, high = (q[:, 1] / q[:, 3]).min(), (q[:, 1] / q[:, 3]).max()
    return far, float((low + high) / 2 - (TOP + BOTTOM) / 2)


def camera(aspect: float, sway=(0.0, 0.0), back: float = 0.0) -> Camera:
    """The view of the whole field. ``sway`` moves it a little (metres), for shakes; ``back`` takes it so much further away."""
    far, shift = framing(round(float(aspect), 4))
    return _look_down(far * (1.0 + back), shift, sway)


def aim(cam: Camera, aspect: float, u: float, v: float) -> tuple:
    """The place in the game's pixels that is under (u, v), from 0 at the top left to 1 at the bottom right."""
    back = np.linalg.inv((cam.projection(aspect) @ cam.view()).astype(np.float64))
    a, b = (back @ (u * 2 - 1, 1 - v * 2, z, 1.0) for z in (-1.0, 1.0))
    a, b = a[:3] / a[3], b[:3] / b[3]
    k = -a[1] / (b[1] - a[1])
    return fd.back(a[0] + (b[0] - a[0]) * k, a[2] + (b[2] - a[2]) * k)


def on_screen(cam: Camera, aspect: float, x: float, y: float) -> tuple:
    """And back: where in the picture (0 to 1 across and down) a place on the field is seen."""
    px, pz = fd.place(x, y)
    q = (cam.projection(aspect) @ cam.view()) @ np.array((px, 0.0, pz, 1.0))
    return float(q[0] / q[3] * 0.5 + 0.5), float(0.5 - q[1] / q[3] * 0.5)


def window(cam: Camera, aspect: float) -> tuple:
    """What of the sky is in the picture, in the game's pixels: (left, top, right, bottom)."""
    p = [aim(cam, aspect, u, v) for u in (0, 1) for v in (0, 1)]
    return min(q[0] for q in p), min(q[1] for q in p), max(q[0] for q in p), max(q[1] for q in p)
