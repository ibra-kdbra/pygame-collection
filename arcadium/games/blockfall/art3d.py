"""How Blockfall looks in the engine: the House of Hours, whose windows have gone dark.

Every hall of the house has a tall window that looks out on another hour of the day. The glass in it is smoked and its settings
are empty. Cut stones come down in them, and whatever light there is outside shines through and throws their colours into the
hall. A row that is full holds more light than it can bear: it lets it all go, and is empty again.

Marathon's 150 lines lead through five halls, thirty lines each: dawn, noon, dusk, the northern lights and the stars. Ultra has a
hall of its own, and its two minutes are those of a total eclipse.

This module says what each hall looks like, where the camera is, and where the rules' cells are. ``stones3d`` has the stones,
``window3d`` the window they are set in, ``halls3d`` the halls, ``vista3d`` what is outside, and ``surfaces3d`` paints.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field

import numpy as np

from ...engine.material import srgb_to_linear
from ...engine.renderer3d import Camera
from . import logic as L

F32 = np.float32
CELL = 0.25                                          # metres: the window is 2.5 m wide and 5 m high
SILL = 0.625                                         # how high over the floor its lowest row begins
TOP = SILL + L.VISIBLE * CELL
SIDE = L.COLS * CELL / 2                             # half as wide as it is

LANCET = 2.10                                        # the middle of the narrow windows to either side of it: what is held, what comes next
LANCET_HALF = 0.56
CLEAR = 3.80                                         # and of the outermost ones, which are clear
CLEAR_HALF = 0.92
WALL = 5.0                                           # the hall's side walls
LONG = 17.0                                          # how far the hall goes on towards the camera and behind it
FACE = 0.11                                          # the end wall's face; the stones are set at 0, in the depth of it
BACK = -0.46                                         # and its outside

AWAY = 13.0                                          # how far the camera is from the window
EYE = 2.0                                            # and how high
UNDER, OVER = 1.35, 0.42                             # how much is seen below the window's lowest row, and above its highest
NARROW = 2.80                                        # a narrow screen still sees this much to either side: all that matters


def lin(rgb, k: float = 1.0) -> tuple:
    return tuple(srgb_to_linear(c) * k for c in rgb[:3])


# ---------------------------------------------------------------------------- where things are
def at_cell(col: float, row: float) -> tuple[float, float]:
    """The middle of one of the rules' cells, in metres. Rows count downwards, and the first ``HIDDEN`` lie above the window."""
    return (col + 0.5) * CELL - SIDE, TOP - (row - L.HIDDEN + 0.5) * CELL


def camera(aspect: float = 16 / 9, sway=(0.0, 0.0)) -> Camera:
    """The view of the window: straight on, so that its rows stay level and its cells square however far the camera sways. A narrow
    screen sees all of it with more of the hall above and below."""
    low, high = SILL - UNDER, TOP + OVER
    half = max((high - low) / 2, NARROW / aspect)
    middle = (low + high) / 2
    x, y = sway
    # the lens slides back by as much as the camera moves: the window stays where it is, and everything else moves behind it
    return Camera(position=(x, EYE + y, AWAY), target=(x, EYE + y, 0.0), fov=math.degrees(2 * math.atan(half / AWAY)), near=1.0, far=300.0,
                  shift=(-x / (half * aspect), (middle - EYE - y) / half))


def on_screen(cam: Camera, aspect: float, x: float, y: float, z: float = 0.0) -> tuple[float, float]:
    """Where a point of the hall is in the picture: 0-1 across and 0-1 down."""
    v = cam.projection(aspect) @ cam.view() @ np.array((x, y, z, 1.0))
    return float(v[0] / v[3]) * 0.5 + 0.5, 0.5 - float(v[1] / v[3]) * 0.5


# ---------------------------------------------------------------------------- the stones
@dataclass(frozen=True)
class Stone:
    name: str
    colour: tuple                                    # what light turns into on its way through
    light: tuple                                     # and the light it throws into the hall
    cut: str                                         # one of gems.CUTS: another for every kind, for whoever can't tell the colours apart
    bright: float = 1.0                              # deep colours and round cuts keep more of the light to themselves: these get more of it


STONES = {
    "I": Stone("aquamarine", (52, 214, 236), (96, 226, 255), "step"),
    "O": Stone("topaz", (255, 222, 74), (255, 206, 84), "cushion", 1.1),
    "T": Stone("amethyst", (176, 92, 255), (178, 108, 255), "princess", 1.5),
    "S": Stone("peridot", (92, 226, 92), (120, 242, 120), "hexagon"),
    "Z": Stone("ruby", (255, 52, 82), (255, 70, 92), "trillion", 1.5),
    "J": Stone("sapphire", (74, 130, 255), (84, 134, 255), "brilliant", 2.0),
    "L": Stone("fire opal", (255, 112, 34), (255, 144, 62), "rose", 1.1),
}


# ---------------------------------------------------------------------------- the halls
@dataclass(frozen=True)
class Look:
    name: str
    hour: str                                        # what it is outside
    vista: int                                       # which of vista3d's
    head: str                                        # how its openings end: flat, wide, round, broken, canted or square
    clock: tuple                                     # the hour and the minute that the dial above its window shows
    metal: tuple                                     # what the stones are set in, and its other fittings
    sun: tuple                                       # the light from outside: (towards it, its colour, how strong)
    sky: tuple                                       # what the stones see out there: (overhead, half-way up, at the horizon, the ground)
    bright: float                                    # and how bright that is
    hall: tuple                                      # light from everywhere inside: (from below, from above, how strong)
    lamp: tuple                                      # the hall's own lamps: (colour, how bright)
    glow: float                                      # how much the stones shine by themselves: the darker it is outside, the more
    smoke: tuple = (20, 22, 34)                      # the smoked glass
    beams: float = 0.07                              # how much the air shows of the light from outside
    haze: float = 0.007                              # and of the lamps'
    post: dict = field(default_factory=dict)


LOOKS = {
    "dawn": Look(
        "The Library", "Dawn", 0, "flat", (6, 10), (226, 178, 104),
        sun=((-0.66, 0.44, -0.61), (255, 196, 142), 13.0), sky=((86, 120, 190), (214, 168, 190), (255, 206, 164), (58, 56, 78)), bright=1.9,
        hall=((74, 58, 50), (118, 104, 104), 1.25), lamp=((255, 190, 116), 1.6), glow=0.10, haze=0.004,
        post=dict(exposure=1.0, saturation=1.06)),
    "noon": Look(
        "The Bath", "Noon", 1, "wide", (12, 0), (232, 186, 96),
        sun=((-0.42, 0.78, -0.46), (255, 244, 220), 12.0), sky=((44, 118, 214), (110, 180, 236), (206, 232, 244), (70, 104, 92)), bright=1.7,
        hall=((70, 78, 76), (112, 126, 132), 0.75), lamp=((255, 206, 140), 0.6), glow=0.10,
        post=dict(exposure=0.92, saturation=1.06)),
    "dusk": Look(
        "The Station", "Dusk", 2, "round", (8, 20), (214, 160, 92),
        sun=((0.70, 0.34, -0.63), (255, 128, 60), 15.0), sky=((70, 60, 120), (212, 100, 92), (255, 164, 80), (44, 30, 40)), bright=1.9,
        hall=((62, 48, 46), (98, 82, 92), 0.95), lamp=((255, 196, 120), 1.1), glow=0.16, beams=0.045,
        post=dict(exposure=1.0, saturation=1.05)),
    "aurora": Look(
        "The Ice Hall", "Northern lights", 3, "broken", (11, 5), (196, 216, 232),
        sun=((-0.62, 0.52, -0.58), (124, 240, 204), 7.0), sky=((26, 40, 92), (56, 190, 150), (92, 150, 190), (60, 84, 118)), bright=1.5,
        hall=((34, 52, 78), (58, 84, 122), 0.8), lamp=((150, 214, 255), 0.8), glow=0.20,
        post=dict(exposure=1.05, saturation=1.06)),
    "stars": Look(
        "The Observatory", "Beyond the hours", 4, "canted", (3, 40), (238, 196, 118),
        sun=((0.60, 0.50, -0.62), (178, 196, 255), 7.0), sky=((30, 26, 74), (92, 80, 168), (126, 140, 214), (42, 46, 88)), bright=1.6,
        hall=((40, 40, 66), (72, 72, 116), 1.15), lamp=((255, 190, 116), 1.0), glow=0.22,
        post=dict(exposure=1.05, saturation=1.05)),
    "eclipse": Look(
        "The Eclipse", "Two minutes of totality", 5, "square", (1, 25), (244, 190, 96),
        sun=((0.62, 0.50, -0.60), (226, 214, 255), 6.0), sky=((18, 22, 52), (52, 56, 104), (238, 128, 72), (26, 20, 30)), bright=1.5,
        hall=((58, 40, 38), (70, 62, 86), 1.0), lamp=((255, 142, 60), 1.2), glow=0.22,
        post=dict(exposure=1.05, saturation=1.05)),
}
HALLS = ("dawn", "noon", "dusk", "aurora", "stars")
EACH = 30                                            # lines to a hall: five of them make Marathon's 150
POST = dict(exposure=1.0, contrast=1.04, saturation=1.04, vignette=0.26, bloom=0.12, threshold=1.0)


def hall_of(mode: str | None, lines: int) -> str:
    """Which hall the game is in."""
    if mode == "Ultra":
        return "eclipse"
    return HALLS[min(max(lines, 0) // EACH, len(HALLS) - 1)]


# ---------------------------------------------------------------------------- what is all around
@functools.lru_cache(maxsize=8)
def surroundings(hall: str, size=(512, 256)) -> np.ndarray:
    """What the stones and everything polished see (H x W x 3, linear): the sky beyond the window, and the dim hall in front of it."""
    from ...engine.environment import equirect_dirs
    from ...engine.painting import step

    look = LOOKS[hall]
    w, h = size
    d = equirect_dirs(w, h).reshape(h, w, 3).astype(F32)
    y = d[..., 1:2]
    over, half, low, ground = (np.float32(lin(c, look.bright)) for c in look.sky)
    k = np.clip(y, 0, 1) ** 0.6
    sky = np.where(k < 0.5, low + (half - low) * k * 2, half + (over - half) * (k * 2 - 1))
    # a skyline, so that a stone has something to turn upside down
    turn = np.arctan2(d[..., 0], -d[..., 2])
    ridge = 0.10 + 0.05 * np.sin(turn * 5 + look.vista) + 0.03 * np.sin(turn * 13 + 2 * look.vista) + 0.012 * np.sin(turn * 41)
    out = np.where(y > ridge[..., None], sky, ground)
    # straight behind the window it is brighter and nearly white: a stone's colour is its own at any hour
    behind = step(-0.30, -0.80, d[..., 2:3])
    white = out.mean(axis=2, keepdims=True) * np.float32((1.0, 1.0, 1.04))
    out = (out + (white - out) * 0.72 * behind) * (0.42 + 0.34 * behind)
    sun = np.float32(look.sun[0]) / np.linalg.norm(look.sun[0])
    out = out + np.float32(lin(look.sun[1])) * (np.clip(d @ sun, 0, 1) ** 9)[..., None] * look.bright * 1.2
    under, above, power = look.hall
    up = y * 0.5 + 0.5
    hall_ = (np.float32(lin(under)) * (1 - up) + np.float32(lin(above)) * up) * power
    # its lamps hang in two rows, to the left and to the right
    lamps = np.exp(-((np.abs(d[..., 0]) - 0.62) / 0.07) ** 2 - ((d[..., 1] - 0.18) / 0.10) ** 2) * (d[..., 2] > 0) * (0.6 + 0.4 * np.cos(turn * 24))
    hall_ = hall_ + np.float32(lin(look.lamp[0])) * (lamps * look.lamp[1] * 1.6)[..., None]
    outside = step(0.16, -0.10, d[..., 2:3])
    return (hall_ * (1 - outside) + out * outside).astype(F32)


def environment(ctx, hall: str, samples: int = 64):
    """A hall's light, for the renderer."""
    from ...engine.environment import Environment

    way, colour, power = LOOKS[hall].sun
    env = Environment.from_hdr(ctx, surroundings(hall), sun=way, sun_intensity=1.0, samples=samples)
    env.sun_color = lin(colour, power)
    env.sun_disc = False
    return env
