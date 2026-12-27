"""Hex Pulse's effects in the 3D world: sparks off a wall's edge, and the craft going to pieces."""

from __future__ import annotations

import math

import numpy as np

from ...engine.fx3d import Pool, streak_matrices, tumble
from ...engine.material import srgb_to_linear
from ...engine.renderer3d import PointLight


# what a wall throws up where it lands: how many off each side, colour, brightness, metres a second
LAND = {"lacquer": (9, (255, 96, 160), 9.0, 4.4), "clockwork": (11, (255, 206, 120), 9.0, 5.0), "ice": (11, (236, 248, 255), 0.0, 3.0),
        "foundry": (18, (255, 150, 50), 12.0, 5.6), "above": (9, (255, 222, 150), 7.0, 4.0)}


class Effects:
    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density
        self.rng = np.random.default_rng(seed)               # never the game's own chance
        self.sparks = Pool(420, gravity=5.0, drag=1.6)
        self.shards = Pool(48, gravity=6.0, drag=0.9)
        self.spin = self.rng.uniform(-9, 9, (48, 3))
        self.flash: list = []                                # [place, colour, seconds left, seconds in all, strength]
        self.ice = Pool(72, gravity=7.0, drag=1.0)
        self.t = 0.0

    def _colour(self, c, k: float) -> tuple:
        return (*(srgb_to_linear(v) * k for v in c[:3]), 1.0)

    def close(self, at, angle: float, side: int, colour) -> None:
        """A wing brushes past the side of a gap: sparks off that side, thrown back and out."""
        n, rng = 14, self.rng
        along = np.array([-math.sin(angle), 0.0, math.cos(angle)]) * side
        out = np.array([math.cos(angle), 0.0, math.sin(angle)])
        vel = -along * rng.uniform(0.5, 4.0, (n, 1)) + out * rng.uniform(1.0, 5.5, (n, 1)) + rng.normal(0, 0.8, (n, 3))
        vel[:, 1] = rng.uniform(0.5, 3.5, n)
        self.sparks.spawn(np.tile(np.array(at) + along * 0.24, (n, 1)), vel, rng.uniform(0.18, 0.45, n), rng.uniform(0.6, 1.2, n),
                          self._colour((255, 226, 170), 5.0))
        self.flash.append([tuple(np.array(at) + along * 0.2), (255, 214, 150), 0.16, 0.16, 9.0])

    def land(self, place: str, sides: list) -> None:
        """A wall lands: each of its ``sides`` (angle, metres out) throws up what it is made of, outwards and clear of the craft."""
        many, colour, bright, fast = LAND[place]
        n, rng = max(1, round(many * self.density)), self.rng
        for angle, far in sides:
            out, side = np.array([math.cos(angle), 0.0, math.sin(angle)]), np.array([-math.sin(angle), 0.0, math.cos(angle)])
            pos = out * far + side * (rng.uniform(-1, 1, n) * far * math.tan(math.pi / 6))[:, None] + (0, 0.75, 0)      # off its top: inside it, nobody would see them
            vel = out * rng.uniform(0.3, 1.0, (n, 1)) * fast + side * rng.normal(0, 0.45 * fast, (n, 1))
            vel[:, 1] = rng.uniform(0.4, 1.0, n) * fast
            if bright:
                self.sparks.spawn(pos, vel, rng.uniform(0.2, 0.5, n), rng.uniform(0.8, 1.6, n), self._colour(colour, bright))
            else:
                self.ice.spawn(pos, vel, rng.uniform(0.35, 0.7, n), rng.uniform(0.07, 0.17, n), (1.0, 1.0, 1.0, 1.0), floor=0.03)

    def touch(self, at, place: str, colour) -> None:
        """The craft comes down on a new floor: a ring of dust or sparks runs out from under it."""
        n, rng = max(8, round(40 * self.density)), self.rng
        a = np.arange(n) / n * math.tau
        vel = np.stack([np.cos(a), np.full(n, 0.12), np.sin(a)], 1) * rng.uniform(4.0, 6.5, (n, 1))
        self.sparks.spawn(np.tile(np.array(at) * (1, 0, 1) + (0, 0.08, 0), (n, 1)), vel, rng.uniform(0.25, 0.5, n), rng.uniform(0.6, 1.1, n), self._colour(colour, 3.0))
        self.flash.append([tuple(at), colour, 0.35, 0.35, 34.0])

    def shatter(self, angle: float, far: float) -> None:
        """A side of thin ice, ``far`` metres out, goes to splinters."""
        rng, n = self.rng, 30
        across = rng.uniform(-1, 1, n) * far * math.tan(math.pi / 6)
        out, side = np.array([math.cos(angle), 0.0, math.sin(angle)]), np.array([-math.sin(angle), 0.0, math.cos(angle)])
        pos = out * far + side * across[:, None] + np.stack([np.zeros(n), rng.uniform(0.05, 0.5, n), np.zeros(n)], 1)
        vel = out * rng.uniform(-3.5, 1.5, (n, 1)) + side * rng.normal(0, 1.6, (n, 1))
        vel[:, 1] = rng.uniform(0.8, 4.2, n)
        self.ice.spawn(pos, vel, rng.uniform(0.5, 1.1, n), rng.uniform(0.08, 0.26, n), (1.0, 1.0, 1.0, 1.0), floor=0.04)
        self.flash.append([tuple(out * far + (0, 0.3, 0)), (150, 225, 255), 0.22, 0.22, 16.0])

    def end(self, at, colour) -> None:
        rng = self.rng
        n = 34
        a = rng.uniform(0, math.tau, n)
        speed = rng.uniform(0.8, 6.5, n)
        vel = np.stack([np.cos(a) * speed, rng.uniform(1.0, 6.0, n), np.sin(a) * speed], axis=1)
        self.shards.spawn(np.tile(at, (n, 1)), vel, rng.uniform(0.8, 1.7, n), rng.uniform(0.05, 0.17, n), (1.0, 1.0, 1.0, 1.0), floor=0.05)
        n = 60
        a = rng.uniform(0, math.tau, n)
        speed = rng.uniform(2.0, 11.0, n)
        vel = np.stack([np.cos(a) * speed, rng.uniform(0.2, 4.0, n), np.sin(a) * speed], axis=1)
        cols = np.array([self._colour(colour, 5.0) if i % 2 else (4.0, 4.2, 4.6, 1.0) for i in range(n)])
        self.sparks.spawn(np.tile(at, (n, 1)), vel, rng.uniform(0.25, 0.8, n), rng.uniform(0.7, 1.6, n), cols)
        self.flash.append([at, (255, 255, 255), 0.4, 0.4, 60.0])

    def update(self, dt: float) -> None:
        self.t += dt
        self.sparks.update(dt)
        self.shards.update(dt)
        self.ice.update(dt)
        for f in self.flash:
            f[2] -= dt
        self.flash = [f for f in self.flash if f[2] > 0]

    def lights(self) -> list:
        return [PointLight((at[0], at[1] + 0.5, at[2]), col, k * (left / total) ** 2, 6.0, soft=0.4)
                for at, col, left, total, k in self.flash]

    def draw(self, r, art, cam) -> None:
        idx = self.sparks.alive
        if len(idx):
            p, v = self.sparks.pos[idx], self.sparks.vel[idx]
            fade = self.sparks.fade(idx)
            long = np.clip(np.linalg.norm(v, axis=1) * 0.05, 0.04, 0.5) * self.sparks.scale[idx]
            tint = self.sparks.color[idx].copy()
            tint[:, :3] *= fade[:, None]
            r.draw_instanced(art.box, art.neon, streak_matrices(p, v, long, 0.034 * (0.4 + 0.6 * fade), np.zeros(3)), tint)
        for pool, look in ((self.shards, art.white), (self.ice, art.ice)):
            idx = pool.alive
            if len(idx):
                m = tumble(pool.pos[idx], self.spin[idx % len(self.spin)] * self.t)
                m[:, :3, :3] *= (pool.scale[idx] * np.clip(pool.fade(idx) * 3, 0, 1))[:, None, None]
                r.draw_instanced(art.shard, look, m)

    def clear(self) -> None:
        self.sparks.clear()
        self.shards.clear()
        self.ice.clear()
        self.flash.clear()
