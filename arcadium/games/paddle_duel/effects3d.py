"""What happens for a moment at the table: sparks off leather, rails and goals, the light of a hit, and where the ball is when the
rules have no place for it.

A hit is answered by the table itself: a circle of light (``Run``) runs out from it through all the metal that is let into the
lacquer, further the harder it was and the longer the rally has gone on.

The rules stop a lost ball just over the edge and put the next one in the middle. Here it runs on, drops into the trough and
comes to rest there, and then somebody throws it back to the middle in a high arc. It hops there twice, and lies still long
before it is served.

Nothing here changes the game, or takes from its dice. Metres, as on the table.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import fx3d, mesh
from ...engine import math3d as m3
from ...engine.material import Material
from ...engine.renderer3d import MAX_PULSES, PointLight
from . import art3d, sound
from . import game as rules
from .art3d import BALL, END, HALF

G = 9.81
TROUGH = -0.075 + BALL                               # where the ball lies in it: its lining is 7.5 cm below the table's top
BOUNCE = 0.34                                        # how much of its speed a ball of glass keeps off wood
ROLL = 1.5                                           # and how fast it loses the rest as it rolls along the lining, per second
THROW = sound.BACK                                   # seconds it takes to come back to the middle
ARC = 0.30                                           # how high it flies on the way
HOPS = (0.13, 0.08)                                  # and how long each hop is that it makes there
BRASS = (255, 206, 140)
CLEAR = 0.95                    # no paper hangs nearer than this before the lens of whoever takes a photograph
PAPER = ((255, 206, 110), (250, 240, 220))           # what comes down from the ceiling for a winner, beside their own colour
SHEETS = 240
GOING = 2.7                                          # metres a second a run of light goes through the inlays
BREATH = 3.6                                         # seconds between two of them while nobody has begun


class Flight:
    """The ball when it is off the court: over the edge and into the trough, or on its way back."""

    def __init__(self):
        self.at: np.ndarray | None = None            # where it is, or None: where the rules have it
        self.v = np.zeros(3)
        self.landed = False                          # it has just come down in the middle
        self.back: float | None = None               # seconds since it was thrown back
        self.start = np.zeros(3)

    def lose(self, x: float, z: float, vx: float, vz: float) -> None:
        """It has run over the edge at that speed (metres a second)."""
        self.at = np.array((x, BALL, z), float)
        self.v = np.array((vx, 0.0, vz), float)
        self.back = None

    def throw(self) -> None:
        """Back to the middle with it."""
        if self.at is not None:
            self.back, self.start = 0.0, self.at.copy()

    def clear(self) -> None:
        self.at = self.back = None

    def step(self, dt: float) -> tuple:
        """Goes on for ``dt`` seconds. How far it has moved across the table, for the way it rolls."""
        if self.at is None or dt <= 0:
            return 0.0, 0.0
        old = self.at.copy()
        if self.back is not None:
            self.landed = self.back < THROW <= self.back + dt
            self.back += dt
            if self.back >= THROW:
                t = self.back - THROW
                for hop in HOPS:
                    if t < hop:
                        self.at = np.array((0.0, BALL + 0.5 * G * t * (hop - t), 0.0))
                        return 0.0, 0.0
                    t -= hop
                self.clear()
                return 0.0, 0.0
            k = self.back / THROW
            self.at = self.start + (np.array((0.0, BALL, 0.0)) - self.start) * k
            self.at[1] += ARC * 4 * k * (1 - k)
            return 0.0, 0.0
        n = max(1, math.ceil(dt / 0.004))
        for _ in range(n):
            self._fall(dt / n)
        return float(self.at[0] - old[0]), float(self.at[2] - old[2])

    def _fall(self, h: float) -> None:
        at, v = self.at, self.v
        s = math.copysign(1.0, at[0])
        v[1] -= G * h
        at += v * h
        if at[1] < TROUGH:
            at[1] = TROUGH
            v[1] = -v[1] * BOUNCE if v[1] < -0.25 else 0.0
            v[[0, 2]] *= math.exp(-ROLL * h)
        near = HALF[0] + BALL if at[1] < BALL * 0.6 else HALF[0] * 0.5             # (once it is down it can't come back over the edge)
        far = HALF[0] + END - BALL
        out = at[0] * s
        if out > far:
            at[0], v[0] = s * far, -abs(v[0]) * s * BOUNCE
        elif out < near:
            at[0], v[0] = s * near, abs(v[0]) * s * BOUNCE
        side = HALF[1] - BALL
        if abs(at[2]) > side:
            at[2] = math.copysign(side, at[2])
            v[2] = -v[2] * BOUNCE


class Flash:
    """The light of a hit, over the place where it was."""

    __slots__ = ("x", "z", "colour", "power", "reach", "life", "age")

    def __init__(self, x, z, colour, power, reach, life):
        self.x, self.z, self.colour, self.power, self.reach, self.life, self.age = x, z, colour, power, reach, life, 0.0


class Run:
    """A circle of light on its way through the metal in the table. It may still have to wait (a negative ``age``)."""

    __slots__ = ("x", "z", "light", "power", "wide", "life", "age")

    def __init__(self, x, z, colour, power, wide, life, wait=0.0):
        self.x, self.z, self.light, self.power, self.wide, self.life, self.age = x, z, art3d.lin(colour), power, wide, life, -wait

    @property
    def now(self) -> tuple:
        """As the renderer takes it: (where, how far it has come, how wide it is, its light)."""
        k = self.age / self.life
        far = GOING * self.life * (1.0 - (1.0 - k) ** 1.6) / 1.6              # (it slows down as it dies away)
        glow = self.power * (1.0 - k) ** 1.5
        return (self.x, self.z), far, self.wide * (0.6 + 0.9 * k), tuple(float(c) * glow for c in self.light)


class Bits:
    """What sparks are made of: it belongs to the window, like everything on the GPU."""

    def __init__(self, ctx):
        self.box = mesh.Mesh(ctx, mesh.box())
        self.hot = Material("spark", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False)
        a = np.linspace(0, math.tau, 65)[:-1]
        edge = np.stack([np.cos(a), np.zeros(64), np.sin(a)], axis=1)
        k, j = np.arange(64), (np.arange(64) + 1) % 64
        self.ring = mesh.Mesh(ctx, mesh.MeshData(np.concatenate([edge * 0.955, edge]), np.tile((0.0, 1.0, 0.0), (128, 1)), None, np.stack([k, j, k + 64, j, j + 64, k + 64], axis=1).reshape(-1)))
        self.light = Material("ring of light", base_color=(0, 0, 0), alpha_mode="add", emissive=(255, 255, 255), double_sided=True, casts_shadow=False)
        self.sheet = Material("paper", base_color=(255, 255, 255), roughness=0.55, double_sided=True, translucency=0.35, casts_shadow=False)
        self.made = [self.box, self.ring]

    def release(self) -> None:
        for piece in self.made:
            piece.release()


class Effects:
    """Everything that is over again in a second. Told of moments in the rules' own pixels."""

    def __init__(self, seed: int = 4, amount: float = 1.0):
        self.rng = np.random.default_rng(seed)
        self.amount = amount                         # the setting for how many particles
        self.pool = fx3d.Pool(420, gravity=4.5, drag=1.6)
        self.flashes: list[Flash] = []
        self.rings: list[Flash] = []                 # circles of light that run out over the lacquer,
        self.runs: list[Run] = []                    # and those that run through the metal in it
        self.breath = 0.0
        self.paper = fx3d.Pool(SHEETS, gravity=3.4, drag=2.4)
        self.falling = np.zeros((SHEETS, 3))         # how each sheet is turned,
        self.spin = np.zeros((SHEETS, 3))            # and how fast that changes
        self.flight = Flight()
        self._ember = 0.0

    # ------------------------------------------------------------------ moments
    def _sparks(self, x, z, colour, n: int, way: float, spread: float, power: float) -> None:
        """A handful of them from a place on the table, ``way`` degrees round (0 to the right, 90 towards you)."""
        n = round(n * self.amount)
        if n <= 0:
            return
        rng = self.rng
        a, v = np.radians(way + rng.uniform(-spread, spread, n)), rng.uniform(0.3, 2.0, n) * (0.6 + 0.7 * power)
        light = np.float32(art3d.lin(colour)) * 0.5 + np.float32(art3d.lin(BRASS)) * 0.5
        rgb = np.concatenate([light[None] * rng.uniform(1.6, 5.0, (n, 1)), np.ones((n, 1))], axis=1)
        self.pool.spawn(np.tile((x, BALL, z), (n, 1)), np.stack([np.cos(a) * v, rng.uniform(0.1, 1.1, n), np.sin(a) * v], axis=1),
                        rng.uniform(0.15, 0.5, n), rng.uniform(0.0016, 0.0034, n), rgb, floor=0.001)

    def _flash(self, x, z, colour, power: float, reach: float, life: float) -> None:
        self.flashes = [*self.flashes[-3:], Flash(x, z, colour, power, reach, life)]

    def _ring(self, x, z, colour, power: float, reach: float, life: float) -> None:
        self.rings = [*self.rings[-3:], Flash(x, z, colour, power, reach, life)]

    def run(self, x, z, colour, power: float, wide: float, life: float, wait: float = 0.0) -> None:
        self.runs = [*self.runs[-7:], Run(x, z, colour, power, wide, life, wait)]

    def hit(self, x: float, y: float, side: int, hard: float, off: float = 0.0, spin: float = 0.0, tense: float = 0.0) -> None:
        """The ball meets leather. ``hard``: how close to its usual top speed it leaves (0-1). ``off``: how far from the paddle's
        middle (-1 to 1): its very end is brass. ``spin``: what the swipe has given it, thrown off to that side. ``tense``: how long the
        rally has gone on (0-1)."""
        at, tone = art3d.on_table(x, y), art3d.GLOW[side]
        self.run(*at, tone, 2.0 + 2.0 * hard + 2.6 * tense, 0.05 + 0.03 * hard, 0.42 + 0.30 * hard + 0.30 * tense)
        way = 0.0 if side == 0 else 180.0
        self._sparks(*at, tone, 22, way, 55.0, 0.6 + hard)
        self._flash(*at, tone, 0.6 + 0.6 * hard, 1.6, 0.20)
        if abs(off) > rules.TIP:
            self._sparks(*at, BRASS, 26, way, 85.0, 1.3)
            self._flash(*at, BRASS, 1.4, 1.1, 0.12)
        if abs(spin) > rules.SWIPE:
            self._sparks(*at, (255, 255, 255), round(18 * abs(spin)), 90.0 if spin > 0 else 270.0, 24.0, 1.1)

    def wall(self, x: float, y: float) -> None:
        """And a rail: a strip of rubber, so there is less to see."""
        at = art3d.on_table(x, y)
        self.run(*at, BRASS, 1.5, 0.04, 0.34)
        self._sparks(*at, (240, 236, 226), 12, 90.0 if at[1] < 0 else 270.0, 50.0, 0.5)

    def goal(self, x: float, y: float, vx: float, vy: float, scorer: int) -> None:
        """Over the edge: a burst in the colour of whoever made the point."""
        at, tone = art3d.on_table(x, y), art3d.GLOW[scorer]
        s = math.copysign(1.0, at[0])
        edge = s * HALF[0], max(-HALF[1], min(HALF[1], at[1]))
        self._sparks(*edge, tone, 44, 0.0, 180.0, 1.1)
        self._sparks(*edge, (255, 255, 255), 20, 180.0 if s > 0 else 0.0, 70.0, 1.2)
        self._flash(edge[0] - s * 0.10, edge[1], tone, 3.2, 2.2, 0.5)
        self.run(*edge, tone, 9.0, 0.13, 1.25)
        self.run(*edge, tone, 4.0, 0.07, 1.25, 0.16)
        self.flight.lose(at[0], at[1], vx / art3d.PX, vy / art3d.PX)

    def serve(self) -> None:
        self.flight.throw()

    def land(self) -> None:
        """It is back in the middle."""
        self._ring(0.0, 0.0, BRASS, 0.55, 0.15, 0.32)

    def launch(self, side: int) -> None:
        """Off it goes, towards that side."""
        self.run(0.0, 0.0, art3d.GLOW[side], 4.2, 0.07, 0.75)
        self._ring(0.0, 0.0, art3d.GLOW[side], 1.1, 0.34, 0.45)
        self._sparks(0.0, 0.0, BRASS, 14, 0.0 if side == 0 else 180.0, 40.0, 0.7)

    def count(self, n: int) -> None:
        """Three, two, one: the table counts as well."""
        self.run(0.0, 0.0, BRASS, 1.4 + 0.6 * (3 - n), 0.05, 0.34 + 0.08 * (3 - n))

    def near(self, x: float, y: float, side: int) -> None:
        """Past a paddle, by a hair: the end of it that was so close catches the light."""
        at = art3d.on_table(x, y)
        self._flash(*at, (255, 250, 240), 1.0, 0.9, 0.20)
        self._sparks(*at, art3d.GLOW[side], 8, 180.0 if side == 0 else 0.0, 35.0, 0.8)

    def best(self) -> None:
        """Nobody has played a longer rally: twice through the whole table."""
        for i in range(2):
            self.run(0.0, 0.0, (255, 206, 110), 5.0, 0.08, 1.0, 0.14 * i)

    def breathe(self, dt: float) -> None:
        """Nobody has begun, and the table waits."""
        self.breath += dt
        if self.breath >= BREATH:
            self.breath -= BREATH
            self.run(0.0, 0.0, BRASS, 1.5, 0.16, 1.7)

    def glow(self, at, hot: float, dt: float) -> None:
        """A ball that has gone back and forth for long enough leaves embers behind."""
        self._ember += max(0.0, hot - 0.7) * 200.0 * dt * self.amount
        n, self._ember = int(self._ember), self._ember % 1.0
        if n:
            rng = self.rng
            rgb = np.concatenate([np.float32(art3d.ball_light(hot))[None] * rng.uniform(2.0, 5.0, (n, 1)), np.ones((n, 1))], axis=1)
            self.pool.spawn(np.array(at) + rng.uniform(-0.012, 0.012, (n, 3)), rng.uniform((-0.25, 0.1, -0.25), (0.25, 0.75, 0.25), (n, 3)), rng.uniform(0.2, 0.6, n), rng.uniform(0.0014, 0.0028, n), rgb, floor=0.001)

    def won(self, winner: int) -> None:
        """Paper from the ceiling, for whoever has won, and one run of light after the other."""
        for i in range(4):
            self.run(0.0, 0.0, art3d.GLOW[winner] if i % 2 == 0 else (255, 206, 110), 6.0 - i, 0.10, 1.3, 0.55 + 0.42 * i)
        n = round(SHEETS * min(1.0, self.amount))
        if n <= 0:
            return
        rng = self.rng
        tones = np.float32([art3d.lin(c) for c in (art3d.GLOW[winner], *PAPER)])[rng.integers(0, 3, n)]
        i = (self.paper.next + np.arange(n)) % SHEETS
        self.falling[i], self.spin[i] = rng.uniform(0, math.tau, (n, 3)), rng.uniform(-9.0, 9.0, (n, 3))
        self.paper.spawn(rng.uniform((-1.5, 0.75, -0.85), (1.5, 2.3, 0.80), (n, 3)), rng.uniform((-0.3, -0.6, -0.2), (0.3, 0.3, 0.2), (n, 3)), rng.uniform(2.6, 4.4, n), rng.uniform(0.8, 1.35, n),
                         np.concatenate([tones, np.ones((n, 1), np.float32)], axis=1), floor=0.003)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        self.pool.update(dt)
        for f in self.flashes:
            f.age += dt
        for f in self.rings:
            f.age += dt
        self.flashes = [f for f in self.flashes if f.age < f.life]
        self.rings = [f for f in self.rings if f.age < f.life]
        for f in self.runs:
            f.age += dt
        self.runs = [f for f in self.runs if f.age < f.life]
        self.paper.update(dt)
        up = self.paper.pos[:, 1:2] > 0.012          # (what has come down lies still, and flat)
        self.falling += self.spin * up * dt
        self.falling[:, (0, 2)] *= np.where(up, 1.0, max(0.0, 1.0 - 14.0 * dt))

    def clear(self) -> None:
        self.pool.clear()
        self.paper.clear()
        self.flashes, self.rings, self.runs = [], [], []
        self.flight.clear()

    def lamps(self) -> list:
        """The light of what was hit: it lies on the lacquer, the rails and whoever sits there."""
        return [PointLight((f.x, 0.10, f.z), f.colour, f.power * (1 - f.age / f.life) ** 2, f.reach, soft=0.06, haze=0.0, above=art3d.UNDER) for f in self.flashes]

    def pulses(self) -> list:
        """What runs through the metal just now: the four strongest."""
        now = sorted((f for f in self.runs if f.age >= 0.0), key=lambda f: f.power * (1.0 - f.age / f.life) ** 1.5)
        return [f.now for f in now[-MAX_PULSES:]]

    def draw(self, r, bits: Bits, eye) -> None:
        """``eye``: where it is seen from."""
        p = self.pool
        i = p.alive
        if len(i):
            tint = p.color[i].copy()
            tint[:, :3] *= (p.fade(i) ** 0.8)[:, None]
            r.draw_instanced(bits.box, bits.hot, fx3d.streak_matrices(p.pos[i], p.vel[i], 0.006 + np.linalg.norm(p.vel[i], axis=1) * 0.022, p.scale[i], (0, 0, 0)).astype(np.float32), tint)
        if self.rings:
            k = [f.age / f.life for f in self.rings]
            size = [f.reach * (1 - (1 - q) ** 2.4) + 0.01 for f, q in zip(self.rings, k, strict=True)]
            r.draw_instanced(bits.ring, bits.light, np.stack([m3.translate(f.x, 0.0016, f.z) @ m3.scale(s) for f, s in zip(self.rings, size, strict=True)]),
                             np.float32([(*(c * f.power * (1 - q) ** 1.5 for c in art3d.lin(f.colour)), 1.0) for f, q in zip(self.rings, k, strict=True)]))
        p = self.paper
        i = p.alive
        i = i[np.linalg.norm(p.pos[i] - np.float32(eye), axis=1) > CLEAR]
        if len(i):
            ms = fx3d.tumble(p.pos[i], self.falling[i]) @ np.stack([np.diag((0.030 * s, 0.0006, 0.018 * s, 1.0)) for s in p.scale[i]])
            tint = p.color[i].copy()
            tint[:, 3] = np.clip(p.life[i] / 0.5, 0.0, 1.0)
            r.draw_instanced(bits.box, bits.sheet, ms.astype(np.float32), tint)
