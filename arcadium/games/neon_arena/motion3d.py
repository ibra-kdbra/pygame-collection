"""How Neon Arena's glass and its lights move, for the eye alone.

The game says where everything is; nothing here changes that, or makes anyone wait. ``Flight`` is the ship's weight: it banks
into a turn and swings back, its flame points away from where the stick pushes it, and every shot knocks it back by a few
centimetres. ``Glass`` is what a hit does to a tube that holds, and the glow of one that didn't. ``Current`` is the yard's old
wiring: letters and work lamps strike before they burn, and whatever takes a lot of current makes the lights sag.

With reduced motion nothing flickers, rocks or recoils: lights fade up and down, and things simply go where they go.
"""

from __future__ import annotations

import math

from ...core.tween import Wobble, clamp

STICK = 14.0                                         # how fast the ship's speed follows the stick (as the rules have it)
FAST = 400.0                                         # and its full speed, in the game's pixels a second
BANK, NOD = 0.42, 0.22                               # radians it leans sideways and forwards at that speed
KICK = 0.035                                         # metres a shot knocks it back, at most
FLARE = 0.05                                         # seconds the flash at its nose lasts
ROCK, ROCKING = 0.42, 0.45                           # radians a hit rocks a tube, and for how long
GLOW = 0.14                                          # seconds the gas keeps the shape of a tube that is gone
SWELL = 0.10                                         # how far a new tube overshoots its size, before anything can touch it
STRUCK = 0.24                                        # seconds a starter tries before a letter burns
RELAYS = (0.12, 0.25, 0.38, 0.51, 0.64)              # when the work lamps come on, from left to right, and then the frame (``ne_on`` clicks along)
ORDER = (2, 0, 1, 3)                                 # which lamp of ``yard3d.LAMPS`` is which from left to right
SAGS = {"bomb": (0.75, 0.62), "lost": (0.9, 0.95)}   # how much of the yard's light a moment takes, and for how many seconds


def strike(t: float, calm: bool = False) -> float:
    """How bright a tube is ``t`` seconds after its current came on: two tries, and then it burns."""
    if t <= 0.0:
        return 0.0
    if calm:
        k = min(1.0, t / 0.5)
        return k * k * (3 - 2 * k)
    if t < STRUCK:
        return 0.65 if 0.03 <= t < 0.08 else 0.5 if 0.14 <= t < 0.19 else 0.06
    return 1.0 - 0.35 * math.exp(-(t - STRUCK) * 9.0)


def sag(t: float, depth: float, life: float) -> float:
    """What is left of the yard's light ``t`` seconds after something took ``depth`` of it: it drops, tries, and comes back."""
    if t >= life:
        return 1.0
    k = t / life
    back = clamp((k - 0.25) / 0.75)
    gone = depth * min(1.0, t / 0.04) * (1.0 - back * back * (3 - 2 * back))
    return 1.0 - gone * (1.0 if not 0.42 < k < 0.52 else 0.6)


def swollen(born: float) -> float:
    """How big a tube is that caught ``born`` seconds ago."""
    if born < 0.33:
        return min(1.0, 0.35 + born * 2.0)
    return 1.0 + SWELL * math.sin(math.pi * (born - 0.33) / 0.17) if born < 0.5 else 1.0


def dying(e, t: float) -> float:
    """How well a tube still burns that holds just one more hit (a gravity well: four)."""
    if e.mini or e.hp > (4 if e.kind == "h" else 1) or e.kind not in "snh":
        return 1.0
    return 0.62 if math.sin(t * 41.0 + e.a * 7.0) + math.sin(t * 27.0 + e.a * 3.0) > 1.15 else 1.0


class Flight:
    """The ship, as a thing with some weight."""

    def __init__(self):
        self.bank, self.nod = Wobble(260.0, 17.0), Wobble(260.0, 19.0)       # how far each is from where it belongs
        self.lean = [0.0, 0.0]                       # (forwards, sideways): where it belongs
        self.push = [0.0, 0.0]                       # where the stick pushes it, 0 to 1 each way
        self.back = 0.0                              # metres it is knocked back
        self.flare = 0.0                             # seconds left of the flash at its nose
        self.last: tuple | None = None

    def still(self) -> None:
        self.__init__()

    def fired(self, calm: bool = False) -> None:
        if not calm:
            self.back, self.flare = min(KICK, self.back + 0.6 * KICK), FLARE

    def update(self, game, dt: float, calm: bool = False) -> None:
        if not game.alive:
            self.still()
            return
        vx, vy = game.pvx, game.pvy
        lx, ly = self.last or (vx, vy)
        self.last = (vx, vy)
        # the rules let the speed run after the stick, so the way it changes tells where the stick is
        k = 1.0 / (STICK * dt) if dt > 1e-6 else 0.0
        want = [clamp((v + (v - w) * k) / FAST, -1.0, 1.0) for v, w in ((vx, lx), (vy, ly))]
        soft = min(1.0, dt * 16.0)
        self.push = [p + (w - p) * soft for p, w in zip(self.push, want, strict=True)]
        ca, sa = math.cos(game.aim), math.sin(game.aim)
        nod, bank = NOD * (vx * ca + vy * sa) / FAST, BANK * (-vx * sa + vy * ca) / FAST
        if calm:
            self.bank.still()
            self.nod.still()
        else:                                        # it is late where it belongs, and swings past it
            for w, now, was in ((self.nod, nod, self.lean[0]), (self.bank, bank, self.lean[1])):
                w.value = clamp(w.value - (now - was), -0.4, 0.4)
                w.update(dt)
        self.lean = [nod, bank]
        self.back *= math.exp(-22.0 * dt)
        self.flare = max(0.0, self.flare - dt)

    @property
    def tilt(self) -> float:
        return self.lean[0] + self.nod.value

    @property
    def roll(self) -> float:
        return clamp(self.lean[1] + self.bank.value, -0.75, 0.75)


class Glass:
    """What hits do to the tubes."""

    def __init__(self):
        self.hits: dict = {}                         # id of an enemy -> [the way the shot flew, seconds since]
        self.ghosts: list = []                       # [key, x, y, angle, seconds since it broke]

    def clear(self) -> None:
        self.hits, self.ghosts = {}, []

    def hit(self, e, way: float) -> None:
        self.hits[id(e)] = [way, 0.0]

    def broke(self, e, key: str) -> None:
        self.hits.pop(id(e), None)
        self.ghosts = [*self.ghosts[-23:], [key, e.x, e.y, e.ang, 0.0]]

    def update(self, dt: float) -> None:
        for h in self.hits.values():
            h[1] += dt
        self.hits = {k: h for k, h in self.hits.items() if h[1] < ROCKING}
        for g in self.ghosts:
            g[4] += dt
        self.ghosts = [g for g in self.ghosts if g[4] < GLOW]

    def rock(self, e) -> tuple:
        """How far a hit still tips it (forwards, sideways)."""
        h = self.hits.get(id(e))
        if h is None:
            return 0.0, 0.0
        k = ROCK * math.exp(-h[1] * 8.0) * math.cos(h[1] * 24.0) * (1.0 - h[1] / ROCKING)
        a = h[0] - e.ang
        return k * math.cos(a), k * math.sin(a)


class Current:
    """The yard's old wiring. ``lit`` is how bright each letter of the sign is, 0 to 1."""

    def __init__(self, n: int):
        self.lit = [1.0 if i < n else 0.0 for i in range(5)]
        self.since = [9.0] * 5                       # seconds since each letter's current came on
        self.rest = [0.0] * 5                        # what still glows from before that
        self.took: list | None = None                # [seconds since something took a lot of it, how much, for how long]

    def took_by(self, what: str) -> None:
        self.took = [0.0, *SAGS[what]]

    def letters(self, n: int, dt: float, calm: bool) -> list:
        """The first ``n`` letters have current; returns those that have just got it."""
        new = []
        for i, v in enumerate(self.lit):
            if i >= n:
                self.since[i], self.lit[i] = 0.0, v * math.exp(-5.0 * dt)
            elif v > 0.98:
                self.since[i], self.lit[i] = 9.0, 1.0
            else:
                if self.since[i] == 0.0:
                    new.append(i)
                    self.rest[i] = min(v, 0.9)
                self.since[i] += dt
                self.rest[i] *= math.exp(-5.0 * dt)
                self.lit[i] = max(strike(self.since[i], calm), self.rest[i])
        return new

    def left(self, dt: float, calm: bool) -> float:
        """How much of their light the sign, the lamps and the frame have just now."""
        if self.took is None:
            return 1.0
        self.took[0] += dt
        if self.took[0] >= self.took[2]:
            self.took = None
            return 1.0
        return 1.0 if calm else sag(*self.took)

    @staticmethod
    def lamps(power: float, since: float | None, calm: bool) -> list:
        """The four work lamps and the frame's tube (last). ``since``: seconds since the switch was thrown, or None."""
        if since is None or calm:
            return [power] * 5
        on = [strike(since - at) for at in RELAYS]
        return [*(on[ORDER.index(i)] for i in range(4)), on[4]]
