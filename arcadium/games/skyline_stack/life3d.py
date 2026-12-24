"""Who else is up here: the pigeons on the square, whoever flies past, what the wind carries, and lightning in far clouds.

Whoever is heard is seen: a helicopter over the roofs, pigeons, swifts, an airliner over the clouds, a jet
that draws its line across them, a satellite. All of them pass behind the tower and well below its roof, never in front of
the floor you are watching. ``Fauna`` holds the pieces, ``Life`` says who is about and where. It has its own random numbers,
keeps away with reduced motion, and thins out with the Particles setting.

A unit is a little over five and a half metres. Birds are drawn a little larger than they are, or nobody would see them.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.figure import Figure
from ...engine.fx3d import Pool, card_matrices, streak_matrices
from ...engine.material import Material
from . import art3d, city3d, rules, world3d
from .art3d import lin

F32 = np.float32
PIGEONS = 22                                         # on the square, before anything is built
# who comes when something is heard: what it is, how many, how long it takes across the picture (seconds), how far beyond the tower
# it passes and how far over the middle of the picture (degrees)
FLYERS = {"sk_copter": ("copter", 1, 8.5, 10.0, 11.8), "sk_pigeons": ("bird", 9, 5.0, 9.0, 11.0), "sk_swifts": ("bird", 7, 4.2, 20.0, 6.0),
          "sk_liner": ("liner", 1, 8.0, 32.0, 7.0), "sk_jet": ("jet", 1, 6.5, 74.0, 8.5), "sk_beep": ("probe", 1, 13.0, 58.0, 5.5)}
WINGBEAT = {"sk_pigeons": 34.0, "sk_swifts": 46.0}
# what is in the air at each height: how many, their colour, how bright, how large, how long a streak, which way it goes (units a second)
ADRIFT = {"street": (420, (176, 200, 240), 0.2, 0.0045, 0.3, (0.9, -8.5, 0.5)), "rooftops": (44, (255, 214, 160), 0.8, 0.013, 0.0, (0.75, 0.12, 0.4)),
          "clouds": (40, (255, 236, 220), 0.7, 0.012, 0.0, (1.5, 0.05, 0.7)), "high": (90, (196, 220, 255), 1.5, 0.011, 0.0, (3.2, -0.35, 1.3)),
          "space": (46, (226, 232, 255), 1.1, 0.009, 0.0, (0.05, 0.02, 0.03))}
ROOM = np.array((26.0, 15.0, 26.0))                  # the box round the middle of the picture that they fill
BOLT = 0.62                                          # seconds a flash of lightning takes: two flickers, no more


def sheet(points, triangles) -> mesh.MeshData:
    """A thin flat thing (a wing) from its corners."""
    p, tri = F32(points), np.asarray(triangles).reshape(-1)
    return mesh.MeshData(p[tri], None, p[tri][:, [0, 2]] * 4.0, np.arange(len(tri)))


class Fauna(Figure):
    """The pieces. Everyone looks along -z, with the right wing along +x. Birds are 1 across, machines are in units."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        from ...engine import textures

        base, glows = city3d.paint_pictures()
        self.pictures = [None if ctx is None else textures.Later(ctx, p, bleed=False, nearest=True, repeat=False, name="paint") for p in (base, glows)]
        self.paint = Material("machine", roughness=0.45, base_color_tex=self.pictures[0], emissive=(255, 255, 255), emissive_strength=3.0, emissive_tex=self.pictures[1])
        self.down = Material("feathers", roughness=0.85, double_sided=True, casts_shadow=False)
        self.feet = Material("feathers", roughness=0.85)                     # (those on the ground have a shadow)
        # a bird from above: a body with a tail, and swept wings that beat from the shoulder
        self.bird = self.mk(sheet([(0, 0, -0.34), (0.07, 0.02, -0.2), (0.085, 0.03, 0.05), (0.03, 0, 0.22), (0.08, 0, 0.36), (-0.08, 0, 0.36), (-0.03, 0, 0.22), (-0.085, 0.03, 0.05), (-0.07, 0.02, -0.2)],
                                  [(0, 1, 8), (1, 2, 8), (2, 7, 8), (2, 3, 7), (3, 6, 7), (3, 4, 5), (3, 5, 6)]))
        plume = [(0.04, 0, -0.16), (0.26, 0, -0.2), (0.5, 0, 0.04), (0.25, 0, 0.0), (0.04, 0, 0.1)]
        self.plumes = [self.mk(sheet([(x * s, y, z) for x, y, z in plume], [(0, 1, 4), (1, 3, 4), (1, 2, 3)])) for s in (1, -1)]
        # and one that walks: 1 long
        self.pigeon = self.mk(mesh.merge([
            mesh.sphere(0.5, 10, 7).transformed(m3.translate(0, 0.42, 0.05) @ m3.rotate_x(-0.25) @ m3.scale(0.42, 0.44, 0.86)),
            mesh.sphere(0.5, 8, 6).transformed(m3.translate(0, 0.62, -0.32) @ m3.rotate_x(-0.5) @ m3.scale(0.26, 0.42, 0.3)),
            mesh.sphere(0.5, 8, 6).transformed(m3.translate(0, 0.8, -0.42) @ m3.scale(0.25, 0.26, 0.3)),
            mesh.box(0.2, 0.05, 0.42).transformed(m3.translate(0, 0.4, 0.55) @ m3.rotate_x(-0.2))]))
        self.machines = {"copter": self.mk(copter()), "liner": self.mk(liner()), "jet": self.mk(liner(0.6)), "probe": self.mk(probe())}
        self.blades = self.mk(mesh.box(3.6, 0.012, 0.09).transformed(m3.translate(0, 0.86, -0.1)))

    @property
    def things(self) -> list:
        return [*(p for p in self.pictures if p is not None), *self.pieces]

    def release(self) -> None:
        super().release()
        for p in self.pictures:
            if p is not None:
                p.release()


def _along(profile, sides: int = 10) -> mesh.MeshData:
    """A tube that lies along z: (z, radius across, radius up and down) from the back to the front."""
    return mesh.tube(profile, sides).transformed(m3.rotate_x(-math.pi / 2))


def copter() -> mesh.MeshData:
    """A small helicopter, seen from above: a cabin with a lit nose, a tail, and skids. Its blades are apart."""
    q = city3d.Parts()
    q.add(_along([(-0.62, 0.06, 0.08), (-0.4, 0.28, 0.27), (0.1, 0.34, 0.34), (0.5, 0.28, 0.28), (0.8, 0.1, 0.12)]), "red", 0, 0.42, 0, 1, 1, 1)
    q.add(_along([(-1.95, 0.035, 0.04), (-0.5, 0.09, 0.1)], 7), "white", 0, 0.5, 0)
    q.box(0, 0.46, -0.62, 0.42, 0.18, 0.26, "black")
    q.box(0, 0.42, 1.86, 0.03, 0.42, 0.2, "white")
    q.box(0, 0.76, -0.1, 0.07, 0.1, 0.07, "steel")
    for s in (-1, 1):
        q.box(s * 0.3, 0.0, 0.0, 0.035, 0.03, 1.2, "steel")
        for z in (-0.3, 0.3):
            q.box(s * 0.28, 0.03, z, 0.025, 0.16, 0.025, "steel")
    q.add(mesh.sphere(0.055, 8, 6), "lamp", 0, 0.2, -0.75)
    return q.mesh()


def liner(size: float = 1.0) -> mesh.MeshData:
    """An airliner with its cabin lit: nine units long."""
    q = city3d.Parts()
    body = _along([(-4.4, 0.05, 0.05), (-3.0, 0.24, 0.26), (-1.8, 0.35, 0.35), (3.2, 0.35, 0.35), (4.0, 0.22, 0.24), (4.5, 0.06, 0.07)], 12)
    q.add(body, "white", 0, 0, 0)
    for s in (-1, 1):
        wing = mesh.loft([[(s * x, 0.03 * h + y, z) for z, h in ((a, 0), ((a + b) / 2, 1), (b, 0), ((a + b) / 2, -1))] for x, y, a, b in ((0.2, -0.12, -0.9, 0.9), (1.6, 0.0, -0.05, 1.05), (4.2, 0.22, 1.35, 1.8))])
        tail = mesh.loft([[(s * x, 0.02 * h + 0.1, z) for z, h in ((a, 0), ((a + b) / 2, 1), (b, 0), ((a + b) / 2, -1))] for x, a, b in ((0.1, 3.4, 4.1), (1.5, 4.05, 4.4))])
        q.add(wing, "concrete")
        q.add(tail, "concrete")
        q.add(_along([(-0.5, 0.16, 0.16), (0.2, 0.18, 0.18), (0.5, 0.1, 0.1)], 8), "white", s * 1.5, -0.26, -0.25)
        q.box(s * 0.33, 0.05, 0.2, 0.05, 0.05, 5.4, "warm")
    fin = mesh.loft([[(0.02 * h, y, z) for z, h in ((a, 0), ((a + b) / 2, 1), (b, 0), ((a + b) / 2, -1))] for y, a, b in ((0.2, 3.2, 4.2), (1.5, 4.1, 4.6))])
    q.add(fin, "red")
    return q.mesh() if size == 1.0 else q.mesh().transformed(m3.scale(size, size, size))


def probe() -> mesh.MeshData:
    """A satellite: a gold box between its two blue panels, and a dish that looks down."""
    q = city3d.Parts()
    q.box(0, -0.3, 0, 0.55, 0.6, 0.55, "amber")
    for s in (-1, 1):
        q.box(s * 0.5, -0.02, 0, 0.5, 0.04, 0.04, "steel")
        for k in range(3):
            q.box(s * (1.05 + 0.62 * k), -0.01, 0, 0.58, 0.02, 0.9, "pool")
    q.add(mesh.tube([(0, 0.06, 0.06), (0.16, 0.34, 0.34), (0.18, 0.34, 0.34)], 14), "white", 0, 0.3, 0)
    return q.mesh()


def flash(t: float) -> float:
    """How bright a cloud with lightning in it is, ``t`` seconds on (0-1): two flickers, soft at their edges."""
    if not 0.0 <= t < BOLT:
        return 0.0
    first, second = math.exp(-((t - 0.09) / 0.05) ** 2), math.exp(-((t - 0.36) / 0.09) ** 2)
    return min(1.0, 0.7 * first + second)


class Life:
    """Who is about, from the street to the edge of space."""

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density                       # the player's Particles setting
        self.rng = rng = np.random.default_rng(seed)
        self.t = 0.0
        self.birds: np.ndarray | None = self._perched(round(PIGEONS * min(1.0, density)))     # on the square: x, z, heading, own time
        self.up: float | None = None                 # seconds since they were frightened off
        self.flight: list = []                       # who is passing: dicts
        self.trail = Pool(280, drag=0.0)             # what the jet leaves behind it
        self.bolt: tuple | None = None               # lightning: (seconds, layer of the clouds)
        self.specks = {k: rng.random((v[0], 3)) for k, v in ADRIFT.items()}
        self.meteor = [8.0, None]                    # seconds until the next one, or its own time and way

    def _perched(self, n: int) -> np.ndarray:
        """Pigeons, all over the site: nothing stands there yet but the first floor."""
        rng, out = self.rng, []
        while len(out) < n:
            x, z = rng.uniform(-4.5, 4.5, 2)
            if max(abs(x), abs(z)) > 2.35 and all(math.hypot(x - q[0], z - q[1]) > 0.2 for q in out):
                out.append((x, z, rng.uniform(0, math.tau), rng.uniform(0, 9)))
        return np.array(out).reshape(-1, 4)

    # ------------------------------------------------------------------ what happens
    def scatter(self) -> None:
        """Something heavy landed: every pigeon on the square is somewhere else."""
        if self.up is None:
            self.up = 0.0

    def heard(self, what: str, climb: float, cam, side: float = 1.0) -> None:
        """Something was heard: here it comes."""
        if what == "sk_thunder" and self.bolt is None:
            self.bolt = (0.0, int(self.rng.integers(1, 4)))
        if what not in FLYERS or cam is None or any(f["what"] == what for f in self.flight):
            return
        kind, n, takes, far, high = FLYERS[what]
        rng = self.rng
        eye, d = np.asarray(cam.position, float), np.subtract(cam.target, cam.position)
        level = math.hypot(d[0], d[2])
        ahead = np.array((d[0], 0.0, d[2])) / level
        mid = eye + ahead * (level + far)
        mid[1] = eye[1] + math.tan(math.atan2(d[1], level) + math.radians(high)) * (level + far)
        go = np.array((-ahead[2], 0.0, ahead[0])) * (-1.0 if side > 0 else 1.0)              # from the side it was heard on
        many = max(1, round(n * min(1.0, self.density))) if kind == "bird" else 1
        spread = [(rng.uniform(-1.6, 1.6), rng.uniform(-0.45, 0.45), rng.uniform(-0.8, 0.8), rng.uniform(0, 9)) for _ in range(many)]
        self.flight.append({"what": what, "kind": kind, "mid": mid, "go": go, "half": 0.62 * math.dist(mid, eye), "takes": takes, "t": 0.0, "spread": np.array(spread), "wait": 0.0})

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, climb: float, calm: bool = False) -> None:
        if calm:
            self.birds, self.flight, self.bolt = None, [], None
            self.trail.clear()
            return
        self.t += dt
        if self.up is not None:
            self.up += dt
            if self.up > 4.0:
                self.birds = None
        for f in self.flight:
            f["t"] += dt
            if f["kind"] == "jet":
                f["wait"] -= dt
                while f["wait"] <= 0.0:
                    at = self.where(f, -f["wait"]) - f["go"] * 3.2
                    self.trail.spawn(at + self.rng.normal(0, 0.05, 3), (0, 0, 0), 6.0, 0.7, (*lin((214, 226, 255), 0.24), 1.0), grow=0.17)
                    f["wait"] += 0.023
        self.flight = [f for f in self.flight if f["t"] < f["takes"]]
        self.trail.update(dt)
        if self.bolt is not None:
            t = self.bolt[0] + dt
            self.bolt = None if t >= BOLT else (t, self.bolt[1])
        if rules.between(climb)[1] == "space" and climb > rules.HEIGHTS["space"] - 2:
            self._meteors(dt)

    def _meteors(self, dt: float) -> None:
        """Now and then something burns up far below."""
        left, way = self.meteor
        if way is None:
            self.meteor[0] = left - dt
            if self.meteor[0] <= 0.0:
                self.meteor = [0.0, self.rng.uniform((-0.7, 0.05, 0.0), (0.7, 0.5, 1.0))]
        else:
            self.meteor[0] = left + dt
            if self.meteor[0] > 0.9:
                self.meteor = [float(self.rng.uniform(9.0, 20.0)), None]

    @staticmethod
    def where(f: dict, ago: float = 0.0) -> np.ndarray:
        """Where somebody who is passing is just now, or was a moment ago."""
        k = (f["t"] - ago) / f["takes"] * 2.0 - 1.0
        return f["mid"] + f["go"] * (k * f["half"])

    def lightning(self) -> tuple | None:
        """Which layer of the clouds is lit from within, and how brightly."""
        return None if self.bolt is None else (self.bolt[1], flash(self.bolt[0]))

    # ------------------------------------------------------------------ the picture
    def draw(self, r, beasts: Fauna, bits, cam, climb: float, calm: bool = False) -> None:
        if calm:
            return
        now = world3d.air(climb)
        down = world3d.depth(climb, cam)
        self._square(r, beasts, now, down)
        turn = np.asarray(cam.view(), np.float64)[:3, :3]
        lamps: list = []                             # (place, size, colour) of the lights that blink
        for f in self.flight:
            self._passing(r, beasts, f, lamps)
        idx = self.trail.alive
        if len(idx):
            tints = self.trail.color[idx].copy()
            tints[:, :3] *= (np.minimum(1.0, self.trail.fade(idx) * 1.4) ** 2)[:, None]
            r.draw_instanced(bits.card, bits.spark, card_matrices(self.trail.pos[idx], self.trail.scale[idx], turn[0], turn[1], turn[2], np.zeros(3)), tints)
        if lamps:
            at, size, tints = (np.array(v, float) for v in zip(*lamps, strict=True))
            r.draw_instanced(bits.card, bits.spark, card_matrices(at, size, turn[0], turn[1], turn[2], np.zeros(3)), F32(tints))
        self._adrift(r, bits, cam, now, turn)
        self._meteor(r, bits, cam, now)

    def _square(self, r, beasts: Fauna, now, down: float) -> None:
        """The pigeons: they walk about and peck, and then they are gone."""
        if self.birds is None or not len(self.birds) or now.share("street") <= 0.0:
            return
        x, z, turn, own = self.birds.T
        grey = np.tile(F32([(*lin((186, 190, 206)), 1.0)]), (len(x), 1))
        grey[:, :3] *= F32(0.7 + 0.8 * ((own * 7.3) % 1.0) ** 2)[:, None]
        if self.up is None:
            step = np.floor(self.t * 0.7 + own)      # a few steps, a look round, a peck
            part = (self.t * 0.7 + own) % 1.0
            way = turn + 1.9 * np.sin(step * 2.4 + own * 5)
            walk = 0.16 * np.minimum(1.0, part * 2.5) * np.sin(step * 1.7 + own)
            peck = np.where(np.sin(step * 3.1 + own * 3) > 0.1, np.maximum(0.0, np.sin(part * math.tau * 2.0)), 0.0) * 0.75
            r.draw_instanced(beasts.pigeon, beasts.feet, _facing(np.stack([x - np.sin(way) * walk, np.full_like(x, 0.006 - down), z - np.cos(way) * walk], axis=1), way, 0.2, -peck), grey)
            return
        t = np.maximum(0.0, self.up - 0.02 * own)    # off, in every direction but through the tower, and up
        out = np.arctan2(x, z) + 0.5 * np.sin(own * 3) + 0.35 * t
        far = 1.3 * t + 1.1 * t * t
        at = np.stack([x + np.sin(out) * far, 0.06 + 1.6 * t + 0.5 * t * t - down, z + np.cos(out) * far], axis=1)
        self._wings(r, beasts, at, out + math.pi, np.full_like(x, 0.36), self.up * 38.0 + own, grey)

    def _wings(self, r, beasts: Fauna, at, heading, size, beat, tints) -> None:
        body = _facing(at, heading, size)
        r.draw_instanced(beasts.bird, beasts.down, body, tints)
        for s, data in zip((1, -1), beasts.plumes, strict=True):
            a = np.sin(beat) * 0.95 + 0.15
            flap = np.tile(np.eye(4), (len(at), 1, 1))
            flap[:, 0, 0] = flap[:, 1, 1] = np.cos(a)
            flap[:, 0, 1], flap[:, 1, 0] = -s * np.sin(a), s * np.sin(a)
            r.draw_instanced(data, beasts.down, body @ flap, tints)

    def _passing(self, r, beasts: Fauna, f: dict, lamps: list) -> None:
        at = self.where(f)
        heading = math.atan2(-f["go"][0], -f["go"][2])
        k = f["t"] / f["takes"]
        if f["kind"] == "bird":
            q = f["spread"]
            side = np.array((-f["go"][2], 0.0, f["go"][0]))
            town = f["what"] == "sk_pigeons"
            places = at + f["go"] * q[:, :1] * 1.3 + side * q[:, 2:3] * 1.5 + np.array((0.0, 1.0, 0.0)) * (q[:, 1:2] + 0.12 * np.sin(self.t * 1.7 + q[:, 3:4]))
            tone = (196, 200, 214) if town else (40, 34, 58)
            glide = np.where(np.sin(self.t * 1.3 + q[:, 3]) > 0.55, 0.25, 1.0)
            self._wings(r, beasts, places, np.full(len(q), heading), np.full(len(q), 0.42 if town else 0.62), (self.t * WINGBEAT[f["what"]] + q[:, 3] * 5) * glide, np.tile(F32([(*lin(tone), 1.0)]), (len(q), 1)))
            return
        roll = {"copter": 0.05 * math.sin(self.t * 1.1), "probe": 0.35, "liner": 0.03, "jet": 0.0}[f["kind"]]
        pitch = -0.13 if f["kind"] == "copter" else 0.0
        size = 0.62 if f["kind"] in ("copter", "liner") else 1.0
        m = m3.translate(*at) @ m3.rotate_y(heading) @ m3.rotate_z(roll) @ m3.rotate_x(pitch) @ m3.scale(size, size, size)
        r.draw(beasts.machines[f["kind"]], beasts.paint, m)
        spot = lambda x, y, z: tuple((m @ np.array((x, y, z, 1.0)))[:3])  # noqa: E731
        blink = lambda every, shift=0.0: math.exp(-(((self.t / every + shift) % 1.0) / 0.12) ** 2)  # noqa: E731
        if f["kind"] == "copter":
            for a in (0.0, math.pi / 2):
                r.draw(beasts.blades, beasts.paint, m @ m3.rotate_y(self.t * 31.0 + a))
            lamps += [(spot(0, 0.9, 1.95), 0.5, (*lin((255, 60, 40), 7.0 * blink(1.1)), 1.0)), (spot(0, 0.2, -0.8), 0.42, (*lin((255, 226, 170), 2.4), 1.0))]
        elif f["kind"] in ("liner", "jet"):
            much, wide = (1.0, 4.2) if f["kind"] == "liner" else (0.6, 2.5)
            lamps += [(spot(wide, 0.25 * much, 1.7 * much), 0.7, (*lin((60, 255, 120), 2.0), 1.0)), (spot(-wide, 0.25 * much, 1.7 * much), 0.7, (*lin((255, 50, 40), 2.4), 1.0)),
                      (spot(0, 0.5 * much, 0.6 * much), 1.5, (*lin((255, 255, 255), 6.0 * blink(1.3)), 1.0)), (spot(0, 0, 4.7 * much), 0.8, (*lin((255, 255, 255), 5.0 * blink(1.3, 0.5)), 1.0))]
        else:                                        # it catches the sun once on its way
            lamps += [(spot(0, 0.3, 0), 1.5, (*lin((255, 244, 220), 2.6 * math.exp(-((k - 0.42) / 0.05) ** 2)), 1.0)), (spot(0, -0.35, 0), 0.4, (*lin((255, 70, 50), 4.0 * blink(1.6)), 1.0))]

    def _adrift(self, r, bits, cam, now, turn) -> None:
        """Drizzle, fluff, mist, ice or dust: whatever this height has in its air."""
        to = np.asarray(cam.target, float)
        for key in {now.a.key, now.b.key}:
            share = now.share(key)
            _n, colour, bright, size, long, way = ADRIFT[key]
            u = self.specks[key][: round(len(self.specks[key]) * min(1.0, self.density))]
            if share <= 0.02 or not len(u):
                continue
            own = u[:, 2] * 40.0
            at = u * ROOM + np.array(way) * self.t * (0.75 + 0.5 * u[:, 1:2])
            if not long:
                at += np.stack([np.sin(self.t * 0.7 + own), np.sin(self.t * 0.9 + own * 2), np.cos(self.t * 0.6 + own)], axis=1) * 0.3
            at = (at - to + ROOM / 2) % ROOM - ROOM / 2
            edge = np.clip((1.0 - np.abs(at) / (ROOM / 2)).min(axis=1) * 5.0, 0.0, 1.0)       # none comes or goes in plain view
            shine = edge * share * bright * (1.0 if long else 0.55 + 0.45 * np.sin(self.t * 2.1 + own * 3))
            tints = np.ones((len(u), 4), F32)
            tints[:, :3] = np.array(lin(colour)) * shine[:, None]
            if long:
                r.draw_instanced(bits.stick, bits.glow, streak_matrices(at + to, np.tile(way, (len(u), 1)), np.full(len(u), long), np.full(len(u), size), np.zeros(3)), tints)
            else:
                r.draw_instanced(bits.card, bits.spark, card_matrices(at + to, np.full(len(u), size * 2.4), turn[0], turn[1], turn[2], np.zeros(3)), tints)

    def _meteor(self, r, bits, cam, now) -> None:
        t, way = self.meteor
        if way is None or now.share("space") < 0.5:
            return
        view = np.asarray(cam.view(), float)
        right, up, back = view[0, :3], view[1, :3], view[2, :3]
        far = 160.0
        wide = far * math.tan(math.radians(art3d.FOV / 2))
        run = np.array((0.82, -0.34)) * (1 if way[2] > 0.5 else -1) * (1, 1 if way[2] > 0.5 else -1)
        spot = np.array((way[0] * wide * 1.4, way[1] * wide * 0.7)) + run * t * 34.0
        at = np.asarray(cam.position, float) - back * far + right * spot[0] + up * spot[1]
        head = right * run[0] + up * run[1]
        k = math.sin(math.pi * min(1.0, t / 0.9)) ** 0.7
        n = 14
        s = np.arange(n) / n
        places = at - head * (s * 13.0 * k)[:, None]
        tints = np.ones((n, 4), F32)
        tints[:, :3] = np.array(lin((255, 232, 200))) * (2.2 * k * (1 - s) ** 2)[:, None]
        r.draw_instanced(bits.stick, bits.glow, streak_matrices(places, np.tile(head, (n, 1)), np.full(n, 1.0), 0.11 * (1 - 0.8 * s), np.zeros(3)), tints)


def _facing(at, heading, size, nod=None) -> np.ndarray:
    """Matrices for things that look along -z turned by ``heading``, bowed by ``nod``."""
    n = len(at)
    c, s, k = np.cos(heading), np.sin(heading), np.broadcast_to(size, (n,))
    m = np.zeros((n, 4, 4))
    m[:, 0, 0], m[:, 0, 2], m[:, 2, 0], m[:, 2, 2], m[:, 1, 1], m[:, 3, 3] = c * k, s * k, -s * k, c * k, k, 1.0
    m[:, :3, 3] = at
    if nod is not None:
        bow = np.tile(np.eye(4), (n, 1, 1))
        a, b = np.cos(nod), np.sin(nod)
        bow[:, 1, 1], bow[:, 1, 2], bow[:, 2, 1], bow[:, 2, 2] = a, -b, b, a
        m = m @ bow
    return m
