"""What moves on Word Rescue's pages by itself: trees that sway, a ship that rides at her moorings, a fire that flickers,
and the small things in the air: butterflies, gulls, embers, a falling star.

``stir`` moves a layer of card, ``flicker`` its lights, and ``Life`` keeps what flies. All of it is decoration: it has its
own random numbers, holds still with reduced motion, and thins out with the Particles setting.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from . import art3d

GULL, ORANGE, BLUE, LEMON, BEE = (252, 250, 244), (255, 138, 54), (120, 196, 255), (255, 222, 96), (255, 196, 40)


class Wobble:
    """Something on a spring: it swings past its rest and settles. The value may be a number or an array."""

    __slots__ = ("value", "velocity", "stiffness", "damping")

    def __init__(self, stiffness: float, damping: float, value=0.0):
        self.value, self.velocity = value, value * 0.0
        self.stiffness, self.damping = stiffness, damping

    def kick(self, v) -> None:
        self.velocity = self.velocity + v

    def update(self, dt: float):
        steps = max(1, int(dt * 240 + 0.999))
        h = dt / steps
        for _ in range(steps):
            self.velocity = self.velocity + (-self.stiffness * self.value - self.damping * self.velocity) * h
            self.value = self.value + self.velocity * h
        return self.value

    def still(self) -> None:
        self.value, self.velocity = self.value * 0.0, self.velocity * 0.0


# ---------------------------------------------------------------------------- the cards
def _lean(k: float) -> np.ndarray:
    """Bent sideways like grass: the foot stays, the top goes."""
    m = m3.identity()
    m[0, 1] = k
    return m


def _rock(x: float, y: float, a: float, dx: float = 0.0, dy: float = 0.0) -> np.ndarray:
    return m3.translate(x + dx, y + dy, 0.0) @ m3.rotate_z(a) @ m3.translate(-x, -y, 0.0)


# place -> layer -> its movement at time t
MOVES = {
    "Animals": {"trees": lambda t: _lean(0.010 * math.sin(t * 0.8)), "reeds": lambda t: _lean(0.075 * math.sin(t * 1.3) + 0.03 * math.sin(t * 3.1)),
                "herd": lambda t: _lean(0.006 * math.sin(t * 0.6 + 1.0)),
                "birds": lambda t: m3.translate(0.16 * math.sin(t * 0.23), 0.05 * math.sin(t * 1.1), 0.0)},
    "Space": {"planets": lambda t: m3.translate(0.02 * math.sin(t * 0.31), 0.03 * math.sin(t * 0.47), 0.0)},
    "Food": {"sky": lambda t: m3.translate(0.03 * math.sin(t * 0.3), 0.02 * math.sin(t * 0.5), 0.0),
             "cones": lambda t: _lean(0.012 * math.sin(t * 1.1))},
    "Nature": {"clouds": lambda t: m3.translate(0.14 * math.sin(t * 0.17), 0.0, 0.0), "wood": lambda t: _lean(0.014 * math.sin(t * 0.9)),
               "falls": lambda t: _lean(0.006 * math.sin(t * 0.9 + 0.8)), "mushrooms": lambda t: _lean(0.02 * math.sin(t * 1.2))},
    "Home": {"cat": lambda t: m3.scale(1.0 + 0.008 * math.sin(t * 1.7), 1.0 + 0.022 * math.sin(t * 1.7), 1.0)},
    "Travel": {"clouds": lambda t: m3.translate(0.12 * math.sin(t * 0.15), 0.0, 0.0),
               "isles": lambda t: m3.translate(0.04 * math.sin(t * 0.7 + 2.0), 0.0, 0.0),
               "ship": lambda t: _rock(-1.35, 0.4, 0.028 * math.sin(t * 0.9), 0.05 * math.sin(t * 0.55), 0.022 * math.sin(t * 1.8))},
}


def stir(place: str, layer: str, t: float, jolt: float = 0.0):
    """How a layer has moved at time ``t`` (None when it hasn't). ``jolt`` (0..1) makes the whole page quiver: something
    has just burst on it, or fallen into the net."""
    move = MOVES[place].get(layer)
    m = None if move is None else move(t)
    if jolt > 0.004:
        shiver = m3.rotate_x(0.05 * jolt * math.sin(t * 34.0 + 1.7 * sum(map(ord, layer))))
        m = shiver if m is None else shiver @ m
    return m


def flicker(place: str, t: float) -> list[float]:
    """How bright each of a page's lights is just now, about 1; the first also tells the cards that shine."""
    if place == "Home":
        fire = 1.0 + 0.11 * math.sin(t * 11.0) + 0.08 * math.sin(t * 17.3 + 1.0) + 0.06 * math.sin(t * 28.7)
        return [fire, 1.0]
    if place == "Travel":                                      # the lighthouse turns: once round in five seconds
        return [0.55 + 1.5 * max(0.0, math.cos(t * math.tau / 5.0)) ** 5]
    if place == "Food":
        return [1.0 + 0.08 * math.sin(t * 9.0) + 0.06 * math.sin(t * 14.7)]
    if place == "Space":
        return [1.0 + 0.14 * math.sin(t * 2.1)]
    return [1.0]


# ---------------------------------------------------------------------------- the air
# what flies on a page: (kind, colour, size, middle x, y, z, how far across, up, how fast, flaps a second, where it starts)
FLIERS = {
    "Animals": (("butterfly", ORANGE, 0.19, 1.4, 1.35, 0.5, 0.36, 0.4, 0.62, 4.5, 0.0),),
    "Space": (),
    "Food": (("bee", BEE, 0.125, 1.35, 1.6, 0.5, 0.42, 0.7, 1.25, 23.0, 2.0),),
    "Nature": (("butterfly", LEMON, 0.18, 1.35, 1.15, 0.5, 0.36, 0.4, 0.66, 5.0, 0.0), ("butterfly", BLUE, 0.15, -1.05, 2.15, -0.5, 0.26, 0.4, 0.55, 5.5, 4.0)),
    "Home": (),
    "Travel": (("gull", GULL, 0.24, 0.55, 3.95, -1.75, 0.95, 0.2, 0.3, 1.5, 1.0), ("gull", GULL, 0.17, 0.75, 3.55, -1.8, 0.75, 0.16, 0.36, 1.8, 5.0)),
}


def _at(x: float, y: float, z: float) -> tuple:
    """A point of the page in the world."""
    return art3d.BOOK[0] + x, art3d.BOOK[1] + y, z


def flight(f, t: float, startled: float = 0.0):
    """Where a flier is on its page at time ``t``, how it banks, and how far its wings are up."""
    _kind, _colour, _size, x, y, z, across, up, speed, flaps, start = f
    u = t * speed + start
    px = x + across * (math.sin(u) + 0.3 * math.sin(2.7 * u + 1.0)) / 1.3
    py = y + up * (math.sin(1.31 * u + 0.6) + 0.25 * math.sin(3.9 * u)) / 1.25 + 0.5 * startled
    vx = across * speed * (math.cos(u) + 0.81 * math.cos(2.7 * u + 1.0)) / 1.3
    flap = math.sin(t * flaps * math.tau)
    if _kind == "gull":                                        # a few strokes, then a glide
        flap *= 0.5 + 0.5 * math.tanh(3.0 * math.sin(u * 3.0))
    return (px, py + 0.012 * flap * (flaps > 3), z), max(-0.6, min(0.6, -1.6 * vx)), flap


# specks in the air: how many a second, where (x, y and z on the page, from and to), how they drift, for how long, how
# big, their colour and strength
MOTES = {
    "Animals": (5.0, (-2.0, 2.0), (0.2, 2.2), (-1.4, 0.5), (0.12, 0.1), 2.6, 0.03, (255, 214, 140), 2.4),
    "Space": (5.0, (-2.0, 2.0), (1.6, 4.9), (-2.05, -2.0), (0.0, 0.0), 1.1, 0.045, (206, 226, 255), 1.6),
    "Food": (3.0, (-2.0, 2.0), (0.4, 2.6), (-1.2, 0.5), (0.08, 0.05), 2.8, 0.028, (255, 250, 220), 2.0),
    "Nature": (4.5, (-2.0, 2.0), (0.2, 2.4), (-1.0, 0.5), (0.1, 0.07), 2.8, 0.03, (240, 255, 180), 2.2),
    "Home": (9.0, (1.15, 1.65), (0.35, 0.55), (-1.45, -1.35), (0.05, 0.55), 1.3, 0.02, (255, 150, 50), 3.4),        # embers
    "Travel": (7.0, (-2.0, 1.0), (0.12, 0.7), (-1.25, -1.15), (0.0, 0.0), 0.5, 0.04, (255, 252, 230), 2.4),         # the sun on the waves
}
SPRAY = 6.5                                                    # breaths of mist a second at the waterfall's foot


class Life:
    """What is in the air over the page the book is open at."""

    def __init__(self, fx, seed: int = 43):
        self.fx = fx
        self.rng = np.random.default_rng(seed)
        self.owed = self.damp = 0.0                            # motes and spray due, in fractions
        self.star = 3.0                                        # seconds to the next falling star

    def update(self, place: str, dt: float) -> None:
        """Let go of the motes, embers and spray that are due."""
        fx, rng = self.fx, self.rng
        rate, xs, ys, zs, (dx, dy), life, size, colour, k = MOTES[place]
        self.owed += dt * rate * fx.density
        while self.owed >= 1.0:
            self.owed -= 1.0
            fx.mote(_at(rng.uniform(*xs), rng.uniform(*ys), rng.uniform(*zs)), (dx * rng.uniform(-1.0, 1.6), dy * rng.uniform(0.5, 1.5), 0.0),
                    life, size, colour, k)
        if place == "Nature":
            self.damp += dt * SPRAY * fx.density
            while self.damp >= 1.0:
                self.damp -= 1.0
                fx.mist(_at(0.8 + rng.uniform(-0.25, 0.25), 0.05, -1.32), 0.07, (232, 246, 252), 0.34)
        elif place == "Space":
            self.star -= dt
            if self.star <= 0.0:
                self.star = rng.uniform(4.0, 9.0)
                x, y = rng.uniform(-1.9, 0.2), rng.uniform(4.2, 4.9)
                fx.dart(_at(x, y, -2.0), _at(x + 1.5, y - 0.9, -2.0), (226, 238, 255), 0.5, 0.05)

    @staticmethod
    def draw(r, bits, place: str, t: float, here: float, startled: float = 0.0) -> None:
        """The fliers; ``here`` (0..1) lets them grow as the page opens."""
        if here <= 0.02:
            return
        x0, y0 = art3d.BOOK
        for f in FLIERS[place]:
            kind, colour, size = f[:3]
            (x, y, z), bank, flap = flight(f, t, startled)
            m = m3.translate(x0 + x, y0 + y, z) @ m3.rotate_z(bank) @ m3.scale(size * here)
            wing, tint = (bits.plume if kind == "gull" else bits.wing), bits.tint(colour)
            m = m @ m3.rotate_x(-0.35 if kind != "gull" else 0.5)
            a = {"gull": 0.15 + 0.5 * flap, "butterfly": 0.55 + 0.65 * flap, "bee": 0.5 * flap}[kind]
            raise_ = m3.rotate_z if kind == "gull" else lambda b: m3.rotate_y(-b)
            wings = [m @ raise_(a), m @ raise_(-a) @ m3.rotate_y(math.pi)]        # the other one is the same card turned over
            r.draw_instanced(wing, bits.card_stock, wings, [bits.tint((250, 250, 255)) if kind == "bee" else tint] * 2)
            r.draw(bits.trunk, bits.card_stock, m @ (m3.scale(3.2, 1.3, 3.2) if kind == "bee" else m3.scale(1.0) if kind == "butterfly" else
                                                     m3.rotate_z(math.pi / 2) @ m3.scale(1.6, 1.1, 1.6)),
                   tint=tint if kind != "butterfly" else bits.tint((70, 48, 44)))
