"""What the eye is given on top of the rules: floors that give under a landing, and plates that spring. Numbers only."""

from __future__ import annotations

import math

SETTLE = 0.45                   # seconds a floor takes to come to rest after something came down on it
DROPPED, STOOD, LAID, BRIDGED = 0.06, 0.045, 0.024, 0.07      # metres it gives: dropped on, stood on, lain on, a bridge arriving
PLATE = 0.024                   # how far down a plate with something on it goes


def give(age: float, depth: float) -> float:
    """How far down a floor is, ``age`` seconds after something came down on it: ``depth`` at most, then a small way back up."""
    if not 0.0 <= age < SETTLE:
        return 0.0
    return depth / 0.57 * math.exp(-9.0 * age) * math.sin(22.0 * age) * (1.0 - age / SETTLE) ** 0.25


class Spring:
    """A plate: it goes past where it is going and comes back."""

    def __init__(self, at: float = 0.0):
        self.at, self.speed = at, 0.0

    def update(self, to: float, dt: float) -> float:
        steps = max(1, math.ceil(dt * 120))                         # small steps, so that a slow frame can't blow it up
        h = dt / steps
        for _ in range(steps):
            self.speed += (700.0 * (to - self.at) - 20.0 * self.speed) * h
            self.at += self.speed * h
        return self.at
