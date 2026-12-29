"""How Astro Drift's ships and rocks move, for the eye alone.

The game says where everything is; nothing here changes that, or makes anyone wait. ``Flight`` is the tug's weight: it leans
into a turn and swings back, its engine takes a moment to light and its nozzle one to cool, gas from its nose and its tail
turns it, and every shot knocks it back by a few centimetres. ``Sway`` is the same for saucers, whose lamps gather before they
fire. ``Fresh`` is what is left of a blow in the pieces of a rock: they spin, and their hearts are hot. ``Gaze`` is the camera,
which leans a little after your ship, so that you see how far below the field the world hangs.

With reduced motion nothing leans, spins or swings: things simply go where they go.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.tween import Wobble, clamp
from .field3d import METRE, place

TURN = 4.6                                           # radians a second the keys turn it (as the rules have it)
BANK, NOD = 0.55, 0.13                               # radians it leans over in such a turn, and lifts its nose under power
KICK, FLARE = 0.045, 0.06                            # metres a shot knocks it back, at most, and seconds the flash at its nose lasts
SHIVER = 2.6                                         # how hard a rock that only just missed shakes it (radians a second)
STREAK = 0.16                                        # seconds the tug takes to come out of nowhere, or to go there
CHARGE = 0.45                                        # seconds before a shot in which a saucer's lamps gather
HOT = 1.1                                            # seconds the heart of a new piece takes to cool down to half
TUMBLE = 1.9                                         # radians the blow turns a small piece, all in all; large ones less
LEAN = (0.30, 0.16)                                  # metres the camera leans after the ship, across and down,
SWING = (math.radians(2.6), math.radians(1.5))       # and how far round the field it goes with that: the field hardly moves, and what is far below goes by
OPENING = 1.7                                        # seconds it takes to come up to its place when a game begins, from low over the field and close to your ship,
HURRY = 5.0                                          # and how much faster it is once you have moved
LOW = (0.30, math.radians(27.0), -0.42)              # where it is at first: how far round, how much lower, how much nearer


def wrapped(angle: float) -> float:
    return (angle + math.pi) % math.tau - math.pi


class Flight:
    """The tug, as a thing with some weight."""

    def __init__(self):
        self.bank, self.nod = Wobble(190.0, 13.0), Wobble(150.0, 14.0)       # how far each is from where it belongs
        self.turning = 0.0                           # how fast it turns, -1 to 1 ...
        self.belongs = [0.0, 0.0]                    # ... and where its lean and its nose belong because of that
        self.back = 0.0                              # metres it is knocked back
        self.flare = 0.0                             # seconds left of the flash at its nose
        self.lit = 9.0                               # seconds since the engine was lit, or cut
        self.flame = 0.0                             # how much of a flame there is, 0 to 1
        self.heat = 0.0                              # and how hot that has made the nozzle
        self.braking = 0.0
        self.burning = False
        self.came = 9.0                              # seconds since it came out of nowhere
        self.last: float | None = None               # where it pointed

    # ---- moments
    def fired(self, calm: bool = False) -> None:
        if not calm:
            self.back = min(KICK, self.back + 0.7 * KICK)
        self.flare = FLARE

    def arrive(self) -> None:
        """It is somewhere else now: whatever it was doing there is over."""
        self.__init__()
        self.came = 0.0

    def shiver(self, k: float) -> None:
        self.bank.kick(SHIVER * k * (1.0 if self.bank.velocity >= 0 else -1.0))

    # ---- frame
    def update(self, game, dt: float, calm: bool = False) -> None:
        self.came += dt
        turn = 0.0 if self.last is None else wrapped(game.sang - self.last) / max(dt, 1e-3)
        self.last = game.sang
        self.turning += (clamp(turn / TURN, -1.5, 1.5) - self.turning) * min(1.0, dt * 14.0)
        if game.thrusting != self.burning:
            self.burning, self.lit = game.thrusting, 0.0
        self.lit += dt
        self.flame += ((1.0 if self.burning else 0.0) - self.flame) * min(1.0, dt * (26.0 if self.burning else 16.0))
        self.heat = clamp(self.heat + (0.9 * dt if self.burning else 0.0) - 0.55 * self.heat * dt)
        self.braking += ((1.0 if game.braking else 0.0) - self.braking) * min(1.0, dt * 18.0)
        want = [BANK * clamp(self.turning, -1.0, 1.0), NOD * self.flame]
        if calm:
            self.bank.still()
            self.nod.still()
            want = [0.0, 0.0]
        else:                                        # it is late where it belongs, and swings past it
            for w, now, was in ((self.bank, want[0], self.belongs[0]), (self.nod, want[1], self.belongs[1])):
                w.value = clamp(w.value - 0.6 * (now - was), -0.4, 0.4)
                w.update(dt)
        self.belongs = want
        self.back *= math.exp(-20.0 * dt)
        self.flare = max(0.0, self.flare - dt)

    @property
    def roll(self) -> float:
        return clamp(self.belongs[0] + self.bank.value, -0.75, 0.75)

    @property
    def lift(self) -> float:
        return clamp(self.belongs[1] + self.nod.value, -0.2, 0.3)

    def length(self, time: float, calm: bool = False) -> float:
        """How long the flame is, in metres: a gulp when it is lit, and then it never burns quite the same."""
        if calm:
            return 0.62 * self.flame
        gulp = 0.45 * math.exp(-7.0 * self.lit) if self.burning else 0.0
        return (0.62 + gulp + 0.12 * math.sin(time * 61) + 0.07 * math.sin(time * 97)) * self.flame

    def shape(self) -> float:
        """How much of it is there: it comes out of nowhere as a streak of light."""
        k = clamp(self.came / STREAK)
        return k * k * (3 - 2 * k)

    def jets(self) -> list:
        """The gas that turns it and slows it: (where on the hull, forwards and sideways, which way it blows, how hard), all in the
        ship's own terms: x forwards, y to the side the turn goes when it is positive."""
        out = []
        k = clamp((abs(self.turning) - 0.25) / 0.6)
        if k > 0.0:
            way = 1.0 if self.turning > 0 else -1.0
            out += [((0.36, -0.05 * way), (0.10, -way), k), ((-0.33, 0.30 * way), (-0.10, way), 0.8 * k)]
        if self.braking > 0.3:
            out += [((0.02, side * 0.22), (1.0, 0.25 * side), 0.9 * self.braking) for side in (-1.0, 1.0)]
        return out


class Sway:
    """Saucers, as things with some weight."""

    def __init__(self):
        self.known: dict = {}                        # id -> [saucer, how far it leans off its way, metres it is knocked back and where to, its last climb]

    def update(self, saucers, dt: float, calm: bool = False) -> None:
        known = {}
        for s in saucers:
            it = self.known.get(id(s))
            if it is None or it[0] is not s:
                it = [s, Wobble(60.0, 5.0), [0.0, 0.0], s.vy]
            if calm:
                it[1].still()
                it[2][0] = 0.0
            else:
                it[1].kick((s.vy - it[3]) * 0.012 * (1.0 if s.vx > 0 else -1.0))      # it is top-heavy: a change of course rocks it
                it[1].update(dt)
                it[2][0] *= math.exp(-9.0 * dt)
            it[3] = s.vy
            known[id(s)] = it
        self.known = known

    def fired(self, s, way: float, calm: bool = False) -> None:
        it = self.known.get(id(s))
        if it is not None and not calm:
            it[1].kick(0.9)
            it[2][:] = [0.10 if s.big else 0.07, way]

    def lean(self, s) -> float:
        it = self.known.get(id(s))
        return 0.0 if it is None else clamp(it[1].value, -0.45, 0.45)

    def pushed(self, s) -> tuple:
        """Metres it is knocked back just now, across and down the field."""
        it = self.known.get(id(s))
        if it is None:
            return 0.0, 0.0
        k, way = it[2]
        return -math.cos(way) * k, -math.sin(way) * k

    @staticmethod
    def gathers(s, seen: bool = True) -> float:
        """How far its lamps have gathered for the next shot, 0 to 1. Only where it can really fire."""
        from ...config import WIDTH

        if not seen or not 0 <= s.x + s.vx * max(0.0, s.shot_t) <= WIDTH:
            return 0.0
        k = clamp(1.0 - s.shot_t / CHARGE)
        return k * k


class Fresh:
    """What is left of a blow in the pieces of a rock."""

    def __init__(self):
        self.known: dict = {}                        # id -> [rock, seconds since it broke off, which way round it was sent]

    def clear(self) -> None:
        self.known = {}

    def born(self, rocks) -> None:
        for k, r in enumerate(rocks):
            self.known[id(r)] = [r, 0.0, 1.0 if k % 2 else -1.0]

    def update(self, rocks, dt: float) -> None:
        here = {id(r) for r in rocks}
        self.known = {k: v for k, v in self.known.items() if k in here}
        for it in self.known.values():
            it[1] += dt

    def heat(self, rocks) -> np.ndarray:
        """How much more than usual each heart glows, and how far each crust does with it."""
        out = np.zeros(len(rocks))
        for i, r in enumerate(rocks):
            it = self.known.get(id(r))
            if it is not None and it[0] is r:
                out[i] = 0.5 ** (it[1] / (0.5 * HOT))
        return out

    def turn(self, r, calm: bool = False) -> float:
        """Radians the blow has turned it so far, over what its own spin does. It never turns back."""
        it = self.known.get(id(r))
        if calm or it is None or it[0] is not r:
            return 0.0
        return it[2] * TUMBLE * (0.4 + 0.3 * r.size) * (1.0 - math.exp(-2.6 * it[1]))


class Gaze:
    """The camera."""

    def __init__(self):
        self.at = np.zeros(2)
        self.opening = 0.0                           # how much of its way up to its place is left, 1 to 0

    def open(self) -> None:
        """A game begins: the camera starts low over the field, close to your ship."""
        self.opening = 1.0

    def update(self, game, dt: float, calm: bool = False) -> tuple:
        """Metres it leans, across and down."""
        want = np.zeros(2)
        if not calm and game.alive:
            x, z = place(game.sx, game.sy)
            want = np.array((x / 16.0 * LEAN[0], z / 9.0 * LEAN[1])) + np.array((game.svx, game.svy)) / METRE * 0.006
        self.at = want if calm else self.at + (want - self.at) * (1.0 - math.exp(-1.3 * dt))
        self.opening = 0.0 if calm else max(0.0, self.opening - dt / OPENING * (HURRY if game.started else 1.0))
        return float(self.at[0]), float(self.at[1])

    def pose(self) -> tuple:
        """((how far round the field, how much further over), how much further away) it is just now."""
        k = self.opening
        k = k * k * (3 - 2 * k)
        return (self.at[0] / LEAN[0] * SWING[0] + k * LOW[0], self.at[1] / LEAN[1] * SWING[1] + k * LOW[1]), k * LOW[2]
