"""How heavy Tumble Block's block is, for the eye alone.

The game says where the block is and what it lies on; nothing here changes that, or makes anyone wait. ``Weight`` is how the
temple takes it: a floor gives by a hand's breadth at most, its neighbours a little less, all of them swing back, and whatever
stands on them goes along. ``Swing`` is what the block does with the speed it had: it rocks once on its leading edge, and the
two hearts in the amber are thrown about. ``Rewind`` shows a move that is taken back as the same roll the other way.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.tween import Wobble
from ...engine import math3d as m3
from . import temple3d as tp

FALL = {"drop": 1.7, "whole": 0.95, "cube": 0.5}         # metres a second that a landing hits a floor with
MOST = 0.06                                              # metres a floor may give, and never more
NEXT, CORNER = 0.34, 0.14                                # how much of it reaches the floor next to it, and the one at its corner
LOAD, SAG = 0.007, 0.018                                 # how far a floor stays down under the block, and baked clay under half of it
PRESS = 0.016                                            # how far a plate goes in
ROCK, ROCKS = 0.035, 0.32                                # radians the block rocks, and for how long
NUDGE, NUDGES = 0.06, 0.2                                # metres one cube pushes at the other (there is as much air between them), and seconds
THROW = 0.17                                             # how much of the block's speed its hearts keep when it stops
LOOSE = 0.12                                             # metres they may get from their places
BACK = 0.15                                              # seconds a move takes to go back


class Weight:
    """How the floors of one level give under what comes down on them."""

    def __init__(self, board):
        self.board = board
        n = len(board.order)
        self.give = Wobble(560.0, 20.0, np.zeros(n))      # how far down each floor is, beyond where it belongs
        self.load = np.zeros(n)                           # and where it would come to rest
        self.pressed: dict = {}                           # plate -> how far it is in (0-1)
        away = np.abs(board.places[:, None, ::2] - board.places[None, :, ::2])
        steps = np.rint(away[..., 0] + away[..., 1])
        self.reach = np.where(steps == 0, 1.0, np.where(steps == 1, NEXT, np.where((steps == 2) & (away.max(axis=2) < 1.5), CORNER, 0.0)))

    def still(self) -> None:
        self.give.still()
        self.load[:] = 0.0
        self.pressed = {}

    def land(self, cells, speed: float) -> None:
        """Something comes down on ``cells``; a floor further off feels less of it."""
        rows = [self.board.where[c] for c in cells if c in self.board.where]
        if rows:
            self.give.kick(speed * self.reach[rows].max(axis=0))

    def arrive(self, group: int) -> None:
        """A bridge has come up faster than it can stop."""
        mine = self.board.group == group
        if mine.any():
            self.give.kick(-0.6 * np.where(mine, 1.0, 0.25 * self.reach[mine].max(axis=0)))

    def update(self, dt: float, on=(), brittle=(), plates=()) -> None:
        """``on``: the floors with something on them, ``brittle``: those of them made of clay, ``plates``: those that are plates."""
        want = np.zeros(len(self.load))
        for c in on:
            if c in self.board.where:
                want[self.board.where[c]] = SAG if c in brittle else LOAD
        self.load += (want - self.load) * min(1.0, dt * 14.0)
        self.give.update(dt)
        self.give.value = np.clip(self.give.value, -0.5 * MOST, MOST)
        for c in {*self.pressed, *plates}:                # in at once, and slowly out again
            k = self.pressed.get(c, 0.0)
            self.pressed[c] = min(1.0, k + dt / 0.05) if c in plates else k - dt / 0.22
        self.pressed = {c: k for c, k in self.pressed.items() if k > 0.0}

    @property
    def low(self) -> np.ndarray:
        """How far down every floor is because of all that."""
        return self.give.value + self.load

    def ride(self, cells, k: float = 1.0) -> np.ndarray:
        """The matrix that takes what stands on ``cells`` down with its floors, and tilts it if one is lower than the other.
        ``k``: how much of that (it is less the further it has rolled off them)."""
        rows = [self.board.where[c] for c in cells if c in self.board.where]
        m = m3.identity()
        if not rows or k <= 0.0:
            return m
        low = self.low[rows] * k
        m[1, 3] = -low.mean()
        if len(rows) == 2:                                # two metres of block, a metre between the middles of its floors
            a, b = self.board.places[rows]
            way, mid = (b - a)[[0, 2]], ((a + b) / 2)[[0, 2]]
            lean = -(low[1] - low[0]) * way / max(float(way @ way), 1e-6)
            m[1, 0], m[1, 2] = lean
            m[1, 3] -= float(lean @ mid)
        return m


class Swing:
    """What is left of the speed of one thing, the block or a cube, once it has come down."""

    def __init__(self, hearts: int):
        self.hearts = [Wobble(230.0, 9.0, np.zeros(3)) for _ in range(hearts)]
        self.was: list = [None] * hearts                  # where each heart was, and how fast it went
        self.age, self.edge, self.axis = 9.0, np.zeros(3), np.zeros(3)
        self.pushed, self.way = 9.0, np.zeros(3)

    def still(self) -> None:
        for h in self.hearts:
            h.still()
        self.was = [None] * len(self.hearts)
        self.age = self.pushed = 9.0

    def land(self, edge, way) -> None:
        """It has come down going ``way`` (x, 0, z); ``edge``: a point of the edge that it went over to."""
        self.age, self.edge, self.axis = 0.0, np.asarray(edge, float), np.cross((0.0, 1.0, 0.0), way)

    def push(self, way) -> None:
        """It pushes at something that won't move."""
        self.pushed, self.way = 0.0, np.asarray(way, float)

    def update(self, dt: float) -> None:
        self.age += dt
        self.pushed += dt

    def matrix(self) -> np.ndarray:
        m = m3.identity()
        if self.pushed < NUDGES:                          # there with a run, and back
            k = self.pushed / NUDGES
            m = m3.translate(*(self.way * NUDGE * math.sin(math.pi * k ** 0.6)))
        if self.age < ROCKS:
            a = ROCK * math.exp(-self.age * 15.0) * abs(math.sin(self.age * math.tau / ROCKS)) * (1.0 - self.age / ROCKS)
            m = m @ m3.translate(*self.edge) @ m3.rotate_axis(self.axis, a) @ m3.translate(*-self.edge)
        return m

    def throw(self, spots, dt: float) -> list:
        """How far each heart is from its place. ``spots``: where those places are now."""
        out = []
        for i, (h, at) in enumerate(zip(self.hearts, spots, strict=True)):
            at = np.asarray(at, float)
            if dt > 1e-5:
                was = self.was[i]
                fast = np.zeros(3) if was is None else (at - was[0]) / dt
                if was is not None and np.abs(at - was[0]).max() < 1.2:       # (it was put somewhere else, not moved)
                    h.kick((was[1] - fast) * THROW)
                else:
                    fast = np.zeros(3)
                self.was[i] = at, fast
                h.update(dt)
                far = float(np.linalg.norm(h.value))
                if far > LOOSE:                           # it is up against the glass
                    h.value, h.velocity = h.value * (LOOSE / far), h.velocity * 0.4
            out.append(h.value.copy())
        return out


class Rewind:
    """A roll, backwards: from where something was to where it was before that."""

    def __init__(self, a, b):
        """``a``, ``b``: the matrices of the two. ``ok`` says whether one is a quarter of a turn from the other, as a roll is."""
        self.a, self.b, self.t = np.asarray(a, np.float64), np.asarray(b, np.float64), 0.0
        turn = self.b[:3, :3] @ self.a[:3, :3].T
        self.axis = 0.5 * np.array((turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]))
        self.ok = abs(np.trace(turn) - 1.0) < 1e-3 and abs(self.axis[1]) < 1e-3
        way = self.b[:3, 3] - self.a[:3, 3]
        self.edge = (self.a[:3, 3] + self.b[:3, 3]) / 2 + np.cross(self.axis, way) / 2       # what it turns round

    def update(self, dt: float) -> bool:
        """Whether it is still on its way."""
        self.t += dt
        return self.t < BACK

    def matrix(self) -> np.ndarray:
        k = min(1.0, self.t / BACK)
        k = 1.0 - (1.0 - k) ** 2                          # it leaves as fast as it came down
        return m3.translate(*self.edge) @ m3.rotate_axis(self.axis, k * math.pi / 2) @ m3.translate(*-self.edge) @ self.a


def leading_edge(places, way) -> np.ndarray:
    """A point of the edge that something lying on the floors at ``places`` went over to, going ``way``."""
    p, way = np.asarray(places, float), np.asarray(way, float)
    return p[int(np.argmax(p @ way))] * (1, 0, 1) + way * tp.HALF


def wave(places, at, age: float, speed: float = 9.0, wide: float = 1.6) -> np.ndarray:
    """How much of a ring of light that runs out from ``at`` is on each of ``places`` (0-1)."""
    far = np.hypot(places[:, 0] - at[0], places[:, 2] - at[2])
    k = np.clip(1.0 - np.abs(far - speed * age) / wide, 0.0, 1.0)
    return k * k * (3.0 - 2.0 * k) * np.exp(-0.09 * speed * max(age, 0.0))
