"""A piece in the hand of whoever plays with a finger or a mouse.

A press that isn't on a button takes hold of the piece in hand, wherever on the screen it is: the finger never has to cover what it
moves. It goes to the side as the finger does, column by column, and down as far as it is pulled. A flick down drops it, one up puts it
aside, and a tap turns it. While one finger leads, another can tap.

Across and down are kept apart: a flick down is never quite straight, and must not push the piece into the next column on its way.

Nothing in here knows the rules, or draws anything. ``Hands.update`` says once a frame what the fingers want.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

TAP = 0.30                      # seconds that a tap takes at most
FAR = 0.60                      # of a column that a finger moves before the piece does (after that it is a whole one each time)
RECENT = 0.09                   # seconds by which one can tell which way a finger is going, and how fast
FLICK = 25.0                    # columns' widths a second from which on letting go is a flick,
THROW = 1.1                     # and how many of them it has to have gone that way
SLOW = 6.5                      # a finger slower than this isn't pulling any more


@dataclass
class Moves:
    """What the fingers want of the piece in this frame."""

    steps: int = 0                                      # columns, to the right if positive
    rows: int = 0                                       # and down
    turns: list = field(default_factory=list)           # 1: clockwise, -1: against it
    drop: bool = False
    began: float = 0.0                                  # how many seconds ago the flick for that began
    hold: bool = False
    at: tuple | None = None                             # where a finger has just said something

    def __bool__(self) -> bool:
        return bool(self.steps or self.rows or self.turns or self.drop or self.hold)


class Finger:
    """One press, from when it comes to when it goes."""

    def __init__(self, x: float, y: float):
        self.x0, self.y0, self.x, self.y = x, y, x, y
        self.age = 0.0
        self.far = 0.0                                  # how far it has ever been from where it began
        self.path = [(0.0, x, y)]                       # where it was in the last moments
        self.across = self.down = 0.0                   # what it has moved that the piece hasn't yet
        self.tired = False                              # its pull was for the piece before this one

    def move(self, x: float, y: float, dt: float) -> tuple[float, float]:
        """On to where it is now; how far that was."""
        self.age += dt
        dx, dy, self.x, self.y = x - self.x, y - self.y, x, y
        self.far = max(self.far, math.dist((x, y), (self.x0, self.y0)))
        self.path.append((self.age, x, y))
        while len(self.path) > 2 and self.path[1][0] <= self.age - RECENT:
            self.path.pop(0)
        return dx, dy

    def speed(self) -> tuple[float, float]:
        """Pixels a second over the last moments that it was seen. (Whoever stops before letting go is seen to stand still.)"""
        t, x, y = self.path[0]
        span = max(self.age - t, 1 / 240)
        return (self.x - x) / span, (self.y - y) / span


class Hands:
    def __init__(self) -> None:
        self.on: dict = {}                              # finger (or "mouse") -> Finger
        self.lead = None                                # the one that leads the piece

    def clear(self) -> None:
        self.on.clear()
        self.lead = None

    def fresh(self) -> None:
        """There is another piece now. Whoever leads goes on leading, but a pull was meant for the one before."""
        for f in self.on.values():
            f.down, f.tired = 0.0, True

    def update(self, dt: float, down: dict, started: dict, step: float, middle: float) -> Moves:
        """What the fingers in ``down`` want. ``started``: the ones that have just come, and are on no button. ``step``: how far a finger
        goes for a column, in pixels. Taps to the left of ``middle`` turn the other way; the mouse has a wheel for that."""
        out = Moves()
        for who, (x, y) in started.items():
            self.on[who] = Finger(x, y)
        for who in [w for w in self.on if w not in down]:
            self._let_go(who, self.on.pop(who), out, step, middle)
            if who == self.lead:
                self.lead = None
        for who, f in self.on.items():
            if who in started:
                continue
            dx, dy = f.move(*down[who], dt)
            if self.lead is None and f.far >= FAR * step:
                self.lead = who
                dx, dy = f.x - f.x0, f.y - f.y0         # (what it took to notice counts as well)
            if who == self.lead:
                self._follow(f, dx, dy, out, step)
        return out

    @staticmethod
    def _follow(f: Finger, dx: float, dy: float, out: Moves, step: float) -> None:
        vx, vy = f.speed()
        if abs(vy) > 1.2 * abs(vx):                     # up or down: what it drifts to the side meanwhile is an accident
            if f.tired:
                f.tired = vy > SLOW * step
            else:
                f.down = max((FAR - 1.0) * step, f.down + dy)       # (up again takes nothing back, and saves nothing up)
        else:
            f.across += dx
            f.tired = False
        while abs(f.across) >= FAR * step:
            way = 1 if f.across > 0 else -1
            out.steps += way
            f.across -= way * step
        while f.down >= FAR * step:
            out.rows += 1
            f.down -= step

    @staticmethod
    def _let_go(who, f: Finger, out: Moves, step: float, middle: float) -> None:
        if f.far < FAR * step:
            if f.age <= TAP:
                out.turns.append(-1 if who != "mouse" and f.x < middle else 1)
                out.at = f.x, f.y
            return
        vx, vy = f.speed()
        if abs(vy) < FLICK * step or abs(vy) < 1.2 * abs(vx) or abs(f.y - f.path[0][2]) < THROW * step:
            return
        if vy < 0:
            out.hold = True
        elif not f.tired:
            out.drop, out.began = True, f.age
        else:
            return
        out.at = f.x, f.y
