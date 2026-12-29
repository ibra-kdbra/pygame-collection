"""What happens for a moment at the table: sparks off leather, rails and goals, the light of a hit, and where the ball is when the
rules have no place for it.

The rules stop a lost ball just over the edge and put the next one in the middle. Here it runs on, drops into the trough and
comes to rest there, and then somebody throws it back to the middle in a high arc, which is over long before it is served.

Nothing here changes the game, or takes from its dice. Metres, as on the table.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import fx3d, mesh
from ...engine.material import Material
from ...engine.renderer3d import PointLight
from . import art3d
from .art3d import BALL, END, HALF

G = 9.81
TROUGH = -0.075 + BALL                               # where the ball lies in it: its lining is 7.5 cm below the table's top
BOUNCE = 0.34                                        # how much of its speed a ball of glass keeps off wood
ROLL = 1.5                                           # and how fast it loses the rest as it rolls along the lining, per second
THROW = 0.55                                         # seconds it takes to come back to the middle
ARC = 0.30                                           # how high it flies on the way
BRASS = (255, 206, 140)


class Flight:
    """The ball when it is off the court: over the edge and into the trough, or on its way back."""

    def __init__(self):
        self.at: np.ndarray | None = None            # where it is, or None: where the rules have it
        self.v = np.zeros(3)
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
            self.back += dt
            k = min(1.0, self.back / THROW)
            self.at = self.start + (np.array((0.0, BALL, 0.0)) - self.start) * k
            self.at[1] += ARC * 4 * k * (1 - k)
            if k >= 1.0:
                self.clear()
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


class Bits:
    """What sparks are made of: it belongs to the window, like everything on the GPU."""

    def __init__(self, ctx):
        self.box = mesh.Mesh(ctx, mesh.box())
        self.hot = Material("spark", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False)
        self.made = [self.box]

    def release(self) -> None:
        self.box.release()


class Effects:
    """Everything that is over again in a second. Told of moments in the rules' own pixels."""

    def __init__(self, seed: int = 4, amount: float = 1.0):
        self.rng = np.random.default_rng(seed)
        self.amount = amount                         # the setting for how many particles
        self.pool = fx3d.Pool(420, gravity=4.5, drag=1.6)
        self.flashes: list[Flash] = []
        self.flight = Flight()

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

    def hit(self, x: float, y: float, side: int, hard: float) -> None:
        """The ball meets leather. ``hard``: how close to its usual top speed it leaves (0-1)."""
        at, tone = art3d.on_table(x, y), art3d.GLOW[side]
        self._sparks(*at, tone, 22, 0.0 if side == 0 else 180.0, 55.0, 0.6 + hard)
        self._flash(*at, tone, 0.8 + 0.7 * hard, 1.6, 0.22)

    def wall(self, x: float, y: float) -> None:
        """And a rail: a strip of rubber, so there is less to see."""
        at = art3d.on_table(x, y)
        self._sparks(*at, (240, 236, 226), 12, 90.0 if at[1] < 0 else 270.0, 50.0, 0.5)

    def goal(self, x: float, y: float, vx: float, vy: float, scorer: int) -> None:
        """Over the edge: a burst in the colour of whoever made the point."""
        at, tone = art3d.on_table(x, y), art3d.GLOW[scorer]
        s = math.copysign(1.0, at[0])
        edge = s * HALF[0], max(-HALF[1], min(HALF[1], at[1]))
        self._sparks(*edge, tone, 44, 0.0, 180.0, 1.1)
        self._sparks(*edge, (255, 255, 255), 20, 180.0 if s > 0 else 0.0, 70.0, 1.2)
        self._flash(edge[0] - s * 0.10, edge[1], tone, 3.2, 2.2, 0.5)
        self.flight.lose(at[0], at[1], vx / art3d.PX, vy / art3d.PX)

    def serve(self) -> None:
        self.flight.throw()

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        self.pool.update(dt)
        for f in self.flashes:
            f.age += dt
        self.flashes = [f for f in self.flashes if f.age < f.life]

    def clear(self) -> None:
        self.pool.clear()
        self.flashes = []
        self.flight.clear()

    def lamps(self) -> list:
        """The light of what was hit: it lies on the lacquer, the rails and whoever sits there."""
        return [PointLight((f.x, 0.10, f.z), f.colour, f.power * (1 - f.age / f.life) ** 2, f.reach, soft=0.06, haze=0.0, above=art3d.UNDER) for f in self.flashes]

    def draw(self, r, bits: Bits) -> None:
        p = self.pool
        i = p.alive
        if len(i):
            tint = p.color[i].copy()
            tint[:, :3] *= (p.fade(i) ** 0.8)[:, None]
            r.draw_instanced(bits.box, bits.hot, fx3d.streak_matrices(p.pos[i], p.vel[i], 0.006 + np.linalg.norm(p.vel[i], axis=1) * 0.022, p.scale[i], (0, 0, 0)).astype(np.float32), tint)
