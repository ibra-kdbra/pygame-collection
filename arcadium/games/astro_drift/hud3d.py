"""Astro Drift's interface in the engine window, in UI pixels (1080 tall).

The sky has no edge: past the lamps it only repeats itself, and what is seen there is really on the other side. So that is where
everything is told: over the field are your score, your ships, the jump and where you are, with the radio between them, and hints
and notices are under it. No rock ever hides behind a word, in any window.

On the field there are only points beside what was hit, a few large words between two waves, which step aside (``_room``) as soon as
anything is under them, and the names of saucers you have not met yet.

The jump has a dial. Its red part is how often a jump goes wrong, and grows from wave to wave; when you jump, the needle spins, and
where it stops is what happened.

When a run is over a panel tells how it went: the way you flew, stop by stop, with what your ships were lost to and which saucers
you got, or how the multiplier of three quiet minutes climbed. Everything that is pictured is the thing itself (``portraits3d``).

For fingers there are two buttons, and one for a pause; a finger anywhere else steers the ship to it. This only reads the game's
state; moments it should react to arrive through ``event``. With reduced motion nothing flies, spins or pops: things are simply
there, or not.
"""

from __future__ import annotations

import functools
import math
import random
from typing import NamedTuple

from ...config import HEIGHT, WIDTH
from ...shell import kit
from . import art3d
from .game import CHARACTERS, EXTRA_LIFE_EVERY, JUMP_COOLDOWN, JUMP_TIME, MULT_MOST, NEARLY, ROCKS, SKIP_AFTER, ZEN_SECONDS, character, count
from .shapes import wrapped_delta

LIME, RED, WARM, GOLD = (190, 255, 104), (255, 104, 104), (255, 250, 238), (255, 210, 104)
SOFT = (200, 206, 224)          # words of the second rank
GLASS = (9, 11, 22, 214)
UNLIT = (255, 255, 255, 46)
MARGIN, NARROW = 40.0, 1200.0   # a window with less width than this has everything in two rows
ROW = 72.0                      # how high a row over the field is
FIRE_R, JUMP_R, PAUSE_R = 84.0, 62.0, 29.0      # how large the buttons are
POINTS, WORDS = 0.9, 1.3        # seconds points show, and words
WAIT = 0.35                     # seconds before anybody is told that it takes a moment
DIAL = 30.0                     # how large the jump's dial is
SPINS, STOPS = 2.6, 0.45        # how often its needle goes round during a jump, and seconds it takes to stop
SHIP = ((15, 0), (-10, 10), (-5, 0), (-10, -10))
CARDS_FOR = 3                   # the drawings before the first move: for so many games of each mode
MEET, MEET_TIMES = 3.4, 2       # seconds a saucer of a new kind is introduced, and in how many games
FOES = {"big": ("Large saucer", "200 points. Fires anywhere"), "little": ("Small saucer", "1,000 points. Aims at you")}
TIPS = ("risk", "jump", "brake", "shots")       # hints for when they matter, each shown twice at most, ever
TIP_TIME, TIP_GAP, TIP_TIMES = 5.0, 4.0, 2
PANEL, TALL = (1200.0, 668.0), (724.0, 912.0)   # how a run went: beside each other, or below each other in a narrow window
FROM = 0.9                      # seconds after the last ship it comes up


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def pop(age: float, life: float = 0.4) -> float:
    """A bump that is over after ``life`` seconds, from 1 down to 0 (nothing before it begins)."""
    k = max(0.0, 1.0 - age / life) if age >= 0.0 else 0.0
    return k * k


def buttons(ui_size) -> dict:
    """Where the buttons for fingers are: {name: (x, y, radius)}."""
    w, h = ui_size
    return {"fire": (w - 150.0, h - 180.0, FIRE_R), "jump": (w - 340.0, h - 118.0, JUMP_R)}


def jump_key(device: str) -> str:
    return {"touch": "The jump button", "gamepad": "X"}.get(device, "K")


def restart_key(device: str) -> str:
    return {"keyboard": "R", "gamepad": "View"}.get(device, "")


class Frame(NamedTuple):
    """Where the field is in a window, in UI pixels."""

    top: float                      # its far edge and its near one
    bottom: float
    left: float                     # its sides, half way down
    right: float


@functools.lru_cache(maxsize=16)
def frame(size: tuple) -> Frame:
    w, h = size
    cam = art3d.camera(w / h)
    f = [art3d.on_screen(cam, w / h, *p) for p in ((WIDTH / 2, 0), (WIDTH / 2, HEIGHT), (0, HEIGHT / 2), (WIDTH, HEIGHT / 2))]
    return Frame(f[0][1] * h, f[1][1] * h, f[2][0] * w, f[3][0] * w)


# ---------------------------------------------------------------------------- small drawings
def ship(c, x: float, y: float, size: float, colour, turn: float = -math.pi / 2) -> None:
    """Your ship's outline, nose up unless it is turned."""
    ca, sa = math.cos(turn), math.sin(turn)
    pts = [(x + (px * ca - py * sa) * 0.95 * size, y + (px * sa + py * ca) * 0.95 * size) for px, py in SHIP]
    for a, b in zip(pts, pts[1:] + pts[:1], strict=True):
        c.line(*a, *b, 2.6 * size, colour)


def dial(c, x: float, y: float, r: float, risk: float, needle: float, a: float, hot: float = 0.0, shine: float = 0.0) -> None:
    """The wheel a jump depends on: its red part, at the bottom, is how often one goes wrong."""
    half = max(0.02, risk) * math.pi
    c.circle(x, y, r, (0, 0, 0, int(130 * a)))
    c.arc(x, y, r * 0.66, r * 0.24, math.pi / 2 + half, math.pi / 2 + math.tau - half, kit.alpha((255, 255, 255, 52 + int(90 * shine)), a))
    c.arc(x, y, r * 0.66, r * (0.24 + 0.10 * hot), math.pi / 2 - half, math.pi / 2 + half, kit.alpha(RED, a), 1.1 + 0.8 * hot)
    c.line(x, y, x + math.cos(needle) * r * 0.70, y + math.sin(needle) * r * 0.70, max(1.6, r * 0.10), kit.alpha(kit.TEXT, a), 1.1)
    c.circle(x, y, r * 0.13, kit.alpha(kit.TEXT, a))


class Note:
    """Points or words, where they belong on the field."""

    __slots__ = ("x", "y", "text", "colour", "size", "age", "life")

    def __init__(self, x, y, text, colour, size, life):
        self.x, self.y, self.text, self.colour, self.size, self.age, self.life = x, y, text, colour, size, 0.0, life


class Hud:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.icons = host.gfx.icons
        g, calm = self.game, view.calm
        self.t = self.seen = 0.0                        # seconds since it was made, and since the sky was first shown
        self.notes: list[Note] = []
        self.shown = float(g.score)                     # the score as it counts up
        self.since = dict.fromkeys(("ship", "mult", "halved", "lost", "ready", "best", "failed"), 9.0)          # seconds since each last changed
        self.mult = g.mult
        self.charged = True
        self.spin: list | None = None                   # the needle on its way: [where it starts, where it stops (None: nobody knows yet), seconds]
        self.rest = -math.pi / 2                        # and where it is otherwise
        self.dice = random.Random(17)
        self.news: list | None = None                   # large words on the field: [words, a line under them, colour, seconds, how long]
        self.wire: list | None = None                   # what the radio says, over the field: the same
        self.waiting: list = []                         # and what it will say next
        self.whole = 1.0                                # how much there was to break in this wave
        self.ready_a, self.touch_a = 1.0 if calm else 0.0, 0.0
        self.waited = 0.0
        self.free: dict = {}                            # how much of what is said on the field shows: less while something is under it
        self.meet: list | None = None                   # a saucer of a kind that is new: [the saucer, seconds, seconds since it was gone]
        self.beside = "over"                            # on which side of it that is said
        met = self._saved("met")
        self.strange = {k for k in FOES if self._times(met, k) < MEET_TIMES}
        self.tip: list | None = None                    # [name, words, seconds]
        self.tip_wait, self.tip_a = TIP_GAP, 1.0
        self.tips_done: set = set()                     # in this game
        self.fast = self.full = 0.0                     # seconds the ship has been fast without a brake, and has had all its shots out
        self.cards = self._times(self._saved("shown"), self.mode) < CARDS_FOR
        self.lift = 0.0                                 # how high the trophy notices are that are up just now,
        self.sill: float | None = None                  # and how far over the lower edge of the window they begin
        self.gone = 0.0                                 # seconds since the results took over
        self.wide = 0.0                                 # how wide the score is

    # ------------------------------------------------------------------ what is remembered from game to game
    def _saved(self, what: str) -> dict:
        got = self.game.data.get(what)
        return got if isinstance(got, dict) else {}

    @staticmethod
    def _times(saved: dict, key: str) -> int:
        n = saved.get(key, 0)
        return n if isinstance(n, int) else 0

    def _count(self, what: str, key: str) -> None:
        saved = self._saved(what)
        saved[key] = self._times(saved, key) + 1
        self.game.data[what] = saved
        self.game.save()

    @property
    def mode(self) -> str:
        return "Daily challenge" if self.game.daily else self.game.mode or "Classic"

    # ------------------------------------------------------------------ where things are
    @property
    def narrow(self) -> bool:
        return self.view.ui_size[0] < NARROW

    @property
    def frame(self) -> Frame:
        return frame(tuple(self.view.ui_size))

    def _edges(self) -> tuple[float, float]:
        cx = self.view.ui_size[0] / 2
        half = min(cx, 960.0) - (24.0 if self.narrow else MARGIN)       # a wide screen keeps it all near the middle
        return cx - half, cx + half

    @property
    def k(self) -> float:
        """How large everything over the field is: there is more room there in a tall window."""
        if self.narrow:
            return min(1.15, self.view.ui_size[0] / 700.0)
        return max(1.0, min(1.22, (self.frame.top - 4.0) / ROW))

    @property
    def rows(self) -> int:
        return 2 if self.narrow else 1

    @property
    def top(self) -> float:
        """Where the first row begins."""
        return max(1.0, min(40.0, (self.frame.top - self.rows * ROW * self.k) * 0.4))

    @property
    def low(self) -> float:
        """And where the last one ends."""
        return self.top + self.rows * ROW * self.k

    @property
    def near(self) -> float:
        """How large what is on the field is written: the whole of it is smaller in a narrow window."""
        f = self.frame
        return max(0.62, min(1.0, (f.right - f.left) / 1600.0))

    def pause_at(self) -> tuple[float, float, float]:
        """The pause button a touch screen gets: its middle and radius."""
        return self._edges()[1] - PAUSE_R, self.top + ROW * self.k / 2, PAUSE_R

    def button_at(self, pos) -> str | None:
        """Which button is under a finger."""
        x, y, r = self.pause_at()
        if self.game.input.last_device == "touch" and not self.game.over and math.dist(pos, (x, y)) <= r + 12:
            return "pause"
        for name, (x, y, r) in buttons(self.view.ui_size).items():
            if math.hypot(pos[0] - x, pos[1] - y) <= r + 12:
                return name
        return None

    @property
    def told(self) -> int:
        """How many trophy notices are up: they are under the field."""
        return sum(bool(it[-1]) for it in self.game.app.toasts.items)

    def notices(self) -> float:
        """How far over the lower edge of the window they begin: under the field, or under the panel of a finished run, and never
        over the button that jumps."""
        g, (W, H) = self.game, self.view.ui_size
        if g.over and g.over_t > FROM - 0.3:
            _x, y, _w, h = self._panel()
            return max(4.0, (H - y - h - 25.0 - (max(1, self.told) * 98.0 - 12.0)) / 2)
        x, y, r = buttons((W, H))["jump"]
        if g.input.last_device == "touch" and x - r < W / 2 + 190.0:
            return H - y + r + 12.0
        return max(4.0, (H - self.frame.bottom - 86.0) / 2)

    def _panel(self) -> tuple[float, float, float, float]:
        """Where the panel about a finished run is: x, y, width and height."""
        W, H = self.view.ui_size
        w, h = PANEL if PANEL[0] + 40 <= W else TALL
        w = min(w, W - 40)
        return W / 2 - w / 2, max(30.0, (H - h) / 2 - 40.0 - max(0.0, self.lift - 98.0)), w, h

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g, calm = self.game, self.view.calm
        if kind == "points":
            self._note(kw["x"], kw["y"], f"+{kw['points']:,}", kw["colour"], 22.0 if kw["points"] < 100 else 28.0 if kw["points"] < 200 else 36.0, POINTS)
        elif kind == "jump":
            self.spin = [self.rest, None, 0.0]
            self.full = self.fast = 0.0
            if self.tip is not None and self.tip[0] == "jump":
                self.tip[2] = max(self.tip[2], TIP_TIME - 0.3)
        elif kind == "arrive":
            self._stop(math.pi / 2 + math.pi * (1 + 0.8 * (1 - g.jump_risk) * self.dice.uniform(-1, 1)))
        elif kind == "failed":
            self._stop(math.pi / 2 + math.pi * g.jump_risk * 0.7 * self.dice.uniform(-1, 1))
            self.since["failed"] = 0.0
            self._note(kw["x"], kw["y"], "Jump failed", RED, 28.0, WORDS)
        elif kind == "ship":
            self.since["ship"] = 0.0
            self.say("Another ship", f"the next at {g.next_life:,}", LIME, 2.4)
        elif kind == "lost":
            self.since["lost"], self.fast, self.full = 0.0, 0.0, 0.0
            left = g.lives - 1
            if g.zen:
                return
            if left > 0:
                self.say("Last ship" if left == 1 else f"{left} ships left", "", RED, 2.4, now=True)
            else:
                self.news, self.wire, self.waiting, self.tip, self.meet = None, None, [], None, None
        elif kind == "halved":
            self.since["halved"] = 0.0
            self.say(f"×{kw['old']:.1f} to ×{g.mult:.1f}", "a lost ship halves it", RED, 2.6, now=True)
        elif kind == "best":
            self.since["best"] = 0.0
            self.say("New best" if g.daily is None else "Today's best", "", GOLD, 2.6)
        elif kind == "clear":
            self.news = [f"Wave {g.wave} clear", f"NO SHIP LOST  +{kw['bonus']:,}" if kw["bonus"] else "", LIME, 0.0, 1.8]
        elif kind == "place":                           # (it says which wave comes next as well)
            self.news = [self.view.look.name, f"WAVE {kw['wave']}", self._accent(), 0.0, 2.6]
        elif kind == "go":
            self._count("shown", self.mode)
            self.whole = self._weight()
            self.news = [self.view.look.name, "THREE MINUTES, AND NO SAUCERS", self._accent(), 0.0, 3.0] if g.zen else [f"Wave {g.wave}", self.view.look.name.upper(), self._accent(), 0.0, 2.2]
        elif kind == "wave":
            self.whole = self._weight()
            if g.started and (self.news is None or not self.news[1].startswith("WAVE")):
                self.news = [f"Wave {g.wave}", CHARACTERS[character(g.wave)].upper(), self._accent(), 0.0, 1.9]
        if calm and self.spin is not None and self.spin[1] is None:
            self.spin = None

    def _stop(self, at: float) -> None:
        """The needle knows now where it stops: the next time it comes round there, but not at once."""
        if self.view.calm:
            self.rest, self.spin = at, None
            return
        now = self._needle()
        while at < now + 2.4:
            at += math.tau
        self.spin = [now, at, 0.0]

    def _needle(self) -> float:
        if self.spin is None:
            return self.rest
        start, stop, t = self.spin
        if stop is None:
            k = min(1.0, t / 0.12)
            return start + math.tau * SPINS * (t - 0.06 * k) / JUMP_TIME
        return start + (stop - start) * (1.0 - (1.0 - min(1.0, t / STOPS)) ** 2)

    def _weight(self) -> float:
        """How many hits it takes to break all there is on the field."""
        return float(max(1, sum((7, 3, 1)[r.size] for r in self.game.rocks)))

    def say(self, words: str, under: str, colour, life: float, now: bool = False) -> None:
        """Something new on the radio: at once, or after what is there has been up for a second."""
        it = [words, under, colour, 0.0, life]
        if self.wire is None or now:
            self.wire = it
            self.waiting = [] if now else self.waiting
        else:
            self.waiting = [*self.waiting[-1:], it]
            self.wire[4] = min(self.wire[4], max(1.1, self.wire[3] + 0.3))

    def _accent(self) -> tuple:
        return kit.mix(self.view.look.lane, (255, 255, 255), 0.25)

    def _note(self, x, y, text, colour, size, life) -> None:
        self.notes = [*self.notes[-11:], Note(x, y, text, colour, size, life)]

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g, calm = self.game, self.view.calm
        self.t += dt
        self.seen += dt
        for k in self.since:
            self.since[k] += dt
        for n in self.notes:
            n.age += dt
        self.notes = [n for n in self.notes if n.age < n.life]
        if g.over and g.over_t > FROM - 0.4:            # the panel says the rest
            self.waiting = []
            for it in (self.news, self.wire):
                if it is not None:
                    it[4] = min(it[4], it[3] + 0.3)
        if self.news is not None:
            self.news[3] += dt
            if self.news[3] > self.news[4]:
                self.news = None
        if self.wire is not None:
            self.wire[3] += dt
            if self.wire[3] > self.wire[4]:
                self.wire = self.waiting.pop(0) if self.waiting else None
        if g.mult > self.mult and int(g.mult * 2) > int(self.mult * 2):
            self.since["mult"] = 0.0
        self.mult = g.mult
        if g.jump_cd <= 0 and not self.charged:
            self.since["ready"] = 0.0
        self.charged = g.jump_cd <= 0
        self._turn(dt)
        gap = g.score - self.shown
        self.shown = float(g.score) if calm or abs(gap) < 1 else self.shown + gap * (1 - math.exp(-14 * dt))
        waiting = float(not g.started and not g.over)
        self.ready_a = waiting if calm else kit.damp(self.ready_a, waiting, 9, dt)
        touch = float(g.input.last_device == "touch" and not g.over)
        self.touch_a = touch if calm else kit.damp(self.touch_a, touch, 9, dt)
        told = 98.0 * self.told
        self.lift = told if calm else kit.damp(self.lift, told, 9, dt)
        low = self.notices()
        self.sill = low if calm or self.sill is None or not told else kit.damp(self.sill, low, 9, dt)
        if g.over and g._results is None:
            self.gone += max(dt, 1 / 60)                # (a game that is covered by the results has no time of its own any more)
        self._introduce(dt)
        self._teach(dt)

    def _turn(self, dt: float) -> None:
        """The needle: round while you are nowhere, then to where it stops, and back up before the next jump."""
        if self.spin is not None:
            self.spin[2] += dt
            if self.spin[1] is not None and self.spin[2] >= STOPS:
                self.rest, self.spin = self.spin[1], None
            elif self.spin[1] is None and self.game.jump_t <= 0:        # (the ship was lost on the way)
                self.rest, self.spin = self._needle(), None
        elif self.game.jump_cd < 0.7:
            up = -math.pi / 2 + math.tau * round((self.rest + math.pi / 2) / math.tau)
            self.rest = up if self.view.calm or abs(up - self.rest) < 0.01 else kit.damp(self.rest, up, 9, dt)

    # ------------------------------------------------------------------ who is new, and hints when they matter
    def _introduce(self, dt: float) -> None:
        g = self.game
        if self.meet is not None:
            s = self.meet[0]
            self.meet[1] += dt
            if s not in g.saucers or g.over:
                self.meet[2] += dt
            if self.meet[1] > MEET or self.meet[2] > 0.3:
                self.meet = None
        elif self.strange and g.started and g.alive and not g.over:
            for s in g.saucers:
                kind = "big" if s.big else "little"
                if kind in self.strange and 60.0 < s.x < WIDTH - 60.0:
                    self.strange.discard(kind)
                    self._count("met", kind)
                    self.meet = [s, 0.0, 0.0]
                    return

    def _teach(self, dt: float) -> None:
        g = self.game
        flying = g.started and g.alive and not g.over and g.jump_t <= 0
        speed = math.hypot(g.svx, g.svy)
        self.fast = self.fast + dt if flying and speed > 330.0 and not g.braking else 0.0 if speed < 240.0 or g.braking else self.fast
        self.full = self.full + dt if flying and len(g.bullets) >= 7 else max(0.0, self.full - 0.5 * dt)
        there = self.told > 0 or g.over                 # (a notice goes first)
        self.tip_a = float(not there) if self.view.calm else kit.damp(self.tip_a, float(not there), 12, dt)
        if self.tip is not None:
            self.tip[2] += 0.0 if there else dt
            if self.tip[2] > TIP_TIME:
                self.tip, self.tip_wait = None, TIP_GAP
            return
        self.tip_wait -= dt
        if there or not g.started or self.tip_wait > 0 or self.meet is not None:
            return
        for tip in TIPS:
            if tip in self.tips_done or not self._wants(tip, flying):
                continue
            self.tips_done.add(tip)
            if self._times(self._saved("tips"), tip) < TIP_TIMES:
                self._count("tips", tip)
                self.tip = [tip, self._words(tip), 0.0]
            return

    def _wants(self, tip: str, flying: bool) -> bool:
        g = self.game
        if tip == "risk":
            return bool(g.losses) and g.losses[-1].by == "jump" and g.flown - g.losses[-1].at < 6.0
        if not flying:
            return False
        if tip == "jump":
            return not g.jumps and g.jump_cd <= 0 and g.invuln <= 0 and sum(wrapped_delta(g.sx, r.x, WIDTH) ** 2 + wrapped_delta(g.sy, r.y, HEIGHT) ** 2 < (r.r + 105.0) ** 2 for r in g.rocks) >= 3
        if tip == "brake":
            return self.fast > 3.0
        return self.full > 1.2 and g.hits * 2 < g.shots

    def _words(self, tip: str) -> str:
        g = self.game
        device = "mouse" if g.by_mouse else g.input.last_device
        stop = {"keyboard": "The down key brakes", "gamepad": "Pull the stick down to brake"}.get(device, "To slow down, turn round and thrust")
        return {"risk": f"{round(100 * g.jump_risk)} of 100 jumps go wrong here: the red part of the dial", "jump": f"Rocks all round? {jump_key(device)} jumps out of it, most of the time",
                "brake": stop, "shots": "Seven shots at most fly at a time: short bursts hit more"}[tip]

    # ------------------------------------------------------------------ drawing
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g, calm = self.game, self.view.calm
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        if g.flash.alpha >= 2 and not calm:
            c.rect(0, 0, W, H, (*g.flash.color[:3], int(g.flash.alpha)))
        a = 1.0 if calm else ease(self.seen / 0.35)
        up = 0.0 if calm else -40.0 * (1.0 - ease(self.seen / 0.45))    # it comes down to where it stays
        if g.over:
            a *= 1.0 - ease((g.over_t - FROM + 0.3) / 0.3)              # and makes room for the panel
        self._recharge(c)
        self._notes(c)
        if a > 0.004:
            self._shade(c, W, H, a)
            self._over_field(c, self.top + up, a)
        self._news(c, W / 2, dt)
        self._who(c, dt)
        self._told(c, W / 2, H)
        if self.touch_a > 0.01:
            self._thumbs(c)
        self._before(c, W, H)
        if g.over:
            self._over(c, W, H)
        c.end()

    def _shade(self, c, W: float, H: float, a: float) -> None:
        """Over the field and under it, where the sky only repeats itself: darker, and darkest behind the words."""
        top, bottom = self.frame.top + 6.0, self.frame.bottom - 6.0
        low = min(top, self.low)
        dark = lambda much: (2, 3, 10, int(much * a))  # noqa: E731
        much = 118 if top > low + 20.0 else 168
        c.gradient(0, 0, W, low, dark(206), dark(much))
        if top > low:
            c.gradient(0, low, W, top - low, dark(much), dark(0))
        else:
            c.gradient(0, low, W, 18.0, dark(much), dark(0))
        c.gradient(0, bottom, W, H - bottom, dark(0), dark(118))

    def picture(self, c, name: str, x: float, y: float, size: float, a: float = 1.0, turn: float = 0.0, colour=(255, 255, 255)) -> None:
        """The thing itself, ``size`` across. (For the moment it takes to have its picture taken there is an outline.)"""
        tex = self.view.portrait(name)
        if tex is not None:
            c.image(tex, x - size / 2, y - size / 2, size, size, (*colour[:3], int(255 * a)), rotation=turn)
        elif name == "tug":
            ship(c, x, y, size / 32, kit.alpha(kit.TEXT, a), turn - math.pi / 2)
        else:
            c.ring(x, y, size * 0.4, max(1.5, size * 0.06), kit.alpha(SOFT, a))

    def plate(self, c, x: float, y: float, w: float, h: float, a: float = 1.0, radius: float = 26.0, colour=None, solid: float = 0.0, lamps: bool = False) -> None:
        """Dark glass. ``lamps``: with those of the field's edge round it, and a light that runs along them."""
        radius = min(radius, h / 2)
        colour = colour or self.view.look.lane
        c.shadow(x, y, w, h, radius=radius, blur=30, color=(0, 0, 4, int(140 * a)), offset=(0, 8))
        c.rect(x, y, w, h, kit.alpha((*GLASS[:3], GLASS[3] + int((244 - GLASS[3]) * solid)), a), radius=radius, border=1.4, border_color=(*colour[:3], int((70 if lamps else 110) * a)))
        if not lamps:
            return
        turn, at = self.t * 0.16 % 1.0, 0
        n = 2 * (max(1, int((w - 2 * radius) // 58)) + max(1, int((h - 2 * radius) // 58)))
        for x0, y0, dx, dy, long in ((x + radius, y, 1, 0, w - 2 * radius), (x + w, y + radius, 0, 1, h - 2 * radius), (x + w - radius, y + h, -1, 0, w - 2 * radius), (x, y + h - radius, 0, -1, h - 2 * radius)):
            many = max(1, int(long // 58))
            for i in range(many):
                s = (i + 0.5) * long / many
                behind = (turn - at / n) % 1.0
                b = 0.5 if self.view.calm else 0.34 + 0.66 * max(0.0, 1.0 - behind * 5.0)
                px, py = x0 + dx * s, y0 + dy * s
                c.line(px - dx * 7, py - dy * 7, px + dx * 7, py + dy * 7, 3.0, (*colour[:3], int(255 * b * a)), 1.0 + 0.5 * b)
                at += 1

    # ------------------------------------------------------------------ over the field
    def _over_field(self, c, y: float, a: float) -> None:
        """Everything that is told there: how you are doing on the left, where you are on the right, and the radio between them."""
        k = self.k
        left, right = self._edges()
        low = y + ROW * k if self.narrow else y
        ends = self._score(c, left, y, a) + 34 * k
        x = left if self.narrow else ends
        x = (self._multiplier(c, x, low, a) if self.game.zen else self._ships(c, x, low, a)) + 34 * k
        self._jump(c, x, low, a)
        x += 170 * k
        begins = self._where(c, right - (2 * PAUSE_R + 22) * self.touch_a, y, a)
        self._pause(c, a)
        if not self.narrow:
            ends = x
        self._radio(c, ends + 20, begins - 20, y, a)

    def _score(self, c, x: float, y: float, a: float) -> float:
        """The score, and over it what there is to beat; how far to the right that goes."""
        g, k = self.game, self.k
        if g.beaten:
            words, colour = ("NEW BEST" if g.daily is None else "TODAY'S BEST"), GOLD
        elif g.before and g.before * (1.0 - NEARLY) <= g.score <= g.before:
            words, colour = f"{g.before - g.score + 1:,} TO A NEW BEST", GOLD
        elif g.before:
            words, colour = f"{'BEST' if g.daily is None else 'TODAY'} {g.before:,}", SOFT
        else:
            words, colour = "SCORE", SOFT
        c.text(words, x, y + 17 * k, 15 * k, kit.alpha(colour, a), weight="semibold", tracking=0.08, anchor="middle")
        text = f"{round(self.shown):,}"
        gold = pop(self.since["best"], 1.4)
        c.text(text, x - k, y + 63 * k, 46 * k, kit.alpha(kit.mix(kit.TEXT, GOLD, gold), a), weight="bold", intensity=1.0 + 0.3 * gold)
        room = max(150 * k, c.measure("".join("0" if ch.isdigit() else ch for ch in f"{g.score:,}"), 46 * k, "bold"), c.measure(words, 15 * k, "semibold", 0.08))
        self.wide = room if self.view.calm or self.wide == 0.0 else kit.damp(self.wide, room, 10, self.view.dt)
        return x + self.wide

    def _ships(self, c, x: float, y: float, a: float) -> float:
        """The ships still to come, not the one you fly, and how far it is to one more."""
        g, k, calm = self.game, self.k, self.view.calm
        spare = max(0, g.lives - int(g.alive))
        new, lost = (0.0, 0.0) if calm else (pop(self.since["ship"], 0.7), pop(self.since["lost"], 0.8))
        if spare == 0:
            c.text("Last ship" if g.lives else "No ship left", x, y + 24 * k, 21 * k, kit.alpha(RED, a), weight="bold", anchor="middle")
        elif spare > 5:
            self.picture(c, "tug", x + 15 * k, y + 24 * k, 34 * k * (1 + 0.5 * new), a)
            c.text(f"×{spare}", x + 38 * k, y + 24 * k, 25 * k, kit.alpha(kit.TEXT, a), weight="bold", anchor="middle")
        else:
            for i in range(spare):
                last = i == spare - 1
                self.picture(c, "tug", x + (15 + i * 31) * k, y + (24 - (10 * new if last else 0.0)) * k, 34 * k * (1 + (0.6 * new if last else 0.0)), a, 0.0, kit.mix((255, 255, 255), RED, lost))
        part = g.toward
        long = 88 * k
        c.rect(x, y + 52 * k, long, 6 * k, kit.alpha(UNLIT, a), radius=3 * k)
        c.rect(x, y + 52 * k, max(6 * k, long * part), 6 * k, kit.alpha(LIME, a * (0.35 + 0.65 * min(1.0, part * 8))), radius=3 * k, intensity=1.0 + 0.6 * new)
        words = f"{g.next_life:,}"
        c.text(words, x + long + 10 * k, y + 55 * k, 15 * k, kit.alpha(SOFT, a), weight="semibold", anchor="middle")
        return x + max(160 * k, long + 10 * k + c.measure(words, 15 * k, "semibold"))

    def _multiplier(self, c, x: float, y: float, a: float) -> float:
        """(Zen) What every hit counts for, and how far that can go."""
        g, k = self.game, self.k
        up, down = (0.0, 0.0) if self.view.calm else (pop(self.since["mult"], 0.5), pop(self.since["halved"], 1.2))
        accent = self._accent()
        c.text(f"×{g.mult:.1f}", x, y + 41 * k, 40 * k * (1 + 0.22 * up), kit.alpha(kit.mix(kit.mix(accent, (255, 255, 255), 0.35 + 0.5 * up), RED, down), a), weight="bold", intensity=1.0 + 0.3 * up)
        many = round(MULT_MOST) - 1                     # from 1 to the highest there is
        step, gap = 132 * k / many, 4 * k
        for i in range(many):
            part = max(0.0, min(1.0, g.mult - 1 - i))
            c.rect(x + i * step, y + 52 * k, step - gap, 6 * k, kit.alpha(UNLIT, a), radius=2 * k)
            if part > 0.01:
                c.rect(x + i * step, y + 52 * k, max(4 * k, (step - gap) * part), 6 * k, kit.alpha(kit.mix(accent, RED, down), a), radius=2 * k, intensity=1.1)
        return x + many * step

    def _jump(self, c, x: float, y: float, a: float) -> None:
        """The jump: how far it is charged, and how often one goes wrong."""
        g, k = self.game, self.k
        full = 1.0 - max(0.0, min(1.0, g.jump_cd / JUMP_COOLDOWN))
        new, bad = (0.0, 0.0) if self.view.calm else (pop(self.since["ready"], 0.5), pop(self.since["failed"], 1.4))
        accent, r = self._accent(), DIAL * k
        cx, cy = x + r, y + 36 * k
        c.ring(cx, cy, r - 1.5 * k, 3 * k, kit.alpha(UNLIT, a))
        if full > 0.01:
            c.arc(cx, cy, r - 1.5 * k, (3 + 2 * new) * k, -math.pi / 2, -math.pi / 2 + math.tau * min(0.9999, full), kit.alpha(accent if full >= 1.0 else SOFT, a), 1.1 + 0.8 * new)
        dial(c, cx, cy, r * 0.86, g.jump_risk, self._needle(), a, bad, new)
        ready = g.jump_cd <= 0
        c.text("JUMP", x + 74 * k, y + 24 * k, 15 * k, kit.alpha(kit.mix(accent, (255, 255, 255), new) if ready else kit.FAINT, a), weight="semibold", tracking=0.12, anchor="middle")
        c.text(f"{round(g.jump_risk * 100)}% risk", x + 74 * k, y + 48 * k, 19 * k, kit.alpha(kit.mix(kit.TEXT, RED, bad), a), weight="semibold", anchor="middle")

    @property
    def wave(self) -> int:
        """The wave the corner names: once another place is reached, the one that begins there."""
        g = self.game
        ahead = g.wave_state == "gap" and self.view.here != art3d.place_of(g.wave, g.zen)
        return max(1, g.coming_wave if ahead else g.wave)

    @property
    def cleared(self) -> float:
        """How much of this wave is broken, 0 to 1."""
        g = self.game
        if g.wave_state == "gap":
            return float(self.wave == g.wave)
        return max(0.0, min(1.0, 1.0 - self._weight() / self.whole)) if g.rocks else 1.0

    def _where(self, c, x: float, y: float, a: float) -> float:
        """Where you are: the place, and which wave of the three there; or how far the sun has come. How far to the left that goes."""
        g, k = self.game, self.k
        name = self.view.look.name.upper()
        accent = self._accent()
        label, big = name, f"Wave {self.wave}"
        if g.zen:
            left = max(0, math.ceil(g.zen_left))
            label, big = f"{name}   WAVE {self.wave}", f"{left // 60}:{left % 60:02d}"
        c.text(label, x, y + 17 * k, 15 * k, kit.alpha(SOFT, a), weight="semibold", tracking=0.12, align="right", anchor="middle")
        size = 42 * k
        c.text(big, x, y + 62 * k, size, kit.alpha(kit.TEXT, a), weight="bold", align="right")
        ends = x - c.measure(big, size, "bold") - 18 * k
        if g.zen:                                       # three minutes of sunrise
            part = 1.0 - max(0.0, g.zen_left) / ZEN_SECONDS
            r = 27 * k
            cx, cy = ends - r - 5 * k, y + 60 * k
            c.arc(cx, cy, r, 2.4 * k, math.pi, 1.5 * math.pi, kit.alpha(UNLIT, a))
            q = math.pi * (1.0 + 0.5 * part)
            if part > 0.01:
                c.arc(cx, cy, r, 2.4 * k, math.pi, q, kit.alpha(GOLD, a))
            c.line(cx - r - 5 * k, cy, cx + 9 * k, cy, 2.4 * k, kit.alpha(SOFT, a))
            sx, sy = cx + math.cos(q) * r, cy + math.sin(q) * r
            c.glow(sx, sy, 15 * k, (*GOLD, int(120 * a)))
            c.circle(sx, sy, 5.6 * k, kit.alpha(GOLD, a), intensity=1.2)
            return min(ends - 2 * r - 10 * k, x - c.measure(label, 15 * k, "semibold", 0.12))
        on, r = (self.wave - 1) % art3d.STAY, 7.0 * k
        for i in range(art3d.STAY):
            cx, cy = ends - r - (art3d.STAY - 1 - i) * 23 * k, y + 47 * k
            much = 1.0 if i < on else self.cleared if i == on else 0.0
            if much >= 0.999:
                c.circle(cx, cy, r, kit.alpha(accent, a), intensity=1.1)
                continue
            c.ring(cx, cy, r - 1.5 * k, 3 * k, kit.alpha(kit.mix(accent, (90, 92, 110), 0.55) if i == on else UNLIT, a))
            if much > 0.01:
                c.arc(cx, cy, r - 1.5 * k, 3 * k, -math.pi / 2, -math.pi / 2 + math.tau * much, kit.alpha(accent, a), 1.1)
            if i == on:
                c.circle(cx, cy, r * 0.36, kit.alpha(accent, a))
        return min(ends - 2 * r - 46 * k, x - c.measure(label, 15 * k, "semibold", 0.12))

    def _radio(self, c, left: float, right: float, y: float, a: float) -> None:
        """What there is to say, letter by letter: in the middle over the field, or in a row of its own where that is too full."""
        if self.wire is None:
            return
        words, under, colour, age, life = self.wire
        k, calm = self.k, self.view.calm
        size, small = 28 * k, 20 * k
        wide = c.measure(words, size, "bold")
        long = wide + (14 * k + c.measure(under, small, "semibold") if under else 0.0)
        mid, line = self.view.ui_size[0] / 2, y + 38 * k
        if mid - long / 2 - 44 * k < left or mid + long / 2 > right:
            mid = (left + right) / 2 + 22 * k
            if right - left < long + 44 * k:
                mid, line = self.view.ui_size[0] / 2, self.low + 20 * k
        a *= min(1.0, age / 0.12 + float(calm), (life - age) / 0.35)
        x = mid - long / 2
        for i in range(3):                              # a call going out
            on = 1.0 if calm else 0.35 + 0.65 * max(0.0, math.cos(math.tau * (age * 1.5 - i * 0.18)))
            c.arc(x - 34 * k, line, (6 + 7 * i) * k, 2.6 * k, -0.7, 0.7, kit.alpha(colour, a * on), 1.1)
        c.circle(x - 34 * k, line, 2.6 * k, kit.alpha(colour, a))
        n = len(words) if calm else int(age * 60)
        c.text(words[:n], x, line, size, kit.alpha(colour, a), weight="bold", anchor="middle")
        if under and n > len(words):
            c.text(under[:n - len(words)], x + wide + 14 * k, line, small, kit.alpha(SOFT, a), weight="semibold", anchor="middle")

    def _pause(self, c, a: float) -> None:
        a *= self.touch_a
        if a < 0.01:
            return
        x, y, r = self.pause_at()
        c.circle(x, y, r, (16, 18, 32, int(150 * a)), border=2.0, border_color=(255, 255, 255, int(90 * a)))
        self.icons.draw(c, "pause", x, y, r * 0.95, kit.alpha(kit.TEXT, a))

    # ------------------------------------------------------------------ on the field
    def _recharge(self, c) -> None:
        """The way back to the next jump, round the ship as well: that is where one looks."""
        g = self.game
        if g.jump_cd <= 0 or not g.alive or g.jump_t > 0 or g.over:
            return
        x, y = self.view.screen(g.sx, g.sy)
        c.arc(x, y, 46 * self.near, 2.4, -math.pi / 2, -math.pi / 2 + math.tau * (1 - min(1.0, g.jump_cd / JUMP_COOLDOWN)), kit.alpha(self._accent(), 0.55))

    def _notes(self, c) -> None:
        """Points, beside what they were made with; two that would cover each other are one above the other."""
        taken = []
        W, f = self.view.ui_size[0], self.frame
        for n in reversed(self.notes):
            k = n.age / n.life
            size = n.size * self.near * (1.0 if self.view.calm else 1.0 + 0.3 * pop(n.age, 0.16))
            x, y = self.view.screen(n.x, n.y - 24 - (0 if self.view.calm else 30 * (1 - (1 - k) ** 2)))
            wide = c.measure(n.text, size, "bold") / 2
            x, y = min(max(x, wide + 12), W - wide - 12), min(max(y, f.top + size), f.bottom - size)
            for way in (-1, 1):                         # up, or down where there is no room left
                for _ in range(8):
                    hit = next((t for t in taken if abs(t[0] - x) < t[2] + wide and abs(t[1] - y) < (t[3] + size) * 0.5), None)
                    if hit is None:
                        break
                    y = hit[1] + way * ((hit[3] + size) * 0.5 + 1.0)
                if y >= f.top + size * 0.4:
                    break
                y = f.top + size
            taken.append((x, y, wide, size))
            a = 1 - k ** 3
            c.text(n.text, x, y, size, (*kit.mix(n.colour[:3], WARM, 0.6)[:3], int(255 * a)), weight="bold", align="center", anchor="middle", outline=1.6, outline_color=(4, 5, 14, int(190 * a)), shadow=(0, 1, 6, (0, 0, 0, int(170 * a))))

    def _under(self, box, but=None) -> bool:
        """Whether anything of the game is under a box of the window (``but`` one saucer)."""
        g = self.game
        x, y, w, h = box
        p = [self.view.aim(q) for q in ((x, y), (x + w, y), (x, y + h), (x + w, y + h))]
        x0, y0, x1, y1 = min(q[0] for q in p), min(q[1] for q in p), max(q[0] for q in p), max(q[1] for q in p)
        things = [(r.x, r.y, r.r) for r in g.rocks] + [(s.x, s.y, s.r) for s in g.saucers if s is not but] + [(b[0], b[1], 6.0) for b in g.ebullets]
        if g.alive and g.jump_t <= 0:
            things.append((g.sx, g.sy, 24.0))
        return any(x0 - r < px < x1 + r and y0 - r < py < y1 + r for px, py, r in things)

    def _room(self, name: str, box, dt: float, but=None) -> float:
        """How much of something said on the field may show: next to nothing as long as anything is under it."""
        busy = self._under(box, but)
        self.free[name] = kit.damp(self.free.get(name, 0.2 if busy else 1.0), 0.2 if busy else 1.0, 14, dt)
        return self.free[name]

    def _news(self, c, cx: float, dt: float) -> None:
        """A wave done with, the next one, or another place, for two seconds."""
        if self.news is None:
            return
        words, under, colour, age, life = self.news
        f, k = self.frame, self.near
        size, small = 60 * k, 23 * k
        w = max(c.measure(words, size, "bold"), c.measure(under, small, "semibold", 0.12) if under else 0.0, 160)
        y = f.top + 0.17 * (f.bottom - f.top)
        a = min(1.0, age / 0.2 + float(self.view.calm), (life - age) / 0.45) * self._room("news", (cx - w / 2, y - 34 * k, w, (100 if under else 66) * k), dt)
        y -= 0.0 if self.view.calm else 14 * (1 - ease(age / 0.3))
        c.shadow(cx - w / 2, y - 34 * k, w, (96 if under else 60) * k, radius=40 * k, blur=90, color=(4, 5, 14, int(150 * a)), offset=(0, 0))
        c.text(words, cx, y, size, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        if under:
            c.text(under, cx, y + 50 * k, small, kit.alpha(colour, a), weight="semibold", align="center", anchor="middle", tracking=0.12)

    def _who(self, c, dt: float) -> None:
        """Beside a saucer of a kind that is new: what it is called, what it is worth, and what it does."""
        if self.meet is None:
            return
        s, t, gone = self.meet
        kind = "big" if s.big else "little"
        name, helps = FOES[kind]
        W, k = self.view.ui_size[0], self.near
        x, y = self.view.screen(s.x, s.y)
        w, h, off = max(c.measure(name, 25 * k, "bold"), c.measure(helps, 19 * k, "semibold")) + 104 * k, 76 * k, (s.r * 1.4 + 34) * k
        level = min(max(x - w / 2, 12.0), W - w - 12.0)
        spots = {"over": (level, y - off - h), "under": (level, y + off), "left": (x - off - w, y - h / 2), "right": (x + off, y - h / 2)}
        spots = {side: at for side, at in spots.items() if at[1] > self.frame.top + 6 and at[1] + h < self.frame.bottom - 6 and at[0] > 10 and at[0] + w < W - 10} or spots
        if self.beside not in spots or self._under((*spots[self.beside], w, h), s):          # it goes where nothing is, if there is such a side
            side = next((side for side, at in spots.items() if not self._under((*at, w, h), s)), self.beside if self.beside in spots else next(iter(spots)))
            if side != self.beside:
                self.beside = side
                self.free["who"] = 1.0 if self.view.calm else 0.0
        bx, by = spots[self.beside]
        a = max(0.0, min(1.0, t / 0.2 + float(self.view.calm), (MEET - t) / 0.4, 1.0 - gone / 0.3)) * self._room("who", (bx, by, w, h), dt, s)
        colour, reach = GOLD if s.big else RED, (s.r * 1.5 + 6) * k
        ex, ey, dx, dy = {"over": (min(max(x, bx + 24), bx + w - 24), by + h, 0, -1), "under": (min(max(x, bx + 24), bx + w - 24), by, 0, 1),
                          "left": (bx + w, by + h / 2, -1, 0), "right": (bx, by + h / 2, 1, 0)}[self.beside]
        c.line(ex, ey, x + dx * reach, y + dy * reach, 2.6, kit.alpha(colour, a))
        self.plate(c, bx, by, w, h, a, 18, colour=colour)
        self.picture(c, kind, bx + 44 * k, by + h / 2, 62 * k, a)
        c.text(name, bx + 86 * k, by + 26 * k, 25 * k, kit.alpha(kit.TEXT, a), weight="bold", anchor="middle")
        c.text(helps, bx + 86 * k, by + 53 * k, 19 * k, kit.alpha(SOFT, a), weight="semibold", anchor="middle")

    def _told(self, c, cx: float, H: float) -> None:
        """A hint, under the field."""
        if self.tip is None or self.tip_a < 0.01:
            return
        name, words, t = self.tip
        W, bottom = self.view.ui_size[0], self.frame.bottom
        h = 50.0
        y = bottom + min(60.0, (H - bottom) / 2)
        left, right = 24.0, W - 24.0
        if self.touch_a > 0.5:                          # clear of the two buttons
            for x, by, r in buttons((W, H)).values():
                if y + 47.0 > by - r and y - 47.0 < by + r:
                    right = min(right, x - r - 20.0)
        mid = cx if right > W - 30 else min(cx, (left + right) / 2)
        size = kit.fit_text(c, words, right - left - 96, 23, "semibold", 12)
        lines = [words]
        if size < 18:                                   # (one line would be too small to read)
            size, h = 20.0, 74.0
            lines = kit.wrap(c, words, right - left - 96, size, "semibold", lines=2)
        w = max(c.measure(line, size, "semibold") for line in lines) + 92
        a = min(1.0, t / 0.2 + float(self.view.calm), (TIP_TIME - t) / 0.3) * self.tip_a
        y += 0.0 if self.view.calm else 14 * (1.0 - ease(t / 0.25))
        x = max(left, min(right - w, mid - w / 2))
        self.plate(c, x, y - h / 2, w, h, a, h / 2)
        if name in ("risk", "jump"):
            dial(c, x + 32, y, 17, self.game.jump_risk, -math.pi / 2, a)
        else:
            self.icons.draw(c, "bulb", x + 32, y, 26, kit.alpha(GOLD, a))
        for n, line in enumerate(lines):
            c.text(line, x + 60, y + (n - (len(lines) - 1) / 2) * 26.0, size, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")

    # ------------------------------------------------------------------ before the first move
    def _keys(self) -> list:
        return {"touch": [], "gamepad": [("Left stick", "Turn, thrust and brake"), ("A", "Fire"), ("X", "Jump")],
                "mouse": [("Pointer", "Aim"), ("Left button", "Thrust and fire"), ("Right button", "Fire"), ("K", "Jump")]}.get(
                    self.game.input.last_device, [("← →", "Turn"), ("↑", "Thrust"), ("↓", "Brake"), ("Space", "Fire"), ("K", "Jump")])

    def _goal(self) -> str:
        g = self.game
        if g.daily:
            return f"{g.before:,} to beat today" if g.before else "Today everybody gets the same rocks"
        if g.zen:
            return f"{g.before:,} to beat in three minutes" if g.before else "Three minutes, no saucers, and as many ships as you need"
        return f"{g.before:,} to beat" if g.before else f"Three ships, and the first extra one at {EXTRA_LIFE_EVERY:,} points"

    def _know(self) -> tuple:
        if self.game.zen:
            return ((self._draw_count, "Every rock you break makes the next one count for more"), (self._draw_lost, "A lost ship halves that, and the next one comes at once"),
                    (self._draw_sun, "When the sun is up, three minutes are over"))
        return ((self._draw_split, "Rocks break twice, and small ones are worth the most"), (self._draw_edge, "The sky has no edge: what leaves it comes back opposite"),
                (self._draw_jump, "A jump takes you anywhere else. In the red it goes wrong"))

    def _start_box(self) -> tuple[float, float, float, bool]:
        """Where the panel before the first move is: its lower edge, how far to either side it may go, and whether what to press is
        on that edge instead of the upper one. It is under your ship, and on a touch screen clear of the buttons."""
        (left, right), (W, H) = self._edges(), self.view.ui_size
        up = min(1.0, self.lift / 98.0)                 # over the notices, when there are any
        y = H - 24.0 - ((self.sill or 24.0) - 24.0 + self.lift) * up
        if self.game.input.last_device == "touch":
            x, _y, r = buttons((W, H))["jump"]
            if x - r - 24 - left >= 1000.0:
                return y, left, x - r - 24, False
            return min(y - 30.0 * up, buttons((W, H))["fire"][1] - FIRE_R - 12), left, right, True
        return y, left, right, False

    def _before(self, c, W: float, H: float) -> None:
        """What to press; and in the first few games what there is to know, later what there is to beat."""
        a = self.ready_a * (1.0 if self.view.calm else ease((self.seen - 0.15) / 0.35))
        if a <= 0.01:
            return
        keys = self._keys()
        touch = not keys
        left_of, right_of = self._edges()
        gap = 34.0
        for size in (19.0, 16.0, 14.0):                 # as large as there is room for
            pad = 26 if size > 18 else 18
            width = [c.measure(k, size, "semibold") + pad + 9 + c.measure(v, size, "medium") for k, v in keys]
            gap = 34.0 if size > 18 else 16.0
            long = sum(width) + gap * max(0, len(keys) - 1)
            if long <= right_of - left_of - 40:
                break
        goal = "The ship flies to your finger and fires" if touch and not self.cards else self._goal()
        row = 54.0 if keys else 0.0
        small = right_of - left_of < 1180.0             # (there the drawings stand over their words)
        tall = 216.0 if small else 156.0
        low, left, right, hangs = self._start_box()
        h = (tall + (10.0 if hangs else 0.0) if self.cards else 80.0) + row
        y = low - h
        w = min(1260.0 if self.cards else max(c.measure(goal, 24, "semibold"), long) + 72, right - left)
        y += 0.0 if self.view.calm else 30 * (1.0 - a)
        x = max(left, min(W / 2 - w / 2, right - w))
        mid = x + w / 2
        self.plate(c, x, y, w, h, a, 26, lamps=True)
        edge = y + h if hangs else y
        y -= 18.0 if hangs else 0.0                     # (what is on it keeps clear of that)
        if self.cards:
            col = w / 3
            for i, (draw, words) in enumerate(self._know()):
                px = x + i * col
                if i:
                    c.rect(px, y + 40, 1.4, tall - 64, (255, 255, 255, int(38 * a)))
                draw(c, px + col / 2 - 58 if small else px + 22, y + 34, a)
                fs = 18 if small else 21
                lines = kit.wrap(c, words, col - (30 if small else 172), fs, "semibold", lines=3)
                for n, line in enumerate(lines):
                    ly = y + (176 if small else 84) + (n - (len(lines) - 1) / 2) * (fs + (4 if small else 6))
                    c.text(line, px + (col / 2 if small else 156), ly, fs, kit.alpha(kit.TEXT, a), weight="semibold", align="center" if small else "left", anchor="middle")
            if keys:
                c.rect(x + 26, y + tall - 4, w - 52, 1.4, (255, 255, 255, int(38 * a)))
        else:
            c.text(goal, mid, y + 50, kit.fit_text(c, goal, w - 48, 24, "semibold", 15), kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
        kx, ky = mid - long / 2, y + h - row / 2 - 4
        for (key, what), kw in zip(keys, width, strict=True):
            cap = c.measure(key, size, "semibold") + pad
            c.rect(kx, ky - 17, cap, 34, kit.alpha((34, 38, 56, 240), a), radius=9, border=1.2, border_color=(255, 255, 255, int(70 * a)))
            c.text(key, kx + cap / 2, ky, size, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
            c.text(what, kx + cap + 9, ky, size, kit.alpha(kit.TEXT, a), weight="medium", anchor="middle")
            kx += kw + gap
        words = {"touch": "Touch to start", "mouse": "Click to start", "gamepad": "Press any button to start"}.get(self.game.input.last_device, "Press any key to start")
        self._pill(c, words, mid, edge, a)

    def _pill(self, c, words: str, x: float, y: float, a: float, size: float = 26.0) -> None:
        """What to press, solid, on the edge of a plate."""
        beat = 1.0 if self.view.calm else 1.0 + 0.02 * math.sin(self.t * 4.2)
        w, h = (c.measure(words, size, "bold") + 60) * beat, (size + 28) * beat
        c.shadow(x - w / 2, y - h / 2, w, h, radius=h / 2, blur=24, color=(0, 0, 0, int(130 * a)))
        c.rect(x - w / 2, y - h / 2, w, h, kit.alpha(kit.TEXT, a), radius=h / 2)
        c.text(words, x, y, size * beat, kit.alpha(kit.INK, a), weight="bold", align="center", anchor="middle")

    def _beat(self, i: int, still: float, life: float = 3.0) -> float:
        """Where in its three seconds a drawing is; the three take turns."""
        return still if self.view.calm else (self.seen + life - 0.4 * i) % life

    @staticmethod
    def _shot(c, x: float, y: float, dx: float, dy: float, a: float) -> None:
        c.line(x - dx * 5, y - dy * 5, x + dx * 5, y + dy * 5, 3.2, kit.alpha((190, 232, 255), a), 1.3)

    def _draw_split(self, c, x: float, y: float, a: float) -> None:
        """A shot breaks a large rock, the next one of its halves, and one more what comes out of that. (120 by 100.)"""
        t = self._beat(0, 1.7)
        fade = a * min(1.0, t / 0.2, (3.0 - t) / 0.3)
        first, second, third = 0.7, 1.45, 2.15
        cx, cy = x + 58, y + 50
        go = lambda since: 0.0 if self.view.calm else 9.0 * max(0.0, t - since)  # noqa: E731
        for born, tx in ((first - 0.35, cx - 26), (second - 0.3, x + 62), (third - 0.3, x + 88)):
            k = (t - born) / (first - 0.35 if born < 0.4 else 0.3)
            if 0.0 < k < 1.0 and not self.view.calm:
                self._shot(c, x - 6 + (tx - x + 6) * k, cy + (0 if born < 0.4 else -22 if born > 1.5 else -14) * k, 1, 0, fade)
        if t < first:
            self.picture(c, "large", cx, cy, 66, fade, 0.15 * t)
            return
        self.picture(c, "middle", cx + 8 + go(first), cy + 26, 42, fade, -0.3 * t)
        if t < second:
            self.picture(c, "middle", cx + 14 + go(first), cy - 18, 42, fade, 0.3 * t)
        else:
            self.picture(c, "small", cx + 24 + go(second), cy + 0, 24, fade, 0.5 * t)
            if t < third:
                self.picture(c, "small", cx + 28 + go(second), cy - 28, 24, fade, -0.5 * t)
        for since, words, px, py in ((first, "+20", cx - 16, cy - 34), (second, "+50", cx + 2, cy - 32), (third, "+100", cx + 32, cy - 34)):
            k = (t - since) / 0.7
            if 0.0 <= k < 1.0 or (self.view.calm and since == second):
                k = 0.0 if self.view.calm else k
                c.text(words, px, py - 8 * k, 17, kit.alpha(WARM, fade * (1 - k ** 3)), weight="bold", align="center", anchor="middle")

    def _sky(self, c, x: float, y: float, w: float, h: float, a: float) -> None:
        """A small sky with its lamps."""
        c.rect(x, y, w, h, (0, 0, 0, int(90 * a)))
        for i in range(7):
            for yy in (y, y + h):
                c.line(x + (i + 0.5) * w / 7 - 4, yy, x + (i + 0.5) * w / 7 + 4, yy, 2, kit.alpha(self._accent(), 0.8 * a))
        for i in range(4):
            for xx in (x, x + w):
                c.line(xx, y + (i + 0.5) * h / 4 - 4, xx, y + (i + 0.5) * h / 4 + 4, 2, kit.alpha(self._accent(), 0.8 * a))

    def _draw_edge(self, c, x: float, y: float, a: float) -> None:
        """Your ship leaves on the right, and there it is again on the left. A rock does the same from top to bottom."""
        t = self._beat(1, 1.35)
        x0, y0, w, h = x + 6, y + 8, 104.0, 84.0
        self._sky(c, x0, y0, w, h, a)
        at = (30.0 + w * t / 3.0 * 2.0) % w              # (it is never where the rock is)
        for way in (-1, 0, 1):
            px = at + way * w
            b = max(0.0, min(1.0, (px + 13) / 13, (w + 13 - px) / 13))
            if b > 0.01:
                self.picture(c, "tug", x0 + px, y0 + 26, 29, a * b, math.pi / 2)
        down = (28.0 + h * t / 3.0) % h
        for way in (-1, 0, 1):
            py = down + way * h
            b = max(0.0, min(1.0, (py + 10) / 10, (h + 10 - py) / 10))
            if b > 0.01:
                self.picture(c, "middle", x0 + 78, y0 + py, 25, a * b, 0.4 * t)

    def _draw_jump(self, c, x: float, y: float, a: float) -> None:
        """Rocks close in on your ship; it is gone; the needle spins and stops; and there it is again."""
        t = self._beat(2, 2.3)
        x0, y0 = x + 4, y + 50
        go, back = 0.8, 1.6
        near = min(t, go) / go * 9
        for dx, dy, name, size in ((-24, -20, "middle", 28), (24, -18, "small", 19), (2, 28, "middle", 28)):
            far = math.hypot(dx, dy)
            self.picture(c, name, x0 + 24 - dx * near / far + dx, y0 - dy * near / far + dy, size, a * (0.85 if t < go else 0.45), 0.3 * t)
        if t < go:
            self.picture(c, "tug", x0 + 24, y0, 30, a, 0.5)
        elif t > back:
            k = min(1.0, (t - back) / 0.25)
            self.picture(c, "tug", x0 + 84, y0 + 30, 30 * (0.4 + 0.6 * k), a * k, 1.2)
        for since, px, py in ((go, x0 + 24, y0), (back, x0 + 84, y0 + 30)):
            k = (t - since) / 0.35
            if 0.0 < k < 1.0 and not self.view.calm:
                c.ring(px, py, 8 + 20 * k, 2, kit.alpha(self._accent(), a * (1 - k)))
        spun = max(0.0, min(1.0, (t - go) / (back - go)))
        needle = -math.pi / 2 + (1 - (1 - spun) ** 2) * (math.tau * 2 + 0.9) * (1.0 if t < 2.75 else 0.0)
        dial(c, x0 + 86, y0 - 22, 22, 0.2, needle, a)

    def _draw_count(self, c, x: float, y: float, a: float) -> None:
        """(Zen) Three rocks go, and what every hit counts for goes up."""
        t = self._beat(0, 1.5)
        fade = a * min(1.0, t / 0.2, (3.0 - t) / 0.3)
        gone = [0.6, 1.2, 1.8]
        n = sum(t > at for at in gone)
        for i, at in enumerate(gone):
            px = x + 22 + 36 * i
            if t < at:
                self.picture(c, "small", px, y + 22, 28, fade, 0.4 * t + i)
                if not self.view.calm and t > at - 0.3:
                    self._shot(c, px, y + 48 - 26 * (t - at + 0.3) / 0.3, 0, 1, fade)
            elif t < at + 0.3 and not self.view.calm:
                c.ring(px, y + 22, 8 + 40 * (t - at), 2, kit.alpha(self._accent(), fade * (1 - (t - at) / 0.3)))
        new = 0.0 if self.view.calm else pop(min((t - at for at in gone if t >= at), default=9.0), 0.4)
        c.text(f"×{1.0 + 0.1 * n:.1f}", x + 58, y + 70, 34 * (1 + 0.2 * new), kit.alpha(kit.mix(self._accent(), (255, 255, 255), 0.35 + 0.5 * new), a), weight="bold", align="center", anchor="middle")

    def _draw_lost(self, c, x: float, y: float, a: float) -> None:
        """(Zen) A rock hits your ship: half of it is gone, and the next ship is there."""
        t = self._beat(1, 1.9)
        fade = a * min(1.0, t / 0.2, (3.0 - t) / 0.3)
        hit, back = 0.9, 1.6
        cx, cy = x + 58, y + 24
        if t < hit:
            self.picture(c, "tug", cx, cy, 34, fade)
        elif t > back:
            k = min(1.0, (t - back) / 0.25)
            self.picture(c, "tug", cx, cy, 34 * (0.4 + 0.6 * k), fade * k)
        if t < hit + 0.05:
            self.picture(c, "middle", cx + 38 * (1 - t / hit) + 12, cy - 14 * (1 - t / hit) - 2, 30, fade, 0.5 * t)
        elif t < hit + 0.45 and not self.view.calm:
            k = (t - hit) / 0.45
            c.ring(cx, cy, 8 + 26 * k, 3, kit.alpha(RED, fade * (1 - k)))
        down = 0.0 if self.view.calm else pop(t - hit, 0.8)
        c.text("×2.4" if t < hit else "×1.2", cx, y + 70, 34, kit.alpha(kit.mix(kit.mix(self._accent(), (255, 255, 255), 0.35), RED, down), a), weight="bold", align="center", anchor="middle")

    def _draw_sun(self, c, x: float, y: float, a: float) -> None:
        """(Zen) The sun comes up over home."""
        k = ease(self._beat(2, 2.0) / 2.6)
        cx, cy, r = x + 56, y + 76, 46.0
        c.arc(cx, cy, r, 2.4, math.pi, math.tau, kit.alpha(UNLIT, a))
        q = math.pi * (1.0 + 0.5 * k)
        if k > 0.01:
            c.arc(cx, cy, r, 3.0, math.pi, q, kit.alpha(GOLD, a))
        c.line(cx - r - 8, cy, cx + r + 8, cy, 2.4, kit.alpha(SOFT, a))
        sx, sy = cx + math.cos(q) * r, cy + math.sin(q) * r
        c.glow(sx, sy, 30, (*GOLD, int(130 * a)))
        c.circle(sx, sy, 11, kit.alpha(GOLD, a), intensity=1.2)
        left = round(180 * (1 - k))
        c.text(f"{left // 60}:{left % 60:02d}", cx, cy - 16, 22, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")

    # ------------------------------------------------------------------ fingers
    def _thumbs(self, c) -> None:
        g, a = self.game, self.touch_a
        held = {self.button_at(at) for at in g.fingers.values()}
        accent = self._accent()
        for name, (x, y, r) in buttons(self.view.ui_size).items():
            ready = name == "fire" or g.jump_cd <= 0
            colour = WARM if name == "fire" else accent if ready else kit.FAINT
            down = name in held
            c.circle(x, y, r, (16, 18, 32, int((150 if down else 90) * a)), border=3.2 if down else 2.2, border_color=kit.alpha(colour, a * (1.0 if down else 0.7)))
            self.icons.draw(c, "bolt" if name == "fire" else "sparkle", x, y - 6, r * 0.62, kit.alpha(colour, a))
            c.text(name.capitalize(), x, y + r * 0.58, 17, kit.alpha(kit.TEXT if ready else kit.FAINT, a), weight="semibold", align="center", anchor="middle")
            if not ready:
                c.arc(x, y, r + 7, 3.0, -math.pi / 2, -math.pi / 2 + math.tau * (1 - max(0.0, min(1.0, g.jump_cd / JUMP_COOLDOWN))), kit.alpha(accent, a * 0.8))

    # ------------------------------------------------------------------ when a run is over
    def _over(self, c, W: float, H: float) -> None:
        """How it went: the score, how well you shot and jumped, what went to pieces, and the way you flew."""
        g, calm = self.game, self.view.calm
        t = g.over_t - FROM
        a = float(t > 0) if calm else ease(t / 0.3)
        a *= ease(1.0 - self.gone / 0.12)
        if a <= 0.004:
            return
        c.rect(0, 0, W, H, (3, 4, 12, int(110 * a)))
        x, y, w, h = self._panel()
        y += 0.0 if calm else 30 * (1.0 - a)
        self.plate(c, x, y, w, h, a, 30, solid=1.0, lamps=True)
        now = 9.0 if calm else t
        chart = self._climb if g.zen else self._way
        if h < 700:
            left, room = x + 46, 500.0
            self._words_of(c, left, y, room, a, now)
            self._facts(c, x + 604, y + 36, w - 604 - 40, a, now)
            self._broken(c, x + 604, y + 262, w - 604 - 40, a, now)
            c.rect(left, y + 376, w - 92, 1.4, (255, 255, 255, int(38 * a)))
            chart(c, left, y + 404, w - 92, 214, a, now)
        else:
            left, room = x + 34, w - 68
            self._words_of(c, left, y - 14, room, a, now)
            self._facts(c, left, y + 340, room, a, now)
            self._broken(c, left, y + 550, room, a, now)
            c.rect(left, y + 662, room, 1.4, (255, 255, 255, int(38 * a)))
            chart(c, left, y + 688, room, 186, a, now)
        if g.over_t > SKIP_AFTER:
            device = g.input.last_device
            words = {"touch": "Tap to go on", "gamepad": "Press A to go on", "mouse": "Click to go on"}.get(device, "Press a key to go on")
            again = restart_key(device)
            b = a * (1.0 if calm else ease((g.over_t - SKIP_AFTER) / 0.25))
            self._pill(c, words + (f", {again} to play again" if again else ""), W / 2, y + h, b, 22)

    def _words_of(self, c, x: float, y: float, room: float, a: float, t: float) -> None:
        g = self.game
        title, tip = g.ending()
        where = f"WAVE {g.wave}" if g.zen else f"{art3d.LOOKS[art3d.place_of(g.wave)].name.upper()}, WAVE {g.wave}"
        c.text(f"{self.mode.upper()}   ·   {where}", x, y + 52, 16, kit.alpha(SOFT, a), weight="semibold", tracking=0.12, anchor="middle")
        c.text(title, x, y + 110, kit.fit_text(c, title, room, 48), kit.alpha(GOLD if g.beaten else kit.TEXT, a), weight="bold")
        text = f"{round(g.score * ease(t / 0.9)):,}"
        c.text(text, x - 2, y + 214, kit.fit_text(c, f"{g.score:,}", room, 104), kit.alpha(kit.TEXT, a), weight="bold")
        best = "Best" if g.daily is None else "Today's best"
        under = f"New best. It was {g.before:,}" if g.beaten else f"{best} {g.before:,}" if g.before else "The first one to beat"
        c.text(under, x, y + 246, 21, kit.alpha(GOLD if g.beaten else SOFT, a), weight="semibold", anchor="middle")
        lines = kit.wrap(c, tip, room - 38, 22, "semibold", lines=2)
        close = bool(g.before) and g.score >= g.before * (1.0 - NEARLY)
        self.icons.draw(c, "trophy" if g.beaten else "flag" if close else "bulb", x + 12, y + 296, 25, kit.alpha(GOLD, a))
        for n, line in enumerate(lines):
            c.text(line, x + 38, y + 296 + 29 * n, 22, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")

    def _facts(self, c, x: float, y: float, w: float, a: float, t: float) -> None:
        """How well you shot, what became of your jumps, and how many waves cost no ship."""
        g = self.game
        grow = ease((t - 0.2) / 0.8)
        bad = sum(k.by == "jump" for k in g.losses)
        clean = len(g.flawless)
        rows = [(f"{round(g.accuracy * grow)}%", "of your shots hit", f"{g.hits:,} of {g.shots:,}"),
                (str(g.jumps), "jump" if g.jumps == 1 else "jumps", "all went well" if g.jumps and not bad else f"{bad} went wrong" if bad else f"{round(100 * g.jump_risk)}% risk by now"),
                (str(clean), "wave without a lost ship" if clean == 1 else "waves without a lost ship", f"in {g.clock}")]
        for i, (big, words, under) in enumerate(rows):
            cy = y + 34 + 66 * i
            cx = x + 28
            if i == 0:
                c.ring(cx, cy, 21, 6, kit.alpha(UNLIT, a))
                if g.accuracy:
                    c.arc(cx, cy, 21, 6, -math.pi / 2, -math.pi / 2 + math.tau * min(0.9999, g.accuracy / 100 * grow), kit.alpha((150, 214, 255), a), 1.1)
            elif i == 1:
                dial(c, cx, cy, 25, g.jump_risk, -math.pi / 2 if self.view.calm else -math.pi / 2 + math.tau * 1.0 * ease((t - 0.4) / 0.9), a)
            else:
                self.icons.draw(c, "star", cx, cy, 40, kit.alpha(LIME if clean else kit.FAINT, a))
            c.text(big, x + 72, cy, 34, kit.alpha(kit.TEXT, a), weight="bold", anchor="middle")
            at = x + 72 + max(76, c.measure(big, 34, "bold") + 14)
            c.text(words, at, cy - 11, 20, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
            c.text(under, at, cy + 14, 16, kit.alpha(SOFT, a), weight="semibold", anchor="middle")

    def _broken(self, c, x: float, y: float, w: float, a: float, t: float) -> None:
        """What went to pieces, each beside its picture."""
        g = self.game
        names = ROCKS if g.zen else (*ROCKS, "big", "little")
        col = w / len(names)
        grow = ease((t - 0.4) / 0.8)
        for i, name in enumerate(names):
            n = g.downed[name]
            b = a * (1.0 if n else 0.4)
            size = {"large": 60, "middle": 46, "small": 32, "big": 58, "little": 44}[name]
            self.picture(c, name, x + (i + 0.5) * col, y + 34, size, b, 0.0 if self.view.calm or name in ("big", "little") else self.t * (0.12 if i % 2 else -0.12))
            c.text(f"{round(n * grow):,}", x + (i + 0.5) * col, y + 86, 25, kit.alpha(kit.TEXT, b), weight="bold", align="center", anchor="middle")

    def _legend(self, c, x: float, y: float, title: str, marks: list, a: float, room: float) -> None:
        """A heading on the left, and on the right what the marks mean."""
        c.text(title, x, y, 16, kit.alpha(SOFT, a), weight="semibold", tracking=0.12, anchor="middle")
        at = x + room
        for draw, words in reversed(marks):
            wide = c.measure(words, 15, "semibold")
            if at - wide - 36 < x + c.measure(title, 16, "semibold", 0.12) + 20:
                break
            c.text(words, at, y, 15, kit.alpha(SOFT, a), weight="semibold", align="right", anchor="middle")
            draw(at - wide - 19, y)
            at -= wide + 56

    def _took(self, c, by: str, x: float, y: float, a: float, size: float = 30.0) -> None:
        """What a ship was lost to, on a red ground."""
        c.circle(x, y, size * 0.60, (*kit.mix(RED, (10, 10, 20), 0.62)[:3], int(255 * a)), border=1.6, border_color=kit.alpha(RED, a))
        if by == "jump":
            dial(c, x, y, size * 0.42, 0.25, math.pi / 2, a)
        else:
            self.picture(c, by, x, y, size * {"large": 0.92, "middle": 0.78, "small": 0.62, "big": 0.92, "little": 0.8}[by], a)

    def _way(self, c, x: float, y: float, w: float, h: float, a: float, t: float) -> None:
        """The way you flew: a stop for every wave, three in every place. Over each the saucers shot down there, under it what your
        ships were lost to. Your tug flies along it once more."""
        g = self.game
        most = 24 if w > 900 else 12
        stops = min(most, max(12, art3d.STAY * math.ceil(g.wave / art3d.STAY)))
        first = max(0, art3d.STAY * math.ceil(g.wave / art3d.STAY) - stops)          # the waves before the first stop
        col = w / stops
        line = y + 92
        at = lambda n: x + (n - first - 0.5) * col  # noqa: E731
        marks = [(lambda px, py: c.circle(px, py, 7, kit.alpha(LIME, a), intensity=1.1), "No ship lost")] if g.flawless else []
        if g.wrecks:
            marks.append((lambda px, py: self.picture(c, g.wrecks[-1][1], px, py, 26, a), "Shot down"))
        if g.losses:
            marks.append((lambda px, py: self._took(c, g.losses[-1].by, px, py, a, 20), "Took a ship"))
        self._legend(c, x, y + 6, "THE WAY YOU FLEW" if not first else f"THE WAY YOU FLEW, FROM WAVE {first + 1}", marks, a, w)
        ends = at(g.wave)
        here = ends if self.view.calm else at(first + 0.5) + (ends - at(first + 0.5)) * ease((t - 0.4) / 1.3)
        for i in range(stops // art3d.STAY):            # the places
            look = art3d.LOOKS[art3d.place_of(first + i * art3d.STAY + 1)]
            x0, wide = x + i * art3d.STAY * col, art3d.STAY * col
            seen = first + i * art3d.STAY + 1 <= g.wave
            c.rect(x0 + 4, line - 24, wide - 8, 48, (*look.lane[:3], int((26 if seen else 9) * a)), radius=24)
            name = look.name.upper()
            size = 14 if c.measure(name, 14, "semibold", 0.1) < wide - 8 else 11
            c.text(name, x0 + wide / 2, y + h - 6, size, kit.alpha(kit.mix(look.lane, (255, 255, 255), 0.45) if seen else kit.FAINT, a), weight="semibold", align="center", anchor="middle", tracking=0.1)
        c.line(at(first + 1), line, at(first + stops), line, 2.4, kit.alpha(UNLIT, a))
        c.line(at(first + 1), line, max(at(first + 1), here), line, 3.0, kit.alpha(SOFT, a))
        room = min(30.0, col * 0.92)
        for n in range(first + 1, first + stops + 1):
            px, there = at(n), at(n) <= here + 1
            if not there:
                c.circle(px, line, 5, kit.alpha((70, 74, 96), a))
                continue
            clean = n in g.flawless
            c.circle(px, line, 8 if clean else 6.5, kit.alpha(LIME if clean else SOFT, a), intensity=1.1 if clean else 1.0)
            for up, kinds in ((-1, [k for wave, k in g.wrecks if wave == n]), (1, [k.by for k in g.losses if k.wave == n])):
                step = min(room * 0.98, (30.0 if up < 0 else 34.0) / max(1, min(2, len(kinds)) - 0.0) * 1.0) if len(kinds) > 1 else 0.0
                for i, kind in enumerate(kinds[:2]):
                    py = line + up * (30 + room * 0.5 - 6 + i * step)
                    if up < 0:
                        self.picture(c, kind, px, py, room * 0.94, a)
                    else:
                        self._took(c, kind, px, py, a, room)
                if len(kinds) > 2:
                    c.text(f"+{len(kinds) - 2}", px + room * 0.55, line + up * (30 + room * 0.5 - 6 + step), 13, kit.alpha(kit.TEXT, a), weight="bold", anchor="middle")
        if here < ends or not g.losses:
            self.picture(c, "tug", here, line, 40, a, math.pi / 2)

    def _climb(self, c, x: float, y: float, w: float, h: float, a: float, t: float) -> None:
        """(Zen) How the multiplier went through three minutes, and what your ships were lost to."""
        g = self.game
        accent = kit.mix(self._accent(), (255, 255, 255), 0.2)
        marks = [(lambda px, py: self._took(c, g.losses[-1].by, px, py, a, 20), f"{count(len(g.losses), 'ship')} lost")] if g.losses else []
        self._legend(c, x, y + 6, f"MULTIPLIER, ×{g.best_mult:.1f} AT BEST", marks, a, w)
        top, low = y + 30, y + h - 44
        tx = lambda s: x + 34 + (w - 34) * min(1.0, s / ZEN_SECONDS)  # noqa: E731
        ty = lambda m: low - (low - top) * (m - 1.0) / (MULT_MOST - 1.0)  # noqa: E731
        for m in (1, 5, 10):
            c.rect(x + 34, ty(m) - 0.7, w - 34, 1.4, (255, 255, 255, int((60 if m == 1 else 24) * a)))
            c.text(f"×{m}", x, ty(m), 15, kit.alpha(SOFT, a), weight="semibold", anchor="middle")
        end = min(ZEN_SECONDS, g.flown)
        upto = end * ease((t - 0.35) / 1.2)
        steps = [*g.climb, (end, g.climb[-1][1])]
        for (t0, m), (t1, n) in zip(steps, steps[1:], strict=False):
            if t0 > upto:
                break
            x0, x1, my = tx(t0), tx(min(t1, upto)), ty(m)
            c.rect(x0, my, max(0.5, x1 - x0), low - my, kit.alpha((*accent[:3], 40), a))
            c.line(x0, my, x1, my, 2.6, kit.alpha(accent, a), 1.1)
            if n != m and t1 <= upto:
                c.line(x1, my, x1, ty(n), 2.6, kit.alpha(accent if n > m else RED, a), 1.1)
        for k in g.losses:
            if k.at <= upto:
                self._took(c, k.by, tx(k.at), low + 2, a, 26)
        for s, words, align in ((0, "0:00", "left"), (60, "1:00", "center"), (120, "2:00", "center"), (180, "3:00", "right")):
            c.text(words, tx(s), low + 36, 15, kit.alpha(SOFT, a), weight="semibold", align=align, anchor="middle")

    # ------------------------------------------------------------------ before anything can be seen
    def loading(self, gfx, dt: float) -> None:
        """The first game after the window opens takes a moment: the rocks are being cut. The lamps of the field come on one after another."""
        self.t += dt
        self.waited += dt
        W, H = self.view.ui_size
        a = 1.0 if self.view.calm else ease((self.waited - WAIT) / 0.4)
        c = gfx.begin_ui()
        c.rect(0, 0, W, H, (5, 5, 12))
        c.text(self.view.look.name, W / 2, H * 0.47, 64, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        c.text("On the way there", W / 2, H * 0.47 + 62, 26, kit.alpha(self._accent(), a), weight="semibold", align="center", anchor="middle")
        for i in range(9):
            on = 1.0 if self.view.calm else 0.2 + 0.8 * max(0.0, math.cos(math.tau * (self.waited * 0.8 - i / 9))) ** 2
            x = W / 2 + (i - 4) * 44
            c.line(x - 9, H * 0.47 + 116, x + 9, H * 0.47 + 116, 3.4, kit.alpha(self.view.look.lane, a * on), 1.2)
        c.end()
