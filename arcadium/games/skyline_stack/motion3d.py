"""How a floor hangs in the air, and what the tower does when it comes down.

A slab leans into its swing like anything that is carried by fans: most at either end, where it is turned round, and not
at all over the middle, which is where you let go. The tower takes every floor on its shoulders: the storeys under it give
and come back, and those further down hardly notice. When a floor is plugged in, its lights go out for a moment and
catch.

None of this changes where the game says anything is. The camera never moves for any of it, since it is what you aim with.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.tween import Wobble, clamp
from ...engine import math3d as m3
from . import rules

TILT = 0.034                    # how far a slab leans at either end of its swing, in radians (two degrees)
BANK = 0.3                      # and how far its lifters do besides
GIVE = 0.075                    # the most the top of the tower gives, in units
WAKE = 0.6                      # seconds until the lights of a new floor are steady
BLOW = {"street": 0.35, "rooftops": 0.7, "clouds": 0.8, "high": 1.5, "space": 0.0}      # how hard the wind blows at each height


def lean(off: float, omega: float, most: float = TILT) -> float:
    """How far a slab leans, in radians, ``off`` from the middle of its swing (-1 to 1): the harder it is turned round, the more."""
    return most * clamp(off, -1.0, 1.0) * (0.4 + 0.6 * min(1.0, omega / rules.omega(999)))


def tipped(axis: int, angle: float) -> np.ndarray:
    """What leans back towards the middle by ``angle``, on its way along one of the game's axes (which is z the other way round)."""
    return m3.rotate_z(angle) if axis == 0 else m3.rotate_x(angle)


def woken(t: float) -> float:
    """How bright the rooms of a floor are, ``t`` seconds after it landed: out, on, out again, on for good."""
    if t >= WAKE:
        return 1.0
    if t < 0.06:
        return 1.0 - t / 0.06 * 0.85
    if t < 0.2:
        return 0.15
    if t < 0.28:
        return 0.8
    if t < 0.36:
        return 0.3
    return 0.3 + 0.7 * min(1.0, (t - 0.36) / 0.2)


def dying(age: float) -> float:
    """And those of a piece that was cut off, ``age`` seconds ago: nothing feeds them any more."""
    return 1.0 if age < 0.1 else 0.45 if age < 0.18 else 0.85 if age < 0.26 else max(0.06, 0.7 - (age - 0.26) * 1.6)


class Sway:
    """The tower on its springs, and the wind."""

    def __init__(self):
        self.give = Wobble(540.0, 16.0)                     # how far the roof is down (less than nothing)
        self.puff = Wobble(90.0, 6.0, np.zeros(2))          # what a landing blows through the bushes
        self.gust = 0.0                                     # seconds that a gust still blows

    def still(self) -> None:
        self.give.still()
        self.puff.still()
        self.gust = 0.0

    def land(self, k: float) -> None:
        """A floor came down, ``k`` (0 to 1) as heavy as one can be."""
        self.give.kick(-(0.7 + 1.7 * k))
        self.puff.kick(np.array([6.0, -4.5]) * (0.4 + 0.6 * k))

    def blow(self, seconds: float = 2.6) -> None:
        """A gust, which was heard."""
        self.gust = seconds

    def update(self, dt: float, calm: bool = False) -> None:
        if calm:
            self.still()
            return
        self.give.update(dt)
        self.puff.update(dt)
        self.gust = max(0.0, self.gust - dt)

    def at(self, level: float, foot: float, top: float) -> float:
        """How far the storeys' edge number ``level`` is out of its place: all of it at the ``top``, nothing at the ``foot``."""
        if level <= foot or top <= foot:
            return 0.0
        return clamp(float(self.give.value), -GIVE, GIVE) * min(1.0, (level - foot) / (top - foot)) ** 1.5

    def wind(self, climb: float) -> tuple:
        """Which way it blows and how hard, this far up."""
        a, b, t = rules.between(climb)
        k = BLOW[a] * (1 - t) + BLOW[b] * t
        k *= 1.0 + 0.9 * math.sin(math.pi * min(1.0, self.gust / 2.6)) if self.gust > 0.0 else 1.0
        return 0.86 * k, 0.5 * k

    def lean(self) -> tuple:
        x, z = np.clip(self.puff.value, -1.0, 1.0)
        return float(x), float(z)
