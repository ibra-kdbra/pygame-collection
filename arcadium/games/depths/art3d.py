"""Ember Depths' four realms, the one light in them, and how you look down into them.

The dungeon is seen from above and a little from the south, cut open: walls that would hide a floor are let down into the
ground (``halls3d``). One lantern lights it. Its light is a real lamp that casts real shadows, and it reaches exactly as far as
the game's own rule says you can see. What you have walked past stays as a memory of itself, dim and cold; what you have not
seen is black.

``Realm`` says what a stretch of floors is made of. Positions are metres, one tile is ``TILE`` of them: the game's x runs along
x and its y along z, and tile (0, 0) has its corner at the origin.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ...engine import environment
from ...engine.material import srgb_to_linear
from ...engine.renderer3d import Camera, PointLight
from .stone3d import TILE

F32 = np.float32
HEIGHT = 1.72                  # how high the lantern is carried: over the walls' tops, so that nobody's shadow covers a room


@dataclass(frozen=True)
class Realm:
    key: str
    name: str
    about: str
    floors: tuple                     # the first and the last floor in it
    floor: tuple                      # (piece, surface) under every open tile
    face: tuple                       # and on every wall that shows
    cope: tuple                       # along its top
    cut: tuple                        # the rock over it
    pillar: tuple                     # what stands alone in a big room
    colours: dict                     # surface -> its colour here
    over: tuple = ()                  # ((piece, surface, share of the tiles), ...) lying on the floor
    climbs: tuple = ()                # ((piece, surface, share of the walls), ...) growing on the walls
    hangs: tuple = ()                 # (what hangs on a wall, share of the tall walls)
    lies: tuple = ()                  # (what lies at the foot of a wall, share of the tiles there)
    memory: tuple = (0.55, 0.70, 1.02)     # the cold light in which you remember it
    air: float = 0.05                 # the last of the light, where no lamp reaches
    dust: float = 0.030
    water: float | None = None        # how high the water stands, or None
    embers: bool = False              # it glows from below
    post: dict = field(default_factory=dict)


REALMS = {r.key: r for r in (
    Realm("undercroft", "The Undercroft", "Pale stone, dressed by masons who meant it to last. Urns, empty bottles, cobwebs.", (1, 3),
          ("flags", "stone"), ("ashlar", "stone"), ("coping", "trim"), ("cut", "rock"), ("pillar", "trim"),
          {"stone": (206, 188, 160), "trim": (232, 218, 192), "rock": (150, 136, 128), "moss": (138, 150, 92), "earth": (204, 184, 152)},
          over=(("drifts", "earth", 0.10),), climbs=(("growth", "moss", 0.10),),
          hangs=(("lamp", 0.16), ("niche", 0.18)), lies=(("urns", 0.10), ("rubble", 0.09), ("bottles", 0.08), ("web", 0.09))),
    Realm("hollow", "The Hollow", "The Warden's own halls: soot-black brick, iron and old red cloth, and the bones of whoever came before.", (4, 5),
          ("basket", "clay"), ("brickwork", "clay2"), ("coping", "trim"), ("cut", "rock"), ("pillar_square", "trim"),
          {"clay": (178, 132, 112), "clay2": (184, 112, 92), "trim": (168, 162, 168), "rock": (140, 116, 114), "stone": (168, 162, 168), "cloth": (190, 36, 38)},
          hangs=(("banner", 0.24), ("chains", 0.18), ("lamp", 0.12)), lies=(("bones", 0.15), ("rubble", 0.07), ("cage", 0.05)),
          memory=(0.62, 0.66, 0.98), air=0.045),
    Realm("sunken", "The Sunken Halls", "Green stone under a hand of black water that gives every light back.", (6, 8),
          ("sunk", "stone"), ("ashlar", "stone"), ("coping", "trim"), ("cut", "rock"), ("pillar", "stone"),
          {"stone": (134, 162, 172), "trim": (166, 196, 198), "rock": (104, 128, 138), "moss": (98, 156, 98)},
          climbs=(("growth_thick", "moss", 0.55),), hangs=(("lamp", 0.12), ("spout", 0.16)), lies=(("reeds", 0.16), ("shells", 0.08), ("urns", 0.05)),
          memory=(0.44, 0.76, 1.00), air=0.05, dust=0.042, water=-0.012),
    Realm("ember", "The Ember Deep", "No stair-builder came this far. Black rock, split, and the fire it never lost still lying under it.", (9, 10),
          ("crust", "basalt"), ("organ", "basalt"), ("none", "basalt"), ("spires", "basalt"), ("stand", "basalt"),
          {"basalt": (146, 134, 144), "rock": (120, 110, 120), "stone": (170, 160, 166), "trim": (170, 160, 166)},
          hangs=(("lamp", 0.10),), lies=(("cinders", 0.16), ("needles", 0.14)),
          memory=(0.66, 0.68, 0.98), air=0.04, dust=0.036, embers=True),
)}


def realm_for(depth: int) -> Realm:
    """The realm a floor is in."""
    for r in REALMS.values():
        if r.floors[0] <= depth <= r.floors[1]:
            return r
    return REALMS["ember"]


def lin(rgb, k: float = 1.0) -> np.ndarray:
    """A colour as light."""
    return np.array([srgb_to_linear(c) for c in rgb[:3]], F32) * k


# ---------------------------------------------------------------------------- places
def at(x: float, y: float, up: float = 0.0) -> tuple:
    """The middle of a tile (or anywhere on the way from one to the next)."""
    return ((x + 0.5) * TILE, up, (y + 0.5) * TILE)


# ---------------------------------------------------------------------------- the eye
FOV = 24.0
TILT = math.radians(57.0)      # how steeply it looks down
WIDE = (17.0, 27.0)            # tiles from side to side of a 16:9 picture: the fewest and the most


def width(radius: float) -> float:
    """How many tiles a 16:9 picture is wide. It is always as tall as the light reaches, so it draws in as the oil runs out."""
    return min(WIDE[1], max(WIDE[0], 2.0 * (radius + 0.5) * math.sin(TILT) * 16 / 9))


def camera(x: float, y: float, aspect: float, wide: float = 24.0, lift: float = -0.8, tilt: float = TILT) -> Camera:
    """Looking down at a place in the game's tiles. ``wide`` is what a 16:9 picture shows from side to side (``width``): any other
    is as tall as that, but never narrower than 14 tiles. ``lift`` puts the place that many tiles below the middle: a little above
    it, because what is nearer to you takes up more of the picture."""
    half = math.tan(math.radians(FOV / 2))
    far = max(wide * TILE / 2 / (half * 16 / 9), 14.0 * TILE / 2 / (half * aspect))
    cx, _y, cz = at(x, y - lift)
    return Camera(position=(cx, math.sin(tilt) * far, cz + math.cos(tilt) * far), target=(cx, 0.0, cz), fov=FOV, near=max(1.0, far - 32.0), far=far + 60.0)


def aim(cam: Camera, aspect: float, u: float, v: float, up: float = 0.0) -> tuple:
    """Where on the floor (in tiles, middles at whole numbers) a spot of the picture lies. ``u, v`` run 0 to 1 from the top left."""
    inv = np.linalg.inv((cam.projection(aspect) @ cam.view()).astype(np.float64))
    p = np.array([[u * 2 - 1, 1 - v * 2, z, 1.0] for z in (-1.0, 1.0)]) @ inv.T
    a, b = p[:, :3] / p[:, 3:]
    k = (up - a[1]) / (b[1] - a[1])
    q = a + (b - a) * k
    return float(q[0] / TILE - 0.5), float(q[2] / TILE - 0.5)


def on_screen(cam: Camera, aspect: float, x: float, y: float, up: float = 0.0) -> tuple:
    """Where in the picture a place in tiles is, 0 to 1 from the top left."""
    p = cam.projection(aspect) @ cam.view() @ np.array([*at(x, y, up), 1.0], np.float64)
    return float(p[0] / p[3] * 0.5 + 0.5), float(0.5 - p[1] / p[3] * 0.5)


def in_view(cam: Camera, aspect: float, x: float, y: float) -> tuple:
    """How many tiles to the sides and how many up and down the picture shows, from a place in it, with one more for whatever
    stands there."""
    spots = [aim(cam, aspect, u, v) for u in (0.0, 1.0) for v in (0.0, 1.0)]
    return max(abs(q[0] - x) for q in spots) + 1.0, max(abs(q[1] - y) for q in spots) + 1.0


# ---------------------------------------------------------------------------- the light
FLAME = (255, 200, 142)
DAWN = (255, 236, 206)
POST = dict(bloom=0.11, threshold=1.0, vignette=0.42, contrast=1.05, exposure=1.32)


def dark(ctx):
    """What little comes from everywhere: cold from above, and nothing from below."""
    d = environment.equirect_dirs(64, 32).reshape(32, 64, 3)
    up = np.clip(d[..., 1] * 0.5 + 0.5, 0, 1)[..., None]
    img = np.array([0.55, 0.50, 0.62], F32) * (1 - up) + np.array([0.62, 0.95, 1.55], F32) * up
    env = environment.Environment.from_hdr(ctx, img.astype(F32), sun=(0, 1, 0), sun_intensity=0.0, samples=16)
    env.sun_color = (0.0, 0.0, 0.0)
    env.background = ctx.texture((1, 1), 4, b"\x00\x00\x00\xff")
    return env


def set_realm(env, r, frame, realm: Realm) -> None:
    env.intensity = realm.air
    r.dust = realm.dust
    r.reflection_plane = realm.water
    frame.post.update(**{**POST, **realm.post})


def reach(radius: float) -> float:
    """Metres the lantern's light goes, when the game sees ``radius`` tiles: to the far side of the last of them."""
    return (radius + 0.75) * TILE


def lantern(flame, radius: float, glow: float = 1.0) -> list:
    """The lantern's light, its flame at ``flame``: the lamp, and the little of it that the stones give back all round."""
    far = reach(radius)
    k = (0.45 + 0.55 * min(1.0, radius / 8.6)) * glow
    return [PointLight(flame, FLAME, 150.0 * k, far, soft=2.6, shadows=True, size=0.05, haze=0.022, seen=True),
            PointLight((flame[0], flame[1] + 0.5, flame[2]), FLAME, 10.0 * k, far * 0.7, soft=3.0, haze=0.0, seen=True)]


def way_light(x: float, y: float, kind: str, power: float = 1.0) -> PointLight:
    """What shows you a way: ``down`` is the glow out of a stairwell, ``out`` the day over the last stairs, ``back`` a paler
    one over the stairs that lead back up from a boss."""
    if kind == "down":
        return PointLight(at(x, y + 0.12, -0.75), (255, 128, 44), 7.5 * power, 3.2, soft=0.35, haze=0.35, seen=True)
    colour, k = (DAWN, 34.0) if kind == "out" else ((176, 206, 255), 13.0)
    return PointLight(at(x, y, 3.0), colour, k * power, 6.5, soft=1.0, haze=0.05, seen=True)
