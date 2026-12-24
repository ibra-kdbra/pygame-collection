"""How the explorer moves: the weight of a walk, an arm that gives a little, and a lantern that hangs from its bail.

The lantern is a real pendulum with two ways to swing. Whatever moves the hand drives it: setting off and stopping,
turning, each footfall, a wall. Its light comes from the flame, so the shadows in the halls sway with it.

None of this changes where the game says the explorer stands; it only moves the eye by a centimetre or three. Angles are
in radians and lengths in metres.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.tween import Wobble, clamp
from .stone3d import CELL

LENGTH = 0.25                   # from the grip down to the lantern's weight
PULL = 9.81 / LENGTH
DRAG = 0.11 * 2.0 * math.sqrt(PULL)
LIMIT = 0.62                    # a bail goes no further than this
WALKS, TURNS = 0.06, 0.10       # how much of the hand's own speed gets into the swing (all of it would throw the lantern about)
REACH = 0.86                    # the hand, ahead of the eye: a turn carries it sideways
BOB, SIDE = 0.036, 0.013        # how far the head goes up and down with each step, and over the foot it stands on


class Motion:
    """The explorer's body and the lantern in their hand."""

    def __init__(self):
        self.swing = self.sway = 0.0                        # the lantern: how far ahead of straight down, and to the right
        self.v_swing = self.v_sway = 0.0
        self.pace = 0.0                                     # 0 standing, 1 at full speed
        self.arm = Wobble(95.0, 12.0, np.zeros(3))          # the hand off its place: right, up, back
        self.sink = Wobble(115.0, 12.0)                     # the body, up or down
        self.knock = Wobble(150.0, 15.0, np.zeros(2))       # and pushed out of the way: ahead, right
        self.shaken = 0.0
        self.creak = 0.0                                    # how hard the bail has just turned over (0: it hasn't)
        self._rest = 0.0
        self._was: tuple | None = None                      # the way it looked, and the speed ahead and to the right

    def still(self) -> None:
        """Everything hangs straight (reduced motion, or a new place to stand)."""
        self.swing = self.sway = self.v_swing = self.v_sway = self.creak = self.shaken = 0.0
        for w in (self.arm, self.sink, self.knock):
            w.still()
        self._was = None

    # ------------------------------------------------------------------ what happens to it
    def step(self, side: int, speed: float) -> None:
        """A foot comes down (0 the right one, 1 the left)."""
        self.v_sway += (0.34 if side == 0 else -0.34) * speed
        self.v_swing -= 0.26 * speed
        self.arm.kick(np.array([0.0, -0.13 * speed, 0.0]))

    def bump(self, speed: float, ahead: float, right: float) -> None:
        """Into a wall that was ``ahead`` and to the ``right``: the body stops short, the lantern doesn't."""
        self.knock.kick(np.array([-ahead, -right]) * 0.5 * speed)
        self.sink.kick(-0.12 * speed)
        self.v_swing += 2.2 * speed * ahead
        self.v_sway += 2.2 * speed * right
        self.arm.kick(np.array([0.0, -0.05, 0.3 * ahead]) * speed)

    def lift(self, k: float = 1.0) -> None:
        """The lantern goes up to meet a crystal."""
        self.arm.kick(np.array([-0.1, 0.62, -0.2]) * k)

    def catch(self, k: float = 1.0) -> None:
        """And the crystal goes in."""
        self.v_swing += 1.3 * k
        self.v_sway += 0.5 * k
        self.arm.kick(np.array([0.05, -0.36, 0.12]) * k)

    def land(self) -> None:
        """Out of the light and on to the stones."""
        self.sink.kick(-0.6)
        self.v_swing += 1.5
        self.arm.kick(np.array([0.0, -0.4, 0.0]))

    def shake(self, k: float) -> None:
        """How hard the lantern is being shaken (0 to 1), to get one more flame out of it."""
        self.shaken = k

    # ------------------------------------------------------------------ frame
    def update(self, dt: float, ang: float, ahead: float, right: float) -> None:
        """``ang`` is the way the explorer looks and ``ahead``, ``right`` how fast they go, in cells a second."""
        if dt <= 0.0:
            return
        pace = min(1.0, math.hypot(ahead / 3.0, right / 2.4))
        self.pace += (pace - self.pace) * min(1.0, dt * 9.0)
        if self._was is None:
            self._was = (ang, 0.0, ahead, right)
        ang0, spin0, ahead0, right0 = self._was
        spin = max(-16.0, min(16.0, ((ang - ang0 + math.pi) % math.tau - math.pi) / dt))
        self._was = (ang, spin, ahead, right)
        self.v_swing += (-(ahead - ahead0) * CELL * WALKS + (spin - spin0) * 0.47 * TURNS) / LENGTH
        self.v_sway += (-(right - right0) * CELL * WALKS - (spin - spin0) * REACH * TURNS) / LENGTH
        self.arm.kick(np.array([-0.05 * (spin - spin0), 0.0, 0.012 * abs(spin - spin0)]))
        steps = max(1, int(dt * 240 + 0.999))
        h = dt / steps
        out = spin * spin * REACH * 0.06 / LENGTH                    # turning throws it outwards
        before = self.v_swing, self.v_sway
        for _ in range(steps):
            self.v_swing += (out - PULL * math.sin(self.swing) - DRAG * self.v_swing) * h
            self.v_sway += (-PULL * math.sin(self.sway) - DRAG * self.v_sway) * h
            self.swing += self.v_swing * h
            self.sway += self.v_sway * h
            far = math.hypot(self.swing, self.sway)
            if far > LIMIT:                                          # the bail knocks against its stops
                k = LIMIT / far
                self.swing, self.sway, self.v_swing, self.v_sway = self.swing * k, self.sway * k, self.v_swing * -0.25, self.v_sway * -0.25
        self._rest = max(0.0, self._rest - dt)
        turned = max((abs(a) for a, was, now in ((self.swing, before[0], self.v_swing), (self.sway, before[1], self.v_sway)) if was * now < 0.0), default=0.0)
        self.creak = 0.0
        if turned > 0.2 and self._rest <= 0.0:
            self.creak, self._rest = clamp(turned / 0.5), 0.9
        for w in (self.arm, self.sink, self.knock):
            w.update(dt)

    # ------------------------------------------------------------------ what comes of it
    def eye(self, phase: float, t: float) -> tuple:
        """How far the eye is off its place: ahead, right and up. ``phase`` is the walk's (a foot lands every pi)."""
        ahead, right = self.knock.value
        up = BOB * (math.sin(phase) ** 2 - 0.5) * self.pace + 0.004 * math.sin(t * 1.5) * (1.0 - self.pace)
        return float(ahead), float(right) - SIDE * math.cos(phase) * self.pace, up + float(self.sink.value)

    def hand(self, t: float) -> tuple:
        """How far the hand is off its place: right, up and back. It breathes."""
        right, up, back = np.clip(self.arm.value, -0.09, 0.09)
        k = self.shaken
        return float(right) + 0.02 * k * math.sin(t * 39.0), float(up) + 0.005 * math.sin(t * 1.5 - 0.6) + 0.01 * k * math.sin(t * 31.0), float(back)

    def hang(self, t: float) -> tuple:
        """How the lantern hangs: ``swing`` and ``sway``, and how fast each is changing."""
        k = 0.2 * self.shaken
        return self.swing, self.sway - k * math.sin(t * 39.0 - 0.8), self.v_swing, self.v_sway - 39.0 * k * math.cos(t * 39.0 - 0.8)
