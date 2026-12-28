"""What comes at the craft in Hex Pulse, and when: five places, each with a rule of its own, on one steady beat.

Time runs in steps, sixteenths of a bar. A wall has a step on which it lands, so it always lands on the beat; where it is
until then follows from how far off that step still is. Nothing here knows about pictures, sounds or keys.
"""

from __future__ import annotations

import math

from ...core.tween import clamp, lerp
from .render import ORBIT, SECTOR

PLACES = ("lacquer", "clockwork", "ice", "foundry", "above")
NAMES = ("Lacquer Hall", "Clockwork", "Under the Ice", "Foundry", "Above the Clouds")
HINTS = ("One gap at a time.", "Every ring turns one side before it lands.", "Thin ice breaks, but it slows you down.",
         "Long walls. Stay in the lane.", "The way out is on the other side.")
BAR = 16                    # steps
LENGTH = 8 * BAR            # a place lasts eight bars
LEAD = 12                   # steps before the first wall of a place lands: time to look round
OUT = 8                     # no wall lands in the last steps: the fall into the next place
TOUCH = 4                   # and this many steps into a place the craft comes down on its floor
CLICK = 8                   # a ring of the clockwork turns this many steps before it lands, always on a beat
THICK = 34.0                # an ordinary wall, in the game's units
TIGHT, WIDE = (1.6, 1.0), (2.1, 1.5)    # time between walls, as a multiple of the least: when a phrase presses and when not, early and late
LATE = (80.0, 170.0, 300.0) # seconds: from the first on there is less and less room to breathe, by the second none; by the third no time to look
WELCOME = 1.3               # and how much more than that the first walls of a run leave
REACT = (0.13, 0.05)        # seconds of that least for seeing the next wall, until LATE begins and when it is over
NOSE = 6.0                  # a wall that lands is this far off the middle of the craft

# per mode: beats a minute, how fast walls come (units a second), steering (radians a second), how hard it begins
MODES = {
    "Normal": dict(bpm=116.0, speed=250.0, omega=5.6, diff=0.0),
    "Hard": dict(bpm=126.0, speed=290.0, omega=6.1, diff=0.28),
    "Hyper": dict(bpm=138.0, speed=335.0, omega=6.6, diff=0.5),
}


def circ(a: int, b: int) -> int:
    """How many sides apart two sides are."""
    d = abs(a - b) % 6
    return min(d, 6 - d)


class Row:
    """One wall: the step it lands on, how many steps it goes on for, and which sides are open.

    ``mask`` has a bit for every side that is closed when it lands, thin ice (``thin``) included. ``click`` is how many
    sides it still turns on its way in. ``a`` and ``th`` are its inner distance and thickness just now."""

    __slots__ = ("T", "D", "mask", "thin", "click", "a", "th", "rated", "cleared", "landed", "broken")

    def __init__(self, T: int, opens, D: float = 0.0, thin=(), click: int = 0):
        self.T, self.D, self.click = T, D, click
        self.mask = 63 & ~sum(1 << s for s in opens)
        self.thin = sum(1 << s for s in thin)
        self.a, self.th = 1e9, THICK
        self.rated = self.cleared = self.landed = False
        self.broken = 0

    def move(self, now: float, pace: float) -> None:
        """``pace``: units a step."""
        self.a = ORBIT + NOSE + (self.T - now) * pace
        self.th = THICK + self.D * pace

    def twist(self, now: float) -> float:
        """How far the wall is still turned from where it lands, in radians."""
        if not self.click:
            return 0.0
        k = clamp(now - (self.T - CLICK))
        return -self.click * SECTOR * (1 - k) ** 3


class Track:
    """Lays the walls of a run. Everything follows from ``dice``, the mode and the place it starts in."""

    def __init__(self, dice, mode: str = "Normal", first: int = 0):
        self.dice, self.cfg = dice, MODES.get(mode, MODES["Normal"])
        self.first = first
        self.level = 0
        self.end = 0
        self.seconds = 0.0             # of the run, when this place began
        self.last = {dice.randrange(6)}
        self.next_place()

    # ------------------------------------------------------------------ the places
    def next_place(self) -> None:
        if self.level:
            self.seconds += LENGTH * self.step
        self.level += 1
        self.start, self.end = self.end, self.end + LENGTH
        self.place = (self.first + self.level - 1) % len(PLACES)
        n = min(self.level - 1, 10)
        self.step = 15.0 / (self.cfg["bpm"] + 2.0 * n)        # seconds
        self.speed = self.cfg["speed"] * (1.0 + 0.045 * n)
        self.pace = self.speed * self.step
        self.free = self.start + LEAD                         # the first step the next wall may land on
        self.queue: list = []
        self.press = 0.0                                      # 0 to 1: how closely the walls of this phrase follow each other
        self.way = self.dice.choice((-1, 1))                  # which way the clockwork turns
        self.full, self.first_wall = False, True

    def diff(self, T: float) -> float:
        """0 (gentle) to 1.2 (brutal) at step ``T``. The harder modes ease in over the first seconds as well."""
        t = self.seconds + (T - self.start) * self.step
        return clamp(self.cfg["diff"] * clamp(0.3 + t / 14.0) + t / 95.0, 0.0, 1.2)

    # ------------------------------------------------------------------ is there time?
    def slack(self, d: float) -> float:
        """How many times the least it takes a phrase leaves between its walls. The first walls of a run wait for somebody new;
        later some phrases press and others let the player breathe, and more and more of them press."""
        tight, wide = lerp(TIGHT[0], TIGHT[1], clamp(d / 0.8)), lerp(WIDE[0], WIDE[1], clamp(d / 1.2))
        wide = lerp(wide, tight, clamp((self.seconds - LATE[0]) / (LATE[1] - LATE[0])))
        return lerp(wide, tight, self.press) + WELCOME * clamp(1 - d / 0.2)

    def need(self, prev: set, nxt: set, d: float) -> float:
        """Steps from the back of a wall open at ``prev`` to the front of one open at ``nxt``, for the longest way round."""
        worst = max(min(circ(p, q) for q in nxt) for p in prev)
        travel = worst * SECTOR + 0.16 if worst else 0.1
        return (lerp(REACT[0], REACT[1], clamp((self.seconds - LATE[0]) / (LATE[2] - LATE[0]))) + travel / self.cfg["omega"]) * self.slack(d) / self.step

    # ------------------------------------------------------------------ walls
    def fill(self, now: float, ahead: float) -> list:
        """The walls to add so that all that land within ``ahead`` steps are there."""
        out = []
        while not self.full and self.free < now + ahead:
            fresh = not self.queue
            d = self.diff(self.free)
            if fresh:
                self.queue, self.press = self.phrase(d), self.dice.random()
            opens, D, thin, joined = self.queue.pop(0)
            if joined:
                T = self.free
            else:
                grid = 4 if d < 0.45 or self.place == 1 else 2
                if fresh and not self.first_wall:
                    grid = 8 if d < 0.5 else 4                 # a phrase begins on a strong beat
                wait = 0.0 if self.first_wall else self.need(self.last, opens, d) + THICK / self.pace
                T = math.ceil((self.free + wait) / grid - 1e-6) * grid
            if T + D > self.end - OUT:
                self.full = True
                break
            out.append(Row(T, opens, D, thin, self.way if self.place == 1 else 0))
            self.free, self.first_wall = T + D, False
            self.last = opens
        return out

    def phrase(self, d: float) -> list:
        """A few walls that belong together: (open sides, steps it goes on for, thin sides, joined to the one before)."""
        pick, roll = self.dice.choice, self.dice.randint
        anchor = pick(sorted(self.last))
        cap = 1 if d < 0.3 else 2 if d < 0.6 else 3

        def near(g: int, c: int) -> int:
            return (g + roll(-c, c)) % 6

        def other(g: int, c: int) -> int:
            return (g + pick((-1, 1)) * roll(1, c)) % 6

        kinds = {0: ["gap", "gap", "pair", "double"], 1: ["gap", "pair", "double", "alt"], 2: ["ice", "ice", "ice", "pair"],
                 3: ["lane", "bend", "bend", "gap"], 4: ["flip", "flip", "half", "double"]}[self.place]
        if d > 0.25:
            kinds += {0: ["spiral"], 1: ["zig"], 2: ["ice"], 3: ["bend"], 4: ["flip"]}[self.place]
        if d > 0.6:
            kinds += {0: ["zig", "spiral"], 1: ["spiral", "zig"], 2: ["spiral", "ice"], 3: ["bend", "zig"], 4: ["half", "zig"]}[self.place]
        kind = pick(kinds)
        out = []

        def add(opens, D=0, thin=(), joined=False):
            out.append((set(opens), D, tuple(thin), joined))

        g = near(anchor, cap)
        if kind == "gap":
            g = anchor
            for _ in range(roll(2, 3)):
                g = other(g, cap)
                add({g})
        elif kind == "pair":
            for _ in range(roll(2, 3)):
                add({g, (g + 1) % 6})
                g = other(g, min(cap + 1, 2))
        elif kind == "double":
            for _ in range(3):
                add({g, (g + 3) % 6})
                g = other(g, 1)
        elif kind == "alt":
            for i in range(roll(3, 4)):
                add({s for s in range(6) if s % 2 == (g + i) % 2})
        elif kind == "spiral":
            way = pick((-1, 1))
            for _ in range(roll(4, 5 + int(d * 2))):
                add({g})
                g = (g + way) % 6
        elif kind == "zig":
            way = pick((-1, 1))
            for i in range(roll(3, 5)):
                add({g if i % 2 == 0 else (g + way) % 6})
        elif kind == "ice":                      # the open way lies further off than the thin ice
            g = anchor
            for _ in range(roll(2, 3)):
                way, far = pick((-1, 1)), 2 if d < 0.35 else roll(2, 3)
                pane = g if self.dice.random() < 0.6 else (g - way) % 6
                g = (g + way * far) % 6
                add({g}, thin=() if pane == g else (pane,))
        elif kind == "lane":
            add({g}, D=pick((6, 8, 10)))
        elif kind == "bend":                     # a lane two sides wide that shifts by one while the craft is in it
            way = pick((-1, 1))
            long = 8 if d < 0.5 else 6
            for i in range(roll(2, 4)):
                add({g, (g + 1) % 6}, D=long, joined=i > 0)
                if self.dice.random() < 0.3:
                    way = -way
                g = (g + way) % 6
        elif kind == "flip":
            for i in range(roll(2, 4)):
                add({g if i % 2 == 0 else (g + 3) % 6})
        else:                                    # half: three open sides, then the other three
            for i in range(roll(2, 3)):
                add({(g + j + 3 * (i % 2)) % 6 for j in range(3)})
        return out
