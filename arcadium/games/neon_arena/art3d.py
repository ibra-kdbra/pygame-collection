"""Neon Arena's look in 3D: a yard of old neon signs at night, seen from above.

``LOOKS`` holds the yard's four quarters, one for every five waves or levels, each with a sign of five letters that light up
one by one. ``camera`` frames the whole field for any shape of window, and ``aim`` finds the place on it under the pointer.
What moves is in ``cast3d``, the net in ``net3d``, the yard itself in ``yard3d`` and its surfaces in ``surfaces3d``.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field

import numpy as np

from ...engine.renderer3d import Camera, Fog
from . import net3d as nt
from .cast3d import RIDE, lin
from .yard3d import BEAM, FLOOR


@dataclass(frozen=True)
class Look:
    """One quarter of the yard."""

    key: str
    name: str
    word: str                                        # its sign: a letter for every wave, or level
    tubes: tuple                                     # the sign's colours: the letters, and the line round them
    board: tuple                                     # the painted steel behind them
    inks: tuple                                      # the old sign's face that lies under the net
    paint: float                                     # and how much of it is left
    net: tuple                                       # the wires at rest: colour, strength
    rail: tuple                                      # the tube round the field
    ground: tuple                                    # the asphalt's own shade
    moon: tuple                                      # colour, strength
    lamp: tuple                                      # the colour of the work lamps
    sky: dict
    scrap: str                                       # broken letters lying about
    seed: int
    post: dict = field(default_factory=dict)


LOOKS = {
    "motel": Look(
        "motel", "The Motel", "MOTEL", tubes=((255, 74, 88), (90, 220, 230)), board=(216, 206, 190), inks=((226, 148, 60), (92, 70, 112), (24, 92, 96)), paint=0.55,
        net=((70, 120, 255), 0.42), rail=(70, 130, 255), ground=(236, 240, 255), moon=((150, 180, 255), 2.3), lamp=(255, 176, 104),
        sky=dict(zenith=(70, 76, 124), horizon=(44, 40, 96), glow=(150, 70, 110), brightness=6.0), scrap="PARKVXHBGWZRE", seed=3),
    "diner": Look(
        "diner", "The Diner", "DINER", tubes=((255, 190, 70), (255, 72, 60)), board=(204, 196, 170), inks=((206, 186, 150), (168, 58, 48), (44, 104, 96)), paint=0.55,
        net=((40, 190, 190), 0.34), rail=(50, 214, 206), ground=(240, 244, 250), moon=((170, 200, 230), 2.1), lamp=(255, 206, 150),
        sky=dict(zenith=(58, 88, 104), horizon=(30, 62, 80), glow=(170, 90, 50), brightness=6.0), scrap="FOPUWVGHTSBKE", seed=8),
    "lanes": Look(
        "lanes", "The Lanes", "LANES", tubes=((80, 230, 255), (255, 90, 200)), board=(196, 200, 214), inks=((58, 74, 150), (196, 116, 60), (196, 190, 176)), paint=0.55,
        net=((130, 90, 255), 0.42), rail=(138, 100, 255), ground=(238, 238, 255), moon=((176, 170, 255), 2.2), lamp=(196, 190, 255),
        sky=dict(zenith=(80, 68, 128), horizon=(62, 36, 104), glow=(180, 60, 150), brightness=6.0), scrap="CLUBXOPTMGYVR", seed=13),
    "lucky": Look(
        "lucky", "Lucky", "LUCKY", tubes=((132, 255, 96), (255, 206, 90)), board=(206, 206, 180), inks=((190, 142, 52), (52, 116, 66), (170, 52, 50)), paint=0.55,
        net=((230, 80, 70), 0.34), rail=(255, 92, 72), ground=(248, 242, 244), moon=((230, 190, 200), 2.0), lamp=(255, 170, 96),
        sky=dict(zenith=(110, 72, 84), horizon=(88, 36, 50), glow=(220, 110, 50), brightness=6.0), scrap="WINJACKPOTSGE", seed=21),
}
QUARTERS = tuple(LOOKS)
POST = dict(exposure=1.0, contrast=1.06, saturation=1.06, vignette=0.3, bloom=0.16, threshold=1.0)


def quarter(level: float) -> tuple:
    """(which quarter, how many of its letters are lit) at a wave, or a level of Survival: one letter for each one cleared, and
    after the last quarter round again."""
    n = max(0, int(level) - 1)
    return QUARTERS[n // 5 % len(QUARTERS)], n % 5


def environment(ctx, look: Look, size=(512, 256), samples: int = 64):
    """The night over one quarter."""
    from ...engine.environment import Environment

    colour, strength = look.moon
    env = Environment.night(ctx, moon_elevation=math.radians(52), moon_azimuth=math.radians(125), moon_color=colour, moon_intensity=strength, stars=0.6,
                            ground=(10, 10, 14), size=size, samples=samples, **look.sky)
    env.intensity = 1.0
    return env


def fog(look: Look) -> Fog:
    return Fog(density=0.0015, height_falloff=0.05, base_height=FLOOR, color=look.sky["horizon"], max_opacity=0.25, sun_scatter=0.0)


# ---------------------------------------------------------------------------- the camera
TILT = math.radians(21)                              # from straight above: enough to see that things have sides
FOV = 17.0                                           # a long lens, so the far edge is hardly shorter than the near one
SIDES = 0.972                                        # how much of the picture's width and height the field may take
TOP, BOTTOM = 0.66, -0.965                           # the rest is the sign's, and the readouts'


def _look_down(far: float, shift: float = 0.0, at=(0.0, 0.0)) -> Camera:
    x, z = at
    return Camera(position=(x, far * math.cos(TILT), z + far * math.sin(TILT)), target=(x, 0.0, z), up=(0.0, 0.0, -1.0), fov=FOV, near=4.0, far=far + 60.0,
                  shift=(0.0, shift))


@functools.lru_cache(maxsize=32)
def framing(aspect: float) -> tuple:
    """(how far away the camera is, how far down the picture it slides the field) for a window ``aspect`` times as wide as
    high: as near as shows the whole frame."""
    x, z = nt.W / 2 + 2 * BEAM, nt.D / 2 + 2 * BEAM
    corners = np.array([(sx * x, 0.0, sz * z, 1.0) for sx in (-1, 1) for sz in (-1, 1)])
    near, far = 20.0, 400.0
    for _ in range(40):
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
    # tall windows have room to spare: the field sits a little below the middle there
    spare = (TOP - BOTTOM) - (high - low)
    return far, float(low - BOTTOM - spare * 0.42)


def camera(aspect: float, sway=(0.0, 0.0)) -> Camera:
    """The view of the whole field. ``sway`` moves it a little (metres), for shakes."""
    far, shift = framing(round(float(aspect), 4))
    return _look_down(far, shift, sway)


def aim(cam: Camera, aspect: float, u: float, v: float, height: float = RIDE) -> tuple:
    """The place in the game's pixels that is under (u, v), from 0 at the top left to 1 at the bottom right."""
    back = np.linalg.inv((cam.projection(aspect) @ cam.view()).astype(np.float64))
    a, b = (back @ (u * 2 - 1, 1 - v * 2, z, 1.0) for z in (-1.0, 1.0))
    a, b = a[:3] / a[3], b[:3] / b[3]
    k = (height - a[1]) / (b[1] - a[1])
    x, z = a[0] + (b[0] - a[0]) * k, a[2] + (b[2] - a[2]) * k
    return nt.back(x, z)


def on_screen(cam: Camera, aspect: float, x: float, y: float, height: float = RIDE) -> tuple:
    """And back: where in the picture (0 to 1 across and down) a place on the field is seen."""
    px, pz = nt.place(x, y)
    q = (cam.projection(aspect) @ cam.view()) @ np.array((px, height, pz, 1.0))
    return float(q[0] / q[3] * 0.5 + 0.5), float(0.5 - q[1] / q[3] * 0.5)


def net_colours(look: Look) -> tuple:
    """The wires at rest (thin ones, and every fourth) and where the net is torn about."""
    colour, k = look.net
    return ((lin(colour, k * 0.55), lin(colour, k * 1.5)), lin(colour, 5.0) + 0.5)
