"""Who else is on Tumble Block's lakes, and what the water does about it.

Whoever is heard is seen: the fish that jumps, the swallows over the reeds, the frog that goes, the crack that runs through the
ice, the crystals that pass a note on. Between times the Meadow has fish and a dragonfly, the Dusk its moths and fireflies,
Frost its snow, and Neon the sparks that its crystals give off. A block that comes down is felt in the water: rings run out from
the pillars, lilies rock on them, and fish make off.

Nothing here is in the way or means anything. Everyone keeps to the water or just over it, lower than any floor (``ceiling``),
and out of the way of the pillars; only snow falls past them. ``Folk`` holds the pieces, ``Life`` says who is about and where.
It has its own random numbers, keeps away with reduced motion, and thins out with the Particles setting.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.fx3d import Pool
from ...engine.material import Material, srgb_to_linear
from . import art3d
from . import lake3d as lk
from . import pillars3d as tp

F32 = np.float32
FISH = {"meadow": (9, ((255, 150, 66), (250, 240, 226), (232, 84, 44), (70, 82, 92))), "dusk": (6, ((250, 214, 200), (226, 110, 74)))}
DEEP = 0.16                                          # how far under the surface they swim
JUMP, HIGH = 0.62, 0.75                              # seconds a fish is out of the water, and metres it gets out of it
SPECKS = {"dusk": (26, ((255, 214, 96),)), "neon": (34, art3d.TWINS)}        # what hangs over the water and shines: how many, and their colours
SNOW = 90                                            # flakes on their way down
SWIFT = 8.0                                          # metres a second that swallows fly
RIPPLE = 2.3                                         # and that rings run out over the water
BEYOND = 3.4                                         # how much further away than the floors the water in the middle of the picture is
PASSED, OPEN = 3.2, 1.9                              # seconds crystals shine once one has begun, and a crack in the ice
SHY = 3.4                                            # how far from a landing fish make off


def lin(c, k: float = 1.0) -> tuple:
    return tuple(srgb_to_linear(v) * k for v in c[:3])


def _sheet(points, triangles) -> mesh.MeshData:
    """A thin flat thing (a wing, a fin) from its corners."""
    p, tri = np.asarray(points, F32), np.asarray(triangles).reshape(-1)
    return mesh.MeshData(p[tri], None, p[tri][:, [0, 2]] * 4.0, np.arange(len(tri)))


class Folk(art3d.Maker):
    """The pieces. Everyone looks along -z, and is about a metre long."""

    def __init__(self, shared: art3d.Shared):
        super().__init__(shared.ctx)
        self.shared = shared
        mk = self.mk
        lying = m3.rotate_x(math.pi / 2)             # built upwards, then laid down with its head to -z
        self.fish = mk(mesh.tube([(-0.5, 0.02, 0.03), (-0.38, 0.09, 0.1), (-0.15, 0.13, 0.14), (0.1, 0.1, 0.11), (0.32, 0.04, 0.05)], 9).transformed(lying))
        self.tail = mk(_sheet([(0, 0, 0), (0.15, 0, 0.26), (0, 0, 0.17), (-0.15, 0, 0.26), (0, 0.13, 0.24), (0, -0.1, 0.22)], [(0, 1, 2), (0, 2, 3), (0, 4, 5)]))
        self.fins = mk(_sheet([(0.1, 0, -0.16), (0.27, 0, 0.02), (0.1, 0, 0.0), (-0.1, 0, -0.16), (-0.27, 0, 0.02), (-0.1, 0, 0.0)], [(0, 1, 2), (3, 5, 4)]))
        self.bird = mk(_sheet([(0, 0, -0.3), (0.06, 0, -0.16), (0.05, 0, 0.08), (0.1, 0, 0.44), (0, 0, 0.18), (-0.1, 0, 0.44), (-0.05, 0, 0.08), (-0.06, 0, -0.16)],
                              [(0, 1, 7), (1, 2, 7), (2, 6, 7), (2, 4, 6), (2, 3, 4), (4, 5, 6)]))
        wing = [(0.03, 0, -0.16), (0.3, 0, -0.2), (0.62, 0, 0.1), (0.26, 0, -0.03), (0.03, 0, 0.04)]
        self.wings = [mk(_sheet([(x * s, y, z) for x, y, z in wing], [(0, 1, 4), (1, 3, 4), (1, 2, 3)])) for s in (1, -1)]
        self.fly = mk(mesh.tube([(-0.5, 0.05, 0.05), (-0.36, 0.075, 0.075), (-0.16, 0.05, 0.05), (0.1, 0.028, 0.028), (0.5, 0.02, 0.02)], 7).transformed(lying))
        blade = [(0.02, 0, 0.02), (0.3, 0, -0.08), (0.56, 0, -0.03), (0.52, 0, 0.05), (0.25, 0, 0.06)]
        self.blades = [mk(mesh.merge([_sheet([(x * s, 0.02, z + dz) for x, _y, z in blade], [(0, 1, 4), (1, 3, 4), (1, 2, 3)]) for dz in (-0.26, -0.13)])) for s in (1, -1)]
        body = mesh.sphere(0.5, 12, 8)
        legs = [body.transformed(m3.translate(s * 0.34, -0.12, 0.24) @ m3.rotate_y(s * 0.7) @ m3.scale(0.24, 0.22, 0.62)) for s in (-1, 1)]
        eyes = [body.transformed(m3.translate(s * 0.19, 0.2, -0.32) @ m3.scale(0.2, 0.2, 0.2)) for s in (-1, 1)]
        self.frog = mk(mesh.merge([body.transformed(m3.scale(0.62, 0.42, 0.95)), *legs, *eyes]))
        half = lk.moth()
        left = half.uvs[half.indices.reshape(-1, 3)[:, 0], 0] < 0.5
        self.moth = [mk(mesh.MeshData(half.positions, half.normals, half.uvs, half.indices.reshape(-1, 3)[pick].reshape(-1), half.tangents)) for pick in (~left, left)]
        self.scale = Material("scales", roughness=0.35)
        self.feather = Material("feathers", base_color=(36, 44, 84), roughness=0.8, double_sided=True)
        self.glass = Material("wings", base_color=(214, 240, 250), roughness=0.15, alpha=0.55, alpha_mode="blend", double_sided=True, casts_shadow=False)
        self.enamel = Material("dragonfly", base_color=(30, 150, 214), roughness=0.25, metallic=0.3)
        self.skin = Material("frog", base_color=(116, 168, 60), roughness=0.4)

    def drawn(self) -> list:
        return self.made


class Life:
    """Who is about, on one lake after another."""

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density                       # the player's Particles setting
        self.rng = np.random.default_rng(seed)
        self.t = 0.0
        self.snow = Pool(SNOW + 60, drag=0.0)
        self.drift = Pool(70, drag=0.5)              # snow that the wind takes along over the ice
        self.look(art3d.YAW)
        self.clear(None)

    def look(self, yaw: float, eye=None, frame=None) -> None:
        """Which way the camera looks: what is right in the picture, and what is ahead.

        ``eye``: where it is (without it: far away); ``frame``: the matrix that puts the world into the picture."""
        self.eye, self.frame = None if eye is None else np.asarray(eye, float), frame
        self.right, self.ahead = np.array((math.cos(yaw), 0.0, math.sin(yaw))), np.array((math.sin(yaw), 0.0, -math.cos(yaw)))

    @property
    def middle(self) -> np.ndarray:
        """The middle (x, z) of the water in the picture: it lies lower than the floors, so further on."""
        return self.site.lake.plan.middle + self.ahead[[0, 2]] * BEYOND

    def clear(self, site) -> None:
        """Another lake: nobody has come along yet."""
        rng = self.rng
        self.site, self.key = site, None if site is None else site.place.look.key
        self.snow.clear()
        self.drift.clear()
        self.rings: list = []                        # rings on the water: [age, x, z, how strong, colour]
        self.glows: list = []                        # light that crystals pass on: [age, x, z]
        self.cracks: list = []                       # through the ice: [age, points, how bright]
        self.birds: list = []                        # [where they come from, the way they go, how far along, beat, height]
        self.leaps: list = []                        # out of the water: [from, to, age, what, colour, size]
        self.shoal = None                            # lights under the water: [from, the way they go, how far along, where each is]
        self.fly = None
        self.owed = 0.0
        self.swim = self.moths = self.specks = None
        if site is None:
            return
        plan = site.lake.plan
        if self.key in FISH:
            n, colours = FISH[self.key]
            at = [self.water(0.7, 0.9) for _ in range(n)]
            at = np.array([p for p in at if p is not None]).reshape(-1, 2)
            n = len(at)
            self.swim = dict(at=at, yaw=rng.uniform(0, math.tau, n), fast=np.full(n, 0.4), scared=np.zeros(n), beat=rng.uniform(0, 6, n), size=rng.uniform(0.34, 0.6, n),
                             tint=F32([(*lin(colours[int(rng.integers(len(colours)))]), 1.0) for _ in range(n)]).reshape(-1, 4))
        if self.key == "meadow":
            spot = self.water(1.0, 0.4)
            if spot is not None:
                self.fly = dict(at=np.array((spot[0], tp.WATER + 0.6, spot[1])), goal=np.array((spot[0], tp.WATER + 0.6, spot[1])), rest=1.0, yaw=0.0)
        if ("moth", 0) in site.lake.things:
            mats, _tints = site.lake.things["moth", 0]
            self.moths = dict(home=mats[:, :3, 3].astype(np.float64), size=np.linalg.norm(mats[:, :3, 0], axis=1), phase=rng.uniform(0, math.tau, (len(mats), 3)))
        if self.key in SPECKS:
            many, colours = SPECKS[self.key]
            many = round(many * self.density)
            r, a = 13.0 * np.sqrt(rng.random(many)) + 1.0, rng.random(many) * math.tau
            x, z = plan.middle[0] + r * np.cos(a), plan.middle[1] + r * np.sin(a)
            self.specks = dict(at=np.stack([x, np.maximum(plan.height(x, z), tp.WATER) + rng.uniform(0.25, 0.9, many), z], axis=1), phase=rng.uniform(0, math.tau, (many, 3)),
                               tint=np.array([lin(colours[int(rng.integers(len(colours)))], 1.0) for _ in range(many)]).reshape(-1, 3))
        if self.key == "frost":
            for _ in range(round(SNOW * self.density)):          # it has been snowing for a while
                self._flake(float(rng.random()))

    # ------------------------------------------------------------------ the lake
    def _at(self, table, x, z) -> np.ndarray:
        """What a map of the plan says near a point."""
        p = self.site.lake.plan
        i = np.clip(np.rint((np.asarray(x) - p.middle[0] + lk.SPREAD) / lk.STEP).astype(int), 0, p.n - 1)
        j = np.clip(np.rint((np.asarray(z) - p.middle[1] + lk.SPREAD) / lk.STEP).astype(int), 0, p.n - 1)
        return table[j, i]

    def _open(self, x, z, clear: float = 0.6, deep: float = 0.45) -> np.ndarray:
        """Whether there is water to swim in: deep enough, and not inside a pillar."""
        p = self.site.lake.plan
        return (self._at(p.away, x, z) > clear) & (self._at(p.h, x, z) < tp.WATER - deep)

    def _seen(self, x: float, z: float) -> bool:
        """Whether the water there is in sight: in the picture, and nothing stands between it and the camera, up to the height of the floors."""
        if self.frame is not None:
            u, v, _depth, w = self.frame @ (x, tp.WATER, z, 1.0)
            if w <= 0.0 or max(abs(u), abs(v)) > 0.92 * w:
                return False
        if self.eye is None:
            back = -self.ahead[[0, 2]] / math.tan(-art3d.PITCH)
        else:
            back = (self.eye[[0, 2]] - (x, z)) / max(self.eye[1] - tp.WATER, 1e-3)
        up = np.linspace(0.0, -tp.WATER, 40)[1:]
        return bool((self._at(self.site.lake.plan.away, x + back[0] * up, z + back[1] * up) > 0.1).all())

    def water(self, clear: float = 0.6, deep: float = 0.45, pan: float | None = None, far: float = 9.5):
        """Somewhere on open water (x, z) that is likely to be in the picture; ``pan``: rather on the left (-1) or the right (1)."""
        middle = self.middle
        for _ in range(40):
            r, a = far * math.sqrt(self.rng.random()), self.rng.random() * math.tau
            x, z = r * math.cos(a), r * math.sin(a)
            if pan is not None and (x * self.right[0] + z * self.right[2]) * (1 if pan > 0 else -1) < 1.0:
                continue
            if self._open(middle[0] + x, middle[1] + z, clear, deep) and self._seen(middle[0] + x, middle[1] + z):
                return np.array((middle[0] + x, middle[1] + z))
        return None

    def ring(self, x: float, z: float, strong: float = 1.0, colour=(255, 255, 255)) -> None:
        if self.key != "frost":
            self.rings = [*self.rings[-13:], [0.0, x, z, strong, lin(colour)]]

    def felt(self, spots, power: float) -> None:
        """The block has come down on the floors at ``spots``: their pillars tell the water, and the water tells the fish."""
        if self.site is None or self.key is None:
            return
        x, z = np.mean([(x, z) for x, _y, z in spots], axis=0)
        if not any(age < 0.6 and math.hypot(x - rx, z - rz) < 2.5 for age, rx, rz, _k, _c in self.rings):       # quick steps don't pile up
            self.ring(float(x), float(z), power)
        self.startle(spots[0][0], spots[0][2], SHY * min(1.0, 0.6 + power))

    def startle(self, x: float, z: float, reach: float) -> None:
        s = self.swim
        if s is None or not len(s["at"]):
            return
        off = s["at"] - (x, z)
        near = np.hypot(off[:, 0], off[:, 1]) < reach
        s["yaw"][near] = np.arctan2(-off[near, 0], -off[near, 1])
        s["scared"][near] = 1.0

    # ------------------------------------------------------------------ whoever is heard is seen
    def heard(self, what: str, pan: float = 0.0) -> None:
        """Somebody was heard, on the left (-1) or the right (1): here they are."""
        if self.site is None:
            return
        rng = self.rng
        if what == "tb_fish" and self.key in FISH:
            p = self.water(0.8, 0.6, pan)
            if p is not None:
                a = rng.uniform(0, math.tau)
                q = p + np.array((math.cos(a), math.sin(a))) * 0.9
                q = q if self._open(*q) else p
                colours = FISH[self.key][1]
                self.leaps.append([p, q, 0.0, "fish", lin(colours[int(rng.integers(len(colours)))]), 0.62])
                self.ring(*p, 0.6)
        elif what == "tb_frog":
            p = self._pad(pan)
            q = None if p is None else next((q for q in (p + 0.8 * np.array((math.cos(a), math.sin(a))) for a in rng.uniform(0, math.tau, 12)) if self._open(*q, 0.4, 0.2)), None)
            if q is not None:
                self.leaps.append([p, q, -0.46, "frog", (1.0, 1.0, 1.0), 0.3])
        elif what == "tb_swallow":
            plan = self.site.lake.plan
            a = rng.uniform(0, math.tau)
            way = np.array((math.cos(a), math.sin(a)))
            side = np.array((-way[1], way[0]))
            side *= 1 if (side[0] * self.right[0] + side[1] * self.right[2]) * pan > 0 else -1
            out = float(((plan.cells - plan.middle) @ side).max()) + 2.6         # past the outermost pillar on that side
            n = int(rng.integers(3, 6))
            self.birds = [[plan.middle + side * (out + rng.uniform(0, 1.8)), way, -13.0 - 1.1 * k - rng.uniform(0, 0.8), rng.uniform(0, 6), rng.uniform(0.9, 1.5)] for k in range(n)]
        elif what == "tb_dragonfly" and self.fly is not None:
            p = self.water(0.6, 0.0, pan, 7.0)
            if p is not None:
                self.fly["goal"], self.fly["rest"] = np.array((p[0], tp.WATER + rng.uniform(0.5, 1.0), p[1])), 0.0
        elif what in ("tb_sing", "tb_groan"):
            self._crack(pan, 1.0 if what == "tb_sing" else 0.55)
        elif what == "tb_gust":
            self._gust(pan)
        elif what == "tb_drop":
            p = self.water(0.5, 0.0, pan)
            if p is not None:
                self.ring(*p, 0.9, art3d.TWINS[int(rng.integers(2))])
        elif what == "tb_hum":
            got = [m for (thing, _k), (m, _t) in self.site.lake.things.items() if thing == "shard"]
            if got:
                p = np.concatenate(got)[:, :3, 3]
                off = p[:, [0, 2]] - self.middle
                far = np.hypot(off[:, 0], off[:, 1]) + np.where((off[:, 0] * self.right[0] + off[:, 1] * self.right[2]) * pan < 0, 4.0, 0.0)
                near = np.argsort(far)[:40]
                near = [i for i in near if self._seen(p[i][0], p[i][2])] or near
                at = p[int(rng.choice(near[:8]))]                       # one of the nearest in sight, and rather on that side
                self.glows.append([0.0, float(at[0]), float(at[2])])
        elif what == "tb_shoal":
            for _ in range(24):                      # a way that no pillar stands in
                p, a = self.water(0.8, 0.0, pan), rng.uniform(0, math.tau)
                way = np.array((math.cos(a), math.sin(a)))
                if p is not None and all(self._open(*(p + way * far), 0.8, 0.0) and self._seen(*(p + way * far)) for far in (1.5, 3.0, 4.5)):
                    self.shoal = [p, way, 0.0, rng.normal(0, (0.75, 0.4), (round(26 * max(0.4, self.density)), 2)), rng.integers(0, 2)]
                    break

    def _pad(self, pan: float):
        """A lily pad for a frog to sit on."""
        got = self.site.lake.things.get(("pad", 0))
        if got is None:
            return None
        p = got[0][:, :3, 3][:, [0, 2]].astype(np.float64)
        off = p - self.middle
        side = (off[:, 0] * self.right[0] + off[:, 1] * self.right[2]) * (1 if pan > 0 else -1)
        ok = [i for i in np.nonzero((np.hypot(off[:, 0], off[:, 1]) < 10.0) & (side > 0.0))[0] if self._seen(*p[i])]
        return p[int(self.rng.choice(ok))] if len(ok) else None

    def _crack(self, pan: float, bright: float) -> None:
        """A crack runs through the ice, the way it is seen best."""
        rng, p = self.rng, self.water(0.5, -9.0, pan, 8.0)
        if p is None:
            return
        ways = rng.uniform(0, math.tau, 10)
        a = ways[int(np.argmax([sum(self._seen(p[0] + far * math.cos(w), p[1] + far * math.sin(w)) for far in (1.5, 3.0, 4.5, 6.0)) for w in ways]))]
        points = [p]
        for _ in range(52):
            a += rng.normal(0, 0.16)
            off = a + rng.normal(0, 0.55)                # it runs one way, but no two steps are in line
            q = points[-1] + np.array((math.cos(off), math.sin(off))) * rng.uniform(0.12, 0.5)
            points.append(q)
        self.cracks = [*self.cracks[-2:], [0.0, np.array(points), bright]]

    def _gust(self, pan: float) -> None:
        """Snow blown over the ice, from the side it is heard on."""
        rng, n = self.rng, round(70 * self.density)
        if not n:
            return
        middle, way = self.middle, self.right * (-1.0 if pan > 0 else 1.0)
        side = np.cross((0.0, 1.0, 0.0), way)
        at = np.array((middle[0], tp.WATER, middle[1])) - way * rng.uniform(5.0, 15.0, (n, 1)) + side * rng.uniform(-9.0, 9.0, (n, 1)) + (0, 1, 0) * rng.uniform(0.05, 0.4, (n, 1))
        self.drift.spawn(at, way * rng.uniform(6.0, 10.0, (n, 1)) + side * rng.uniform(-0.5, 0.5, (n, 1)), rng.uniform(1.6, 2.8, n), rng.uniform(0.7, 1.7, n), (*lin((236, 244, 255), 1.6), 0.4), grow=0.4)
        live = self.snow.life > 0
        self.snow.vel[live] += way * 1.6

    def _flake(self, late: float = 0.0) -> None:
        """One more flake; ``late``: how much of its way it has come."""
        rng, middle = self.rng, self.middle
        falls, high = float(rng.uniform(0.55, 0.95)), 7.6
        x, z = middle + rng.uniform(-10.0, 10.0, 2)
        life = high / falls
        self.snow.spawn((x, tp.WATER + high * (1.0 - late), z), (rng.uniform(0.1, 0.4), -falls, rng.uniform(-0.12, 0.12)), life * (1.0 - 0.98 * late), rng.uniform(0.07, 0.12), (*lin((250, 252, 255), 1.8), 1.0), tp.WATER + 0.01)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, site, yaw: float = art3d.YAW, calm: bool = False, eye=None, frame=None) -> None:
        """``yaw``, ``eye``, ``frame``: how the camera looks at it (``look``)."""
        self.look(yaw, eye, frame)
        if site is not self.site:
            self.clear(site)
        if calm:
            self.rings, self.leaps, self.birds, self.cracks, self.glows, self.shoal = [], [], [], [], [], None
            self.snow.clear()
            self.drift.clear()
            return
        self.t += dt
        if self.swim is not None and len(self.swim["at"]):
            self._swim(dt)
        if self.fly is not None:
            self._hover(dt)
        for things, life in ((self.rings, 2.6), (self.glows, PASSED), (self.cracks, OPEN)):
            for it in things:
                it[0] += dt
            things[:] = [it for it in things if it[0] < life]
        for it in self.leaps:
            before, it[2] = it[2], it[2] + dt
            if before < JUMP * (0.5 if it[3] == "fish" else 1.0) <= it[2]:
                self.ring(*it[1], 1.0 if it[3] == "fish" else 0.7)
        self.leaps = [it for it in self.leaps if it[2] < JUMP]
        for b in self.birds:
            b[2] += SWIFT * dt
        self.birds = [b for b in self.birds if b[2] < 15.0]
        if self.shoal is not None:
            self.shoal[2] += dt
            if self.shoal[2] > 3.4:
                self.shoal = None
        if self.key == "frost":
            self.owed += SNOW * self.density * dt / 10.0
            while self.owed >= 1.0:
                self.owed -= 1.0
                self._flake()
            self.snow.vel[:, 0] += (0.25 - self.snow.vel[:, 0]) * min(1.0, 0.4 * dt)
            self.snow.vel[:, 2] += (0.0 - self.snow.vel[:, 2]) * min(1.0, 0.4 * dt)
            self.snow.update(dt)
            self.drift.update(dt)

    def _swim(self, dt: float) -> None:
        """Fish wander, turn away from pillars and the shore, and make off when something comes down near them."""
        s, rng = self.swim, self.rng
        n = len(s["at"])
        s["scared"] = np.maximum(0.0, s["scared"] - dt * 0.8)
        want = 0.35 + 0.15 * np.sin(self.t * 0.6 + s["beat"]) + 3.2 * s["scared"]
        s["fast"] += (want - s["fast"]) * min(1.0, dt * 6.0)
        s["yaw"] += (np.sin(self.t * 0.5 + s["size"] * 40.0) * 0.5 + rng.normal(0, 0.6, n)) * dt
        ahead = -np.stack([np.sin(s["yaw"]), np.cos(s["yaw"])], axis=1)
        look = s["at"] + ahead * (0.5 + 0.35 * s["fast"])[:, None]
        blocked = ~self._open(look[:, 0], look[:, 1], 0.35)
        off = s["at"] - self.middle
        lost = np.hypot(off[:, 0], off[:, 1]) > 12.0
        home = np.arctan2(off[:, 0], off[:, 1])                  # which way it is back to the middle
        s["yaw"][blocked] += (3.0 + 2.0 * s["scared"][blocked]) * dt * np.where(np.sin(s["beat"][blocked]) > 0, 1.0, -1.0)
        s["yaw"][lost] += ((home[lost] - s["yaw"][lost] + math.pi) % math.tau - math.pi) * min(1.0, dt * 1.5)
        there = s["at"] + ahead * (s["fast"] * dt)[:, None]
        ok = self._open(there[:, 0], there[:, 1], 0.3, 0.3) | ~self._open(s["at"][:, 0], s["at"][:, 1], 0.3, 0.3)
        s["at"][ok] = there[ok]
        s["beat"] += dt * (2.0 + 7.0 * s["fast"])

    def _hover(self, dt: float) -> None:
        """A dragonfly: it stands in the air, and then it stands somewhere else."""
        f, rng = self.fly, self.rng
        way = f["goal"] - f["at"]
        far = float(np.linalg.norm(way))
        if far > 0.05:
            step = min(far, dt * (1.2 + 5.0 * min(1.0, far)))
            f["at"] = f["at"] + way / far * step
            turn = (math.atan2(-way[0], -way[2]) - f["yaw"] + math.pi) % math.tau - math.pi
            f["yaw"] += turn * min(1.0, dt * 12.0)
            return
        f["rest"] -= dt
        if f["rest"] <= 0.0:
            f["rest"] = float(rng.uniform(0.6, 3.2))
            p = self.water(0.6, 0.0, None, 8.0)
            if p is not None:
                f["goal"] = np.array((p[0], tp.WATER + rng.uniform(0.4, 1.0), p[1]))

    # ------------------------------------------------------------------ what the lake does about it
    def bob(self, mats: np.ndarray) -> np.ndarray:
        """Lilies as they ride the rings that pass under them."""
        if not self.rings:
            return mats
        x, z = mats[:, 0, 3], mats[:, 2, 3]
        lift, lean = np.zeros(len(mats)), np.zeros((len(mats), 2))
        for age, cx, cz, strong, _c in self.rings:
            dx, dz = x - cx, z - cz
            far = np.hypot(dx, dz)
            behind = RIPPLE * age - far + 0.3            # how far the ring has gone past it
            k = np.where(behind > 0, strong * np.exp(-1.7 * np.maximum(behind, 0.0) - 0.14 * far), 0.0)
            lift += 0.025 * k * (1.0 + np.sin(behind * 5.0))
            tip = 0.2 * k * np.cos(behind * 5.0) / np.maximum(far, 0.3)
            lean += np.stack([dx * tip, dz * tip], axis=1)
        out = mats.copy()
        out[:, 1, 3] += lift + 0.05 * np.hypot(lean[:, 0], lean[:, 1])
        out[:, 1, 0] = lean[:, 0] * mats[:, 0, 0] + lean[:, 1] * mats[:, 2, 0]
        out[:, 1, 2] = lean[:, 0] * mats[:, 0, 2] + lean[:, 1] * mats[:, 2, 2]
        return out

    def shine(self, mats: np.ndarray, tints):
        """Crystals (and their lilies) as the light of one goes on to the next."""
        if not self.glows or tints is None:
            return tints
        k = np.zeros(len(mats))
        for age, x, z in self.glows:
            behind = 5.0 * age - np.hypot(mats[:, 0, 3] - x, mats[:, 2, 3] - z)
            k += np.where(behind > 0, np.minimum(1.0, behind * 2.0) * np.exp(-0.55 * behind), 0.0) * max(0.0, 1.0 - age / PASSED)
        out = np.array(tints, F32)
        out[:, :3] *= (1.0 + 6.0 * np.minimum(k, 1.2))[:, None].astype(F32)
        return out

    # ------------------------------------------------------------------ drawing
    def draw(self, r, folk: Folk, bits, camera, calm: bool = False) -> None:
        sh = folk.shared
        view = np.asarray(camera.view(), np.float64)[:3, :3]
        if self.moths is not None:
            self._moths(r, folk, calm)
        if calm or self.site is None:
            return
        if self.swim is not None and len(self.swim["at"]):
            s = self.swim
            body, tail = _swimmers(s["at"], tp.WATER - DEEP, s["yaw"], s["beat"], s["size"], np.minimum(1.0, 0.35 + s["fast"]))
            r.draw_instanced(folk.fish, folk.scale, body, s["tint"])
            r.draw_instanced(folk.fins, folk.scale, body, s["tint"])
            r.draw_instanced(folk.tail, folk.scale, tail, s["tint"])
        for p, q, age, what, colour, size in self.leaps:
            self._leap(r, folk, p, q, age, what, colour, size)
        if self.fly is not None:
            f = self.fly
            m = m3.translate(*f["at"]) @ m3.rotate_y(f["yaw"]) @ m3.scale(0.5)
            r.draw(folk.fly, folk.enamel, m)
            for wing, side in zip(folk.blades, (1, -1), strict=True):
                r.draw(wing, folk.glass, m @ m3.rotate_z(side * (0.1 + 0.34 * math.sin(self.t * 75.0))))
        for start, way, along, beat, high in self.birds:
            p = start + way * along
            over = min(tp.WATER + high + 0.25 * math.sin(self.t * 1.7 + beat), float(lk.ceiling(self._at(self.site.lake.plan.away, *p))) - 0.2)
            glide = 0.25 if math.sin(self.t * 2.3 + beat) > 0.35 else 1.0
            m = m3.translate(p[0], over, p[1]) @ m3.rotate_y(math.atan2(-way[0], -way[1])) @ m3.rotate_z(0.35 * math.sin(self.t * 1.3 + beat)) @ m3.scale(0.72)
            r.draw(folk.bird, folk.feather, m)
            for wing, side in zip(folk.wings, (1, -1), strict=True):
                r.draw(wing, folk.feather, m @ m3.rotate_z(side * (0.1 + 0.8 * glide * math.sin(self.t * 38.0 + beat))))
        for age, x, z, strong, colour in self.rings:
            for late, share in ((0.0, 1.0), (0.22, 0.55)):       # and a smaller one after it
                a = age - late
                if a > 0:
                    wide = 2.0 * (RIPPLE * a + 0.45)
                    k = min(1.0, strong * share * 0.8 * math.exp(-1.3 * a) * min(1.0, a * 8.0))
                    r.draw(sh.unit, bits.ripple, m3.translate(x, tp.WATER + 0.02, z) @ m3.scale(wide / 0.9, 1.0, wide / 0.9), (*colour, k))
        if self.specks is not None and len(self.specks["at"]):
            self._specks(r, sh, view)
        for age, points, bright in self.cracks:
            self._line(r, sh, bits, points, age, bright)
        if self.shoal is not None:
            self._lights(r, sh)
        for pool in (self.snow, self.drift):
            idx = pool.alive
            if len(idx):
                k = pool.fade(idx)
                tints = pool.color[idx].copy()
                tints[:, 3] *= np.minimum(1.0, 6.0 * k) * np.minimum(1.0, 6.0 * (1.0 - k) + (0.0 if pool is self.drift else 0.2))
                r.draw_instanced(sh.unit, bits.puff, _cards(pool.pos[idx], pool.scale[idx], view), tints)

    def _moths(self, r, folk, calm: bool) -> None:
        """Round their lanterns, and never still."""
        m = self.moths
        t = 0.0 if calm else self.t
        a, b, c = m["phase"].T
        go = 0.0 if calm else 1.0
        off = np.stack([0.3 * np.sin(t * 1.9 + a) + 0.13 * np.sin(t * 5.3 + b), 0.16 * np.sin(t * 2.7 + c), 0.3 * np.cos(t * 1.6 + a) + 0.13 * np.sin(t * 4.7 + c)], axis=1) * go
        yaw = a + go * (t * 1.9 + 0.8 * np.sin(t * 3.1 + b))
        flap = (0.35 + 0.75 * np.sin(t * 27.0 + b * 3.0)) * go
        flat = lk.turned(m["home"] + off, m["size"], yaw).astype(np.float64)
        for wing, side in zip(folk.moth, (1, -1), strict=True):
            c_, s_ = np.cos(side * flap), np.sin(side * flap)
            lift = np.zeros((len(flap), 4, 4))
            lift[:, 0, 0], lift[:, 0, 1], lift[:, 1, 0], lift[:, 1, 1], lift[:, 2, 2], lift[:, 3, 3] = c_, -s_, s_, c_, 1, 1
            r.draw_instanced(wing, self.site.place.nature["moth"], (flat @ lift).astype(F32), None)

    def _leap(self, r, folk, p, q, age: float, what: str, colour, size: float) -> None:
        t = JUMP * (0.5 if what == "fish" else 1.0)          # a fish is out for half of it, a frog for all of it
        k = age / t
        if what == "fish" and not 0.0 <= k < 1.0:
            return
        if k >= 1.0:
            return
        k = max(0.0, k)
        at = p + (q - p) * k
        high = (HIGH if what == "fish" else 0.45) * 4 * k * (1 - k)
        way = q - p if np.any(q != p) else np.array((1.0, 0.0))
        pitch = math.atan2((HIGH if what == "fish" else 0.45) * 4 * (1 - 2 * k), max(0.3, float(np.linalg.norm(q - p)))) if k > 0 else 0.0
        m = m3.translate(at[0], tp.WATER + 0.05 + high, at[1]) @ m3.rotate_y(math.atan2(-way[0], -way[1])) @ m3.rotate_x(pitch * 0.8) @ m3.scale(size)
        if what == "frog":
            r.draw(folk.frog, folk.skin, m)
            return
        r.draw(folk.fish, folk.scale, m, (*colour, 1.0))
        r.draw(folk.fins, folk.scale, m, (*colour, 1.0))
        r.draw(folk.tail, folk.scale, m @ m3.translate(0, 0, 0.3) @ m3.rotate_y(0.7 * math.sin(age * 40.0)), (*colour, 1.0))

    def _specks(self, r, sh, view) -> None:
        """Fireflies, or what the crystals give off: each comes and goes in its own time."""
        s, t = self.specks, self.t
        a, b, c = s["phase"].T
        at = s["at"] + np.stack([0.5 * np.sin(t * 0.5 + a) + 0.2 * np.sin(t * 1.3 + b), 0.18 * np.sin(t * 0.8 + c), 0.5 * np.cos(t * 0.43 + b) + 0.2 * np.sin(t * 1.1 + a)], axis=1)
        k = np.clip(np.sin(t * (0.9 + 0.12 * b) + c * 2.0) * 1.6, 0.0, 1.0) ** 2
        on = k > 0.02
        if on.any():
            tints = np.ones((int(on.sum()), 4), F32)
            tints[:, :3] = s["tint"][on] * (5.0 * k[on])[:, None]
            r.draw_instanced(sh.unit, sh.halos, _cards(at[on], np.full(int(on.sum()), 0.24), view), tints)

    def _line(self, r, sh, bits, points, age: float, bright: float) -> None:
        """Light runs along a crack in the ice, and goes out behind."""
        a, b = points[:-1], points[1:]
        way = b - a
        long = np.hypot(way[:, 0], way[:, 1])
        done = np.concatenate([[0.0], np.cumsum(long)[:-1]])
        behind = 30.0 * age - done
        k = np.where(behind > 0, np.exp(-0.16 * behind) + 0.24 * max(0.0, 1.0 - age / OPEN), 0.0) * bright
        on = k > 0.01
        if on.any():
            m = np.zeros((int(on.sum()), 4, 4), F32)
            u, mid = way[on] / long[on][:, None], (a[on] + b[on]) / 2
            wide, run = 0.3, long[on] + 0.03
            m[:, 0, 0], m[:, 2, 0], m[:, 0, 2], m[:, 2, 2], m[:, 1, 1], m[:, 3, 3] = u[:, 0] * run, u[:, 1] * run, -u[:, 1] * wide, u[:, 0] * wide, 1, 1
            m[:, 0, 3], m[:, 1, 3], m[:, 2, 3] = mid[:, 0], tp.WATER + 0.03, mid[:, 1]
            tints = np.ones((len(m), 4), F32)
            tints[:, :3] = np.array(lin((190, 240, 255), 5.0)) * k[on][:, None]
            r.draw_instanced(sh.unit, bits.crack, m, tints)

    def _lights(self, r, sh) -> None:
        """A shoal of small lights that turns as one."""
        start, way, age, spots, which = self.shoal
        n = len(spots)
        bend = 0.9 * math.sin(age * 1.1)
        c, s = math.cos(bend), math.sin(bend)
        head = np.array((way[0] * c - way[1] * s, way[0] * s + way[1] * c))
        mid = start + way * age * 1.9 + np.array((-way[1], way[0])) * 0.8 * (1.0 - math.cos(age * 1.1))
        p = mid + spots[:, :1] * head + spots[:, 1:] * np.array((-head[1], head[0])) + 0.05 * np.sin(age * 7.0 + np.arange(n))[:, None]
        k = min(1.0, age * 2.5) * min(1.0, (3.4 - age) * 1.6) * (0.75 + 0.25 * np.sin(age * 9.0 + np.arange(n) * 1.7)) * (self._at(self.site.lake.plan.h, p[:, 0], p[:, 1]) < tp.WATER)
        m = np.zeros((n, 4, 4), F32)
        m[:, 0, 0] = m[:, 2, 2] = 0.42
        m[:, 1, 1] = m[:, 3, 3] = 1
        m[:, 0, 3], m[:, 1, 3], m[:, 2, 3] = p[:, 0], tp.WATER + 0.02, p[:, 1]
        tints = np.ones((n, 4), F32)
        tints[:, :3] = np.array(lin(art3d.TWINS[int(which)], 2.6)) * np.asarray(k)[:, None]
        r.draw_instanced(sh.unit, sh.halos, m, tints)


def _swimmers(at, y: float, yaw, beat, size, lively) -> tuple:
    """Matrices for many fish and for their tails."""
    n = len(at)
    p = np.stack([at[:, 0], np.full(n, y), at[:, 1]], axis=1)
    sway = 0.16 * lively * np.sin(beat)
    body = lk.turned(p, size, yaw + sway)
    turn = yaw + sway - 0.75 * lively * np.sin(beat - 0.9)
    root = p + np.stack([np.sin(yaw + sway), np.zeros(n), np.cos(yaw + sway)], axis=1) * (0.3 * size)[:, None]
    return body, lk.turned(root, size, turn)


def _cards(pos, size, view) -> np.ndarray:
    """Matrices that turn flat squares (facing up) to the camera."""
    m = np.zeros((len(pos), 4, 4), F32)
    m[:, :3, 0], m[:, :3, 1], m[:, :3, 2] = view[0] * size[:, None], view[2], -view[1] * size[:, None]
    m[:, :3, 3] = pos
    m[:, 3, 3] = 1.0
    return m
