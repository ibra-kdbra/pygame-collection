"""The city Skyline Stack's tower grows out of: blocks, roofs, streets with traffic, trees, lamps and people.

The tower stands on a square in the middle of a grid of blocks (``surfaces3d.PITCH`` apart). The player looks down on all
of it, so the roofs matter as much as the walls. Everything is laid out from a seed as plain numbers first, then joined
into a handful of meshes. The side the player looks from is kept low, so that nothing ever stands in front of the tower.

Small things share one material: ``PAINTS`` is a strip of colours, some of which glow, and a part picks one by its texture
coordinates.
"""

from __future__ import annotations

import math
from functools import cache

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from . import surfaces3d as sf
from . import tower3d as t3

F32 = np.float32
P, B, SITE = sf.PITCH, sf.BLOCK, sf.SITE
NEAR = 3                                             # blocks from the square that get their details
FAR = 11                                             # and how far the city goes
WALK = 6.3                                           # where the buildings end and the pavement begins
FLOOR = 0.62
PAINTS = {                                           # name: (colour, light it gives off, 0-1)
    "concrete": ((128, 126, 124), 0), "tar": ((52, 54, 60), 0), "gravel": ((92, 90, 88), 0), "white": ((206, 206, 202), 0), "wood": ((158, 128, 94), 0),
    "steel": ((104, 110, 118), 0), "copper": ((78, 128, 112), 0), "brick": ((108, 62, 50), 0), "leaf": ((48, 82, 42), 0), "black": ((18, 20, 24), 0),
    "warm": ((255, 206, 140), 0.9), "lamp": ((255, 196, 120), 1.0), "pool": ((40, 190, 214), 0.5), "red": ((255, 40, 28), 1.0), "head": ((255, 244, 220), 1.0), "tail": ((255, 30, 20), 0.9),
    "pink": ((255, 64, 160), 0.8), "cyan": ((60, 220, 255), 0.8), "amber": ((255, 160, 40), 0.9), "stone": ((150, 142, 130), 0),
}
_AT = {k: (i + 0.5) / len(PAINTS) for i, k in enumerate(PAINTS)}


def paint_pictures() -> tuple:
    """The strip of colours, and the strip of what they give off."""
    base = np.array([[c for c, _g in PAINTS.values()]], np.uint8)
    glow = np.array([[[v * g for v in c] for c, g in PAINTS.values()]], np.uint8)
    return tuple(np.repeat(np.repeat(a, 4, axis=0), 4, axis=1) for a in (base, glow))


@cache
def _shape(kind: str, *args) -> mesh.MeshData:
    """A shape of ``mesh``, made once however often it stands in the city."""
    return getattr(mesh, kind)(*args)


class Parts:
    """Small things gathered for one mesh. There are thousands, so each kind of shape is copied to all its places at once."""

    def __init__(self):
        self.kinds: dict = {}

    def add(self, data, name, x=0.0, y=0.0, z=0.0, w=1.0, h=1.0, d=1.0) -> None:
        """A shape in one of the ``PAINTS``, moved, and stretched along its axes (its normals stay as they are)."""
        self.kinds.setdefault(id(data), (data, []))[1].append((x, y, z, w, h, d, _AT[name]))

    def box(self, x, y, z, w, h, d, name) -> None:
        """A box standing on ``y``."""
        self.add(_shape("box"), name, x, y + h / 2, z, w, h, d)

    def slab(self, x, y, z, w, d, name) -> None:
        """A flat piece lying at ``y``."""
        self.add(_shape("plane"), name, x, y, z, w, 1.0, d)

    def mesh(self) -> mesh.MeshData | None:
        out = []
        for data, rows in self.kinds.values():
            rows = np.asarray(rows, F32)
            n, m = len(rows), data.vertex_count
            pos = (data.positions[None] * rows[:, None, 3:6] + rows[:, None, :3]).reshape(-1, 3)
            uv = np.stack([np.repeat(rows[:, 6], m), np.full(n * m, 0.5, F32)], axis=1)
            idx = (data.indices[None] + np.arange(0, n * m, m, dtype=np.uint32)[:, None]).reshape(-1)
            out.append(mesh.MeshData(pos, np.tile(data.normals, (n, 1)), uv, idx, np.tile(data.tangents, (n, 1))))
        return mesh.merge(out) if out else None


# ---------------------------------------------------------------------------- the plan
def buildings(seed: int = 3) -> list:
    """Every building: (x, z, width, depth, height, style, how near its block is). Parks have none."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(-FAR, FAR + 1):
        for j in range(-FAR, FAR + 1):
            ring = max(abs(i), abs(j))
            if ring == 0 or (i, j) in PARKS:
                continue
            behind = i + j > 0                                       # on the player's side of the square
            x, z = i * P, j * P
            far = math.hypot(i, j)
            if ring == 1:
                low, high = (2.5, 3.8) if behind else (3.6, 7.2)
            elif behind:
                low, high = 2.5, 6.5
            else:                                                    # downtown, away over the roofs
                peak = math.exp(-(((i + 4.6) / 3.2) ** 2 + ((j + 5.4) / 3.0) ** 2))
                low, high = 3.0 + 5 * peak, 8.0 + 22 * peak
            lots = _lots(rng, far < 7)
            turn = rng.random() < 0.5
            for a, b, w, d in lots:
                if turn:
                    a, b, w, d = b, a, d, w
                gap = 0.24
                h = max(2, round(rng.uniform(low, high) / FLOOR)) * FLOOR
                style = sf.STYLES[rng.choice(4, p=(0.12, 0.5, 0.14, 0.24) if h > 9 else (0.4, 0.14, 0.3, 0.16))]
                out.append((x + a * WALK, z + b * WALK, w * 2 * WALK - gap, d * 2 * WALK - gap, h, style, ring))
                if h > 11 and rng.random() < 0.7:                    # a tower stepped back once on the way up
                    k = rng.uniform(0.55, 0.75)
                    out.append((x + a * WALK, z + b * WALK, (w * 2 * WALK - gap) * k, (d * 2 * WALK - gap) * k, h + round(rng.uniform(0.25, 0.5) * h / FLOOR) * FLOOR, style, ring))
    return out


def _lots(rng, busy: bool) -> list:
    """How a block is shared out: (middle across, middle along, half width, half depth), in halves of the block."""
    if not busy:
        return [(-0.5, 0, 0.5, 1), (0.5, 0, 0.5, 1)] if rng.random() < 0.6 else [(0, 0, 1, 1)]
    cut = rng.uniform(-0.25, 0.25)                                   # a lane right through, and lots on either side of it
    out = []
    for lo, hi in ((-1.0, cut), (cut, 1.0)):
        n = int(rng.choice((1, 2, 3), p=(0.18, 0.5, 0.32)))
        edges = np.linspace(-1, 1, n + 1)
        edges[1:-1] += rng.uniform(-0.16, 0.16, n - 1)
        out += [((a + b) / 2, (lo + hi) / 2, (b - a) / 2, (hi - lo) / 2) for a, b in zip(edges, edges[1:], strict=False)]
    return out


PARKS = ((-2, -1), (1, 1), (-1, 2), (2, -2), (-4, -2), (-3, 1), (0, -4), (1, -5), (-6, -5))


def _walls(q: t3.Quads, b) -> None:
    x, z, w, d, h, _style, _ring = b
    shift = (hash_of(x, z) % 8) / 8
    for s in t3.SIDES:
        long = d if t3.SIDES[s][0] == 0 else w
        count = max(2, round(long / 0.42))                           # whole windows only
        c, normal = t3._wall(s, w, d, 0.0, 0.0, long, 0.0, h)
        u = count / 8
        q.add([(px + x, py, pz + z) for px, py, pz in c], normal, [(shift, 0), (shift + u, 0), (shift + u, -h / FLOOR / 8), (shift, -h / FLOOR / 8)])


def hash_of(x: float, z: float) -> int:
    """A whole number that stays the same for the same place."""
    return int(abs(math.sin(x * 12.9898 + z * 78.233) * 43758.5453) * 1000) % 1000


def _roof(parts: Parts, greens: list, b, rng, detailed: bool) -> None:
    x, z, w, d, h, _style, _ring = b
    kind = ("tar", "gravel", "concrete")[hash_of(x, z) % 3]
    parts.slab(x, h - 0.02, z, w - 0.1, d - 0.1, kind)
    edge = "concrete" if kind != "concrete" else "stone"
    for sx, sz, ww, dd in ((0, 1, w, 0.09), (0, -1, w, 0.09), (1, 0, 0.09, d), (-1, 0, 0.09, d)):
        parts.box(x + sx * (w / 2 - 0.045), h - 0.02, z + sz * (d / 2 - 0.045), ww, 0.11, dd, edge)
    if h > 15:                                                       # a light that warns aircraft
        parts.box(x, h, z, 0.05, h * 0.1, 0.05, "steel")
        parts.add(_shape("sphere", 0.09, 8, 6), "red", x, h * 1.1 + 0.05, z)
    if not detailed:
        if min(w, d) > 2:
            parts.box(x + rng.uniform(-0.2, 0.2) * w, h, z + rng.uniform(-0.2, 0.2) * d, rng.uniform(0.7, 1.4), 0.4, rng.uniform(0.7, 1.4), "concrete")
        return
    room = lambda m: (x + rng.uniform(-0.5, 0.5) * max(w - m, 0), z + rng.uniform(-0.5, 0.5) * max(d - m, 0))  # noqa: E731
    what = rng.choice(("tank", "plant", "garden", "pool", "pad", "glass"), p=(0.24, 0.26, 0.24, 0.1, 0.06, 0.1)) if min(w, d) > 3.2 else rng.choice(("tank", "plant", "glass"))
    # the hut at the top of the stairs, its door lit
    hx, hz = x - w * 0.5 + 0.95, z - d * 0.5 + 0.9
    parts.box(hx, h, hz, 0.8, 0.48, 0.6, "brick" if hash_of(x, z) % 2 else "concrete")
    parts.box(hx + 0.1, h, hz + 0.302, 0.17, 0.33, 0.01, "warm")
    parts.box(hx + 0.402, h + 0.18, hz, 0.01, 0.12, 0.2, "warm")
    if what == "tank":
        tx, tz = x + w * 0.22, z + d * 0.18
        for sx in (-1, 1):
            for sz in (-1, 1):
                parts.box(tx + sx * 0.24, h, tz + sz * 0.24, 0.035, 0.42, 0.035, "steel")
        parts.add(_shape("tube", ((0, 0.36, 0.36), (0.62, 0.38, 0.38)), 14), "wood", tx, h + 0.42, tz)
        parts.add(_shape("tube", ((0, 0.42, 0.42), (0.24, 0.02, 0.02)), 14), "steel", tx, h + 1.04, tz)
    if what == "garden":
        parts.box(x + 0.3, h, z + 0.3, w * 0.62, 0.05, d * 0.56, "wood")
        for sx, sz, ww, dd in ((0, 1, w * 0.62, 0.3), (1, 0, 0.3, d * 0.56), (0, -1, w * 0.4, 0.3)):
            px, pz = x + 0.3 + sx * w * 0.31, z + 0.3 + sz * d * 0.28
            parts.box(px, h, pz, ww, 0.16, dd, "stone")
            n = max(2, int(max(ww, dd) / 0.26))
            for k in range(n):
                u = (k + 0.5) / n - 0.5
                greens.append((px + (u * ww if ww > dd else 0), h + 0.13, pz + (u * dd if dd > ww else 0), rng.uniform(0.3, 0.46), rng.uniform(0, 6.28)))
        for k in range(7):                                           # a string of bulbs across it
            u = k / 6 - 0.5
            parts.add(_shape("sphere", 0.032, 6, 4), "lamp", x + 0.3 + u * w * 0.5, h + 0.62 - 0.14 * (1 - 4 * u * u), z + 0.3 + u * d * 0.3)
    elif what == "pool":
        parts.box(x + 0.2, h, z + 0.3, w * 0.6, 0.07, d * 0.5, "wood")
        parts.box(x + 0.2, h + 0.03, z + 0.3, w * 0.4, 0.05, d * 0.26, "pool")
        for k in range(4):
            parts.box(x + 0.2 + (k - 1.5) * 0.42, h + 0.07, z + 0.3 + d * 0.2, 0.13, 0.05, 0.32, "white")
    elif what == "pad":
        r = min(w, d) * 0.34
        parts.add(mesh.tube([(0, r, r), (0.08, r, r)], 28), "tar", x, h, z)
        parts.add(mesh.torus(r * 0.8, 0.03, 28, 4).transformed(m3.scale(1, 0.2, 1)), "white", x, h + 0.085, z)
        for ww, dd, ox in ((0.09, r * 0.8, -r * 0.24), (0.09, r * 0.8, r * 0.24), (r * 0.48, 0.09, 0)):
            parts.box(x + ox, h + 0.075, z, ww, 0.012, dd, "white")
        for k in range(8):
            a = k * math.tau / 8
            parts.add(_shape("sphere", 0.035, 6, 4), "cyan", x + r * math.cos(a), h + 0.1, z + r * math.sin(a))
    elif what == "glass":
        for k in range(3):
            parts.box(x + (k - 1) * min(1.0, w * 0.24), h, z + d * 0.1, min(0.8, w * 0.2), 0.14, d * 0.34, "steel")
            parts.box(x + (k - 1) * min(1.0, w * 0.24), h + 0.14, z + d * 0.1, min(0.7, w * 0.17), 0.012, d * 0.3, "warm")
    for _ in range(int(rng.integers(2, 5)) + (4 if what == "plant" else 0)):       # air conditioning and ducts
        ax, az = room(1.6)
        if abs(ax - hx) < 0.8 and abs(az - hz) < 0.8:
            continue
        if what in ("garden", "pool", "pad") and max(abs(ax - x) / w, abs(az - z) / d) < 0.36:
            continue
        s = rng.uniform(0.26, 0.5)
        parts.box(ax, h, az, s, s * 0.62, s * 0.8, "steel")
        parts.add(_shape("tube", ((0, 0.26, 0.26), (0.02, 0.26, 0.26)), 10), "black", ax, h + s * 0.62, az, s, 1.0, s)
    if what == "plant":
        parts.box(x + w * 0.1, h + 0.1, z + d * 0.24, w * 0.6, 0.12, 0.14, "steel")
        parts.box(x + w * 0.24, h + 0.1, z, 0.14, 0.12, d * 0.46, "steel")


# ---------------------------------------------------------------------------- small things
def lamp_post() -> mesh.MeshData:
    """A street lamp: it leans out over the street, towards +x."""
    q = Parts()
    q.add(mesh.tube([(0, 0.03, 0.03), (0.06, 0.016, 0.016), (0.86, 0.011, 0.011)], 8), "steel")
    q.box(0.09, 0.85, 0, 0.2, 0.014, 0.018, "steel")
    q.box(0.17, 0.835, 0, 0.11, 0.016, 0.04, "lamp")
    return q.mesh()


def car() -> tuple:
    """A car heading for +x: (painted body, glass and tyres, lamps)."""
    def shape(ys):
        return mesh.loft([[(x, y, z * k) for z, y, k in ((0.15, lo, 1), (0.165, (lo + hi) / 2, 1), (0.15, hi, 1), (-0.15, hi, 1), (-0.165, (lo + hi) / 2, 1), (-0.15, lo, 1))] for x, lo, hi in ys])
    body = shape([(-0.4, 0.07, 0.13), (-0.37, 0.05, 0.165), (0.1, 0.05, 0.16), (0.36, 0.05, 0.135), (0.4, 0.07, 0.11)])
    top = mesh.loft([[(x, y, z) for z, y in ((0.14, 0.15), (0.115 * k, 0.15 + 0.095 * k), (-0.115 * k, 0.15 + 0.095 * k), (-0.14, 0.15))] for x, k in ((-0.32, 0.12), (-0.21, 0.96), (0.04, 1.0), (0.17, 0.12))])
    dark = Parts()
    dark.add(top, "black")
    for x in (-0.25, 0.25):
        for z in (-0.145, 0.145):
            dark.add(mesh.cylinder(0.062, 0.05, 12).transformed(m3.rotate_x(math.pi / 2)), "black", x, 0.062, z)
    dark.box(-0.08, 0.243, 0, 0.2, 0.004, 0.19, "steel")
    glow = Parts()
    for z in (-0.11, 0.11):
        glow.box(0.392, 0.095, z, 0.02, 0.03, 0.06, "head")
        glow.box(-0.395, 0.105, z, 0.02, 0.03, 0.07, "tail")
    return body, dark.mesh(), glow.mesh()


CARS = (((226, 172, 40), 5), ((30, 32, 38), 4), ((214, 216, 220), 4), ((120, 126, 136), 3), ((150, 34, 34), 2), ((34, 62, 120), 2))
UMBRELLAS = ((206, 48, 52), (36, 44, 62), (240, 186, 62), (52, 118, 168), (226, 226, 220), (64, 134, 96), (190, 88, 150))


def walker() -> tuple:
    """Somebody out in the rain: (coat and shoes, the umbrella)."""
    q = Parts()
    q.add(mesh.tube([(0.0, 0.022, 0.022), (0.1, 0.034, 0.026), (0.2, 0.042, 0.03), (0.235, 0.018, 0.018)], 8), "black")
    q.add(mesh.sphere(0.026, 8, 6), "wood", 0, 0.255, 0)
    dome = mesh.tube([(0.27, 0.125, 0.125), (0.3, 0.1, 0.1), (0.322, 0.058, 0.058), (0.332, 0.006, 0.006)], 8)
    return q.mesh(), dome


CYCLE = 18.0                                         # seconds from one green light to the next
DRIVE = 7.0                                          # and how long a car takes from its crossing to the next one
STARTS = 0.42                                        # each car in a queue sets off this much after the one before it
CAR = 1.12                                           # how much of the street a waiting car takes up
STOP = 2.75                                          # where the first of them waits, from the middle of the crossing


def green(i, j) -> np.ndarray:
    """When the light at crossing (i, j) turns green for those who drive along x, in seconds from the start of a cycle; those
    who drive along z have theirs half a cycle later. Neighbours differ so little that nobody runs into the queue ahead."""
    return 3.4 + 1.6 * np.sin(1.1 * i + 0.7) + 1.6 * np.sin(1.1 * j + 2.0)


def rolled(t) -> np.ndarray:
    """How much of the way to the next crossing a car has come, ``t`` seconds after it set off: it pulls away, and brakes."""
    x = np.clip(np.asarray(t, np.float64) / DRIVE, 0.0, 1.0)
    k = 0.25                                         # the share of the time it takes to reach its speed, and to lose it
    fast = 1.0 / (1.0 - k)
    return np.where(x < k, fast * x * x / (2 * k), np.where(x > 1 - k, 1.0 - fast * (1 - x) ** 2 / (2 * k), fast * (x - k / 2)))


class Traffic:
    """The cars. Every street in reach has two lanes each way and a light at every crossing: a queue sets off when it turns
    green, one car after the other, and waits again at the next. Where a car is follows from the time alone."""

    def __init__(self, seed: int = 5, reach: int = 4):
        rng = np.random.default_rng(seed)
        self.count = 2 * reach + 4                   # crossings along a street
        self.first = -reach - 3
        rows = []
        for k in range(-reach - 3, reach):           # the street between block k and block k + 1
            for along_x in (True, False):
                for lane, way in ((-1.45, 1), (-0.5, 1), (0.5, -1), (1.45, -1)):
                    for n in range(self.count):
                        waiting = int(rng.choice((0, 1, 2, 3), p=(0.38, 0.34, 0.2, 0.08) if -4 < k < 3 else (0.66, 0.24, 0.1, 0.0)))
                        rows += [(k, lane, way if along_x else -way, along_x, n, q, rng.uniform(-0.09, 0.09)) for q in range(waiting)]
        self.at = np.array(rows, np.float64)
        weights = np.array([w for _c, w in CARS], float)
        self.kind = rng.choice(len(CARS), len(rows), p=weights / weights.sum())

    def places(self, t: float) -> tuple:
        """Where every car is: along its street, and whether that runs along x; the middle of its street is ``(k + 0.5) * P``."""
        k, _lane, way, a, n, q, loose = self.at.T
        along = a > 0.5
        leg = math.floor(t / CYCLE)
        n = (n + way * leg) % self.count + self.first                        # the crossing it waits at in this cycle
        sets_off = lambda n, leg: leg * CYCLE + np.where(along, green(n, k), green(k, n) + CYCLE / 2) + q * STARTS  # noqa: E731
        since = t - sets_off(n, leg)
        come = np.where(since < 0.0, rolled(t - sets_off(n - way, leg - 1)) - 1.0, rolled(since))       # (it may still be on its way there)
        return (n + 0.5) * P - way * (STOP + q * CAR + loose) + way * P * come, along

    def matrices(self, t: float) -> np.ndarray:
        k, lane, way = self.at.T[:3]
        s, along = self.places(t)
        c = (k + 0.5) * P + lane
        x, z = np.where(along, s, c), np.where(along, c, s)
        # heading: +x, -x, or along z
        cs, sn = np.where(along, way, 0.0), np.where(along, 0.0, way)
        m = np.zeros((len(x), 4, 4), F32)
        m[:, 0, 0], m[:, 0, 2], m[:, 2, 0], m[:, 2, 2] = cs, -sn, sn, cs
        m[:, 1, 1] = m[:, 3, 3] = 1
        m[:, 0, 3], m[:, 2, 3], m[:, 1, 3] = x, z, 0.005
        return m


class Walkers:
    """The people: each goes round a block for good, one way or the other, under an umbrella. A few wait at a corner."""

    def __init__(self, folk: list, seed: int = 6):
        rng = np.random.default_rng(seed)
        q = np.array(folk, np.float64).reshape(-1, 4)
        self.block = np.round(q[:, [0, 2]] / P) * P
        x, z = (q[:, [0, 2]] - self.block).T
        side = np.where(np.abs(x) > np.abs(z), np.where(x > 0, 0, 2), np.where(z > 0, 1, 3))       # +x, +z, -x, -z
        u = np.select([side == 0, side == 1, side == 2], [z, -x, -z], x)                           # how far along it, going round
        self.far = np.maximum(np.abs(x), np.abs(z))                          # some keep to the wall, some to the kerb
        self.start = (side + 0.5) * 2 * self.far + u
        self.pace = rng.uniform(0.17, 0.27, len(q)) * rng.choice((-1.0, 1.0), len(q)) * (rng.random(len(q)) > 0.12)
        self.size = rng.uniform(0.9, 1.05, len(q))
        self.own = rng.uniform(0, math.tau, len(q))

    def matrices(self, t: float) -> np.ndarray:
        d = self.far
        s = (self.start + self.pace * t) % (8 * d)
        side = (s // (2 * d)).astype(int) % 4
        u = s % (2 * d) - d
        x = np.select([side == 0, side == 1, side == 2], [d, -u, -d], u)
        z = np.select([side == 0, side == 1, side == 2], [u, d, -u], -d)
        going = np.abs(self.pace) > 0
        turn = np.where(going, side * -math.pi / 2 + np.where(self.pace < 0, math.pi, 0.0), self.own)
        step = np.where(going, 0.006 * np.abs(np.sin(t * 7.5 + self.own)), 0.0)
        return turned(np.stack([x + self.block[:, 0], step, z + self.block[:, 1], self.size, turn], axis=1))


def _spots(seed: int = 8):
    """Where the lamps, the trees and the people of the near blocks are."""
    rng = np.random.default_rng(seed)
    lamps, trees, folk = [], [], []
    for i in range(-NEAR - 1, NEAR):
        for j in range(-NEAR - 1, NEAR):
            x, z = i * P, j * P
            for s, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
                for k in range(-2, 3):
                    u, v = k * 2.8, s * (B - 0.25)
                    px, pz = (x + v, z + u) if axis == 0 else (x + u, z + v)
                    turn = {(1, 0): 0.0, (-1, 0): math.pi, (1, 1): -math.pi / 2, (-1, 1): math.pi / 2}[(s, axis)]
                    lamps.append((px, 0.0, pz, turn))
                    if k < 2 and rng.random() < 0.8 and (i, j) != (0, 0):
                        u += 1.4
                        px, pz = (x + v, z + u) if axis == 0 else (x + u, z + v)
                        trees.append((px, 0.0, pz, rng.uniform(0.95, 1.35), rng.uniform(0, 6.28)))
                if (i, j) != (0, 0):
                    for _ in range(3):
                        u, v = rng.uniform(-6.4, 6.4), s * rng.uniform(6.42, 6.65)
                        px, pz = (x + v, z + u) if axis == 0 else (x + u, z + v)
                        folk.append((px, 0.0, pz, rng.uniform(0, 6.28)))
            if (i, j) in PARKS:
                for _ in range(26):
                    trees.append((x + rng.uniform(-5.8, 5.8), 0.0, z + rng.uniform(-5.8, 5.8), rng.uniform(1.1, 1.9), rng.uniform(0, 6.28)))
    return lamps, trees, folk


def tree_trunk() -> mesh.MeshData:
    q = Parts()
    q.add(mesh.tube([(0, 0.035, 0.035), (0.3, 0.022, 0.022), (0.62, 0.012, 0.012)], 7), "wood")
    return q.mesh()


def square(seed: int = 4) -> tuple:
    """What stands round the edge of the tower's square: planters with their bushes, benches, and low lights that keep people
    off the site. (small things, bushes, trees)"""
    q, greens, trees = Parts(), [], []
    rng = np.random.default_rng(seed)
    for s, axis in ((1, 0), (-1, 0), (1, 1), (-1, 1)):
        for k in (-1, 0, 1):
            u, v, long = k * 4.1, s * 5.85, 2.7
            px, pz = (v, u) if axis == 0 else (u, v)
            w, d = (0.62, long) if axis == 0 else (long, 0.62)
            q.box(px, 0, pz, w, 0.13, d, "stone")
            q.box(px, 0.0, pz, w + 0.03, 0.016, d + 0.03, "warm")
            for n in range(9):
                e = (n / 8 - 0.5) * (long - 0.4)
                greens.append((px + (e if axis else rng.uniform(-0.1, 0.1)), 0.09, pz + (rng.uniform(-0.1, 0.1) if axis else e), rng.uniform(0.34, 0.5), rng.uniform(0, 6.28)))
            trees.append((px, 0.1, pz, rng.uniform(1.0, 1.3), rng.uniform(0, 6.28)))
        for k in range(-4, 5):
            u, v = k * 1.1, s * 4.75
            px, pz = (v, u) if axis == 0 else (u, v)
            q.add(_shape("tube", ((0, 0.03, 0.03), (0.13, 0.024, 0.024)), 8), "steel", px, 0, pz)
            q.add(_shape("tube", ((0.13, 0.026, 0.026), (0.16, 0.024, 0.024), (0.17, 0.01, 0.01)), 8), "amber", px, 0, pz)
    return q.mesh(), greens, trees


class Plan:
    """The whole city as meshes that only need sending to the GPU."""

    def __init__(self, seed: int = 3):
        rng = np.random.default_rng(seed + 50)
        self.buildings = buildings(seed)
        walls = {s: t3.Quads() for s in sf.STYLES}
        parts, self.greens = Parts(), []
        for b in self.buildings:
            _walls(walls[b[5]], b)
            _roof(parts, self.greens, b, rng, b[6] <= NEAR)
        for i, j in PARKS:
            parts.slab(i * P, 0.012, j * P, 12.4, 12.4, "leaf")
            parts.slab(i * P, 0.016, j * P, 0.7, 12.4, "stone")
            parts.slab(i * P, 0.016, j * P, 12.4, 0.7, "stone")
        small, greens, trees = square()
        self.walls = {s: q.mesh() for s, q in walls.items() if q.corners}
        self.parts = mesh.merge([parts.mesh(), small])
        self.greens += greens
        self.lamps, more, self.folk = _spots()
        self.trees = trees + more


def turned(rows, lift: float = 0.0) -> np.ndarray:
    """Matrices for things at (x, y, z, size, turn)."""
    a = np.asarray(rows, np.float64).reshape(-1, 5)
    c, s = np.cos(a[:, 4]) * a[:, 3], np.sin(a[:, 4]) * a[:, 3]
    m = np.zeros((len(a), 4, 4), F32)
    m[:, 0, 0], m[:, 0, 2], m[:, 2, 0], m[:, 2, 2], m[:, 1, 1], m[:, 3, 3] = c, s, -s, c, a[:, 3], 1
    m[:, :3, 3] = a[:, :3] + (0, lift, 0)
    return m
