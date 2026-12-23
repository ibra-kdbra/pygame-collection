"""Word Rescue's 3D effects: scraps of a burst balloon, paper confetti, sparkles off a tile, dust from the net.

Everything is in the units of ``art3d`` (one is 100 of the classic window's pixels). Every effect uses its own random
numbers, never the game's, so a daily challenge deals the same words in both windows.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine.fx3d import Pool, tumble
from ...engine.material import srgb_to_linear
from ...engine.renderer3d import PointLight
from .art import BALLOON_COLORS
from .art3d import DESK_Y

GOLD, WHITE, LEAF = (255, 206, 104), (255, 248, 232), (120, 236, 160)
PAPERS = (*BALLOON_COLORS, (255, 250, 238))


def lin(c, k: float = 1.0) -> tuple:
    return (srgb_to_linear(c[0]) * k, srgb_to_linear(c[1]) * k, srgb_to_linear(c[2]) * k, 1.0)


class Effects:
    """Every 3D effect of one game."""

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density                              # the player's Particles setting
        self.rng = np.random.default_rng(seed)
        self.scraps = Pool(120, gravity=7.0, drag=1.4)      # rubber: it flies out and drops
        self.paper = Pool(260, gravity=2.0, drag=1.9)       # confetti: it flutters down
        self.sparkles = Pool(260, gravity=1.2, drag=2.2)    # specks of light
        self.dust = Pool(40, gravity=-0.2, drag=2.0)        # soft puffs
        self.motes = Pool(90, drag=0.2)                     # what hangs in the air of a page: they come and go softly
        self.beads = Pool(16, gravity=6.0, drag=0.6)        # sweat
        self.pools = (self.scraps, self.paper, self.sparkles, self.dust, self.motes, self.beads)
        self.darts: list = []                               # [from, to, colour, size, age, seconds, how high it arcs]
        self.spin = self.rng.uniform(-8.0, 8.0, (260, 3))   # how fast each scrap turns, about each axis
        self.rings: list = []                               # [position, colour, radius, brightness, left, in all]
        self.flashes: list = []                             # [position, colour, strength, reach, left, in all]
        self.t = 0.0

    def clear(self) -> None:
        for pool in self.pools:
            pool.clear()
        self.rings, self.flashes, self.darts = [], [], []

    def _many(self, n: int) -> int:
        return max(1, round(n * self.density))

    def _burst(self, n: int, speed: float, up: float = 0.0) -> np.ndarray:
        v = self.rng.normal(0.0, 1.0, (n, 3))
        v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-6)
        v *= speed * self.rng.uniform(0.35, 1.0, (n, 1))
        v[:, 1] += up
        return v

    # ------------------------------------------------------------------ moments
    def burst(self, at, colour) -> None:
        """A balloon bursts: scraps of rubber, a ring of air and a wink of light."""
        rng, n = self.rng, self._many(16)
        at = np.asarray(at, np.float64)
        shade = np.tile(np.float32(lin(colour)), (n, 1))
        shade[:, :3] *= rng.uniform(0.65, 1.25, (n, 1))
        self.scraps.spawn(at + rng.normal(0.0, 0.12, (n, 3)), self._burst(n, 5.2, 0.8), rng.uniform(0.7, 1.2, n),
                          rng.uniform(0.07, 0.17, n), shade, DESK_Y + 0.45)
        self.ring(at, WHITE, 0.62, 1.1, 0.22)
        self.sparkle(at, 7, colour, 2.4, 0.25)
        self.flash(at + (0, 0, 0.7), colour, 7.0, 3.0, 0.16)

    def sparkle(self, at, n: int, colour=GOLD, speed: float = 1.5, spread: float = 0.1, life: float = 0.6) -> None:
        """``n`` specks of light."""
        rng, n = self.rng, self._many(n)
        self.sparkles.spawn(np.asarray(at) + rng.normal(0.0, spread, (n, 3)), self._burst(n, speed, 0.7), life * rng.uniform(0.5, 1.3, n),
                            rng.uniform(0.025, 0.06, n), lin(colour, 3.0))

    def confetti(self, at, n: int, speed: float = 3.4, spread: float = 0.2, up: float = 2.6) -> None:
        """``n`` bits of coloured paper, thrown up."""
        rng, n = self.rng, self._many(n)
        colours = np.array([lin(PAPERS[int(k)]) for k in rng.integers(len(PAPERS), size=n)], np.float32)
        self.paper.spawn(np.asarray(at) + rng.normal(0.0, spread, (n, 3)), self._burst(n, speed, up), rng.uniform(1.6, 2.8, n),
                         rng.uniform(0.09, 0.15, n), colours, DESK_Y + 0.46)

    def puff(self, at, n: int, size: float, alpha: float = 0.3, out: float = 0.9) -> None:
        """Dust rolling out from ``at``."""
        rng, n = self.rng, self._many(n)
        a = rng.uniform(0.0, math.tau, n)
        v = np.stack([np.cos(a) * out, rng.uniform(0.1, 0.5, n), np.sin(a) * out * 0.5], axis=1)
        self.dust.spawn(np.asarray(at) + rng.normal(0.0, 0.08, (n, 3)), v, rng.uniform(0.5, 0.9, n), size * rng.uniform(0.7, 1.3, n),
                        (*lin((236, 216, 190))[:3], alpha), grow=1.2 * size)

    def ring(self, at, colour, radius: float, k: float = 1.5, life: float = 0.3) -> None:
        """A hoop of light spreading to ``radius``."""
        self.rings = [*self.rings[-7:], [tuple(at), colour, radius, k, life, life]]

    def flash(self, at, colour, strength: float, reach: float = 4.0, life: float = 0.2) -> None:
        """A light that fades in ``life`` seconds."""
        self.flashes = [*self.flashes[-5:], [tuple(at), colour, strength, reach, life, life]]

    def dart(self, a, b, colour, life: float = 0.2, size: float = 0.05, arc: float = 0.0) -> None:
        """A spark that flies from ``a`` to ``b`` in ``life`` seconds and leaves a trail."""
        self.darts = [*self.darts[-11:], [np.asarray(a, np.float64), np.asarray(b, np.float64), colour, size, 0.0, life, arc]]

    def mote(self, at, vel, life: float, size: float, colour, k: float = 1.2) -> None:
        """A speck in the air that comes up and dies away softly."""
        self.motes.spawn(at, vel, life * self.rng.uniform(0.7, 1.3), size * self.rng.uniform(0.6, 1.3), lin(colour, k))

    def mist(self, at, size: float, colour, alpha: float) -> None:
        """A breath of spray."""
        self.dust.spawn(at, (self.rng.uniform(-0.15, 0.15), self.rng.uniform(0.1, 0.35), 0.0), self.rng.uniform(0.5, 0.9), size,
                        (*lin(colour)[:3], alpha), grow=2.0 * size)

    def drops(self, at, apart: float) -> None:
        """Beads of sweat, flying off to both sides from ``apart`` out from ``at``."""
        rng = self.rng
        for side in (-1.0, 1.0):
            n = self._many(2)
            v = np.stack([side * rng.uniform(0.5, 1.1, n), rng.uniform(1.0, 2.0, n), rng.uniform(0.0, 0.3, n)], axis=1)
            self.beads.spawn(np.asarray(at) + (side * apart, 0.0, 0.0) + rng.normal(0.0, 0.04, (n, 3)), v, rng.uniform(0.45, 0.65, n),
                             rng.uniform(0.03, 0.045, n), lin((110, 200, 255), 1.3))

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        self.t += dt
        for pool in self.pools:
            pool.update(dt)
        live = self.paper.alive
        if len(live):                                               # paper slides from side to side as it falls
            self.paper.pos[live, 0] += np.sin(self.t * 4.0 + live) * 0.5 * dt
        rng = self.rng
        for d in self.darts:
            a, b, colour, size, age, life, arc = d
            k0, d[4] = min(1.0, age / life), age + dt
            k1 = min(1.0, d[4] / life)
            n = max(2, min(30, int(np.linalg.norm(b - a) * (k1 - k0) / (0.6 * size))))
            k = np.linspace(k0, k1, n)[:, None]
            p = a + (b - a) * k + np.array([0.0, arc, 0.35 * arc]) * np.sin(math.pi * k)
            loose = rng.random(n) < 0.2                             # most of the trail closes up behind it; a few specks stay
            self.sparkles.spawn(p + rng.normal(0.0, size * 0.2, (n, 3)), rng.normal(0.0, 0.25, (n, 3)) * loose[:, None],
                                np.where(loose, 0.3, 0.09), size * np.where(loose, 0.5, 1.0), lin(colour, 2.2), grow=-6.0 * size * ~loose)
        self.darts = [d for d in self.darts if d[4] < d[5]]
        for things in (self.rings, self.flashes):
            for it in things:
                it[-2] -= dt
        self.rings = [r for r in self.rings if r[-2] > 0]
        self.flashes = [f for f in self.flashes if f[-2] > 0]

    def lights(self) -> list:
        return [PointLight(at, colour, k * left / total, reach) for at, colour, k, reach, left, total in self.flashes]

    def draw(self, r, bits) -> None:
        """Everything, in at most a draw for each pool and one for the rings (``bits`` is ``cast3d.Bits``)."""
        for pool, across in ((self.scraps, (1.0, 0.16, 0.7)), (self.paper, (1.0, 0.03, 0.62))):
            idx = pool.alive
            if len(idx):
                k = np.clip(pool.fade(idx) * 4.0, 0.0, 1.0)              # they shrink away at the end
                m = tumble(pool.pos[idx], self.spin[idx] * (pool.max[idx] - pool.life[idx])[:, None] + self.spin[idx, ::-1])
                m[:, :3, :3] *= ((pool.scale[idx] * k)[:, None] * np.array([across]))[:, None, :]
                r.draw_instanced(bits.block, bits.scrap, m, pool.color[idx])
        idx = self.beads.alive
        if len(idx):                                                # drops point back along the way they came
            v = self.beads.vel[idx]
            a = np.arctan2(v[:, 0], -v[:, 1])
            m = np.zeros((len(idx), 4, 4))
            size = self.beads.scale[idx] * np.clip(self.beads.fade(idx) * 4.0, 0.0, 1.0)
            m[:, 0, 0], m[:, 0, 1], m[:, 1, 0], m[:, 1, 1] = np.cos(a) * size, -np.sin(a) * size, np.sin(a) * size, np.cos(a) * size
            m[:, 2, 2], m[:, 3, 3] = size, 1.0
            m[:, :3, 3] = self.beads.pos[idx]
            r.draw_instanced(bits.bead, bits.scrap, m, self.beads.color[idx])
        for pool, mat, glows in ((self.dust, bits.haze, False), (self.sparkles, bits.soft, True), (self.motes, bits.soft, True)):
            idx = pool.alive
            if len(idx):
                k = pool.fade(idx)
                if pool is self.motes:
                    k = np.sin(math.pi * k)
                m = np.zeros((len(idx), 4, 4))
                m[:, 0, 0] = m[:, 1, 1] = pool.scale[idx]
                m[:, 2, 2] = m[:, 3, 3] = 1.0
                m[:, :3, 3] = pool.pos[idx]
                tints = pool.color[idx].copy()
                if glows:
                    tints[:, :3] *= k[:, None]
                else:
                    tints[:, 3] *= k
                r.draw_instanced(bits.card, mat, m, tints)
        if self.darts:                                              # the bright heads
            mats = []
            for a, b, _colour, size, age, life, arc in self.darts:
                k = min(1.0, age / life)
                mats.append(m3.translate(*(a + (b - a) * k + np.array([0.0, arc, 0.35 * arc]) * math.sin(math.pi * k))) @ m3.scale(size * 2.6))
            r.draw_instanced(bits.card, bits.soft, mats, [lin(d[2], 5.0) for d in self.darts])
        if self.rings:
            mats, tints = [], []
            for at, colour, radius, k, left, total in self.rings:
                u = 1.0 - left / total
                s = radius * (1.0 - (1.0 - u) ** 2.4) + 0.05
                mats.append(m3.translate(*at) @ m3.scale(s, s, 1.0))
                tints.append(lin(colour, k * (1.0 - u) ** 1.6))
            r.draw_instanced(bits.hoop, bits.band, mats, tints)
