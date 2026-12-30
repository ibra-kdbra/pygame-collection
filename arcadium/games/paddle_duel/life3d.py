"""What goes on in the four rooms while two people play, and who comes by.

Whatever is heard now and then can be seen as well, on the side it is heard from: a bird that lands on a bar of the winter garden,
a bee on her round, the sprinkler on the lawn; a log that settles, a clockwork mouse, and the clock over the fire; an airship that
passes far below the midnight room's windows, a piano that plays by itself, the last train between the roofs; a gull on the
balustrade, a bell buoy, and the evening boat with all its lights on. The cat sees them too.

And some of it never stops: the fire flickers, tea steams, palms move a little, cars go by down in the street, and so do the sea
and what sails on it.

``Life`` says what is going on and for how long; it has random numbers of its own and knows nothing of the graphics card. ``furnish``
gives a room the pieces for it, ``draw`` puts them where they are. With reduced motion nobody comes by and nothing moves.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from ...core.tween import clamp, out_cubic
from ...engine import fx3d, mesh
from ...engine import math3d as m3
from ...engine.material import Material
from . import sound
from .art3d import FLOOR, UP

F32 = np.float32
TAU = math.tau
WALL = -2.30                                         # where the far wall stands (as in ``rooms3d``)
# how long each can be seen, in seconds
LASTS = {"pd_bird": 3.8, "pd_bee": 3.7, "pd_sprinkler": 4.1, "pd_purr": 4.4, "pd_log": 2.4, "pd_mouse": 1.9, "pd_chime": 3.0,
         "pd_airship": 7.0, "pd_piano": 3.2, "pd_train": 5.6, "pd_gull": 4.3, "pd_buoy": 4.4, "pd_steamer": 13.0}
WATCHED = ("pd_bird", "pd_gull", "pd_bee", "pd_mouse", "pd_log", "pd_piano", "pd_airship")          # what a cat cares about
WIND = (0.55, 0.20)                                  # how the air moves among the palms (x, z)
SONG = (0.0, 0.14, 0.32, 0.44, 0.95, 1.08)           # when either opens its beak, as it is heard
CRY = (0.0, 0.42, 0.74, 1.04, 1.34)
BAR = FLOOR + 0.811                                  # the top of the bar in the winter garden's windows
POST = (1.6, FLOOR + 0.85, WALL + 0.12)              # and of the posts of the terrace either side of the middle one
SPRINKLER = (-0.66, FLOOR - 0.35, WALL - 1.02)
DROPS, SQUIRT = 260, 0.46                            # drops of water in the air, and seconds each is there
MOUSE, HEARTH = 0.43, (0.70, 0.045)                  # how far from the wall the clockwork mouse runs; how far the hearthstone goes to either side, and how high it is
CLOCK = (0.0, FLOOR + 0.725, WALL + 0.262)
STROKES = tuple(0.42 * k for k in range(4))
FIRE = (0.0, FLOOR + 0.06, WALL)
TONGUES = ((-0.10, 0.12, 0.2, 0.34, 0.36), (0.11, 0.16, -0.25, 0.32, 0.42), (0.01, 0.20, 0.05, 0.42, 0.30))          # x, z, turn, wide, high
LYING = ((0.150, 0.145, 0.42, 0.06), (0.138, 0.165, 0.30, -0.05), (0.128, 0.120, 0.12, 0.08))                         # how the top log can lie: y, z, turn, tilt
KEYS = 45                                            # white keys of the piano, from a low C; then what it plays, as ``sound`` has it: (when, which key, for how long)
TUNE = ((0.0, 27, 0.3), (0.0, 18, 1.1), (0.26, 29, 0.3), (0.52, 30, 0.3), (0.78, 32, 0.5), (0.78, 20, 1.2), (1.30, 30, 0.9), (1.30, 22, 1.0))
CARS, STREET = 48, (-7.5, -91.4)                     # how many of them are down in the street the window looks along, and where that is: x, y
SKY, RAILS = (-18.6, -31.0), (-58.0, -93.5)          # the airship's way and the train's: height, and how far away
SEA = -26.0
BIG = 0.66                                           # the evening boat, against the size it is built in
BUOY, LANE = (9.5, -44.3), -45.0                     # the bell buoy (x, z), and how far out the evening boat goes by
BOATS = ((-15.0, -45.5, 0.31), (4.0, -45.6, 0.27), (18.0, -45.4, 0.35))          # x, z, size


def edge(aspect: float) -> float:
    """How far from the middle of the far wall the picture ends, and a bit more."""
    return 1.20 * aspect + 0.85


def heading(dx: float, dz: float) -> float:
    """Turns something that looks along +x that way."""
    return math.atan2(-dz, dx)


def flutter(time: float, seed: float = 0.0) -> float:
    """Something that is never quite still: about -1 to 1."""
    return 0.5 * math.sin(11.0 * time + seed) + 0.3 * math.sin(17.3 * time + 2.1 * seed) + 0.2 * math.sin(5.1 * time + 0.7 * seed)


# ---------------------------------------------------------------------------- what is going on
@dataclass
class Visit:
    what: str
    pan: float                                       # from which side it is heard (-1: left, 1: right)
    t: float = 0.0                                   # seconds since it began

    @property
    def side(self) -> float:
        return -1.0 if self.pan < 0 else 1.0


class Life:
    """What goes on in one room, apart from the match."""

    def __init__(self, seed: int = 31):
        self.rng = np.random.default_rng(seed)
        self.time = 0.0
        self.now: list[Visit] = []
        self.edge = edge(16 / 9)
        self.logs = 0                                # how often the fire's top log has settled
        self.sparks = fx3d.Pool(90, gravity=-0.7, drag=1.3)
        self._ember = 0.0

    def heard(self, what: str, pan: float) -> None:
        """This has just begun, over there."""
        if what not in LASTS:
            return
        self.now = [*(v for v in self.now if v.what != what), Visit(what, pan)]
        if what == "pd_log":
            self.logs += 1
            n = 40
            rng = self.rng
            self._rise(n, 0.16, rng.uniform(0.5, 1.7, n), rng.uniform(0.5, 1.5, n))

    def _rise(self, n: int, wide: float, up, life) -> None:
        """Sparks, up from the fire."""
        rng = self.rng
        light = np.stack([rng.uniform(4.0, 9.0, n), rng.uniform(1.0, 2.6, n), rng.uniform(0.1, 0.4, n), np.ones(n)], axis=1)
        at = np.array(FIRE) + np.stack([rng.uniform(-wide, wide, n), rng.uniform(0.05, 0.25, n), rng.uniform(0.10, 0.24, n)], axis=1)
        self.sparks.spawn(at, np.stack([rng.uniform(-0.3, 0.3, n), up, rng.uniform(0.0, 0.35, n)], axis=1), life, rng.uniform(0.0022, 0.0042, n), light)

    def update(self, place: str, dt: float, calm: bool = False) -> None:
        if calm:
            self.time, self.now = 0.0, []
            self.sparks.clear()
            return
        self.time += dt
        for v in self.now:
            v.t += dt
        self.now = [v for v in self.now if v.t < LASTS[v.what]]
        if place == "salon":                         # a spark by itself, now and then
            self._ember -= dt
            if self._ember <= 0.0:
                self._ember = float(self.rng.uniform(0.2, 1.1))
                self._rise(1, 0.12, self.rng.uniform(0.5, 1.1, 1), self.rng.uniform(0.6, 1.4, 1))
            self.sparks.update(dt)

    def of(self, what: str) -> Visit | None:
        return next((v for v in self.now if v.what == what), None)

    @property
    def flare(self) -> float:
        """How much brighter the fire burns because a log has just settled (0-1)."""
        v = self.of("pd_log")
        return 0.0 if v is None else min(1.0, v.t / 0.12) * math.exp(-1.9 * v.t)

    def where(self, v: Visit) -> tuple:
        """The place of somebody who has come by, as the picture shows it."""
        if v.what in ("pd_bird", "pd_gull"):
            return tuple(perched(v)[0])
        if v.what == "pd_bee":
            return tuple(bee(v, self.edge)[0])
        if v.what == "pd_mouse":
            return tuple(mouse(v)[0])
        if v.what == "pd_airship":
            return tuple(airship(v, self.edge)[0])
        if v.what == "pd_train":
            return train(v, self.edge)[0]
        if v.what == "pd_steamer":
            return tuple(steamer(v, self.edge)[0])
        return {"pd_log": (0.0, FLOOR + 0.2, WALL + 0.2), "pd_chime": CLOCK, "pd_sprinkler": SPRINKLER, "pd_buoy": (BUOY[0], SEA, BUOY[1]), "pd_piano": (-0.95, FLOOR + 0.73, -1.35)}.get(v.what, (0.0, 0.0, 0.0))

    @property
    def visitor(self) -> tuple | None:
        """What the cat would rather look at than at the ball."""
        for v in reversed(self.now):
            if v.what in WATCHED and v.t < LASTS[v.what] - 0.3:
                return self.where(v)
        return None


# ---------------------------------------------------------------------------- where everybody is
def perched(v: Visit) -> tuple:
    """A bird that comes, sits there for a while and goes: (where its feet are, which way it looks, how its wings are: up (radians)
    or None when they are folded, how far open its beak is)."""
    gull = v.what == "pd_gull"
    lead = sound.LEAD[v.what]
    seat = np.array((POST[0] * v.side, POST[1], POST[2]) if gull else (v.pan * 2.3, BAR, WALL - 0.02))
    leave = LASTS[v.what] - (1.0 if gull else 0.9)
    if v.t < lead:                                   # from outside, down to where it means to sit
        k = out_cubic(v.t / lead)
        from_ = seat + (v.side * (2.6 if gull else 1.3), 0.9, -3.2 if gull else -2.4)
        at = from_ + (seat - from_) * k + (0.0, 0.10 * math.sin(math.pi * k), 0.0)
        return at, heading(-v.side, 0.9 * (1 - k) + 0.1), 0.75 * math.sin(v.t * (26.0 if gull else 62.0)) + 0.25, 0.0
    if v.t < leave:
        t = v.t - lead
        turned = 1.0 if t > 0.9 else 0.0             # (it hops round once)
        hop = 0.03 * math.sin(math.pi * clamp((t - 0.9) / 0.14)) if 0.9 < t < 1.04 else 0.0
        beak = max((math.sin(math.pi * clamp((t - s) / (0.30 if gull else 0.12))) for s in (CRY if gull else SONG)), default=0.0)
        look = heading(-v.side, 1.4) if not turned else heading(v.side * 0.5, 1.4)
        return seat + (0.0, hop, 0.0), look, None, beak
    k = clamp((v.t - leave) / (LASTS[v.what] - leave))
    to = np.array((-v.side * (3.2 if gull else 1.8), 1.0 if gull else 1.3, -2.6))
    return seat + to * k ** 1.5 + (0.0, 0.10 * math.sin(math.pi * k), 0.0), heading(to[0], to[2]), 0.85 * math.sin(v.t * (24.0 if gull else 62.0)) + 0.15, 0.0


def bee(v: Visit, far: float) -> tuple:
    """In over the palms from one side and out on the other, by way of everything that smells nice: (where, which way)."""
    def at(t: float) -> np.ndarray:
        k = t / LASTS["pd_bee"]
        return np.array((v.side * (far - 2 * far * k) + 0.42 * math.sin(TAU * 1.9 * k), 0.06 + 0.09 * math.sin(TAU * 2.6 * k + 1.0) + 0.012 * math.sin(t * 23), -1.42 + 0.30 * math.cos(TAU * 1.9 * k)))

    now, then = at(v.t), at(v.t + 0.02)
    return now, heading(then[0] - now[0], then[2] - now[2])


def mouse(v: Visit) -> tuple:
    """Out from behind a chair and up on the hearthstone, a stop to listen, and back again as fast as it can: (where, which way, how fast)."""
    t, s = v.t, v.side
    home, stop = 1.15, 0.57
    if t < 0.62:
        k = t / 0.62
        x, fast, way = home + (stop - home) * (1 - (1 - k) ** 1.5), 1.0, heading(-s, 0.15)
    elif t < 0.95:                                   # (it looks one way, and then the other)
        k = clamp((t - 0.75) / 0.20)
        x, fast, way = stop, 0.0, heading(-s, 0.15) - s * math.pi * k * k * (3 - 2 * k)
    else:
        x, fast, way = stop + 1.05 * (t - 0.95), 1.0, heading(s, 0.1)
    up = HEARTH[1] * clamp((HEARTH[0] + 0.07 - x) / 0.09)
    return np.array((s * x, FLOOR + 0.002 + up, WALL + MOUSE + 0.010 * math.sin(t * 19) * fast)), way, fast


def airship(v: Visit, far: float) -> tuple:
    k = v.t / LASTS["pd_airship"]
    x = 39.0 * 0.155 * far + 5.4                     # (out of the picture on either side)
    return np.array((v.side * x * (1 - 2 * k), SKY[0] + 0.25 * math.sin(v.t * 0.9), SKY[1] + 1.2 * k)), heading(-v.side, 0.0) + 0.05 * v.side


def train(v: Visit, far: float) -> tuple:
    """Where its middle is, and which way it goes."""
    k = v.t / LASTS["pd_train"]
    x = 118.0 * 0.155 * far + 26.0
    return (v.side * x * (1 - 2 * k), RAILS[0], RAILS[1]), -v.side


def steamer(v: Visit, far: float) -> tuple:
    k = v.t / LASTS["pd_steamer"]
    x = 56.0 * 0.155 * far + 4.5
    return np.array((v.side * x * (1 - 2 * k), SEA + 0.03 * math.sin(v.t * 1.3), LANE)), heading(-v.side, 0.0)


# ---------------------------------------------------------------------------- the pieces
class Paints:
    """Small things of many colours in one piece: every part of them takes its colour from its own spot of a strip."""

    def __init__(self):
        self.colours: list = []

    def __call__(self, data, rgb, glow=(0, 0, 0)) -> mesh.MeshData:
        key = (tuple(rgb), tuple(glow))
        if key not in self.colours:
            self.colours.append(key)
        uvs = np.full((len(data.positions), 2), 0.5, F32)
        uvs[:, 0] = self.colours.index(key)
        return mesh.MeshData(data.positions, data.normals, uvs, data.indices)

    def material(self, room, name: str, shapes, **kw) -> tuple:
        """The shapes, and what they are made of. (Only now is it known how many colours there are.)"""
        n = len(self.colours)
        for data in shapes:
            data.uvs[:, 0] = (data.uvs[:, 0] + 0.5) / n
        strips = [np.array([[(*pair[i], 255) for pair in self.colours]], np.uint8) for i in (0, 1)]
        plain, light = (room.tex(s, repeat=False, mipmaps=False) for s in strips)
        return shapes, Material(name, **{"base_color_tex": plain, "emissive": (255, 255, 255), "emissive_tex": light, "roughness": 0.6, "casts_shadow": False, **kw})


def ball(r, at, size=(1, 1, 1), seg: int = 14, rings: int = 9) -> mesh.MeshData:
    return mesh.sphere(r, seg, rings).transformed(m3.translate(*at) @ m3.scale(*size))


def _bird(paint: Paints, gull: bool) -> tuple:
    """Looking along +x, its feet at the origin: its body, one wing (towards +z), and its lower beak."""
    if gull:
        white, grey, dark, bill, leg = (246, 244, 238), (150, 160, 174), (30, 32, 36), (240, 176, 40), (232, 150, 60)
        body = [paint(ball(0.060, (0, 0.105, 0), (1.75, 0.92, 0.92)), white), paint(ball(0.058, (-0.012, 0.118, 0), (1.7, 0.80, 0.96)), grey), paint(ball(0.036, (0.092, 0.175, 0), (1.15, 1.0, 0.95)), white),
                paint(ball(0.030, (0.070, 0.145, 0), (1.0, 1.4, 0.9)), white), paint(mesh.tube([(0, 0.011, 0.011), (0.036, 0.007, 0.007), (0.046, 0.001, 0.001)], 8).transformed(m3.translate(0.126, 0.174, 0) @ m3.rotate_z(-math.pi / 2)), bill),
                paint(mesh.box(0.090, 0.010, 0.050).transformed(m3.translate(-0.135, 0.108, 0) @ m3.rotate_z(-0.12)), dark)]
        body += [paint(ball(0.0055, (0.110, 0.184, s * 0.029)), dark) for s in (-1, 1)] + [paint(mesh.box(0.007, 0.060, 0.007).transformed(m3.translate(0.004, 0.030, s * 0.022)), leg) for s in (-1, 1)]
        wing = [paint(mesh.sphere(1.0, 16, 8).transformed(m3.translate(-0.005, 0, 0.130) @ m3.scale(0.052, 0.006, 0.135)), grey), paint(mesh.sphere(1.0, 12, 6).transformed(m3.translate(-0.022, 0, 0.275) @ m3.rotate_y(-0.35) @ m3.scale(0.026, 0.005, 0.070)), dark)]
        low = paint(mesh.box(0.036, 0.004, 0.010).transformed(m3.translate(0.018, 0, 0)), bill)
        return mesh.merge(body), mesh.merge(wing), low
    yellow, blue, white, dark = (248, 210, 60), (52, 116, 206), (250, 250, 246), (24, 26, 32)
    body = [paint(ball(0.044, (0, 0.058, 0), (1.25, 1.0, 0.95)), yellow), paint(ball(0.043, (-0.008, 0.066, 0), (1.25, 0.84, 0.98)), blue), paint(ball(0.032, (0.046, 0.102, 0)), white), paint(ball(0.0325, (0.044, 0.110, 0), (1.0, 0.72, 1.0)), blue),
            paint(mesh.tube([(0, 0.006, 0.006), (0.018, 0.001, 0.001)], 8).transformed(m3.translate(0.074, 0.100, 0) @ m3.rotate_z(-math.pi / 2)), dark), paint(mesh.box(0.072, 0.007, 0.026).transformed(m3.translate(-0.078, 0.062, 0) @ m3.rotate_z(-0.35)), blue)]
    body += [paint(mesh.box(0.030, 0.007, 0.004).transformed(m3.translate(0.062, 0.103, s * 0.0285) @ m3.rotate_y(s * 0.35)), dark) for s in (-1, 1)]
    body += [paint(mesh.box(0.004, 0.026, 0.004).transformed(m3.translate(0.006, 0.012, s * 0.014)), dark) for s in (-1, 1)]
    wing = paint(mesh.sphere(1.0, 14, 8).transformed(m3.translate(-0.006, 0, 0.056) @ m3.scale(0.034, 0.005, 0.060)), blue)
    return mesh.merge(body), wing, paint(mesh.box(0.015, 0.003, 0.006).transformed(m3.translate(0.0075, 0, 0)), dark)


ROOTS = {False: ((0.004, 0.078), (0.076, 0.098)), True: ((0.010, 0.142), (0.126, 0.168))}          # where a small bird's and a gull's wing and beak are: (x, y) each


def _garden(room) -> None:
    paint = Paints()
    body, wing, low = _bird(paint, False)
    black, gold, fur = (30, 24, 18), (250, 190, 40), (250, 236, 206)
    bumble = mesh.merge([paint(ball(0.0135, (0.024, 0.0, 0)), black)] + [paint(ball(0.0185 - 0.0022 * abs(i - 1.2), (0.010 - 0.0125 * i, 0.0, 0), (0.62, 1, 1)), c) for i, c in enumerate((gold, black, gold, fur))])
    head = mesh.merge([paint(mesh.cylinder(0.030, 0.030, 16).transformed(m3.translate(0, 0.015, 0)), (60, 66, 70)), paint(mesh.cylinder(0.010, 0.16, 10).transformed(m3.translate(0, 0.09, 0)), (190, 160, 90)),
                       paint(mesh.box(0.09, 0.022, 0.022).transformed(m3.translate(0.03, 0.175, 0)), (190, 160, 90))])
    shapes, stuff = paint.material(room, "visitors", [body, wing, low, bumble, head])
    for name, data in zip(("bird", "bird's wing", "bird's beak", "bee", "sprinkler"), shapes, strict=True):
        room.loose(name, data, stuff)
    room.loose("bee's wing", mesh.sphere(1.0, 12, 8), Material("bee's wings", base_color=(236, 244, 255), alpha=0.42, alpha_mode="blend", roughness=0.2, casts_shadow=False))
    room.loose("drop", mesh.box(), Material("drops", base_color=(236, 246, 255), roughness=0.1, emissive=(214, 236, 255), emissive_strength=0.7, casts_shadow=False))
    _steam(room)


def _steam(room) -> None:
    soft = fx3d.soft_disc(room.ctx, later=True) if room.ctx is not None else None
    if soft is not None:
        room.kept.append(soft)
    room.loose("steam", mesh.MeshData([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [(0, 0, 1)] * 4, [(0, 1), (1, 1), (1, 0), (0, 0)], [0, 1, 2, 0, 2, 3]),
               Material("steam", base_color=(255, 255, 255), base_color_tex=soft, alpha_mode="blend", roughness=1.0, emissive=(255, 255, 255), emissive_strength=0.12, double_sided=True, casts_shadow=False))


def clock_face(px: int = 192) -> np.ndarray:
    """Ivory, twelve strokes, and a hand that says it is after eight."""
    y, x = (np.mgrid[0:px, 0:px].astype(F32) + 0.5) / px * 2 - 1
    r, a = np.hypot(x, y), np.arctan2(x, -y)
    near = np.abs(((a / TAU * 12 + 0.5) % 1.0) - 0.5) * TAU / 12 * r
    ink = ((near < 0.022) & (r > 0.70) & (r < 0.92)) | (np.abs(r - 0.96) < 0.02)
    way = math.radians(248.0)
    along, across = x * math.sin(way) - y * math.cos(way), np.abs(x * math.cos(way) + y * math.sin(way))
    ink = ink | ((along > -0.1) & (along < 0.48) & (across < 0.05))
    out = np.zeros((px, px, 4), np.uint8)
    out[..., :3] = np.where(ink[..., None], (24, 18, 14), (255, 236, 196))
    out[..., 3] = 255
    return out


def _salon(room) -> None:
    paint = Paints()
    grey, pink, brass, eye = (118, 112, 116), (232, 150, 146), (240, 190, 96), (20, 16, 16)
    parts = [paint(ball(0.030, (0, 0.024, 0), (1.35, 0.86, 0.84)), grey), paint(ball(0.018, (0.040, 0.020, 0), (1.35, 0.85, 0.85)), grey), paint(ball(0.0045, (0.064, 0.020, 0)), pink),
             paint(mesh.sweep([(-0.036, 0.014, 0), (-0.062, 0.010, 0.010), (-0.088, 0.014, -0.006), (-0.108, 0.010, 0.006)], (0.0040, 0.0032, 0.0024, 0.0010), 6), pink)]
    for s in (-1, 1):
        parts += [paint(ball(0.012, (0.028, 0.042, s * 0.017), (0.45, 1, 1)), pink), paint(ball(0.0036, (0.050, 0.028, s * 0.011)), eye), paint(mesh.cylinder(0.010, 0.006, 12).transformed(m3.translate(0.0, 0.010, s * 0.026) @ m3.rotate_x(math.pi / 2)), brass)]
    parts += [paint(mesh.cylinder(0.003, 0.026, 8).transformed(m3.translate(-0.008, 0.058, 0)), brass), *(paint(mesh.torus(0.010, 0.003, 14, 6).transformed(m3.translate(-0.008 + s * 0.010, 0.078, 0) @ m3.rotate_x(math.pi / 2)), brass) for s in (-1, 1))]
    hand = paint(mesh.box(0.006, 0.050, 0.003).transformed(m3.translate(0, 0.019, 0)), eye)
    bob = mesh.merge([paint(mesh.box(0.004, 0.098, 0.003).transformed(m3.translate(0, -0.049, 0)), brass), paint(mesh.cylinder(0.019, 0.006, 20).transformed(m3.translate(0, -0.104, 0) @ m3.rotate_x(math.pi / 2)), brass)])
    shapes, stuff = paint.material(room, "clockwork", [mesh.merge(parts), hand, bob], roughness=0.35)
    for name, data in zip(("mouse", "hand", "pendulum"), shapes, strict=True):
        room.loose(name, data, stuff)
    x, y, z = CLOCK
    a = np.linspace(0, TAU, 41)[:-1]
    disc = mesh.MeshData([(0, 0, 0), *((math.cos(t), math.sin(t), 0) for t in a)], [(0, 0, 1)] * 41, [(0.5, 0.5), *((0.5 + 0.5 * math.cos(t), 0.5 - 0.5 * math.sin(t)) for t in a)], [k for i in range(40) for k in (0, 1 + i, 1 + (i + 1) % 40)])
    ivory = room.tex(clock_face(), repeat=False)
    room.loose("face", disc.transformed(m3.translate(x, y, z) @ m3.scale(0.058)), Material("clock", base_color_tex=ivory, roughness=0.4, emissive=(255, 255, 255), emissive_tex=ivory, emissive_strength=0.55, casts_shadow=False))
    rays = [mesh.box(0.010 if i % 2 else 0.006, 0.040 if i % 2 else 0.026, 0.006).transformed(m3.translate(x, y, z - 0.014) @ m3.rotate_z(i * TAU / 24) @ m3.translate(0, 0.088 if i % 2 else 0.080, 0)) for i in range(24)]
    room.put(mesh.merge([mesh.torus(0.062, 0.007, 40, 8).transformed(m3.translate(x, y, z - 0.004) @ m3.rotate_x(math.pi / 2)), mesh.cylinder(0.062, 0.075, 40).transformed(m3.translate(x, y, z - 0.042) @ m3.rotate_x(math.pi / 2)), *rays]), room.brass)


def _midnight(room) -> None:
    paint = Paints()
    hull, rib, stripe, dark, lamp, red = (92, 100, 136), (64, 70, 102), (150, 34, 52), (40, 42, 60), (255, 206, 130), (255, 60, 50)
    along = np.linspace(-1.0, 1.0, 25)

    def wide(x):
        """How thick it is there: a long egg, blunter at the bow."""
        return 1.36 * np.sqrt(np.maximum(1.0 - np.abs((x - 0.5) / np.where(np.asarray(x) > 0.5, 4.0, 5.1)) ** 2.3, 0.0))

    def band(x: float, w: float, off: float):
        return mesh.tube([(x - w, wide(x - w) + off, wide(x - w) + off), (x + w, wide(x + w) + off, wide(x + w) + off)], 32, caps=False).transformed(m3.rotate_z(-math.pi / 2))

    skin = mesh.tube([(x, max(0.03, wide(x)), max(0.03, wide(x))) for x in np.sin(along * math.pi / 2) * 4.55 - 0.05], 32).transformed(m3.rotate_z(-math.pi / 2))
    ship = [paint(skin, hull), paint(band(-1.9, 0.16, 0.012), stripe), *(paint(band(x, 0.025, 0.010), rib) for x in (-3.3, -2.6, -1.1, -0.3, 0.5, 1.3, 2.1, 2.9, 3.6))]
    ship += [paint(mesh.box(1.1, 0.06, 1.0).transformed(m3.translate(-3.9, 0, 0) @ m3.rotate_x(k * math.pi / 2) @ m3.translate(0, 0, 0.75)), stripe) for k in range(4)]
    ship.append(paint(mesh.rounded_box(2.6, 0.42, 0.56, 0.1, 2).transformed(m3.translate(0.7, -1.46, 0)), dark))
    ship += [paint(mesh.box(0.16, 0.14, 0.58).transformed(m3.translate(-0.25 + i * 0.27, -1.43, 0)), lamp, lamp) for i in range(8)]
    ship += [paint(ball(0.045, (x, float(wide(x)) * math.sin(b), float(wide(x)) * math.cos(b)), seg=6, rings=4), lamp, lamp) for x in np.linspace(-3.4, 3.4, 15) for b in (0.45, math.pi - 0.45)]
    ship += [paint(ball(0.12, (-4.4, 0, 0), seg=8, rings=6), red, red)]
    car = [paint(mesh.box(4.3, 1.7, 1.5), dark), *(paint(mesh.box(0.55, 0.62, 1.56).transformed(m3.translate(-1.68 + 0.84 * i, 0.22, 0)), lamp, lamp) for i in range(5)), paint(mesh.box(4.0, 0.12, 0.5).transformed(m3.translate(0, 0.88, 0)), rib),
           paint(mesh.box(4.34, 0.10, 1.54).transformed(m3.translate(0, -0.32, 0)), stripe)]
    shapes, stuff = paint.material(room, "far below", [mesh.merge(ship), mesh.merge(car)], emissive_strength=2.2)
    for name, data in zip(("airship", "carriage"), shapes, strict=True):
        room.loose(name, data, stuff)


def _terrace(room) -> None:
    paint = Paints()
    body, wing, low = _bird(paint, True)
    white, black, red, lamp, wood, green = (240, 234, 222), (34, 36, 46), (196, 44, 38), (255, 214, 140), (150, 96, 56), (60, 255, 150)
    rows = [[(x * k, y, z * w) for x, z in ((3.5, 0.0), (2.6, 0.42), (-2.6, 0.48), (-3.3, 0.22), (-3.3, -0.22), (-2.6, -0.48), (2.6, -0.42))] for y, k, w in ((-0.15, 0.94, 0.8), (0.55, 1.0, 1.0))]
    ship = [paint(mesh.loft(rows), black), paint(mesh.box(6.4, 0.10, 0.86).transformed(m3.translate(-0.2, 0.57, 0)), red), paint(mesh.rounded_box(4.4, 0.42, 0.70, 0.05, 1).transformed(m3.translate(-0.4, 0.82, 0)), white),
            paint(mesh.rounded_box(3.0, 0.34, 0.60, 0.05, 1).transformed(m3.translate(-0.2, 1.18, 0)), white), paint(mesh.cylinder(0.19, 0.85, 14).transformed(m3.translate(-0.6, 1.72, 0) @ m3.rotate_z(0.12)), red),
            paint(mesh.cylinder(0.195, 0.16, 14).transformed(m3.translate(-0.655, 2.08, 0) @ m3.rotate_z(0.12)), black), paint(mesh.box(0.05, 1.5, 0.05).transformed(m3.translate(2.4, 1.3, 0)), wood)]
    ship += [paint(mesh.box(0.17, 0.17, 0.74).transformed(m3.translate(-2.35 + 0.36 * i, 0.84, 0)), lamp, lamp) for i in range(12)] + [paint(mesh.box(0.17, 0.14, 0.64).transformed(m3.translate(-1.45 + 0.36 * i, 1.20, 0)), lamp, lamp) for i in range(8)]
    for i in range(15):                              # lights on a line from the bow over the mast to the stern
        k = i / 14
        ship.append(paint(ball(0.05, (3.3 - 6.4 * k, 0.75 + 1.35 * math.sin(math.pi * min(1.0, 0.12 + k * 0.95)) ** 0.7, 0), seg=6, rings=4), lamp, lamp))
    buoy = [paint(mesh.tube([(-0.25, 0.42, 0.42), (0.18, 0.56, 0.56), (0.34, 0.52, 0.52), (0.36, 0.0, 0.0)], 16), red), *(paint(mesh.sweep([(0.42 * math.cos(a), 0.3, 0.42 * math.sin(a)), (0.10 * math.cos(a), 1.55, 0.10 * math.sin(a))], 0.035, 6), black) for a in np.linspace(0, TAU, 5)[:-1]),
            paint(mesh.tube([(0.72, 0.20, 0.20), (0.80, 0.17, 0.17), (1.00, 0.10, 0.10), (1.04, 0.0, 0.0)], 14), (236, 190, 96))]
    shapes, stuff = paint.material(room, "at sea", [body, wing, low, mesh.merge(ship), mesh.merge(buoy), paint(ball(0.13, (0, 1.68, 0)), green, green)], emissive_strength=2.2)
    for name, data in zip(("gull", "gull's wing", "gull's beak", "steamer", "buoy", "buoy's lamp"), shapes, strict=True):
        room.loose(name, data, stuff)
    _steam(room)


FURNISH = {"garden": _garden, "salon": _salon, "midnight": _midnight, "terrace": _terrace}


def furnish(room) -> None:
    """Gives a room the pieces of all this. On any thread: nothing goes to the graphics card yet."""
    FURNISH[room.place](room)


# ---------------------------------------------------------------------------- into the picture
CARD = np.stack([(1.0, 0.0, 0.0), (0.0, math.cos(UP), -math.sin(UP)), (0.0, math.sin(UP), math.cos(UP))])          # right, up and back of the camera


def cards(at, size) -> np.ndarray:
    return fx3d.card_matrices(np.asarray(at, float), np.asarray(size, float), *CARD, np.zeros(3)).astype(F32)


def _put(r, room, name: str, m, tint=(1.0, 1.0, 1.0, 1.0)) -> None:
    r.draw(*room.free[name], m, tint)


def _many(r, room, name: str, ms, tints=None) -> None:
    r.draw_instanced(*room.free[name], np.asarray(ms, F32), None if tints is None else F32(tints))


def _draw_bird(r, room, v: Visit) -> None:
    gull = v.what == "pd_gull"
    name = "gull" if gull else "bird"
    at, way, flap, beak = perched(v)
    (wx, wy), (bx, by) = ROOTS[gull]
    m = m3.translate(*at) @ m3.rotate_y(way) @ m3.scale(1.0 if gull else 1.15)
    if flap is not None:
        m = m @ m3.rotate_z(0.12)
    _put(r, room, name, m)
    wings = []
    for s in (1, -1):
        if flap is None:                             # flat against its sides, and pointing back
            out = m3.translate(wx + (0.055 if gull else 0.022), wy - (0.020 if gull else 0.010), s * (0.051 if gull else 0.038)) @ m3.rotate_z(0.16) @ m3.rotate_x(s * 1.15) @ m3.rotate_y(-math.pi / 2) @ m3.scale(0.9, 1.0, 0.60 if gull else 0.86)
        else:
            out = m3.translate(wx, wy, s * (0.030 if gull else 0.024)) @ m3.rotate_y(0.0 if s > 0 else math.pi) @ m3.rotate_x(-flap)
        wings.append(m @ out)
    _many(r, room, f"{name}'s wing", np.stack(wings))
    if beak > 0.05:
        _put(r, room, f"{name}'s beak", m @ m3.translate(bx, by - 0.004, 0) @ m3.rotate_z(-0.7 * beak))


def draw(r, room, life: Life, bits, still: bool = False) -> None:
    """Everything that moves in this room, as it is just now."""
    {"garden": _in_garden, "salon": _in_salon, "midnight": _in_midnight, "terrace": _on_terrace}[room.place](r, room, life, bits, still)


def _puffs(r, room, spout, time: float, count: int, high: float, size: tuple, slow: float, alpha: float, blow=(0.0, 0.0)) -> None:
    """Steam or smoke that rises from a place and thins out."""
    u = (time * slow + np.arange(count) / count) % 1.0
    k = np.arange(count) * 2.4
    at = np.array(spout) + np.stack([blow[0] * u + 0.10 * high * np.sin(u * 5 + k) * u, high * u, blow[1] * u], axis=1)
    tints = np.ones((count, 4))
    tints[:, 3] = alpha * np.sin(np.pi * np.clip(u * 1.02, 0, 1)) ** 0.8
    _many(r, room, "steam", cards(at, size[0] + (size[1] - size[0]) * u), tints)


def _in_garden(r, room, life: Life, bits, still: bool) -> None:
    if not still:
        _puffs(r, room, (0.045, FLOOR + 0.60, -1.625), life.time, 5, 0.16, (0.012, 0.042), 0.33, 0.30)
    v = life.of("pd_bird")
    if v is not None:
        _draw_bird(r, room, v)
    v = life.of("pd_bee")
    if v is not None:
        at, way = bee(v, life.edge)
        m = m3.translate(*at) @ m3.rotate_y(way) @ m3.scale(1.15)
        _put(r, room, "bee", m)
        beat = math.sin(v.t * 170.0) * 0.5
        _many(r, room, "bee's wing", np.stack([m @ m3.translate(0.004, 0.017, s * 0.010) @ m3.rotate_x(-s * (0.35 + beat)) @ m3.translate(-0.006, 0, s * 0.022) @ m3.scale(0.013, 0.002, 0.024) for s in (-1, 1)]))
    v = life.of("pd_sprinkler")
    way = 0.0 if v is None else _sweep(np.array([v.t]))[0]
    _put(r, room, "sprinkler", m3.translate(*SPRINKLER) @ m3.rotate_y(way))
    if v is not None:
        ms, tints = drops(v.t)
        if len(ms):
            _many(r, room, "drop", ms, tints)


def _sweep(t) -> np.ndarray:
    """Which way the sprinkler points: thirteen small steps round, and back in one go."""
    a = np.where(t < 2.55, np.floor(np.maximum(t, 0) / 0.19) * 0.17, 2.2 * np.clip(1.0 - (t - 2.55) / 1.1, 0, 1))
    return a + 0.25


def drops(t: float) -> tuple:
    """The water in the air: (matrices, tints)."""
    late = np.arange(DROPS) / DROPS * SQUIRT
    age = (t - late) % SQUIRT
    born = t - age
    there = (born >= 0.0) & (born < 3.55) & (((born % 0.19) < 0.13) | (born > 2.55))
    rng = np.random.default_rng(9)
    fast, up, off = rng.uniform(2.0, 3.6, DROPS), rng.uniform(0.45, 0.72, DROPS), rng.uniform(-0.09, 0.09, DROPS)
    a = _sweep(born) + off
    v = np.stack([np.cos(up) * np.cos(a), np.sin(up), -np.cos(up) * np.sin(a)], axis=1) * fast[:, None]
    at = np.array(SPRINKLER) + (0.0, 0.175, 0.0) + v * age[:, None]
    at[:, 1] -= 4.9 * age ** 2
    v[:, 1] -= 9.81 * age
    there &= at[:, 1] > SPRINKLER[1]
    n = int(there.sum())
    return fx3d.streak_matrices(at[there], v[there], np.full(n, 0.055), rng.uniform(0.0030, 0.0055, DROPS)[there], (0, 0, 0)).astype(F32), np.ones((n, 4), F32)


def _in_salon(r, room, life: Life, bits, still: bool) -> None:
    t, flare = life.time, life.flare
    ms, tints = [], []
    for i, (dx, dz, turn, wide, high) in enumerate(TONGUES):
        lick = 0.0 if still else flutter(t, i * 2.7)
        k = 1.0 + 0.13 * lick + 0.55 * flare
        ms.append(m3.translate(FIRE[0] + dx, FIRE[1], FIRE[2] + dz) @ m3.rotate_y(turn) @ m3.rotate_z(0.0 if still else 0.05 * flutter(t * 0.8, i * 4.1)) @ m3.scale(wide * (1 + 0.2 * flare), min(high * k, 0.54), 1))          # (no higher than the marble over it)
        g = 1.0 + 0.10 * lick + 0.5 * flare
        tints.append((g, g, g, 1.0))
    _many(r, room, "flames", np.stack(ms), tints)
    v = life.of("pd_log")
    now, was = LYING[life.logs % len(LYING)], LYING[(life.logs - 1) % len(LYING)]
    k = 1.0 if v is None or life.logs == 0 else clamp(v.t / 0.16) ** 2
    y, z, turn, tilt = (a + (b - a) * k for a, b in zip(was, now, strict=True)) if life.logs else now
    _put(r, room, "log", m3.translate(0.0, FLOOR + y, WALL + z) @ m3.rotate_y(turn) @ m3.rotate_z(math.pi / 2 + tilt), (1 + 3 * flare,) * 3 + (1.0,))
    v = life.of("pd_chime")
    glow = 1.0 if v is None else 1.0 + 1.8 * max(math.exp(-4.0 * (v.t - s)) if v.t >= s else 0.0 for s in STROKES)
    _put(r, room, "face", m3.identity(), (glow, glow, glow, 1.0))
    x, y, z = CLOCK
    _put(r, room, "hand", m3.translate(x, y, z + 0.004) @ m3.rotate_z(-(1.10 + t * TAU / 3600.0)))
    _put(r, room, "pendulum", m3.translate(x, y - 0.060, z - 0.002) @ m3.rotate_z(0.0 if still else 0.16 * math.sin(t * TAU)))
    _put(r, room, "mark", room.at_the_record @ m3.rotate_y(-t * 5.5))
    v = life.of("pd_mouse")
    if v is not None:
        at, way, fast = mouse(v)
        _put(r, room, "mouse", m3.translate(*at) @ m3.rotate_y(way) @ m3.rotate_z(0.0 if fast else 0.22) @ m3.scale(1.25))
    p = life.sparks
    i = p.alive
    if len(i):
        tint = p.color[i].copy()
        tint[:, :3] *= p.fade(i)[:, None]
        r.draw_instanced(bits.box, bits.hot, fx3d.streak_matrices(p.pos[i], p.vel[i], 0.004 + np.linalg.norm(p.vel[i], axis=1) * 0.012, p.scale[i], (0, 0, 0)).astype(F32), tint)


def traffic(t: float) -> tuple:
    """Everybody who is still on the road: (matrices, their lights)."""
    rng = np.random.default_rng(17)
    way = np.where(np.arange(CARS) % 2 == 0, 1.0, -1.0)
    z = -172.0 + (rng.uniform(0, 150, CARS) + way * t * rng.uniform(5.5, 8.0, CARS)) % 150.0
    ms = np.tile(np.eye(4, dtype=F32), (2 * CARS, 1, 1))
    ms[:, 0, 0], ms[:, 1, 1], ms[:, 2, 2] = 0.34, 0.3, 0.42
    for i, s in enumerate((-0.42, 0.42)):            # two lamps each: white as they come, red as they go
        ms[i * CARS:(i + 1) * CARS, :3, 3] = np.stack([STREET[0] + way * 1.15 + s, np.full(CARS, STREET[1]), z], axis=1)
    lights = np.where(way[:, None] > 0, (11.0, 9.4, 6.6, 1.0), (9.0, 0.5, 0.25, 1.0))
    return ms, np.concatenate([lights, lights]).astype(F32)


def _in_midnight(r, room, life: Life, bits, still: bool) -> None:
    t = life.time
    ms, lights = traffic(t)
    r.draw_instanced(bits.box, bits.hot, ms, lights, still=room.parked if still else None)
    if room.beacons is not None:                     # a red lamp on every high roof
        k = [1.0 if still else 0.06 + max(0.0, math.sin(t * 2.1 + i * 1.7)) ** 3 for i in range(len(room.beacons))]
        r.draw_instanced(bits.box, bits.hot, room.beacons, F32([(16.0 * g, 0.7 * g, 0.35 * g, 1.0) for g in k]))
    v = life.of("pd_piano")
    down = np.zeros(KEYS)
    if v is not None:
        for at, key, long in TUNE:
            down[key] = max(down[key], clamp((v.t - at) / 0.03) * clamp((at + long - v.t) / 0.10))
    keys = np.array(room.keys_at)
    if down.any():
        for i in np.nonzero(down)[0]:
            keys[i] = keys[i] @ m3.translate(0, -0.006 * down[i], 0) @ m3.rotate_x(0.05 * down[i])
        g = 1.0 + down[:, None] * F32((0.9, 1.5, 3.4))
        r.draw_instanced(*room.free["key"], keys, np.concatenate([g, np.ones((KEYS, 1))], axis=1).astype(F32))
    else:
        r.draw_instanced(*room.free["key"], keys, still=room.untouched)
    v = life.of("pd_airship")
    if v is not None:
        at, way = airship(v, life.edge)
        _put(r, room, "airship", m3.translate(*at) @ m3.rotate_y(way) @ m3.rotate_x(-0.10) @ m3.scale(0.82))
    v = life.of("pd_train")
    if v is not None:
        (x, y, z), way = train(v, life.edge)
        _many(r, room, "carriage", [m3.translate(x + 4.9 * (i - 3), y, z) for i in range(7)])


def _on_terrace(r, room, life: Life, bits, still: bool) -> None:
    t = life.time
    data, water = room.free["sea"]
    water.uv_shift = (0.006 * t % 1.0, 0.014 * t % 1.0)
    r.draw(data, water, m3.translate(0, SEA, WALL - 152))
    # who is still out there: they go along slowly, and roll a little
    places = []
    for i, (x, z, size) in enumerate(BOATS):
        x = (x + 0.21 * t + 32.0) % 64.0 - 32.0
        places.append(m3.translate(x, SEA + 0.05 * math.sin(t * 1.1 + i), z) @ m3.rotate_y(0.35 + 0.2 * i) @ m3.rotate_x(0.05 * math.sin(t * 0.9 + 2 * i)) @ m3.scale(size))
    _many(r, room, "hull", places)
    _many(r, room, "sail", places)
    v = life.of("pd_buoy")
    roll = 0.0 if still else 0.10 * math.sin(t * 1.4) + (0.0 if v is None else 0.22 * math.exp(-0.6 * v.t) * math.sin(v.t * 4.2))
    m = m3.translate(BUOY[0], SEA + (0.0 if still else 0.07 * math.sin(t * 1.2)), BUOY[1]) @ m3.rotate_z(roll) @ m3.scale(0.70)
    _put(r, room, "buoy", m)
    on = 1.0 if still else 0.10 + 1.6 * (math.sin(t * 1.9) > 0.55)
    _put(r, room, "buoy's lamp", m, (on, on, on, 1.0))
    v = life.of("pd_gull")
    if v is not None:
        _draw_bird(r, room, v)
    v = life.of("pd_steamer")
    if v is not None:
        at, way = steamer(v, life.edge)
        _put(r, room, "steamer", m3.translate(*at) @ m3.rotate_y(way) @ m3.rotate_x(0.015 * math.sin(v.t * 1.1)) @ m3.scale(BIG))
        _puffs(r, room, tuple(at + np.array((math.cos(way) * -0.66, 2.15, 0.0)) * BIG), v.t, 8, 0.45, (0.10, 0.36), 0.24, 0.5, (v.side * 2.4, 0.0))


def lamps(room, life: Life, still: bool = False) -> list:
    """The room's own lights: a fire and lanterns never burn quite the same."""
    if still or not room.flickering:
        return room.lights
    out = list(room.lights)
    for i, share in room.flickering:
        k = 1.0 + share * flutter(life.time, 3.3 * i) + (0.7 * life.flare if room.place == "salon" else 0.0)
        out[i] = replace(out[i], intensity=out[i].intensity * k)
    return out
