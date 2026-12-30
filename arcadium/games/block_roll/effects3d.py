"""Tumble Block's 3D effects: dust from under the block, sparks from plates, what the lake does when something falls in, and the
pieces of a floor that broke.

Everything is in the level's own world (metres, y up from the floors). Every effect uses its own random numbers, never the
game's.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh
from ...engine.fx3d import Pool, tumble
from ...engine.material import Material, srgb_to_linear
from ...engine.painting import rgba
from ...engine.renderer3d import PointLight
from . import art3d
from . import pillars3d as tp


GOLD, VIOLET, WHITE = (255, 206, 104), (170, 110, 255), (236, 246, 255)
WEIGHT = 14.0                   # how fast the pieces of a floor fall, as in the classic window


def lin(c, k: float = 1.0, a: float = 1.0) -> tuple:
    return (srgb_to_linear(c[0]) * k, srgb_to_linear(c[1]) * k, srgb_to_linear(c[2]) * k, a)


class Bits(art3d.Maker):
    """What the effects are made of: a puff, rings on the water, a chip, and the arrow that shows a hint."""

    def __init__(self, shared: art3d.Shared):
        super().__init__(shared.ctx)
        self.shared = shared
        y, x = ((np.mgrid[0:64, 0:64] + 0.5) / 64 * 2 - 1).astype(np.float32)
        far = np.hypot(x, y)
        ones = np.ones((64, 64, 3), np.float32)
        puff = self.picture(rgba(ones, np.clip(1 - far, 0, 1) ** 1.3), repeat=False)
        ring = self.picture(rgba(ones, np.exp(-((far - 0.84) / 0.07) ** 2) + 0.45 * np.exp(-((far - 0.58) / 0.05) ** 2)), repeat=False)
        y, x = ((np.mgrid[0:256, 0:256] + 0.5) / 256 * 2 - 1).astype(np.float32)
        far = np.hypot(x, y)
        ripple = self.picture(rgba(np.ones((256, 256, 3), np.float32), np.exp(-((far - 0.9) / 0.028) ** 2) + 0.4 * np.exp(-((far - 0.78) / 0.022) ** 2)), repeat=False)
        self.ripple = Material("ripple", alpha_mode="blend", roughness=1.0, base_color_tex=ripple, casts_shadow=False, double_sided=True, emissive=(255, 255, 255), emissive_strength=0.2)
        across = np.abs(y) * 0.5
        line = (np.exp(-(across / 0.045) ** 2) + 0.22 * np.exp(-(across / 0.17) ** 2)) * np.clip((1.0 - np.abs(x)) * 12.0, 0.0, 1.0)
        self.crack = Material("crack", base_color=(0, 0, 0), roughness=1.0, alpha_mode="add", emissive=(255, 255, 255), emissive_strength=1.0, emissive_tex=self.picture(rgba(line), repeat=False), casts_shadow=False, double_sided=True, fog=0.0)
        self.puff = Material("puff", alpha_mode="blend", roughness=1.0, base_color_tex=puff, casts_shadow=False, double_sided=True, soft=0.25)
        self.ring = Material("ring", alpha_mode="blend", roughness=1.0, base_color_tex=ring, casts_shadow=False, double_sided=True, emissive=(255, 255, 255), emissive_strength=0.25)
        self.stone = Material("chip", roughness=0.7)
        rng = np.random.default_rng(8)
        self.chip = self.mk(tp.hewn(1.0, 0.6, 0.8, 0.16, chips=rng.uniform(0.8, 1.8, 4)))
        self.sign = Material("sign", base_color=(255, 190, 40), roughness=0.3, metallic=0.2, emissive=(255, 176, 30), emissive_strength=1.5)
        self.rim = Material("sign rim", base_color=(74, 40, 10), roughness=0.6)
        self.arrow = self.mk(_arrow(0.0, 0.05, 0.075)), self.mk(_arrow(0.05, 0.0, 0.05))

    def drawn(self) -> list:
        return [self.shared.unit, self.shared.halo, *self.made]


def _arrow(out: float, y: float, high: float) -> mesh.MeshData:
    """A thick arrow lying on the floor that points away (-z); ``out``: how much wider than itself, for a rim under it."""
    s = 1 + out * 2.2
    head = [(-0.36 * s, -0.02 + out), (0.36 * s, -0.02 + out), (0.0, -0.46 - out * 1.4)]
    shaft = [(-0.13 - out, -0.03), (0.13 + out, -0.03), (0.13 + out, 0.34 + out), (-0.13 - out, 0.34 + out)]
    return mesh.merge([tp.raised(p, y, high, 0.016) for p in (head, shaft)])


class Effects:
    """Every 3D effect of one game."""

    def __init__(self, seed: int = 0, density: float = 1.0):
        self.density = density                              # the player's Particles setting
        self.rng = np.random.default_rng(seed)
        self.sparks = Pool(420, gravity=3.0, drag=1.8)
        self.dust = Pool(160, gravity=-0.25, drag=3.6)
        self.drops = Pool(300, gravity=12.0, drag=0.4)      # water, and flying ice
        self.gold = Pool(200, gravity=-0.5, drag=1.1)       # dust that the light of the goal carries up
        self.chips = Pool(160, gravity=WEIGHT, drag=0.3)
        self.turn = self.rng.uniform(0, math.tau, (160, 3))
        self.spin = self.rng.normal(0, 7.0, (160, 3))
        self.owed = 0.0                                     # gold dust on its way: parts of a speck
        self.rings: list = []                               # [x, z, size, age, life]
        self.flashes: list = []                             # [position, colour, strength, reach, left, in all]
        self.pieces: list = []                              # a broken floor: [kind, which, matrix, speed, spin axis, spin, age, wet]
        self.frozen = False                                 # whether what falls lands on ice

    def clear(self) -> None:
        for pool in self.pools:
            pool.clear()
        self.rings, self.flashes, self.pieces, self.owed = [], [], [], 0.0

    @property
    def pools(self) -> tuple:
        return self.sparks, self.gold, self.dust, self.drops, self.chips

    def _many(self, n: float) -> int:
        return round(n * self.density)

    # ------------------------------------------------------------------ what they are made from
    def _out(self, n: int, up: float) -> np.ndarray:
        """``n`` ways out from a point on a floor, unit length but for ``up`` more height."""
        v = self.rng.normal(0.0, 1.0, (n, 3))
        v[:, 1] = np.abs(v[:, 1]) + up
        return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-6)

    def glitter(self, at, colour, n: float, speed: float, up: float = 0.4, size: float = 0.09, life=(0.3, 0.8), spread: float = 0.1, floor: float = 0.02) -> None:
        n, rng = self._many(n), self.rng
        if n:
            way = self._out(n, up)
            self.sparks.spawn(np.asarray(at) + way * (1, 0.3, 1) * spread, way * speed * rng.uniform(0.35, 1.0, (n, 1)), rng.uniform(*life, n), size * rng.uniform(0.6, 1.2, n), lin(colour, 5.0), floor)

    def flash(self, at, colour, strength: float, reach: float = 4.0, life: float = 0.35) -> None:
        """A light that fades in ``life`` seconds."""
        self.flashes = [*self.flashes[-5:], [tuple(at), colour, strength, reach, life, life]]

    # ------------------------------------------------------------------ moments
    def thud(self, spots, colour, power: float) -> None:
        """The block has come down on the floors at ``spots``: dust from under its edges, and what lay on the pillars."""
        self.shed(spots, colour, 10 * power)
        n, rng = self._many(22 * power), self.rng
        for x, y, z in spots:
            if n:
                a = rng.uniform(0, math.tau, n)
                side = 0.5 / np.maximum(np.abs(np.cos(a)), np.abs(np.sin(a)))
                out = np.stack([np.cos(a), np.zeros(n), np.sin(a)], axis=1)
                at = np.array((x, y + 0.04, z)) + out * (side * 0.94)[:, None]
                v = out * rng.uniform(0.5, 1.5, (n, 1)) + (0, 0.22, 0)
                self.dust.spawn(at, v, rng.uniform(0.4, 0.8, n), 0.15 * rng.uniform(0.7, 1.4, n), lin(colour, 1.2, 0.5), y + 0.03, 0.6)

    def shed(self, spots, colour, many: float, size=(0.014, 0.034)) -> None:
        """Grit (or snow) comes off the sides of the pillars under ``spots``."""
        n, rng = self._many(many), self.rng
        for x, y, z in spots:
            if n:
                a, along = rng.integers(0, 4, n) * math.pi / 2, rng.uniform(-0.48, 0.48, n)
                c, s = np.cos(a), np.sin(a)
                at = np.array((x, y - 0.08, z)) + np.stack([c * 0.5 - s * along, rng.uniform(-0.25, 0.0, n), s * 0.5 + c * along], axis=1)
                v = np.stack([c, rng.uniform(-0.6, 0.4, n), s], axis=1) * (0.35, 1.0, 0.35)
                self.chips.spawn(at, v, rng.uniform(0.5, 0.8, n), rng.uniform(*size, n), lin(colour))

    def crumble(self, spots, colour) -> None:
        """Baked clay with the block lying on it."""
        self.shed(spots, colour, 14, (0.02, 0.05))
        n, rng = self._many(5), self.rng
        for x, y, z in spots:
            if n:
                self.dust.spawn(np.array((x, y - 0.3, z)) + rng.uniform(-0.35, 0.35, (n, 3)) * (1, 0.1, 1), np.tile((0.0, -0.8, 0.0), (n, 1)), rng.uniform(0.4, 0.8, n), rng.uniform(0.1, 0.2, n), lin(colour, 1.0, 0.5), -1e9, 0.4)

    def pour(self, spots, dt: float) -> None:
        """Water runs off floors that come up out of the lake. ``spots``: where they are now."""
        rng, n = self.rng, int(self.rng.poisson(min(420.0, 40.0 * len(spots)) * self.density * dt))
        if n and not self.frozen:
            at = np.asarray(spots, float)[rng.integers(0, len(spots), n)]
            a, along = rng.integers(0, 4, n) * math.pi / 2, rng.uniform(-0.48, 0.48, n)
            c, s = np.cos(a), np.sin(a)
            at = at + np.stack([c * 0.5 - s * along, np.full(n, -0.02), s * 0.5 + c * along], axis=1)
            self.drops.spawn(at, np.stack([c * 0.5, rng.uniform(0.0, 0.9, n), s * 0.5], axis=1), rng.uniform(0.35, 0.7, n), rng.uniform(0.06, 0.13, n), lin((225, 244, 255), 1.2, 0.9))

    def rise(self, at, dt: float, many: float) -> None:
        """Gold dust goes up in the light over the goal, ``many`` specks a second."""
        self.owed += many * self.density * dt
        n, rng = int(self.owed), self.rng
        self.owed -= n
        if n:
            a, r = rng.uniform(0, math.tau, n), 0.42 * np.sqrt(rng.random(n))
            off = np.stack([np.cos(a) * r, rng.uniform(-0.2, 0.25, n), np.sin(a) * r], axis=1)
            v = np.stack([-np.sin(a) * 0.35, rng.uniform(0.35, 0.95, n), np.cos(a) * 0.35], axis=1)
            self.gold.spawn(np.asarray(at) + off, v, rng.uniform(1.0, 2.2, n), rng.uniform(0.045, 0.085, n), lin(GOLD, 6.0))

    def press(self, at, colour) -> None:
        """A plate gives, and its bridge answers."""
        self.glitter(at, colour, 16, 2.6, 0.9, spread=0.42)
        self.flash((at[0], at[1] + 0.4, at[2]), colour, 5.0, 3.5, 0.5)

    def split(self, at) -> None:
        self.glitter(at, VIOLET, 26, 3.6, 0.7, 0.11, life=(0.3, 0.9), spread=0.3)
        for c in art3d.TWINS:
            self.glitter(at, c, 14, 3.2, 0.9, life=(0.3, 0.8), spread=0.3)
        self.flash(at, VIOLET, 12.0, 6.0, 0.5)

    def join(self, spots) -> None:
        for at in spots:
            self.glitter(at, WHITE, 12, 2.6, 0.5, life=(0.25, 0.6), spread=0.4)
        mid = np.mean(spots, axis=0)
        self.flash((mid[0], mid[1] + 0.8, mid[2]), WHITE, 9.0, 5.0, 0.4)

    def back(self, at) -> None:
        """A move has been taken back."""
        self.glitter(at, WHITE, 8, 1.2, 0.8, 0.07, life=(0.2, 0.45), spread=0.5)

    def home(self, at) -> None:
        """The block goes into the goal: gold comes up out of it, and the colours of its two lights."""
        self.glitter(at, GOLD, 60, 5.0, 2.2, 0.13, life=(0.6, 1.4), spread=0.35)
        n, rng = self._many(90), self.rng
        if n:                                               # and a slow column of it that turns as it goes up
            a, r = rng.uniform(0, math.tau, n), 0.2 + 0.32 * rng.random(n)
            c, s = np.cos(a), np.sin(a)
            v = np.stack([c * 0.5 - s * 1.5, rng.uniform(0.6, 4.4, n), s * 0.5 + c * 1.5], axis=1)
            self.gold.spawn(np.asarray(at) + np.stack([c * r, np.zeros(n), s * r], axis=1), v, rng.uniform(1.2, 2.6, n), rng.uniform(0.07, 0.13, n), lin(GOLD, 9.0))
        for c in art3d.TWINS:
            self.glitter(at, c, 16, 4.2, 2.4, 0.13, life=(0.7, 1.4), spread=0.3)
        self.flash((at[0], at[1] + 0.8, at[2]), GOLD, 16.0, 7.0, 0.9)

    def crack(self, m, kind: int, count: int, colour) -> None:
        """The floor with matrix ``m`` breaks: its ``count`` pieces fall, and chips fly."""
        rng = self.rng
        for which in range(count):
            axis = rng.normal(0, 1, 3)
            self.pieces.append([kind, which, np.asarray(m, np.float64), np.array((rng.normal(0, 0.35), rng.uniform(-1.2, 0.5), rng.normal(0, 0.35))), axis / np.linalg.norm(axis), rng.uniform(1.0, 5.0), 0.0, False])
        n = self._many(46)
        mid = np.asarray(m)[:3, 3]
        if n:
            at = mid + np.stack([rng.uniform(-0.5, 0.5, n), np.zeros(n), rng.uniform(-0.5, 0.5, n)], axis=1)
            v = (at - mid) * 3.2 + np.stack([np.zeros(n), rng.uniform(0.8, 4.2, n), np.zeros(n)], axis=1)
            self.chips.spawn(at, v, rng.uniform(0.8, 1.2, n), rng.uniform(0.035, 0.12, n), lin(colour))
        k = self._many(26)
        if k:                                               # what it was baked from
            at = mid + np.stack([rng.uniform(-0.5, 0.5, k), rng.uniform(-0.1, 0.1, k), rng.uniform(-0.5, 0.5, k)], axis=1)
            self.dust.spawn(at, (at - mid) * 1.8 + (0, 0.7, 0), rng.uniform(0.6, 1.3, k), rng.uniform(0.2, 0.42, k), lin(colour, 1.0, 0.55), -1e9, 0.5)

    def splash(self, x: float, z: float, size: float = 1.0) -> None:
        """Something as wide as ``size`` metres goes into the lake, or through its ice."""
        rng, n = self.rng, self._many(70 * size)
        y = tp.WATER + 0.03
        if n:
            a, r = rng.uniform(0, math.tau, n), 0.35 * size * np.sqrt(rng.random(n))
            out = np.stack([np.cos(a), np.zeros(n), np.sin(a)], axis=1)
            v = out * rng.uniform(0.4, 2.2, (n, 1)) * size ** 0.5 + np.stack([np.zeros(n), rng.uniform(2.0, 7.0, n) * size ** 0.5, np.zeros(n)], axis=1)
            self.drops.spawn(np.array((x, y, z)) + out * r[:, None], v, rng.uniform(0.6, 1.2, n), rng.uniform(0.05, 0.15, n) * size ** 0.5, lin((225, 244, 255), 1.0, 0.8), y - 0.05)
        if self.frozen:
            k = self._many(16 * size)
            if k:
                self.chips.spawn(np.tile((x, y, z), (k, 1)), self._out(k, 1.0) * rng.uniform(1.5, 4.5, (k, 1)), rng.uniform(0.6, 1.1, k), rng.uniform(0.05, 0.14, k), lin((190, 230, 250)))
        self.rings = [*self.rings[-11:], [x, z, 2.6 * size, 0.0, 1.5], [x, z, 1.5 * size, -0.18, 1.3]]

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        for pool in self.pools:
            pool.update(dt)
        self.turn += self.spin * dt
        for it in self.rings:
            it[3] += dt
        self.rings = [it for it in self.rings if it[3] < it[4]]
        for it in self.flashes:
            it[4] -= dt
        self.flashes = [f for f in self.flashes if f[4] > 0]
        for it in self.pieces:
            it[6] += dt
            low = self.piece(it)[:3, 3]
            if low[1] < tp.WATER and not it[7]:
                it[7] = True
                self.splash(float(low[0]), float(low[2]), 0.22)
        self.pieces = [it for it in self.pieces if it[6] < 1.4]

    def piece(self, it, at=None) -> np.ndarray:
        """Where a piece of a broken floor is (``at``: its place in the floor when it was whole)."""
        _kind, _which, m, speed, axis, spin, age, _wet = it
        at = m3.identity() if at is None else np.asarray(at, np.float64)
        fell = speed * age - (0, 0.5 * WEIGHT * age * age, 0)
        return m3.translate(*fell) @ m @ at @ m3.rotate_axis(axis, spin * age)

    def lights(self) -> list:
        return [PointLight(at, colour, k * left / total, reach, soft=0.5) for at, colour, k, reach, left, total in self.flashes]

    def draw(self, r, kit: art3d.Kit, bits: Bits, camera) -> None:
        """Everything, in a draw for each kind of thing."""
        sh = kit.shared
        for it in self.pieces:
            at, piece = sh.shards[it[0]][it[1]]
            r.draw(piece, kit.clay, self.piece(it, at))
        view = np.asarray(camera.view(), np.float64)[:3, :3]
        for pool, material, bright in ((self.sparks, sh.halos, True), (self.gold, sh.halos, True), (self.dust, bits.puff, False), (self.drops, bits.puff, False)):
            idx = pool.alive
            if len(idx):
                k = pool.fade(idx)
                tints = pool.color[idx].copy()
                if bright:
                    tints[:, :3] *= k[:, None]
                else:
                    tints[:, 3] *= np.minimum(1.0, k * 1.6)
                r.draw_instanced(sh.unit, material, _cards(pool.pos[idx], pool.scale[idx], view), tints)
        idx = self.chips.alive
        if len(idx):
            at = tumble(self.chips.pos[idx], self.turn[idx])
            at[:, :3, :3] *= self.chips.scale[idx][:, None, None]
            r.draw_instanced(bits.chip, bits.stone, at, self.chips.color[idx])
        for x, z, size, age, life in self.rings:
            if age > 0:
                k = age / life
                wide = 2 * size * (1 - (1 - k) ** 2.2) + 0.2
                r.draw(sh.unit, bits.ring, m3.translate(x, tp.WATER + 0.025, z) @ m3.scale(wide, 1.0, wide), (1.0, 1.0, 1.0, 0.75 * (1 - k)))


def _cards(pos, size, view) -> np.ndarray:
    """Matrices that turn flat squares (facing up) to the camera."""
    m = np.zeros((len(pos), 4, 4))
    m[:, :3, 0], m[:, :3, 1], m[:, :3, 2] = view[0] * size[:, None], view[2], -view[1] * size[:, None]
    m[:, :3, 3] = pos
    m[:, 3, 3] = 1.0
    return m
