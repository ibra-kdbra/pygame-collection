"""Dune Runner's 3D effects: sand kicked up by the fox, grains and chips, sparks, and wind streaks at speed.

Positions are relative to the fox, like everything in the view: the ground slides towards -x at the run's
speed, so whatever is thrown into the world is carried back with it. Every effect uses its own random numbers,
never the game's, so a daily challenge plays the same in both windows.
"""

from __future__ import annotations

import numpy as np

from ...engine.fx3d import Pool, streak_matrices
from .art3d import lin

STREAKS = 28


class Effects:
    """Every 3D effect of one run."""

    def __init__(self, seed: int = 0):
        self.rng = np.random.default_rng(seed)
        self.dust = Pool(320, gravity=-0.35, drag=2.4)       # soft puffs: they drift up a little, slow and spread
        self.grains = Pool(360, gravity=9.8, drag=0.3)       # sand thrown up: it arcs and lands
        self.chips = Pool(90, gravity=9.8, drag=0.2)         # bits of rock or cactus from a crash
        self.sparks = Pool(120, gravity=6.0, drag=0.8)       # a drone's sparks
        self.flashes: list = []                               # [position, colour, intensity, seconds left, in all]
        rng = self.rng
        self.streaks = np.stack([rng.uniform(-9, 17, STREAKS), rng.uniform(0.15, 2.4, STREAKS),
                                 rng.uniform(-2.0, 2.5, STREAKS)], axis=1)

    # ------------------------------------------------------------------ moments
    def puff(self, x: float, y: float, n: int, size: float, spread: float, vel=(0.0, 0.6, 0.0), alpha=0.5,
             grow: float = 0.9) -> None:
        """``n`` soft puffs of sand around (x, y) on the run line, drifting with ``vel``."""
        rng = self.rng
        pos = np.stack([x + rng.normal(0, spread, n), y + np.abs(rng.normal(0, spread * 0.4, n)),
                        rng.normal(0, spread * 0.8, n)], axis=1)
        v = np.asarray(vel, np.float64) + rng.normal(0, 0.35, (n, 3)) * np.array([1.0, 0.5, 1.0])
        self.dust.spawn(pos, v, rng.uniform(0.4, 0.8, n), size * rng.uniform(0.7, 1.3, n),
                        np.array([1.0, 1.0, 1.0, alpha], np.float32), -1e9, grow * size)

    def spray(self, x: float, n: int, back: float, up: float, spread: float = 0.15) -> None:
        """``n`` grains of sand thrown from the sand at ``x``: ``back`` (m/s, towards -x) and ``up``."""
        rng = self.rng
        pos = np.stack([x + rng.normal(0, spread, n), np.full(n, 0.03), rng.normal(0, 0.12, n)], axis=1)
        v = np.stack([-back * rng.uniform(0.4, 1.2, n), up * rng.uniform(0.4, 1.1, n), rng.normal(0, 0.5, n)],
                     axis=1)
        self.grains.spawn(pos, v, rng.uniform(0.35, 0.7, n), rng.uniform(0.6, 1.2, n),
                          np.array([1.0, 1.0, 1.0, 1.0], np.float32), 0.0)

    def footfall(self, speed: float) -> None:
        """A paw hits the sand: a small puff behind it and a few grains flicked back."""
        self.puff(-0.15, 0.04, 2, 0.22 + 0.14 * speed, 0.06, (-0.5 - 1.4 * speed, 0.4, 0.0), 0.5)
        self.spray(-0.1, int(3 + 5 * speed), 1.5 + 3.0 * speed, 1.3)

    def take_off(self, speed: float) -> None:
        """The fox springs: sand sprays back from its hind paws."""
        self.puff(-0.22, 0.05, 6, 0.34, 0.1, (-1.0 - 1.5 * speed, 0.55, 0.0), 0.6)
        self.spray(-0.18, 18, 2.5 + 3.0 * speed, 2.2)

    def land(self, impact: float) -> None:
        """The fox lands: a ring of dust out to both sides, and sand thrown up."""
        n = int(6 + 10 * impact)
        for side in (-1.0, 1.0):
            self.puff(0.0, 0.04, n // 2, 0.32 + 0.24 * impact, 0.12, (side * (0.9 + 1.6 * impact), 0.3, 0.0),
                      0.62)
        self.spray(0.0, int(8 + 18 * impact), 1.0, 1.5 + 1.5 * impact, 0.2)

    def slide(self, dt: float, speed: float) -> None:
        """Ducking: a low trail of sand behind the fox's belly, more of it the faster it runs."""
        if self.rng.random() < dt * (16 + 28 * speed):
            self.puff(-0.28, 0.05, 1, 0.26 + 0.12 * speed, 0.07, (-0.7 - 1.6 * speed, 0.2, 0.0), 0.5)

    def duck(self, speed: float) -> None:
        """The fox drops into its slide: sand bursts out ahead of it."""
        self.puff(0.2, 0.04, 5, 0.3, 0.1, (0.7, 0.35, 0.0), 0.58)
        self.spray(0.15, 8, -1.0 - speed, 1.0)

    def wash(self, x: float, dt: float) -> None:
        """A skimmer's rotor blasts the sand under it into a low swirl."""
        if self.rng.random() < dt * 24:
            self.puff(x, 0.03, 1, 0.28, 0.14, (self.rng.normal(0, 0.9), 0.4, 0.0), 0.45, 1.4)

    def crumble(self, x: float, z: float) -> None:
        """A sinkhole's rim gives way under the fox: grains pour over the edge into the dark."""
        rng = self.rng
        n = 3
        pos = np.stack([x + rng.normal(0, 0.15, n), np.zeros(n), np.full(n, z) + rng.normal(0, 0.1, n)], axis=1)
        v = np.stack([rng.normal(0, 0.2, n), rng.uniform(-0.2, 0.3, n), -np.sign(z) * rng.uniform(0.1, 0.5, n)],
                     axis=1)
        self.grains.spawn(pos, v, rng.uniform(0.6, 1.0, n), rng.uniform(0.6, 1.0, n),
                          np.array([1.0, 1.0, 1.0, 1.0], np.float32), -3.0)

    def cascade(self, x0: float, x1: float, dt: float) -> None:
        """The fox falls in: sand slides off the rims after it."""
        rng = self.rng
        if rng.random() < dt * 40:
            x = rng.uniform(x0, x1)
            for z in (-1.0, 1.0):
                self.crumble(x, z * rng.uniform(0.5, 1.6))

    def crash(self, kind: str, rock, cactus, speed: float) -> None:
        """The fox runs into something: a burst of sand, and bits of whatever it hit (rock, cactus) or sparks
        and a flash (a drone)."""
        rng = self.rng
        self.puff(0.25, 0.3, 12, 0.45, 0.2, (-0.5, 0.8, 0.0), 0.65)
        self.spray(0.2, 22, 1.5 + 2.0 * speed, 2.5, 0.25)
        if kind.startswith("drone"):
            n = 40
            at = np.array([0.3, 0.5 if kind == "drone_mid" else 0.2, 0.05])
            vel = rng.normal(0, 1, (n, 3)) * np.array([3.0, 2.5, 2.0]) + np.array([1.0, 2.5, 0.0])
            hot = np.array([lin((255, 200, 120), 2.6), lin((255, 255, 255), 2.8)], np.float32)
            self.sparks.spawn(at + rng.normal(0, 0.05, (n, 3)), vel, rng.uniform(0.25, 0.6, n),
                              rng.uniform(0.6, 1.0, n), hot[rng.integers(0, 2, n)], 0.02)
            self.flashes.append([at, (255, 190, 120), 10.0, 0.25, 0.25])
            return
        colour = cactus if kind.startswith("cactus") else rock
        n = 16
        pos = np.array([0.3, 0.4, 0.0]) + rng.normal(0, 0.1, (n, 3))
        vel = rng.normal(0, 1, (n, 3)) * np.array([1.6, 1.4, 1.4]) + np.array([0.6, 2.6, 0.0])
        self.chips.spawn(pos, vel, rng.uniform(0.9, 1.4, n), rng.uniform(0.5, 1.0, n),
                         np.array([*lin(colour)[:3], 1.0], np.float32), 0.02)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, step: float, wind: float) -> None:
        """Advance everything by ``dt`` while the ground slides ``step`` metres back past the fox; the wind's
        streaks race by faster than the ground (``wind`` 0..1)."""
        for pool in (self.dust, self.grains, self.chips, self.sparks):
            live = pool.alive
            if len(live):
                pool.pos[live, 0] -= step
            pool.update(dt)
        for f in self.flashes:
            f[3] -= dt
            f[0] = f[0] - np.array([step, 0.0, 0.0])
        self.flashes = [f for f in self.flashes if f[3] > 0]
        s = self.streaks
        s[:, 0] -= step * (1.6 + 0.6 * wind)
        gone = s[:, 0] < -10.0                            # off the left of the screen: back in from the right
        k = int(gone.sum())
        if k:
            rng = self.rng
            s[gone, 0] = rng.uniform(16, 20, k)
            s[gone, 1] = rng.uniform(0.15, 2.4, k)
            s[gone, 2] = rng.uniform(-2.0, 2.5, k)

    def draw(self, r, art, sand, wind: float) -> None:
        """Puffs (soft cards of the sand's colour, paler: dust in the air catches the light), grains, chips,
        sparks and, at speed, wind streaks."""
        pale = tuple(c + (255 - c) * 0.3 for c in sand[:3])
        tint = np.array([*lin(pale)[:3], 1.0], np.float32)
        idx = self.dust.alive
        if len(idx):
            k = self.dust.fade(idx)
            mats = np.zeros((len(idx), 4, 4))
            s = self.dust.scale[idx]
            mats[:, 0, 0] = mats[:, 1, 1] = s
            mats[:, 2, 2] = 1.0
            mats[:, :3, 3] = self.dust.pos[idx]
            mats[:, 3, 3] = 1.0
            tints = np.tile(tint, (len(idx), 1))
            tints[:, 3] = 2.2 * self.dust.color[idx, 3] * k * (2.0 - k)   # swells in, then thins (x2.2: alpha 0.45)
            r.draw_instanced(art.halo, art.dust_mat, mats, tints)
        for pool, size, colour in ((self.grains, 0.018, tint), (self.chips, 0.05, None)):
            idx = pool.alive
            if not len(idx):
                continue
            mats = np.zeros((len(idx), 4, 4))
            sc = pool.scale[idx] * size * np.clip(pool.fade(idx) * 3.0, 0.0, 1.0)
            mats[:, 0, 0] = mats[:, 1, 1] = mats[:, 2, 2] = sc
            mats[:, :3, 3] = pool.pos[idx]
            mats[:, 3, 3] = 1.0
            tints = np.tile(colour, (len(idx), 1)) if colour is not None else pool.color[idx]
            r.draw_instanced(art.cube, art.grain_mat, mats, tints)
        idx = self.sparks.alive
        if len(idx):
            k = self.sparks.fade(idx)
            v = self.sparks.vel[idx]
            length = (0.05 + np.minimum(np.linalg.norm(v, axis=1), 20) * 0.02) * self.sparks.scale[idx]
            mats = streak_matrices(self.sparks.pos[idx], v, length, np.full(len(idx), 0.025), np.zeros(3))
            tints = self.sparks.color[idx].copy()
            tints[:, :3] *= k[:, None]
            r.draw_instanced(art.cube, art.glow, mats, tints)
        if wind > 0.02:
            s = self.streaks
            length = 0.6 + 2.2 * wind
            mats = np.zeros((len(s), 4, 4))
            mats[:, 0, 0] = length
            mats[:, 1, 1] = 0.012
            mats[:, 2, 2] = 0.012
            mats[:, :3, 3] = s + np.array([length / 2, 0.0, 0.0])
            mats[:, 3, 3] = 1.0
            r.draw_instanced(art.cube, art.streak_mat, mats, [(1.0, 1.0, 1.0, 0.3 * wind)] * len(s))

    def lights(self) -> list:
        from ...engine.renderer3d import PointLight

        return [PointLight(tuple(p), c, i * (t / total), 4.0) for p, c, i, t, total in self.flashes]

    def clear(self) -> None:
        for pool in (self.dust, self.grains, self.chips, self.sparks):
            pool.clear()
        self.flashes.clear()
