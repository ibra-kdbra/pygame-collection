"""How Paddle Duel looks in the engine: a grand hotel by the sea, some time in the thirties, and the table everyone comes for.

It is a table of lacquer and brass, as big as one for table tennis, with a paddle at either end that runs in a slot. The ball is
glass with a light inside: the faster it goes the hotter it burns, and it lights the table, the brass and whoever sits there. The
hotel has four such tables, one for every mode: the easy one stands in the winter garden, the next in the salon, the hard one
high up under the roof at midnight, and the one for two on the terrace over the sea. Across from you sits a clockwork gentleman.

This module says what each room looks like and where the camera is, and how the rules' pixels lie on the table. ``surfaces3d``
paints, ``table3d`` builds the table and what moves on it, ``rooms3d`` the rooms round it, and ``cast3d`` those who sit there.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field

import numpy as np

from ...engine.material import srgb_to_linear
from ...engine.painting import step
from ...engine.renderer3d import Camera

F32 = np.float32
PX = 400.0                                           # the rules' pixels to one metre: the court is 2.8 m by 1.35 m
MIDDLE = (640.0, 390.0)                              # the court's middle, in the rules' pixels
HALF = (1.4, 0.675)                                  # half the court
FLOOR = -0.76                                        # the room's floor: the table's top is at 0
BALL = 0.025                                         # how big the ball is (its radius), and so how high its middle is
END = 0.16                                           # how far the table goes on behind either goal: the trough the ball falls into
RIM = 0.115                                          # how wide the rails along its long sides are
UNDER = -0.10                                        # no light from over the table gets lower than this: the table is in its way

UP = math.radians(47.0)                              # how steeply the camera looks down
AWAY = 4.7                                           # how far it is from the middle of the table
WIDE, TALL = 2.06, 1.158                             # at least this much is seen to either side of the middle, and above and below (so a wide screen shows more at its sides, and as much of the room above)
RAISE = 0.24                                         # how much of the picture's height the table sits below its middle
ASIDE = 0.05                                         # and how much of its width to the left, where somebody sits at the other end


def lin(rgb, k: float = 1.0) -> tuple:
    return tuple(srgb_to_linear(c) * k for c in rgb[:3])


# ---------------------------------------------------------------------------- where things are
def on_table(px: float, py: float) -> tuple[float, float]:
    """A place in the rules as metres on the table: to the right of its middle, and towards the player."""
    return (px - MIDDLE[0]) / PX, (py - MIDDLE[1]) / PX


def back(x: float, z: float) -> tuple[float, float]:
    """And the other way round."""
    return x * PX + MIDDLE[0], z * PX + MIDDLE[1]


def camera(aspect: float = 16 / 9, shake=(0.0, 0.0), close: float = 1.0, aside: float = ASIDE) -> Camera:
    """The view over the table. A narrow screen sees all of the table with more room above and below it."""
    near = AWAY / (AWAY - (HALF[1] + RIM) * math.cos(UP))                           # (the near edge is closer to the camera, and so looks longer)
    least = (HALF[0] + END + 0.04) * near                                          # both ends of the table always show
    half = max(TALL, WIDE / aspect) if aspect >= 1.5 else max(TALL, (least + (WIDE - least) * max(0.0, (aspect - 1.0) / 0.5)) / aspect)
    x, y = shake
    aside = min(aside, max(0.0, 1.0 - least / (half * aspect)))      # (never so far that the table would leave the picture,
    room, drift = half * aspect * (1.0 - aside), near - 0.6          # (how much there is to the left of the middle, and how far its end moves with the camera)
    x = math.copysign(min(abs(x), 0.9 * max(0.0, room - (HALF[0] + END) * near) / drift), x)         # nor leaning so far,
    close = min(close, max(1.0, room / (least + drift * abs(x))))                                    # and never so close)
    at = (x, AWAY * math.sin(UP) + y, AWAY * math.cos(UP) + y * 0.4)
    return Camera(position=at, target=(x * 0.4, 0.0, 0.0), fov=math.degrees(2 * math.atan(half / AWAY / close)), near=1.2, far=400.0,
                  shift=(aside, RAISE * min(1.0, 1.1 / half)))


def portrait(z: float, down: bool = False) -> Camera:
    """From close by, at whoever sits across: he is ``z`` metres from the middle of his end, where his paddle took him. ``down``: his
    head hangs, and he has to be looked at from under his hat."""
    z *= 0.55
    if down:
        return Camera(position=(0.90, 0.22, 0.70 + z), target=(1.78, 0.27, z + 0.02), fov=33.0, near=0.2, far=400.0)
    return Camera(position=(0.92, 0.50, 0.86 + z), target=(1.80, 0.29, z), fov=33.0, near=0.2, far=400.0)


def portrait_of_the_cat(seat) -> Camera:
    """And at the cat, on whatever it has chosen to lie: over the edge of the table."""
    x, y, z = float(seat[0]), float(seat[1]) + FLOOR, float(seat[2])
    return Camera(position=(x * 0.72, y + 0.80, z + 0.92), target=(x, y + 0.12, z), fov=31.0, near=0.2, far=400.0)


def on_screen(cam: Camera, aspect: float, x: float, y: float, z: float) -> tuple[float, float]:
    """Where a point of the room is in the picture: 0-1 across and 0-1 down."""
    v = cam.projection(aspect) @ cam.view() @ np.array((x, y, z, 1.0))
    return float(v[0] / v[3]) * 0.5 + 0.5, 0.5 - float(v[1] / v[3]) * 0.5


def aim(cam: Camera, aspect: float, across: float, down: float, y: float = BALL) -> tuple[float, float]:
    """The place in the rules that a point of the picture shows, on the level of the ball's middle."""
    inv = np.linalg.inv(np.asarray(cam.projection(aspect), np.float64) @ np.asarray(cam.view(), np.float64))
    ends = [inv @ np.array((across * 2 - 1, 1 - down * 2, d, 1.0)) for d in (-1.0, 1.0)]
    a, b = (e[:3] / e[3] for e in ends)
    k = (y - a[1]) / min(b[1] - a[1], -1e-9)
    return back(float(a[0] + (b[0] - a[0]) * k), float(a[2] + (b[2] - a[2]) * k))


# ---------------------------------------------------------------------------- the rooms
@dataclass(frozen=True)
class Look:
    name: str
    top: str                                         # which of surfaces3d.TOPS
    wood: tuple                                      # the table's veneer, dark and light
    metal: tuple                                     # its fittings: brass, or chrome
    key: tuple                                       # the main light: (towards it, its colour, how strong)
    fill: tuple                                      # light from everywhere: (from below, from above, how strong)
    ceiling: tuple                                   # the ceiling that polished things show: (its colour, its lamps' colour, how bright they are, which pattern)
    lamp: tuple                                      # the room's own lamps: (colour, how bright)
    who: str | None                                  # who sits across from you (cast3d.WHO)
    haze: float = 0.0                                # how much the air shows the light of the lamps
    beams: float = 0.0                               # and how much that of the sun
    seed: int = 1
    post: dict = field(default_factory=dict)


LOOKS = {
    "garden": Look(
        "The Winter Garden", "garden", ((112, 70, 34), (190, 138, 82)), (236, 196, 116),
        key=((-0.62, 0.66, -0.42), (255, 222, 164), 5.6), fill=((92, 100, 78), (150, 182, 206), 0.85),
        ceiling=((92, 124, 132), (222, 240, 255), 0.75, "glass"), lamp=((255, 214, 150), 0.6), who="bellboy", haze=0.012, beams=0.016, seed=2,
        post=dict(exposure=0.86, saturation=1.10, vignette=0.24)),
    "salon": Look(
        "The Salon", "salon", ((50, 24, 12), (116, 64, 30)), (236, 184, 98),
        key=((-0.20, 0.92, 0.34), (255, 226, 186), 3.7), fill=((66, 52, 50), (108, 100, 112), 1.1),
        ceiling=((30, 22, 20), (255, 210, 150), 0.80, "sun"), lamp=((255, 180, 104), 1.0), who="croupier", haze=0.03, seed=1,
        post=dict(exposure=1.06, saturation=1.04, vignette=0.32)),
    "midnight": Look(
        "The Midnight Room", "midnight", ((14, 14, 22), (40, 40, 58)), (214, 222, 238),
        key=((-0.16, 0.90, 0.40), (196, 210, 255), 4.2), fill=((40, 46, 80), (82, 98, 158), 2.3),
        ceiling=((10, 13, 30), (170, 200, 255), 0.80, "steps"), lamp=((255, 190, 118), 1.0), who="maestro", haze=0.03, seed=3,
        post=dict(exposure=1.30, saturation=1.08, vignette=0.34)),
    "terrace": Look(
        "The Terrace", "terrace", ((92, 52, 26), (170, 108, 60)), (242, 202, 130),
        key=((-0.46, 0.40, -0.80), (255, 158, 88), 8.5), fill=((140, 100, 104), (156, 152, 208), 1.25),
        ceiling=((92, 104, 168), (255, 168, 112), 0.8, "sky"), lamp=((255, 190, 110), 1.2), who=None, haze=0.012, beams=0.016, seed=4,
        post=dict(exposure=1.0, saturation=1.10, vignette=0.26)),
}
PLACES = ("garden", "salon", "midnight", "terrace")
ROOM_OF = {"Vs CPU Easy": "garden", "Vs CPU": "salon", "Vs CPU Hard": "midnight", "2 Players": "terrace"}
POST = dict(exposure=1.0, contrast=1.04, saturation=1.04, vignette=0.3, bloom=0.13, threshold=1.0)
SIDES = ((22, 176, 178), (240, 74, 92))              # the enamel of either paddle: yours, and the one across
GLOW = ((70, 236, 232), (255, 104, 118))             # and the light in it


def room_of(mode: str | None) -> str:
    """Which table a mode is played at."""
    return ROOM_OF.get(mode, "salon")


# ---------------------------------------------------------------------------- the ball's heat
HEAT = ((255, 158, 62), (255, 196, 116), (255, 232, 196), (214, 230, 255))


def heat(speed: float, slow: float, fast: float, most: float) -> float:
    """How hot the ball burns: 0 as it is served, 1 at its normal top speed, up to 1.5 in the longest rallies."""
    k = (speed - slow) / (fast - slow)
    return float(np.clip(k, 0.0, 1.0) + 0.5 * np.clip((speed - fast) / max(most - fast, 1e-6), 0.0, 1.0))


def ball_light(hot: float) -> tuple:
    """The colour of the light in the ball (linear): amber when it is slow, then gold, white, and blue at the very end."""
    k = min(max(hot, 0.0), 1.5) * 2.0
    i = min(int(k), len(HEAT) - 2)
    a, b, t = lin(HEAT[i]), lin(HEAT[i + 1]), k - i
    return tuple(p + (q - p) * t for p, q in zip(a, b, strict=True))


# ---------------------------------------------------------------------------- what the room throws back
@functools.lru_cache(maxsize=8)
def surroundings(place: str, size=(1024, 512)) -> np.ndarray:
    """The room as polished things see it (H x W x 3, linear): walls, and a ceiling with its lamps, which the lacquer shows."""
    from ...engine.environment import equirect_dirs

    look = LOOKS[place]
    w, h = size
    d = equirect_dirs(w, h).reshape(h, w, 3).astype(F32)
    y = d[..., 1]
    low, high, power = look.fill
    up = np.clip(y * 0.5 + 0.5, 0, 1)[..., None]
    img = (np.float32(lin(low)) * (1 - up) + np.float32(lin(high)) * up) * power
    wall, lamps, bright, kind = look.ceiling
    # the ceiling is flat and four metres up: where each way up meets it
    above = np.maximum(y, 1e-3)
    u, v = d[..., 0] / above, d[..., 2] / above
    r, a = np.hypot(u, v + 0.75), np.arctan2(v + 0.75, u)
    soft = lambda q, edge=0.06: step(1.0, 0.0, np.clip(0.5 + q / edge, 0, 1))  # noqa: E731
    if kind == "sun":                                                              # a rose of lit glass, ray by ray
        ray = np.abs(((a / math.tau * 24) % 1.0) - 0.5) * 2
        glow = soft(r - 0.62) * (0.62 + 0.38 * soft(ray - 0.62, 0.3)) + soft(np.abs(r - 0.72) - 0.02) + 0.55 * soft(np.abs(r - 0.98) - 0.03)
    elif kind == "steps":                                                          # long lamps, set in steps
        glow = sum(soft(np.maximum(np.abs(np.abs(v + 0.75) - 0.12 - 0.19 * k) - 0.022, np.abs(u) - (1.5 - 0.3 * k))) * (1 - 0.25 * k) for k in range(4))
    elif kind == "glass":                                                          # panes between iron bars, and the sky behind them
        glow = np.clip(np.minimum(np.abs(((u / 0.42) % 1.0) - 0.5), np.abs(((v / 0.62) % 1.0) - 0.5)) * -14 + 6.6, 0, 1)
        glow = (1 - np.clip(np.maximum(np.abs(((u / 0.42) % 1.0) - 0.5), np.abs(((v / 0.62) % 1.0) - 0.5)) * 14 - 6.3, 0, 1)) * (0.55 + 0.45 * np.clip(glow, 0, 1))
        glow = glow * np.exp(-(r / 3.4) ** 2)
    else:                                                                          # nothing but the evening sky, brighter where the sun is
        sun = np.float32(look.key[0]) / np.linalg.norm(look.key[0])
        glow = np.clip(d @ sun, 0, 1) ** 6 * 2.2 + 0.15 * np.exp(-np.abs(y) * 5)
    top = (y > 0.12)[..., None]
    img = np.where(top, img * 0.55 + np.float32(lin(wall)) * 0.45, img)
    return (img + np.float32(lin(lamps)) * (glow * bright)[..., None] * top).astype(F32)


def environment(ctx, look_key: str, samples: int = 64):
    """The room's light, for the renderer."""
    from ...engine.environment import Environment

    look = LOOKS[look_key]
    way, colour, power = look.key
    env = Environment.from_hdr(ctx, surroundings(look_key), sun=way, sun_intensity=1.0, samples=samples)
    env.sun_color = lin(colour, power)
    env.sun_disc = False
    return env
