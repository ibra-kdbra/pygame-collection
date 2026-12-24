"""Lantern Maze's 3D effects: dust drifting through the lantern's light, sparks off a crystal and its flight into the
lantern, specks rising round the portal and rushing in with you, smoke from a flame that is short of oil, stone dust
from the vault, and the drops and rings on the cisterns' water.

Units are metres. Every effect uses its own random numbers, never the game's, so a daily challenge builds the same
mazes for everyone.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.figure import Figure
from ...engine.fx3d import Pool, card_matrices, hoop
from ...engine.material import Material, srgb_to_linear
from ...engine.renderer3d import PointLight
from . import cast3d, sound
from .stone3d import CROWN

FLY = sound.FLIGHT              # seconds a crystal takes to reach the lantern
NEAR, FAR = 0.7, 5.5            # dust shows between these distances
COLOURS = (cast3d.CYAN, cast3d.AMBER)


def lin(c, k: float = 1.0) -> tuple:
    return (srgb_to_linear(c[0]) * k, srgb_to_linear(c[1]) * k, srgb_to_linear(c[2]) * k, 1.0)


class Bits(Figure):
    """What the effects are made of: a soft speck of light on a card, and a ring of it."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.halo = None
        if ctx is not None:
            y, x = np.mgrid[0:64, 0:64]
            d = np.clip(1.0 - np.hypot(x - 31.5, y - 31.5) / 32.0, 0.0, 1.0)
            img = np.full((64, 64, 4), 255, np.uint8)
            img[..., 3] = 255 * d ** 2.2
            self.halo = textures.Later(ctx, img, bleed=False, name="speck")
        self.ring = self.mk(hoop(48, 0.1).transformed(m3.rotate_x(-math.pi / 2)))          # lying on the water
        self.card = self.mk(mesh.plane(2.0, 2.0, 1, uv_scale=0.5).transformed(m3.rotate_x(math.pi / 2)))
        self.soft = Material("speck", base_color=(0, 0, 0), base_color_tex=self.halo, emissive=(255, 255, 255), alpha_mode="add", roughness=1.0,
                             double_sided=True, casts_shadow=False)

    def release(self) -> None:
        super().release()
        if self.halo is not None:
            self.halo.release()


class Effects:
    """Every 3D effect of one game."""

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density                              # the player's Particles setting
        self.rng = np.random.default_rng(seed)
        self.dust = Pool(90, drag=0.05)                     # hangs in the air; only light makes it show
        self.sparks = Pool(220, gravity=1.6, drag=2.4)
        self.rise = Pool(60, gravity=-0.12, drag=0.4)       # round the portal
        self.grit = Pool(160, gravity=5.5, drag=0.5)        # sand and small stones out of the vault
        self.haze = Pool(70, gravity=-0.05, drag=1.3)       # soft and wide: smoke, and the dust that follows the grit
        self.pools = (self.dust, self.haze, self.sparks, self.rise, self.grit)
        self.drops: list = []                               # [x, height, z, speed]: water on its way down
        self.rings: list = []                               # [x, z, age, life, how wide it gets, how strong]
        self.trickles: list = []                            # [x, z, seconds left]
        self.flying: list = []                              # [kind, seed, from, age]: crystals on their way to the lantern
        self.flashes: list = []                             # [position, colour, strength, reach, left, in all]
        self.owed = 0.0

    def clear(self) -> None:
        for pool in self.pools:
            pool.clear()
        self.flying, self.flashes, self.drops, self.rings, self.trickles = [], [], [], [], []

    def _many(self, n: float) -> int:
        return max(1, round(n * self.density))

    # ------------------------------------------------------------------ moments
    def take(self, kind: int, at, seed: float, still: bool = False) -> None:
        """A crystal is picked up at ``at``: it flies to the lantern (or is simply gone, when ``still``)."""
        self.burst(at, COLOURS[kind], 14 + 8 * kind, 1.6)
        if not still:
            self.flying.append([kind, seed, np.asarray(at, np.float64), 0.0])

    def burst(self, at, colour, n: int, speed: float) -> None:
        rng, n = self.rng, self._many(n)
        v = rng.normal(0.0, 1.0, (n, 3))
        v *= speed * rng.uniform(0.3, 1.0, (n, 1)) / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-6)
        self.sparks.spawn(np.asarray(at) + v * 0.05, v + (0.0, 0.5, 0.0), rng.uniform(0.35, 0.9, n), rng.uniform(0.008, 0.02, n), lin(colour, 7.0), 0.02)

    def scuff(self, at, way) -> None:
        """A shoulder knocks dust out of a wall at ``at``; ``way`` points back out of it."""
        rng, n = self.rng, self._many(12)
        v = np.asarray(way) * rng.uniform(0.2, 0.9, (n, 1)) + rng.normal(0.0, 0.3, (n, 3))
        self.grit.spawn(np.asarray(at) + rng.normal(0.0, 0.12, (n, 3)), v, rng.uniform(0.4, 0.9, n), rng.uniform(0.005, 0.011, n), (1, 1, 1, 1), 0.02)
        self.haze.spawn(np.asarray(at), np.asarray(way) * 0.3, 0.8, 0.12, (0.05, 0.05, 0.05, 1), grow=0.3)

    def embers(self, at, n: int = 7) -> None:
        """The flame spits."""
        rng, n = self.rng, self._many(n)
        self.sparks.spawn(np.asarray(at) + rng.normal(0.0, 0.01, (n, 3)), rng.normal(0.0, 0.35, (n, 3)) + (0.0, 0.9, 0.0), rng.uniform(0.25, 0.6, n),
                          rng.uniform(0.004, 0.008, n), lin(cast3d.FLAME, 9.0))

    def smoke(self, at, strength: float) -> None:
        """A wisp from the chimney."""
        self.haze.spawn(np.asarray(at) + self.rng.normal(0.0, 0.006, 3), (float(self.rng.normal(0, 0.05)), 0.42, float(self.rng.normal(0, 0.05))), 1.3, 0.018,
                        (strength, strength, strength, 1), grow=0.085)

    def trickle(self, x: float, z: float) -> None:
        """Stone dust runs out of the vault over ``x, z`` for a moment."""
        self.trickles.append([x, z, 0.75])

    def ripple(self, x: float, z: float, wide: float = 0.6, strength: float = 1.0, life: float = 1.5) -> None:
        self.rings = [*self.rings[-19:], [x, z, 0.0, life, wide, strength]]

    def drip(self, x: float, z: float, high: float = CROWN - 0.3) -> None:
        self.drops.append([x, high, z, 0.0])

    def rush(self, middle) -> None:
        """Into the portal: everything loose goes with you."""
        rng, n, middle = self.rng, self._many(46), np.asarray(middle, np.float64)
        v = rng.normal(0.0, 1.0, (n, 3))
        v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-6)
        far, sec = rng.uniform(1.0, 2.4, (n, 1)), rng.uniform(0.4, 0.75, n)
        self.rise.spawn(middle + v * far, -v * far / sec[:, None], sec, rng.uniform(0.01, 0.022, n), lin(cast3d.PORTAL, 7.0))

    def spill(self, eye, ang: float) -> None:
        """And out on the other side, where some of the light has come along."""
        rng, n = self.rng, self._many(34)
        far, aside = rng.uniform(0.8, 3.2, n), rng.uniform(-1.1, 1.1, n)
        at = np.stack([eye[0] + math.cos(ang) * far - math.sin(ang) * aside, eye[1] + rng.uniform(-0.8, 0.7, n), eye[2] + math.sin(ang) * far + math.cos(ang) * aside], axis=1)
        self.rise.spawn(at, rng.normal(0.0, 0.16, (n, 3)) - (0.0, 0.1, 0.0), rng.uniform(1.4, 2.8, n), rng.uniform(0.008, 0.018, n), lin(cast3d.PORTAL, 5.0))

    def flash(self, at, colour, strength: float, reach: float = 4.0, life: float = 0.3) -> None:
        """A light that fades in ``life`` seconds."""
        self.flashes = [*self.flashes[-3:], [tuple(at), colour, strength, reach, life, life]]

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, eye, flame, is_open, portal=None) -> list:
        """``eye`` and ``flame`` are where they are now, ``is_open(x, z)`` tells the maze's air from its stone, and
        ``portal`` is where one can be seen, if it can. Returns where drops have just met the water: (x, z)."""
        rng = self.rng
        eye, flame = np.asarray(eye, np.float64), np.asarray(flame, np.float64)
        for pool in self.pools:
            pool.update(dt)
        # dust: a few specks at a time, wherever there is air round the explorer
        want = self._many(80) if self.density > 0 else 0
        n = min(12, want - len(self.dust.alive))
        if n > 0:
            a, r = rng.uniform(0.0, math.tau, n), rng.uniform(NEAR, FAR, n)
            at = np.stack([eye[0] + np.cos(a) * r, rng.uniform(0.1, 2.6, n), eye[2] + np.sin(a) * r], axis=1)
            at = at[[bool(is_open(x, z)) for x, _y, z in at]]
            if len(at):
                m = len(at)
                self.dust.spawn(at, rng.normal(0.0, 0.05, (m, 3)), rng.uniform(2.0, 6.0, m), rng.uniform(0.004, 0.011, m), (1.0, 1.0, 1.0, 1.0))
        far = self.dust.life > 0
        far[far] = np.hypot(*(self.dust.pos[far][:, [0, 2]] - eye[[0, 2]]).T) > FAR + 1.0
        self.dust.life[far] = 0.0
        if portal is not None and self.density > 0:
            self.owed += dt * 16 * self.density
            n = int(self.owed)
            self.owed -= n
            if n:
                a, r = rng.uniform(0.0, math.tau, n), rng.uniform(0.35, 1.0, n)
                at = np.stack([portal[0] + np.cos(a) * r, rng.uniform(0.15, 1.4, n), portal[2] + np.sin(a) * r], axis=1)
                self.rise.spawn(at, np.stack([-np.sin(a) * 0.3, rng.uniform(0.1, 0.4, n), np.cos(a) * 0.3], axis=1), rng.uniform(1.0, 2.2, n),
                                rng.uniform(0.008, 0.018, n), lin(cast3d.PORTAL, 5.0))
        for f in self.flying:
            f[3] += dt
            if rng.random() < 40 * dt * self.density:
                self.sparks.spawn(self.at(f, flame), rng.normal(0.0, 0.2, (1, 3)), rng.uniform(0.2, 0.45), 0.012, lin(COLOURS[f[0]], 6.0))
            if f[3] >= FLY:
                self.burst(flame, COLOURS[f[0]], 10, 0.8)
                self.flash(flame, COLOURS[f[0]], 9.0 + 5.0 * f[0], 6.0, 0.45)
        self.flying = [f for f in self.flying if f[3] < FLY]
        for it in self.flashes:
            it[4] -= dt
        self.flashes = [f for f in self.flashes if f[4] > 0]
        for it in self.trickles:
            n = min(10, rng.poisson(120 * dt * self.density))
            if n:
                at = np.stack([it[0] + rng.normal(0, 0.05, n), np.full(n, CROWN - 0.25), it[1] + rng.normal(0, 0.05, n)], axis=1)
                self.grit.spawn(at, rng.normal(0.0, 0.1, (n, 3)) * (1, 0, 1), rng.uniform(1.0, 1.9, n), rng.uniform(0.008, 0.02, n), (1.7, 1.7, 1.7, 1), 0.02)
            if rng.random() < 22 * dt * self.density:
                self.haze.spawn((it[0], CROWN - 0.5, it[1]), (float(rng.normal(0, 0.08)), -1.1, float(rng.normal(0, 0.08))), 1.9, 0.1, (0.17, 0.17, 0.17, 1), grow=0.17)
            it[2] -= dt
        self.trickles = [it for it in self.trickles if it[2] > 0]
        met = []
        for d in self.drops:
            d[3] += 9.81 * dt
            d[1] -= d[3] * dt
            if d[1] <= 0.0:
                met.append((d[0], d[2]))
                self.ripple(d[0], d[2])
                self.ripple(d[0], d[2], 0.34, 0.8, 1.0)
                n = self._many(5)
                v = rng.normal(0.0, 0.45, (n, 3))
                v[:, 1] = rng.uniform(0.8, 1.9, n)
                self.grit.spawn(np.tile((d[0], 0.02, d[2]), (n, 1)), v, 0.4, 0.007, (1.6, 1.6, 1.6, 1), -1.0)
        self.drops = [d for d in self.drops if d[1] > 0.0]
        for it in self.rings:
            it[2] += dt
        self.rings = [it for it in self.rings if it[2] < it[3]]
        return met

    @staticmethod
    def at(flight, flame) -> np.ndarray:
        """Where a crystal is on its way: up a little, then down into the lantern, wherever that is by now."""
        k = min(1.0, flight[3] / FLY)
        k = k * k * (3 - 2 * k)
        return flight[2] + (np.asarray(flame) - flight[2]) * k + np.array([0.0, 0.28, 0.0]) * math.sin(math.pi * k)

    def lights(self) -> list:
        return [PointLight(at, colour, k * left / total, reach, soft=0.6, haze=0.0) for at, colour, k, reach, left, total in self.flashes]

    def draw(self, r, bits: Bits, camera, flame, lamp, glow: float = 1.0) -> None:
        """Everything, in a draw for each pool. ``lamp`` is the lantern's colour, ``glow`` how brightly it burns."""
        turn = camera.view()[:3, :3]
        right, up, back = turn[0].astype(np.float64), turn[1].astype(np.float64), turn[2].astype(np.float64)
        eye, flame = np.asarray(camera.position, np.float64), np.asarray(flame, np.float64)
        here = np.zeros(3)
        shine = np.array(lin(lamp, 5.0)[:3])
        lit = lambda at: glow / (0.6 + np.sum((at - flame) ** 2, axis=1))  # noqa: E731 - what doesn't glow shows by the lantern alone
        for pool in self.pools:
            idx = pool.alive
            if not len(idx):
                continue
            tints = pool.color[idx].copy()
            k = pool.fade(idx)
            if pool in (self.dust, self.haze, self.grit):
                near = np.linalg.norm(pool.pos[idx] - eye, axis=1)
                tints[:, :3] *= shine
                if pool is self.dust:
                    k = np.sin(math.pi * k) * np.clip((near - NEAR) / 0.5, 0, 1) * np.clip((FAR + 1.0 - near) / 1.5, 0, 1)
                elif pool is self.haze:
                    k = np.minimum(k, (1.0 - k) * 6.0) * np.clip(near / 0.5 - 0.6, 0, 1)
                else:
                    k = np.minimum(1.0, k * 3.0) * 1.6
                k = k * lit(pool.pos[idx])
            elif pool is self.rise:
                k = np.sin(math.pi * k)
            tints[:, :3] *= k[:, None]
            shown = k > 0.003
            if shown.any():
                r.draw_instanced(bits.card, bits.soft, card_matrices(pool.pos[idx][shown], pool.scale[idx][shown], right, up, back, here), tints[shown])
        if self.drops:
            at = np.array([d[:3] for d in self.drops])
            m = card_matrices(at, np.full(len(at), 0.012), right, np.array([0.0, 1.0, 0.0]), back, here)
            m[:, :3, 1] *= np.array([2.0 + 1.5 * d[3] for d in self.drops])[:, None]
            tints = np.ones((len(at), 4), np.float32)
            tints[:, :3] = shine * (lit(at) * 2.2)[:, None]
            r.draw_instanced(bits.card, bits.soft, m, tints)
        if self.rings:
            q = np.array(self.rings)
            k = q[:, 2] / q[:, 3]
            m = np.zeros((len(q), 4, 4))
            m[:, 0, 0] = m[:, 2, 2] = 0.03 + q[:, 4] * np.sqrt(k)
            m[:, 1, 1] = m[:, 3, 3] = 1.0
            m[:, 0, 3], m[:, 1, 3], m[:, 2, 3] = q[:, 0], 0.006, q[:, 1]
            tints = np.ones((len(q), 4), np.float32)
            tints[:, :3] = shine * (lit(m[:, :3, 3]) * (1.0 - k) ** 1.5 * q[:, 5] * 1.1)[:, None]
            r.draw_instanced(bits.ring, bits.soft, m, tints)
