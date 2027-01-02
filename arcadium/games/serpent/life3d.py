"""Who else is in the Glasshouse: nobody that gets in the way.

Everybody stays beside the floor: a gecko on the edge, butterflies, fish in the dark water, a frog on a leaf, fireflies. What crosses the floor
is only the shadow of a bird. Whatever is heard (``sound.Place``) is somewhere in the picture, on the side it is heard from: ``heard`` says where.

``Guests`` are the shapes, made once for a house. ``Life`` is what they are doing in one game, with a chance of its own.
"""

from __future__ import annotations

import math
import random

import numpy as np

from ...engine import fx3d, mesh, textures
from ...engine import math3d as m3
from ...engine.material import Material
from . import art3d
from . import surfaces3d as sf
from .art3d import DEEP, KERB, RISE, WIDE
from .plants3d import strip

F32 = np.float32
TOP = RISE + 0.004                                   # the gecko sits on the edge
WATER = 0.012


def ease(k: float) -> float:
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


# ---------------------------------------------------------------------------- their shapes
def wing(long: float, wide: float, back: float = 0.25) -> mesh.MeshData:
    """One wing, lying flat to the right (x) of where it is joined on."""
    t = np.linspace(0, 1, 7)
    path = np.stack([t * long, np.zeros(7), -back * long * t ** 2 + 0.10 * long * np.sin(math.pi * t)], axis=1)
    return strip(path, (0, 1, 0), wide * np.sin(math.pi * (0.10 + 0.84 * t)) ** 0.7, cols=2, fold=0.05)


def gecko() -> mesh.MeshData:
    """Twelve centimetres of it, looking along z."""
    back = [(0.0, 0.016, 0.060), (0.0, 0.018, 0.040), (0.002, 0.015, 0.026), (0.004, 0.018, 0.0), (0.0, 0.016, -0.026), (-0.006, 0.011, -0.050), (-0.016, 0.007, -0.078), (-0.014, 0.005, -0.104)]
    parts = [mesh.sweep(np.array(back), np.array((0.005, 0.0135, 0.0095, 0.0140, 0.0120, 0.0070, 0.0045, 0.0010)), 10)]
    for side in (-1, 1):
        for z, lead in ((0.018, 0.016), (-0.022, -0.014)):
            parts.append(mesh.sweep(np.array([(side * 0.008, 0.012, z), (side * 0.026, 0.014, z + lead * 0.4), (side * 0.034, 0.004, z + lead)]), np.array((0.0045, 0.0036, 0.0040)), 6))
        parts.append(mesh.sphere(0.0046, 8, 6).transformed(m3.translate(side * 0.0095, 0.024, 0.046)))
    return mesh.merge(parts)


def koi() -> mesh.MeshData:
    """A carp as long as a forearm, looking along z."""
    spine = [(0.0, 0.0, 0.17), (0.0, 0.0, 0.13), (0.0, 0.0, 0.06), (0.004, 0.0, -0.03), (0.008, 0.0, -0.11), (0.006, 0.0, -0.16)]
    body = mesh.sweep(np.array(spine), np.array((0.012, 0.036, 0.046, 0.042, 0.022, 0.009)), 12)
    t = np.linspace(0, 1, 5)
    fins = [strip(np.stack([side * 0.055 * t + side * 0.03, np.full(5, -0.004), 0.07 - 0.05 * t], axis=1), (0, 1, 0), 0.030 * np.sin(math.pi * (0.15 + 0.8 * t)), cols=1) for side in (-1, 1)]
    tail = [strip(np.stack([side * 0.045 * t ** 1.3 + 0.006, np.zeros(5), -0.15 - 0.075 * t], axis=1), (0, 1, 0), 0.030 * np.sin(math.pi * (0.2 + 0.75 * t)), cols=1) for side in (-1, 1)]
    return mesh.merge([body, *fins, *tail])


def frog() -> mesh.MeshData:
    """It fits on a saucer, and looks along z."""
    parts = [mesh.sphere(0.040, 14, 10).transformed(m3.translate(0, 0.026, 0) @ m3.scale(0.95, 0.62, 1.15)), mesh.sphere(0.030, 12, 8).transformed(m3.translate(0, 0.034, 0.034) @ m3.scale(1.08, 0.72, 0.92))]
    for side in (-1, 1):
        parts.append(mesh.sphere(0.0105, 10, 8).transformed(m3.translate(side * 0.021, 0.054, 0.036)))
        parts.append(mesh.sphere(0.022, 10, 8).transformed(m3.translate(side * 0.036, 0.016, -0.026) @ m3.rotate_y(side * 0.5) @ m3.scale(0.72, 0.66, 1.5)))
        parts.append(mesh.sweep(np.array([(side * 0.026, 0.020, 0.030), (side * 0.040, 0.012, 0.044), (side * 0.046, 0.003, 0.058)]), np.array((0.008, 0.006, 0.0075)), 6))
    return mesh.merge(parts)


def body(long: float, thick: float) -> mesh.MeshData:
    """What a butterfly or a dragonfly has between its wings."""
    z = np.linspace(0.5, -0.5, 6) * long
    return mesh.sweep(np.stack([np.zeros(6), np.zeros(6), z], axis=1), thick * np.array((0.5, 1.0, 1.1, 0.7, 0.6, 0.3)), 6)


LOOK = {                                             # how each of them is coloured
    "gecko": dict(base_color=(74, 140, 66), roughness=0.5), "frog": dict(base_color=(96, 168, 62), roughness=0.25, coat=0.6, coat_roughness=0.15),
    "koi": dict(base_color=(255, 255, 255), roughness=0.6, emissive=(70, 74, 80), emissive_strength=0.6, alpha_mode="blend", casts_shadow=False),
    "wing": dict(base_color=(255, 255, 255), roughness=0.6, double_sided=True, translucency=0.6), "body": dict(base_color=(30, 24, 22), roughness=0.5),
    "veil": dict(base_color=(190, 226, 255), roughness=0.1, double_sided=True, alpha=0.75, alpha_mode="blend", casts_shadow=False), "needle": dict(base_color=(36, 120, 190), roughness=0.2, coat=0.8),
    "leaf": dict(base_color=(190, 150, 46), roughness=0.55, double_sided=True, translucency=0.5),
}
NIGHT = {"frog": dict(base_color=(60, 130, 128), roughness=0.2, coat=0.7, coat_roughness=0.12), "wing": dict(base_color=(255, 255, 255), roughness=0.6, double_sided=True, emissive=(90, 90, 110), emissive_strength=0.8),
         "leaf": dict(base_color=(70, 110, 130), roughness=0.55, double_sided=True)}
BUTTERFLIES = ((255, 148, 30), (70, 150, 255))
KOIS = ((255, 255, 255), (255, 214, 150), (255, 150, 110), (255, 240, 220))


class Guests:
    """Their shapes on the graphics card, for one house."""

    def __init__(self, ctx, house: str):
        self.house = house
        x, y, z = art3d.LOOKS[house].sun[0]
        self.slant = x / y, z / y                    # how far to the side something has to be, for every metre it is high, to throw its shadow here
        self.disc = textures.Later(ctx, sf.glow(), repeat=False, bleed=False)
        made = {"wing": wing(0.055, 0.050), "body": body(0.045, 0.004), "leaf": wing(0.13, 0.07, 0.1), "sky": mesh.merge([wing(0.42, 0.20, 0.5), wing(0.42, 0.20, 0.5).transformed(m3.scale(-1, 1, 1)), body(0.5, 0.05)])}
        made |= {"palm": {"gecko": gecko()}, "lily": {"koi": koi(), "frog": frog(), "veil": wing(0.075, 0.018, 0.05), "needle": body(0.11, 0.0045)}, "night": {"frog": frog()}}[house]
        self.shapes = {k: mesh.Mesh(ctx, v) for k, v in made.items()}
        looks = {**LOOK, **(NIGHT if house == "night" else {})}
        self.skins = {k: Material(f"a guest's {k}", **looks[k]) for k in made if k in looks}
        self.skins["sky"] = Material("somebody over the roof", base_color=(0, 0, 0), double_sided=True, shadow_only=True)
        self.carp = None
        if "koi" in made:
            self.carp = self.skins["koi"].base_color_tex = textures.Later(ctx, sf.carp(), bleed=False)
        self.glow = Material("a firefly", alpha_mode="add", base_color=(0, 0, 0), emissive=(255, 255, 255), emissive_tex=self.disc, roughness=1.0, casts_shadow=False, soft=0.05)
        self.card = mesh.Mesh(ctx, mesh.plane(1.0, 1.0).transformed(m3.rotate_x(math.pi / 2)))               # (it stands up, and looks along z)

    @property
    def kept(self) -> list:
        return [self.disc, self.card, *([self.carp] if self.carp else []), *self.shapes.values()]

    def release(self) -> None:
        for thing in self.kept:
            thing.release()

    def draw(self, r, life: Life, cam) -> None:
        for name, places, tints in life.cast():
            if not places:
                continue
            at = np.array(places, F32)
            if name == "sky":
                at[:, 0, 3] += at[:, 1, 3] * self.slant[0]
                at[:, 2, 3] += at[:, 1, 3] * self.slant[1]
            r.draw_instanced(self.shapes[name], self.skins[name], at, None if tints is None else np.array([(*art3d.lin(c[:3]), c[3] if len(c) > 3 else 1.0) for c in tints], F32))
        lights = life.lights()
        if lights:
            v = np.asarray(cam.view())[:3, :3]
            at, size, tint = (np.array(x, np.float64) for x in zip(*lights, strict=True))
            r.draw_instanced(self.card, self.glow, fx3d.card_matrices(at, size, v[0], v[1], v[2], np.zeros(3)), tint.astype(F32))


# ---------------------------------------------------------------------------- what they are doing
def round_the_floor(s: float, off: float) -> tuple[float, float, float]:
    """A place ``s`` metres along a way round the floor, ``off`` metres from it: (x, z, which way that goes). It begins at the front, on the left."""
    w, d = WIDE + off, DEEP + off
    s %= 4 * (w + d)
    for (x, z), (dx, dz), far in (((-w, d), (1, 0), 2 * w), ((w, d), (0, -1), 2 * d), ((w, -d), (-1, 0), 2 * w), ((-w, -d), (0, 1), 2 * d)):
        if s < far:
            return x + dx * s, z + dz * s, math.atan2(dx, dz)
        s -= far
    return -w, d, math.pi / 2


class Life:
    """One game's visitors. ``calm``: they are there, but hold still, and nobody new comes."""

    def __init__(self, house: str, seed: int | None = None):
        self.house, self.rng = house, random.Random(seed)
        rng = self.rng
        self.t = 0.0
        self.sky: list = []                          # shadows over the floor: [from, to, how high, seconds, how long it takes, how fast it beats]
        self.leaves: list = []                       # leaves coming down: [x, z, seconds, turn]
        self.news: list = []                         # what the effects should show: (what, x, z)
        self.flies = [self._fly(i) for i in range(2)] if house != "lily" else []
        self.gecko = [rng.uniform(1.0, 6.0), 0.0, 1.0] if house == "palm" else None          # where it is, how far it still runs, and which way
        self.kois = [[rng.uniform(0, 20), 0.34 + 0.24 * i, (-1) ** i * rng.uniform(0.16, 0.26), 0.0] for i in range(4)] if house == "lily" else []          # where, how far from the floor, how fast, seconds since it came up
        self.frogs = [self._frog(i) for i in range(2)] if house != "palm" else []
        self.dragonfly = [rng.choice((-1, 1)), 0.0, 9.0] if house == "lily" else None        # which side, where along it, seconds since it came by
        self.sparks = [self._spark(i) for i in range(28)] if house == "night" else []

    # ------------------------------------------------------------------ who begins where
    def _spot(self, i: int = 0) -> tuple[float, float, float]:
        """Somewhere in the beds, at the left or at the right."""
        side = (-1) ** i
        return side * (WIDE + self.rng.uniform(0.45, 1.0)), self.rng.uniform(0.30, 0.42), self.rng.uniform(-DEEP * 0.8, DEEP * 0.8)

    def _spark(self, i: int) -> tuple:
        """Where a firefly hovers, and when it is its turn to shine: most of them beside the floor, and some behind it."""
        rng = self.rng
        if i % 4 == 3:
            return rng.uniform(-WIDE, WIDE), rng.uniform(0.45, 0.60), -DEEP - rng.uniform(0.12, 0.32), rng.uniform(0, math.tau)
        return (-1) ** i * (WIDE + rng.uniform(0.28, 0.66)), rng.uniform(0.45, 0.68), rng.uniform(-DEEP, DEEP * 0.8), rng.uniform(0, math.tau)

    def _fly(self, i: int) -> dict:
        at = self._spot(i)
        return dict(side=i, at=at, to=at, t=9.0, long=1.0, rest=self.rng.uniform(1.5, 5.0), turn=self.rng.uniform(0, math.tau), beat=0.0)

    def _leaf_to_sit_on(self, side: int) -> tuple[float, float]:
        return side * (WIDE + self.rng.uniform(0.40, 0.85)), self.rng.uniform(-DEEP * 0.75, DEEP * 0.75)

    def _frog(self, i: int) -> dict:
        x, z = self._leaf_to_sit_on(-1 if i else 1)
        return dict(at=(x, z), to=(x, z), t=9.0, puff=9.0, turn=math.atan2(-x, -z), side=-1 if x < 0 else 1)

    # ------------------------------------------------------------------ somebody is heard
    def heard(self, name: str, pan: float, calm: bool = False) -> float:
        """Somebody is about to be heard: let it be seen, and say from where it is heard (-1: left, 1: right)."""
        side = -1 if pan < 0 else 1
        rng = self.rng
        if name == "gecko" and self.gecko is not None:
            if not calm:
                self.gecko[1:] = rng.uniform(0.5, 1.1), rng.choice((-1.0, 1.0))
            return self._pan(round_the_floor(self.gecko[0], KERB / 2)[0])
        if name == "frog" and self.frogs:
            one = min(self.frogs, key=lambda f: abs(f["side"] - side))
            one["puff"] = 0.0
            return self._pan(one["at"][0])
        if calm:
            return pan
        if name in ("bird", "owl"):
            slow, high, z = (2.6, 2.9, rng.uniform(-1.2, 0.8)) if name == "owl" else (rng.uniform(0.95, 1.3), 2.7, rng.uniform(-1.8, 1.4))
            self.sky.append([(side * 6.5, z), (-side * 6.5, z + rng.uniform(-1.6, 1.6)), high, 0.0, slow, 3.0 if name == "owl" else 9.0, 1.6 if name == "owl" else 0.75])
        elif name == "leaf":
            x = side * (WIDE + rng.uniform(0.35, 0.80))                  # (beside the floor: in front of it one would see it come down over the last rows)
            self.leaves.append([x, rng.uniform(-DEEP, DEEP * 0.5), 0.0, rng.uniform(0, math.tau)])
            return self._pan(x)
        elif name == "fish" and self.kois:
            one = min(self.kois, key=lambda k: math.dist(round_the_floor(k[0], k[1])[:2], (side * 4.0, -0.5)))         # (one that can be seen)
            one[3] = 0.0
            x, z, _t = round_the_floor(one[0], one[1])
            self.news.append(("fish", x, z, 0.28))
            return self._pan(x)
        elif name == "wings" and self.dragonfly is not None:
            self.dragonfly[:] = side, rng.uniform(-0.6, 0.6), 0.0
        elif name in ("plink", "drop"):
            x, z = side * (WIDE + rng.uniform(0.3, 0.9)), rng.uniform(-DEEP, DEEP)
            self.news.append((name, x, z, 0.0))
            return self._pan(x)
        return pan

    @staticmethod
    def _pan(x: float) -> float:
        return max(-0.8, min(0.8, 0.7 * x / WIDE))

    def scare(self) -> None:
        """Something loud has happened: whoever has wings is off."""
        for f in self.flies:
            f["rest"] = 0.0
        if self.gecko is not None:
            self.gecko[1:] = 1.4, 1.0
        for f in self.frogs:
            self._leap(f)

    def _leap(self, f: dict) -> None:
        x, z = self._leaf_to_sit_on(f["side"])
        f["at"], f["to"], f["t"] = f["to"], (x, z), 0.0
        f["turn"] = math.atan2(x - f["at"][0], z - f["at"][1])

    # ------------------------------------------------------------------ frame
    def step(self, dt: float, calm: bool = False) -> list:
        """Everything goes on. What the effects should show now: (what, x, z)."""
        self.news = [(what, x, z, t - dt) for what, x, z, t in self.news]
        now, self.news = [n[:3] for n in self.news if n[3] <= 0.0], [n for n in self.news if n[3] > 0.0]
        if calm:
            return []
        self.t += dt
        for one in self.sky:
            one[3] += dt
        for one in self.leaves:
            one[2] += dt
        self.sky = [s for s in self.sky if s[3] < s[4]]
        self.leaves = [f for f in self.leaves if f[2] < 5.0]
        for f in self.flies:
            self._flutter(f, dt)
        if self.gecko is not None and self.gecko[1] > 0.0:
            go = min(self.gecko[1], dt * 1.7)
            self.gecko[0] += go * self.gecko[2]
            self.gecko[1] -= go
        for k in self.kois:
            k[0] += k[2] * dt * (1.0 + 0.5 * math.sin(self.t * 0.7 + k[1] * 9))
            k[3] += dt
        for f in self.frogs:
            f["puff"] += dt
            f["t"] += dt
            if 0.42 <= f["t"] < 0.42 + dt:
                now.append(("splash" if self.house == "lily" else "land", *f["to"]))
                f["at"] = f["to"]
            if f["puff"] > 1.5 and f["puff"] - dt <= 1.5 and self.rng.random() < 0.45:
                self._leap(f)
        if self.dragonfly is not None:
            self.dragonfly[2] += dt
        return now

    def _flutter(self, f: dict, dt: float) -> None:
        f["t"] += dt
        if f["t"] >= f["long"]:
            f["at"] = f["to"]
            f["rest"] -= dt
            f["beat"] += dt * 2.2
            if f["rest"] <= 0.0:
                f["to"], f["t"], f["long"], f["rest"] = self._spot(f["side"]), 0.0, self.rng.uniform(1.6, 2.6), self.rng.uniform(2.0, 6.0)
                f["turn"] = math.atan2(f["to"][0] - f["at"][0], f["to"][2] - f["at"][2])
        else:
            f["beat"] += dt * 30.0

    # ------------------------------------------------------------------ where everybody is
    def cast(self) -> list:
        """(shape, [where], [colours] or None) for everybody who is to be seen."""
        out = []
        if self.flies:
            wings, bodies, tints = [], [], []
            for f, colour in zip(self.flies, BUTTERFLIES if self.house == "palm" else ((210, 220, 255), (170, 160, 230)), strict=True):
                k = ease(f["t"] / f["long"])
                x, y, z = ((1 - k) * a + k * b for a, b in zip(f["at"], f["to"], strict=True))
                air = math.sin(math.pi * min(1.0, k))
                y += 0.34 * air + 0.03 * air * math.sin(self.t * 9.0)
                x += 0.10 * air * math.sin(self.t * 5.0 + f["side"] * 2)
                lift = 0.95 * (0.5 + 0.5 * math.sin(f["beat"])) + 0.12
                at = m3.translate(x, y, z) @ m3.rotate_y(f["turn"]) @ m3.rotate_x(0.35) @ m3.scale(1.35)
                bodies.append(at)
                wings += [at @ m3.rotate_z(lift), at @ m3.scale(-1, 1, 1) @ m3.rotate_z(lift), at @ m3.translate(0, 0, -0.022) @ m3.rotate_z(lift) @ m3.scale(0.75), at @ m3.translate(0, 0, -0.022) @ m3.scale(-1, 1, 1) @ m3.rotate_z(lift) @ m3.scale(0.75)]
                tints += [colour] * 4
            out += [("wing", wings, tints), ("body", bodies, None)]
        if self.gecko is not None:
            x, z, way = round_the_floor(self.gecko[0], KERB / 2)
            runs = self.gecko[1] > 0.0
            way += (0.0 if self.gecko[2] > 0 else math.pi) + (0.22 * math.sin(self.t * 42.0) if runs else 0.35 * math.sin(self.t * 0.6) ** 3)
            out.append(("gecko", [m3.translate(x, TOP, z) @ m3.rotate_y(way) @ m3.scale(1.55)], None))
        if self.kois:
            places, tints = [], []                   # (they are under the water: drawn flat on it, and hardly to be seen until they come up)
            for (s, off, speed, up), colour in zip(self.kois, KOIS, strict=True):
                x, z, way = round_the_floor(s, off)
                rise = math.exp(-((up - 0.35) / 0.28) ** 2)
                tints.append((*colour, 0.55 + 0.40 * rise))
                places.append(m3.translate(x, WATER + 0.003, z) @ m3.rotate_y(way + (0.0 if speed > 0 else math.pi) + 0.16 * math.sin(self.t * (4.0 + 8.0 * rise) + off * 7)) @ m3.scale(1.5, 0.05, 1.5))
            out.append(("koi", places, tints))
        if self.frogs:
            places = []
            for f in self.frogs:
                k = min(1.0, f["t"] / 0.42)
                x, z = ((1 - k) * a + k * b for a, b in zip(f["at"], f["to"], strict=True))
                puff = math.sin(min(1.0, f["puff"] / 0.9) * math.pi * 2) ** 2 if f["puff"] < 0.9 else 0.0
                long = 1.0 + 0.35 * math.sin(math.pi * k)
                places.append(m3.translate(x, 0.02 + 0.22 * math.sin(math.pi * k), z) @ m3.rotate_y(f["turn"]) @ m3.scale(1.8 * (1 + 0.14 * puff), 1.8 * (1 + 0.18 * puff), 1.8 * long))
            out.append(("frog", places, None))
        if self.dragonfly is not None and self.dragonfly[2] < 3.2:
            side, along, t = self.dragonfly
            come, go = ease(t / 0.5), ease((t - 2.6) / 0.6)
            x = side * (WIDE + 0.55 + 2.2 * (1 - come) + 2.6 * go) + 0.02 * math.sin(t * 9)
            at = m3.translate(x, 0.34 + 0.02 * math.sin(t * 7), along + 0.5 * ease((t - 1.2) / 0.25)) @ m3.rotate_y(0.6 * side) @ m3.scale(1.5)
            out += [("needle", [at], None), ("veil", [at @ m3.translate(0, 0.004, 0.022 - 0.02 * j) @ m3.scale(s, 1, 1) @ m3.rotate_z(0.25 * math.sin(t * 190 + j)) for j in (0, 1) for s in (-1, 1)], None)]
        if self.leaves:
            places = []
            for x, z, t, turn in self.leaves:
                k = min(1.0, t / 1.5)
                swing = math.sin(t * 4.2) * 0.16 * (1 - k)
                places.append(m3.translate(x + swing * 0.5, 1.5 * (1 - k) ** 1.2 + 0.14, z) @ m3.rotate_y(turn + 0.6 * k) @ m3.rotate_z(swing * 4) @ m3.scale(min(1.0, (5.0 - t) / 0.5)))
            out.append(("leaf", places, None))
        if self.sky:
            places = []
            for (x0, z0), (x1, z1), high, t, long, beat, size in self.sky:
                k = t / long
                flap = 1.0 - 0.38 * (0.5 + 0.5 * math.sin(t * beat * 2.2)) * (1.0 if k < 0.55 else 0.3)
                places.append(m3.translate(x0 + (x1 - x0) * k, high, z0 + (z1 - z0) * k) @ m3.rotate_y(math.atan2(x1 - x0, z1 - z0)) @ m3.scale(size * flap, size, size))
            out.append(("sky", places, None))
        return out

    def lights(self) -> list:
        """(where, how big, linear light) for everybody who glows."""
        out = []
        for x, high, z, when in self.sparks:
            x += 0.12 * math.sin(self.t * 0.53 + when)
            z += (0.30 if abs(x) > WIDE + 0.2 else 0.06) * math.sin(self.t * 0.37 + when * 2)
            k = max(0.0, math.sin(self.t * 1.3 + when)) ** 1.6
            if k > 0.02:
                out.append(((x, high + 0.10 * math.sin(self.t * 0.9 + when), z), 0.46, (*(c * k for c in art3d.lin((206, 255, 96), 6.0)), 1.0)))
        return out
