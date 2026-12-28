"""How things move that have a weight: a lantern on its crook, a body that gives way, and the eye that watches.

The lantern is a real pendulum with two ways to swing, and whatever moves the crook drives it: a step, a turn, a blow you deal
and one you take. Its light comes from the flame, so the shadows in the room sway with it. ``Give`` is a body that is pushed or
pressed and comes back. ``Eye`` leans a little to where you are going, and towards the Warden and the Eater; it draws back when
you come to a new floor; and a blow moves it the way it went.

None of this changes where the game says anybody stands. With reduced motion all of it is still. Lengths are in metres, angles
in radians, and what the eye does is in tiles.
"""

from __future__ import annotations

import math

import numpy as np

from ...core.tween import Wobble, clamp, damp

LENGTH = 0.26                   # from the crook down to the lantern's weight
PULL = 9.81 / LENGTH
DRAG = 0.10 * 2.0 * math.sqrt(PULL)
LIMIT = 0.70                    # its ring goes no further than this
CARRIES = 0.06                  # how much of the crook's own speed gets into the swing (all of it would leave the lantern behind)
JUMP = 2.5                      # metres in one frame that nobody walks: you are somewhere else now
CLOSE = 0.80                    # how near the eye is when you come to a floor
LEAD, DRAWN = 0.55, 0.75        # the most it looks ahead of you, and the most it is drawn to a boss
WIDER = 0.07                    # and it takes this much more in, then


class Lantern:
    """It hangs. ``swing`` is how far its foot is off straight down, towards +x and +z of the world."""

    def __init__(self):
        self.swing, self.speed = np.zeros(2), np.zeros(2)
        self.creak = 0.0                                    # how hard its ring has just turned over (0: it hasn't)
        self._rest = 0.0
        self._tip = self._went = None                       # where the crook's end was, and how fast it went

    def still(self) -> None:
        self.swing[:] = self.speed[:] = 0.0
        self.creak, self._tip = 0.0, None

    def jolt(self, x: float, z: float) -> None:
        """Somebody knocks against it."""
        self.speed += (x, z)

    def update(self, dt: float, tip) -> None:
        """``tip`` is where the crook ends now."""
        if dt <= 0.0:
            return
        tip = np.array([tip[0], tip[2]], np.float64)
        if self._tip is None or np.abs(tip - self._tip).max() > JUMP:
            self._tip, self._went = tip, np.zeros(2)
        went = (tip - self._tip) / dt
        self.speed -= (went - self._went) * CARRIES / LENGTH
        self._tip, self._went = tip, went
        before = self.speed.copy()
        steps = max(1, int(dt * 240 + 0.999))
        h = dt / steps
        for _ in range(steps):
            self.speed += (-PULL * np.sin(self.swing) - DRAG * self.speed) * h
            self.swing += self.speed * h
            far = math.hypot(*self.swing)
            if far > LIMIT:                                 # the ring knocks against the hook
                self.swing *= LIMIT / far
                self.speed *= -0.25
        self._rest, self.creak = max(0.0, self._rest - dt), 0.0
        turned = max((abs(float(a)) for a, was, now in zip(self.swing, before, self.speed, strict=True) if was * now < 0.0), default=0.0)
        if turned > 0.22 and self._rest <= 0.0:
            self.creak, self._rest = clamp(turned / 0.6), 1.1

    def hang(self, yaw: float) -> tuple:
        """The swing as somebody holds it who is turned by ``yaw``: along their own +z and +x."""
        x, z = self.swing
        s, c = math.sin(yaw), math.cos(yaw)
        return float(x * s + z * c), float(x * c - z * s)


class Give:
    """A body that gives way: along the floor (metres), and downwards (a share of its height)."""

    __slots__ = ("x", "z", "down", "vx", "vz", "vdown")
    STIFF, DAMP = 190.0, 17.0

    def __init__(self):
        self.still()

    def still(self) -> None:
        self.x = self.z = self.down = self.vx = self.vz = self.vdown = 0.0

    def push(self, dx: float, dz: float, k: float) -> None:
        """Along the floor, ``k`` metres a second."""
        far = math.hypot(dx, dz)
        if far > 0.0:
            self.vx += dx / far * k
            self.vz += dz / far * k

    def press(self, k: float) -> None:
        self.vdown += k

    @property
    def resting(self) -> bool:
        return not (self.x or self.z or self.down or self.vx or self.vz or self.vdown)

    def update(self, dt: float) -> None:
        if self.resting:
            return
        steps = max(1, int(dt * 240 + 0.999))
        h = dt / steps
        for _ in range(steps):
            self.vx += (-self.STIFF * self.x - self.DAMP * self.vx) * h
            self.vz += (-self.STIFF * self.z - self.DAMP * self.vz) * h
            self.vdown += (-self.STIFF * self.down - self.DAMP * self.vdown) * h
            self.x += self.vx * h
            self.z += self.vz * h
            self.down += self.vdown * h
        if max(map(abs, (self.x, self.z, self.down))) < 1e-4 and max(map(abs, (self.vx, self.vz, self.vdown))) < 1e-3:
            self.still()

    def shape(self) -> tuple:
        """How wide and how high it is now, of what it was: what goes down goes out to the sides."""
        d = max(-0.35, min(0.35, self.down))
        return 1.0 + 0.5 * d, 1.0 - d


class Eye:
    """Where the picture is taken from, besides where you stand: all of it is added to the camera, and pointing goes by the
    camera, so a tile is always under the pointer where you see it."""

    def __init__(self):
        self.kick, self.punch = Wobble(230.0, 21.0, np.zeros(2)), Wobble(130.0, 15.0)
        self.lead, self.drawn = np.zeros(2), np.zeros(2)
        self.wider = 0.0

    def still(self) -> None:
        self.kick.still()
        self.punch.still()
        self.lead[:] = self.drawn[:] = 0.0
        self.wider = 0.0

    def hit(self, dx: float, dy: float, k: float) -> None:
        """Something moves it ``k`` tiles a second that way."""
        far = math.hypot(dx, dy)
        if far > 0.0:
            self.kick.kick(np.array([dx, dy]) / far * k)

    def update(self, dt: float, pace, boss, pointing: bool) -> None:
        """``pace``: how fast you go, in tiles a second. ``boss``: from you to one that is awake, or None. For somebody who is
        ``pointing`` at the floor it neither looks ahead nor is drawn away: the floor has to hold still under the pointer."""
        boss = None if pointing else boss
        lead = np.zeros(2) if pointing else np.clip(np.asarray(pace, np.float64) / 9.0, -1.0, 1.0) * LEAD
        far = 0.0 if boss is None else math.hypot(*boss)
        to = np.zeros(2) if boss is None or far < 1e-6 else np.asarray(boss, np.float64) / far * min(DRAWN, 0.2 * far)
        for own, want, rate in ((self.lead, lead, 4.0), (self.drawn, to, 1.6)):
            own += (want - own) * (1.0 - math.exp(-rate * dt))
        self.wider = damp(self.wider, 0.0 if boss is None else 1.0, 1.6, dt)
        self.kick.update(dt)
        self.punch.update(dt)

    @property
    def off(self) -> tuple:
        x, y = self.lead + self.drawn + np.clip(self.kick.value, -0.6, 0.6)
        return float(x), float(y)

    def width(self, opened: float) -> float:
        """How much it takes in, of what it usually would. ``opened`` is how far the lantern has come on (0 to 1)."""
        return (CLOSE + (1.0 - CLOSE) * opened) * (1.0 + WIDER * self.wider) * (1.0 - max(-0.12, min(0.12, float(self.punch.value))))
