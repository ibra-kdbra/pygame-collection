"""Marble Garden's interface over a course in the engine window, in UI pixels (1080 tall).

Brass and dark enamel, like a gardener's instruments: a stopwatch in the middle, whose ring runs out and carries the
mark of the second star and of your best time; the course on the left; the gems and the stars you hold on the right; and
below a round level that leans with the garden. Before you tilt, a course says what its stars are for and points at
whatever is new on it. When it ends, a panel awards the stars one by one or says why there were none.

It only reads the game's state; moments it should react to arrive through ``event``. With reduced motion nothing slides,
flies or bounces: things are simply there, or not.
"""

from __future__ import annotations

import math

import pygame

from ...shell import kit
from . import art3d, physics
from .cast3d import CUP, GEM
from .game import NCOURSES, SKIP_AFTER, STAR2_LEFT, STARS_AT, fmt_time, goals, seconds, star_time, stars_for

MARGIN = 44.0
GOLD, CYAN, RED, GREEN = (255, 210, 104), (98, 228, 248), (255, 112, 92), (150, 244, 180)
BRASS, BRASS_HI, BRASS_LO = (222, 176, 96), (255, 234, 178), (146, 102, 46)
GLASS = (10, 21, 21, 204)                               # dark enamel
UNLIT = (255, 255, 255, 52)
BUTTON = 32.0                                           # the round buttons' radius
LEVEL = 52.0                                            # the brass level's
DIAL, DIAL_Y = 82.0, 104.0                              # the stopwatch's, and how far down it hangs
NARROW = 1240.0                                         # a window with less width than this has no room to spare at the top
VEIL = 0.55                                             # seconds for the clouds to clear from a new course
FLY, HOLD = 0.5, 0.16                                   # what you win shows where you won it, then flies to where it counts
TITLE_FOR = 0.85                                        # a new course's name stands this long before it goes to its corner

# what is new on a course, said where it lies, until the course has been cleared once
CALLS = {0: (("cup", "Roll the marble in here"), ("gem", f"Gems add {physics.GEM_BONUS:g} seconds")), 2: (("hole", f"Holes cost {physics.FALL_PENALTY:g} seconds"),),
         3: (("stool", "Toadstools bounce you away"),), 4: (("stream", "Streams only go one way"),), 5: (("plate", "Plates kick you on"),),
         7: (("flag", "Fall after this, and you start here"),)}
# and hints for when they matter, each shown twice at most, ever
TIPS = {"mark": "Reach the cup before the clock passes the star", "all": "Every gem makes the third star", "soft": "Lean less near a hole: the marble needs time to stop",
        "stream": "A stream only goes one way: find another way round", "again": "Start over for another go at the stars"}
TIP_TIME, TIP_GAP, TIP_TIMES = 5.0, 2.5, 2


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def pop(k: float) -> float:
    """0 to 1, a little too far on the way."""
    k = max(0.0, min(1.0, k)) - 1.0
    return 1.0 + 2.2 * k ** 3 + 1.2 * k ** 2


def controls(device: str) -> tuple:
    """How to tilt, for what the player holds: (keys, what they do)."""
    if device == "gamepad":
        return (("Left stick", "Tilt"),)
    if device == "touch":
        return (("Drag", "Tilt: further leans more"),)
    return ("Arrows", "or"), ("WASD", "Tilt"), ("Drag", "With the mouse")


def restart_key(device: str) -> str:
    return {"keyboard": "R", "gamepad": "View"}.get(device, "")


class Note:
    """Something won: it shows where that was, then flies to where it is counted."""

    __slots__ = ("text", "at", "home", "worth", "age", "landed")

    def __init__(self, text: str, at: tuple, home, worth: float = 0.0):
        self.text, self.at, self.home, self.worth = text, at, home, worth
        self.age, self.landed = 0.0, False


class Hud:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.icons = host.gfx.icons
        self.t = 0.0
        self.notes: list[Note] = []
        self.lost: list = []                            # [seconds since, where on the course]: falls, for a moment
        self.flags: list = []                           # and checkpoints
        self.gained = 9.0                               # seconds since the clock was last given more
        self.stars = [kit.Spring(0.0, 300.0) for _ in range(3)]     # the stars you hold
        self.gem_pop = kit.Spring(0.0, 320.0)           # the last gem to be lit
        self.jolt = kit.Spring(0.0, 420.0)              # the stopwatch takes a knock
        self.mark_t, self.mark_on = 9.0, True           # the star on the stopwatch: since it came or went, and whether it is there
        self.ready_a = self.key_a = self.pad_a = self.touch_a = self.low_a = 0.0
        self.over_t = 0.0
        self.crowded = False                            # a narrow window: the words before a course need the level's place
        self.waited = 0.0                               # seconds a course has kept the player waiting
        self.tip: list | None = None                    # [name, words, seconds]
        self.tip_wait = TIP_GAP
        self.tips_done: set = set()                     # in this game
        self.uphill = 0.0                               # seconds spent rolling up a stream in vain
        self.marble = None

    # ------------------------------------------------------------------ where things are, for the pointer
    def _edges(self) -> tuple:
        cx = self.view.ui_size[0] / 2
        half = min(cx, 960.0) - MARGIN                  # a wide screen keeps it all near the middle
        return cx - half, cx + half

    def _button(self, key: str) -> tuple:
        right, h = self._edges()[1], self.view.ui_size[1]
        return right - BUTTON - (0.0 if key == "restart" else 2 * BUTTON + 22), h - 76.0

    def button_rect(self, key: str) -> pygame.Rect:
        x, y = self._button(key)
        return pygame.Rect(round(x - BUTTON), round(y - BUTTON), round(2 * BUTTON), round(2 * BUTTON))

    def pause_at(self) -> tuple[float, float, float]:
        """The pause button a touch screen gets: its middle and radius. It is beside the gems, or under them where there
        is no room for both."""
        return self._edges()[1] - BUTTON, 30.0 + BUTTON + (0.0 if self.view.ui_size[0] >= NARROW else 112.0), BUTTON

    def on_pause(self, at) -> bool:
        x, y, r = self.pause_at()
        return self.game.input.last_device == "touch" and math.dist(at, (x, y)) <= r + 10

    def _dial_at(self) -> tuple[float, float]:
        shake = 0.0 if self.view.calm else 7.0 * self.jolt.value
        return self.view.ui_size[0] / 2 + shake, DIAL_Y

    @property
    def _beside(self) -> float:
        """The room the pause button takes from the gems."""
        return (2 * BUTTON + 18) * self.touch_a if self.view.ui_size[0] >= NARROW else 0.0

    @property
    def _step(self) -> float:
        """From one gem to the next: closer where the stopwatch leaves less room."""
        room = self._edges()[1] - self.view.ui_size[0] / 2 - DIAL - 16 - 176 - self._beside
        return max(12.0, min(32.0, (room - 40) / self.game.total_gems))

    def _slots(self) -> tuple[float, float, float]:
        """The right-hand plate: its left edge, how wide it is, and how wide the part with the gems is."""
        n = self.game.total_gems
        gems = max(150.0, n * self._step + 40)
        w = gems + (0.0 if self.game.ta else 176.0)
        return self._edges()[1] - w - self._beside, w, gems

    def _slot(self, i: int) -> tuple[float, float]:
        x, _w, gems = self._slots()
        return x + gems / 2 + (i - (self.game.total_gems - 1) / 2) * self._step, 97.0

    # ------------------------------------------------------------------ what is counted so far
    @property
    def clock(self) -> float:
        """The seconds the stopwatch shows: what was won counts once it has got there."""
        return max(0.0, self.game.time_left - sum(n.worth for n in self.notes if not n.landed))

    @property
    def lit(self) -> int:
        """How many gems are lit."""
        return self.game.marble.collected - sum(1 for n in self.notes if not n.landed and not n.text)

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g = self.game
        if kind == "gem":
            at = self.view.screen(*physics.centre(kw["cell"]), 0.6) or self._dial_at()
            now = self.view.calm or g.time_left < 6.0           # with seconds to go, the clock is never late
            for n in (Note("", at, g.marble.collected - 1), Note(f"+{physics.GEM_BONUS:g} s", (at[0], at[1] - 34), None, physics.GEM_BONUS)):
                self.notes = [*self.notes[-7:], n]
                if now:
                    self._land(n)
        elif kind == "fall":
            self.lost = [*self.lost[-2:], [0.0, (*physics.centre(kw["cell"]), 0.3)]]
            self.jolt.velocity += 26.0
        elif kind == "flag":
            self.flags = [[0.0, (*physics.centre(kw["cell"]), 0.8)]]
        elif kind == "star":
            self.mark_t, self.mark_on = 0.0, kw["on"]

    def _land(self, n: Note) -> None:
        n.landed = True
        if n.worth:
            self.gained = 0.0
        else:
            self.gem_pop.velocity += 16.0

    def _fresh(self, marble) -> None:
        """Another go: nothing is on its way any more."""
        self.marble = marble
        self.notes, self.lost, self.flags = [], [], []
        self.gained = self.mark_t = 9.0
        self.mark_on = True
        self.over_t = self.uphill = 0.0
        self.tip, self.tip_wait = None, TIP_GAP
        for k, spring in enumerate(self.stars):
            spring.snap(float(k < self._held()))

    def _held(self) -> int:
        """The stars you would get, were you home now."""
        g = self.game
        return stars_for(self.clock, g.limit, self.lit, g.total_gems)

    def update(self, dt: float) -> None:
        g, calm = self.game, self.view.calm
        self.t += dt
        if g.marble is not self.marble:
            self._fresh(g.marble)
        self.gained += dt
        self.mark_t += dt
        for n in self.notes:
            n.age += dt
            if not n.landed and n.age >= HOLD + FLY:
                self._land(n)
        self.notes = [n for n in self.notes if n.age < (1.0 if calm and n.text else HOLD + FLY)]
        for it in (*self.lost, *self.flags):
            it[0] += dt
        self.lost, self.flags = ([it for it in them if it[0] < 1.4] for them in (self.lost, self.flags))
        held = self._held()
        for k, spring in enumerate(self.stars):
            on = float(k < held)
            if on > spring.target and not calm:
                spring.velocity += 14.0
            spring.target = on
            if calm:
                spring.snap(on)
        for spring in (*self.stars, self.gem_pop, self.jolt):
            spring.update(dt)
        device = g.input.last_device
        self.ready_a = kit.damp(self.ready_a, 1.0 if g.phase == "ready" else 0.0, 9, dt)
        self.key_a = kit.damp(self.key_a, 1.0 if device == "keyboard" else 0.0, 9, dt)
        self.pad_a = kit.damp(self.pad_a, 1.0 if device == "gamepad" else 0.0, 9, dt)
        self.touch_a = kit.damp(self.touch_a, 1.0 if device == "touch" else 0.0, 10, dt)
        self.low_a = kit.damp(self.low_a, 1.0 if g.time_left < 10 and g.phase in ("run", "ready", "fall") else 0.0, 7, dt)
        if g.over:
            self.over_t += dt
        self._teach(dt)

    # ------------------------------------------------------------------ hints, when they matter
    def _teach(self, dt: float) -> None:
        g = self.game
        self._against_a_stream(dt)
        if self.tip is not None:
            self.tip[2] += dt
            if self.tip[2] > TIP_TIME:
                self.tip, self.tip_wait = None, TIP_GAP
            elif g.phase not in ("run", "fall"):
                self.tip[2] = max(self.tip[2], TIP_TIME - 0.3)
            return
        self.tip_wait -= dt
        if g.phase != "run" or self.tip_wait > 0:
            return
        for tip, words in TIPS.items():
            if tip not in self.tips_done and self._wants(tip):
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

    def _against_a_stream(self, dt: float) -> None:
        g, mb = self.game, self.game.marble
        way = g.course.ramps.get((int(mb.x), int(mb.z))) if g.phase == "run" else None
        push = 0.0 if way is None else -(way[0] * g.want[0] + way[1] * g.want[1])
        self.uphill = self.uphill + dt if push > 0.5 else 0.0

    def _wants(self, tip: str) -> bool:
        g, mb = self.game, self.game.marble
        if tip == "soft":
            return g.falls >= 2
        if tip == "stream":
            return self.uphill > 0.9
        if g.ta:
            return False                                # no stars there, and starting over costs time
        share = g.time_left / g.limit
        if tip == "mark":
            return g._stars(g.idx) < 2 and STAR2_LEFT < share < STAR2_LEFT + 0.12
        if tip == "all":
            return g._stars(g.idx) < 3 and bool(mb.gems) and share > STAR2_LEFT + 0.15 and physics.way_home(g.course, mb.x, mb.z) > 0.8
        return share < STAR2_LEFT - 0.03 and g._stars(g.idx) > 0

    # ------------------------------------------------------------------ drawing
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        v = self.view
        W, H = v.ui_size
        c = gfx.begin_ui()
        self._veil(c, W, H)
        if v.show_hud:
            left, right = self._edges()
            self._tag(c, left)
            self._stopwatch(c)
            self._holding(c)
            if not (self.crowded and self.ready_a > 0.5):
                self._level(c, left + LEVEL, H - 34 - LEVEL)
            self._buttons(c)
            self._calls(c, W, H)
            self._flying(c)
            self._drag(c)
            self._before(c, W, H)
            self._told(c, W, H)
            self._title(c, W, H)
            if self.game.ta and self.game.phase in ("win", "next"):
                self._lap(c, W, H)
            elif self.game.phase in ("win", "lose"):
                self._end(c, W, H)
        c.end()

    def _veil(self, c, W: float, H: float) -> None:
        """The haze a new course comes up through, and the last one goes away in."""
        g = self.game
        a = 1.0 - ease(self.view.risen / VEIL)
        if g.phase == "next":
            a = max(a, ease((g.phase_t - 1.05) / 0.4))
        if a > 0.004:
            c.rect(0, 0, W, H, (*self.view.haze(g.idx), int(255 * a)))

    @staticmethod
    def plate(c, x: float, y: float, w: float, h: float, a: float = 1.0, radius: float = 26.0) -> None:
        radius = min(radius, h / 2)
        c.shadow(x, y, w, h, radius=radius, blur=26, color=(0, 0, 0, int(96 * a)))
        c.rect(x, y, w, h, kit.alpha(GLASS, a), radius=radius, border=1.6, border_color=(*BRASS, int(120 * a)))

    @staticmethod
    def _brass(c, x: float, y: float, r: float, thick: float = 6.0) -> None:
        """An instrument's case: dark enamel in a turned brass rim that catches the light."""
        c.shadow(x - r, y - r, 2 * r, 2 * r, radius=r, blur=26, color=(0, 0, 0, 120))
        c.circle(x, y, r - 1, (*GLASS[:3], 226))
        c.ring(x, y, r, thick, BRASS)
        c.arc(x, y, r - 1, thick - 2.5, math.radians(196), math.radians(284), BRASS_HI)
        c.arc(x, y, r, thick - 1, math.radians(24), math.radians(112), BRASS_LO)
        c.ring(x, y, r - thick, 1.4, (0, 0, 0, 90))

    # -- which course
    def _world(self) -> str:
        return art3d.LOOKS[art3d.WORLDS[self.game.course.world]].name

    def _label(self) -> str:
        g = self.game
        return f"COURSE {g.idx + 1} OF {NCOURSES}" if g.ta else f"COURSE {g.idx + 1}   ·   {self._world().upper()}"

    def _flight(self) -> float:
        """A new course's name: 0 while it stands in the middle, 1 once it is on its plate in the corner."""
        return 1.0 if self.view.calm else ease((self.view.risen - TITLE_FOR) / 0.42)

    def _tag(self, c, x: float) -> None:
        """The plate with the course's name, and what there is to beat."""
        g = self.game
        label, name = self._label(), g.course.name
        best = None if g.ta else g._best_time(g.idx)
        if g.ta:
            low = f"Total {fmt_time((g.ta_ms + (0 if g.phase == 'next' else g.run_time * 1000)) / 1000.0)}"
        else:
            low = "Not cleared yet" if best is None else f"Best {seconds(best)}"
        room = max(c.measure(label, 15, "semibold", 0.12), c.measure(low, 20, "semibold") + (190 if g.ta else 18), 190)
        w = max(c.measure(name, 34, "bold"), room) + 52
        k = self._flight()
        a = ease((k - 0.2) / 0.6)                       # it is there by the time the name is
        self.plate(c, x, 30, w, 124, a)
        c.text(label, x + 26, 60, 15, kit.alpha(BRASS_HI, a), weight="semibold", tracking=0.12)
        if k >= 1.0:
            c.text(name, x + 26, 100, 34, kit.TEXT, weight="bold")
        at = x + 26
        if g.ta:
            self._pips(c, at + 5, 130, 14.5, a=a)
            at += 12 * 14.5 + 16
        elif best is not None:                          # the mark it has on the stopwatch
            late = g.limit - self.clock > best and g.phase != "win"
            c.line(at + 2, 124, at + 2, 137, 4, kit.alpha(kit.TEXT, (0.35 if late else 1.0) * a))
            c.text(low, at + 16, 131, 20, kit.alpha(kit.FAINT if late else kit.DIM, a), weight="semibold", anchor="middle")
            return
        c.text(low, at, 131, 20, kit.alpha(kit.DIM, a), weight="semibold", anchor="middle")

    def _pips(self, c, x: float, y: float, step: float, r: float = 4.5, a: float = 1.0) -> None:
        """The twelve courses of a Time Attack: done, this one, and to come."""
        g = self.game
        done = g.idx + (g.phase in ("win", "next"))
        for i in range(NCOURSES):
            if i < done:
                c.circle(x + i * step, y, r, kit.alpha(GOLD, a))
            elif i == g.idx:
                c.ring(x + i * step, y, r + 1.5, 2.4, kit.alpha(kit.TEXT, a))
            else:
                c.circle(x + i * step, y, r - 1, kit.alpha(UNLIT, 1.3 * a))

    def _title(self, c, W: float, H: float) -> None:
        """A new course: its name comes up with it, and then goes to its plate."""
        k, t = self._flight(), self.view.risen
        if k >= 1.0 or self.game.phase not in ("intro", "ready", "run"):
            return
        g = self.game
        a, name = ease((t - 0.1) / 0.25), g.course.name
        w = c.measure(name, 34, "bold")
        size = 100 + (34 - 100) * k
        big = w * size / 34
        x0, y0 = W / 2 - w * 100 / 34 / 2, H * 0.46 + 14 * (1.0 - ease(t / 0.4))
        x1, y1 = self._edges()[0] + 26, 100.0
        x, y = x0 + (x1 - x0) * k, y0 + (y1 - y0) * k
        dark = (1.0 - k) * a
        c.shadow(x - 20, y - size * 0.8, big + 40, size * 0.9, radius=size * 0.4, blur=80, color=(6, 14, 16, int(150 * dark)), offset=(0, 0))
        c.text(name, x, y, size, kit.alpha(kit.TEXT, a), weight="bold", shadow=(0, 3, 16, (0, 0, 0, int(150 * dark))))
        c.text(self._label(), W / 2, y0 - 104, 24, kit.alpha(BRASS_HI, a * (1.0 - ease(k * 3))), weight="semibold", align="center", anchor="middle", tracking=0.2,
               shadow=(0, 2, 12, (0, 0, 0, int(190 * dark))))

    # -- the stopwatch
    def _turn(self, left: float) -> float:
        """Where on the ring ``left`` seconds are: it runs out clockwise from the top."""
        return math.radians(-90 + 360 * (1.0 - max(0.0, min(1.0, left / self.game.limit))))

    def _stopwatch(self, c) -> None:
        """The seconds left, in a ring that runs out. On it a star, where the second star is lost, and a mark where your
        best run was home."""
        g, calm = self.game, self.view.calm
        x, y = self._dial_at()
        left, r = self.clock, DIAL - 15
        low = self.low_a
        beat = 0.0 if calm else min(1.0, g.low_pulse / 0.3) * low
        if low > 0.02:
            c.glow(x, y, DIAL * (1.25 + 0.2 * beat), (255, 70, 50, int((70 + 70 * beat) * low)), softness=DIAL * 0.9)
        for dx, w, h in ((0.0, 26.0, 15.0), (0.0, 34.0, 8.0)):                     # its crown
            c.rect(x + dx - w / 2, y - DIAL - h - (0 if w < 30 else 9) + 3, w, h, BRASS if w < 30 else BRASS_HI, radius=4)
        self._brass(c, x, y, DIAL)
        c.ring(x, y, r + 4.5, 9, (255, 255, 255, 30))
        hand, top = self._turn(left), math.radians(270)
        tint = GOLD if g.ta or left >= g.limit * STAR2_LEFT else (255, 158, 84)
        tint = kit.mix(tint, RED, low)
        if left > 0:
            c.arc(x, y, r + 4.5, 9, hand, top - 0.03, tint)
            fresh = 1.0 - self.gained / 1.1
            if fresh > 0:                                                         # what a gem has just put back
                c.arc(x, y, r + 4.5, 9, hand, min(top - 0.03, self._turn(max(0.0, left - physics.GEM_BONUS))), kit.alpha(CYAN, ease(fresh * 1.6)))
        for age, _where in self.lost[-1:]:                                        # and what a fall has just taken
            c.arc(x, y, r + 4.5, 9, self._turn(left + physics.FALL_PENALTY), hand, kit.alpha(RED, ease((1.4 - age) / 0.6)))
        best = None if g.ta else g._best_time(g.idx)
        if best is not None and best < g.limit:
            self._across(c, x, y, r, self._turn(g.limit - best), 0.35 if g.limit - left > best else 1.0)
        c.circle(x + r * math.cos(hand), y + r * math.sin(hand), 7.5, kit.TEXT)
        if not g.ta:
            self._mark(c, x, y, r)
        colour = kit.mix(kit.mix(kit.TEXT, RED, (0.7 + 0.3 * beat) * low), CYAN, max(0.0, 1.0 - self.gained / 0.6))
        whole, part = f"{left:.1f}".split(".")
        big = 54 * (1.0 + 0.1 * beat + (0.0 if calm else 0.1 * max(0.0, 1.0 - self.gained / 0.35)))
        a, b = c.measure(whole, big, "bold"), c.measure("." + part, 30, "bold")
        base = y + big * 0.35
        c.text(whole, x - (a + b) / 2, base, big, colour, weight="bold")
        c.text("." + part, x - (a + b) / 2 + a, base, 30, kit.alpha(colour, 0.7), weight="bold")

    @staticmethod
    def _across(c, x: float, y: float, r: float, turn: float, a: float) -> None:
        """A mark across the ring."""
        ca, sa = math.cos(turn), math.sin(turn)
        c.line(x + ca * (r - 9), y + sa * (r - 9), x + ca * (r + 9), y + sa * (r + 9), 7, (*GLASS[:3], 200))
        c.line(x + ca * (r - 8), y + sa * (r - 8), x + ca * (r + 8), y + sa * (r + 8), 4, kit.alpha(kit.TEXT, a))

    def _mark(self, c, x: float, y: float, r: float) -> None:
        """The second star, on the ring for as long as it can be had. When the hand gets there it falls."""
        turn = self._turn(self.game.limit * STAR2_LEFT)
        sx, sy = x + math.cos(turn) * r, y + math.sin(turn) * r
        c.circle(sx, sy, 15, (*GLASS[:3], 255))
        t, calm = self.mark_t, self.view.calm
        if self.mark_on:
            self._star(c, sx, sy, 25 * (1.0 if calm else pop(t / 0.35)), GOLD)
            return
        self._star(c, sx, sy, 22, (120, 120, 120))
        if t < 0.8 and not calm:
            self._star(c, sx - 40 * t, sy - 70 * t + 560 * t * t, 25, kit.alpha(GOLD, ease((0.8 - t) / 0.4)), -7 * t)

    def _star(self, c, x: float, y: float, size: float, colour, turn: float = 0.0) -> None:
        r = self.icons.atlas["star"]
        c.sprite(self.icons.atlas, "star", x, y, scale=size / max(r.w, r.h), rotation=turn, color=colour)

    def star_row(self, c, x: float, y: float, n: int, size: float, step: float, dim: float = 1.0) -> None:
        for i in range(3):
            self._star(c, x + i * step, y, size, kit.alpha(GOLD, dim) if i < n else (255, 255, 255, int(56 * dim)))

    # -- what you hold
    def _holding(self, c) -> None:
        """The gems you have, and the stars you would get, were you home now."""
        g = self.game
        x, w, gems = self._slots()
        n, got = g.total_gems, self.lit
        self.plate(c, x, 30, w, 96)
        full = got >= n
        c.text("EVERY GEM" if full else f"{got} OF {n} GEM{'S' if n != 1 else ''}", x + gems / 2, 60, 15, BRASS_HI if full else kit.DIM, weight="semibold", align="center", tracking=0.12)
        for i in range(n):
            k = 1.0 + (0.5 * max(0.0, self.gem_pop.value) if i == got - 1 and not self.view.calm else 0.0)
            self.gem(c, *self._slot(i), self._step * 0.594 * k, i < got)
        if not g.ta:
            c.line(x + gems, 50, x + gems, 106, 1.4, (*BRASS, 80))
            mid = x + gems + (w - gems) / 2 - 3
            c.text("ON TRACK FOR", mid, 60, 15, kit.DIM, weight="semibold", align="center", tracking=0.12)
            for i, spring in enumerate(self.stars):
                k = max(0.0, spring.value)
                sx = mid + (i - 1) * 32
                self._star(c, sx, 96, 25, (255, 255, 255, 56))
                if k > 0.01:
                    self._star(c, sx, 96, 26 * k, kit.alpha(GOLD, min(1.0, k * 1.5)))

    @staticmethod
    def gem(c, x: float, y: float, s: float, lit: bool, a: float = 1.0) -> None:
        c.rect(x - s / 2, y - s / 2, s, s, kit.alpha(CYAN if lit else UNLIT, a), radius=s * 0.2, rotation=math.pi / 4)
        if lit:
            c.rect(x - s * 0.2, y - s * 0.35, s * 0.3, s * 0.3, kit.alpha((232, 254, 255), a), radius=s * 0.07, rotation=math.pi / 4)

    # -- below
    def _level(self, c, x: float, y: float) -> None:
        """A round level: its red bead rolls the way the garden leans."""
        r = LEVEL
        self._brass(c, x, y, r, 5.0)
        tx, tz = self.view.tilt
        for ring in (0.3, 0.62):
            c.ring(x, y, r * ring, 1.4, (255, 255, 255, 56))
        for k in range(4):
            ca, sa = math.cos(k * math.pi / 2), math.sin(k * math.pi / 2)
            c.line(x + ca * r * 0.7, y + sa * r * 0.7, x + ca * r * 0.82, y + sa * r * 0.82, 2.4, BRASS)
        dx, dy = tx * r * 0.62, tz * r * 0.62
        c.circle(x + dx + 2, y + dy + 4, 10, (0, 0, 0, 90))
        c.circle(x + dx, y + dy, 11, (226, 36, 66))
        c.circle(x + dx - 3.6, y + dy - 3.8, 3.2, (255, 220, 220))

    def _round(self, c, x: float, y: float, r: float, icon: str, key: str, a: float, over: float = 0.0) -> None:
        """A round button in the instruments' style, its key on a small badge."""
        c.shadow(x - r, y - r, 2 * r, 2 * r, radius=r, blur=20, color=(0, 0, 0, int(96 * a)))
        c.circle(x, y, r * (1 + 0.05 * over), kit.alpha(kit.mix(GLASS, (52, 70, 66, 230), over), a), border=1.8, border_color=(*kit.mix(BRASS, BRASS_HI, over), int((150 + 105 * over) * a)))
        self.icons.draw(c, icon, x, y, r * 0.95, kit.alpha(kit.TEXT, a))
        badge = a * max(self.key_a, self.pad_a)
        if key and badge > 0.02:
            w = max(28.0, c.measure(key, 16, "bold") + 16)
            c.rect(x + r * 0.72 - w / 2, y + r * 0.62, w, 26, kit.alpha((34, 46, 46, 250), badge), radius=8, border=1.4, border_color=(*BRASS, int(200 * badge)))
            c.text(key, x + r * 0.72, y + r * 0.62 + 13, 16, kit.alpha(kit.TEXT, badge), weight="bold", align="center", anchor="middle")

    def _buttons(self, c) -> None:
        g, inp = self.game, self.game.input
        pad = inp.last_device == "gamepad"
        for b in g._active_buttons():
            x, y = self._button(b.key)
            over = float(inp.last_device == "mouse" and self.button_rect(b.key).collidepoint(inp.mouse_pos))
            if b.key == "restart" and self.tip is not None and self.tip[0] == "again":
                k = 1.0 if self.view.calm else 0.5 + 0.5 * math.sin(self.t * 5)
                c.ring(x, y, BUTTON + 9 + 3 * k, 3, kit.alpha(GOLD, 0.4 + 0.6 * k))
            self._round(c, x, y, BUTTON * (1.0 - 0.1 * b.press), b.icon, ({"restart": "View", "levels": "Y"}[b.key] if pad else b.label), 1.0, over)
        if self.touch_a > 0.02:
            x, y, r = self.pause_at()
            self._round(c, x, y, r, "pause", "", self.touch_a)

    # -- what comes and goes
    def _flying(self, c) -> None:
        """What a gem gave you on its way to where it counts, and what a hole took."""
        calm = self.view.calm
        for n in self.notes:
            (x, y), k, a = n.at, 0.0, min(1.0, n.age / 0.06)
            size = 34.0 * (1.0 if calm else 1.0 + 0.4 * max(0.0, 1.0 - n.age / 0.14))
            if calm:
                a *= ease((1.0 - n.age) / 0.25)
            elif n.age > HOLD:
                k = ((n.age - HOLD) / FLY) ** 1.7
                hx, hy = self._dial_at() if n.home is None else self._slot(n.home)
                x, y = x + (hx - x) * k, y + (hy - y) * k + (90 if n.home is None else 40) * math.sin(math.pi * k)
                size *= 1.0 - 0.35 * k
            if n.text:
                self._float(c, n.text, x, y, size, CYAN, a)
            elif not calm:
                c.glow(x, y, size * 0.7, (*CYAN, int(90 * a)), softness=size * 0.7)
                self.gem(c, x, y, size * 0.72, True, a)
        for them, words, size, colour in ((self.flags, "Checkpoint", 30, GREEN), (self.lost, f"-{physics.FALL_PENALTY:g} s", 42, RED)):
            for age, where in them:
                at = self.view.screen(*where)
                if at is not None:
                    up = 64 + (0.0 if calm else 44 * (1.0 - (1.0 - age / 1.4) ** 2))
                    self._float(c, words, at[0], max(at[1] - up, 40.0), size, colour, min(1.0, age / 0.08) * ease((1.4 - age) / 0.4))

    @staticmethod
    def _float(c, text: str, x: float, y: float, size: float, colour, a: float) -> None:
        w, h = c.measure(text, size, "bold") + size, size * 1.35
        c.rect(x - w / 2, y - h / 2, w, h, (*GLASS[:3], int(176 * a)), radius=h / 2)
        c.text(text, x, y, size, kit.alpha(colour, a), weight="bold", align="center", anchor="middle")

    def _drag(self, c) -> None:
        """Where a finger or the mouse went down, and how far it leans the garden."""
        g = self.game
        if g.drag is None or g.over:
            return
        (x, y), r = g.drag
        c.circle(x, y, r, (*GLASS[:3], 64))
        c.ring(x, y, r, 3, (*BRASS_HI, 150))
        c.ring(x, y, r * 0.1, 2, (255, 255, 255, 120))
        kx, ky = x + g.want[0] * r, y + g.want[1] * r
        c.line(x, y, kx, ky, 5, (255, 255, 255, 80))
        c.circle(kx, ky, 28, (*BRASS_LO, 210))
        c.circle(kx, ky, 25, (255, 255, 255, 220))

    # ------------------------------------------------------------------ before you tilt
    def _thing(self, what: str) -> tuple | None:
        """Where the nearest one of these is: a point on the course, and how high to point at it."""
        course = self.game.course
        cells = {"cup": [course.exit], "gem": course.gems, "hole": course.holes, "stream": course.ramps, "plate": course.pads, "flag": course.flags}.get(what)
        spots = [(b.x, b.z) for b in self.game.marble.bumpers] if what == "stool" else [physics.centre(q) for q in cells]
        if not spots:
            return None
        start = physics.centre(course.start)
        x, z = min(spots, key=lambda q: (math.dist(q, start), q))
        return x, z, {"stool": 0.5, "gem": 0.4, "flag": 0.3}.get(what, 0.0)

    def _calls(self, c, W: float, H: float) -> None:
        """What is new on this course, each with a line to where it lies."""
        g = self.game
        a = self.ready_a * ease((self._flight() - 0.9) / 0.1)
        if a <= 0.02 or g.ta or g._stars(g.idx):
            return
        for what, words in CALLS.get(g.idx, ()):
            spot = self._thing(what)
            at = self.view.screen(*spot) if spot is not None else None
            if at is None:
                continue
            x, y = at
            side = 1 if x < W / 2 else -1
            half = (c.measure(words, 25, "semibold") + 52) / 2
            up = -1 if y > H * 0.34 else 1
            lx = max(half + 20, min(W - half - 20, x + side * (half * 0.55 + 44)))
            ly = y + up * (96 if self.view.calm else 88 + 8 * a)
            ex, ey = lx - side * half * 0.4, ly - up * 27        # the edge of the label
            c.line(x, y, ex, ey, 7, (*GLASS[:3], int(150 * a)))
            c.line(x, y, ex, ey, 3, kit.alpha(BRASS_HI, a))
            c.circle(x, y, 8, kit.alpha(BRASS_HI, a))
            self._pill(c, words, lx, ly, a, strong=True)

    def _before(self, c, W: float, H: float) -> None:
        """While the clock waits: what the stars are for, and how to tilt."""
        g, a = self.game, self.ready_a
        if a <= 0.02:
            return
        keys = controls(g.input.last_device)
        words = "The clock starts when you tilt"
        size = 22.0
        if g.ta:
            facts = [("flag", f"All {NCOURSES} in a row"), ("timer", "Fastest total wins"), ("restart", "Starting over keeps the time")] if g.idx == 0 else []
        else:
            facts = [("star", what) for what in goals(g.course)]
        left = self._edges()[0]
        stop = self._button("restart" if g.ta else "levels")[0] - BUTTON - 16          # where the buttons begin
        room = stop - left - 72

        def low_w() -> float:
            return c.measure(words, size, "semibold") + 4 + sum(self._key_width(c, k, lab, 19) for k, lab in keys)

        def top_w() -> float:
            return sum(80 + c.measure(what, 24, "semibold") for _i, what in facts) - 40

        if low_w() > room:                              # a narrow window: the mouse can be found without us
            keys = keys[:2]
        while g.ta and len(facts) > 1 and top_w() > room:
            facts.pop()
        low, top = low_w(), top_w()
        w, h = max(low, top) + 72, 112.0 if facts else 60.0
        mid = min(W / 2, stop - w / 2)
        self.crowded = mid - w / 2 < left + 2 * LEVEL + 12
        y = H - 26 - h + (0 if self.view.calm else 26 * (1 - a))
        self.plate(c, mid - w / 2, y, w, h, a)
        if facts:
            x, won = mid - top / 2, 0 if g.ta else g._stars(g.idx)
            for i, (icon, what) in enumerate(facts):
                if icon == "star":
                    self._star(c, x + 14, y + 36, 28, kit.alpha(GOLD, a) if i < won else kit.alpha((255, 255, 255, 84), a))
                else:
                    self.icons.draw(c, icon, x + 14, y + 36, 26, kit.alpha(BRASS_HI, a))
                c.text(what, x + 40, y + 36, 24, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
                x += 80 + c.measure(what, 24, "semibold")
        x, y = mid - low / 2, y + h - (34 if facts else 30)
        beat = 1.0 if self.view.calm else 0.8 + 0.2 * math.sin(self.t * 4)
        c.text(words, x, y, size, kit.alpha(BRASS_HI, a * beat), weight="semibold", anchor="middle")
        x += c.measure(words, size, "semibold") + 26
        for key, label in keys:
            x += self._key(c, x, y, key, label, 19, a)

    @staticmethod
    def _key_width(c, key: str, label: str, size: float) -> float:
        return max(c.measure(key, size - 2, "semibold") + 18, size + 12) + 10 + c.measure(label, size) + 22

    def _key(self, c, x: float, y: float, key: str, label: str, size: float, a: float) -> float:
        """A key and what it does, centred on ``y``; returns how wide it is."""
        kw, h = max(c.measure(key, size - 2, "semibold") + 18, size + 12), size + 12
        c.rect(x, y - h / 2, kw, h, (255, 255, 255, int(34 * a)), radius=8, border=1.2, border_color=(255, 255, 255, int(64 * a)))
        c.text(key, x + kw / 2, y, size - 2, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
        c.text(label, x + kw + 10, y, size, kit.alpha(kit.DIM, a), anchor="middle")
        return self._key_width(c, key, label, size)

    def _pill(self, c, text: str, cx: float, y: float, a: float, size: float = 25.0, strong: bool = False, key: str = "") -> None:
        if a <= 0.01:
            return
        kw = max(c.measure(key, size - 5, "bold") + 18, size + 6) + 14 if key else 0.0
        w, h = c.measure(text, size, "semibold") + 52 + kw, size + 27
        x = cx - w / 2
        self.plate(c, x, y - h / 2, w, h, a, radius=h / 2)
        if key:
            c.rect(x + 18, y - size * 0.62, kw - 14, size * 1.24, (255, 255, 255, int(34 * a)), radius=8, border=1.2, border_color=(255, 255, 255, int(70 * a)))
            c.text(key, x + 18 + (kw - 14) / 2, y, size - 5, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        c.text(text, x + 26 + kw, y, size, kit.alpha(kit.TEXT if strong else (214, 220, 226), a), weight="semibold", anchor="middle")

    def _told(self, c, W: float, H: float) -> None:
        """A hint, and whatever the game has to say."""
        g = self.game
        if self.tip is not None:
            name, words, t = self.tip
            a = min(1.0, t / 0.2, (TIP_TIME - t) / 0.3)
            y = H - 62 + (0 if self.view.calm else 16 * (1.0 - ease(t / 0.25)))
            self._pill(c, words, W / 2, y, a, strong=True, key=restart_key(g.input.last_device) if name == "again" else "")
        if g.toast_t > 0:
            self._pill(c, g.toast, W / 2, H - 176, min(1.0, g.toast_t / 0.4), strong=True)

    # ------------------------------------------------------------------ the end of a course
    def _shown(self, t: float) -> float:
        """How much of a closing panel there is: it comes once the cup (or the bell) has had its moment, and makes way
        for the results."""
        return ease((t - 0.4) / 0.25) * ease(1.0 - self.over_t / 0.12)

    def _end(self, c, W: float, H: float) -> None:
        g = self.game
        won = g.phase == "win"
        t = g.win_t if won else g.phase_t
        a = self._shown(t)
        if a <= 0.004:
            return
        c.rect(0, 0, W, H, (4, 10, 12, int(110 * a)))
        w, h = 900.0, 452.0 if won else 404.0
        x, y = W / 2 - w / 2, H * 0.52 - h / 2 + (0 if self.view.calm else 30 * (1.0 - a))
        self.plate(c, x, y, w, h, a, radius=34)
        head = f"COURSE {g.idx + 1}{f' OF {NCOURSES}' if g.ta else ''}   ·   {g.course.name.upper()}"
        c.text(head, W / 2, y + 52, 17, kit.alpha(BRASS_HI, a), weight="semibold", align="center", tracking=0.16)
        title, tip = g.ending()
        c.text(title, W / 2, y + 120, 68, kit.alpha(kit.mix(CUP, (255, 255, 255), 0.35) if won else kit.TEXT, a), weight="bold", align="center")
        c.text(tip, W / 2, y + 164, kit.fit_text(c, tip, w - 80, 26, "semibold", 18), kit.alpha((214, 222, 222), a), weight="semibold", align="center")
        (self._award if won else self._track)(c, W / 2, y, t, a)
        if t > SKIP_AFTER and not g.over:
            self._go_on(c, W / 2, y + h + 48, a * ease((t - SKIP_AFTER) / 0.3))

    def _go_on(self, c, cx: float, y: float, a: float) -> None:
        device = self.game.input.last_device
        on = {"touch": "Tap to go on", "mouse": "Click to go on", "gamepad": "Press A to go on"}.get(device, "Press any key to go on")
        key = restart_key(device)
        w = c.measure(on, 24, "semibold") + (30 + self._key_width(c, key, "Start over", 20) - 22 if key else 0.0)
        self.plate(c, cx - w / 2 - 30, y - 27, w + 60, 54, a, radius=27)
        c.text(on, cx - w / 2, y, 24, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
        if key:
            self._key(c, cx - w / 2 + c.measure(on, 24, "semibold") + 30, y, key, "Start over", 20, a)

    def _award(self, c, cx: float, y: float, t: float, a: float) -> None:
        """The three stars, one after another, with what each was for; then your time."""
        g, d, calm = self.game, self.game.done, self.view.calm
        need, total = star_time(g.limit), g.total_gems
        words = (("Home", ""), (f"{g.time_left:.1f} s left", "" if d["stars"] > 1 else f"{need:g} s needed"),
                 ("Every gem" if d["got"] >= total else f"{d['got']} of {total} gems", "" if d["stars"] > 2 else "All needed" if d["got"] < total else "Only with the second star"))
        for i, (what, short) in enumerate(words):
            x, sy = cx + (i - 1) * 236, y + 248 - (8 if i == 1 else 0)
            won, since = i < d["stars"], t - STARS_AT[i]
            self._star(c, x, sy, 104, kit.alpha((255, 255, 255, 38), a))
            if won and since > 0:
                k = 1.0 if calm else pop(since / 0.32)
                if not calm and since < 0.6:
                    c.glow(x, sy, 70, (*GOLD, int(130 * a * (1.0 - since / 0.6))), softness=80)
                    for j in range(10):                 # it throws a few sparks
                        ca, far = j * math.tau / 10 + 0.3, 46 + 70 * (1.0 - (1.0 - since / 0.6) ** 2)
                        c.circle(x + math.cos(ca) * far, sy + math.sin(ca) * far, 4 * (1.0 - since / 0.6) + 0.5, kit.alpha(BRASS_HI, a * (1.0 - since / 0.6)))
                self._star(c, x, sy, 108 * k, kit.alpha(GOLD, a * min(1.0, since / 0.08)))
            said = a * ease((since + 0.1) / 0.2)
            c.text(what, x, y + 334, 25, kit.alpha(kit.TEXT if won else kit.DIM, said), weight="semibold", align="center", anchor="middle")
            if short:
                c.text(short, x, y + 362, 19, kit.alpha(kit.FAINT, said), weight="semibold", align="center", anchor="middle")
        k = a * ease((t - STARS_AT[2] - 0.35) / 0.25)
        if k > 0.004:
            time = seconds(d["used"])
            old = "New best" if d["new_best"] else f"Best {seconds(d['before'])}"
            tw, ow = c.measure(time, 32, "bold"), c.measure(old, 21, "bold" if d["new_best"] else "semibold")
            x = cx - (36 + tw + 28 + ow + 28 * d["new_best"]) / 2
            self.icons.draw(c, "timer", x + 14, y + 410, 28, kit.alpha(BRASS_HI, k))
            c.text(time, x + 38, y + 410, 32, kit.alpha(kit.TEXT, k), weight="bold", anchor="middle")
            x += 38 + tw + 26
            if d["new_best"]:
                size = 1.0 if calm else pop((t - STARS_AT[2] - 0.35) / 0.3)
                c.rect(x + (ow + 28) * (1 - size) / 2, y + 410 - 19 * size, (ow + 28) * size, 38 * size, kit.alpha(GOLD, k), radius=19)
                c.text(old, x + 14 + ow / 2, y + 410, 21 * size, kit.alpha(kit.INK, k), weight="bold", align="center", anchor="middle")
            else:
                c.text(old, x, y + 410, 21, kit.alpha(kit.DIM, k), weight="semibold", anchor="middle")

    def _track(self, c, cx: float, y: float, t: float, a: float) -> None:
        """How far you got: the way to the cup laid out straight, with the gems along it."""
        g, mb = self.game, self.game.marble
        way = physics.way_home(g.course, mb.x, mb.z)
        x0, x1, ty = cx - 330, cx + 330, y + 256
        c.line(x0, ty, x1, ty, 10, (255, 255, 255, int(34 * a)))
        k = way * (1.0 if self.view.calm else ease((t - 0.7) / 0.9))
        c.line(x0, ty, x0 + (x1 - x0) * k, ty, 10, kit.alpha(BRASS, a))
        c.circle(x0, ty, 13, kit.alpha((206, 204, 194), a))
        c.circle(x1, ty, 21, kit.alpha(CUP, a), border=5, border_color=kit.alpha(BRASS_LO, a))
        for cell in g.course.gems:
            self.gem(c, x0 + (x1 - x0) * physics.way_home(g.course, *physics.centre(cell)), ty - 32, 15, cell not in mb.gems, a)
        mx = x0 + (x1 - x0) * k
        c.circle(mx + 2, ty + 5, 17, (0, 0, 0, int(90 * a)))
        c.circle(mx, ty, 17, kit.alpha((226, 36, 66), a))
        c.circle(mx - 5, ty - 6, 4.5, kit.alpha((255, 220, 220), a))
        c.text(f"{round(k * 100)}%", mx, ty + 44, 25, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        got, n = mb.collected, g.total_gems
        facts = [f"{got} of {n} gems", "No falls" if not g.falls else f"{g.falls} fall{'s' if g.falls > 1 else ''}"]
        if g.ta:
            facts.append(f"Total {seconds((g.ta_ms + g.run_time * 1000) / 1000.0)}")
        c.text("      ".join(facts), cx, y + 358, 22, kit.alpha(kit.DIM, a), weight="semibold", align="center", anchor="middle")

    def _lap(self, c, W: float, H: float) -> None:
        """Time Attack: a course is done, and on to the next. It stays until the clouds have closed."""
        g = self.game
        t = g.win_t if g.phase == "win" else 9.0
        a = self._shown(t) * (1.0 - ease((g.phase_t - 1.2) / 0.25) if g.phase == "next" else 1.0)
        if a <= 0.004 or g.done is None:
            return
        used = g.done["used"]
        total = g.ta_ms / 1000.0 + (used if g.phase == "win" else 0.0)
        name = f"{g.course.name} clear"
        w = max(c.measure(name, 58, "bold") + 120, 560.0)
        y = H * 0.46 - 120 + (0 if self.view.calm else 24 * (1.0 - a))
        self.plate(c, W / 2 - w / 2, y, w, 236, a, radius=34)
        c.text(name, W / 2, y + 78, 58, kit.alpha(kit.mix(CUP, (255, 255, 255), 0.35), a), weight="bold", align="center")
        for side, label, value in ((-1, "This course", seconds(used)), (1, "Total", seconds(total))):
            c.text(value, W / 2 + side * 118, y + 134, 36, kit.alpha(kit.TEXT, a), weight="bold", align="center")
            c.text(label, W / 2 + side * 118, y + 162, 19, kit.alpha(kit.DIM, a), weight="semibold", align="center")
        self._pips(c, W / 2 - 5.5 * 26, y + 202, 26, 7, a)

    # ------------------------------------------------------------------ a course still being made
    def loading(self, gfx, dt: float) -> None:
        """Only when a course is opened in the first moments: its picture, its name, and three lights taking turns."""
        g = self.game
        self.t += dt
        self.waited += dt
        a = ease((self.waited - 0.12) / 0.25)           # a wait of a few frames is no reason for words
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        c.rect(0, 0, W, H, self.view.haze(g.idx))
        self.view.menu.picture(c, g.idx, W, H, 1.0 - 0.4 * a)
        cx = W * 0.27
        c.text(self._label(), cx, H * 0.42, 22, kit.alpha(BRASS_HI, a), weight="semibold", align="center", anchor="middle", tracking=0.2)
        c.text(g.course.name, cx, H * 0.42 + 58, kit.fit_text(c, g.course.name, W * 0.46, 72), kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        for i in range(3):
            k = 0.35 + 0.65 * max(0.0, math.sin(self.t * 5 - i * 0.8))
            c.circle(cx + (i - 1) * 34, H * 0.42 + 140, 7, kit.alpha(GEM, k * a))
        c.end()
