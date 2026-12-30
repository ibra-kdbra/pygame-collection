"""Skyline Stack's interface in the engine window, in UI pixels (1080 tall).

The signs of the building itself: dark glass with an edge of enamel, in the colour of the floor you are on. In the middle the
floors, rolling over like the number in a lift, and under them a light for each perfect landing in a row. On the left the lift
shaft: the five heights, how far up you are and where your best tower ended. On the right a plan of the floor that is left to
you, with what the last cut took. What happened is said where it happened: over the roof.

Before the first drop three small drawings say what there is to know. When a run is over the tower itself tells how it went:
as light runs up it, the heights it reached, its perfect floors and its worst cut are marked on it, beside a panel that counts
its floors.

It only reads the game's state; moments it should react to arrive through ``event``. With reduced motion nothing slides,
rolls or bounces: things are simply there, or not.
"""

from __future__ import annotations

import math

import numpy as np

from ...shell import kit
from . import art3d, floor_color, rules
from .game import SKIP_AFTER, clock, count
from .rules import share

GOLD, CYAN, AMBER, RED = (255, 212, 110), (150, 226, 255), (255, 178, 84), (255, 104, 92)
CUT = (255, 134, 82)                                 # what a cut took
SOFT = (214, 216, 234)                               # words of the second rank: kit's own are too dark over white clouds
GLASS = (13, 14, 32, 186)
UNLIT = (255, 255, 255, 50)
MARGIN, NARROW = 44.0, 1240.0                        # a window with less width than this has no room to spare
TOP = 24.0                                           # how far down the signs hang
COUNT_W, COUNT_H = 224.0, 142.0                      # the floors in the middle
PLAN_W, PLAN_H = 246.0, 118.0                        # the plan on the right
PLAN = 15.0                                          # its pixels for one of the game's units
GAUGE, GAUGE_Y = 420.0, 330.0                        # how tall the climb is on the left, and where it begins
SHAFT_W = 204.0                                      # how wide its sign is
LAST = 60.0                                          # the floor at its top: as far as most ever get
NEAR = 8                                             # so many floors before a new height it is counted down
ARRIVED = 2.6                                        # seconds the name of a new height is up
ABOVE = 176.0                                        # how far over the middle of the roof words stand: clear of the slab that comes next
BUSY = 0.35                                          # seconds the city is looked for before anybody is told to wait
BUTTON = 32.0                                        # the pause button's radius
PANEL = (600.0, 424.0)                               # what a run came to: beside the tower,
LOW = (860.0, 266.0)                                 # or under it in a narrow window
CARDS_FOR = 3                                        # the drawings before the first drop: for so many games of each mode

# hints for when they matter, each shown twice at most, ever
TIPS = {"one": "One more perfect, and your floor grows back", "hasty": "No hurry: the slab swings until you let it go", "shade": "The shade on the roof shows what will stay",
        "grow": "Three perfect in a row make your floor grow back", "thin": "In Zen a floor never gets thinner than this"}
TIP_TIME, TIP_GAP, TIP_TIMES = 5.0, 2.5, 2


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def pop(k: float) -> float:
    """0 to 1, a little too far on the way."""
    k = max(0.0, min(1.0, k)) - 1.0
    return 1.0 + 2.2 * k ** 3 + 1.2 * k ** 2


def how(device: str) -> str:
    return {"touch": "Tap to drop the floor", "gamepad": "Press A to drop the floor", "mouse": "Click to drop the floor"}.get(device, "Press Space to drop the floor")


def restart_key(device: str) -> str:
    return {"keyboard": "R", "gamepad": "View"}.get(device, "")


class Note:
    """A word about something that just happened, over where it happened."""

    __slots__ = ("text", "colour", "size", "at", "age", "life", "line")

    def __init__(self, text: str, colour, size: float, at, life: float = 1.1, line: int = 0):
        self.text, self.colour, self.size, self.at, self.life, self.line = text, colour, size, at, life, line
        self.age = 0.0


class Hud:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.icons = host.gfx.icons
        g = self.game
        self.t = self.seen = 0.0                        # seconds since it was made, and since it was first shown
        self.notes: list[Note] = []
        self.shown, self.was = 0, 0                     # the number in the middle, and the one before it
        self.pulse = 9.0                                # seconds since it last went up
        self.chain, self.chain_a, self.chain_t = 0, 0.0, 9.0
        self.slack: list | None = None                  # a chain that broke: [how long it was, seconds]
        self.ready_a, self.key_a, self.touch_a = 1.0 if view.calm else 0.0, 0.0, 0.0
        self.place = art3d.place_at(0)
        self.place_t = 9.0                              # seconds since that height was reached
        self.arrived: list | None = None                # [name, floor, seconds, colour]
        self.coming: list = []                          # what has to wait for it to go
        self.glow: list | None = None                   # a wash of colour at the end of a run: [colour, strength, seconds]
        self.waited = 0.0
        self.plan = [kit.Spring(rules.START_SIZE, 260.0) for _ in range(2)]     # the floor that is left, on the plan
        self.lost: list | None = None                   # what the last cut took: [seconds, axis, side, how long, percent of a full floor]
        self.gained = 9.0                               # seconds since the floor grew back
        self.last = float(rules.ZEN_FLOORS) if g.zen else max(LAST, float(g.before or 0))      # the floor at the top of the shaft
        self.gone = 0.0                                 # seconds since the results took over
        self.tip: list | None = None                    # [name, words, seconds]
        self.tip_wait = TIP_GAP
        self.tips_done: set = set()                     # in this game
        self.cuts = 0                                   # in a row
        self.hung = 0.0                                 # seconds the slab has been swinging
        self.hasty = False                              # whether the last one was let go too soon
        seen = g.data.get("shown")
        times = seen.get(self.mode, 0) if isinstance(seen, dict) else 0
        self.cards = not isinstance(times, int) or times < CARDS_FOR
        self.told = False                               # whether this game has been counted
        self.low = 40.0                                 # how far over the lower edge trophy notices begin

    @property
    def mode(self) -> str:
        return "Daily challenge" if self.game.daily else self.game.mode or "Classic"

    # ------------------------------------------------------------------ where things are
    @property
    def narrow(self) -> bool:
        return self.view.ui_size[0] < NARROW

    def _edges(self) -> tuple[float, float]:
        cx = self.view.ui_size[0] / 2
        half = min(cx, 960.0) - (24.0 if self.narrow else MARGIN)       # a wide screen keeps it all near the middle
        return cx - half, cx + half

    def pause_at(self) -> tuple[float, float, float]:
        """The pause button a touch screen gets: its middle and radius. It is beside the plan, or under it where there is no
        room for both."""
        return self._edges()[1] - BUTTON, TOP + BUTTON + (PLAN_H + 16 if self.narrow else 0.0), BUTTON

    def on_pause(self, at) -> bool:
        x, y, r = self.pause_at()
        return self.game.input.last_device == "touch" and not self.game.over and math.dist(at, (x, y)) <= r + 10

    def _panel(self) -> tuple[float, float, float, float]:
        """Where the panel about a finished run is: x, y, width and height."""
        W, H = self.view.ui_size
        left, right = self._edges()
        if self.narrow:
            w, h = min(LOW[0], right - left), LOW[1]
            return W / 2 - w / 2, H - 98.0 - h, w, h
        return right - PANEL[0], H * 0.48 - PANEL[1] / 2, *PANEL

    def room(self) -> tuple[tuple[float, float], float]:
        """Where the finished tower should stand for that: how far off the middle of the picture, and how many times as far
        away as usual."""
        W = self.view.ui_size[0]
        if self.narrow:
            return (0.0, -170.0), 1.34
        left, x = self._edges()[0], self._panel()[0]
        return (left + (x - left) * 0.55 - W / 2, -8.0), 1.1

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g = self.game
        if kind == "land":
            self._land(kw["floor"], kw["chain"])
        elif kind == "drop":
            d = kw["drop"]
            self.hasty = d.kind != "perfect" and (d.kind == "miss" or d.share >= 0.3) and self.hung < 1.5
            self.hung = 0.0
            self.cuts = self.cuts + 1 if d.kind == "cut" else 0
            self._count_this_game()
            if self.tip is not None and self.tip[0] == "one":       # it was about this one
                self.tip[2] = max(self.tip[2], TIP_TIME - 0.3)
            if d.kind == "miss" and g.zen:
                self.say("Missed, try again", AMBER, 32, self._roof(g.top), 1.3)
        elif kind == "best":
            self.announce("New best", f"FLOOR {kw['floor'].idx}", GOLD)
        elif kind == "end":
            self.glow = [GOLD if kw["won"] else (255, 74, 64), 0.22 if kw["won"] else 0.2, 0.0]
            self.arrived, self.coming, self.tip = None, [], None

    @staticmethod
    def _roof(f) -> tuple[float, float, float]:
        return f.c[0], (f.idx + 1) * rules.SLAB_H, f.c[1]

    def _land(self, f, chain: int) -> None:
        self.was, self.shown, self.pulse = self.shown, f.idx, 0.0
        info = f.info
        if info.get("kind") == "perfect":
            self.chain, self.chain_t = chain, 0.0
            self.say("Perfect" if chain < 2 else f"Perfect x{chain}", GOLD, 34 + 2 * min(chain, 8), self._roof(f))
            if info.get("grew"):
                self.gained = 0.0
                self.say("Floor grown", CYAN, 26, self._roof(f), line=1)
        elif info.get("kind") == "cut":
            self.lost = [0.0, info["axis"], info["side"], info["piece"] * info["of"][info["axis"]], f.lost]
        if not info.get("grew"):
            self._keep(f.s)
        if f.idx % 10 == 0:
            self.announce(f"Floor {f.idx}")
        now = art3d.place_at(f.idx)
        if now is not self.place:
            self.place, self.place_t = now, 0.0
            self.arrived = None
            self.announce(now.name, f"FLOOR {f.idx}")

    def _keep(self, size) -> None:
        """What a cut took is gone from the plan at once: it is seen going."""
        for spring, s in zip(self.plan, size, strict=True):
            spring.snap(s)

    def _count_this_game(self) -> None:
        """The drawings before the first drop are for the first few games."""
        if self.told:
            return
        self.told = True
        g = self.game
        seen = g.data.get("shown")
        if not isinstance(seen, dict):
            seen = g.data["shown"] = {}
        times = seen.get(self.mode, 0)
        if not isinstance(times, int) or times < CARDS_FOR:
            seen[self.mode] = (times if isinstance(times, int) else 0) + 1
            g.save()

    def announce(self, name: str, over: str = "", colour=None) -> None:
        """A name in the middle for a moment, after the one that is there."""
        it = [name, over, 0.0, colour or kit.TEXT]
        if self.arrived is None:
            self.arrived = it
        else:
            self.coming = [*self.coming[-1:], it]
            self.arrived[2] = max(self.arrived[2], min(self.arrived[2] + 0.6, ARRIVED - 0.9))

    def say(self, text: str, colour, size: float, at, life: float = 1.1, line: int = 0) -> None:
        """A word over the roof; what was said there before makes way. ``line``: the first or the second of two."""
        if line == 0:
            for n in self.notes:
                n.age = max(n.age, n.life - 0.12)
        self.notes = [*self.notes[-5:], Note(text, colour, size, at, life, line)]

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g, calm = self.game, self.view.calm
        self.t += dt
        self.seen += dt
        self.pulse += dt
        self.chain_t += dt
        self.place_t += dt
        self.gained += dt
        self.hung += dt
        if self.shown != g.score:                       # (a game that was not begun at the street)
            self.shown = self.was = g.score
            self.place = art3d.place_at(g.score)
        for n in self.notes:
            n.age += dt
        self.notes = [n for n in self.notes if n.age < n.life]
        for a in (self.arrived, self.glow):
            if a is not None:
                a[2] += dt
        if self.arrived and self.arrived[2] > ARRIVED:
            self.arrived = self.coming.pop(0) if self.coming else None
        if self.lost is not None:
            self.lost[0] += dt
            if self.lost[0] > 1.6:
                self.lost = None
        if g.combo:
            self.chain, self.slack = g.combo, None
        elif self.chain:                                # it broke: its lights go out and fall
            self.slack, self.chain = [self.chain, 0.0], 0
        if self.slack is not None:
            self.slack[1] += dt
            if self.slack[1] > 0.7:
                self.slack = None
        top = next((f for f in reversed(g.floors) if f.landed), g.floors[0])
        for spring, s in zip(self.plan, top.s, strict=True):
            spring.target = s
            if calm:
                spring.snap(s)
            spring.update(dt)
        last = float(rules.ZEN_FLOORS) if g.zen else max(LAST, float(g.score), float(g.before or 0))
        self.last = last if calm else kit.damp(self.last, last, 8, dt)
        device = g.input.last_device
        self.chain_a = kit.damp(self.chain_a, float(g.combo > 0 and not g.over), 12, dt)
        self.ready_a = kit.damp(self.ready_a, float(not g.started), 9, dt)
        self.key_a = kit.damp(self.key_a, float(device in ("keyboard", "gamepad")), 9, dt)
        self.touch_a = kit.damp(self.touch_a, float(device == "touch"), 10, dt)
        if g.over and g._results is None:
            self.gone += max(dt, 1 / 60)                # (a game that is covered by the results has no time of its own any more)
        low = self._notices()
        self.low = low if calm or g.over else kit.damp(self.low, low, 12, dt)
        self._teach(dt)

    def _notices(self) -> float:
        """How far over the lower edge of the window trophy notices begin, bottom-left: over whatever is said there, unless
        there is room beside it. In a narrow window the end of a run needs all of it: they come at the top."""
        g, (W, H) = self.game, self.view.ui_size
        if g.over:
            n = sum(bool(it[-1]) for it in g.app.toasts.items)
            return H - 22.0 - 98.0 * max(1, n) if self.narrow else 40.0
        if not g.started and self.cards:
            return 40.0 if W >= 1880 else 206.0
        return 40.0 if W >= 1500 else 160.0 if not g.started else 104.0 if self.tip is not None else 40.0

    # ------------------------------------------------------------------ hints, when they matter
    def _teach(self, dt: float) -> None:
        g = self.game
        if self.tip is not None:
            self.tip[2] += dt
            if self.tip[2] > TIP_TIME:
                self.tip, self.tip_wait = None, TIP_GAP
            elif self.tip[0] != "grow" or "one" in self.tips_done or not self._wants("one"):     # (that one is about right now)
                return
        self.tip_wait -= dt
        if g.over or not g.started:
            return
        for tip, words in TIPS.items():
            if tip in self.tips_done or (self.tip_wait > 0 and tip != "one") or not self._wants(tip):
                continue
            self.tips_done.add(tip)
            seen = g.data.get("tips")
            if not isinstance(seen, dict):
                seen = g.data["tips"] = {}
            times = seen.get(tip, 0)
            if isinstance(times, int) and times < TIP_TIMES:
                seen[tip] = times + 1
                g.save()
                self.tip = [tip, words, 0.0]
            return

    def _wants(self, tip: str) -> bool:
        g = self.game
        size = g.top.s
        if tip == "one":
            return g.combo == rules.GROW_FROM - 1 and min(size) < rules.START_SIZE - 0.05
        if tip == "hasty":
            return self.hasty
        if tip == "shade":
            return self.cuts >= 3
        if tip == "grow":
            return g.combo == 0 and share(size) < 0.5
        return g.zen and min(size) <= rules.ZEN_MIN + 0.01

    # ------------------------------------------------------------------ drawing
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g = self.game
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        self._wash(c, W, H)
        cx = W / 2
        left, right = self._edges()
        a = 1.0 - ease(g.pull_t / 0.4) if g.pull else 1.0                          # while you play
        up = 0.0 if self.view.calm else -46.0 * (1.0 - ease(self.seen / 0.45))      # the signs come down to where they hang
        a *= 1.0 if self.view.calm else ease(self.seen / 0.35)
        if a > 0.004:
            self._climb(c, left, a)
            self._floors(c, cx, TOP + up, a)
            self._chain(c, cx, a)
            self._sign(c, left, TOP + up, a)
            self._plan(c, right - (0.0 if self.narrow else (2 * BUTTON + 18) * self.touch_a), TOP + up, a)
            self._pause(c, a)
        self._arrival(c, cx)
        self._words(c)
        self._before(c, W, H)
        self._told(c, W, H)
        if g.pull:
            self._over(c, W, H)
        c.end()

    def _wash(self, c, W: float, H: float) -> None:
        dark = self.view.dark
        if dark > 0.0:
            c.rect(0, 0, W, H, (6, 6, 16, int(255 * dark)))
        if self.glow is not None and not self.view.calm:
            colour, much, age = self.glow
            a = much * (1.0 - ease(age / 0.5))
            if a > 0.004:
                c.rect(0, 0, W, H, (*colour, int(255 * a)))

    def _shade(self) -> tuple:
        """A soft shade behind words that stand by themselves, so that they read over lit windows and white cloud."""
        return (40, 24, 84, 150) if self.place.key == "clouds" else (6, 6, 24, 160)

    @staticmethod
    def plate(c, x: float, y: float, w: float, h: float, a: float = 1.0, colour=None, light: float = 0.0, radius: float = 20.0) -> None:
        """A sign: dark glass, with a floor's enamel along its top and the strip of light under it."""
        radius = min(radius, h / 2)
        c.shadow(x, y, w, h, radius=radius, blur=26, color=(0, 0, 0, int(104 * a)))
        c.rect(x, y, w, h, kit.alpha(GLASS, a), radius=radius, border=1.4, border_color=(255, 255, 255, int(40 * a)))
        if colour is not None:
            c.gradient(x + 2, y + 2, w - 4, min(54.0, h * 0.5), kit.alpha((*colour[:3], int(58 + 100 * light)), a), (*colour[:3], 0), radius=radius - 2)
            c.rect(x + radius * 0.9, y + 8, w - radius * 1.8, 5, kit.alpha(colour, a), radius=2.5, intensity=1.15 + 0.7 * light)

    @property
    def _enamel(self) -> tuple:
        return floor_color(self.shown)

    # -- the floors
    def _floors(self, c, cx: float, y: float, a: float) -> None:
        calm = self.view.calm
        self.plate(c, cx - COUNT_W / 2, y, COUNT_W, COUNT_H, a, self._enamel, 0.0 if calm else math.exp(-5 * self.pulse))
        k = 1.0 if calm else ease(self.pulse / 0.24)
        base = y + 108
        if k >= 1.0:
            self._number(c, self.shown, cx, base, a)
        else:                                                                       # what you pass goes down, as in a lift
            with c.clip(cx - COUNT_W / 2, y + 17, COUNT_W, 97):
                self._number(c, self.was, cx, base + 104 * k, a * (1.0 - 0.6 * k))
                self._number(c, self.shown, cx, base - 104 * (1.0 - k), a)
        c.text("FLOOR" if self.shown == 1 else "FLOORS", cx, y + 131, 16, kit.alpha(SOFT, a), weight="semibold", align="center", tracking=0.2)

    @staticmethod
    def _number(c, value: int, cx: float, y: float, a: float) -> None:
        text = str(value)
        c.text(text, cx, y, kit.fit_text(c, text, COUNT_W - 40, 100), kit.alpha(kit.TEXT, a), weight="bold", align="center")

    def _light(self, c, x: float, y: float, s: float, lit: bool, a: float, turn: float = 0.0) -> None:
        """One of the lights for perfect landings."""
        c.rect(x - s / 2, y - s / 2, s, s, kit.alpha(GOLD if lit else UNLIT, a), radius=s * 0.2, rotation=math.pi / 4 + turn, intensity=1.2 if lit else 1.0)

    def _chain(self, c, cx: float, a: float) -> None:
        """The perfect landings in a row, with a light for each of the three it takes before floors grow back."""
        calm, y = self.view.calm, TOP + COUNT_H + 12
        if self.slack is not None and not calm:                                   # it broke
            n, t = self.slack
            for k in range(min(n, rules.GROW_FROM)):
                x = cx + (k - 1) * 22 + (k - 1) * 70 * t
                self._light(c, x, y + 22 + 30 * t + 620 * t * t, 12, True, a * (1.0 - t / 0.7), (k - 1.4) * 7 * t)
        a *= self.chain_a
        n = self.chain
        if a < 0.01 or not n:
            return
        text = f"{n} perfect in a row" if n > 1 else "Perfect"
        w = c.measure(text, 22, "semibold") + 112
        y -= 0.0 if calm else 12 * (1 - self.chain_a)
        self.plate(c, cx - w / 2, y, w, 44, a, radius=22)
        for k in range(rules.GROW_FROM):
            s = 12.0 * (1.0 if calm or k != min(n, rules.GROW_FROM) - 1 else 0.4 + 0.6 * pop(self.chain_t / 0.25))
            self._light(c, cx - w / 2 + 26 + k * 20, y + 22, s, k < n, a)
        c.text(text, cx - w / 2 + 88, y + 22, 22, kit.alpha(GOLD, a), weight="semibold", anchor="middle")

    # -- what is being played
    def _sign(self, c, x: float, y: float, a: float) -> None:
        g = self.game
        name = self.mode
        best = "Today's best" if g.daily else "Best"
        ahead = g.beaten
        if g.zen:
            ahead = bool(g.record) and g.perfects > g.record
            low = (f"{g.perfects} perfect, " + ("new best" if ahead else f"best {g.record}")) if g.record else f"{g.score} of {rules.ZEN_FLOORS}"
        else:
            low = "New best" if g.beaten else f"{best} {g.before}" if g.before else "Nothing to beat yet"
        room = 238.0 if self.narrow else 340.0
        size = kit.fit_text(c, name, room - 44, 30)
        mark = 26.0 if g.zen else 16.0 if g.before and not g.beaten else 0.0
        w = max(c.measure(name, size, "bold"), c.measure(low, 20, "semibold") + mark, 130.0) + 44
        self.plate(c, x, y, w, 96, a, self._enamel)
        c.text(name, x + 22, y + 52, size, kit.alpha(kit.TEXT, a), weight="bold")
        if g.zen:
            self.icons.draw(c, "flag", x + 32, y + 73, 21, kit.alpha(GOLD, a))
        elif mark:                                                                # as it is on the shaft
            c.line(x + 24, y + 73, x + 32, y + 73, 4, kit.alpha(kit.TEXT, a))
        c.text(low, x + 22 + mark, y + 73, 20, kit.alpha(GOLD if ahead else SOFT, a), weight="semibold", anchor="middle")

    # -- the way up
    def _climb(self, c, left: float, a: float) -> None:
        """The lift shaft: the five heights, and the cabin where the tower is. In Zen the way ends at floor 50."""
        g = self.game
        x, top, tall, last = left + (13 if self.narrow else 32), GAUGE_Y, GAUGE, self.last
        at = lambda f: top + tall * (1 - min(1.0, max(0.0, f) / last))  # noqa: E731
        n = max(0.0, min(float(len(g.floors) - 1), self.view.climb)) if not g.over else float(g.score)
        if self.narrow:                                                            # no room for a sign: only what matters now
            c.rect(x - 11, top - 14, 22, tall + 28, kit.alpha(GLASS, a), radius=11, border=1.2, border_color=(255, 255, 255, int(40 * a)))
        else:
            self.plate(c, left, top - 26 - (28 if g.zen else 0), SHAFT_W, tall + 52 + (28 if g.zen else 0), a * 0.86)
            c.rect(x - 9, top - 12, 18, tall + 24, (0, 0, 0, int(96 * a)), radius=9)
        steps = 30
        for k in range(steps):
            f0, f1 = k / steps * last, min((k + 1) / steps * last, n)
            if f0 < n:
                c.rect(x - 3, at(f1), 6, at(f0) - at(f1) + 1, kit.alpha(floor_color(int(f0)), a))
        ahead = next((k for k in art3d.LOOKS.values() if k.floor > g.score), None)
        best = None if g.zen or not g.before else g.before
        for look in art3d.LOOKS.values():
            here, y = look is self.place, at(look.floor)
            c.circle(x, y, 5.5 if here else 4, kit.alpha(kit.TEXT if n >= look.floor else (150, 150, 176), a))
            if here and self.place_t < 0.9 and not self.view.calm:
                c.ring(x, y, 8 + 34 * self.place_t, 3, kit.alpha(self._enamel, a * (1.0 - self.place_t / 0.9)))
            if self.narrow and not here and look is not ahead:
                continue
            to_go = look.floor - g.score
            soon = f"in {to_go}" if look is ahead and to_go <= NEAR and g.started else ""
            weight = "bold" if here else "semibold"
            size = kit.fit_text(c, look.name, SHAFT_W - 74, 20) if here else 17
            w = c.measure(look.name, size, weight)
            if self.narrow:
                self._tab(c, x + 18, y, w + 16 + (c.measure(soon, 17, "bold") + 10 if soon else 0.0), a * 0.8, 28)
            c.text(look.name, x + 26, y, size, kit.alpha(kit.TEXT if here else SOFT, a * (1.0 if here else 0.95 if look is ahead else 0.68)), weight=weight, anchor="middle")
            if soon:
                c.text(soon, x + 36 + w, y, 17, kit.alpha(CYAN, a), weight="bold", anchor="middle")
        if g.zen:
            self.icons.draw(c, "flag", x + 3, top - 28, 24, kit.alpha(GOLD, a))
        elif best is not None and not g.beaten:                                    # where the best tower ended
            y = at(best)
            c.rect(x - 14, y - 2, 28, 4, kit.alpha(kit.TEXT, a), radius=2)
            if all(abs(y - at(k.floor)) > (30 if self.narrow else 21) for k in art3d.LOOKS.values()):
                if self.narrow:
                    self._tab(c, x + 18, y, c.measure(f"Best {best}", 17, "semibold") + 16, a * 0.8, 28)
                c.text(f"Best {best}", x + 26, y, 17, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
        k = 1.0 if self.view.calm else 1.0 + 0.25 * math.exp(-7 * self.pulse)
        w, h = 26 * k, 20 * k
        c.shadow(x - w / 2, at(n) - h / 2, w, h, radius=6, blur=10, color=(0, 0, 0, int(140 * a)), offset=(0, 2))
        c.rect(x - w / 2, at(n) - h / 2, w, h, kit.alpha(floor_color(int(n)), a), radius=6, border=2.4, border_color=kit.alpha(kit.TEXT, a), intensity=1.15)

    # -- the floor that is left
    def _plan(self, c, right: float, y: float, a: float) -> None:
        """Your floor from above, turned the way you look at it, in the outline of a full one. What the last cut took slides off
        it, on the side where it was cut."""
        calm = self.view.calm
        x = right - PLAN_W
        sx, sz = (max(0.0, s.value) for s in self.plan)
        much = share((sx, sz))
        self.plate(c, x, y, PLAN_W, PLAN_H, a, self._enamel)
        px, py, full = x + 62, y + 65, rules.START_SIZE * PLAN
        turn = math.pi / 4
        c.rect(px - full / 2, py - full / 2, full, full, (255, 255, 255, int(16 * a)), radius=3, border=1.4, border_color=(255, 255, 255, int(92 * a)), rotation=turn)
        colour = self._enamel
        w, h = sx * PLAN, sz * PLAN
        c.rect(px - w / 2, py - h / 2, w, h, kit.alpha(colour, a), radius=2, rotation=turn)
        fresh = 0.0 if calm else max(0.0, 1.0 - self.gained / 0.8)
        if fresh > 0.0:
            m = 5 + 12 * (1.0 - fresh)
            c.rect(px - w / 2 - m, py - h / 2 - m, w + 2 * m, h + 2 * m, (0, 0, 0, 0), radius=3, border=2.6, border_color=kit.alpha(CYAN, a * fresh), rotation=turn)
        if self.lost is not None:
            t, axis, side, long, _much = self.lost
            k = 1.0 if calm else ease(t / 0.5)
            size = [sx, sz]
            off = side * (size[axis] / 2 * PLAN + long / 2 * PLAN + 3 + 15 * k)
            size[axis] = long
            dx, dy = off * math.cos(turn), off * math.sin(turn) * (1 if axis == 0 else -1)
            fade = a * ease((1.3 - t) / 0.5)
            pw, ph = size[0] * PLAN, size[1] * PLAN
            c.rect(px + dx - pw / 2, py + dy - ph / 2, pw, ph, kit.alpha(CUT, fade), radius=2, rotation=turn)
        tint = kit.mix(kit.TEXT, AMBER if much > 0.2 else RED, ease((0.55 - much) / 0.2))
        tx = x + 122
        c.text(f"{max(1, round(much * 100))}%", tx, y + 64, 36, kit.alpha(tint, a), weight="bold")
        if self.lost is not None and self.lost[0] < 1.6:
            c.text(f"-{max(1, self.lost[4])}%", tx, y + 91, 20, kit.alpha(CUT, a), weight="bold", anchor="middle")
        elif self.gained < 1.4:
            c.text("Growing", tx, y + 91, 18, kit.alpha(CYAN, a), weight="bold", anchor="middle")
        else:
            c.text("of a full floor", tx, y + 91, 16, kit.alpha(SOFT, a), weight="semibold", anchor="middle")

    def _pause(self, c, a: float) -> None:
        a *= self.touch_a
        if a < 0.01:
            return
        x, y, r = self.pause_at()
        c.shadow(x - r, y - r, 2 * r, 2 * r, radius=r, blur=20, color=(0, 0, 0, int(96 * a)))
        c.circle(x, y, r, kit.alpha(GLASS, a), border=1.6, border_color=(255, 255, 255, int(70 * a)))
        self.icons.draw(c, "pause", x, y, r * 0.95, kit.alpha(kit.TEXT, a))

    # -- what comes and goes
    def _arrival(self, c, cx: float) -> None:
        if self.arrived is None:
            return
        name, over, age, colour = self.arrived
        calm = self.view.calm
        a = min(1.0, age / 0.25, (ARRIVED - age) / 0.5)
        y = 304 - (0.0 if calm else 16 * (1 - ease(age / 0.35)))
        size = 58 if over else 44
        w = c.measure(name, size, "bold")
        c.shadow(cx - w / 2, y - 46, w, 84, radius=40, blur=96, color=kit.alpha(self._shade(), a), offset=(0, 0))
        if over:
            c.text(over, cx, y - 46, 18, kit.alpha(SOFT, a), weight="semibold", align="center", anchor="middle", tracking=0.24)
        c.text(name, cx, y, size, kit.alpha(colour, a), weight="bold", align="center", anchor="middle", shadow=(0, 2, 10, (0, 0, 0, int(120 * a))))
        k = 1.0 if calm else ease((age - 0.12) / 0.5)
        if over and k > 0:
            line = (w * 0.5 + 20) * k
            c.rect(cx - line, y + 42, 2 * line, 5, kit.alpha(colour if colour is GOLD else self._enamel, a), radius=2.5, intensity=1.25)

    def _words(self, c) -> None:
        for n in self.notes:
            at = self.view.screen(*n.at)
            if at is None:
                continue
            k = n.age / n.life
            a = max(0.0, min(1.0, n.age / 0.07, (1.0 - k) * 3.0))
            still = self.view.calm
            size = n.size * (1.0 if still else 0.7 + 0.3 * pop(n.age / 0.2))
            y = at[1] - ABOVE + 44 * n.line - (0.0 if still else 46 * (1 - (1 - k) ** 2))
            c.text(n.text, at[0], y, size, kit.alpha(n.colour, a), weight="bold", align="center", anchor="middle", outline=0.07 * size, outline_color=(34, 20, 46, int(230 * a)),
                   shadow=(0, 2, 12, (0, 0, 0, int(170 * a))))

    def _told(self, c, W: float, H: float) -> None:
        """A hint."""
        if self.tip is None:
            return
        _name, words, t = self.tip
        a = min(1.0, t / 0.2, (TIP_TIME - t) / 0.3)
        y = H - 62 + (0 if self.view.calm else 16 * (1.0 - ease(t / 0.25)))
        w = c.measure(words, 24, "semibold") + 92
        self.plate(c, W / 2 - w / 2, y - 27, w, 54, a, radius=27)
        self.icons.draw(c, "bulb", W / 2 - w / 2 + 34, y, 26, kit.alpha(GOLD, a))
        c.text(words, W / 2 - w / 2 + 60, y, 24, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")

    # ------------------------------------------------------------------ before the first drop
    def _before(self, c, W: float, H: float) -> None:
        """What to press; and in the first few games what there is to know, later what there is to beat."""
        a = self.ready_a * (1.0 if self.view.calm else ease((self.seen - 0.15) / 0.35))
        if a <= 0.01:
            return
        left, right = self._edges()
        up = 0.0 if self.view.calm else 30 * (1.0 - a)
        y = H - 62 + up
        if self.cards:
            w, h = min(1080.0, right - left), 138.0
            x, y = W / 2 - w / 2, H - 24 - h + up
            self.plate(c, x, y, w, h, a, radius=24)
            col = w / 3
            for i, (draw, words) in enumerate(self._know()):
                px = x + i * col
                if i:
                    c.rect(px, y + 34, 1.4, h - 56, (255, 255, 255, int(38 * a)))
                draw(c, px + 18, y + 42, a)
                size = 21 if not self.narrow else 18
                lines = kit.wrap(c, words, col - 138, size, "semibold", lines=3)
                for k, line in enumerate(lines):
                    c.text(line, px + 124, y + h / 2 + 11 + (k - (len(lines) - 1) / 2) * (size + 6), size, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
        else:
            words = self._goal()
            w = c.measure(words, 20, "semibold") + 48
            self.plate(c, W / 2 - w / 2, y - 21, w, 42, a, radius=21)
            c.text(words, W / 2, y, 20, kit.alpha(SOFT, a), weight="semibold", align="center", anchor="middle")
            y -= 24
        words = how(self.game.input.last_device)                                    # on the edge of the sign, solid
        beat = 1.0 if self.view.calm else 1.0 + 0.02 * math.sin(self.t * 4.2)
        w, h = (c.measure(words, 26, "bold") + 64) * beat, 56 * beat
        y -= 0 if self.cards else 34
        c.shadow(W / 2 - w / 2, y - h / 2, w, h, radius=h / 2, blur=24, color=(0, 0, 0, int(130 * a)))
        c.rect(W / 2 - w / 2, y - h / 2, w, h, kit.alpha(kit.TEXT, a), radius=h / 2)
        c.text(words, W / 2, y, 26 * beat, kit.alpha(kit.INK, a), weight="bold", align="center", anchor="middle")

    def _goal(self) -> str:
        g = self.game
        if g.zen:
            return f"{rules.ZEN_FLOORS} floors to the top, and {count(g.record, 'perfect landing')} to beat" if g.record else f"{rules.ZEN_FLOORS} floors to the top. A miss costs nothing."
        if g.daily:
            return f"{g.before} floors to beat today" if g.before else "Today everybody gets the same slabs"
        if not g.before:
            return f"The rooftops begin at floor {rules.HEIGHTS['rooftops']}"
        ahead = next((k for k in art3d.LOOKS.values() if k.floor > g.before), None)
        beat = f"{count(g.before, 'floor')} to beat"
        return beat if ahead is None else f"{beat}. {ahead.name} from floor {ahead.floor}."

    def _know(self) -> tuple:
        zen = self.game.zen
        return ((self._draw_cut, "What hangs over is cut off"), (self._draw_row, "Three perfect in a row, and your floor grows"),
                (self._draw_miss, f"A miss costs nothing. Floor {rules.ZEN_FLOORS} is the top" if zen else "Miss the tower, and it is finished"))

    @staticmethod
    def _storey(c, x: float, y: float, w: float, n: int, a: float, turn: float = 0.0, colour=None) -> None:
        """One floor from the side, 18 tall: enamel, and lit windows under it."""
        h, tint = 18.0, colour or floor_color(n)
        ca, sa = math.cos(turn), math.sin(turn)
        mx, my = x + w / 2, y + h / 2

        def part(px, py, pw, ph, col, r=0.0):
            dx, dy = px + pw / 2 - w / 2, py + ph / 2 - h / 2
            c.rect(mx + dx * ca - dy * sa - pw / 2, my + dx * sa + dy * ca - ph / 2, pw, ph, col, radius=r, rotation=turn)

        part(0, 0, w, h, kit.alpha((30, 32, 58), a), 2)
        part(0, 0, w, 6, kit.alpha(tint, a), 2)
        k = max(1, int((w - 2) // 11))
        step = w / k
        for i in range(k):
            part(i * step + step / 2 - 3.5, 8.5, 7, 7, kit.alpha((255, 206, 128) if (i * 3 + n) % 4 else (96, 100, 134), a), 1)

    def _beat(self, i: int, still: float) -> float:
        """Where in its two and a half seconds a drawing is; the three take turns."""
        return still if self.view.calm else (self.seen + 2.5 - 0.35 * i) % 2.5

    def _draw_cut(self, c, x: float, y: float, a: float) -> None:
        """A floor comes in too far to the right, and loses what hangs over."""
        t = self._beat(0, 1.42)
        for k in range(2):
            self._storey(c, x + 10, y + 62 - 18 * k, 56, 2 + 3 * k, a)
        fade = a * min(1.0, t / 0.25, (2.5 - t) / 0.3)
        off = 20 + 30 * (1.0 - ease(t / 0.75))
        fall = 12 * ease((t - 0.9) / 0.12)
        if t < 1.02:
            self._storey(c, x + 10 + off, y + 14 + fall, 56, 8, fade)
            return
        self._storey(c, x + 30, y + 26, 36, 8, fade)
        s = t - 1.02
        self._storey(c, x + 68 + 16 * s, y + 26 + 90 * s * s, 20, 8, fade * max(0.0, 1.0 - s / 0.8) if not self.view.calm else fade, 1.5 * s, CUT)

    def _draw_row(self, c, x: float, y: float, a: float) -> None:
        """Three lights come on, and the floor is wide again."""
        t = self._beat(1, 2.0)
        lit = min(3, int(t / 0.4)) if t < 2.35 else 0
        for k in range(3):
            fresh = 1.0 if self.view.calm else pop((t - 0.4 * (k + 1)) / 0.22)
            self._light(c, x + 30 + 18 * k, y + 14, 11 * (max(0.3, fresh) if k < lit else 1.0), k < lit, a)
        w = 34 + 26 * ease((t - 1.3) / 0.3) * ease((2.5 - t) / 0.2)
        self._storey(c, x + 48 - w / 2, y + 44, w, 9, a)
        self._storey(c, x + 48 - 17, y + 62, 34, 6, a)

    def _draw_miss(self, c, x: float, y: float, a: float) -> None:
        """A floor goes past the tower."""
        t = self._beat(2, 1.25)
        for k in range(2):
            self._storey(c, x + 6, y + 62 - 18 * k, 40, 2 + 3 * k, a)
        s = max(0.0, t - 0.8)
        fade = a * min(1.0, t / 0.25) * (1.0 if self.view.calm else max(0.0, 1.0 - s / 0.8))
        self._storey(c, x + 54 + 6 * s, y + 14 + 95 * s * s, 40, 8, fade, 0.9 * s)
        said = a * ease((t - 1.3) / 0.2) * ease((2.5 - t) / 0.2) if not self.view.calm else a
        if said > 0.01:
            zen = self.game.zen
            self.icons.draw(c, "restart" if zen else "close", x + 26, y + 20, 24, kit.alpha(CYAN if zen else RED, said))

    # ------------------------------------------------------------------ when a run is over
    def _lit(self) -> float:
        """How far up the tower the light has got (0-1)."""
        t = self.game.pull_t
        return float(t > 0.5) if self.view.calm else max(0.0, min(1.0, (t - rules.LIT_FROM) / rules.LIT_FOR))

    def _over(self, c, W: float, H: float) -> None:
        t, calm = self.game.pull_t, self.view.calm
        a = ease((t - (0.5 if calm else 1.1)) / 0.3) * ease(1.0 - self.gone / 0.12)
        if a <= 0.004:
            return
        self._story(c, a, t)
        self._result(c, a, t)

    def _story(self, c, a: float, t: float) -> None:
        """How the run went, on the tower itself: the heights it reached on its left, and on its right a light for every
        perfect floor, its longest chain and its worst cut."""
        g = self.game
        n = len(g.floors) - 1
        up = self._lit() * n
        if n < 1 or up <= 0:
            return
        size = np.array([(*f.c, *f.s) for f in g.floors])
        rows = np.arange(n + 1)
        corners = [(size[:, 0] + kx * size[:, 2] / 2, (rows + 0.62) * rules.SLAB_H, size[:, 1] + kz * size[:, 3] / 2) for kx in (-1, 1) for kz in (-1, 1)]
        spots = self.view.screens(np.concatenate([np.column_stack(k) for k in corners])).reshape(4, n + 1, 2)
        near, far = np.argmin(spots[:, :, 0], axis=0), np.argmax(spots[:, :, 0], axis=0)
        lefts, rights = spots[near, rows], spots[far, rows]
        step = abs(float(rights[0, 1] - rights[n, 1])) / n
        # on the left
        marks = [(int(look.floor), look.name, SOFT, str(look.floor)) for look in art3d.LOOKS.values() if 0 < look.floor <= n]
        if g.before and not g.zen:
            if g.before <= n:
                marks = [m for m in marks if m[0] != g.before] + [(g.before, "Old best" if g.beaten else "Best", kit.TEXT, str(g.before))]
            else:
                self._best_above(c, a, n)
        xl, edge = float(np.min(lefts[:, 0])) - 44, self._edges()[0]
        y_last = 1e9
        for floor, name, colour, number in sorted(marks):
            if floor > up:
                break
            w, nw = c.measure(name, 20, "semibold"), c.measure(number, 20, "bold")
            tx, ty = max(edge + w + nw + 32, xl), lefts[floor]
            y = min(float(ty[1]), y_last - 36)
            y_last = y
            c.line(tx, y, float(ty[0]) - 4, float(ty[1]), 2.4, kit.alpha(colour, 0.85 * a))
            c.circle(float(ty[0]) - 3, float(ty[1]), 4.5, kit.alpha(colour, a))
            self._tab(c, tx - w - nw - 32, y, w + nw + 32, a)
            c.text(name, tx - nw - 21, y, 20, kit.alpha(colour, a), weight="semibold", align="right", anchor="middle")
            c.text(number, tx - 12, y, 20, kit.alpha(kit.TEXT, a), weight="bold", align="right", anchor="middle")
        # on the right
        s = max(4.0, min(11.0, step * 0.62))
        for f in g.floors[1:]:
            if f.info.get("kind") == "perfect" and f.idx <= up:
                self._light(c, float(rights[f.idx, 0]) + 13, float(rights[f.idx, 1]), s, True, a)
        said = 1e9
        end = max(g.floors, key=lambda f: f.info.get("chain", 0))
        long = end.info.get("chain", 0)
        if long >= rules.GROW_FROM and end.idx <= up:
            lo, hi = end.idx - long + 1, end.idx
            x = float(np.max(rights[lo:hi + 1, 0])) + 30
            y0, y1 = float(rights[hi, 1]) - s / 2, float(rights[lo, 1]) + s / 2
            said = (y0 + y1) / 2
            words = f"{long} in a row"
            c.rect(x, y0, 3, y1 - y0, kit.alpha(GOLD, a), radius=1.5)
            self._tab(c, x + 10, said, c.measure(words, 20, "bold") + 24, a)
            c.text(words, x + 22, said, 20, kit.alpha(GOLD, a), weight="bold", anchor="middle")
        worst = g._worst()
        if worst is not None and worst.lost >= 12 and worst.idx <= up:
            x, y = float(rights[worst.idx, 0]) + 6, float(rights[worst.idx, 1])
            ty = y if abs(y - said) > 37 else said + (38 if y >= said else -38)
            words = f"-{worst.lost}%"
            c.line(x, y, x + 36, ty, 3, kit.alpha(CUT, a))
            self._tab(c, x + 36, ty, c.measure(words, 20, "bold") + 24, a)
            c.text(words, x + 48, ty, 20, kit.alpha(CUT, a), weight="bold", anchor="middle")

    @staticmethod
    def _tab(c, x: float, y: float, w: float, a: float, h: float = 32.0) -> None:
        """What a few words out in the picture are written on."""
        c.rect(x, y - h / 2, w, h, kit.alpha((13, 14, 32, 204), a), radius=8)

    def _best_above(self, c, a: float, n: int) -> None:
        """Where your best tower ended, in the air over this one, if that is in the picture."""
        g = self.game
        f, y = g.top, (g.before + 1) * rules.SLAB_H
        at = self.view.screens([(f.c[0] - kx * f.s[0] / 2, y, f.c[1] - kx * f.s[1] / 2) for kx in (-1, 1)] + [(f.c[0], y, f.c[1])])
        x, sy = float(at[2, 0]), float(at[2, 1])
        if not sy > 46 or self._lit() < 1.0:
            return
        half = 74.0
        for k in range(9):
            c.rect(x - half + k * 2 * half / 9 + 3, sy - 1.5, 2 * half / 9 - 6, 3, kit.alpha(kit.TEXT, 0.9 * a), radius=1.5)
        words = f"{'Today' if g.daily else 'Best'} {g.before}"
        w = c.measure(words, 20, "bold") + 24
        self._tab(c, x - w / 2, sy - 24, w, a)
        c.text(words, x, sy - 24, 20, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")

    def _result(self, c, a: float, t: float) -> None:
        """The floors, counted as the light goes up; then how it went, and what would help."""
        g, calm = self.game, self.view.calm
        x, y, w, h = self._panel()
        y += 0.0 if calm else 26 * (1.0 - a)
        lit, n = self._lit(), g.score
        shown = round(n * lit)
        won = g.finished or g.beaten
        self.plate(c, x, y, w, h, a, floor_color(shown), radius=28)
        late = a * (1.0 if calm else ease((t - rules.LIT_FROM - rules.LIT_FOR) / 0.25))
        title, tip = g.ending()
        head = f"{self.mode.upper()}   ·   {rules.NAMES[rules.place(n)].upper()}"
        facts = [("Perfect", str(g.perfects)), ("Best chain", str(g.best_combo)), ("Time", clock(g.play_time))]
        number, gold = str(shown), kit.mix(GOLD, (255, 255, 255), 0.25)
        big = 128 if not self.narrow else 104
        if self.narrow:                                 # the count on the left, the words beside it
            nx, base = x + 34, y + 138
            tx, ty, room = x + 250, y + 100, w - 250 - 30
            fx, fy, fw = tx, y + 214, room
        else:
            nx, base = x + 40, y + 164
            tx, ty, room = x + 40, y + 236, w - 80
            fx, fy, fw = tx, y + 350, room
        c.text(head, x + (34 if self.narrow else 40), y + 48, 16, kit.alpha(SOFT, a), weight="semibold", tracking=0.14)
        size = kit.fit_text(c, str(n), 190 if self.narrow else 300, big)
        c.text(number, nx, base, size, kit.alpha(kit.TEXT, a), weight="bold")
        c.text("FLOOR" if shown == 1 else "FLOORS", *((nx, base + 32) if self.narrow else (nx + c.measure(str(n), size, "bold") + 18, base)), 20, kit.alpha(SOFT, a), weight="semibold", tracking=0.18)
        if late > 0.004:
            self._beside(c, x + w - (30 if self.narrow else 40), y + 48 if self.narrow else base - 34, late, t)
            c.text(title, tx, ty, kit.fit_text(c, title, room, 46 if not self.narrow else 40), kit.alpha(gold if won else kit.TEXT, late), weight="bold")
            for k, line in enumerate(kit.wrap(c, tip, room, 23, "semibold", lines=2)):
                c.text(line, tx, ty + 38 + 30 * k, 23, kit.alpha(SOFT, late), weight="semibold")
            c.rect(fx, fy - 42, fw, 1.4, (255, 255, 255, int(40 * late)))
            for k, (what, value) in enumerate(facts):
                at = fx + fw * (0.0, 0.32, 0.72)[k]
                if k == 0:
                    self._light(c, at + 8, fy - 8, 13, True, late)
                c.text(value, at + (26 if k == 0 else 0), fy, 28, kit.alpha(kit.TEXT, late), weight="bold")
                c.text(what, at, fy + 28, 17, kit.alpha(SOFT, late), weight="semibold")
        if t > SKIP_AFTER and self.gone == 0.0:
            self._go_on(c, x + w / 2, y + h + 48, a)

    def _beside(self, c, right: float, y: float, a: float, t: float) -> None:
        """What this has to be measured by."""
        g = self.game
        if g.zen or not g.score and not g.before:
            return
        if g.before and not g.beaten:
            c.text(f"{'Today' if g.daily else 'Best'} {g.before}", right, y, 24, kit.alpha(SOFT, a), weight="semibold", align="right", anchor="middle")
            return
        words = "NEW BEST"
        k = 1.0 if self.view.calm else pop((t - rules.LIT_FROM - rules.LIT_FOR) / 0.3)
        w, h = (c.measure(words, 20, "bold", 0.06) + 40) * k, 42 * k
        mid = right - (c.measure(words, 20, "bold", 0.06) + 40) / 2
        c.rect(mid - w / 2, y - h / 2, w, h, kit.alpha(GOLD, a), radius=h / 2)
        c.text(words, mid, y, 20 * k, kit.alpha(kit.INK, a), weight="bold", align="center", anchor="middle", tracking=0.06)

    def _go_on(self, c, cx: float, y: float, a: float) -> None:
        device = self.game.input.last_device
        on = {"touch": "Tap to go on", "mouse": "Click to go on", "gamepad": "Press A to go on"}.get(device, "Press any key to go on")
        key, again = restart_key(device), "Start again"
        w = c.measure(on, 23, "semibold")
        kw = max(c.measure(key, 18, "semibold") + 18, 32) if key else 0.0
        whole = w + (30 + kw + 10 + c.measure(again, 20) if key else 0.0)
        x = cx - whole / 2
        self.plate(c, x - 30, y - 27, whole + 60, 54, a, radius=27)
        c.text(on, x, y, 23, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
        if key:
            x += w + 30
            c.rect(x, y - 16, kw, 32, (255, 255, 255, int(34 * a)), radius=8, border=1.2, border_color=(255, 255, 255, int(64 * a)))
            c.text(key, x + kw / 2, y, 18, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
            c.text(again, x + kw + 10, y, 20, kit.alpha(SOFT, a), anchor="middle")

    # ------------------------------------------------------------------ before anything can be seen
    def loading(self, gfx, dt: float) -> None:
        """The first game after the window opens waits a moment for its city."""
        self.t += dt
        self.waited += dt
        W, H = self.view.ui_size
        a = 1.0 if self.view.calm else ease((self.waited - BUSY) / 0.4)
        c = gfx.begin_ui()
        c.gradient(0, 0, W, H, (24, 22, 48), (62, 44, 78))
        # a tower that goes up while you wait: a floor of light at a time
        n = 7
        up = n if self.view.calm else (self.t * 2.2) % (n + 2)
        for k in range(n):
            on = max(0.0, min(1.0, up - k))
            w = 150 - k * 9
            y = H * 0.56 - k * 26 - (0.0 if self.view.calm else 26 * (1 - ease(on)))
            c.rect(W / 2 - w / 2, y, w, 20, kit.alpha(floor_color(k * 4), a * on), radius=3)
        c.text("Raising the city", W / 2, H * 0.56 + 84, 30, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
        c.end()
