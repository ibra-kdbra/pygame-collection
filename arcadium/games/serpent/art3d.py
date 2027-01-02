"""How Serpent looks in the engine: the Glasshouse, after the last visitor has gone.

A botanical garden has a great house of glass, and somebody lives in it whom no visitor has ever seen. When the doors are shut, the
serpent comes out from under the leaves and looks for what has fallen down. Its floors are tiled, and a tile is one of the rules' cells.

Every mode has a house of its own. Classic is the Palm House, late on a sunny day, with beds all round that nobody gets through alive.
Wrap is the Lily House, where the serpent swims, dives under one edge of the basin and comes up at the other. Maze is the Night House,
whose flowers shine in the dark, and whose planters come up out of the floor.

This module says what each house looks like, where the camera is, and where the rules' cells are. ``serpent3d`` has the serpent,
``fruit3d`` what it eats, ``plants3d`` what grows, ``houses3d`` the houses, and ``surfaces3d`` paints.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field

import numpy as np

from ...engine.material import srgb_to_linear
from ...engine.renderer3d import Camera
from .layouts import COLS, ROWS

F32 = np.float32
CELL = 0.25                                          # metres: the floor is 7 m wide and 4.5 m deep
WIDE, DEEP = COLS * CELL / 2, ROWS * CELL / 2        # half of each
KERB = 0.20                                          # how wide the edge round it is, and how high
RISE = 0.11

PITCH = math.radians(58.0)                           # how steeply the camera looks down
FOV = 17.0
ROOM = dict(side=0.46, near=0.30, far=0.46)          # how much more than the floor the picture shows, in metres
LIFT = 0.035                                         # the floor lies a little below the picture's middle: the numbers are above it


def lin(rgb, k: float = 1.0) -> tuple:
    return tuple(srgb_to_linear(c) * k for c in rgb[:3])


# ---------------------------------------------------------------------------- where things are
def at_cell(col: float, row: float) -> tuple[float, float]:
    """The middle of one of the rules' cells: x to the right and z towards the camera."""
    return (col + 0.5) * CELL - WIDE, (row + 0.5) * CELL - DEEP


def camera(aspect: float = 16 / 9, sway=(0.0, 0.0), jolt=(0.0, 0.0)) -> Camera:
    """Down onto the floor at a slant, from as far as it takes to see all of it with the beds around it. ``sway``: metres that the camera moves,
    to the side and towards the front. ``jolt``: how far the picture is pushed aside, as a share of half its size."""
    up = np.array((0.0, math.sin(PITCH), math.cos(PITCH)))
    half = math.tan(math.radians(FOV) / 2)
    tall, wide = half * (1.0 - 2 * LIFT), half * aspect
    far = 0.0
    for x, z in ((WIDE + ROOM["side"], DEEP + ROOM["near"]), (WIDE + ROOM["side"], -DEEP - ROOM["far"])):
        # a corner is in the picture if it is no further to the side, and up or down, than the distance along the view allows
        deep = z * math.cos(PITCH)
        side, rise = x, abs(z * math.sin(PITCH))
        far = max(far, side / wide + deep, rise / tall + deep)
    # the lens slides back by as much as the camera moves: the floor stays where it is, and what stands on it moves against it
    x, z = sway
    aside = np.array((x, 0.0, z))
    return Camera(position=tuple(up * far + aside), target=tuple(aside), fov=FOV, near=1.0, far=120.0,
                  shift=(-x / (far * wide) + jolt[0], 2 * LIFT + z * math.sin(PITCH) / (far * half) - jolt[1]))


def dive(at) -> np.ndarray:
    """How high the serpent swims at places on the floor of the Lily House (N x 2 cells), in metres: under the rope round it, and out of sight."""
    at = np.asarray(at, np.float64)
    off = np.maximum(np.abs(at[:, 0] - (COLS - 1) / 2) - COLS / 2, np.abs(at[:, 1] - (ROWS - 1) / 2) - ROWS / 2)          # cells beyond the rope
    k = np.clip((off + 0.50) / 1.7, 0, 1)
    return -0.045 - 1.05 * k * k * (3 - 2 * k)


def climb(at) -> np.ndarray:
    """How high it lies on its way into the other two houses, in metres: up over the edge of the floor, and down again on the other side."""
    at = np.asarray(at, np.float64)
    off = np.maximum(np.abs(at[:, 0] - (COLS - 1) / 2) - COLS / 2, np.abs(at[:, 1] - (ROWS - 1) / 2) - ROWS / 2)          # cells beyond the floor
    up, down = np.clip((off + 0.55) / 0.6, 0, 1), np.clip((off - KERB / CELL) / 1.2, 0, 1)
    return RISE * up * up * (3 - 2 * up) - (RISE + 0.03) * down * down * (3 - 2 * down)


def on_screen(cam: Camera, aspect: float, x: float, y: float, z: float) -> tuple[float, float]:
    """Where a point is in the picture: 0-1 across and 0-1 down."""
    v = cam.projection(aspect) @ cam.view() @ np.array((x, y, z, 1.0))
    return float(v[0] / v[3]) * 0.5 + 0.5, 0.5 - float(v[1] / v[3]) * 0.5


def nearness(cam: Camera) -> float:
    """1 where the camera is as near as in a window of 16:9, and less from further away: there is more air in between, and it isn't to be seen."""
    return min(1.0, math.dist(camera().position, (0, 0, 0)) / math.dist(cam.position, (0, 0, 0)))


def on_floor(cam: Camera, aspect: float, u: float, v: float) -> tuple[float, float]:
    """And the other way round: which place on the floor (in cells) is seen at this point of the picture."""
    back = np.linalg.inv(cam.projection(aspect) @ cam.view())
    near, far = (back @ np.array((u * 2 - 1, 1 - v * 2, d, 1.0)) for d in (-1.0, 1.0))
    near, far = near[:3] / near[3], far[:3] / far[3]
    x, _y, z = near + (far - near) * (near[1] / max(near[1] - far[1], 1e-9))
    return float((x + WIDE) / CELL - 0.5), float((z + DEEP) / CELL - 0.5)


# ---------------------------------------------------------------------------- the serpent's coats
@dataclass(frozen=True)
class Coat:
    base: tuple                                      # its sides
    back: tuple                                      # the diamonds along its back,
    edge: tuple                                      # what they are framed with,
    belly: tuple                                     # and what little shows of its belly
    eye: tuple
    shimmer: float = 0.5
    film: float = 0.62
    glow: tuple = (0, 0, 0)                          # light that its pattern gives off by itself
    power: float = 0.0


# ---------------------------------------------------------------------------- the houses
@dataclass(frozen=True)
class Look:
    name: str
    hour: str
    coat: Coat
    sun: tuple                                       # (towards it, its colour, how strong)
    sky: tuple                                       # what polished things see: (overhead, half-way up, at the horizon, the ground)
    bright: float
    fruit: tuple                                     # which kinds fall here
    beams: float = 0.02
    fog: tuple | None = None
    post: dict = field(default_factory=dict)


LOOKS = {
    "palm": Look(
        "The Palm House", "Late afternoon",
        Coat((22, 158, 84), (6, 82, 66), (250, 204, 84), (224, 226, 160), (255, 176, 36)),
        sun=((-0.62, 0.66, -0.42), (255, 212, 152), 9.0), sky=((112, 168, 214), (196, 214, 206), (255, 222, 170), (62, 78, 48)), bright=1.15,
        fruit=("mandarin", "strawberry", "plum", "dragon"), beams=0.018,
        post=dict(exposure=1.0, saturation=1.05)),
    "lily": Look(
        "The Lily House", "Dusk",
        Coat((255, 104, 52), (150, 24, 44), (255, 222, 160), (255, 232, 200), (120, 240, 210), shimmer=0.16, film=0.47),
        sun=((0.58, 0.60, -0.55), (255, 196, 172), 4.2), sky=((104, 98, 178), (206, 138, 180), (255, 178, 140), (30, 74, 84)), bright=1.25,
        fruit=("dragon", "strawberry", "mandarin", "plum"),
        post=dict(exposure=1.05, saturation=1.04)),
    "night": Look(
        "The Night House", "Moonlight",
        Coat((112, 92, 196), (44, 36, 104), (90, 240, 226), (176, 184, 232), (255, 214, 90), shimmer=0.55, film=0.85, glow=(60, 240, 214), power=1.1),
        sun=((-0.46, 0.76, -0.46), (184, 204, 255), 3.4), sky=((38, 52, 112), (62, 84, 156), (92, 124, 184), (22, 30, 52)), bright=1.5,
        fruit=("plum", "dragon", "strawberry", "mandarin"),
        post=dict(exposure=1.1, saturation=0.98)),
}
HOUSES = tuple(LOOKS)
POST = dict(exposure=1.0, contrast=1.05, saturation=1.04, vignette=0.28, bloom=0.10, threshold=1.0)


def house_of(mode: str | None) -> str:
    return {"Wrap": "lily", "Maze": "night"}.get(mode, "palm")


# ---------------------------------------------------------------------------- what is all around
@functools.lru_cache(maxsize=4)
def surroundings(house: str, size=(512, 256)) -> np.ndarray:
    """What everything polished sees (H x W x 3, linear): the sky through a roof of glass, its iron ribs, and leaves all round."""
    from ...engine.environment import equirect_dirs
    from ...engine.painting import step

    look = LOOKS[house]
    w, h = size
    d = equirect_dirs(w, h).reshape(h, w, 3).astype(F32)
    y = d[..., 1:2]
    over, half, low, ground = (np.float32(lin(c, look.bright)) for c in look.sky)
    k = np.clip(y, 0, 1) ** 0.7
    sky = np.where(k < 0.5, low + (half - low) * k * 2, half + (over - half) * (k * 2 - 1))
    sun = np.float32(look.sun[0]) / np.linalg.norm(look.sun[0])
    sky = sky + np.float32(lin(look.sun[1])) * (np.clip(d @ sun, 0, 1) ** 24)[..., None] * look.bright * 3.0
    # the roof's ribs run from front to back, and its glazing bars across
    flat = np.where(y > 0.05, 1.0 / np.maximum(y, 0.05), 20.0)
    px, pz = d[..., 0:1] * flat * 3.4, d[..., 2:3] * flat * 3.4
    rib = step(0.16, 0.10, np.abs((px / 1.6 + 0.5) % 1.0 - 0.5) * 1.6) + 0.55 * step(0.06, 0.03, np.abs((pz / 0.7 + 0.5) % 1.0 - 0.5) * 0.7)
    sky = sky * (1.0 - 0.88 * np.clip(rib, 0, 1) * step(0.10, 0.3, y))
    # leaves stand all round
    turn = np.arctan2(d[..., 0], -d[..., 2])
    leaves = 0.26 + 0.10 * np.sin(turn * 7 + 1) + 0.07 * np.sin(turn * 17 + 2) + 0.05 * np.sin(turn * 43)
    green = ground * (0.5 + 0.7 * step(-0.2, 0.3, y))
    out = np.where(y > leaves[..., None], sky, green)
    return out.astype(F32)


def environment(ctx, house: str, samples: int = 64):
    from ...engine.environment import Environment

    way, colour, power = LOOKS[house].sun
    env = Environment.from_hdr(ctx, surroundings(house), sun=way, sun_intensity=1.0, samples=samples)
    env.sun_color = lin(colour, power)
    env.sun_disc = False
    return env
