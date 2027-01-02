"""What happens in the Glasshouse for a moment: juice, leaves, rings on the water, and marks on the floor where a pot will come up.

All of it draws from a chance of its own, never from the rules' dice, and none of it says anything that the scene doesn't say as well.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import fx3d, mesh, textures
from ...engine import math3d as m3
from ...engine.fx3d import Pool
from ...engine.material import Material
from . import art3d, houses3d
from . import surfaces3d as sf
from .art3d import CELL
from .plants3d import strip

F32 = np.float32
RING = 0.7                                           # seconds that a ring takes to run out
STAY = 7.0                                           # and until a stain has dried
JUICE, LEAVES = 420, 520                             # at most so many at once


def square(wide: float = 0.94, thick: float = 0.07) -> mesh.MeshData:
    """A frame lying on the floor, as wide as a cell."""
    a, b = CELL * wide / 2, CELL * (wide / 2 - thick)
    pos, idx = [], []
    for i in range(4):
        t = i * math.pi / 2 + math.pi / 4
        for r in (a, b):
            pos.append((math.sqrt(2) * r * math.cos(t), 0.0, -math.sqrt(2) * r * math.sin(t)))
        j = (i + 1) % 4
        idx += [2 * i, 2 * j, 2 * i + 1, 2 * i + 1, 2 * j, 2 * j + 1]
    return mesh.MeshData(pos, np.tile(np.float32([[0, 1, 0]]), (8, 1)), None, idx)


class Bits:
    """What the effects are made of, for as long as the window is open."""

    def __init__(self, ctx):
        self.disc = fx3d.soft_disc(ctx, 64)
        self.splat = textures.from_array(ctx, sf.splat(), bleed=False)
        self.drop = mesh.Mesh(ctx, mesh.sphere(1.0, 8, 6))
        t = np.linspace(0, 1, 5)
        self.leaf = mesh.Mesh(ctx, strip(np.stack([np.zeros(5), 0.10 * np.sin(t * math.pi), t - 0.5], axis=1), (0, 1, 0), 0.30 * np.sin(math.pi * (0.06 + 0.94 * t)) ** 0.8 + 0.01, cols=2, fold=0.25))
        self.hoop = mesh.Mesh(ctx, fx3d.hoop(56, 0.16))
        self.frame = mesh.Mesh(ctx, square())
        self.card = mesh.Mesh(ctx, mesh.plane(1.0, 1.0))                                # it lies on the floor,
        self.sheet = mesh.Mesh(ctx, mesh.plane(1.0, 1.0).transformed(m3.rotate_x(math.pi / 2)))               # and this one stands, and looks along z
        self.juice = Material("juice", roughness=0.15, coat=0.6, emissive=(120, 120, 120), casts_shadow=False)
        self.flying = Material("a leaf in the air", roughness=0.5, double_sided=True, translucency=0.5)
        self.ring = Material("a ring", alpha_mode="add", base_color=(0, 0, 0), emissive=(255, 255, 255), roughness=1.0, double_sided=True, casts_shadow=False)
        self.mark = Material("a mark on the floor", alpha_mode="add", base_color=(0, 0, 0), emissive=(255, 255, 255), roughness=1.0, casts_shadow=False)
        self.stain = Material("a stain", alpha_mode="blend", base_color_tex=self.splat, roughness=0.12, coat=0.8, casts_shadow=False)
        self.puff = Material("dust", alpha_mode="blend", base_color_tex=self.disc, roughness=1.0, casts_shadow=False, soft=0.03)

    @property
    def kept(self) -> list:
        return [self.drop, self.leaf, self.hoop, self.frame, self.card, self.sheet]

    def release(self) -> None:
        for thing in (*self.kept, self.disc, self.splat):
            thing.release()


class Effects:
    """Everything that is in the air just now."""

    def __init__(self, much: float = 1.0, seed: int | None = None):
        self.much = float(much)                      # the setting for particles, 0 to 1
        self.rng = np.random.default_rng(seed)
        self.juice, self.leaves = Pool(JUICE, gravity=6.5, drag=0.6), Pool(LEAVES, gravity=0.55, drag=1.9)
        self.turns, self.spin = np.zeros((LEAVES, 3)), np.zeros((LEAVES, 3))
        self.dust = Pool(120, gravity=-0.12, drag=2.6)
        self.rings: list = []                        # [x, y, z, how wide, linear light, age]
        self.stains: list = []                       # [x, z, how wide, turn, linear colour, age]
        self.t = 0.0

    def _count(self, n: int) -> int:
        return int(round(n * self.much))

    # ------------------------------------------------------------------ moments
    def splash(self, x: float, y: float, z: float, colours, n: int = 16, fast: float = 1.0) -> None:
        """Something juicy has burst."""
        n = self._count(n)
        if not n:
            return
        rng = self.rng
        a, up = rng.uniform(0, math.tau, n), rng.uniform(0.5, 1.5, n) * fast
        out = rng.uniform(0.25, 1.0, n) * fast
        lin = np.array([(*art3d.lin(c), 1.0) for c in colours], F32)
        self.juice.spawn(np.array((x, y, z)) + rng.normal(size=(n, 3)) * 0.018, np.stack([np.cos(a) * out, up, np.sin(a) * out], axis=1), rng.uniform(0.35, 0.65, n), rng.uniform(0.008, 0.020, n),
                         lin[rng.integers(0, len(lin), n)], floor=0.012)

    def ring(self, x: float, y: float, z: float, colour, wide: float = 0.5, k: float = 1.0) -> None:
        self.rings.append([x, y, z, wide, art3d.lin(colour, k), 0.0])
        del self.rings[:-24]

    def stain(self, x: float, z: float, colour, wide: float = 0.30) -> None:
        """What has dripped onto the floor."""
        if self.much <= 0.0:
            return
        self.stains.append([x, z, wide * self.rng.uniform(0.85, 1.15), self.rng.uniform(0, math.tau), art3d.lin(colour, 0.75), 0.0])
        del self.stains[:-14]

    def scatter(self, x: float, z: float, coat, n: int = 12) -> None:
        """A cell of the serpent has turned into leaves, in its own colours."""
        n = self._count(n)
        if not n:
            return
        rng = self.rng
        lin = np.array([(*art3d.lin(c), 1.0) for c in (coat.base, coat.back, coat.edge, coat.base)], F32)
        a, out = rng.uniform(0, math.tau, n), rng.uniform(0.1, 0.9, n)
        first = self.leaves.next
        idx = (first + np.arange(n)) % LEAVES
        self.leaves.spawn(np.array((x, 0.10, z)) + rng.uniform(-1, 1, (n, 3)) * (0.09, 0.05, 0.09), np.stack([np.cos(a) * out, rng.uniform(0.5, 1.7, n), np.sin(a) * out], axis=1), rng.uniform(1.1, 2.1, n),
                          rng.uniform(0.055, 0.105, n), lin[rng.integers(0, 4, n)], floor=0.012)
        self.turns[idx], self.spin[idx] = rng.uniform(0, math.tau, (n, 3)), rng.uniform(-6, 6, (n, 3))

    def raise_dust(self, x: float, z: float, colour, n: int = 3) -> None:
        n = self._count(n)
        if not n:
            return
        rng = self.rng
        a = rng.uniform(0, math.tau, n)
        self.dust.spawn(np.stack([x + np.cos(a) * 0.10, np.full(n, 0.07), z + np.sin(a) * 0.10], axis=1), np.stack([np.cos(a) * 0.45, rng.uniform(0.05, 0.2, n), np.sin(a) * 0.45], axis=1),
                        rng.uniform(0.4, 0.8, n), rng.uniform(0.15, 0.26, n), (*art3d.lin(colour), 0.40), grow=0.35)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        self.t += dt
        for pool in (self.juice, self.leaves, self.dust):
            pool.update(dt)
        live = self.leaves.alive
        if len(live):
            flying = self.leaves.pos[live, 1] > 0.02
            self.turns[live] += self.spin[live] * dt * flying[:, None]
            self.leaves.vel[live, 0] += np.sin(self.t * 5.0 + live) * 0.9 * dt * flying          # (they sail from side to side)
        for one in self.rings:
            one[5] += dt
        self.rings = [one for one in self.rings if one[5] < RING]
        for one in self.stains:
            one[5] += dt
        self.stains = [one for one in self.stains if one[5] < STAY]

    def clear(self) -> None:
        for pool in (self.juice, self.leaves, self.dust):
            pool.clear()
        self.rings.clear()
        self.stains.clear()

    def draw(self, r, bits: Bits, cam) -> None:
        idx = self.juice.alive
        if len(idx):
            p, s = self.juice.pos[idx], self.juice.scale[idx] * np.sqrt(self.juice.fade(idx))
            m = np.zeros((len(idx), 4, 4))
            m[:, 0, 0] = m[:, 1, 1] = m[:, 2, 2] = s
            m[:, :3, 3], m[:, 3, 3] = p, 1.0
            r.draw_instanced(bits.drop, bits.juice, m, self.juice.color[idx])
        idx = self.leaves.alive
        if len(idx):
            m = fx3d.tumble(self.leaves.pos[idx], self.turns[idx])
            m[:, :3, :3] *= (self.leaves.scale[idx] * np.clip(self.leaves.fade(idx) * 4, 0, 1))[:, None, None]
            r.draw_instanced(bits.leaf, bits.flying, m, self.leaves.color[idx])
        idx = self.dust.alive
        if len(idx):
            v = np.asarray(cam.view())[:3, :3]
            tint = self.dust.color[idx].copy()
            tint[:, 3] *= self.dust.fade(idx) ** 1.5
            r.draw_instanced(bits.sheet, bits.puff, fx3d.card_matrices(self.dust.pos[idx], self.dust.scale[idx], v[0], v[1], v[2], np.zeros(3)), tint)
        if self.rings:
            at, tint = [], []
            for x, y, z, wide, light, age in self.rings:
                k = age / RING
                at.append(m3.translate(x, y, z) @ m3.rotate_x(-math.pi / 2) @ m3.scale(wide * (1.0 - (1.0 - k) ** 2.2)))
                tint.append((*(c * (1.0 - k) ** 1.6 for c in light), 1.0))
            r.draw_instanced(bits.hoop, bits.ring, np.array(at, F32), np.array(tint, F32))
        if self.stains:
            at = [m3.translate(x, 0.004 + 0.0002 * i, z) @ m3.rotate_y(turn) @ m3.scale(wide * min(1.0, 0.45 + age / 0.12)) for i, (x, z, wide, turn, _c, age) in enumerate(self.stains)]
            tint = [(*c, 0.64 * min(1.0, (STAY - age) / 4.0)) for *_at, c, age in self.stains]
            r.draw_instanced(bits.card, bits.stain, np.array(at, F32), np.array(tint, F32))

    @staticmethod
    def marks(r, bits: Bits, cells, k: float, clock: float, calm: bool = False) -> None:
        """Where pots are about to come up. ``k``: how much of the warning is over."""
        if not cells:
            return
        beat = 0.75 if calm else 0.55 + 0.45 * math.sin(clock * (9.0 + 9.0 * k))
        at = np.array([houses3d.at(*(lambda x, z: (x, 0.006, z))(*art3d.at_cell(*c))) for c in cells], F32)
        r.draw_instanced(bits.frame, bits.mark, at, np.tile(np.float32([(*art3d.lin(houses3d.AMBER, 0.9 * beat + 0.25), 1.0)]), (len(at), 1)))
