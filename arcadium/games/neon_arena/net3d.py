"""Neon Arena's grid in 3D: a net of wires stretched over the yard, which gives and springs back.

Every knot hangs on springs: to its neighbours, so that a blow runs through the net as a wave, and to its place, so that it
comes to rest again. What the rules tell today's flat grid (``grid.WarpGrid``) is told to this one in the same words: ``ring``
for a shock wave, ``bump`` for a small one and ``well`` for whatever pulls or pushes this frame. A gravity well pulls a funnel
into it, and turns it. Only the picture depends on the net, never the game.

One metre is 40 of the game's pixels, a square of the grid. The net lies at height 0, x runs to the right and z towards the
player, with the arena's middle at 0, 0.
"""

from __future__ import annotations

import math

import numpy as np

ARENA = (40.0, 90.0, 1200.0, 600.0)                  # the game's own field, in its pixels
METRE = 40.0
W, D = ARENA[2] / METRE, ARENA[3] / METRE            # 30 x 15 metres
FINE = 4                                             # knots to a metre: there is a wire on every fourth
STEP = 1 / 120                                       # seconds the springs are worked out for at a time
SPEED = 15.0                                         # metres a second that a wave runs
HOLD = 95.0                                          # how hard a knot is drawn back to its place
DAMP = 5.5
RING_LIFE = 0.9                                      # as in the classic grid
FUNNEL = 1.15                                        # how deep a gravity well pulls the net down, in metres
SWIRL = 1.5                                          # and how far it turns it, in radians


def place(x, y) -> tuple:
    """The game's pixels as metres in the yard: (x, z)."""
    return (x - ARENA[0]) / METRE - W / 2, (y - ARENA[1]) / METRE - D / 2


def back(x, z) -> tuple:
    """And the other way round."""
    return (x + W / 2) * METRE + ARENA[0], (z + D / 2) * METRE + ARENA[1]


class Net:
    """The springs. ``points`` (rows x columns x 3) and ``heat`` (0 to 1) are what is drawn."""

    def __init__(self):
        self.cols, self.rows = int(W * FINE) + 1, int(D * FINE) + 1
        x, z = np.linspace(-W / 2, W / 2, self.cols), np.linspace(-D / 2, D / 2, self.rows)
        self.home = np.zeros((self.rows, self.cols, 3), np.float32)
        self.home[..., 0], self.home[..., 2] = x[None, :], z[:, None]
        self.off = np.zeros_like(self.home)          # how far each knot is from its place
        self.vel = np.zeros_like(self.home)
        self.pull = np.zeros_like(self.home)         # where the wells would have it
        self.rings: list[list] = []                  # x, z, age, strength, speed, width
        self.wells: list[tuple] = []
        self.spare = 0.0
        # the rim is tied to the frame: knots near it give less
        edge = np.minimum(np.minimum(x + W / 2, W / 2 - x)[None, :], np.minimum(z + D / 2, D / 2 - z)[:, None])
        self.free = np.clip(edge / 0.9, 0.0, 1.0)[..., None].astype(np.float32)

    # ---------------------------------------------------------------- what the rules say, in the game's pixels
    def ring(self, x, y, strength=26.0, speed=520.0, width=70.0) -> None:
        """A shock wave: a front that runs outwards and fades."""
        if len(self.rings) < 24:
            self.rings.append([*place(x, y), 0.0, strength / METRE, speed / METRE, width / METRE])

    def bump(self, x, y, strength=10.0) -> None:
        self.ring(x, y, strength, 300.0, 40.0)

    def well(self, x, y, strength, radius) -> None:
        """For this frame only: below 0 it pulls a funnel into the net, above 0 it presses a dent."""
        if len(self.wells) < 14:
            self.wells.append((*place(x, y), strength / METRE, radius / METRE))

    # ---------------------------------------------------------------- motion
    def _window(self, x, z, reach) -> tuple:
        i0, i1 = int((x - reach + W / 2) * FINE), int((x + reach + W / 2) * FINE) + 2
        j0, j1 = int((z - reach + D / 2) * FINE), int((z + reach + D / 2) * FINE) + 2
        return slice(max(j0, 0), max(min(j1, self.rows), 0)), slice(max(i0, 0), max(min(i1, self.cols), 0))

    def _draw_in(self) -> None:
        """Where every knot would hang if the wells stood still."""
        self.pull[:] = 0.0
        for x, z, strength, radius in self.wells:
            at = self._window(x, z, radius * 1.6)
            home = self.home[at]
            dx, dz = home[..., 0] - x, home[..., 2] - z
            r2 = dx * dx + dz * dz
            if strength > 0:                         # the ship rides in a shallow dent
                self.pull[at][..., 1] -= strength * 0.9 * np.exp(-r2 / (radius * radius * 0.16))
                continue
            deep = -strength / 0.85                  # 1 for the game's own wells
            r = np.sqrt(r2) + 1e-6
            fade = np.clip(1.0 - r / (radius * 1.6), 0.0, 1.0) ** 2
            down = fade * deep / (1.0 + (r / 0.95) ** 2)
            near = 1.0 - np.minimum(0.62 * deep * np.exp(-((r / 1.7) ** 2)), 0.95)          # drawn in towards the middle
            turn = SWIRL * deep * fade * np.exp(-r / 1.5)
            ca, sa = np.cos(turn), np.sin(turn)
            self.pull[at][..., 0] += (dx * ca - dz * sa) * near - dx
            self.pull[at][..., 2] += (dx * sa + dz * ca) * near - dz
            self.pull[at][..., 1] -= FUNNEL * 1.7 * down
        self.pull *= self.free

    def _push(self, dt: float) -> None:
        for ring in self.rings:
            x, z, age, strength, speed, width = ring
            r0 = speed * age
            at = self._window(x, z, r0 + width * 2)
            home = self.home[at]
            if not home.size:
                continue
            dx, dz = home[..., 0] - x, home[..., 2] - z
            r = np.sqrt(dx * dx + dz * dz) + 1e-3
            fade = max(0.0, 1.0 - age / RING_LIFE) ** 2
            k = np.exp(-((r - r0) / width) ** 2) * strength * fade * 46.0 * dt
            self.vel[at][..., 0] += dx / r * k
            self.vel[at][..., 2] += dz / r * k
            self.vel[at][..., 1] += k * 1.5          # the front lifts the net as it passes

    def _spring(self, dt: float) -> None:
        off = self.off
        c2 = (SPEED * FINE) ** 2
        force = (self.pull - off) * HOLD
        force[1:-1, 1:-1] += c2 * (off[1:-1, 2:] + off[1:-1, :-2] + off[2:, 1:-1] + off[:-2, 1:-1] - 4 * off[1:-1, 1:-1]
                                   - (self.pull[1:-1, 2:] + self.pull[1:-1, :-2] + self.pull[2:, 1:-1] + self.pull[:-2, 1:-1]
                                      - 4 * self.pull[1:-1, 1:-1]))
        self.vel += force * dt
        self.vel *= math.exp(-DAMP * dt) * self.free
        off += self.vel * dt
        np.clip(off, -2.2, 2.2, out=off)

    def update(self, dt: float) -> None:
        """Move on by ``dt``; the wells told since the last time hold for it."""
        self._draw_in()
        self.wells = []
        self.spare = min(self.spare + dt, 0.05)
        while self.spare >= STEP:
            self.spare -= STEP
            for ring in self.rings:
                ring[2] += STEP
            self.rings = [r for r in self.rings if r[2] < RING_LIFE]
            self._push(STEP)
            self._spring(STEP)

    @property
    def points(self) -> np.ndarray:
        return self.home + self.off

    @property
    def heat(self) -> np.ndarray:
        """How brightly each knot glows: with how far it is from its place, and how fast it moves."""
        off, vel = self.off, self.vel
        far = np.sqrt((off * off).sum(axis=2))
        fast = np.sqrt((vel * vel).sum(axis=2))
        return np.clip(far * 0.55 + fast * 0.07, 0.0, 1.0)

    def draw(self, *_args, **_kw) -> None:
        """The classic window draws its grid itself; this one is drawn by the scene."""
