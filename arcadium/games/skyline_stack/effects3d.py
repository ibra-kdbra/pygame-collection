"""Skyline Stack's 3D effects: glass and dust where a floor is cut, gold where it lands dead centre, rubble on the square.

Everything is in the engine's world (a floor is ``rules.SLAB_H`` tall). Every effect uses its own random numbers, never the
game's.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.figure import Figure
from ...engine.fx3d import Pool, card_matrices, tumble
from ...engine.material import Material
from ...engine.renderer3d import PointLight
from . import floor_color, rules
from . import tower3d as t3
from .art3d import lin

GOLD, GLINT, PALE = (255, 206, 104), (214, 236, 255), (214, 206, 200)
RUBBLE = 90                                          # chunks lying about at most
PAPERS = 70                                          # and sheets of paper in the air
BLADE = 0.26                                         # seconds that a cut glows


class Bits(Figure):
    """What the effects are made of: a speck of light, a puff of dust and a chunk of floor."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        y, x = np.mgrid[0:64, 0:64]
        d = np.clip(1.0 - np.hypot(x - 31.5, y - 31.5) / 32.0, 0.0, 1.0)
        self.pictures = []
        for power in (2.2, 1.3):
            img = np.full((64, 64, 4), 255, np.uint8)
            img[..., 3] = 255 * d ** power
            self.pictures.append(None if ctx is None else textures.Later(ctx, img, bleed=False, name="speck"))
        speck, puff = self.pictures
        self.card = self.mk(mesh.plane(2.0, 2.0, 1, uv_scale=0.5).transformed(m3.rotate_x(math.pi / 2)))
        self.spark = Material("fx_spark", base_color=(0, 0, 0), base_color_tex=speck, emissive=(255, 255, 255), alpha_mode="add", roughness=1.0, double_sided=True, casts_shadow=False)
        self.dust = Material("fx_dust", base_color=(255, 255, 255), alpha=0.42, soft=0.05, base_color_tex=puff, emissive=(255, 255, 255), emissive_strength=0.22, alpha_mode="blend", roughness=1.0, double_sided=True, casts_shadow=False)
        self.glow = Material("fx_glow", base_color=(0, 0, 0), emissive=(255, 255, 255), alpha_mode="add", roughness=1.0, casts_shadow=False)
        self.stick = self.mk(mesh.box(1.0, 1.0, 1.0))
        self.page = Material("fx_paper", roughness=0.8, double_sided=True, translucency=0.5, casts_shadow=False)
        self.sheet = self.mk(mesh.plane(0.7, 1.0))
        self.chunk = self.mk(mesh.box(1.0, 0.7, 0.8))
        self.stuff = Material("fx_chunk", roughness=0.6)

    @property
    def things(self) -> list:
        return [*(p for p in self.pictures if p is not None), *self.pieces]

    def release(self) -> None:
        super().release()
        for p in self.pictures:
            if p is not None:
                p.release()


class Effects:
    """Every 3D effect of one game."""

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density                       # the player's Particles setting
        self.rng = np.random.default_rng(seed)
        self.sparks = Pool(360, gravity=7.0, drag=1.6)
        self.puffs = Pool(110, gravity=-0.25, drag=2.4)
        self.chunks = Pool(RUBBLE, gravity=19.0, drag=0.4)
        self.turn = self.rng.uniform(0, math.tau, (RUBBLE, 3))
        self.spin = self.rng.normal(0, 7.0, (RUBBLE, 3))
        self.papers = Pool(PAPERS, gravity=1.5, drag=1.3)
        self.leaf = self.rng.uniform(0, math.tau, (PAPERS, 3))
        self.flap = self.rng.normal(0, 5.0, (PAPERS, 3))
        self.blades: list = []                       # where a floor was just cut: [foot of the cut, its length, axis, seconds since]
        self.flashes: list = []                      # [position, colour, strength, reach, left, in all]

    def clear(self) -> None:
        for pool in (self.sparks, self.puffs, self.chunks, self.papers):
            pool.clear()
        self.flashes, self.blades = [], []

    # ------------------------------------------------------------------ what they are made from
    def _many(self, n: float) -> int:
        return round(n * self.density)

    def _out(self, n: int, up: float) -> np.ndarray:
        """``n`` ways out, unit length but for ``up`` more height."""
        v = self.rng.normal(0.0, 1.0, (n, 3))
        v[:, 1] = np.abs(v[:, 1]) + up
        return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-6)

    def glitter(self, at, colour, speed: float, up: float = 0.4, size: float = 0.03, along=(0.0, 0.0, 0.0), life=(0.3, 0.8), bright: float = 5.0) -> None:
        """A spark from each of the places ``at`` (N x 3), all of them carried ``along``."""
        at, rng = np.asarray(at, float).reshape(-1, 3), self.rng
        n = len(at)
        if n:
            way = self._out(n, up)
            self.sparks.spawn(at, way * speed * rng.uniform(0.35, 1.0, (n, 1)) + along, rng.uniform(*life, n), size * rng.uniform(0.6, 1.3, n), (*lin(colour, bright), 1.0))

    def dust(self, at, speed: float, size: float = 0.16, colour=PALE, life=(0.5, 1.1), along=(0.0, 0.0, 0.0)) -> None:
        at, rng = np.asarray(at, float).reshape(-1, 3), self.rng
        n = len(at)
        if n:
            way = self._out(n, 0.1) * (1, 0.5, 1)
            self.puffs.spawn(at, way * speed * rng.uniform(0.4, 1.0, (n, 1)) + along, rng.uniform(*life, n), size * rng.uniform(0.6, 1.3, n), (*lin(colour), 1.0), grow=size * 1.7)

    def rubble(self, at, colours, speed: float, size: float, up: float = 0.5, ground: float = -1e9, along=(0.0, 0.0, 0.0), life=(0.9, 1.6)) -> None:
        at, rng = np.asarray(at, float).reshape(-1, 3), self.rng
        n = len(at)
        if n:
            tint = np.array([(*lin(c), 1.0) for c in colours])[rng.integers(0, len(colours), n)]
            self.chunks.spawn(at, self._out(n, up) * speed * rng.uniform(0.3, 1.0, (n, 1)) + along, rng.uniform(*life, n), size * rng.uniform(0.5, 1.4, n), tint, ground)

    def paper(self, at, speed: float, along=(0.0, 0.0, 0.0)) -> None:
        """Somebody's work, all over the city."""
        at, rng = np.asarray(at, float).reshape(-1, 3), self.rng
        n = len(at)
        if n:
            self.papers.spawn(at, self._out(n, 0.6) * speed * rng.uniform(0.4, 1.0, (n, 1)) + along, rng.uniform(1.8, 3.2, n), rng.uniform(0.045, 0.075, n), (*lin((244, 240, 230)), 1.0))

    def flash(self, at, colour, strength: float, reach: float = 4.0, life: float = 0.3) -> None:
        """A light that fades in ``life`` seconds."""
        self.flashes = [*self.flashes[-3:], [tuple(at), colour, strength, reach, life, life]]

    def _rim(self, at, size, y: float, n: int) -> np.ndarray:
        """``n`` places along the edge of a floor: its centre and size as the game has them."""
        u, side, rng = self.rng.uniform(-0.5, 0.5, n), self.rng.integers(0, 4, n), self.rng
        x = np.where(side < 2, u, np.where(side == 2, -0.5, 0.5)) * size[0]
        z = np.where(side < 2, np.where(side == 0, -0.5, 0.5), u) * size[1]
        cx, _y, cz = t3.place(at)
        return np.stack([cx + x, y + rng.uniform(0, 0.02, n), cz + z], axis=1)

    # ------------------------------------------------------------------ moments
    def cut(self, at, size, axis: int, side: int, y: float, floor: int, share: float) -> None:
        """A floor is sliced where it hangs over: glass and dust all along the cut. ``at``: the middle of the cut."""
        long = size[1 - axis]
        n = self._many(10 + 9 * long)
        rng = self.rng
        x, _y, z = t3.place(at)
        u, h = rng.uniform(-0.5, 0.5, n) * long, rng.uniform(0.05, rules.SLAB_H, n)
        line = np.stack([np.full(n, x) if axis == 0 else x + u, y + h, z + u if axis == 0 else np.full(n, z)], axis=1)
        push = np.zeros(3)
        push[0 if axis == 0 else 2] = (side if axis == 0 else -side) * 1.2
        self.glitter(line, GLINT, 1.9, 0.2, 0.024, push, (0.35, 0.9), 3.2)
        self.glitter(line[::3], GOLD, 1.4, 0.2, 0.022, push, (0.2, 0.5))
        self.dust(line[::4], 0.5, 0.12, along=push * 0.4)
        self.rubble(line[:: max(1, int(4 - 3 * share))], (floor_color(floor), PALE, (120, 116, 122)), 1.5, 0.05, 0.3, along=push)
        self.paper(line[: self._many(3 + 16 * min(1.0, 2.0 * share) * long / rules.START_SIZE)], 1.6, push * 0.9)
        if self.density:
            self.blades = [*self.blades[-1:], [(x, y, z), long + 0.3, axis, 0.0]]

    def land(self, at, size, y: float, hard: float) -> None:
        """A floor comes down (``y``: its foot): dust is blown out from under it on all sides."""
        rim = self._rim(at, size, y + 0.05, self._many(34 + 26 * hard))
        cx, _y, cz = t3.place(at)
        q = (rim - (cx, 0.0, cz)) / (max(size[0], 0.1) / 2, 1.0, max(size[1], 0.1) / 2)        # which side each is on
        push = np.where(np.abs(q[:, :1]) > np.abs(q[:, 2:]), np.sign(q[:, :1]) * (1, 0, 0), np.sign(q[:, 2:]) * (0, 0, 1)) * (1.5 + 0.9 * hard)
        self.dust(rim, 0.5, 0.13, along=push)

    def perfect(self, at, size, y: float, chain: int) -> None:
        """Dead centre: gold runs off all round the roof, more of it the longer the chain is."""
        k = min(1.0, chain / 8)
        self.glitter(self._rim(at, size, y, self._many(26 + 46 * k)), GOLD, 1.8 + 1.4 * k, 1.1, 0.032, life=(0.4, 1.0))
        x, _y, z = t3.place(at)
        self.flash((x, y + 1.0, z), GOLD, 2.4 + 3.0 * k, 5.0, 0.4)

    def grow(self, at, size, y: float, floor: int) -> None:
        """The floor has grown back a little: light runs up its new edges."""
        self.glitter(self._rim(at, size, y - rules.SLAB_H * 0.6, self._many(40)), floor_color(floor), 0.4, 2.4, 0.03, (0.0, 1.6, 0.0), (0.3, 0.7), 4.0)

    def ten(self, at, size, y: float, floor: int) -> None:
        """Every tenth floor: a burst from the roof, in its colour."""
        x, _y, z = t3.place(at)
        n = self._many(34)
        for colour in (floor_color(floor), GOLD, (255, 255, 255)):
            self.glitter(np.tile((x, y + 0.1, z), (n, 1)), colour, 5.6, 1.4, 0.04, life=(0.6, 1.4))
        self.flash((x, y + 1.0, z), floor_color(floor), 5.0, 6.0, 0.6)

    def topped(self, at, size, y: float, far: float) -> None:
        """Light has run up the whole tower and leaves it at the top. ``far``: how many times further off than usual it is seen from."""
        n = self._many(70)
        self.glitter(self._rim(at, size, y, n), GOLD, 3.4 * far, 1.6, 0.034 * far, life=(0.7, 1.5), bright=6.0)
        self.glitter(self._rim(at, size, y, n // 2), (255, 255, 255), 2.2 * far, 2.4, 0.026 * far, life=(0.5, 1.2), bright=6.0)

    def crash(self, at, size, floor: int) -> None:
        """What was cut off hits the square and goes to pieces."""
        rng, much = self.rng, math.sqrt(max(0.1, size[0] * size[1]))
        n = self._many(10 + 16 * much)
        x, _y, z = t3.place(at)
        spots = np.stack([x + rng.uniform(-0.5, 0.5, n) * size[0], rng.uniform(0.05, 0.5, n), z + rng.uniform(-0.5, 0.5, n) * size[1]], axis=1)
        self.rubble(spots, (floor_color(floor), floor_color(floor), PALE, (96, 92, 100)), 3.4, 0.13, 0.7, 0.05, life=(1.1, 2.0))
        self.glitter(spots, GLINT, 3.0, 0.7, 0.028, life=(0.3, 0.8), bright=3.2)
        self.dust(spots[::2] * (1, 0.3, 1), 1.6, 0.26, life=(0.7, 1.4))

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        self.sparks.update(dt)
        self.puffs.update(dt)
        flying = self.chunks.pos[:, 1] > self.chunks.floor + 0.03
        self.chunks.update(dt)
        self.turn[flying] += self.spin[flying] * dt
        self.papers.update(dt)
        idx = self.papers.alive                                      # paper sails from side to side
        if len(idx):
            self.leaf[idx] += self.flap[idx] * dt
            self.papers.vel[idx] += np.stack([np.sin(self.leaf[idx, 0]), np.zeros(len(idx)), np.cos(self.leaf[idx, 1])], axis=1) * 2.4 * dt
        for b in self.blades:
            b[3] += dt
        self.blades = [b for b in self.blades if b[3] < BLADE]
        for it in self.flashes:
            it[4] -= dt
        self.flashes = [f for f in self.flashes if f[4] > 0]

    def lights(self) -> list:
        return [PointLight(at, colour, k * left / total, reach, soft=0.5) for at, colour, k, reach, left, total in self.flashes]

    def draw(self, r, bits: Bits, camera) -> None:
        """Everything, in a draw for each pool."""
        turn = np.asarray(camera.view(), np.float64)[:3, :3]
        for pool, mat, solid in ((self.puffs, bits.dust, False), (self.sparks, bits.spark, True)):
            idx = pool.alive
            if len(idx):
                k, tints = pool.fade(idx), pool.color[idx].copy()
                if solid:
                    tints[:, :3] *= k[:, None]
                else:
                    tints[:, 3] *= np.minimum(k * 1.6, 1.0) ** 2
                r.draw_instanced(bits.card, mat, card_matrices(pool.pos[idx], pool.scale[idx], turn[0], turn[1], turn[2], np.zeros(3)), tints)
        idx = self.chunks.alive
        if len(idx):
            k = np.clip(self.chunks.fade(idx) * 4.0, 0, 1) * self.chunks.scale[idx]          # they shrink away at the end
            at = tumble(self.chunks.pos[idx], self.turn[idx])
            at[:, :3, :3] *= k[:, None, None]
            r.draw_instanced(bits.chunk, bits.stuff, at, self.chunks.color[idx])
        idx = self.papers.alive
        if len(idx):
            at = tumble(self.papers.pos[idx], self.leaf[idx])
            at[:, :3, :3] *= (np.clip(self.papers.fade(idx) * 5.0, 0, 1) * self.papers.scale[idx])[:, None, None]
            r.draw_instanced(bits.sheet, bits.page, at, self.papers.color[idx])
        if self.blades:
            mats, tints = [], []
            for (x, y, z), long, axis, t in self.blades:             # a line of light along its roof and its foot, and a breath of it between
                k = (1.0 - t / BLADE) ** 1.5
                for up, tall, bright in ((rules.SLAB_H + 0.02, 0.03, 5.0), (0.0, 0.025, 3.0), (rules.SLAB_H / 2, rules.SLAB_H, 0.16)):
                    mats.append(m3.translate(x, y + up, z) @ m3.scale(*((0.03, tall, long) if axis == 0 else (long, tall, 0.03))))
                    tints.append((*lin((255, 226, 170), bright * k), 1.0))
            r.draw_instanced(bits.stick, bits.glow, mats, np.array(tints, np.float32))
