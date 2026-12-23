"""Lantern Maze's 3D effects: dust drifting through the lantern's light, sparks off a crystal, specks rising round the
portal, and a crystal's flight into the lantern.

Units are metres. Every effect uses its own random numbers, never the game's, so a daily challenge builds the same
mazes for everyone.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.figure import Figure
from ...engine.fx3d import Pool, card_matrices
from ...engine.material import Material, srgb_to_linear
from ...engine.renderer3d import PointLight
from . import cast3d

FLY = 0.34                      # seconds a crystal takes to reach the lantern
NEAR, FAR = 0.7, 5.5            # dust shows between these distances
COLOURS = (cast3d.CYAN, cast3d.AMBER)


def lin(c, k: float = 1.0) -> tuple:
    return (srgb_to_linear(c[0]) * k, srgb_to_linear(c[1]) * k, srgb_to_linear(c[2]) * k, 1.0)


class Bits(Figure):
    """What the effects are made of: a soft speck of light on a card."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        self.halo = None
        if ctx is not None:
            y, x = np.mgrid[0:64, 0:64]
            d = np.clip(1.0 - np.hypot(x - 31.5, y - 31.5) / 32.0, 0.0, 1.0)
            img = np.full((64, 64, 4), 255, np.uint8)
            img[..., 3] = 255 * d ** 2.2
            self.halo = textures.Later(ctx, img, bleed=False, name="speck")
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
        self.pools = (self.dust, self.sparks, self.rise)
        self.flying: list = []                              # [kind, seed, from, age]: crystals on their way to the lantern
        self.flashes: list = []                             # [position, colour, strength, reach, left, in all]
        self.owed = 0.0

    def clear(self) -> None:
        for pool in self.pools:
            pool.clear()
        self.flying, self.flashes = [], []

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

    def flash(self, at, colour, strength: float, reach: float = 4.0, life: float = 0.3) -> None:
        """A light that fades in ``life`` seconds."""
        self.flashes = [*self.flashes[-3:], [tuple(at), colour, strength, reach, life, life]]

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, eye, flame, is_open, portal=None) -> None:
        """``eye`` and ``flame`` are where they are now, ``is_open(x, z)`` tells the maze's air from its stone, and
        ``portal`` is where one can be seen, if it can."""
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
        for pool in self.pools:
            idx = pool.alive
            if not len(idx):
                continue
            tints = pool.color[idx].copy()
            k = pool.fade(idx)
            if pool is self.dust:
                near = np.linalg.norm(pool.pos[idx] - eye, axis=1)
                lit = np.linalg.norm(pool.pos[idx] - flame, axis=1)
                k = np.sin(math.pi * k) * np.clip((near - NEAR) / 0.5, 0, 1) * np.clip((FAR + 1.0 - near) / 1.5, 0, 1) * glow / (0.6 + lit ** 2)
                tints[:, :3] = np.array(lin(lamp, 5.0)[:3])
            elif pool is self.rise:
                k = np.sin(math.pi * k)
            tints[:, :3] *= k[:, None]
            shown = k > 0.01
            if shown.any():
                r.draw_instanced(bits.card, bits.soft, card_matrices(pool.pos[idx][shown], pool.scale[idx][shown], right, up, back, np.zeros(3)), tints[shown])
