"""Neon Arena's 3D effects: what is left of a tube when it breaks, and the light that runs out of it.

Everything is in metres, with the net at height 0 (``net3d.place`` gives the way from the game's pixels). A thing of glass
breaks into three: sparks, its gas in a short cloud, and splinters that fall through the net and bounce on the asphalt.
All of it lights the ground. Every effect uses its own random numbers, never the game's.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import fx3d, mesh
from ...engine import math3d as m3
from ...engine.material import Material
from .cast3d import GAS, GEM, RIDE, SHIP, SHOT, lin
from .net3d import METRE, place
from .yard3d import FLOOR

AMBER, CYAN = (255, 160, 60), (60, 190, 255)
# what breaks: how many sparks, how fast (m/s), splinters, puffs of gas, how wide those are, how far the ring runs (m)
BURST = {"c": (15, 9.0, 7, 5, 1.3, 0.65), "w": (16, 9.0, 8, 5, 1.3, 0.70), "s": (24, 11.5, 12, 8, 1.6, 0.95), "m": (10, 8.0, 4, 3, 1.0, 0.50),
         "n": (36, 11.5, 14, 9, 1.8, 1.10), "h": (90, 15.0, 26, 22, 2.8, 2.60)}
RINGS = 28                                           # at most
LYING = 420                                          # splinters in the air and on the ground, at most
SWEPT = (2.6, 5.5)                                   # seconds they lie there: what was broken where can be seen for a while


class Bits:
    """What the effects are made of, shared by every game."""

    def __init__(self, ctx, cast):
        self.shard, self.splinter = cast.shard, cast.splinter
        self.streak = mesh.Mesh(ctx, mesh.box())
        self.puff = mesh.Mesh(ctx, mesh.plane(1.0, 1.0, uv_scale=1.0))
        self.ring, self.front, self.line = (mesh.Mesh(ctx, fx3d.hoop(sides, thin)) for sides, thin in ((64, 0.26), (128, 0.10), (64, 0.09)))
        self.soft = fx3d.soft_disc(ctx)
        self.spark = Material("spark", base_color=(0, 0, 0), roughness=1.0, emissive=(255, 255, 255), casts_shadow=False)
        self.glow = Material("glow", base_color=(0, 0, 0), base_color_tex=self.soft, roughness=1.0, alpha_mode="add", emissive=(255, 255, 255), double_sided=True, casts_shadow=False, fog=0.0)
        self.made = [self.streak, self.puff, self.ring, self.front, self.line]

    def release(self) -> None:
        for thing in (*self.made, self.soft):
            thing.release()


class Effects:
    """Every 3D effect of one game. Places are in the game's pixels."""

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density                       # the player's Particles setting
        self.rng = np.random.default_rng(seed)
        self.sparks = fx3d.Pool(1400, drag=2.4)
        self.glass = fx3d.Pool(LYING, gravity=5.0, drag=0.8)
        self.gas = fx3d.Pool(170, drag=3.0)
        self.turn = self.rng.uniform(0, math.tau, (LYING, 3))
        self.spin = self.rng.normal(0, 7.0, (LYING, 3))
        self.owed = 0.0                              # embers the ship's flame has yet to give off
        self.rings: list[list] = []                  # x, z, age, life, how wide, light, whether it closes in
        self.flashes: list[list] = []                # x, z, light, reach, seconds left, in all

    def clear(self) -> None:
        for pool in (self.sparks, self.glass, self.gas):
            pool.clear()
        self.rings, self.flashes = [], []

    # ------------------------------------------------------------------ what they are made from
    def _many(self, n: float) -> int:
        return round(n * self.density)

    def spray(self, x, y, n, colours, speed, life=(0.3, 0.9), way: float | None = None, spread: float = 0.6, size=(0.02, 0.036)) -> None:
        """Sparks, all round or, with ``way`` (an angle in the game's plane), in a cone that way."""
        rng, n = self.rng, self._many(n)
        if n <= 0:
            return
        wx, wz = place(x, y)
        a = rng.uniform(0, math.tau, n) if way is None else way + rng.normal(0, spread, n)
        v, up = rng.uniform(speed * 0.18, speed, n), rng.uniform(-0.25, 0.7, n)
        light = np.array([lin(c) for c in colours])[rng.integers(0, len(colours), n)] * rng.uniform(3.5, 8.0, (n, 1))
        self.sparks.spawn(np.tile((wx, RIDE, wz), (n, 1)), np.stack([np.cos(a) * v, up * v * 0.6, np.sin(a) * v], axis=1), rng.uniform(*life, n), rng.uniform(*size, n),
                          np.concatenate([light, np.ones((n, 1))], axis=1))

    def splinters(self, x, y, n, colour, speed: float = 5.0) -> None:
        rng, n = self.rng, self._many(n)
        if n <= 0:
            return
        wx, wz = place(x, y)
        a, v = rng.uniform(0, math.tau, n), rng.uniform(speed * 0.2, speed, n)
        self.glass.spawn(np.tile((wx, RIDE, wz), (n, 1)), np.stack([np.cos(a) * v, rng.uniform(0.5, 3.0, n), np.sin(a) * v], axis=1), rng.uniform(*SWEPT, n),
                         rng.uniform(0.8, 1.7, n), (*(0.25 + lin(colour) * 1.6), 1.0), floor=FLOOR + 0.03)

    def puff(self, x, y, n, colour, wide: float, speed: float = 3.2, life=(0.35, 0.8)) -> None:
        rng, n = self.rng, self._many(n)
        if n <= 0:
            return
        wx, wz = place(x, y)
        a, v = rng.uniform(0, math.tau, n), rng.uniform(0, speed, n)
        self.gas.spawn(np.tile((wx, RIDE + 0.1, wz), (n, 1)), np.stack([np.cos(a) * v, rng.uniform(0, 0.6, n), np.sin(a) * v], axis=1), rng.uniform(*life, n),
                       wide * rng.uniform(0.7, 1.2, n), (*(lin(colour) * 0.42), 1.0), grow=wide * 1.7)

    def hoop(self, x, y, wide: float, colour, life: float = 0.3, strong: float = 5.0, closing: bool = False) -> None:
        self.rings = [*self.rings[-RINGS + 1:], [*place(x, y), 0.0, life, wide, lin(colour, strong), closing]]

    def flash(self, x, y, colour, strong: float, reach: float = 7.0, life: float = 0.3) -> None:
        """A light on the ground that fades in ``life`` seconds."""
        self.flashes = [*self.flashes[-23:], [*place(x, y), lin(colour, strong), reach, life, life]]

    # ------------------------------------------------------------------ moments
    def kill(self, e, key: str) -> None:
        """Something is destroyed. ``key``: its kind, with "m" for a splitter's small ones."""
        n, fast, glass, gas, wide, ring = BURST[key]
        colour = GAS[key]
        pale = tuple(c + (255 - c) * 0.6 for c in colour)
        self.spray(e.x, e.y, n, (colour, pale, colour), fast)
        self.splinters(e.x, e.y, glass, colour, 5.0 if key != "h" else 9.0)
        self.puff(e.x, e.y, gas, colour, wide, 3.2 if key != "h" else 7.0)
        self.hoop(e.x, e.y, ring, colour, 0.3 if key != "h" else 0.55)
        self.flash(e.x, e.y, colour, 46.0 if key in ("s", "n") else 180.0 if key == "h" else 24.0, 6.0 if key != "h" else 12.0, 0.28 if key != "h" else 0.6)

    def link(self, x, y) -> None:
        """A link of a snake goes after its head."""
        self.spray(x, y, 9, (GAS["n"],), 6.0, (0.2, 0.5))
        self.splinters(x, y, 2, (120, 118, 116), 3.0)
        self.flash(x, y, GAS["n"], 9.0, 4.0, 0.2)

    def hit(self, x, y, colour, way: float) -> None:
        """A shot that did something: sparks back where it came from."""
        self.spray(x, y, 7, (colour, (255, 255, 255)), 7.5, (0.12, 0.3), way + math.pi, 0.8)

    def clink(self, x, y, way: float) -> None:
        """A shot that did nothing: it glances off steel."""
        self.spray(x, y, 5, (SHOT,), 6.0, (0.1, 0.25), way + math.pi, 0.5)

    def wall(self, x, y, way: float) -> None:
        self.spray(x, y, 5, (SHOT,), 4.5, (0.1, 0.25), way + math.pi, 0.9)
        self.flash(x, y, SHOT, 4.0, 3.0, 0.12)

    def born(self, e) -> None:
        """A dead tube has caught."""
        self.spray(e.x, e.y, 12, (GAS[e.kind],), 4.5, (0.2, 0.4))
        self.flash(e.x, e.y, GAS[e.kind], 14.0, 5.0, 0.2)

    def swallow(self, hole, e) -> None:
        """A gravity well takes something in."""
        self.spray(hole.x, hole.y, 12, (GAS[e.kind],), 5.5, (0.2, 0.45))
        self.hoop(hole.x, hole.y, 1.5, GAS["h"], 0.25, 3.0, closing=True)

    def gem(self, x, y) -> None:
        self.spray(x, y, 5, (GEM,), 3.4, (0.15, 0.3))

    def wake(self, x, y, push, dt: float) -> None:
        """Embers of the ship's flame. ``push``: where it is pushed (0 to 1 each way)."""
        strong = min(1.0, math.hypot(*push))
        self.owed = min(3.0, self.owed + 55.0 * strong * strong * dt)
        n, self.owed = int(self.owed), self.owed % 1.0
        if n:
            way = math.atan2(push[1], push[0])
            self.spray(x - math.cos(way) * 14, y - math.sin(way) * 14, n, (AMBER, AMBER, CYAN), 3.4, (0.18, 0.5), way + math.pi, 0.22, (0.012, 0.022))

    def empty(self, x, y) -> None:
        """There is no bomb left: a few sparks, and that is all."""
        self.spray(x, y, 14, (CYAN,), 3.0, (0.12, 0.28))
        self.hoop(x, y, 0.7, CYAN, 0.18, 1.6, closing=True)

    def catch(self, places, colour) -> None:
        """A letter of the sign has got its current: sparks at ``places`` (metres)."""
        rng = self.rng
        p = np.asarray(places, float)[: self._many(len(places))]
        if len(p):
            light = np.tile((*(lin(colour) * 5.0 + 0.5), 1.0), (len(p), 1))
            self.sparks.spawn(p, np.stack([rng.normal(0, 1.6, len(p)), rng.uniform(0.5, 2.4, len(p)), rng.uniform(0.2, 2.4, len(p))], 1), rng.uniform(0.2, 0.6, len(p)), rng.uniform(0.014, 0.026, len(p)), light)

    def lost(self, x, y) -> None:
        """Your ship breaks."""
        self.spray(x, y, 80, (SHIP, CYAN, AMBER), 17.0, (0.4, 1.1), size=(0.024, 0.044))
        self.splinters(x, y, 26, SHIP, 8.0)
        self.puff(x, y, 16, CYAN, 2.4, 5.0, (0.5, 1.0))
        self.hoop(x, y, 2.0, SHIP, 0.5, 7.0)
        self.hoop(x, y, 5.5, CYAN, 0.75, 3.5)
        self.flash(x, y, SHIP, 260.0, 14.0, 0.7)

    def back(self, x, y) -> None:
        """And another takes its place."""
        self.hoop(x, y, 3.2, CYAN, 0.45, 5.0, closing=True)
        self.spray(x, y, 26, (SHIP, CYAN), 7.0, (0.3, 0.6))
        self.flash(x, y, CYAN, 90.0, 9.0, 0.5)

    def bomb(self, x, y) -> None:
        self.spray(x, y, 70, (SHIP, CYAN), 22.0, (0.4, 0.8), size=(0.024, 0.044))
        self.flash(x, y, SHIP, 320.0, 16.0, 0.6)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        for pool in (self.sparks, self.glass, self.gas):
            pool.update(dt)
        flying = self.glass.pos[:, 1] > self.glass.floor + 0.02
        self.turn[flying] += self.spin[flying] * dt
        for r in self.rings:
            r[2] += dt
        self.rings = [r for r in self.rings if r[2] < r[3]]
        for f in self.flashes:
            f[4] -= dt
        self.flashes = [f for f in self.flashes if f[4] > 0]

    def draw(self, r, bits: Bits, ground) -> None:
        """Everything, in a draw for each kind and one for each ring, and what it throws on the ground."""
        p, i = self.sparks, self.sparks.alive
        if len(i):
            tint = p.color[i].copy()
            tint[:, :3] *= (p.fade(i) ** 0.7)[:, None]
            fast = np.linalg.norm(p.vel[i], axis=1)
            r.draw_instanced(bits.streak, bits.spark, fx3d.streak_matrices(p.pos[i], p.vel[i], 0.05 + fast * 0.045, p.scale[i], (0, 0, 0)), tint)
            ground.add(p.pos[i][::3], tint[::3, :3] * 0.35, 2.0)
        p, i = self.glass, self.glass.alive
        if len(i):
            m = fx3d.tumble(p.pos[i], self.turn[i])
            m[:, :3, :3] *= (p.scale[i] * np.minimum(p.life[i] * 3.0, 1.0))[:, None, None]
            tint = p.color[i].copy()                 # they catch the light in the air, and on the ground hardly
            tint[:, :3] *= np.clip(0.45 + 0.55 * (p.pos[i, 1] - FLOOR) / 0.6, 0.45, 1.0)[:, None]
            r.draw_instanced(bits.shard, bits.splinter, m.astype(np.float32), tint)
        p, i = self.gas, self.gas.alive
        if len(i):
            m = np.zeros((len(i), 4, 4), np.float32)
            m[:, 0, 0] = m[:, 2, 2] = p.scale[i]
            m[:, 1, 1] = m[:, 3, 3] = 1.0
            m[:, :3, 3] = p.pos[i]
            tint = p.color[i].copy()
            tint[:, :3] *= p.fade(i)[:, None] ** 2
            r.draw_instanced(bits.puff, bits.glow, m, tint)
            ground.add(p.pos[i], tint[:, :3] * 9.0, 4.0)
        for x, z, age, life, wide, light, closing in self.rings:
            k = age / life
            far, bright = (wide * (1 - k) + 0.05, k ** 0.5) if closing else (0.2 + wide * k ** 0.5, (1 - k) ** 2)
            r.draw(bits.ring, bits.glow, self._flat(x, z, RIDE - 0.1) @ m3.scale(far), tint=(*(light * bright), 1.0))
        for x, z, light, reach, left, total in self.flashes:
            ground.add([(x, RIDE + 0.6, z)], light * (left / total) ** 2, reach)

    @staticmethod
    def _flat(x, z, y):
        return m3.translate(x, y, z) @ m3.rotate_x(-math.pi / 2)

    def shield(self, r, bits: Bits, x, y, left: float) -> None:
        """Nothing can touch a ship that has just arrived: a ring that closes round it as that runs out (``left``: 1 to 0)."""
        wx, wz = place(x, y)
        fade = min(1.0, left * 5.0)
        r.draw(bits.line, bits.glow, self._flat(wx, wz, RIDE) @ m3.scale(0.42 + 0.34 * left), tint=(*lin(CYAN, 3.0 * fade), 1.0))

    def blast(self, r, bits: Bits, ground, x, y, radius: float, t: float) -> None:
        """The smart bomb's front, ``t`` (0 to 1) of its way and ``radius`` of the game's pixels wide."""
        wx, wz = place(x, y)
        far = radius / METRE
        lie = self._flat(wx, wz, RIDE)
        for size, colour, strong in ((1.06, SHIP, 8.0), (0.90, CYAN, 4.0)):
            r.draw(bits.front, bits.glow, lie @ m3.scale(far * size), tint=(*lin(colour, strong * (1 - t)), 1.0))
        a = np.arange(40) * math.tau / 40
        ground.add(np.stack([wx + np.cos(a) * far, np.full(40, RIDE), wz + np.sin(a) * far], axis=1), lin((150, 210, 255), 9.0 * (1 - t)), 4.0)
