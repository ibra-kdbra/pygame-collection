"""Hyperdrive's 3D effects: sparks, boost rings, flashes of light and warp lines.

Positions are relative to the ship, like everything in the view: the world
streams towards +z at the ship's speed, so sparks thrown into the world are
carried back with it, while rings stay with the ship. Every effect uses its own
random numbers, never the game's, so a daily challenge plays the same in both
windows.
"""

from __future__ import annotations

import numpy as np

from ...engine import math3d as m3
from ...engine.fx3d import Pool, streak_matrices
from .art3d import lin

FLOOR = 0.03                    # sparks bounce off the grid just above it
WARP_LINES = 56


class Effects:
    """Every 3D effect of one run."""

    def __init__(self, seed: int = 0):
        self.rng = np.random.default_rng(seed)
        self.sparks = Pool(420, gravity=14.0, drag=0.9)
        self.rings: list = []           # [x, y, colour, age, life, start radius, end radius]
        self.flashes: list = []         # [position, colour, intensity, seconds left, seconds in all]
        rng = self.rng
        self.warp = np.zeros((WARP_LINES, 3))
        self.warp[:, 0] = rng.choice((-1.0, 1.0), WARP_LINES) * rng.uniform(11, 30, WARP_LINES)
        self.warp[:, 1] = rng.uniform(0.4, 14, WARP_LINES)
        self.warp[:, 2] = -rng.uniform(5, 170, WARP_LINES)

    # ------------------------------------------------------------------ moments
    def near(self, x: float, side: int, colour, close: float, face: float | None = None) -> None:
        """A near miss: sparks fly off the block's face where the wing meets it, away from the block, and are
        swept back with it. ``face`` is that face's position across the track (the wing tip's when unknown)."""
        rng = self.rng
        n = int(8 + 12 * close)
        at = x + side * 1.4 if face is None else min(face, x + 1.4) if side > 0 else max(face, x - 1.4)
        tip = np.array([at - side * 0.04, 0.5, 0.1])
        vel = rng.normal(0, 1.2, (n, 3)) + np.array([-side * 2.5, 2.5, 0.0])
        hot = np.array([lin(colour, 2.2), lin((255, 255, 255), 2.4)], np.float32)
        self.sparks.spawn(tip + rng.normal(0, 0.06, (n, 3)), vel, rng.uniform(0.18, 0.4, n),
                          rng.uniform(0.5, 0.9, n), hot[rng.integers(0, 2, n)], FLOOR)
        self.flashes.append([tip, colour, 6.0 + 8.0 * close, 0.15, 0.15])

    def orb(self, pos, colour) -> None:
        """An orb taken: a burst of its light."""
        rng = self.rng
        n = 18
        d = rng.normal(0, 1, (n, 3))
        d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
        self.sparks.spawn(np.asarray(pos, np.float64) + d * 0.3, d * rng.uniform(3, 7, (n, 1)),
                          rng.uniform(0.25, 0.5, n), rng.uniform(0.6, 1.0, n), lin(colour, 2.6), FLOOR)
        self.flashes.append([np.asarray(pos, np.float64), colour, 14.0, 0.25, 0.25])

    def boost(self, x: float, colour) -> None:
        """A boost starts: a ring of light spreads across the grid from under the ship."""
        self.rings.append([x, 0.08, colour, 0.0, 0.5, 1.0, 9.0])

    def crash(self, x: float, colours, speed: float) -> None:
        """The ship breaks up: sparks bounce along the grid ahead of the wreck."""
        rng = self.rng
        n = 70
        vel = rng.normal(0, 1, (n, 3)) * np.array([5.0, 3.0, 4.0]) + np.array([0.0, 5.0, -0.25 * speed])
        cols = np.array([lin(c, 2.4) for c in colours], np.float32)
        self.sparks.spawn(np.array([x, 0.7, 0.0]) + rng.normal(0, 0.2, (n, 3)), vel, rng.uniform(0.5, 1.2, n),
                          rng.uniform(0.7, 1.2, n), cols[rng.integers(0, len(cols), n)], FLOOR)

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, step: float) -> None:
        """Advance everything by ``dt`` while the world moves ``step`` metres past the ship."""
        live = self.sparks.alive
        if len(live):
            self.sparks.pos[live, 2] += step
        self.sparks.update(dt)
        for ring in self.rings:
            ring[3] += dt
        self.rings = [r for r in self.rings if r[3] < r[4]]
        for f in self.flashes:
            f[3] -= dt
            f[0] = f[0] + np.array([0.0, 0.0, step])
        self.flashes = [f for f in self.flashes if f[3] > 0]
        w = self.warp
        w[:, 2] += step
        gone = w[:, 2] > 4.0                           # past the camera: back to the far end
        k = int(gone.sum())
        if k:
            rng = self.rng
            w[gone, 0] = rng.choice((-1.0, 1.0), k) * rng.uniform(11, 30, k)
            w[gone, 1] = rng.uniform(0.4, 14, k)
            w[gone, 2] = w[gone, 2] - 175.0 - rng.uniform(0, 10, k)

    def draw(self, r, art, accent, warp: float) -> None:
        """Sparks, rings and (``warp`` 0..1) the lines of light streaming past at speed."""
        idx = self.sparks.alive
        if len(idx):
            k = self.sparks.fade(idx)
            v = self.sparks.vel[idx]
            length = (0.06 + np.minimum(np.linalg.norm(v, axis=1), 25) * 0.025) * self.sparks.scale[idx]
            mats = streak_matrices(self.sparks.pos[idx], v, length, np.full(len(idx), 0.035), np.zeros(3))
            tints = self.sparks.color[idx].copy()
            tints[:, :3] *= k[:, None]
            r.draw_instanced(art.cube, art.glow, mats, tints)
        for x, y, colour, age, life, r0, r1 in self.rings:
            t = age / life
            radius = r0 + (r1 - r0) * (1 - (1 - t) ** 3)
            r.draw(art.torus, art.glow, m3.translate(x, y, 0.0) @ m3.scale(radius, 0.4, radius),
                   tint=lin(colour, 1.8 * (1 - t) ** 1.5))
        if warp > 0.02:
            w = self.warp
            length = 3.0 + 26.0 * warp
            mats = np.zeros((len(w), 4, 4))
            mats[:, 0, 0] = mats[:, 1, 1] = 0.045
            mats[:, 2, 2] = length
            mats[:, :3, 3] = w - np.array([0.0, 0.0, length / 2])
            mats[:, 3, 3] = 1.0
            tint = lin(tuple(a + (255 - a) * 0.6 for a in accent), 0.55 * warp)
            r.draw_instanced(art.cube, art.glow, mats, [tint] * len(w))

    def lights(self) -> list:
        from ...engine.renderer3d import PointLight

        return [PointLight(tuple(p), c, i * (t / total), 8.0) for p, c, i, t, total in self.flashes]

    def clear(self) -> None:
        self.sparks.clear()
        self.rings.clear()
        self.flashes.clear()
