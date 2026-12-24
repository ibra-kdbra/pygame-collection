"""Marble Garden's 3D effects: clippings from under the marble, leaves out of a hedge, sparks, and petals for the way out.

Everything is in the garden's own frame (metres, y up from the lawn), so it leans along with it. Every effect uses its
own random numbers, never the game's.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.figure import Figure
from ...engine.fx3d import Pool, card_matrices, tumble
from ...engine.material import Material, srgb_to_linear
from ...engine.renderer3d import PointLight
from . import cast3d, physics

FAST = 3.8                      # the marble throws up clippings above this speed, as in the classic window
STONE = (226, 220, 208)


def lin(c, k: float = 1.0) -> tuple:
    return (srgb_to_linear(c[0]) * k, srgb_to_linear(c[1]) * k, srgb_to_linear(c[2]) * k, 1.0)


class Bits(Figure):
    """What the effects are made of: a speck of light, and a petal that serves as leaf and clipping too."""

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
        self.spark = Material("speck", base_color=(0, 0, 0), base_color_tex=self.halo, emissive=(255, 255, 255), alpha_mode="add", roughness=1.0,
                              double_sided=True, casts_shadow=False)
        # a petal: a pointed oval, folded a little along its middle
        a = np.linspace(0.0, math.tau, 9)[:-1]
        rim = np.stack([np.cos(a), 0.22 * np.abs(np.sin(a)), 0.55 * np.sin(a)], axis=1)
        pos = np.concatenate([[(0.0, 0.0, 0.0)], rim])
        k = np.arange(8)
        idx = np.stack([np.zeros(8, int), (k + 1) % 8 + 1, k + 1], axis=1).reshape(-1)
        self.petal = self.mk(mesh.MeshData(pos, np.tile([[0.0, 1.0, 0.0]], (9, 1)), None, idx.astype(np.uint32)))
        self.soft = Material("petal", roughness=0.8, double_sided=True, translucency=0.5, casts_shadow=False)

    def release(self) -> None:
        super().release()
        if self.halo is not None:
            self.halo.release()


class Effects:
    """Every 3D effect of one game."""

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density                              # the player's Particles setting
        self.rng = np.random.default_rng(seed)
        self.sparks = Pool(320, gravity=2.6, drag=2.2)
        self.leaves = Pool(260, gravity=4.2, drag=2.6)      # leaves, petals and clippings: they flutter down and lie
        self.turn = self.rng.uniform(0, math.tau, (260, 3))
        self.spin = self.rng.normal(0, 5.0, (260, 3))
        self.flashes: list = []                             # [position, colour, strength, reach, left, in all]
        self.owed = 0.0

    def clear(self) -> None:
        self.sparks.clear()
        self.leaves.clear()
        self.flashes = []

    def _many(self, n: float) -> int:
        return round(n * self.density)

    # ------------------------------------------------------------------ what they are made from
    def _out(self, n: int, up: float) -> np.ndarray:
        """``n`` ways out from a point on the ground, unit length but for ``up`` more height."""
        v = self.rng.normal(0.0, 1.0, (n, 3))
        v[:, 1] = np.abs(v[:, 1]) + up
        return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-6)

    def glitter(self, at, colour, n: float, speed: float, up: float = 0.4, size: float = 0.034, along=(0.0, 0.0), life=(0.3, 0.8)) -> None:
        """Sparks that fly out from ``at``, all of them carried ``along`` (x, z)."""
        n, rng = self._many(n), self.rng
        if n:
            way = self._out(n, up)
            v = way * speed * rng.uniform(0.35, 1.0, (n, 1)) + (along[0], 0.0, along[1])
            self.sparks.spawn(np.asarray(at) + way * 0.05, v, rng.uniform(*life, n), size * rng.uniform(0.6, 1.2, n), lin(colour, 6.0), 0.02)

    def scatter(self, at, colours, n: float, speed: float, up: float = 0.5, size: float = 0.04, along=(0.0, 0.0), life=(0.7, 1.5), spread: float = 0.06) -> None:
        """Leaves or petals of ``colours`` thrown up from ``at``."""
        n, rng = self._many(n), self.rng
        if n:
            way = self._out(n, up)
            v = way * speed * rng.uniform(0.35, 1.0, (n, 1)) + (along[0], 0.0, along[1])
            tint = np.array([lin(c) for c in colours])[rng.integers(0, len(colours), n)]
            self.leaves.spawn(np.asarray(at) + way * spread, v, rng.uniform(*life, n), size * rng.uniform(0.7, 1.25, n), tint, 0.03)

    def flash(self, at, colour, strength: float, reach: float = 3.0, life: float = 0.35) -> None:
        """A light that fades in ``life`` seconds."""
        self.flashes = [*self.flashes[-3:], [tuple(at), colour, strength, reach, life, life]]

    # ------------------------------------------------------------------ moments
    def gem(self, at) -> None:
        self.scatter(at, ((236, 253, 255), (124, 232, 250), (40, 178, 222)), 16, 2.9, 0.5, 0.04, life=(0.35, 0.8))    # splinters that show on a bright lawn ...
        self.glitter(at, cast3d.GEM, 22, 2.6, size=0.04)             # ... and light that shows on a dark one
        self.flash(at, cast3d.GEM, 7.0)

    def flag(self, at) -> None:
        self.scatter(at, (cast3d.PINK, (255, 236, 246), (206, 255, 214)), 22, 2.4, 1.2, 0.045)
        self.glitter(at, cast3d.GREEN, 14, 2.0, 1.0)
        self.flash(at, cast3d.GREEN, 4.0, 3.2, 0.5)

    def pad(self, at, way) -> None:
        self.glitter(at, cast3d.AMBER, 16, 1.4, 0.5, along=(way[0] * 2.4, way[1] * 2.4), life=(0.2, 0.5))
        self.flash(at, cast3d.AMBER, 3.0, 2.4, 0.25)

    def bump(self, at) -> None:
        self.scatter(at, ((255, 248, 232), (255, 190, 130)), 9, 1.8, 0.6, 0.03, life=(0.5, 1.0), spread=0.36)

    def hit(self, at, power: float, leaves) -> None:
        """The marble has run into a hedge (``leaves``: its colours) or the wall (None)."""
        k = min(1.0, power / 7.0)
        if leaves:
            self.scatter(at, leaves, 4 + 12 * k, 0.9 + 1.4 * k, 0.7, 0.045)
        else:
            self.scatter(at, (STONE,), 2 + 4 * k, 0.6 + 0.8 * k, 0.5, 0.016, life=(0.3, 0.6))

    def cup(self, at, petals) -> None:
        """Home: gold out of the cup, and petals after it."""
        self.glitter(at, cast3d.CUP, 60, 4.2, 1.6, 0.045, life=(0.5, 1.2))
        self.scatter(at, (cast3d.CUP, *petals), 60, 5.2, 1.8, 0.06, life=(1.2, 2.2))
        self.flash(at, cast3d.CUP, 9.0, 5.0, 0.8)

    def fall(self, at, grass) -> None:
        self.scatter(at, grass, 8, 1.2, 0.8, 0.03, spread=0.3)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, marble=None, speed=(0.0, 0.0), grass=()) -> None:
        """``marble`` is where it touches the lawn, if it does, and ``speed`` how fast it rolls (x, z)."""
        self.sparks.update(dt)
        flying = self.leaves.pos[:, 1] > 0.035
        self.leaves.update(dt)
        self.turn[flying] += self.spin[flying] * dt
        fast = math.hypot(*speed)
        if marble is not None and fast > FAST and grass:
            self.owed += dt * 34 * self.density * min(1.0, (fast - FAST) / 2.5 + 0.3)
            n = int(self.owed)
            self.owed -= n
            if n:
                k = -0.25
                behind = (marble[0] - speed[0] / fast * physics.R * 0.6, 0.05, marble[2] - speed[1] / fast * physics.R * 0.6)
                keep, self.density = self.density, 1.0
                self.scatter(behind, grass, n, 1.0, 1.0, 0.026, along=(speed[0] * k, speed[1] * k), life=(0.35, 0.7))
                self.density = keep
        for it in self.flashes:
            it[4] -= dt
        self.flashes = [f for f in self.flashes if f[4] > 0]

    def lights(self, board) -> list:
        put = lambda p: tuple(float(v) for v in (board @ np.array([*p, 1.0]))[:3])  # noqa: E731
        return [PointLight(put(at), colour, k * left / total, reach, soft=0.5) for at, colour, k, reach, left, total in self.flashes]

    def draw(self, r, bits: Bits, camera, board) -> None:
        """Everything, in a draw for each pool."""
        board = np.asarray(board, np.float64)
        idx = self.sparks.alive
        if len(idx):
            turn = np.asarray(camera.view(), np.float64)[:3, :3] @ board[:3, :3]      # the camera's axes in the garden's frame
            k = self.sparks.fade(idx)
            tints = self.sparks.color[idx].copy()
            tints[:, :3] *= k[:, None]
            at = card_matrices(self.sparks.pos[idx], self.sparks.scale[idx], turn[0], turn[1], turn[2], np.zeros(3))
            r.draw_instanced(bits.card, bits.spark, board @ at, tints)
        idx = self.leaves.alive
        if len(idx):
            k = np.clip(self.leaves.fade(idx) * 3.0, 0, 1) * self.leaves.scale[idx]    # they shrink away at the end
            at = tumble(self.leaves.pos[idx], self.turn[idx])
            at[:, :3, :3] *= k[:, None, None]
            r.draw_instanced(bits.petal, bits.soft, board @ at, self.leaves.color[idx])
