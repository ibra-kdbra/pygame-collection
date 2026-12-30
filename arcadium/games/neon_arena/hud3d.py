"""Neon Arena's interface in the engine window, in UI pixels (1080 tall).

Everything hangs in the two far corners, clear of the field. On the left a round sign with ten tubes says what the score is
multiplied by, and beside it the score and how far it is to the next smart bomb or ship. On the right is where you are, how
much of that is left, and your ships and bombs. The old sign between them says how far you have come.

On the field there are only points, small and added together where several things go at once. Whatever else is said there steps
aside (``_room``) as soon as anything that matters is under it. The first time a kind of enemy comes, its name and what helps
stand beside it.

When a run is over a panel tells how it went: the letters it lit, the score, how the multiplier climbed and what each lost ship
cost, and what was shot down.

For fingers there are two sticks, which come down wherever a thumb does, a button for the smart bomb and one for a pause. It
only reads the game's state; moments it should react to arrive through ``event``. With reduced motion nothing flies, falls or
pops: things are simply there, or not.
"""

from __future__ import annotations

import functools
import math
from typing import NamedTuple

import numpy as np

from ...shell import kit
from . import art, art3d, yard3d
from .game import ARENA, CLOSE, KINDS, SKIP_AFTER, count
from .waves import PLACES, WAVES

LIME, GOLD, CYAN, PINK = (190, 255, 104), (255, 210, 104), (96, 214, 255), (255, 120, 170)
SOFT = (206, 210, 228)                                  # words of the second rank
GLASS = (10, 11, 24, 190)
UNLIT = (255, 255, 255, 40)
MARGIN, NARROW = 40.0, 1240.0                           # a window with less width than this has no room to spare
TOP = 22.0                                              # how far down the two signs hang at most,
SIGN_W, SIGN_H = 442.0, 146.0                           # and how large they are
STEPS = 10                      # gems for one step of the multiplier
MOST = 40                       # and the highest there is
ROUND = 64.0                    # how big the round sign for it is
STICK, KNOB = 111.0, 39.0       # how wide a stick is, and its knob
BOMB_R = 63.0                   # and the bomb's button
BUTTON = 32.0                   # and the one for a pause
NEWS = 1.8                      # seconds what is new stays next to where it is counted
FLY = 0.5                       # seconds a new bomb or ship is on its way there
TOGETHER, NEAR = 0.28, 84.0     # points made this soon after others, and this close, are added to them
POINTS = 0.85                   # seconds they show
WAIT = 0.35                     # seconds the yard is looked for before anybody is told to wait
HOLDS = {"bomb": 5, "ship": 6}                          # as many as there can be, with the ship you fly
SHIP = ((15, 0), (-10, 10), (-5, 0), (-10, -10))
DIAMOND = ((1.15, 0.0), (0.0, 0.78), (-1.15, 0.0), (0.0, -0.78))
SQUARE = ((-1, -1), (1, -1), (1, 1), (-1, 1))
HEXAGON = tuple((math.cos(i * math.pi / 3), math.sin(i * math.pi / 3)) for i in range(6))
PINWHEEL = tuple((math.cos(i * math.pi / 2 + turn) * r, math.sin(i * math.pi / 2 + turn) * r) for i in range(4) for r, turn in ((0.22, 0.0), (1.0, 0.12), (0.72, 0.85)))
CARDS_FOR = 3                   # the drawings before the first move: for so many games of each mode
MEET, MEET_TIMES = 3.4, 2       # seconds a new kind of enemy is introduced, and in how many games
PANEL, TALL = (1160.0, 640.0), (720.0, 820.0)           # how a run went: beside each other, or below each other in a narrow window
FROM = 0.9                      # seconds after the last ship it comes up

# what helps against each kind, said the first time it comes
FOES = {"c": ("Diamond", "Comes straight for you"), "w": ("Pinwheel", "Drifts about, and never follows you"), "s": ("Splitter", "Three hits, and three small ones come out"),
        "n": ("Snake", "Only the head can be hurt"), "h": ("Gravity well", "14 hits. It pulls in all that comes near")}
# hints for when they matter, each shown twice at most, ever
TIPS = ("bomb", "head", "gems", "still")
TIP_TIME, TIP_GAP, TIP_TIMES = 5.0, 4.0, 2


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def pop(age: float, life: float = 0.4) -> float:
    """A bump that is over after ``life`` seconds, from 1 down to 0 (nothing before it begins)."""
    k = max(0.0, 1.0 - age / life) if age >= 0.0 else 0.0
    return k * k


def over(k: float) -> float:
    """0 to 1, a little too far on the way."""
    k = max(0.0, min(1.0, k)) - 1.0
    return 1.0 + 2.2 * k ** 3 + 1.2 * k ** 2


def bomb_button(ui_size) -> tuple:
    """Where the smart bomb's button is: (x, y, radius)."""
    return max(ui_size[0] - 153.0, ui_size[0] * 0.8), 651.0, BOMB_R


def rests(ui_size) -> dict:
    """Where the sticks wait for a thumb."""
    x = min(330.0, ui_size[0] * 0.25)
    return {"L": (x, 855.0), "R": (ui_size[0] - x, 855.0)}


def bomb_key(device: str) -> str:
    return {"touch": "The round button", "gamepad": "A or a shoulder button", "mouse": "A right click"}.get(device, "Space")


def restart_key(device: str) -> str:
    return {"keyboard": "R", "gamepad": "View"}.get(device, "")


class Frame(NamedTuple):
    """Where the field and the old sign are in a window, in UI pixels."""

    sign: tuple                     # its left, top, right and lower edge
    top: float                      # the field's far edge and its near one, in the middle
    bottom: float
    left: float                     # the field's sides, half way down
    right: float


@functools.lru_cache(maxsize=16)
def frame(size: tuple) -> Frame:
    w, h = size
    aspect = w / h
    cam = art3d.camera(aspect)
    m = cam.projection(aspect) @ cam.view()

    def at(x, y, z):
        q = m @ np.array((x, y, z, 1.0))
        return (float(q[0] / q[3]) * 0.5 + 0.5) * w, (0.5 - float(q[1] / q[3]) * 0.5) * h

    wide, up, back = 5 * yard3d.STEP_X / 2 + 0.2, yard3d.TALL * math.cos(yard3d.FACES_UP), yard3d.TALL * math.sin(yard3d.FACES_UP)
    (x0, y1), (x1, y0) = at(-wide, yard3d.RISE, yard3d.SIGN_Z), at(wide, yard3d.RISE + up, yard3d.SIGN_Z - back)
    f = [art3d.on_screen(cam, aspect, *p) for p in (ARENA.midtop, ARENA.midbottom, ARENA.midleft, ARENA.midright)]
    return Frame((x0, y0, x1, y1), f[0][1] * h, f[1][1] * h, f[2][0] * w, f[3][0] * w)


# ---------------------------------------------------------------------------- small drawings
def outline(c, points, x: float, y: float, size: float, width: float, colour, turn: float = 0.0, intensity: float = 1.0) -> None:
    ca, sa = math.cos(turn), math.sin(turn)
    p = [(x + (px * ca - py * sa) * size, y + (px * sa + py * ca) * size) for px, py in points]
    for a, b in zip(p, p[1:] + p[:1], strict=True):
        c.line(*a, *b, width, colour, intensity)


def ship(c, x: float, y: float, size: float, colour, turn: float = -math.pi / 2) -> None:
    """Your ship, nose up unless it is turned. ``size`` 1 is as large as it is counted."""
    outline(c, SHIP, x, y, 0.95 * size, 2.6 * size, colour, turn)


def gem(c, x: float, y: float, s: float, colour=LIME, intensity: float = 1.15) -> None:
    c.rect(x - s / 2, y - s / 2, s, s, colour, radius=s * 0.18, rotation=math.pi / 4, intensity=intensity)


def foe(c, kind: str, x: float, y: float, r: float, a: float = 1.0, turn: float = 0.0) -> None:
    """One of the enemies as it lies in the yard, about ``r`` across from its middle."""
    colour = kit.alpha(kit.mix(art.COLORS[kind], (255, 255, 255), 0.18), a)
    w = max(1.6, r * 0.15)
    if kind == "c":
        outline(c, DIAMOND, x, y, r, w, colour, turn)
        outline(c, DIAMOND, x, y, r * 0.42, w * 0.8, colour, turn)
    elif kind == "w":
        outline(c, PINWHEEL, x, y, r * 1.08, w, colour, turn)
    elif kind == "s":
        outline(c, SQUARE, x, y, r * 0.84, w, colour, turn)
        outline(c, SQUARE, x, y, r * 0.38, w * 0.8, colour, turn + math.pi / 4)
    elif kind == "n":
        for i in range(3, 0, -1):
            c.ring(x + (0.35 - 0.52 * i) * r, y + 0.12 * r * math.sin(i * 1.9), r * (0.33 - 0.035 * i), w * 0.8, kit.alpha(colour, 0.95 - 0.2 * i))
        outline(c, HEXAGON, x + 0.52 * r, y, r * 0.52, w, colour)
        c.circle(x + 0.7 * r, y, r * 0.12, colour)
    else:
        c.circle(x, y, r * 0.6, (4, 3, 8, int(255 * a)))
        c.ring(x, y, r * 0.66, w * 1.2, colour)
        for i in range(12):
            q = turn + i * math.tau / 12
            c.circle(x + math.cos(q) * r * 0.98, y + math.sin(q) * r * 0.98, max(1.1, r * 0.075), colour)


class Points:
    """What was scored in one place at about the same time."""

    __slots__ = ("x", "y", "sum", "colour", "age")

    def __init__(self, x, y, points, colour):
        self.x, self.y, self.sum, self.colour, self.age = x, y, points, colour, 0.0


class Hud:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.icons = host.gfx.icons
        g = self.game
        self.t = self.seen = 0.0                        # seconds since it was made, and since the yard was first shown
        self.points: list[Points] = []
        self.shown = float(g.score)                     # the score as it counts up
        self.since = dict.fromkeys(("mult", "gem", "bomb", "ship", "used", "empty", "best"), 9.0)      # seconds since each last changed
        self.full = {"bomb": False, "ship": False}      # whether there was no room for the last of them
        self.had = {"bomb": g.bombs, "ship": g.lives}   # as they were in the last frame
        self.fell: list | None = None                   # what a lost ship took of the multiplier: [what it was, seconds]
        self.news: list | None = None                   # [words, a line under them, colour, seconds, how long]
        self.coming: list = []                          # what has to wait for it to go
        self.many = 1                                   # how many this wave sent, or has had on the field at once
        self.ready_a, self.touch_a = 1.0 if view.calm else 0.0, 0.0
        self.waited = 0.0
        self.free: dict = {}                            # how much of what is said on the field shows: less while something is under it
        self.places: dict = {}                          # and which part of the field that is
        self.meet: list | None = None                   # a kind of enemy that is new: [the enemy, seconds, seconds since it was gone]
        met = self._saved("met")
        self.strange = {k for k in FOES if self._times(met, k) < MEET_TIMES}
        self.tip: list | None = None                    # [name, words, seconds]
        self.tip_wait = TIP_GAP
        self.tips_done: set = set()                     # in this game
        self.clinks = 0                                 # shots that a snake's body threw back, since the last snake went
        self.sat = 0.0                                  # seconds the ship has not moved
        self.cards = self._times(self._saved("shown"), self.mode) < CARDS_FOR
        self.gone = 0.0                                 # seconds since the results took over
        self.wide = self._wide()                        # how wide the sign on the right is: it takes what its ships and bombs need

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
        return "Daily challenge" if self.game.daily else self.game.mode or "Survival"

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
        """How large the two signs in the corners are."""
        left, right = self._edges()
        return min(1.0, ((right - left) / 2 - 8.0) / SIGN_W)

    @property
    def top(self) -> float:
        """Where the two signs begin: there is room for a line of words between them and the field."""
        return min(TOP, self.frame.top - SIGN_H * self.k - 22.0)

    def _wide(self) -> float:
        g = self.game
        return min(SIGN_W, max(340.0, SIGN_H + 58.0 + 32.0 * (max(0, g.lives - 1) + max(2, g.bombs))))

    def pause_at(self) -> tuple[float, float, float]:
        """The pause button a touch screen gets: its middle and radius. It is beside the sign on the right, or under it where
        there is no room for both."""
        return self._edges()[1] - BUTTON, self.top + BUTTON + (SIGN_H * self.k + 14 if self.narrow else 0.0), BUTTON

    def on_pause(self, at) -> bool:
        x, y, r = self.pause_at()
        return self.game.input.last_device == "touch" and not self.game.over and math.dist(at, (x, y)) <= r + 10

    def bomb_at(self, pos) -> bool:
        x, y, r = bomb_button(self.view.ui_size)
        return math.hypot(pos[0] - x, pos[1] - y) <= r + 14

    def notices(self) -> float:
        """How far over the lower edge of the window trophy notices begin: over the old sign, where nothing flies."""
        g = self.game
        n = sum(bool(it[-1]) for it in g.app.toasts.items)
        return self.view.ui_size[1] - max(98.0 * max(1, n) - 2.0, 0.0 if g.over else self.frame.sign[1] - 10.0)

    def _panel(self) -> tuple[float, float, float, float]:
        """Where the panel about a finished run is: x, y, width and height."""
        W, H = self.view.ui_size
        w, h = PANEL if PANEL[0] + 40 <= W else TALL
        w = min(w, W - 40)
        return W / 2 - w / 2, min(226.0 if h < 700 else 190.0, H - h - 60), w, h

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g = self.game
        if kind == "points":
            self._score(kw["x"], kw["y"], kw["points"], kw["colour"])
        elif kind == "bonus":
            what = kw["what"]
            self.full[what] = self.had[what] >= HOLDS[what]
            self.since[what] = 0.0 if self.view.calm else -FLY
        elif kind in ("mult", "gem", "empty"):
            self.since[kind] = 0.0
        elif kind == "bomb":
            self.since["used"] = 0.0
            if self.tip is not None and self.tip[0] == "bomb":
                self.tip[2] = max(self.tip[2], TIP_TIME - 0.3)
        elif kind == "clink":
            self.clinks += 1
        elif kind == "kill":
            self.clinks = 0 if kw["key"] == "n" else self.clinks
        elif kind == "lost":
            loss = g.losses[-1]
            self.fell = [loss.mult, 0.0]
            self.sat, self.clinks = 0.0, 0
            if g.lives > 0:
                cost = f"MULTIPLIER ×{loss.mult} TO ×{loss.left}" if loss.left < loss.mult else ""
                self.say("Last ship" if g.lives == 1 else f"{g.lives} ships left", cost, PINK, 1.9, now=True)
            else:
                self.news, self.coming, self.tip, self.meet = None, [], None, None
        elif kind == "best":
            self.since["best"] = 0.0
            self.say("New best" if g.daily is None else "Today's best", "", GOLD, 2.0)
        elif kind == "clear":
            self.say(f"Wave {kw['wave']} clear", f"+{kw['bonus']:,}", LIME, 2.2)
        elif kind == "go":
            self._count("shown", self.mode)
            self._place(kind)
        elif kind in ("wave", "yard") and g.started and not g.over:
            self._place(kind)
        if kind in ("go", "wave"):
            self.many = 1

    def _place(self, kind: str) -> None:
        """Which wave begins, and which quarter of the yard."""
        g = self.game
        look = art3d.LOOKS[art3d.quarter(g.level)[0]]
        colour = kit.mix(look.tubes[0], (255, 255, 255), 0.35)
        if not g.waves_mode:
            self.say(look.name, f"LEVEL {int(g.level)}", colour, 2.4)
        elif kind != "yard":                            # (its wave has said so already)
            self.say(f"Wave {g.wave}", look.name.upper() if g.wave % 5 == 1 else "", colour, 2.2)

    def say(self, words: str, under: str, colour, life: float, now: bool = False) -> None:
        """Something new, under the old sign: at once, or after what is there has been up for a second."""
        it = [words, under, colour, 0.0, life]
        if self.news is None or now:
            self.news = it
            self.coming = [] if now else self.coming
        else:
            self.coming = [*self.coming[-1:], it]
            self.news[4] = min(self.news[4], max(1.1, self.news[3] + 0.3))

    def _score(self, x, y, points, colour) -> None:
        for p in reversed(self.points):
            if p.age < TOGETHER and math.hypot(p.x - x, p.y - y) < NEAR:
                p.sum += points
                p.age = min(p.age, 0.06)
                return
        self.points = [*self.points[-11:], Points(x, y, points, colour)]

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g, calm = self.game, self.view.calm
        self.t += dt
        self.seen += dt
        for k in self.since:
            self.since[k] += dt
        for p in self.points:
            p.age += dt
        self.points = [p for p in self.points if p.age < POINTS]
        if g.over and g.over_t > FROM - 0.4:            # the panel says the rest
            self.coming = []
            if self.news is not None:
                self.news[4] = min(self.news[4], self.news[3] + 0.3)
        if self.news is not None:
            self.news[3] += dt
            if self.news[3] > self.news[4]:
                self.news = self.coming.pop(0) if self.coming else None
        if self.fell is not None:
            self.fell[1] += dt
            if self.fell[1] > 0.8:
                self.fell = None
        gap = g.score - self.shown
        self.shown = float(g.score) if calm or abs(gap) < 1 else self.shown + gap * (1 - math.exp(-14 * dt))
        self.had = {"bomb": g.bombs, "ship": g.lives}
        self.many = max(self.many, self.left)
        self.wide = self._wide() if calm else kit.damp(self.wide, self._wide(), 10, dt)
        waiting = not g.started and not g.over
        self.ready_a = float(waiting) if calm else kit.damp(self.ready_a, float(waiting), 9, dt)
        touch = float(g.input.last_device == "touch" and not g.over)
        self.touch_a = touch if calm else kit.damp(self.touch_a, touch, 9, dt)
        if g.over and g._results is None:
            self.gone += max(dt, 1 / 60)                # (a game that is covered by the results has no time of its own any more)
        self._introduce(dt)
        self._teach(dt)

    @property
    def left(self) -> int:
        """How many of this wave are still to be dealt with."""
        g = self.game
        return len(g.enemies) + len(g.spawns) + len(g.queue)

    # ------------------------------------------------------------------ who is new, and hints when they matter
    def _introduce(self, dt: float) -> None:
        g = self.game
        if self.meet is not None:
            e = self.meet[0]
            self.meet[1] += dt
            if e.dead or g.over:
                self.meet[2] += dt
            if self.meet[1] > MEET or self.meet[2] > 0.3:
                self.meet = None
        elif self.strange and g.started and g.alive:
            for e in g.enemies:
                if e.kind in self.strange and not e.dead and not e.mini and e.born > 0.2:
                    self.strange.discard(e.kind)
                    self._count("met", e.kind)
                    self.meet = [e, 0.0, 0.0]
                    return

    def _teach(self, dt: float) -> None:
        g = self.game
        still = g.started and g.alive and not g.over and not g.moving and bool(g.enemies)
        self.sat = self.sat + dt if still else 0.0
        if self.tip is not None:
            self.tip[2] += dt
            if self.tip[2] > TIP_TIME:
                self.tip, self.tip_wait = None, TIP_GAP
            return
        self.tip_wait -= dt
        if g.over or not g.started or not g.alive or self.tip_wait > 0 or self.meet is not None:
            return
        for tip in TIPS:
            if tip in self.tips_done or not self._wants(tip):
                continue
            self.tips_done.add(tip)
            if self._times(self._saved("tips"), tip) < TIP_TIMES:
                self._count("tips", tip)
                self.tip = [tip, self._words(tip), 0.0]
            return

    def _wants(self, tip: str) -> bool:
        g = self.game
        if tip == "bomb":
            return g.bombs > 0 and not g.bombed and sum(not e.dead and math.hypot(e.x - g.px, e.y - g.py) < 170 for e in g.enemies) >= 5
        if tip == "head":
            return self.clinks >= 8
        if tip == "gems":
            return g.gems_gone >= 12 and g.gems_gone > g.gems_got
        return self.sat > 5.0

    def _words(self, tip: str) -> str:
        device = self.game.input.last_device
        return {"bomb": f"{bomb_key(device)} sets off a smart bomb", "head": "A snake's body throws shots back: aim for its head",
                "gems": "Gems go out: ten of them raise the multiplier", "still": "Keep moving, whichever way you fire"}[tip]

    # ------------------------------------------------------------------ drawing
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g, calm = self.game, self.view.calm
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        if g.flash.alpha >= 2 and not calm:
            c.rect(0, 0, W, H, (*g.flash.color[:3], int(g.flash.alpha)))
        a = 1.0 if calm else ease(self.seen / 0.35)
        up = 0.0 if calm else -50.0 * (1.0 - ease(self.seen / 0.45))    # the signs come down to where they hang
        if g.over:
            a *= 1.0 - ease((g.over_t - FROM + 0.3) / 0.3)              # and make room for the panel
        self._points(c)
        if a > 0.004:
            left, right = self._edges()
            self._left(c, left, self.top + up, a)
            self._right(c, right - (0.0 if self.narrow else (2 * BUTTON + 16) * self.touch_a), self.top + up, a)
            self._pause(c, a)
        self._news(c, W / 2, dt)
        self._who(c, dt)
        self._told(c, W / 2, H, dt)
        if self.touch_a > 0.01:
            self._thumbs(c)
        self._before(c, W, H)
        if g.over:
            self._over(c, W, H)
        c.end()

    def _tube(self, light: float = 0.0) -> tuple:
        """The colour of the tubes round the signs: that of the field's own."""
        return kit.mix(self.view.look.rail, (255, 255, 255), 0.22 + 0.5 * light)

    def plate(self, c, x: float, y: float, w: float, h: float, a: float = 1.0, radius: float = 24.0, colour=None, light: float = 0.0, solid: float = 0.0) -> None:
        """A sign: dark glass, and a tube bent round its edge."""
        radius = min(radius, h / 2)
        colour = colour or self._tube(light)
        c.shadow(x, y, w, h, radius=radius, blur=26, color=(0, 0, 4, int(130 * a)), offset=(0, 6))
        c.rect(x, y, w, h, kit.alpha((*GLASS[:3], GLASS[3] + int((238 - GLASS[3]) * solid)), a), radius=radius)
        c.rect(x - 2, y - 2, w + 4, h + 4, (0, 0, 0, 0), radius=radius + 2, border=7.0, border_color=(*colour[:3], int((44 + 70 * light) * a)))
        c.rect(x, y, w, h, (0, 0, 0, 0), radius=radius, border=2.6, border_color=(*colour[:3], int(235 * a)), intensity=1.1 + 0.5 * light)

    # ------------------------------------------------------------------ the corners
    def _dial(self, c, x: float, y: float, k: float, a: float) -> None:
        """The dark disc behind either round sign."""
        c.circle(x, y, ROUND * k, (0, 0, 0, int(120 * a)))
        c.ring(x, y, (ROUND - 1) * k, 11 * k, (255, 255, 255, int(16 * a)))

    def _left(self, c, x: float, y: float, a: float) -> None:
        """What the score is multiplied by, with a tube for each of the ten gems it takes to the next step; the score; and how
        far it is to the next smart bomb and the next ship."""
        g, k, calm = self.game, self.k, self.view.calm
        new = 0.0 if calm else pop(self.since["mult"], 0.6)
        hurt = 0.0 if self.fell is None else ease(1.0 - self.fell[1] / 0.8)
        self.plate(c, x, y, SIGN_W * k, SIGN_H * k, a, SIGN_H * k / 2, light=0.0 if calm else 0.8 * new)
        mx, my = x + SIGN_H * k / 2, y + SIGN_H * k / 2
        self._dial(c, mx, my, k, a)
        most = g.mult >= MOST
        have = STEPS if most else g.geom_count % STEPS
        tube = kit.mix(GOLD if most else LIME, PINK, hurt)
        fresh = 0.0 if calm else pop(self.since["gem"], 0.22)
        for i in range(STEPS):
            a0 = -math.pi / 2 + (i + 0.5) * math.tau / STEPS - 0.225
            lit = i < have
            just = fresh if lit and i == have - 1 else 0.0
            c.arc(mx, my, (ROUND - 1 + 3 * just) * k, (8 + 5 * just) * k, a0, a0 + 0.45, kit.alpha(tube if lit else UNLIT, a), 1.2 + 0.5 * just if lit else 1.0)
        if new > 0.0:                                   # all ten burn for a moment more, and go off one after another
            for i in range(STEPS):
                a0 = -math.pi / 2 + (i + 0.5) * math.tau / STEPS - 0.225
                b = a * ease((0.12 + 0.045 * (STEPS - i) - self.since["mult"]) / 0.1)
                if b > 0.01:
                    c.arc(mx, my, (ROUND + 1) * k, 12 * k, a0, a0 + 0.45, kit.alpha(kit.mix(LIME, (255, 255, 255), 0.6), b), 1.6)
        words = f"×{g.mult}"
        size = kit.fit_text(c, words, 82 * k, 50 * k, "bold", 20 * k) * (1 + 0.24 * new)
        c.text(words, mx - k, my - (3 * k if most else 0), size, kit.alpha(kit.mix(tube, (255, 255, 255), 0.25 + 0.6 * new), a), weight="bold", align="center", anchor="middle", intensity=1.1 + 0.5 * new)
        if most:
            c.text("MOST", mx, my + 28 * k, 13 * k, kit.alpha(SOFT, a), weight="bold", align="center", anchor="middle", tracking=0.1)
        if self.fell is not None and not calm:          # what it was falls off
            t = self.fell[1] / 0.8
            c.text(f"×{self.fell[0]}", mx, my + 30 * t + 170 * t * t, 50 * k, kit.alpha(PINK, a * (1 - t) ** 0.7), weight="bold", align="center", anchor="middle")
        tx, room = x + (SIGN_H + 16) * k, (SIGN_W - SIGN_H - 42) * k
        self._label(c, tx, y + 33 * k, room, a)
        text = f"{round(self.shown):,}"
        gold = pop(self.since["best"], 1.2)
        c.text(text, tx, y + 88 * k, kit.fit_text(c, text, room, 58 * k), kit.alpha(kit.mix(kit.TEXT, GOLD, gold), a), weight="bold")
        self._gifts(c, tx, y + 118 * k, room, a)

    def _label(self, c, x: float, y: float, room: float, a: float) -> None:
        """What there is to beat, and how near that is."""
        g, size = self.game, max(14.0, 16 * self.k)
        if g.beaten:
            words, colour = ("NEW BEST" if g.daily is None else "TODAY'S BEST"), GOLD
        elif g.before and g.score >= g.before * (1.0 - CLOSE):
            words, colour = f"{g.before - g.score + 1:,} TO A NEW BEST", GOLD
        elif g.before:
            words, colour = f"{'BEST' if g.daily is None else 'TODAY'} {g.before:,}", SOFT
        else:
            words, colour = "SCORE", SOFT
        c.text(words, x, y, size, kit.alpha(colour, a), weight="semibold", tracking=0.08, anchor="middle")

    def _gift_at(self, x: float, room: float, i: int) -> tuple[float, float, float]:
        """One of the three stretches to the next ship: where its bar begins, how long it is, and where what it brings is."""
        step = room / 3
        return x + i * step, step - 34 * self.k, x + (i + 1) * step - 19 * self.k

    def _gifts(self, c, x: float, y: float, room: float, a: float) -> None:
        """How far it is to the next two smart bombs, and to the third, which brings a ship as well."""
        g, k = self.game, self.k
        done = g.toward
        for i in range(3):
            at, long, icon = self._gift_at(x, room, i)
            much = max(0.0, min(1.0, done - i))
            here = 0.0 < much < 1.0
            colour = LIME if i == 2 else GOLD
            c.rect(at, y - 3.5 * k, long, 7 * k, kit.alpha(UNLIT, a), radius=3.5 * k)
            if much > 0.01:
                c.rect(at, y - 3.5 * k, max(7 * k, long * much), 7 * k, kit.alpha(colour, a), radius=3.5 * k, intensity=1.1)
            tint = kit.alpha(colour if here or much >= 1.0 else kit.mix(colour, (90, 92, 120), 0.5), a * (0.45 if much >= 1.0 else 1.0))
            if i == 2:
                ship(c, icon + k, y, 0.62 * k, tint)
            else:
                self.icons.draw(c, "bomb", icon, y - k, 20 * k, tint)

    def _right(self, c, x: float, y: float, a: float) -> None:
        """Which level or wave it is and how much of it is done; which quarter; and the ships and smart bombs that are left."""
        g, k, calm = self.game, self.k, self.view.calm
        w, h = self.wide * k, SIGN_H * k
        x0 = x - w
        self.plate(c, x0, y, w, h, a, h / 2)
        mx, my = x - h / 2, y + h / 2
        self._dial(c, mx, my, k, a)
        done = 1.0 if g.waves_mode and g.wave_state == "break" and g.wave else 1.0 - self.left / max(1, self.many) if g.waves_mode else g.level % 1.0
        colour = LIME if done >= 1.0 else kit.mix(self.view.look.tubes[0], (255, 255, 255), 0.3)
        if done > 0.01:
            c.arc(mx, my, (ROUND - 1) * k, 8 * k, -math.pi / 2, -math.pi / 2 + math.tau * min(0.9999, done), kit.alpha(colour, a), 1.2)
        n = max(1, g.wave) if g.waves_mode else int(g.level)
        c.text("WAVE" if g.waves_mode else "LEVEL", mx, my - 28 * k, 13.5 * k, kit.alpha(SOFT, a), weight="bold", align="center", anchor="middle", tracking=0.1)
        c.text(str(n), mx, my + 3 * k, 46 * k, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        if g.waves_mode:
            c.text(f"OF {len(WAVES)}", mx, my + 34 * k, 13.5 * k, kit.alpha(SOFT, a), weight="bold", align="center", anchor="middle", tracking=0.08)
        tx, room = x - (SIGN_H + 14) * k, (SIGN_W - SIGN_H - 42) * k
        c.text(PLACES[self.view.here].upper(), tx, y + 33 * k, max(14.0, 16 * k), kit.alpha(SOFT, a), weight="semibold", align="right", anchor="middle", tracking=0.08)
        text = g.clock if not g.waves_mode else "Clear" if g.wave_state == "break" and g.wave else f"{self.left} left"
        c.text(text, tx, y + 84 * k, 42 * k, kit.alpha(kit.TEXT, a), weight="bold", align="right")
        self._stock(c, tx, y + 116 * k, room, a)
        # what has just been added, in words: on one line under the sign, clear of the field
        at, line = x - 26 * k, y + h + 15
        if self.narrow:
            at -= (2 * BUTTON + 16) * self.touch_a
        sign = self.frame.sign
        ends = sign[2] if sign[1] - 12 * k < line < sign[3] + 12 * k else self._edges()[0]
        said = [("bomb", "Bombs full" if self.full["bomb"] else "Bonus bomb", GOLD),
                ("ship", "Ships full" if self.full["ship"] else f"Extra ship, next at {g.next_ship:,}", LIME), ("empty", "No smart bomb left", PINK)]
        for what, words, colour in said:
            age = self.since[what]
            if 0.0 <= age < NEWS:
                wide = c.measure(words, 19 * k, "bold")
                if at - wide < ends:                        # (three at once are too many for some windows)
                    break
                b = a * min(1.0, age / 0.12 + float(calm), (NEWS - age) / 0.4)
                c.text(words, at, line, 19 * k, kit.alpha(colour, b), weight="bold", align="right", anchor="middle", shadow=(0, 1, 8, (0, 0, 0, int(220 * b))))
                at -= wide + 18

    def _stock(self, c, x: float, y: float, room: float, a: float) -> None:
        """The ships still to come, not the one you fly, and the smart bombs. One that has just been won flies here from where it
        was counted up."""
        g, k, calm = self.game, self.k, self.view.calm
        on_way = {w: self.since[w] < 0.0 and not self.full[w] for w in ("bomb", "ship")}
        spare, bombs = max(0, g.lives - int(g.alive)), g.bombs
        many = spare + bombs
        step = min(32 * k, (room - 14 * k) / max(1, many))
        at = x - 13 * k
        spots = {}
        if not spare:
            words = "Last ship" if g.alive or g.lives else ""
            c.text(words, x, y, 20 * k, kit.alpha(PINK, a), weight="bold", align="right", anchor="middle")
            at -= c.measure(words, 20 * k, "bold") + 6 * k
        for what, n in (("ship", spare), ("bomb", bombs)):
            new = 0.0 if calm else pop(self.since[what], 0.5)
            shake = 5 * k * math.sin(self.since["empty"] * 50) * pop(self.since["empty"], 0.4) if what == "bomb" and not calm else 0.0
            for i in range(n):
                last = i == n - 1
                px = at - i * step + shake
                spots[what] = px
                if last and on_way[what]:
                    continue
                big = 1 + (0.6 * new if last else 0.0)
                if what == "ship":
                    ship(c, px, y, 0.95 * k * big, kit.alpha(kit.mix(kit.TEXT, LIME, new if last else 0.0), a))
                else:
                    self.icons.draw(c, "bomb", px, y - k, 27 * k * big, kit.alpha(GOLD, a))
            at -= n * step + (12 * k if n else 0.0)
        left = self._edges()[0] + (SIGN_H + 16) * k
        for what, i in (("bomb", None), ("ship", 2)):
            if not on_way[what] or what not in spots:
                continue
            t = ease(1.0 + self.since[what] / FLY)
            i = (g.gifts - 1) % 3 if i is None else i
            sx = self._gift_at(left, room, i)[2]
            px, py = sx + (spots[what] - sx) * t, y - 74 * k * math.sin(math.pi * t)
            c.glow(px, py, 30 * k, (*(GOLD if what == "bomb" else LIME), int(90 * a)))
            if what == "bomb":
                self.icons.draw(c, "bomb", px, py, (20 + 14 * math.sin(math.pi * t)) * k, kit.alpha(GOLD, a))
            else:
                ship(c, px, py, (0.62 + 0.6 * math.sin(math.pi * t) + 0.33 * t) * k, kit.alpha(LIME, a))

    def _pause(self, c, a: float) -> None:
        a *= self.touch_a
        if a < 0.01:
            return
        x, y, r = self.pause_at()
        self.plate(c, x - r, y - r, 2 * r, 2 * r, a, r)
        self.icons.draw(c, "pause", x, y, r * 0.95, kit.alpha(kit.TEXT, a))

    # ------------------------------------------------------------------ on the field
    def _points(self, c) -> None:
        """Points, where they were made; two that would cover each other are one above the other."""
        taken = []
        for p in reversed(self.points):
            k = p.age / POINTS
            size = min(33.0, 17.0 + 2.6 * math.log10(max(10, p.sum)) ** 1.25)
            if not self.view.calm:
                size *= 1.0 + 0.35 * pop(p.age, 0.16)
            x, y = self.view.screen(p.x, p.y - 12 - (0 if self.view.calm else 34 * (1 - (1 - k) ** 2)))
            text = f"+{p.sum:,}"
            wide = c.measure(text, size, "bold") / 2
            for _ in range(8):
                hit = next((t for t in taken if abs(t[0] - x) < t[2] + wide and abs(t[1] - y) < (t[3] + size) * 0.5), None)
                if hit is None:
                    break
                y = hit[1] - (hit[3] + size) * 0.5
            taken.append((x, y, wide, size))
            c.text(text, x, y, size, (*kit.mix(p.colour[:3], (255, 255, 255), 0.5)[:3], int(205 * (1 - k ** 2))), weight="bold", align="center", anchor="middle",
                   shadow=(0, 1, 6, (0, 0, 0, int(130 * (1 - k ** 2)))))

    def _room(self, name: str, box, dt: float) -> float:
        """How much of something said on the field may show: next to nothing as long as your ship or an enemy is under it."""
        g = self.game
        key = tuple(round(v / 8) for v in box)
        at = self.places.get(name)
        if at is None or at[0] != key:
            x, y, w, h = box
            p = [self.view.aim(q) for q in ((x - 18, y - 12), (x + w + 18, y - 12), (x - 18, y + h + 12), (x + w + 18, y + h + 12))]
            at = self.places[name] = (key, min(q[0] for q in p), min(q[1] for q in p), max(q[0] for q in p), max(q[1] for q in p))
        _key, x0, y0, x1, y1 = at
        busy = (g.alive and x0 < g.px < x1 and y0 < g.py < y1) or any(x0 < e.x < x1 and y0 < e.y < y1 for e in g.enemies)
        self.free[name] = kit.damp(self.free.get(name, 0.2 if busy else 1.0), 0.2 if busy else 1.0, 14, dt)
        return self.free[name]

    def _news(self, c, cx: float, dt: float) -> None:
        """A wave, one done with, another quarter of the yard, a ship less, a new best: under the old sign, for two seconds."""
        if self.news is None:
            return
        words, under, colour, age, life = self.news
        k = min(1.0, self.view.ui_size[0] / 860.0)
        size = 56 * k
        w = max(c.measure(words, size, "bold"), c.measure(under, 23 * k, "semibold", 0.12) if under else 0.0, 160)
        top = self.frame.top + 30
        a = min(1.0, age / 0.2 + float(self.view.calm), (life - age) / 0.4) * self._room("news", (cx - w / 2, top, w, 100 if under else 60), dt)
        y = top + 30 - (0.0 if self.view.calm else 14 * (1 - ease(age / 0.3)))
        c.shadow(cx - w / 2, y - 34, w, 96 if under else 60, radius=40, blur=90, color=(4, 5, 14, int(190 * a)), offset=(0, 0))
        c.text(words, cx, y, size, kit.alpha(kit.TEXT if colour not in (GOLD, PINK) else colour, a), weight="bold", align="center", anchor="middle")
        if under:
            c.text(under, cx, y + 48 * k, 23 * k, kit.alpha(colour, a), weight="semibold", align="center", anchor="middle", tracking=0.12)

    def _who(self, c, dt: float) -> None:
        """Beside an enemy of a kind that is new: what it is called, and what helps."""
        if self.meet is None:
            return
        e, t, dead = self.meet
        name, helps = FOES[e.kind]
        W = self.view.ui_size[0]
        x, y = self.view.screen(e.x, e.y)
        a = min(1.0, t / 0.2 + float(self.view.calm), (MEET - t) / 0.4, 1.0 - dead / 0.3)
        w = max(c.measure(name, 24, "bold") + 40, c.measure(helps, 19, "semibold")) + 32
        h, off = 68.0, e.r * 1.5 + 34
        low = y - off - h < self.frame.top + 6
        bx, by = max(12.0, min(W - w - 12.0, x - w / 2)), y + off if low else y - off - h
        others = sum(o is not e and not o.dead and abs(o.x - e.x) < 150 and abs(o.y - e.y) < 90 for o in self.game.enemies)
        self.free["who"] = kit.damp(self.free.get("who", 1.0), 0.35 if others > 3 else 1.0, 10, dt)
        a = max(0.0, a) * self.free["who"]
        colour = art.COLORS[e.kind]
        ex = max(bx + 24, min(bx + w - 24, x))
        c.line(ex, by if low else by + h, x, y + (e.r * 1.5 + 6 if low else -e.r * 1.5 - 6), 2.6, kit.alpha(colour, a))
        self.plate(c, bx, by, w, h, a, 16, colour=colour)
        foe(c, e.kind, bx + 29, by + 23, 12, a)
        c.text(name, bx + 50, by + 23, 24, kit.alpha(kit.TEXT, a), weight="bold", anchor="middle")
        c.text(helps, bx + 16, by + 49, 19, kit.alpha(SOFT, a), weight="semibold", anchor="middle")

    def _told(self, c, cx: float, H: float, dt: float) -> None:
        """A hint: at the near edge of the field, or below it where there is room."""
        if self.tip is None:
            return
        _name, words, t = self.tip
        W, bottom = self.view.ui_size[0], self.frame.bottom
        y = H - 50 if H - bottom > 96 else bottom - 52
        size = kit.fit_text(c, words, W - 150, 24, "semibold", 16)
        w = c.measure(words, size, "semibold") + 92
        a = min(1.0, t / 0.2 + float(self.view.calm), (TIP_TIME - t) / 0.3)
        if y < bottom:
            a *= max(0.35, self._room("tip", (cx - w / 2, y - 27, w, 54), dt))
        y += 0.0 if self.view.calm else 16 * (1.0 - ease(t / 0.25))
        self.plate(c, cx - w / 2, y - 27, w, 54, a, 27)
        self.icons.draw(c, "bulb", cx - w / 2 + 34, y, 26, kit.alpha(GOLD, a))
        c.text(words, cx - w / 2 + 60, y, size, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")

    # ------------------------------------------------------------------ before the first move
    def _keys(self) -> list:
        device = self.game.input.last_device
        if device == "touch":
            return []
        if device == "gamepad":
            return [("Left stick", "Move"), ("Right stick", "Aim and fire"), ("A", "Smart bomb")]
        return [("W A S D", "Move"), ("Mouse", "Aim, hold to fire"), ("Space", "Smart bomb")]

    def _goal(self) -> str:
        g = self.game
        if g.daily:
            return f"{g.before:,} to beat today" if g.before else "Today everybody gets the same enemies"
        if g.waves_mode:
            return f"{g.before:,} to beat, and {len(WAVES)} waves in all" if g.before else f"{len(WAVES)} waves, and a letter of the old signs for each"
        return f"{g.before:,} to beat" if g.before else "Every 45 seconds light another letter of the old sign"

    def _know(self) -> tuple:
        return ((self._draw_two, "Fly one way and fire another"), (self._draw_gems, "Ten gems raise what every hit is worth"),
                (self._draw_bomb, "A smart bomb clears the field round you"))

    def _start_box(self, h: float) -> tuple[float, float]:
        """Where the panel before the first move is: its upper edge, and how far to the right it may go. It is under your ship;
        on a touch screen over it, clear of the thumbs: above the old sign, or between that and the ship."""
        H, right = self.view.ui_size[1], self._edges()[1]
        if self.game.input.last_device != "touch":
            return H - 26.0 - h, right
        f, low = self.frame, self.top + SIGN_H * self.k + 14
        x, y, r = self.pause_at()
        if f.sign[1] - (y + r + 12) >= h + 27:
            return y + r + 12, right
        if f.sign[1] - low >= h + 27:
            return low, x - r - 14
        return f.top + 10, right

    def _before(self, c, W: float, H: float) -> None:
        """What to press; and in the first few games what there is to know, later what there is to beat."""
        a = self.ready_a * (1.0 if self.view.calm else ease((self.seen - 0.15) / 0.35))
        if a <= 0.01:
            return
        left, right = self._edges()
        device = self.game.input.last_device
        keys = self._keys()
        size = 19.0
        width = [c.measure(k, size, "semibold") + 26 + 10 + c.measure(v, size, "medium") for k, v in keys]
        gap = 34.0
        long = sum(width) + gap * max(0, len(keys) - 1)
        if keys and long > right - left - 48:           # no room for that much
            size, gap = 16.0, 18.0
            width = [c.measure(k, size, "semibold") + 20 + 8 + c.measure(v, size, "medium") for k, v in keys]
            long = sum(width) + gap * (len(keys) - 1)
        goal = self._goal()
        row = 54.0 if keys else 0.0
        over_it = device == "touch"                     # what to press is on its lower edge then
        h = (144.0 if self.cards else 78.0) + row + (14 if over_it else 0)
        y, right = self._start_box(h)
        w = min(1130.0 if self.cards else max(c.measure(goal, 23, "semibold"), long) + 68, right - left)
        y += 0.0 if self.view.calm else 30 * (1.0 - a) * (-1 if over_it else 1)
        x = min(W / 2 - w / 2, right - w)
        mid = x + w / 2
        self.plate(c, x, y, w, h, a, 24)
        if self.cards:
            col = w / 3
            small = w < 900
            for i, (draw, words) in enumerate(self._know()):
                px = x + i * col
                if i:
                    c.rect(px, y + (28 if over_it else 38), 1.4, 144 - 60, (255, 255, 255, int(38 * a)))
                draw(c, px + (10 if small else 20), y + (30 if over_it else 40), a)
                fs = 16 if small else 21
                tx = px + (112 if small else 132)
                lines = kit.wrap(c, words, col - (118 if small else 146), fs, "semibold", lines=4)
                for n, line in enumerate(lines):
                    c.text(line, tx, y + (72 if over_it else 82) + (n - (len(lines) - 1) / 2) * (fs + 6), fs, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
            if keys:
                c.rect(x + 24, y + 144 - 6, w - 48, 1.4, (255, 255, 255, int(38 * a)))
        else:
            c.text(goal, mid, y + (38 if over_it else 50), kit.fit_text(c, goal, w - 48, 23, "semibold", 15), kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
        kx, ky = mid - long / 2, y + h - row / 2 - 5
        for (key, what), kw in zip(keys, width, strict=True):
            cap = c.measure(key, size, "semibold") + (26 if size > 18 else 20)
            c.rect(kx, ky - 17, cap, 34, kit.alpha((38, 42, 62, 235), a), radius=9, border=1.2, border_color=(255, 255, 255, int(70 * a)))
            c.text(key, kx + cap / 2, ky, size, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
            c.text(what, kx + cap + (10 if size > 18 else 8), ky, size, kit.alpha(kit.TEXT, a), weight="medium", anchor="middle")
            kx += kw + gap
        words = {"touch": "Touch a stick to start", "gamepad": "Move a stick to start"}.get(device, "Press a key or click to start")
        self._pill(c, words, mid, y + h if over_it else y, a)

    def _pill(self, c, words: str, x: float, y: float, a: float, size: float = 26.0) -> None:
        """What to press, solid, on the edge of a sign."""
        beat = 1.0 if self.view.calm else 1.0 + 0.02 * math.sin(self.t * 4.2)
        w, h = (c.measure(words, size, "bold") + 60) * beat, (size + 28) * beat
        c.shadow(x - w / 2, y - h / 2, w, h, radius=h / 2, blur=24, color=(0, 0, 0, int(130 * a)))
        c.rect(x - w / 2, y - h / 2, w, h, kit.alpha(kit.TEXT, a), radius=h / 2)
        c.text(words, x, y, size * beat, kit.alpha(kit.INK, a), weight="bold", align="center", anchor="middle")

    def _beat(self, i: int, still: float, life: float = 2.6) -> float:
        """Where in its two and a half seconds a drawing is; the three take turns."""
        return still if self.view.calm else (self.seen + life - 0.35 * i) % life

    def _draw_two(self, c, x: float, y: float, a: float) -> None:
        """The ship goes to the right, and its shots go up."""
        t = self._beat(0, 1.0)
        fade = a * min(1.0, t / 0.2, (2.6 - t) / 0.3)
        sx, sy = x + 36 + 20 * t, y + 66
        for i in range(12):
            born = 0.1 + 0.2 * i
            if born < t:
                px, py = x + 36 + 20 * born, sy - 14 - 150 * (t - born)
                if py > y + 20:
                    c.line(px, py, px, py - 7, 3, kit.alpha((255, 222, 140), fade), 1.2)
        for i, (px, born) in enumerate(((x + 42, 0.62), (x + 64, 1.72), (x + 86, 2.75))):
            if t < born:
                foe(c, "c", px, y + 12 + 2 * math.sin(3 * t + i), 9, fade, 0.6 + t * 0.4)
            elif t < born + 0.3 and not self.view.calm:
                c.ring(px, y + 12, 6 + 34 * (t - born), 2, kit.alpha(art.COLORS["c"], fade * (1 - (t - born) / 0.3)))
        ship(c, sx, sy, 0.92, kit.alpha(kit.TEXT, fade))
        c.line(sx - 22, sy + 1, sx - 30, sy + 1, 3, kit.alpha(CYAN, fade * 0.8))

    def _draw_gems(self, c, x: float, y: float, a: float) -> None:
        """Ten tubes come on, and the number goes up."""
        t = self._beat(1, 1.2)
        n = min(STEPS, int(t / 0.15))
        done = t > 1.65
        cx, cy, r = x + 52, y + 42, 36.0
        new = 0.0 if self.view.calm else pop(t - 1.65, 0.5)
        c.circle(cx, cy, r, (0, 0, 0, int(120 * a)))
        for i in range(STEPS):
            a0 = -math.pi / 2 + (i + 0.5) * math.tau / STEPS - 0.225
            lit = i < n and (not done or new > 0.4)
            c.arc(cx, cy, r, 6, a0, a0 + 0.45, kit.alpha(LIME if lit else UNLIT, a), 1.2)
        c.text("×3" if done else "×2", cx, cy, 28 * (1 + 0.4 * new), kit.alpha(kit.mix(LIME, (255, 255, 255), 0.25), a), weight="bold", align="center", anchor="middle")
        if t < 1.5 and not self.view.calm:              # one after another flies in from the right
            k = t / 0.15 % 1.0
            gem(c, x + 100 - 14 * k, y + 8 + 10 * k, 8, kit.alpha(LIME, a * (1 - k * 0.6)))

    def _draw_bomb(self, c, x: float, y: float, a: float) -> None:
        """A ring of light goes out from the ship, and what it meets is gone."""
        t = self._beat(2, 0.95)
        fade = a * min(1.0, t / 0.2, (2.6 - t) / 0.3)
        cx, cy = x + 52, y + 44
        far = max(0.0, (t - 0.7) / 0.55) * 60
        for kind, dx, dy in (("w", -36, -22), ("c", 34, -26), ("s", 38, 20), ("c", -30, 26), ("w", 2, -34)):
            d = math.hypot(dx, dy)
            if far < d:
                k = 1.0 - 0.12 * min(1.0, t / 0.7)
                foe(c, kind, cx + dx * k, cy + dy * k, 8.5, fade, t * 0.8 + dx)
        if 0.0 < far < 60:
            c.ring(cx, cy, far, 4, kit.alpha(GOLD, fade * (1.2 - far / 60)), 1.3)
        ship(c, cx, cy + 2, 0.75, kit.alpha(kit.TEXT, fade))

    # ------------------------------------------------------------------ two thumbs
    def _thumbs(self, c) -> None:
        g, a = self.game, self.touch_a
        for side, words, colour in (("L", "Move", CYAN), ("R", "Aim", PINK)):
            st = g.sticks[side]
            if st is None:
                x, y = rests(self.view.ui_size)[side]
                c.circle(x, y, 93, (16, 18, 32, int(70 * a)), border=1.6, border_color=(255, 255, 255, int(46 * a)))
                c.text(words, x, y, 20, kit.alpha((255, 255, 255, 130), a), weight="semibold", align="center", anchor="middle")
                continue
            (x, y), (tx, ty) = st[1], st[2]
            dx, dy = tx - x, ty - y
            far = max(1.0, math.hypot(dx, dy) / (STICK - 6))
            c.circle(x, y, STICK, (16, 18, 32, int(70 * a)), border=2.4, border_color=(*colour, int(150 * a)))
            c.circle(x + dx / far, y + dy / far, KNOB, (*colour, int(190 * a)), border=2.4, border_color=(255, 255, 255, int(220 * a)))
        x, y, r = bomb_button(self.view.ui_size)
        some = g.bombs > 0
        colour = GOLD if some else kit.FAINT
        used = 0.0 if self.view.calm else pop(self.since["used"], 0.4)
        c.circle(x, y, r, (28, 26, 30, int(150 * a)), border=2.6, border_color=kit.alpha(colour, a))
        if used > 0.01:
            c.ring(x, y, r + 50 * (1 - used), 3.0, kit.alpha(GOLD, a * used))
        self.icons.draw(c, "bomb", x, y - 6, 48, kit.alpha(colour, a))
        c.text(str(g.bombs), x, y + 36, 18, kit.alpha(kit.TEXT if some else kit.FAINT, a), weight="bold", align="center", anchor="middle")

    # ------------------------------------------------------------------ when a run is over
    def _over(self, c, W: float, H: float) -> None:
        """How it went: the letters it lit, the score, how the multiplier climbed, what lost ships cost, and what was shot down."""
        g, calm = self.game, self.view.calm
        t = g.over_t - FROM
        a = float(t > 0) if calm else ease(t / 0.3)
        a *= ease(1.0 - self.gone / 0.12)
        if a <= 0.004:
            return
        c.rect(0, 0, W, H, (5, 5, 16, int(110 * a)))
        x, y, w, h = self._panel()
        y += 0.0 if calm else 30 * (1.0 - a)
        self.plate(c, x, y, w, h, a, 30, solid=1.0)
        now = 9.0 if calm else t
        if h < 700:
            left, room = x + 46, 494.0
            self._words_of(c, left, y, room, a, now)
            self._letters(c, left, y + 384, room, a, now, 2)
            self._climb(c, x + 596, y + 50, w - 596 - 46, 348, a, now)
            self._facts(c, x + 596, y + 462, w - 596 - 46, a)
            self._shot_down(c, x + 46, y + 514, w - 92, a, now)
        else:
            left, room = x + 36, w - 72
            self._words_of(c, left, y - 8, room, a, now)
            self._letters(c, left, y + 350, room, a, now, 4 if room >= 600 else 2)
            self._climb(c, left, y + 450, room, 176, a, now)
            self._facts(c, left, y + 654, room, a)
            self._shot_down(c, left, y + 692, room, a, now)
        if g.over_t > SKIP_AFTER:
            device = g.input.last_device
            words = {"touch": "Tap to go on", "gamepad": "Press A to go on", "mouse": "Click to go on"}.get(device, "Press a key to go on")
            again = restart_key(device)
            b = a * (1.0 if calm else ease((g.over_t - SKIP_AFTER) / 0.25))
            self._pill(c, words + (f", {again} to play again" if again else ""), W / 2, y + h, b, 22)

    def _words_of(self, c, x: float, y: float, room: float, a: float, t: float) -> None:
        g = self.game
        title, tip = g.ending()
        c.text(f"{self.mode.upper()}   ·   {PLACES[g.place()].upper()}", x, y + 50, 16, kit.alpha(SOFT, a), weight="semibold", tracking=0.12, anchor="middle")
        won = g.waves_mode and g.lives > 0
        c.text(title, x, y + 108, kit.fit_text(c, title, room, 48), kit.alpha(GOLD if won or g.beaten else kit.TEXT, a), weight="bold")
        text = f"{round(g.score * ease(t / 0.9)):,}"
        c.text(text, x - 2, y + 212, kit.fit_text(c, f"{g.score:,}", room, 104), kit.alpha(kit.TEXT, a), weight="bold")
        best = "Best" if g.daily is None else "Today's best"
        under = f"New best. It was {g.before:,}" if g.beaten else f"{best} {g.before:,}" if g.before else "The first one to beat"
        c.text(under, x, y + 242, 21, kit.alpha(GOLD if g.beaten else SOFT, a), weight="semibold", anchor="middle")
        lines = kit.wrap(c, tip, room - 38, 22, "semibold", lines=2)
        near = bool(g.before) and g.score >= g.before * (1.0 - CLOSE)
        self.icons.draw(c, "trophy" if won or g.beaten else "flag" if near else "bulb", x + 12, y + 290, 25, kit.alpha(GOLD, a))
        for n, line in enumerate(lines):
            c.text(line, x + 38, y + 290 + 29 * n, 22, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")

    def _letters(self, c, x: float, y: float, room: float, a: float, t: float, across: int) -> None:
        """The four old signs, with the letters this run has lit. After the last one it is their second round: those burn gold."""
        g = self.game
        lit = g.lit
        c.text(f"{count(lit, 'letter')} lit" if lit else "Not a letter lit yet", x, y, 16, kit.alpha(SOFT, a), weight="semibold", tracking=0.06, anchor="middle")
        col, size, step = room / across, 33.0 if across == 2 else 27.0, 34.0 if across == 2 else 26.0
        for i, look in enumerate(art3d.LOOKS.values()):
            px, py = x + (i % across) * col, y + 38 + (i // across) * 46
            for j, ch in enumerate(look.word):
                n = i * 5 + j
                on = n < min(lit, 20) and t > 0.5 + 0.045 * n
                again = n < lit - 20
                tube = GOLD if again else look.tubes[0]
                at = px + (j + 0.5) * step
                if on:
                    c.glow(at, py, size * 0.85, (*tube, int(46 * a)))
                    c.text(ch, at, py, size, kit.alpha(kit.mix(tube, (255, 255, 255), 0.3), a), weight="bold", align="center", anchor="middle", intensity=1.25)
                else:
                    c.text(ch, at, py, size, kit.alpha((92, 94, 122), a), weight="bold", align="center", anchor="middle")

    def _climb(self, c, x: float, y: float, w: float, h: float, a: float, t: float) -> None:
        """How the multiplier went from the first second to the last, and under it when ships were lost and smart bombs set off."""
        g = self.game
        c.text("MULTIPLIER", x, y, 16, kit.alpha(SOFT, a), weight="semibold", tracking=0.12, anchor="middle")
        c.text(f"×{g.best_mult} at best", x + w, y, 21, kit.alpha(kit.mix(LIME, (255, 255, 255), 0.25), a), weight="bold", align="right", anchor="middle")
        top, low = y + 30, y + h - 46
        last, most = max(1.0, g.play_t), max(2, g.best_mult)
        tx = lambda s: x + w * min(1.0, s / last)  # noqa: E731
        ty = lambda m: low - (low - top) * (m - 1) / (most - 1) * 0.96 - 2  # noqa: E731
        every = next(n for n in (1, 2, 5, 10, 20) if (most - 1) / n <= 4.5)
        for m in range(every, most + 1, every):
            if m > 1:
                c.rect(x, ty(m) - 0.7, w, 1.4, (255, 255, 255, int(22 * a)))
        c.rect(x, low, w, 1.6, (255, 255, 255, int(80 * a)))
        upto = last * ease((t - 0.35) / 1.1)
        steps = [*g.climb, (last, g.climb[-1][1])]
        line = kit.alpha(LIME, a)
        for (t0, m), (t1, n) in zip(steps, steps[1:], strict=False):
            if t0 > upto:
                break
            x0, x1, my = tx(t0), tx(min(t1, upto)), ty(m)
            c.rect(x0, my, max(0.5, x1 - x0), low - my, kit.alpha((*LIME, 34), a))
            c.line(x0, my, x1, my, 2.6, line, 1.1)
            if n != m and t1 <= upto:
                c.line(x1, my, x1, ty(n), 2.6, line if n > m else kit.alpha(PINK, a), 1.1)
        rail = low + 20
        for s in g.bombed:
            if s <= upto:
                self.icons.draw(c, "bomb", tx(s), rail, 18, kit.alpha(GOLD, a))
        for k in g.losses:
            if k.at <= upto:
                px = min(x + w - 7, tx(k.at))
                c.circle(px, rail, 13, (14, 15, 30, int(255 * a)))
                ship(c, px, rail, 0.62, kit.alpha(PINK, a))
        dear = max(g.losses, key=lambda k: k.mult - k.left, default=None)
        if dear is not None and dear.mult - dear.left >= 2 and dear.at <= upto:
            words = f"×{dear.mult} to ×{dear.left}"
            wide = c.measure(words, 17, "bold")
            px = tx(dear.at)
            right = px + wide + 14 <= x + w
            py = min(low - 15, ty(dear.left) + 19)      # under the line, which goes up from there
            at = px + 10 if right else px - 10 - wide
            c.rect(at - 5, py - 13, wide + 10, 26, (14, 15, 30, int(205 * a)), radius=6)
            c.text(words, at, py, 17, kit.alpha(PINK, a), weight="bold", anchor="middle")
        c.text("0:00", x, low + 42, 15, kit.alpha(SOFT, a), weight="semibold", anchor="middle")
        c.text(g.clock, x + w, low + 42, 15, kit.alpha(SOFT, a), weight="semibold", align="right", anchor="middle")
        # what the two marks are
        marks = [("ship", count(len(g.losses), "ship") + " lost", PINK)] if g.losses else []
        marks += [("bomb", count(len(g.bombed), "smart bomb"), GOLD)] if g.bombed else []
        long = sum(c.measure(words, 15, "semibold") + 26 for _m, words, _c in marks) + 22 * max(0, len(marks) - 1)
        at = x + w / 2 - long / 2
        for mark, words, colour in marks:
            if mark == "ship":
                ship(c, at + 8, low + 42, 0.55, kit.alpha(colour, a))
            else:
                self.icons.draw(c, "bomb", at + 8, low + 41, 17, kit.alpha(colour, a))
            c.text(words, at + 26, low + 42, 15, kit.alpha(SOFT, a), weight="semibold", anchor="middle")
            at += c.measure(words, 15, "semibold") + 48

    def _facts(self, c, x: float, y: float, w: float, a: float) -> None:
        """What became of the gems."""
        g = self.game
        got, gone = g.gems_got, g.gems_gone
        gem(c, x + 9, y, 13, kit.alpha(LIME, a))
        words = f"{got:,} of {got + gone:,} gems picked up" if got + gone else "No gems yet"
        c.text(words, x + 28, y, 20, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle")
        bx = x + 28 + c.measure(words, 20, "semibold") + 20
        if got + gone and x + w - bx > 40:
            c.rect(bx, y - 4, x + w - bx, 8, kit.alpha(UNLIT, a), radius=4)
            c.rect(bx, y - 4, max(8, (x + w - bx) * got / (got + gone)), 8, kit.alpha(LIME, a), radius=4, intensity=1.1)

    def _shot_down(self, c, x: float, y: float, w: float, a: float, t: float) -> None:
        """How many of each kind, with the small ones out of a splitter counted among them."""
        g = self.game
        c.rect(x, y, w, 1.4, (255, 255, 255, int(38 * a)))
        col = w / len(KINDS)
        k = ease((t - 0.4) / 0.8)
        for i, (kind, (name, _helps)) in enumerate(KINDS.items()):
            n = g.downed[kind] + (g.downed["m"] if kind == "s" else 0)
            at, b = x + i * col, a * (1.0 if n else 0.45)
            wide = col > 160
            foe(c, kind, at + 26, y + 50, 19 if wide else 16, b, 0.0 if self.view.calm else 0.5 * math.sin(self.t * 1.2 + i))
            c.text(f"{round(n * k):,}", at + 60, y + (42 if wide else 40), 32 if wide else 26, kit.alpha(kit.TEXT, b), weight="bold", anchor="middle")
            c.text(name, at + (60 if wide else 6), y + (70 if wide else 84), 17 if wide else 15, kit.alpha(SOFT, b), weight="semibold", anchor="middle")

    # ------------------------------------------------------------------ before anything can be seen
    def loading(self, gfx, dt: float) -> None:
        """The first game after the window opens waits a moment for its yard: the sign's letters come on one after another."""
        self.t += dt
        self.waited += dt
        W, H = self.view.ui_size
        a = 1.0 if self.view.calm else ease((self.waited - WAIT) / 0.4)
        look = self.view.look
        c = gfx.begin_ui()
        c.gradient(0, 0, W, H, (13, 13, 26), (24, 18, 38))
        size, step = 120.0, 104.0
        for i, ch in enumerate(look.word):
            on = 1.0 if self.view.calm else ease(min((self.waited - 0.5 - i * 0.32) / 0.18, 1.0))
            x = W / 2 + (i - (len(look.word) - 1) / 2) * step
            c.text(ch, x, H * 0.46, size, kit.alpha((70, 70, 84), a), weight="bold", align="center", anchor="middle")
            if on > 0:
                c.glow(x, H * 0.46, 110, (*look.tubes[0], int(60 * on * a)))
                c.text(ch, x, H * 0.46, size, kit.alpha(kit.mix(look.tubes[0], (255, 255, 255), 0.25), a * on), weight="bold", align="center", anchor="middle", intensity=1.5)
        c.text("Switching on the yard", W / 2, H * 0.46 + 120, 28, kit.alpha(kit.DIM, a), weight="semibold", align="center", anchor="middle")
        c.end()
