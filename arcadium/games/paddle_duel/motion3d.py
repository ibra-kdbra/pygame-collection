"""How everything at Paddle Duel's table moves, for the eye alone.

The game says where ball and paddles are; nothing here changes that, or makes anyone wait. ``Recoil`` is what a hit does to a
paddle: it is knocked back along its rod by a few millimetres, and turns a little when the ball meets it near an end; pushed fast,
it leans into its way. ``Manner``
is the body of whoever sits across: it comes along with his paddle a moment late, leans in as the ball comes to him, is pleased
with a point in his own way, sinks into itself when he loses one, and runs down when he has lost the match. ``Nap`` is the cat.
``Gaze`` is the camera, which keeps quite still as long as the ball is in play, because you aim with the pointer on the table.

With reduced motion nobody leans, nods, waves or blinks, and the camera never moves; eyes still follow the ball, as they must.
"""

from __future__ import annotations

import math
import random

import numpy as np

from ...core.tween import Wobble, approach, clamp, out_cubic
from . import art3d
from . import game as rules
from .cast3d import LEAN, Act, Doze

KNOCK, TURN = 0.62, 1.5                              # how hard a full hit pushes a paddle back (metres a second), and turns it (radians a second)
FAR, ROUND = 0.012, 0.05                             # how far that can ever be: metres, and radians
LEANT = 0.034                                        # radians a paddle leans while it is pushed as fast as a stick can
LATE = 0.05                                          # metres his body can be behind his paddle
READY = 0.085                                        # radians he leans in as the ball comes to him
CHEER_AFTER, SAG_AFTER, DOWN_AFTER = 0.45, 0.30, 0.30          # seconds after a point: when he shows that he is pleased, or sorry, or runs down (as ``game`` plays it)
CHEER, SAG, DOWN = 1.15, 1.25, 1.3                   # and how long each of these takes (he has run down before the results are shown)
GLAD = {"bellboy": "bell", "croupier": "chips", "maestro": "baton"}
OPENING = 1.5                                        # seconds the camera takes to come to the table when a match begins
GLANCE = (0.11, 1.035)                               # metres it leans after a lost ball, and how much closer it looks
FAREWELL = (0.09, 1.05)                              # and at the end, towards whoever has won


def smooth(k: float) -> float:
    k = clamp(k)
    return k * k * (3 - 2 * k)


# ---------------------------------------------------------------------------- the paddles
class Recoil:
    """A paddle on its rod."""

    def __init__(self):
        self.back, self.turn = Wobble(820.0, 30.0), Wobble(680.0, 27.0)
        self.lean = 0.0

    def hit(self, hard: float, off: float) -> None:
        self.back.kick(KNOCK * (0.35 + 0.65 * hard))
        self.turn.kick(TURN * off * (0.4 + 0.6 * hard))

    def update(self, dt: float, way: float = 0.0) -> None:
        """On by ``dt``. ``way``: how fast it is pushed, -1 (up) to 1 (down)."""
        self.back.update(dt)
        self.turn.update(dt)
        self.lean += (LEANT * clamp(way, -1.0, 1.0) - self.lean) * min(1.0, dt * 16.0)

    @property
    def pose(self) -> tuple:
        """How far back it is (metres), and how far round (radians)."""
        return clamp(self.back.value, -0.004, FAR), clamp(self.turn.value + self.lean, -ROUND, ROUND)


# ---------------------------------------------------------------------------- whoever sits across
class Manner:
    """Whoever sits across, as somebody with a spring in him."""

    def __init__(self, who: str | None, seed: int = 11):
        self.who = who
        self.rng = random.Random(seed)
        self.late = Wobble(130.0, 15.0)
        self.jolt = Wobble(170.0, 13.0)              # what a hit does to all of him
        self.was: float | None = None
        self.fore = self.sag = 0.0
        self.key = self.key_speed = 0.0
        self.hand, self.grip = 1, 1.0                # which hand has the rod, and how far that has got
        self.glad: float | None = None               # seconds since he had reason to be pleased (it takes him a moment)
        self.sad: float | None = None
        self.down: float | None = None               # seconds since he lost the match
        self.match = False                           # it was the whole match that he won
        self.blink, self.next_blink = 0.0, 2.0
        self.at = np.zeros(3)                        # where he looks

    # ---- moments
    def hit(self, side: int, hard: float) -> None:
        if side == 1:
            self.jolt.kick(-1.1 - 1.5 * hard)

    def point(self, scorer: int, over: bool) -> None:
        self.glad = self.sad = None
        if scorer == 1:
            self.glad, self.match = 0.0, over
        elif over:
            self.down = 0.0
        else:
            self.sad = 0.0
            self.jolt.kick(1.4)

    def begin(self) -> None:
        self.key_speed = 14.0                        # (somebody has just wound him up)

    # ---- frame
    @property
    def still(self) -> float:
        """How far he has run down (0-1)."""
        return 0.0 if self.down is None else smooth((self.down - DOWN_AFTER) / DOWN)

    def update(self, g, ball, dt: float, calm: bool = False) -> Act:
        """On by ``dt``: how he sits now. ``ball``: where it is, on the table or off it."""
        for name in ("glad", "sad", "down"):
            t = getattr(self, name)
            if t is not None:
                setattr(self, name, t + dt)
        still = self.still
        z = (g.paddle_y[1] - art3d.MIDDLE[1]) / art3d.PX
        if abs(z) > 0.05:                            # (in the middle he keeps the hand he has)
            self.hand = 1 if z > 0 else -1
        self.grip = approach(self.grip, 1.0 if self.hand > 0 else 0.0, dt / 0.17)
        if calm:                                     # (his lamps go out all the same when he has lost)
            self.late.still()
            self.jolt.still()
            self.was, self.fore = z, 0.0
            return Act(key=0.0, eyes=1.0 - 0.94 * still, grip=self.grip)
        if self.was is not None:
            self.late.value = clamp(self.late.value - 0.55 * LEAN * (z - self.was), -LATE, LATE)
        self.was = z
        self.late.update(dt)
        self.jolt.update(dt)
        playing = g.state == "play"
        coming = clamp(1.0 - (1240.0 - g.ball.x) / 900.0) if playing and g.ball.vx > 0 else 0.0
        self.fore += (READY * coming + 0.025 * g.pressure() * playing - self.fore) * min(1.0, dt * 7.0)
        hurry = 1.6 + 5.5 * min(1.0, abs(g.paddle_vy[1]) / 520.0) + 2.0 * g.pressure() * playing
        self.key_speed += (hurry * (1.0 - still) ** 2 - self.key_speed) * min(1.0, dt * 4.0)
        self.key += self.key_speed * dt
        # his eyes: two lamps that go out for a moment now and then
        self.next_blink -= dt
        self.blink = max(0.0, self.blink - dt)
        if self.next_blink <= 0.0:
            self.blink, self.next_blink = 0.11, self.rng.uniform(1.8, 5.0) * (0.35 if self.rng.random() < 0.2 else 1.0)
        out = Act(lag=clamp(self.late.value, -LATE, LATE), fore=self.fore + clamp(self.jolt.value * 0.05, -0.06, 0.06), key=self.key, grip=self.grip,
                  eyes=0.05 if self.blink > 0.0 else 1.0 + 0.5 * g.pressure() * playing)
        self._feelings(out, still)
        return out

    def _feelings(self, out: Act, still: float) -> None:
        if self.glad is not None:
            t = self.glad - (0.75 if self.match else CHEER_AFTER) + 0.24
            long = CHEER * (2.0 if self.match else 1.0)
            if 0.0 <= t < long:
                k = smooth(t / 0.2) * smooth((long - t) / 0.3)
                out.does, out.since, out.reach = GLAD.get(self.who, ""), t, k
                if self.match and self.who == "maestro":                    # three taps, and then he takes his hat off to himself
                    u = t - 0.80
                    out.reach *= smooth(-u / 0.2)
                    if u > 0.0:
                        out.does, out.since, out.reach = "hat", u, smooth(u / 0.2) * smooth((long - t) / 0.3)
                out.up = 0.014 * k * abs(math.sin(t * 9.0))
                out.tilt = 0.10 * k * math.sin(t * 9.0)
                out.look = (0.2, 1.1, 1.7) if self.match or self.who == "bellboy" else None          # (up at you, just to make sure you saw it)
        if self.sad is not None:
            t = self.sad - SAG_AFTER
            if 0.0 <= t < SAG:
                k = smooth(t / 0.16) * smooth((SAG - t) / 0.5)
                out.droop, out.up, out.tilt = 0.42 * k, -0.012 * k, 0.10 * k + 0.05 * math.exp(-5.0 * t) * math.sin(t * 40.0)
                out.eyes *= 1.0 - 0.55 * k
        if still > 0.0 or self.down is not None:
            shake = 0.02 * (1.0 - still) * math.sin((self.down or 0.0) * 23.0) * (still > 0.0)
            out.droop, out.fore, out.up = 0.62 * still + shake, out.fore * (1 - still) + 0.16 * still, -0.016 * still
            out.tilt = 0.16 * still
            out.eyes = (1.0 - 0.94 * still) * (0.75 + 0.25 * math.cos((self.down or 0.0) * 31.0) if 0.0 < still < 1.0 else 1.0)


# ---------------------------------------------------------------------------- the cat
class Nap:
    """The hotel's cat. It would rather sleep, but somebody keeps playing."""

    def __init__(self, seed: int = 23):
        self.rng = random.Random(seed)
        self.jump = Wobble(260.0, 17.0)
        self.tail = Wobble(16.0, 2.2)
        self.tip = Wobble(70.0, 5.0)
        self.lids, self.wide, self.up = 1.0, 0.0, 0.0
        self.blink, self.next_blink, self.next_flick = 0.0, 3.0, 1.0
        self.purr = 0.0                              # seconds left
        self.meow: float | None = None               # seconds until it says something, and then since
        self.quiet = 0.0                             # how long nothing has happened
        self.clock = 0.0
        self.eye = np.array((0.0, 0.0, 0.3))

    # ---- moments
    def hit(self, hard: float) -> None:
        self.quiet = 0.0
        if hard > 0.8 and self.rng.random() < 0.4:
            self.tip.kick(self.rng.choice((-1, 1)) * 4.0)

    def point(self) -> None:
        self.quiet = self.purr = 0.0
        self.jump.kick(0.42)
        self.tail.kick(self.rng.choice((-1, 1)) * 1.6)

    def near(self) -> None:
        """That was close: its ears have seen it."""
        self.quiet = 0.0
        self.tip.kick(self.rng.choice((-1, 1)) * 5.0)

    def says(self, after: float) -> None:
        self.meow = -after

    def purrs(self, seconds: float) -> None:
        self.purr = seconds

    # ---- frame
    def update(self, g, ball, visitor, dt: float, calm: bool = False) -> Doze:
        """On by ``dt``. ``visitor``: somebody who has just come by, if there is anyone (a place)."""
        playing = g.state == "play"
        tense = g.pressure() if playing else 0.0
        look = visitor if visitor is not None and tense < 0.4 else None
        if calm:
            return Doze()
        self.clock += dt
        self.quiet = 0.0 if playing or visitor is not None else self.quiet + dt
        self.purr = max(0.0, self.purr - dt)
        if self.meow is not None:
            self.meow += dt
            if self.meow > 0.72:
                self.meow = None
        self.jump.update(dt)
        self.next_flick -= dt
        if self.next_flick <= 0.0:
            self.next_flick = self.rng.uniform(0.7, 2.6) * (1.0 - 0.55 * tense) * (2.2 if self.purr > 0 else 1.0)
            self.tip.kick(self.rng.choice((-1, 1)) * self.rng.uniform(2.0, 5.0))
            self.tail.kick(self.rng.choice((-1, 1)) * self.rng.uniform(0.2, 0.9))
        self.tail.update(dt)
        self.tip.update(dt)
        self.next_blink -= dt
        self.blink = max(0.0, self.blink - dt)
        if self.next_blink <= 0.0:
            self.blink, self.next_blink = 0.16, self.rng.uniform(2.5, 7.0)
        asleep = self.purr > 0.0 or self.quiet > 7.0
        lids = 0.07 if asleep else 0.10 if self.blink > 0.0 else 1.0
        self.lids += (lids - self.lids) * min(1.0, dt * (5.0 if asleep else 26.0))
        self.wide += (clamp(tense + (0.8 if look is not None else 0.0)) - self.wide) * min(1.0, dt * 5.0)
        self.up += ((0.022 * max(tense, 0.6 * (look is not None)) - 0.020 * asleep) - self.up) * min(1.0, dt * 4.0)
        # its head comes round a little late
        want = np.asarray(look if look is not None else ball, float)
        self.eye = self.eye + (want - self.eye) * min(1.0, dt * (9.0 if look is None else 7.0))
        mouth = math.sin(math.pi * clamp(self.meow / 0.72)) ** 0.7 if self.meow is not None and self.meow > 0.0 else 0.0
        if mouth:
            self.lids = max(self.lids, 0.5)
        slow = 1.5 if asleep else 1.9 + 1.3 * tense
        return Doze(tuple(self.eye), clamp(self.lids, 0.05, 1.0), self.wide, clamp(self.tail.value, -0.35, 0.35), clamp(self.tip.value, -0.9, 0.9),
                    self.up + 0.012 * mouth, max(0.0, clamp(self.jump.value, 0.0, 0.03)), mouth, math.sin(self.clock * slow) * (1.5 if asleep else 1.0))


# ---------------------------------------------------------------------------- the camera
class Gaze:
    """Where you look from: how far the camera has leant (metres, across and up), and how much closer it looks."""

    def __init__(self):
        self.t = 0.0                                 # seconds since you came in
        self.lean, self.close = 0.0, 1.0
        self.want = (0.0, 1.0)
        self.over = False

    def goal(self, x: float) -> None:
        """A ball has gone over the edge at that end."""
        self.want = math.copysign(GLANCE[0], x), GLANCE[1]

    def won(self, side: int) -> None:
        self.want = (-1.0 if side == 0 else 1.0) * FAREWELL[0], FAREWELL[1]
        self.over = True

    def back(self) -> None:
        if not self.over:
            self.want = 0.0, 1.0

    def update(self, dt: float, playing: bool) -> None:
        self.t += dt
        if playing:                                  # not a millimetre while the ball is on its way
            self.t, self.lean, self.close = OPENING, 0.0, 1.0
            return
        rate = min(1.0, dt * (2.4 if self.over else 5.0 if self.want[0] else 7.5))
        self.lean += (self.want[0] - self.lean) * rate
        self.close += (self.want[1] - self.close) * rate
        if not self.want[0] and abs(self.lean) < 1e-4:
            self.lean, self.close = 0.0, 1.0

    @property
    def view(self) -> tuple:
        """((across, up), how much closer): what ``art3d.camera`` is given."""
        k = 1.0 - out_cubic(clamp(self.t / OPENING))
        return (self.lean, 0.42 * k), self.close * (1.0 - 0.13 * k)


# ---------------------------------------------------------------------------- all of it
class Motion:
    """Everybody at one table."""

    def __init__(self, who: str | None = None):
        self.pads = [Recoil(), Recoil()]
        self.man, self.cat, self.gaze = Manner(who), Nap(), Gaze()
        self.act, self.doze = Act(), Doze()
        self.cheer: float | None = None              # seconds since the match was won
        self.winner = 0

    # ---- moments
    def hit(self, side: int, hard: float, off: float = 0.0) -> None:
        self.pads[side].hit(hard, off * (1.0 if side == 0 else -1.0))
        self.man.hit(side, hard)
        self.cat.hit(hard)

    def goal(self, x: float, scorer: int) -> None:
        self.man.point(scorer, False)
        self.cat.point()
        self.gaze.goal(x - art3d.MIDDLE[0])

    def won(self, winner: int) -> None:
        self.cheer, self.winner = 0.0, winner
        self.man.point(winner, True)
        self.gaze.won(winner)

    # ---- frame
    def update(self, g, ball, visitor, dt: float, calm: bool = False) -> None:
        if self.cheer is not None:
            self.cheer += dt
        if calm:
            self.pads = [Recoil(), Recoil()]
            self.gaze = Gaze()
            self.gaze.t = OPENING
        else:
            for pad, vy, way in zip(self.pads, g.paddle_vy, (1.0, -1.0), strict=True):
                pad.update(dt, way * vy / rules.PLAYER_SPEED)
            self.gaze.update(dt, g.state == "play")
        self.act = self.man.update(g, ball, dt, calm)
        self.act.knock = self.pads[1].pose[0]
        self.doze = self.cat.update(g, ball, visitor, dt, calm)


def chase(i: int, since: float | None, calm: bool = False) -> float:
    """How bright the ``i``-th lamp of whoever has won is, ``since`` seconds after that: they run outwards, one after the other."""
    if since is None or calm:
        return 1.0
    return 0.55 + 1.9 * max(0.0, math.cos(since * 11.0 - i * 0.9)) ** 3
