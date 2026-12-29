"""Who and what else is out there, far below Astro Drift's field.

Whatever the radio picks up can be seen as well, and on that side of the picture: an ore train on its way along the ring, and the
storms on the world inside it; ice that cracks from one end to the other, and the geyser that does it; a mountain that blows its
top off; three great rays that sing to each other; a rocket on its way up from home, and the station somebody is talking from.
``Folk`` holds the pieces, ``Life`` says what is going on and where.

Nothing here is on the field, or could be taken for something that is: it is far down, small and dim, and passes under
everything. The dust in between is only there so that you see how deep it goes. It has its own random numbers, thins out with the
Particles setting, and with reduced motion nobody comes by at all.

Places are given the way the picture shows them: across and up from its middle, in half pictures' heights, and so many metres down.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.tween import clamp
from ...engine import fx3d, mesh
from ...engine import math3d as m3
from ...engine.material import Material
from . import art3d as a
from .art3d import lin
from .sky3d import HALF, RIGHT, _card, _cards, measures, under

F32 = np.float32
EYE = -a.EYE * a.DOWN                                # about where the camera is
LIFT = 40.0                                          # metres that what happens on a world is brought nearer, so that its light isn't cut off by the ground
LEAVE = 0.35                                         # seconds everybody takes to fade when the game flies on
HEAPS = 9                                            # of cloud that a flash lights up
MOTES = 90                                           # specks of dust in the picture
# how long each lasts to be seen, in seconds
LASTS = {"ad_grains": 5.0, "ad_train": 17.0, "ad_whistler": 2.2, "ad_crack": 4.0, "ad_geyser": 4.6, "ad_comet": 9.0, "ad_erupt": 5.0, "ad_bolt": 1.3, "ad_slag": 5.0,
         "ad_song": 16.0, "ad_storm": 2.6, "ad_spores": 6.0, "ad_beep": 18.0, "ad_rocket": 6.0, "ad_voice": 30.0}
PASSING = ("ad_train", "ad_comet", "ad_song", "ad_beep", "ad_voice")                 # these come by; there is only ever one of each
# the dust of each place: (colour, how bright, how fast it drifts across and up the picture)
DUST = {"rings": ((255, 214, 160), 0.30, (0.012, 0.003)), "thaw": ((206, 240, 255), 0.34, (-0.006, -0.012)), "forge": ((255, 116, 50), 0.34, (0.004, 0.022)),
        "reef": ((214, 140, 255), 0.36, (-0.008, 0.010)), "home": ((190, 214, 255), 0.22, (0.006, 0.002))}


# ---------------------------------------------------------------------------- where things are
def on_ball(world, x, y) -> tuple:
    """Where a line of sight through (x, y) of the picture meets a world: (whether it does, the place, straight up from there)."""
    x, y = np.atleast_1d(np.asarray(x, np.float64)), np.atleast_1d(np.asarray(y, np.float64))
    middle, radius = measures(world)
    d = np.stack([under(u, v) for u, v in zip(x, y, strict=True)]) - EYE
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    b = d @ (EYE - middle)
    left = b * b - ((EYE - middle) @ (EYE - middle) - radius * radius)
    p = EYE + d * (-b - np.sqrt(np.maximum(left, 0.0)))[:, None]
    return left > 0.0, p, (p - middle) / radius


def nearer(p) -> np.ndarray:
    """The same places as the picture shows them, brought a little nearer."""
    to = EYE - p
    return p + to / np.linalg.norm(to, axis=-1, keepdims=True) * LIFT


def heading(way, tip: float = 0.0) -> np.ndarray:
    """How something lies that flies along ``way`` (across and up the picture), its back to the camera, tipped by ``tip`` radians."""
    h = RIGHT * way[0] + a.UP * way[1]
    h = h / np.linalg.norm(h)
    side = np.cross(h, -a.DOWN)
    m = m3.identity().astype(np.float64)
    m[:3, 0], m[:3, 1], m[:3, 2] = h, -a.DOWN, side
    return m @ m3.rotate_x(tip)


# ---------------------------------------------------------------------------- the pieces
class Folk:
    """Whoever goes somewhere looks along +x, and is about as long as it says, in metres. Making them uses no OpenGL."""

    def __init__(self, ctx):
        def mk(data):
            return data if ctx is None else mesh.Mesh(ctx, data)

        def box(w, h, d, x=0.0, y=0.0, z=0.0):
            return mesh.box(w, h, d).transformed(m3.translate(x, y, z))

        def pipe(points, radius, sides=8):
            return mesh.sweep(np.array(points, np.float64), np.broadcast_to(np.float64(radius), len(points)).copy(), sides=sides)

        # an ore train: the engine, and one of its cars (3.4 metres apart)
        self.engine = mk(mesh.merge([box(3.2, 1.0, 1.1), box(1.1, 0.7, 0.8, 0.7, 0.7), box(0.9, 1.5, 1.6, -1.2), pipe([(-1.6, 0.2, 0.9), (1.4, 0.2, 0.9)], 0.16), pipe([(-1.6, 0.2, -0.9), (1.4, 0.2, -0.9)], 0.16)]))
        self.car = mk(mesh.merge([box(2.6, 0.7, 1.5), box(0.8, 0.12, 0.12, 1.7), *(box(0.12, 0.9, 1.6, x, 0.02) for x in (-1.2, 0.0, 1.2))]))
        self.ore = mk(mesh.sphere(1.0, 10, 6).transformed(m3.translate(0, 0.28, 0) @ m3.scale(1.15, 0.46, 0.66)))
        # a satellite: what it does it does in the box, and its panels are as wide as a house
        self.bus = mk(mesh.merge([box(1.1, 0.9, 0.9), pipe([(0, 0, -4.6), (0, 0, 4.6)], 0.05, 5), mesh.revolve([(0.0, 0.0), (0.5, 0.16), (0.8, 0.42), (0.78, 0.44), (0.45, 0.2), (0.0, 0.06)], 20).transformed(
            m3.translate(0.0, 0.5, 0.0) @ m3.rotate_z(-0.4))]))
        self.panels = mk(mesh.merge([box(1.5, 0.05, 1.05, 0, 0, s * (1.35 + 1.15 * i)) for s in (-1, 1) for i in range(3)]))
        # the station: a wheel with a hub and four spokes, and a row of lit windows round it
        self.wheel = mk(mesh.merge([mesh.torus(8.0, 0.85, 56, 10), mesh.torus(3.1, 0.35, 32, 8), mesh.sphere(1.7, 20, 12), box(1.0, 7.0, 1.0),
                                    *(pipe([(math.cos(t) * 1.4, 0, math.sin(t) * 1.4), (math.cos(t) * 7.6, 0, math.sin(t) * 7.6)], 0.34) for t in np.arange(4) * math.pi / 2)]))
        # a ray: its body, and one wing in two parts, each hinged where the one before it ends
        body = mesh.loft([np.stack([np.full(12, x), np.sin(t) * h, np.cos(t) * w], axis=1) for t in (-np.arange(12) * math.tau / 12,)
                          for x, w, h in ((-2.0, 0.10, 0.08), (-1.6, 0.5, 0.28), (-0.4, 1.0, 0.50), (0.9, 0.9, 0.44), (1.7, 0.6, 0.26), (1.95, 0.35, 0.10))])
        horns = [pipe([(1.7, 0, s * 0.42), (2.2, -0.05, s * 0.5), (2.55, -0.12, s * 0.38)], 0.09, 6) for s in (-1, 1)]
        a_ = np.linspace(0, 1, 8)
        tail = pipe(np.stack([-1.9 - 4.2 * a_, 0.0 * a_, 0.0 * a_], axis=1), 0.07, 5)
        self.ray = mk(mesh.merge([body, tail, *horns]))

        def wing(points, thick):
            return mesh.merge(mesh.extrude([(x, -z) for x, z in points], thick, 0.02)).transformed(m3.translate(0, -thick / 2, 0) @ m3.rotate_x(-math.pi / 2))

        self.arm = mk(wing([(1.3, 0.0), (0.95, 1.3), (0.35, 2.2), (-0.95, 2.2), (-1.3, 1.1), (-1.5, 0.0)], 0.16))
        self.hand = mk(wing([(0.35, 0.0), (-0.35, 1.2), (-1.35, 2.3), (-1.3, 1.2), (-0.95, 0.0)], 0.08))
        self.box, self.card = mk(mesh.box()), mk(_card())
        self.soft = None if ctx is None else fx3d.soft_disc(ctx, later=True)
        solid = dict(casts_shadow=False, fog=0.0)
        self.steel = Material("train", base_color=(124, 116, 108), metallic=0.4, roughness=0.5, **solid)
        self.rust = Material("cars", base_color=(150, 84, 48), roughness=0.7, **solid)
        self.rubble = Material("ore", base_color=(206, 176, 140), roughness=0.95, **solid)
        self.white = Material("station", base_color=(214, 214, 220), roughness=0.5, **solid)
        self.foil = Material("satellite", base_color=(230, 186, 110), metallic=0.5, roughness=0.35, **solid)
        self.cells = Material("panels", base_color=(26, 42, 110), metallic=0.3, roughness=0.25, **solid)
        self.skin = Material("ray", base_color=(66, 40, 104), roughness=0.55, rim=(190, 120, 255), rim_strength=0.5, rim_power=2.2, double_sided=True, **solid)
        light = dict(base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), alpha_mode="add", double_sided=True, **solid)
        self.line, self.glow = Material("lines", **light), Material("lights", base_color_tex=self.soft, **light)
        self.made = [] if ctx is None else [v for v in vars(self).values() if isinstance(v, mesh.Mesh)] + [self.soft]

    def release(self) -> None:
        for thing in self.made:
            thing.release()


# ---------------------------------------------------------------------------- what is going on
class Life:
    """What goes on under one game."""

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density                       # the player's Particles setting
        self.rng = np.random.default_rng(seed)
        self.t = 0.0
        n = round(MOTES * density)
        self.motes = np.stack([self.rng.uniform(-1, 1, n), self.rng.uniform(-1, 1, n), self.rng.uniform(8.0, 70.0, n), self.rng.uniform(0, math.tau, n), self.rng.uniform(0.3, 1.0, n)], axis=1)
        self.clear("")

    def clear(self, key: str) -> None:
        """Another place, where nobody has been seen yet."""
        self.key = key
        self.on: list = []                           # what is going on: [what, seconds, what there is to know about it]
        self.light = 1.0

    def _many(self, n: float) -> int:
        return max(1, round(n * self.density)) if self.density > 0 else 0

    # ---- whatever is heard is seen
    def heard(self, what: str, pan: float, aspect: float, calm: bool = False) -> None:
        """The radio picked something up, on the left (-1) or on the right (1): here it is."""
        if calm or self.key not in a.LOOKS or what not in LASTS or what in PASSING and any(w == what for w, _t, _d in self.on):
            return
        look = a.LOOKS[self.key]
        x = pan * aspect
        make = {"ad_crack": self._crack, "ad_bolt": self._bolt, "ad_geyser": self._plume, "ad_erupt": self._plume, "ad_whistler": self._storm, "ad_storm": self._storm, "ad_rocket": self._rocket}
        if what in make:
            data = make[what](look.world, what, x)
        elif what in PASSING:
            data = self._pass(what, 1.0 if pan < 0 else -1.0, aspect)
        else:
            data = self._stream(what, 1.0 if pan < 0 else -1.0, aspect)
        if data is not None:
            self.on = [*self.on[-5:], [what, 0.0, data]]

    def _spot(self, world, x: float, best=None) -> tuple | None:
        """Somewhere on the world about ``x`` across the picture, and in the picture: (place, straight up from it, how far across and up
        the picture it is). ``best`` says which of a few to take: the one it gives the most for."""
        rng = self.rng
        for pull in (0.0, 0.25, 0.5, 0.8, 1.0):      # (where there is no world, a little nearer to it)
            u = x + (world.at[0] - x) * pull + rng.uniform(-0.05, 0.05, 12)
            v = rng.uniform(-0.78, 0.78, 12)
            hit, p, n = on_ball(world, u, v)
            if hit.any():
                k = np.nonzero(hit)[0]
                i = k[0] if best is None else k[int(np.argmax(best(p[k], n[k])))]
                return p[i], n[i], (float(u[i]), float(v[i]))
        return None

    @staticmethod
    def _tangents(n) -> tuple:
        one = np.cross(n, (0.0, 1.0, 0.0) if abs(n[1]) < 0.9 else (1.0, 0.0, 0.0))
        one /= np.linalg.norm(one)
        return one, np.cross(n, one)

    def _walk(self, world, p, way: float, steps: int, step: float, bend: float) -> np.ndarray:
        """A line that finds its way over a world's ground."""
        middle, radius = measures(world)
        out = [p]
        for _ in range(steps):
            n = (out[-1] - middle) / radius
            one, two = self._tangents(n)
            way += self.rng.normal(0, bend)
            q = out[-1] + (one * math.cos(way) + two * math.sin(way)) * step * self.rng.uniform(0.6, 1.3)
            out.append(middle + (q - middle) / np.linalg.norm(q - middle) * radius)
        return np.array(out)

    def _crack(self, world, what: str, x: float) -> dict | None:
        """The ice gives way, from one end to the other, and here and there to the side."""
        got = self._spot(world, x, lambda p, n: -(n @ a.DOWN))               # (where it is seen from above)
        if got is None:
            return None
        way = self.rng.uniform(0, math.tau)
        main = [self._walk(world, got[0], way + turn, 13, 3.4, 0.34) for turn in (0.0, math.pi)]
        side = [self._walk(world, line[k], way + self.rng.choice((-0.9, 0.9)), 6, 2.6, 0.4) for line, k in ((main[0], 4), (main[1], 6), (main[0], 9))]
        starts = [0.0, 0.0, 0.34, 0.40, 0.52]
        return {"lines": [(nearer(line), s) for line, s in zip(main + side, starts, strict=True)]}

    def _bolt(self, world, what: str, x: float) -> dict | None:
        """The ground lets off its charge."""
        got = self._spot(world, x)
        if got is None:
            return None
        way = self.rng.uniform(0, math.tau)
        return {"lines": [(nearer(self._walk(world, got[0], way + self.rng.normal(0, 0.25), 9, 3.0, 0.8)), s) for s in (0.0, 0.16, 0.38)], "at": nearer(got[0])}

    def _storm(self, world, what: str, x: float) -> dict | None:
        """Lightning inside the clouds: it is seen best on the night side."""
        sun = a.sun_of(a.LOOKS[self.key])[0]
        got = self._spot(world, x, lambda p, n: -(n @ sun))
        if got is None:
            return None
        p, n, _at = got
        one, two = self._tangents(n)
        rng, small = self.rng, what == "ad_whistler"
        k, reach = (7, 6.0) if small else (5, 11.0)
        # each flash lights up a few heaps of cloud, some more than others, along a line of its own
        middle, way = rng.normal(0, reach, (k, 1, 2)), rng.uniform(0, math.tau, (k, 1))
        along, across = rng.normal(0, 1.3 * reach, (k, HEAPS)), rng.normal(0, 0.4 * reach, (k, HEAPS))
        off = middle + np.stack([np.cos(way) * along - np.sin(way) * across, np.sin(way) * along + np.cos(way) * across], axis=2)
        off = off.reshape(-1, 2)
        return {"at": nearer(p + one * off[:, :1] + two * off[:, 1:]), "wide": reach * rng.uniform(0.35, 1.3, len(off)), "share": rng.uniform(0.15, 1.0, len(off)),
                "when": np.repeat(np.concatenate([[0.0], np.sort(rng.uniform(0.2, 1.5, k - 1))]), HEAPS)}

    def _plume(self, world, what: str, x: float) -> dict | None:
        """Something is thrown up out of the ground: it is seen best near the world's edge, from the side."""
        got = self._spot(world, x, lambda p, n: n @ a.DOWN)
        n_ = self._many(64)
        if got is None or n_ == 0:
            return None
        p, n, _at = got
        one, two = self._tangents(n)
        hot = what == "ad_erupt"
        rng = self.rng
        cone = rng.normal(0, 0.30 if hot else 0.13, (n_, 2))
        way = n + one * cone[:, :1] + two * cone[:, 1:]
        return {"at": p, "up": n, "v": way * rng.uniform(0.45, 1.0, (n_, 1)) * (15.0 if hot else 19.0), "born": np.sort(rng.uniform(0, 1.0 if hot else 2.0, n_)), "wide": rng.uniform(1.6, 4.0, n_)}

    def _rocket(self, world, what: str, x: float) -> dict | None:
        """Somebody leaves home: straight up at first, then round with the world."""
        got = self._spot(world, x, lambda p, n: -(n @ a.DOWN))
        if got is None:
            return None
        p, n, _at = got
        along = RIGHT * (1.0 if self.rng.random() < 0.5 else -1.0) + a.UP * 0.25
        along = along - n * (along @ n)
        along /= np.linalg.norm(along)
        s = np.linspace(0, 1, 40)[:, None]
        return {"path": nearer(p + n * 24.0 * s ** 0.8 + along * 40.0 * s ** 2.1)}

    def _pass(self, what: str, way: float, aspect: float) -> dict:
        """Somebody comes by, from this side to the other."""
        rng = self.rng
        long, deep = {"ad_train": (0.95, 240.0), "ad_comet": (0.4, 330.0), "ad_song": (0.42, 150.0), "ad_beep": (0.12, 190.0), "ad_voice": (0.22, 300.0)}[what]
        y0 = rng.uniform(-0.62, 0.62)
        y1 = float(np.clip(y0 + rng.uniform(-0.45, 0.45), -0.7, 0.7))
        return {"way": way, "from": (-way * (aspect + 0.04), y0), "to": (way * (aspect + long + 0.04), y1), "deep": deep, "turn": rng.uniform(0, math.tau), "tip": rng.uniform(0.35, 0.6) * rng.choice((-1.0, 1.0))}

    def _stream(self, what: str, way: float, aspect: float) -> dict | None:
        """A lot of something small goes by."""
        rng, n = self.rng, self._many({"ad_grains": 130, "ad_slag": 60, "ad_spores": 80}[what])
        if n == 0:
            return None
        y0 = rng.uniform(-0.5, 0.5)
        slow = {"ad_grains": 1.0, "ad_slag": 0.8, "ad_spores": 0.45}[what]
        return {"x": -way * (aspect * 0.35 + rng.uniform(0.0, 0.9, n)), "y": y0 + rng.normal(0, 0.13, n), "deep": rng.uniform(26.0, 60.0, n), "v": np.stack([way * slow * rng.uniform(0.25, 0.6, n), rng.normal(0.0, 0.05, n)], axis=1),
                "late": rng.uniform(0, 1.2, n), "size": rng.uniform(0.5, 1.0, n), "turn": rng.uniform(0, math.tau, n)}

    # ---- frame
    def update(self, dt: float, key: str, aspect: float, speed: float = 0.0, calm: bool = False) -> None:
        """``speed``: how fast everything goes by on the way to another place, in half pictures' heights a second, a world's depth down."""
        if key != self.key:
            self.clear(key)
        if calm:
            self.on = []
            return
        self.t += dt
        self.light = clamp(self.light + (dt / LEAVE if speed <= 0.0 else -dt / LEAVE))
        if self.light <= 0.0:
            self.on = []
        for it in self.on:
            it[1] += dt
        self.on = [it for it in self.on if it[1] < LASTS[it[0]]]
        if len(self.motes):
            m = self.motes
            v = DUST[key][2]
            wide = aspect + 0.25
            m[:, 0] = (m[:, 0] + (v[0] - 0.55 * speed * 80.0 / (a.EYE + m[:, 2])) * dt / wide + 1.0) % 2.0 - 1.0
            m[:, 1] = (m[:, 1] + v[1] * dt / 1.2 + 1.0) % 2.0 - 1.0

    # ---- the picture
    def draw(self, r, folk: Folk, aspect: float, speed: float = 0.0) -> None:
        self.glows: list = []                        # (places, how wide, light) of every soft light
        self.lines: list = []                        # (from, to, how thick, light) of every line
        self._dust(aspect, speed)
        for what, t, data in self.on:
            k = self.light * min(1.0, (LASTS[what] - t) / 0.6)
            getattr(self, "_draw_" + what[3:])(r, folk, t, data, k)
        if self.lines:
            p, q, thick, light = (np.concatenate(v) for v in zip(*self.lines, strict=True))
            d = q - p
            r.draw_instanced(folk.box, folk.line, fx3d.streak_matrices((p + q) / 2, d, np.linalg.norm(d, axis=1), thick, (0, 0, 0)).astype(F32), light.astype(F32))
        if self.glows:
            p, wide, light = (np.concatenate(v) for v in zip(*self.glows, strict=True))
            r.draw_instanced(folk.card, folk.glow, _cards(p, wide), light.astype(F32))

    def _lit(self, p, wide, colour, k) -> None:
        p = np.atleast_2d(p)
        n = len(p)
        light = np.ones((n, 4))
        light[:, :3] = np.asarray(colour)[None] * np.broadcast_to(np.asarray(k, np.float64), (n,))[:, None]
        self.glows.append((p, np.broadcast_to(np.asarray(wide, np.float64), (n,)), light))

    def _line(self, points, thick, colour, k) -> None:
        n = len(points) - 1
        if n < 1:
            return
        light = np.ones((n, 4))
        light[:, :3] = np.asarray(colour)[None] * np.broadcast_to(np.asarray(k, np.float64), (n,))[:, None]
        self.lines.append((points[:-1], points[1:], np.broadcast_to(np.float64(thick), (n,)), light))

    def _dust(self, aspect: float, speed: float) -> None:
        m = self.motes
        if not len(m):
            return
        colour, bright, _v = DUST[self.key]
        p = a.DOWN[None] * m[:, 2:3] + (RIGHT[None] * m[:, :1] * (aspect + 0.25) + a.UP[None] * m[:, 1:2] * 1.2) * (HALF * (a.EYE + m[:, 2:3]))
        k = bright * m[:, 4] * (0.6 + 0.4 * np.sin(self.t * 1.3 + m[:, 3]))
        if speed > 0.05:                             # drawn out into lines, on the way
            far = 0.55 * speed * 80.0 / (a.EYE + m[:, 2]) * (HALF * (a.EYE + m[:, 2])) / 30.0
            n = len(m)
            light = np.ones((n, 4))
            light[:, :3] = lin(colour)[None] * (k / (1.0 + 0.5 * speed))[:, None]
            self.lines.append((p - RIGHT[None] * far[:, None] / 2, p + RIGHT[None] * (far[:, None] / 2 + 0.03), np.full(n, 0.035), light))
        else:
            self._lit(p, 0.10 + 0.10 * m[:, 4], lin(colour), k)

    # on a world
    def _draw_crack(self, r, folk, t, d, k) -> None:
        for line, start in d["lines"]:
            n = len(line) - 1
            far = (t - start) / 0.5 * n              # how far it has got
            if far <= 0:
                continue
            m = min(n, math.ceil(far))
            points = line[:m + 1].copy()
            if far < n:
                points[m] = line[m - 1] + (line[m] - line[m - 1]) * (far - (m - 1))
            age = np.maximum(t - start - np.arange(m) / n * 0.5, 0.0)
            self._line(points, 0.34, lin((190, 246, 255)), k * (0.35 + 1.6 * np.exp(-6.0 * age)) * np.linspace(1.0, 0.55, m))
            if far < n:
                self._lit(points[-1], 7.0, lin((150, 236, 255)), 0.8 * k)

    def _draw_bolt(self, r, folk, t, d, k) -> None:
        for line, start in d["lines"]:
            if t >= start:
                q = math.exp(-9.0 * (t - start))
                self._line(line, 0.30, lin((255, 206, 160)), 3.0 * q * k)
                self._lit(line[::3], 16.0, lin((255, 120, 60)), 0.5 * q * k)

    def _flicker(self, t, d, colour, bright, k, fall: float = 7.0) -> None:
        q = t - d["when"]
        on = d["share"] * np.where(q >= 0, np.minimum(1.0, q / 0.03) * np.exp(-fall * np.maximum(q, 0.0)), 0.0)
        self._lit(d["at"], d["wide"] * 2, lin(colour), on * bright * k)

    def _draw_whistler(self, r, folk, t, d, k) -> None:
        self._flicker(t, d, (190, 206, 255), 0.5, k)

    def _draw_storm(self, r, folk, t, d, k) -> None:
        self._flicker(t, d, (226, 196, 255), 0.36, k, 4.0)

    def _thrown(self, t, d, pull: float, life: float) -> tuple:
        age = t - d["born"]
        on = (age > 0) & (age < life)
        age = age[on][:, None]
        return nearer(d["at"] + d["v"][on] * age - d["up"] * (0.5 * pull * age * age)), age[:, 0], on

    def _draw_geyser(self, r, folk, t, d, k) -> None:
        p, age, on = self._thrown(t, d, 2.5, 2.6)
        if len(p):
            self._lit(p, d["wide"][on] * (1.0 + 1.6 * age), lin((206, 240, 255)), 0.22 * k * np.minimum(1.0, age / 0.2) * (1 - age / 2.6))

    def _draw_erupt(self, r, folk, t, d, k) -> None:
        self._lit(nearer(d["at"]), 26.0, lin((255, 90, 20)), 0.9 * k * min(1.0, t / 0.08) * math.exp(-0.9 * t))
        p, age, on = self._thrown(t, d, 9.0, 3.6)
        if len(p):
            hot = np.exp(-0.7 * age)[:, None]
            colour = lin((255, 190, 90)) * hot + lin((190, 30, 6)) * (1 - hot)
            light = np.ones((len(p), 4))
            light[:, :3] = colour * (0.55 * k * np.minimum(1.0, age / 0.1) * (1 - age / 3.6))[:, None]
            self.glows.append((p, d["wide"][on] * (0.8 + 0.4 * age), light))

    def _draw_rocket(self, r, folk, t, d, k) -> None:
        path = d["path"]
        far = min(1.0, t / 5.2) ** 1.25 * (len(path) - 1)
        i = min(len(path) - 2, int(far))
        head = path[i] + (path[i + 1] - path[i]) * (far - i)
        points = np.concatenate([path[:i + 1], head[None]])
        back = np.linspace(len(points) - 1, 0, max(1, len(points) - 1))
        self._line(points, 0.42, lin((255, 236, 214)), k * 0.75 * np.exp(-0.09 * back))
        self._lit(head, 7.0, lin((255, 196, 120)), 1.6 * k)

    # passing by
    def _where(self, t, d, what: str) -> tuple:
        """(where it is, how it lies, how long half a picture's height is down there)."""
        q = t / LASTS[what]
        x, y = (d["from"][i] + (d["to"][i] - d["from"][i]) * q for i in (0, 1))
        way = d["to"][0] - d["from"][0], d["to"][1] - d["from"][1]
        return under(x, y, d["deep"]), way, HALF * (a.EYE + d["deep"])

    def _draw_train(self, r, folk, t, d, k) -> None:
        p, way, _u = self._where(t, d, "ad_train")
        m = m3.translate(*p) @ heading(way, d["tip"])
        k *= 0.8
        r.draw(folk.engine, folk.steel, m, (k, k, k, 1.0))
        n = 9
        cars = np.stack([m @ m3.translate(-3.4 * (i + 1) - 0.4, 0.05 * math.sin(t * 1.1 - i * 0.7), 0.10 * math.sin(t * 0.8 - i * 0.6)) for i in range(n)]).astype(F32)
        tint = np.tile(F32((k, k, k, 1.0)), (n, 1))
        r.draw_instanced(folk.car, folk.rust, cars, tint)
        r.draw_instanced(folk.ore, folk.rubble, cars, tint)
        lamps = np.stack([(m @ (1.75, 0.3, 0.0, 1.0))[:3], *[(c @ (0.0, 0.5, 0.9, 1.0))[:3] for c in cars]])
        self._lit(lamps - a.DOWN * 2.0, np.array([5.0] + [1.3] * n), lin((255, 206, 130)), np.array([0.8] + [0.9] * n) * k * 1.6)
        self._lit((m @ (-1.75, 0.1, 0.0, 1.0))[:3], 3.6, lin((255, 120, 50)), k)

    def _draw_comet(self, r, folk, t, d, k) -> None:
        p, _way, u = self._where(t, d, "ad_comet")
        sun = a.sun_of(a.LOOKS[self.key])[0]
        off = -(sun - a.DOWN * (sun @ a.DOWN))       # its tail points away from the sun, whichever way it flies
        off = off / np.linalg.norm(off)
        s = np.linspace(0.0, 1.0, 26)
        bend = np.cross(off, a.DOWN)
        tail = p + off * (s[:, None] * 0.62 * u) + bend * (s[:, None] ** 2 * 0.10 * u)
        self._lit(tail, (0.05 + 0.20 * s) * u, lin((120, 216, 255)), 0.20 * k * (1 - s) ** 1.5)
        self._lit(p, 0.075 * u, lin((236, 252, 255)), 1.5 * k)
        self._lit(p, 0.20 * u, lin((120, 216, 255)), 0.5 * k)

    def _draw_song(self, r, folk, t, d, k) -> None:
        """Three great rays, the largest in front."""
        k *= 0.75
        for i, (back, side, big) in enumerate(((0.0, 0.0, 1.0), (-7.5, 4.6, 0.74), (-9.0, -4.4, 0.62))):
            p, way, _u = self._where(t, d, "ad_song")
            sway = 1.0 * math.sin(t * 0.7 + i * 1.7 + d["turn"])
            m = m3.translate(*p) @ heading(way, 0.18 * math.sin(t * 0.5 + i + d["turn"])) @ m3.translate(back, 0.0, side + sway) @ m3.rotate_y(-0.12 * math.cos(t * 0.7 + i * 1.7 + d["turn"])) @ m3.scale(big)
            tint = (k, k, k, 1.0)
            r.draw(folk.ray, folk.skin, m, tint)
            beat = t * 2.3 + i * 1.1
            for s in (1.0, -1.0):
                arm = m @ m3.scale(1, 1, s) @ m3.translate(0, 0, 0.55) @ m3.rotate_x(-0.55 * math.sin(beat))
                hand = arm @ m3.translate(0, 0, 2.15) @ m3.rotate_x(-0.75 * math.sin(beat - 0.9))
                r.draw(folk.arm, folk.skin, arm, tint)
                r.draw(folk.hand, folk.skin, hand, tint)
                self._lit(np.stack([(hand @ (-1.2, 0.1, 2.1, 1.0))[:3], (arm @ (0.5, 0.2, 1.4, 1.0))[:3]]), 1.1 * big, lin((150, 255, 210)), k * (0.8 + 0.5 * math.sin(t * 3.1 - i)))

    def _draw_beep(self, r, folk, t, d, k) -> None:
        p, way, _u = self._where(t, d, "ad_beep")
        m = m3.translate(*p) @ heading(way, d["tip"]) @ m3.rotate_y(d["turn"] + 0.06 * t)
        k *= 0.95
        r.draw(folk.bus, folk.foil, m, (k, k, k, 1.0))
        r.draw(folk.panels, folk.cells, m, (k, k, k, 1.0))
        on = math.exp(-5.0 * (t % 1.6))
        self._lit((m @ (0.0, 0.9, 0.0, 1.0))[:3], 2.4, lin((255, 70, 60)), 1.6 * on * k)

    def _draw_voice(self, r, folk, t, d, k) -> None:
        p, way, _u = self._where(t, d, "ad_voice")
        m = m3.translate(*p) @ heading(way, 0.75 * d["tip"] / abs(d["tip"])) @ m3.rotate_y(d["turn"] + 0.16 * t)
        k *= 0.95
        r.draw(folk.wheel, folk.white, m, (k, k, k, 1.0))
        a_ = (np.arange(20) + 0.5) * math.tau / 20
        rim = np.stack([(m @ (math.cos(v) * 8.0, 0.88, math.sin(v) * 8.0, 1.0))[:3] for v in a_])
        self._lit(rim - a.DOWN * 0.6, 1.0, lin((255, 226, 160)), 1.2 * k)
        self._lit((m @ (0.0, 3.7, 0.0, 1.0))[:3], 2.6, lin((255, 80, 70)), 1.6 * k * math.exp(-4.0 * (t % 2.0)))

    # streams
    def _flow(self, t, d) -> tuple:
        age = np.maximum(t - d["late"], 0.0)
        x, y = d["x"] + d["v"][:, 0] * age, d["y"] + d["v"][:, 1] * age
        p = np.stack([under(u, v, w) for u, v, w in zip(x, y, d["deep"], strict=True)])
        return p, age, np.minimum(1.0, age / 0.6)

    def _draw_grains(self, r, folk, t, d, k) -> None:
        p, _age, on = self._flow(t, d)
        shine = 0.35 + 0.65 * np.maximum(0.0, np.sin(t * 4.0 + d["turn"])) ** 3                 # each turns, and flashes when it faces the sun
        self._lit(p, 0.20 * d["size"], lin((255, 226, 184)), 0.9 * k * on * shine)

    def _draw_slag(self, r, folk, t, d, k) -> None:
        p, age, on = self._flow(t, d)
        hot = np.exp(-0.55 * age)[:, None]
        light = np.ones((len(p), 4))
        light[:, :3] = (lin((255, 150, 50)) * hot + lin((150, 24, 6)) * (1 - hot)) * (0.9 * k * on)[:, None]
        self.glows.append((p, 0.30 * d["size"], light))

    def _draw_spores(self, r, folk, t, d, k) -> None:
        p, _age, on = self._flow(t, d)
        p = p + a.UP[None] * (0.35 * np.sin(t * 1.1 + d["turn"]))[:, None]
        self._lit(p, 0.34 * d["size"], lin((226, 150, 255)), 0.8 * k * on * (0.5 + 0.5 * np.sin(t * 2.2 + d["turn"] * 2)))
