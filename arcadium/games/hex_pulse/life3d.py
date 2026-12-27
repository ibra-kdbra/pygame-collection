"""The five places of Hex Pulse are alive: what hangs in their air, what answers a wall that lands, and what goes on far off.

Nothing here is part of the rules, and nothing bright comes near the craft: over the middle of the floor the air is almost
clear. All of it has chances of its own, never the game's.
"""

from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np

from ...engine import math3d as m3
from ...engine.fx3d import streak_matrices
from ...engine.material import srgb_to_linear
from .places import FLOOR

BOX = np.array((44.0, 11.0, 36.0))       # the air that is drawn; what leaves it on one side comes in on the other
CLOUD = 1 / 0.017                        # metres after which the picture on the clouds repeats


class Air(NamedTuple):
    many: int
    colour: tuple
    bright: float
    size: tuple                          # metres, from and to
    drift: tuple                         # metres a second
    spread: float                        # and how much each one differs from that
    long: float = 1.0                    # how many times as long as wide, along its way


AIR = {
    "lacquer": Air(40, (255, 90, 150), 1.6, (0.025, 0.05), (0.0, 0.25, 0.0), 0.15),
    "clockwork": Air(90, (255, 206, 140), 1.0, (0.025, 0.06), (0.12, 0.08, 0.05), 0.12),
    "ice": Air(340, (236, 244, 255), 1.5, (0.05, 0.12), (0.5, -1.3, 0.25), 0.35),
    "foundry": Air(230, (255, 120, 30), 7.0, (0.035, 0.08), (0.15, 1.9, 0.0), 0.7, 2.5),
    "above": Air(46, (255, 250, 240), 0.6, (0.02, 0.035), (9.0, 0.2, 3.0), 1.2, 34.0),
}


class Life:
    def __init__(self, seed: int = 0, density: float = 1.0):
        self.rng = np.random.default_rng(seed)
        self.density = density
        self.base = self.rng.uniform(0, 1, (400, 3)) * BOX
        self.vary = self.rng.normal(0, 1, (400, 3))
        self.big = self.rng.uniform(0, 1, 400)
        self.moved = np.zeros(3)                 # how far gusts have carried the air
        self.gust = np.zeros(3)
        self.t = 0.0
        self.wave, self.power = 9.0, 0.0         # seconds since light last ran outwards, and how strong it was
        self.blink = 0.0                         # a line of light that fails for a moment
        self.slip, self.slipping = 0.0, 0        # a wheel that jumps a tooth, and which
        self.crack = np.zeros((0, 3))
        self.crack_t = 9.0

    def beat(self, power: float) -> None:
        if power >= self.power * math.exp(-self.wave * 4):
            self.wave, self.power = 0.0, power

    def far(self, place: str, angle: float) -> None:
        """Something far off was heard at ``angle``: let it be seen there."""
        rng, out = self.rng, np.array((math.cos(angle), 0.0, math.sin(angle)))
        if place == "lacquer":
            self.blink = 1.0
        elif place == "clockwork":
            self.slip, self.slipping = 1.0, int(rng.integers(10))
        elif place == "ice":                     # a crack runs along the shore, never as far as the craft
            side = np.array((-out[2], 0.0, out[0]))
            n = 15
            along, deep = np.linspace(-4.6, 4.6, n), FLOOR - 1.3 + np.cumsum(rng.normal(0, 0.28, n))
            self.crack = out * np.clip(deep, 6.6, FLOOR - 0.3)[:, None] + side * along[:, None] + (0, 0.02, 0)
            self.crack_t = 0.0
        elif place == "above":
            self.gust = np.array((-out[0], 0.0, -out[2])) * 16.0

    def update(self, dt: float) -> None:
        self.t += dt
        self.wave += dt
        self.crack_t += dt
        self.moved += self.gust * dt
        self.gust *= math.exp(-dt * 1.1)
        self.blink = max(0.0, self.blink - dt * 1.4)
        self.slip *= math.exp(-dt * 7)

    def clear(self) -> None:
        self.gust[:] = 0.0
        self.blink = self.slip = 0.0
        self.crack_t = 9.0

    # ---- how bright and where things are just now
    def line(self, k: int) -> float:
        """How bright the ``k``-th line of light from the middle is: a wall that lands sends light up the steps."""
        x = 0.5 + 5.0 * self.power * math.exp(-((self.wave * 22 - 1.7 * k) / 2.4) ** 2)
        if self.blink > 0 and k == 3:
            x *= 0.1 if int(self.t * 23) % 3 else 1.0
        return x

    def glow(self) -> float:
        """And what glows as a whole: the melt, the lamps."""
        return 0.88 + 0.75 * self.power * math.exp(-self.wave * 5)

    def motes(self, place: str) -> tuple:
        """Matrices and colours of all that is in the air."""
        a = AIR[place]
        n = int(a.many * min(1.0, self.density))
        vel = np.array(a.drift) + self.vary[:n] * a.spread
        p = (self.base[:n] + vel * self.t + self.moved) % BOX
        edge = np.clip(np.minimum(p, BOX - p).min(1) / 1.2, 0, 1)
        p += (-BOX[0] / 2, -0.6, -BOX[2] / 2)
        sway = 0.25 * np.sin(self.t * (0.6 + self.big[:n]) + self.big[:n] * 40)
        p[:, 0] += sway
        clear = np.clip((np.hypot(p[:, 0], p[:, 2]) - 3.0) / 5.0, 0.12, 1.0)      # nothing in the way of the craft
        w = a.size[0] + (a.size[1] - a.size[0]) * self.big[:n]
        tint = np.ones((n, 4))
        flicker = 0.75 + 0.25 * np.sin(self.t * 9 + self.big[:n] * 60)
        tint[:, :3] = np.array([srgb_to_linear(c) for c in a.colour]) * (a.bright * edge * clear * flicker)[:, None]
        return streak_matrices(p, vel + self.gust, w * a.long, w, np.zeros(3)), tint

    def draw(self, r, art, place: str) -> None:
        ms, ts = self.motes(place)
        if len(ms):
            r.draw_instanced(art.mote, art.echo, ms, ts)
        if self.crack_t < 1.1 and len(self.crack):
            a, b = self.crack[:-1], self.crack[1:]
            reach = np.clip(self.crack_t * 60 - np.arange(len(a)), 0, 1)                      # it runs from one end to the other
            k = reach * (1 - self.crack_t / 1.1) ** 2
            tint = np.ones((len(a), 4))
            tint[:, :3] = np.array((0.55, 0.85, 1.0)) * (2.2 * k)[:, None]
            r.draw_instanced(art.box, art.echo, streak_matrices((a + b) / 2, b - a, np.linalg.norm(b - a, axis=1), np.full(len(a), 0.045), np.zeros(3)), tint)

    def shift(self, kind: str):
        """Clouds go by under the floor. Their picture repeats, so nobody sees where they begin again."""
        return m3.translate((self.t * 1.6 + self.moved[0] * 0.4) % CLOUD, 0, 0) if kind == "cloud" else np.eye(4)
