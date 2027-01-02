"""Serpent's interface in the engine window, in UI pixels (1080 tall): words on the picture, and none of them on the floor.

On the left stands what the run is worth, on the right how long the serpent is and how fast, and in the middle something is said only when
there is something to say. What one has to know without looking away from the floor is told there: what a bite was worth, and a ring round
everything that won't wait. Round the golden fruit and the snail it shows how long they stay, and round an ordinary one how long the streak does.
When it is over a panel tells the run: how it ended, every bite of it, and what was eaten.
"""

from __future__ import annotations

import functools
import math
from pathlib import Path

import pygame

from ...engine.canvas import Strokes
from ...shell import kit
from ...shell.brand import FONT
from . import fruit3d, story
from . import game as rules
from .layouts import COLS, ROWS

PICTURES = Path(__file__).resolve().parents[2] / "assets" / "serpent" / "fruit.png"
WHITE, GOLD, COOL, RED = (255, 252, 244), (255, 212, 122), (150, 226, 246), (255, 128, 110)
DARK = (7, 12, 10)
RISE = 0.85                                          # seconds that a word stays over the floor
WAIT = 0.35                                          # seconds until it is said that the house isn't ready yet
WIDE, ROOMY = 1240.0, 1860.0                         # from the one width on something can be said between the numbers, from the other on trophies fit beside it
UNDER = 108.0                                        # below the panel at the end: its buttons or keys
OPENS = 0.35                                         # seconds from the last leaf until the panel comes
BARS = 78                                            # so many bites have a bar of their own
RULES = {"Classic": "The edge ends the run, and so does your own tail", "Wrap": "Whoever swims out on one side comes in on the other",
         "Maze": "After every five fruits the pots stand somewhere else"}
SAID = {"ring": ("Eat before the ring closes", "Each bite in a row counts more, up to x5"),
        "gold": ("A golden fruit", "It is worth more the sooner you get there"),
        "slow": ("A snail", f"Eat it, and all is slow for {rules.SLOW_TIME:.0f} seconds"),
        "pots": ("New pots", "Keep off the squares that light up")}


def ease(k: float) -> float:
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


def shade(a: float = 1.0) -> dict:
    """Words lie on leaves and tiles: they bring their own shadow."""
    return dict(shadow=(0, 2, 11, (4, 10, 8, int(225 * a))))


def invitation(device: str, again: bool = False) -> str:
    """How to begin, or to go on after a pause."""
    how = {"touch": "Swipe", "mouse": "Click beside its head", "gamepad": "Push the stick"}.get(device, "Press an arrow key")
    return f"{how} to {'go on' if again else 'start'}"


def bars(meals: list, most: int = BARS) -> list[tuple]:
    """The bites of a run, or of a long one as many together as it takes until they fit: [(which fruit, how high, points of its golden ones), ...].
    What is higher than 1 was part of a streak."""
    n, out = max(1, math.ceil(len(meals) / most)), []
    for i in range(0, len(meals), n):
        some = meals[i:i + n]
        gold = max((points for kind, points, _s in some if kind == "gold"), default=0)
        fruit = [one for one in some if one[2]] or some
        out.append(("gold" if gold else fruit[len(fruit) // 2][0], sum(one[2] for one in fruit) / len(fruit), gold))
    return out


class Hud:
    def __init__(self, view, icons=None, pictures=None):
        self.view, self.icons, self.pictures = view, icons, pictures
        self.t = self.waited = 0.0
        self.words: list = []                        # [text, where on the floor (cells), colour, size, seconds since]
        self.shown = 0.0                             # the points, on their way up
        self.pop, self.fast = 0.0, 9.0               # how much its multiplier still swells, and seconds since it last got faster
        self.start = 1.0                             # how much of what is said before the first step is to be seen,
        self.rest = 0.0                              # and of what is said after a pause
        self.meals: list[tuple] = []                 # every bite: (which fruit, points, streak)
        self.opened = 0.0                            # seconds since the panel at the end began to open
        self.title, self.tip, self.way = "", "", None
        self.drawn = None, None                      # the panel's drawings, and where they were laid down

    @property
    def game(self):
        return self.view.game

    # ------------------------------------------------------------------ where things are
    @property
    def scale(self) -> float:
        """Smaller only where it would not fit otherwise."""
        W, _H = self.view.ui_size
        return min(1.0, W / 860.0)

    @property
    def wide(self) -> bool:
        return self.view.ui_size[0] - self.aside * 2 >= WIDE

    @property
    def aside(self) -> float:
        """How far the numbers on the right make room for the pause button."""
        return 84.0 if "pause" in self.buttons() else 0.0

    def notices(self) -> tuple:
        """Where trophies are told, each strip (from, to, how far down): over the floor, beside the points. They don't cover any of it."""
        W, H = self.view.ui_size
        if self.game.dying:
            return ((20.0, W - 20.0, 20.0),)
        right = W - 388.0 - self.aside
        if W - self.aside * 2 >= ROOMY:
            return (360.0, W / 2 - 250.0, 20.0), (W / 2 + 250.0, right, 20.0)
        low = self.view.screen(COLS / 2, ROWS + 0.3)[1] + 14.0
        if H - low >= 90.0:                          # there is room below the floor
            return ((20.0, W - 20.0, low),)
        return ((350.0, right, 20.0),)

    @property
    def hushed(self) -> bool:
        """A trophy is being told where something would be said in the middle: that waits."""
        places = self.notices()
        return len(places) == 1 and places[0][2] < 100.0 and any(one[6] for one in self.game.app.toasts.items)

    def finish(self) -> tuple[str, str]:
        self.title = story.heading(self.game)
        self.tip, self.way = story.advice(self.game)
        return self.title, self.tip

    def panel(self) -> tuple[float, float, float, float]:
        """The panel at the end: x, y, width and height."""
        W, H = self.view.ui_size
        w, h = (1320.0, 384.0) if W >= 1380 else (min(760.0, W - 32.0), 700.0)
        return W / 2 - w / 2, H - UNDER - h, w, h

    def buttons(self) -> dict:
        """What can be clicked or tapped: x, y, width and height."""
        W, H = self.view.ui_size
        device = self.game.input.last_device
        if self.game.dying:
            if self.opened <= 0.5:                   # (nothing can be hit that isn't to be seen yet)
                return {}
            return {"again": (W / 2 - 222, H - UNDER + 24, 236.0, 60.0), "results": (W / 2 + 32, H - UNDER + 24, 190.0, 60.0)} if device in ("mouse", "touch") else {}
        return {"pause": (W - 92.0, 26.0, 64.0, 64.0)} if device == "touch" else {}

    def at(self, pos) -> str | None:
        """Which of them is there."""
        return next((k for k, (x, y, w, h) in self.buttons().items() if x <= pos[0] <= x + w and y <= pos[1] <= y + h), None)

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        if kind == "eat":
            it = kw["item"]
            self.meals.append((self.view.sight.kind(it), kw["points"], kw["streak"]))
            text = f"+{kw['points']}" + (f"  x{kw['streak']}" if kw["streak"] > 1 else "")
            self.words.append([text, it.pos, GOLD if it.kind == rules.GOLD else COOL if it.kind == rules.SLOW else WHITE, 40 if it.kind == rules.GOLD else 32, 0.0])
            del self.words[:-6]
            self.pop = 1.0
        elif kind == "faster":
            self.fast = 0.0

    # ------------------------------------------------------------------ frame
    def draw(self, gfx, dt: float) -> None:
        g, calm = self.game, self.view.calm
        self.t += dt
        self.fast += dt
        self.pop *= math.exp(-6.0 * dt)
        self.shown = g.score if calm or g.dying else min(g.score, self.shown + max(40.0, (g.score - self.shown) * 9.0) * dt)
        self.start = float(not g.started) if calm else kit.damp(self.start, float(not g.started), 9, dt)
        self.rest = float(g.resting) if calm else kit.damp(self.rest, float(g.resting), 12, dt)
        for w in self.words:
            w[4] += dt
        self.words = [w for w in self.words if w[4] < RISE]
        over = g.dying and self.view.sight.dead > self.view.sight.over_after(g) + OPENS
        self.opened = self.opened + dt if over else 0.0
        W, H = self.view.ui_size
        c = gfx.begin_ui(FONT)
        c.gradient(0, 0, W, 190 * self.scale, (*DARK, 178), (*DARK, 0))
        self._floor(c)
        gone = ease(self.opened / 0.35)              # the numbers leave: the panel tells them
        if gone < 1.0:
            with c.transform((0.0, 0.0 if calm else -170.0 * gone)):
                self._left(c, 1.0 - gone)
                self._right(c, W, 1.0 - gone)
            self._middle(c, W, 1.0 - gone)
        if self.start > 0.02 and not g.dying:
            self._foot(c, W, H, self.start)
        elif self.rest > 0.02 and not g.dying:
            self._foot(c, W, H, self.rest, again=True)
        if self.opened > 0.0 and g.app.top is g:     # (the results tell it in their own words)
            self._end(c, W, H)
        self._buttons(c)
        c.end()

    def _floor(self, c) -> None:
        """What belongs to a place on the floor: how long something can wait, and what a bite was worth."""
        g, view = self.game, self.view
        for it in g.items if not g.dying else ():
            left = 1.0 - it.age / it.ttl if it.ttl else g.streak_t / rules.STREAK_WINDOW if g.streak else 0.0
            if it.age <= 0.3 or left <= 0.0:
                continue
            x, y = view.screen(*it.pos, 0.09)
            r = 0.76 * (view.screen(it.pos[0] + 1, it.pos[1], 0.09)[0] - x)
            colour, a = {rules.GOLD: GOLD, rules.SLOW: COOL}.get(it.kind, WHITE), 1.0 if view.calm else ease((it.age - 0.3) / 0.2)
            thick = 4.2 if it.ttl else 3.0
            c.ring(x, y, r, thick + 2.0, (*DARK, int(70 * a)))
            c.arc(x, y, r, thick, -math.pi / 2, -math.pi / 2 + math.tau * max(0.001, min(1.0, left)), (*colour, int(255 * a)))
        for text, pos, colour, size, t in self.words:
            x, y = view.screen(*pos, 0.2)
            up = 0.0 if view.calm else 50.0 * (1.0 - (1.0 - t / RISE) ** 2)
            a = min(1.0, (RISE - t) / 0.3)
            size *= max(0.62, min(1.0, (view.screen(pos[0] + 1, pos[1], 0.2)[0] - x) / 50.0))     # (where the floor is small they are, too: the next fruit may lie right behind)
            half = c.measure(text, size, "bold") / 2
            c.text(text, min(view.ui_size[0] - half - 8, max(half + 8, x)), y - 36 - up, size, (*colour, int(255 * a)), weight="bold", align="center", **shade(a))

    def _left(self, c, a: float) -> None:
        g, k = self.game, self.scale
        x, line = 48 * k if not self.wide else 56.0, 76 * k
        if self.start > 0.5:
            a *= self.start * 2 - 1
            name = "Today's challenge" if g.daily is not None else g.mode_name
            under = f"Your best is {g.before:,}" if g.before else self.view.look.name
            c.text(name, x, line, 52 * k, (*WHITE, int(255 * a)), weight="bold", **shade(a))
            c.text(under, x + 2, line + 38 * k, 25 * k, (*WHITE, int(225 * a)), weight="semibold", **shade(a))
            return
        a *= 1.0 - self.start * 2
        beaten = g.beaten
        wide = c.text(f"{int(self.shown):,}", x, line, 62 * k, (*(GOLD if beaten else WHITE), int(255 * a)), weight="bold", **shade(a))[2]
        if g.streak > 1 and not g.dying:
            swell = 1.0 if self.view.calm else 1.0 + 0.22 * self.pop
            at = x + wide + 26 * k
            c.text(f"x{g.streak}", at, line, 42 * k * swell, (*GOLD, int(255 * a)), weight="bold", **shade(a))
        under = "New best" if beaten else f"Best {g.before:,}" if g.before else story.many(g.eaten, "fruit")
        c.text(under, x + 2, line + 38 * k, 25 * k, (*(GOLD if beaten else WHITE), int(225 * a)), weight="semibold", **shade(a))

    def _right(self, c, W: float, a: float) -> None:
        """How long it is, and how fast: a scale lights up for every speed."""
        g, k = self.game, self.scale
        a *= max(0.0, 1.0 - self.start * 1.6)
        if a <= 0.01:
            return
        edge, line = W - (48 * k if not self.wide else 56.0) - self.aside, 76 * k
        ink = (*WHITE, int(225 * a))
        c.text(str(len(g.body)), edge, line, 62 * k, (*WHITE, int(255 * a)), weight="bold", align="right", **shade(a))
        c.text("Length", edge, line + 38 * k, 25 * k, ink, weight="semibold", align="right", **shade(a))
        step, size = 21.0 * k, 15.0 * k
        right = edge - 142 * k
        beat = 0.0 if self.view.calm else math.exp(-4.0 * self.fast)
        for i in range(rules.TOP):
            x, y = right - (rules.TOP - 1 - i) * step - size * 0.7, line - 20 * k
            on, last = i < g.speed_level, i == g.speed_level - 1
            s = size * (1.0 + 0.7 * beat * last)
            c.rect(x - s / 2 - 2, y - s / 2 - 2, s + 4, s + 4, (*DARK, int(120 * a)), radius=4, rotation=math.pi / 4)
            c.rect(x - s / 2, y - s / 2, s, s, (*(GOLD if on else WHITE), int((255 if on else 64) * a)), radius=3, rotation=math.pi / 4)
        c.text("Top speed" if g.speed_level == rules.TOP else "Speed", right, line + 38 * k, 25 * k, ink, weight="semibold", align="right", **shade(a))

    # ------------------------------------------------------------------ what is said in the middle
    def speech(self) -> tuple | None:
        """(what, sub, picture, how much of a bar is left, colour, how much of it is to be seen): the one thing that matters most, or None."""
        g = self.game
        if g.dying or self.start > 0.5 or self.hushed:
            return None
        said, seen = g.lesson, 1.0
        if said is not None:
            seen = min(1.0, said[1] * 4, (rules.LESSON - said[1]) * 5) if not self.view.calm else 1.0
        if g.incoming is not None:
            return SAID["pots"][0], SAID["pots"][1] if said is not None and said[0] == "pots" else "", None, max(0.0, g.incoming_t) / rules.WARN_TIME, WHITE, 1.0
        if said is not None and said[0] != "pots":
            return *SAID[said[0]], {"gold": "gold", "slow": "slow"}.get(said[0]), None, WHITE, seen
        if g.slow_t > 0.0:
            return "Slow", "", "slow", g.slow_t / rules.SLOW_TIME, COOL, min(1.0, g.slow_t * 5)
        return None

    def _middle(self, c, W: float, a: float) -> None:
        said = self.speech()
        if said is None or a <= 0.0:
            return
        words, sub, picture, bar, colour, seen = said
        a, k = a * seen, self.scale
        x, y = W / 2, 70.0 if self.wide else 206.0 * k
        if not self.wide:
            c.gradient(0, y - 74 * k, W, 82 * k, (*DARK, 0), (*DARK, int(120 * a)))
            c.gradient(0, y + 8 * k, W, 82 * k, (*DARK, int(120 * a)), (*DARK, 0))
        room = W - 40 if not self.wide else 480.0
        size = kit.fit_text(c, words, room - 70 * k, 40 * k, "bold", 20)
        wide = c.measure(words, size, "bold")
        c.text(words, x, y, size, (*colour, int(255 * a)), weight="bold", align="center", **shade(a))
        if picture is not None:
            self._picture(c, picture, x - wide / 2 - 40 * k, y - 15 * k, 64 * k, a)
        if bar is not None:
            w = 200.0 * k
            c.rect(x - w / 2 - 2, y + 17 * k - 2, w + 4, 7 * k + 4, (*DARK, int(130 * a)), radius=5.5 * k)
            c.rect(x - w / 2, y + 17 * k, w, 7 * k, (*WHITE, int(70 * a)), radius=3.5 * k)
            c.rect(x - w / 2, y + 17 * k, max(7.0 * k, w * bar), 7 * k, (*(GOLD if colour == WHITE else colour), int(255 * a)), radius=3.5 * k)
        if sub:
            c.text(sub, x, y + (56 if bar is not None else 38) * k, kit.fit_text(c, sub, room, 26 * k, "semibold", 15), (*GOLD, int(255 * a)), weight="semibold", align="center", **shade(a))

    def _picture(self, c, kind: str, x: float, y: float, size: float, a: float = 1.0) -> None:
        """A small picture of something that is eaten, around x and y."""
        if self.pictures is not None:
            i, n = fruit3d.FRUIT.index(kind), len(fruit3d.FRUIT)
            c.image(self.pictures, x - size / 2, y - size / 2, size, size, color=(255, 255, 255, int(255 * a)), src=(i / n, 0.0, (i + 1) / n, 1.0))

    def _foot(self, c, W: float, H: float, a: float, again: bool = False) -> None:
        """Before the first step: how to begin, and what this house is about. ``again``: after a pause it waits for somebody, too."""
        g, k = self.game, self.scale
        words = invitation(g.input.last_device, again)
        sub = "It waits for you" if again else f"{RULES.get(g.mode_name, RULES['Classic'])}" + (". The same fruit for everybody" if g.daily is not None and W >= WIDE else "")
        c.gradient(0, H - 230, W, 230, (*DARK, 0), (*DARK, int(215 * a)))
        c.text(words, W / 2, H - 74, kit.fit_text(c, words, W - 48, 42 * max(k, 0.8), "bold", 20), (*WHITE, int(255 * a)), weight="bold", align="center", **shade(a))
        c.text(sub, W / 2, H - 34, kit.fit_text(c, sub, W - 48, 27 * max(k, 0.8), "semibold", 15), (*GOLD, int(255 * a)), weight="semibold", align="center", **shade(a))

    def _buttons(self, c) -> None:
        g = self.game
        if g.dying and g.app.top is not g:
            return
        on = self.at(g.input.mouse_pos) if g.input.last_device == "mouse" else None
        for name, (x, y, w, h) in self.buttons().items():
            c.rect(x, y, w, h, (*DARK, 150), radius=h / 2)
            words, icon = {"again": ("Play again", "restart"), "results": ("Results", "trophy")}.get(name, ("", name))
            kit.pill(c, self.icons, x, y, w, h, words, icon=icon, primary=name == "again", hover=float(on == name), size=24)

    @staticmethod
    def _keys(c, middle: float, y: float, keys: list) -> None:
        wide = [max(c.measure(k, 18, "semibold") + 18, 32) + 34 + c.measure(label, 20) for k, label in keys]
        x = middle - sum(wide) / 2 + 12
        for (k, label), more in zip(keys, wide, strict=True):
            kit.keycap(c, x, y, k, label, size=20, words=kit.TEXT)
            x += more

    # ------------------------------------------------------------------ the end
    def _end(self, c, W: float, H: float) -> None:
        """The run, told over the floor: what it came to, how it ended, and every bite of it."""
        g, calm = self.game, self.view.calm
        k = ease(self.opened / 0.4)
        x, y, w, h = self.panel()
        c.rect(0, 0, W, H, (*DARK, int(84 * k)))
        c.gradient(0, y - 160, W, H - y + 160, (*DARK, 0), (*DARK, int(205 * k)))
        with c.transform((0, 0 if calm else 36 * (1 - k))):
            kit.glass(c, x, y, w, h, radius=26, fill=(13, 19, 16, int(238 * k)), border=(240, 255, 235, int(44 * k)))
            if k < 0.6:
                return
            if w > 1000:
                self._told(c, x + 40, y, 330.0)
                self._tips(c, x + 40, y + 306, 336.0, 3)
                self._plan(c, x + 412, y + 30, 12.0)
                self._bites(c, x + 790, y + 30, w - 790 - 40, 196.0)
                self._fruit(c, x + 790, y + 312, w - 790 - 40)
            else:
                cell = 9.0 if w > 620 else 7.5
                self._told(c, x + 28, y, w - 56, facts_right=True)
                self._plan(c, x + 28, y + 204, cell)
                self._tips(c, x + 28 + (COLS + 1) * cell + 22, y + 252, w - 56 - (COLS + 1) * cell - 22, 6)
                self._bites(c, x + 28, y + 424 - (9.0 - cell) * 20, w - 56, 168.0)
                self._fruit(c, x + 28, y + 656, w - 56)
        if self.opened > 0.5 and not self.buttons():
            pad = g.input.last_device == "gamepad"
            self._keys(c, W / 2, H - UNDER + 36, [("A", "Play again"), ("Start", "Results")] if pad else [("Space", "Play again"), ("Enter", "Results")])

    def _told(self, c, x: float, y: float, w: float, facts_right: bool = False) -> None:
        g = self.game
        up = 1.0 if self.view.calm else ease((self.opened - 0.25) / 0.8)
        c.text(self.title, x, y + 58, kit.fit_text(c, self.title, w * (0.56 if facts_right else 1.0), 36, "bold", 22), GOLD if g.beaten else WHITE, weight="bold")
        points = f"{round(g.score * up):,}"
        c.text(points, x - 3, y + 138, 84, WHITE, weight="bold")
        if g.beaten:
            words = f"{g.score - g.before:,} more than before"
        elif g.before is not None:
            words = f"{g.before - g.score:,} below your best" if g.score < g.before else "The same as your best"
        else:
            words = f"Your first run in {g.mode_name}"
        c.text(words, x, y + 176, 23, (*WHITE, 210), weight="semibold")
        facts = [("Length", str(len(g.body))), ("Best streak", f"x{max(1, g.best_streak)}"), ("Time", story.clock(g.run_time))]
        if facts_right:
            for i, (name, value) in enumerate(facts):
                at = y + 58 + 42 * i
                c.text(value, x + w, at, 30, WHITE, weight="bold", align="right")
                c.text(name, x + w - 104, at, 21, (*WHITE, 175), weight="semibold", align="right")
            return
        for i, (name, value) in enumerate(facts):
            at = x + (0, 104, 232)[i]
            c.text(value, at, y + 232, 32, WHITE, weight="bold")
            c.text(name, at, y + 260, 20, (*WHITE, 175), weight="semibold")

    def _tips(self, c, x: float, y: float, w: float, lines: int) -> None:
        for i, line in enumerate(kit.wrap(c, self.tip, w, 21, "medium", lines)):
            c.text(line, x, y + 27 * i, 21, (*GOLD, 240), weight="medium")

    def _replay(self, c, name: str, where: tuple, draw) -> Strokes:
        """Something that doesn't change any more is drawn once."""
        key = (*where, c.scale, len(self.meals))
        if self.drawn[1] is None or self.drawn[1].get(name) != key:
            made, known = self.drawn if self.drawn[1] is not None else ({}, {})
            made[name], known[name] = Strokes(), key
            with c.record(made[name]):
                draw()
            self.drawn = made, known
        return self.drawn[0][name]

    def _plan(self, c, x: float, y: float, cell: float) -> None:
        """How it ended, from straight above: the floor with everything on it, and the place where it was."""
        c.text("How it ended", x, y + 18, 20, (*WHITE, 190), weight="semibold")
        x, y = x + cell / 2, y + 34 + cell / 2
        c.replay(self._replay(c, "plan", (x, y, cell), lambda: self._floor_plan(c, x, y, cell)))
        for it in self.game.items:
            self._picture(c, self.view.sight.kind(it), x + (it.pos[0] + 0.5) * cell, y + (it.pos[1] + 0.5) * cell, cell * 2.0)
        (bx, by), _hit = self.game.hit
        mx, my = x + (min(COLS - 0.5, max(-0.5, bx)) + 0.5) * cell, y + (min(ROWS - 0.5, max(-0.5, by)) + 0.5) * cell
        beat = 1.0 if self.view.calm else 1.0 + 0.16 * math.sin(self.t * 5.0)
        c.ring(mx, my, cell * 1.15 * beat, max(2.0, cell * 0.24), (*RED, 255))
        if self.way is not None:                     # the way that was still open
            hx, hy = self.game.body[0]
            (dx, dy), ax, ay = self.way, x + (hx + 0.5) * cell, y + (hy + 0.5) * cell
            x0, y0, x1, y1 = ax + dx * cell * 1.0, ay + dy * cell * 1.0, ax + dx * cell * 3.6, ay + dy * cell * 3.6
            c.line(x0, y0, x1, y1, max(2.0, cell * 0.26), (*GOLD, 255))
            for s in (-1, 1):
                c.line(x1, y1, x1 - dx * cell * 0.9 + s * dy * cell * 0.8, y1 - dy * cell * 0.9 + s * dx * cell * 0.8, max(2.0, cell * 0.26), (*GOLD, 255))

    def _floor_plan(self, c, x: float, y: float, cell: float) -> None:
        g, look = self.game, self.view.look

        def mid(col, row):
            return x + (col + 0.5) * cell, y + (row + 0.5) * cell

        c.rect(x - cell / 2, y - cell / 2, (COLS + 1) * cell, (ROWS + 1) * cell, (*PLAN[self.view.key][1], 255), radius=cell * 0.5)
        c.rect(x, y, COLS * cell, ROWS * cell, (*PLAN[self.view.key][0], 255), radius=1.5)
        for i in range(1, COLS):
            c.rect(x + i * cell - 0.5, y, 1.0, ROWS * cell, (255, 255, 255, 12))
        for i in range(1, ROWS):
            c.rect(x, y + i * cell - 0.5, COLS * cell, 1.0, (255, 255, 255, 12))
        for px, py in g.obstacles:
            c.rect(x + (px + 0.08) * cell, y + (py + 0.08) * cell, cell * 0.84, cell * 0.84, (70, 176, 172, 255), radius=cell * 0.2)
        n = len(g.body)
        for i in range(n - 1, 0, -1):                # its body, from the tail on
            a, b = g.body[i], g.body[i - 1]
            if abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1:
                c.line(*mid(*a), *mid(*b), cell * (0.34 + 0.44 * min(1.0, (n - i) / 3.0)), (*(look.coat.base if (i // 2) % 2 else kit.mix(look.coat.base, look.coat.edge, 0.32)), 255))
        hx, hy = mid(*g.body[0])
        c.circle(hx, hy, cell * 0.58, (*kit.mix(look.coat.base, WHITE, 0.18), 255))
        dx, dy = g.dir
        for s in (-1, 1):
            c.circle(hx + (dx * 0.16 - s * dy * 0.3) * cell, hy + (dy * 0.16 + s * dx * 0.3) * cell, max(1.0, cell * 0.14), (*DARK, 255))

    def _bites(self, c, x: float, y: float, w: float, h: float) -> None:
        """Every bite as a bar in the colour of its fruit, as high as the streak was: one sees where it broke. They stand on the serpent's back, from
        its tail to its head, and a golden fruit lies on top of its own."""
        rows = bars(self.meals)
        c.text("Your streak, bite by bite", x, y + 18, 20, (*WHITE, 190), weight="semibold")
        base = y + h - 18
        if not rows:
            c.text("It went hungry", x, y + h / 2 + 14, 24, (*WHITE, 170), weight="medium")
            return
        step, high = min(30.0, (w - 64.0) / len(rows)), h - 104.0
        for n in (1, 5):                             # what a bite counted
            at = base - 4.0 - high * n / 5
            c.rect(x + 6, at - 0.5, w - 44, 1.0, (255, 255, 255, 34))
            c.text(f"x{n}", x + w, at + 7, 19, (*WHITE, 150), weight="semibold", align="right")

        def draw():
            for i, (kind, tall, _gold) in enumerate(rows):
                tall = max(4.0, high * tall / 5)
                c.rect(x + 12 + i * step, base - 4.0 - tall, step * 0.72, tall, (*fruit3d.LIGHT[kind], 255), radius=min(2.0, step * 0.2))

        made = self._replay(c, "bars", (x, y, w, h), draw)
        grown = 1.0 if self.view.calm else min(1.0, max(0.0, (self.opened - 0.35) / 0.9))
        self._back(c, x, base, 16.0 + len(rows) * step * grown)
        c.replay(made, round(made.count * grown))
        gold = [(points, i) for i, (_k, _t, points) in enumerate(rows) if points and i < len(rows) * grown]
        for _points, i in gold:
            self._picture(c, "gold", x + 12 + (i + 0.36) * step, base - 4.0 - high * max(0.3, rows[i][1]) / 5 - 12, 26.0)
        if gold and grown >= 1.0:
            points, i = max(gold)
            words = f"+{points:,}"
            half = c.measure(words, 20, "bold") / 2
            c.text(words, min(x + w - half, max(x + half, x + 12 + (i + 0.36) * step)), base - high - 34, 20, GOLD, weight="bold", align="center")

    def _back(self, c, x: float, y: float, long: float) -> None:
        """A serpent that lies there stretched out."""
        coat = self.view.look.coat
        c.line(x + 8, y + 4, x + long, y + 4, 12.0, (*coat.base, 255))
        c.line(x - 4, y + 5, x + 10, y + 4, 6.0, (*coat.base, 255))
        for i in range(int((long - 14) // 15)):
            c.rect(x + 12 + 15 * i, y + 0.5, 7.0, 7.0, (*coat.back, 255), radius=1, border=1.2, border_color=(*coat.edge, 255), rotation=math.pi / 4)
        c.circle(x + long + 4, y + 3.5, 9.0, (*kit.mix(coat.base, WHITE, 0.12), 255))
        c.circle(x + long + 7, y + 0.5, 2.6, (*coat.eye, 255))
        c.circle(x + long + 7.6, y + 0.5, 1.3, (*DARK, 255))

    def _fruit(self, c, x: float, y: float, w: float) -> None:
        """What was eaten, and how many of each."""
        many = [(kind, sum(one[0] == kind for one in self.meals)) for kind in fruit3d.FRUIT]
        many = [(kind, n) for kind, n in many if n]
        wide = [56.0 + c.measure(str(n), 26, "bold") for _k, n in many]
        gap = min(24.0, (w - sum(wide)) / max(1, len(many) - 1))
        for (kind, n), more in zip(many, wide, strict=True):
            self._picture(c, kind, x + 24, y - 9, 46.0)
            c.text(str(n), x + 52, y, 26, WHITE, weight="bold")
            x += more + gap

    # ------------------------------------------------------------------ before there is anything to see
    def loading(self, gfx, dt: float) -> None:
        """The first run takes a moment: somebody has to grow all those leaves."""
        self.t += dt
        self.waited += dt
        W, H = self.view.ui_size
        look, calm = self.view.look, self.view.calm
        a = 1.0 if calm else ease((self.waited - WAIT) / 0.4)
        k = min(1.0, W / 900.0)
        c = gfx.begin_ui(FONT)
        c.rect(0, 0, W, H, (7, 11, 9))
        c.text(look.name, W / 2, H * 0.44, 64 * k, kit.alpha(WHITE, a), weight="bold", align="center", anchor="middle")
        n, s = 9, 11 * k
        for i in range(n):                           # a small serpent winds along
            y = H * 0.44 + 62 * k + (0.0 if calm else 7 * k * math.sin(self.t * 5.0 - i * 0.7))
            c.circle(W / 2 + ((n - 1) / 2 - i) * s * 1.5, y, s * (1.0 if i == 0 else 0.9 - 0.07 * i), kit.alpha(look.coat.edge if i % 3 == 0 and i else look.coat.base, a))
        c.text("Opening the glasshouse", W / 2, H * 0.44 + 118 * k, 26 * k, kit.alpha(WHITE, 0.8 * a), weight="semibold", align="center", anchor="middle")
        c.end()


PLAN = {"palm": ((88, 84, 68), (52, 50, 42)), "lily": ((32, 92, 110), (150, 60, 56)), "night": ((44, 52, 104), (28, 32, 64))}         # the floor and its edge on the plan


@functools.lru_cache(maxsize=1)
def small_pictures() -> pygame.Surface:
    return pygame.image.load(str(PICTURES))
