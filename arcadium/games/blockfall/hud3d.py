"""Blockfall's interface in the engine window, in UI pixels (1080 tall).

It lives in the hall's own window: what you hold and how it stands in the narrow light on the left, the next five on the right. What
has just happened is told under the window, where the stones throw their light. While a piece is falling, nothing lies in front of the
field; before the first one and after the last there is time, and ``panels3d`` uses it. Whoever plays by mouse or touch has buttons, to
either side where there is room, and under the window where there is not.

This only reads the game's state; moments it should react to arrive through ``event``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import pygame

from ...shell import kit
from . import art3d, panels3d, story
from . import logic as L
from .panels3d import GOLD, VIOLET, ease, light_of

PLATE = (9, 9, 14, 176)
RED = (255, 104, 96)
NAMES = {"left": "Left", "right": "Right", "down": "Faster", "ccw": "Turn left", "cw": "Turn right", "hard": "Drop", "hold": "Hold", "pause": ""}
WAIT = 0.35                     # seconds before anybody is told that it takes a moment
NEWS = 1.6                      # seconds that news can be read
PLACE = 3.2                     # and the name of a hall
GAIN = 1.3                      # how long the points that were just won stand under the score
LAST = 10                       # seconds from which on Ultra's clock is red; and as many lines from the end of Marathon
QUIET = 0.42                    # how much of the buttons is left for somebody who leads the piece by hand
SHADOW = (0, 2, 12)
# how much it is made of: (how large, in what colour)
WORTH = {"Single": (0.74, kit.TEXT), "Double": (0.86, kit.TEXT), "Triple": (1.0, kit.TEXT), "Quad": (1.26, GOLD), "All clear": (1.30, GOLD)}


@dataclass
class News:
    """Something that is told under the window."""

    words: str
    below: str = ""
    size: float = 1.0
    tone: tuple = kit.TEXT
    life: float = NEWS
    age: float = 0.0


class Hud:
    def __init__(self, view):
        self.view, self.game = view, view.game
        self.t = self.waited = 0.0
        self.news: News | None = None
        self.then: list[News] = []                      # what is told after that
        self.ready_a = 0.0                              # how much of what is said before the first piece is there
        self.touch_a = 0.0                              # and of the buttons,
        self.led_a = 0.0                                # and how quiet they are, because nobody needs them
        self.combo_a = self.again_a = self.hint_a = 0.0
        self.combo = self.hint = ""                     # what the plate and the hint say, also while they go
        self.score = float(view.game.score)             # the points as they are counted up
        self.gain: list | None = None                   # [points that were just won, seconds]
        self.marks: list = []                           # where a finger has said something: [x, y, seconds]
        self.gone = 0.0                                 # seconds since the results took over
        self.told = 0                                   # how many trophies are being told
        self.lift = 0.0                                 # and how much room they need
        self.buttons: dict = {}                         # name -> where it is
        self.size = None
        self._arrive()

    # ------------------------------------------------------------------ moments
    def _arrive(self) -> None:
        look = self.view.look
        self.then.append(News(look.name, look.hour, 0.96, life=PLACE))

    def event(self, kind: str, **kw) -> None:
        g = self.game
        if kind == "award":
            label = kw["label"]
            size, tone = (1.16, VIOLET) if "T-spin" in label else WORTH.get(label, (1.0, kit.TEXT))
            said = ["Back-to-back"] if kw["b2b"] else []
            if kw["combo"] >= 1:
                said.append(f"Combo x{kw['combo']}")
            said.append(f"+{kw['points']:,}")
            self.news = News(label, "   ".join(said), size, tone)
            self.gain = [kw["points"], 0.0]
        elif kind == "level" and self.news is not None:
            self.news.below += f"   Level {g.level}"
            self.news.life = max(self.news.life, NEWS + 0.3)
        elif kind == "best":
            self.then.append(News("Your best yet", f"It was {g.before:,}", 0.96, GOLD, 2.4))
        elif kind == "last":
            self.then.append(News("The last ten lines", "Then the day is whole", 0.96, life=2.4))
        elif kind == "hall":
            self._arrive()
        elif kind == "hand" and not self.view.calm:
            self.marks.append([*kw["at"], 0.0])

    # ------------------------------------------------------------------ where things are
    def layout(self) -> None:
        """The buttons for this shape of window: beside the hall's window if they fit there, else below it."""
        W, H = size = self.view.ui_size
        if size == self.size:
            return
        self.size = size
        edge = self.view.screen(art3d.LANCET + art3d.LANCET_HALF + 0.14, 0.0)[0]
        sill = self.view.screen(0.0, art3d.SILL - 0.10)[1]
        room = W - edge
        self.beside = room >= 190
        if self.beside:
            gap = 14.0
            b = min(112.0, (room - 40.0) / 2 - gap)
            low, flat = H - 36.0, b * 0.70
            x0, x1 = 36.0 if room > 300 else 20.0, W - (36.0 if room > 300 else 20.0) - 2 * b - gap
            two = low - 2 * flat - gap
            spots = {"left": (x0, two - gap - b + flat + gap, b, b), "right": (x0 + b + gap, two - gap - b + flat + gap, b, b), "down": (x0, low - flat, 2 * b + gap, flat),
                     "ccw": (x1, two - gap - b, b, b), "cw": (x1 + b + gap, two - gap - b, b, b), "hard": (x1, two, 2 * b + gap, flat), "hold": (x1, low - flat, 2 * b + gap, flat)}
            self.line = (sill + H) / 2 - 8
        else:
            gap, m = 10.0, 16.0
            rows = (("left", "right", "down", "ccw", "cw", "hard", "hold"),) if W >= 800 else (("left", "right", "ccw", "cw"), ("down", "hard", "hold"))
            free = H - m - sill
            h = min(104.0, (free - 74.0 - gap * len(rows)) / len(rows))
            spots = {}
            for j, row in enumerate(rows):
                w = (W - 2 * m - gap * (len(row) - 1)) / len(row)
                for i, name in enumerate(row):
                    spots[name] = (m + i * (w + gap), H - m - (len(rows) - j) * h - (len(rows) - 1 - j) * gap, w, h)
            self.line = sill + 38
        spots["pause"] = (W - 92.0, 28.0, 64.0, 64.0)
        x, y = self.view.screen(-art3d.LANCET - 0.52, 4.90)
        x2, y2 = self.view.screen(-art3d.LANCET + 0.52, 4.18)
        self.buttons = {name: pygame.Rect(round(a), round(b), round(c), round(d)) for name, (a, b, c, d) in spots.items()}
        self.held = pygame.Rect(round(x), round(y), round(x2 - x), round(y2 - y))

    def at(self, pos) -> str | None:
        """What a finger or the pointer at ``pos`` would press. The stone that is held can be touched as well."""
        self.layout()
        if self.game.started and self.held.collidepoint(pos):
            return "hold"
        return next((name for name, spot in self.buttons.items() if spot.collidepoint(pos)), None)

    def notices(self) -> float:
        """How far over the lower edge trophies are told, on the left: over the buttons, if there are any, and below how the run went."""
        self.layout()
        H = self.view.ui_size[1]
        if self.game.over and self.game.over_t > panels3d.FROM - 0.3:
            _x, y, _w, h = panels3d.place(self)
            return max(4.0, (H - y - h - 25.0 - (max(1, self.told) * 98.0 - 12.0)) / 2)
        if self.touch_a < 0.02:
            return 40.0
        return H - min(self.buttons[n].top for n in ("left", "right", "down")) + 18.0

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g, calm = self.game, self.view.calm
        self.t += dt
        slow = lambda now, want, speed: want if calm else kit.damp(now, want, speed, dt)  # noqa: E731
        if self.news is None and self.then and g.started and g.state != "clear":
            self.news = self.then.pop(0)
        if self.news is not None:
            self.news.age += dt
            if self.news.age > self.news.life:
                self.news = None
        if self.gain is not None:
            self.gain[1] += dt
            if self.gain[1] > GAIN:
                self.gain = None
        for m in self.marks:
            m[2] += dt
        self.marks = [m for m in self.marks if m[2] < 0.4]
        waiting = float(not g.started)
        self.ready_a = kit.damp(self.ready_a, waiting, 9, dt) if self.t > 0.1 else waiting
        by_hand = float((g.input.last_device in ("mouse", "touch") or bool(g.vheld)) and not g.over)
        self.touch_a = slow(self.touch_a, by_hand, 10)
        self.led_a = slow(self.led_a, float(g.led), 5)
        if g.combo >= 1:
            self.combo = f"Combo x{g.combo}"
        self.combo_a = slow(self.combo_a, float(g.combo >= 1 and not g.over), 12)
        self.again_a = slow(self.again_a, float(g.b2b and not g.over), 12)
        if g.hint and self.news is None:
            self.hint = g.hint
        self.hint_a = slow(self.hint_a, float(bool(g.hint) and self.news is None and not g.over), 9)
        self.score = float(g.score) if calm or g.over or g.score < self.score else min(float(g.score), kit.damp(self.score, g.score + 0.6, 14, dt))
        self.told = sum(bool(t[-1]) for t in g.app.toasts.items)               # (trophies have a label)
        self.lift = slow(self.lift, 98.0 * self.told, 9)
        if g.over and g._results is None:
            self.gone += max(dt, 1 / 60)                # (a run that is covered by the results has no time of its own any more)

    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        self.layout()
        self.per = self.view.screen(1.0, 0.0)[0] - self.view.screen(0.0, 0.0)[0]            # pixels to a metre of the window
        c, self.icons = gfx.begin_ui(), gfx.icons
        self._left(c)
        self._put(c, "Next", art3d.LANCET, 5.02, 0.13, self.soft())
        self._plate(c, self.combo, -art3d.LANCET, self.combo_a, GOLD)
        self._plate(c, "Back-to-back x1.5", art3d.LANCET, self.again_a, VIOLET)
        self._tell(c)
        self._hint(c)
        self._buttons(c, gfx.icons)
        for x, y, age in self.marks:
            k = ease(age / 0.4)
            c.ring(x, y, 18 + 34 * k, 3.0, (*self.metal(), int(200 * (1 - k))))
        if self.ready_a > 0.02:
            panels3d.before(self, c, self.ready_a)
        if self.game.over:
            panels3d.after(self, c)
        c.end()

    def metal(self) -> tuple:
        return self.view.look.metal

    def soft(self, a: float = 1.0) -> tuple:
        return (*self.view.look.metal, int(235 * a))

    def _put(self, c, text: str, x: float, y: float, size: float, tone=kit.TEXT, weight: str = "semibold", least: float = 15.0) -> None:
        """Words in the window, by its own metres."""
        px, py = self.view.screen(x, y)
        size = kit.fit_text(c, text, 0.96 * self.per, max(size * self.per, least), weight, 10.0)
        c.text(text, px, py, size, tone, weight=weight, align="center", shadow=(*SHADOW, (0, 0, 0, 150)))

    def _left(self, c) -> None:
        """What is held, and how it stands. Ultra's clock comes first: nothing there matters more."""
        g, x, soft, calm = self.game, -art3d.LANCET, self.soft(), self.view.calm
        self._put(c, "Hold", x, 5.02, 0.13, soft)
        if g.hold_kind is None:
            self._put(c, "Empty", x, 4.52, 0.115, (*self.metal(), 120))
        rows = [self._score, self._level, self._lines]
        for i, draw in enumerate([self._time, *rows] if g.ultra else [*rows, self._time]):
            draw(c, x, 3.84 - 0.74 * i, soft, 0.0 if calm else g.level_pop)

    def _number(self, c, x: float, y: float, name: str, value: str, tint=kit.TEXT, big: float = 0.0) -> None:
        self._put(c, name, x, y, 0.115, self.soft())
        self._put(c, value, x, y - 0.25, 0.23 * (1 + 0.30 * big), tint, "bold", 20.0)

    def _score(self, c, x: float, y: float, _soft, _pop: float) -> None:
        g = self.game
        better = g.passed or g.beaten
        pop = 0.0 if self.view.calm or self.gain is None else max(0.0, 1.0 - self.gain[1] / 0.25)
        self._number(c, x, y, "Score", f"{round(self.score):,}", GOLD if better else kit.TEXT, 0.4 * pop)
        if self.gain is not None and not g.over:
            words, a, tone = f"+{self.gain[0]:,}", min(1.0, (GAIN - self.gain[1]) / 0.25), kit.mix(self.metal(), (255, 255, 255), 0.5)
        elif better:
            words, a, tone = "Your best yet", 1.0, GOLD
        elif g.before is not None:
            words, a, tone = f"Best {g.before:,}", 0.72, self.metal()
        else:
            return
        self._put(c, words, x, y - 0.40, 0.10, (*tone[:3], int(235 * a)), least=13.0)

    def _level(self, c, x: float, y: float, _soft, pop: float) -> None:
        """Ten small panes: one for every line, and with the last of them it gets faster."""
        g = self.game
        self._number(c, x, y, "Level", str(g.level), kit.mix(kit.TEXT, self.metal(), pop), pop)
        px, py = self.view.screen(x, y - 0.345)
        gap = max(2.0, 0.014 * self.per)
        w = (0.66 * self.per - 9 * gap) / 10
        for i in range(10):
            on = i < g.lines % 10
            c.rect(px - 0.33 * self.per + i * (w + gap), py - 3, w, 6, self.soft() if on else (255, 255, 255, int(40 + 190 * pop)), radius=1.2)

    def _lines(self, c, x: float, y: float, _soft, _pop: float) -> None:
        """And in Marathon the five hours, each in its own light."""
        g = self.game
        if g.ultra:
            self._number(c, x, y, "Lines", str(g.lines))
            return
        near = 0.0 if g.lines < story.GOAL - LAST or g.over else 1.0 if self.view.calm else 0.75 + 0.25 * math.sin(self.t * 5)
        self._number(c, x, y, "Lines", f"{min(g.lines, story.GOAL)} / {story.GOAL}", kit.mix(kit.TEXT, GOLD, near))
        px, py = self.view.screen(x, y - 0.345)
        gap = 0.03 * self.per
        w = (0.80 * self.per - 4 * gap) / 5
        for i, key in enumerate(art3d.HALLS):
            left, k = px - 0.40 * self.per + i * (w + gap), max(0.0, min(1.0, (g.lines - i * story.EACH) / story.EACH))
            c.rect(left, py - 3, w, 6, (255, 255, 255, 40), radius=1.2)
            if k > 0.0:
                c.rect(left, py - 3, w * k, 6, (*light_of(key), 240), radius=1.2)

    def _time(self, c, x: float, y: float, _soft, _pop: float) -> None:
        g = self.game
        if not g.ultra:
            self._number(c, x, y, "Time", story.clock(g.run_time))
            return
        tone = kit.TEXT
        if g.time_left <= LAST and not g.over:
            tone = kit.mix(kit.TEXT, RED, 1.0 if self.view.calm else 0.75 + 0.25 * math.sin(self.t * 8))
        self._number(c, x, y, "Time left", story.clock(math.ceil(g.time_left)), tone, 0.35)

    def _plate(self, c, words: str, x: float, a: float, tone) -> None:
        """At the foot of a narrow window, for as long as it holds."""
        if a < 0.02 or not words:
            return
        px, py = self.view.screen(x, 0.92)
        w, h = 0.94 * self.per, max(26.0, 0.21 * self.per)
        lines, size = [words], kit.fit_text(c, words, w - 14, 0.115 * self.per, "bold", 6.0)
        if size < 12.0:                                 # (a narrow screen: what it is, and under it how much)
            lines, h = words.rsplit(" ", 1), 38.0
            size = min(kit.fit_text(c, line, w - 14, 13.0, "bold", 9.0) for line in lines)
        c.rect(px - w / 2, py - h / 2, w, h, kit.alpha((8, 8, 13, 210), a), radius=4, border=1.4, border_color=(*tone[:3], int(170 * a)))
        for i, line in enumerate(lines):
            c.text(line, px, py + 16.0 * (i - (len(lines) - 1) / 2), size, kit.alpha(tone, a), weight="bold", align="center", anchor="middle")

    # ------------------------------------------------------------------ under the window
    def _tell(self, c) -> None:
        n = self.news
        if n is None or (self.game.over and self.game.over_t > panels3d.FROM):
            return
        a = min(1.0, n.age / 0.12, (n.life - n.age) / 0.35)
        if a <= 0.0:
            return
        W = self.view.ui_size[0]
        k = min(1.0, W / 900.0)
        x = self.view.screen(0.0, 0.0)[0]
        big = 1.0 if self.view.calm else 1.0 + 0.18 * (1.0 - ease(n.age / 0.16))
        dark = (0, 0, 0, int(220 * a))
        size = kit.fit_text(c, n.words, W - 60, 50 * k * n.size * big, "bold", 18.0)
        c.text(n.words, x, self.line - 14 * k, size, kit.alpha(n.tone, a), weight="bold", align="center", anchor="middle", shadow=(0, 3, 18, dark))
        c.text(n.below, x, self.line + (20 + 10 * n.size) * k, kit.fit_text(c, n.below, W - 60, 26 * k, "semibold", 13.0), kit.alpha(kit.mix(self.metal(), (255, 255, 255), 0.45), a),
               weight="semibold", align="center", anchor="middle", shadow=(0, 2, 12, dark))

    def _hint(self, c) -> None:
        """One thing worth knowing, when there is nothing else to say."""
        a = self.hint_a
        if a < 0.02 or not self.hint:
            return
        x, room = self.view.screen(0.0, 0.0)[0], min(self.view.ui_size[0] - 70.0, 760.0 if self.beside else 900.0)
        size = 25.0 if room > 700 else 20.0
        lines = kit.wrap(c, self.hint, room - 50, size, "semibold", lines=2)
        wide = max(c.measure(t, size, "semibold") for t in lines) + 44
        y = self.line + 8 - 15 * (len(lines) - 1)
        c.rect(x - wide / 2 - 18, self.line + 8 - 15 * len(lines) - 11, wide + 36, 30 * len(lines) + 22, kit.alpha((8, 8, 14, 168), a), radius=8)
        self.icons.draw(c, "bulb", x - wide / 2 + 13, self.line + 8, 28, kit.alpha(GOLD, a))
        for i, words in enumerate(lines):
            c.text(words, x - wide / 2 + 44, y + 30 * i, size, kit.alpha(kit.TEXT, a), weight="semibold", anchor="middle", shadow=(0, 2, 12, (0, 0, 0, int(220 * a))))

    # ------------------------------------------------------------------ for mouse and touch
    def _buttons(self, c, icons) -> None:
        full, g = self.touch_a, self.game
        if full < 0.02:
            return
        metal, quiet = self.metal(), 1.0 - (1.0 - QUIET) * ease(self.led_a)
        for name, spot in self.buttons.items():
            down, hot = name in g.vheld or name in g.vpressed, g.hover == name
            a = full if down or hot or name == "pause" else full * quiet
            x, y, w, h = spot
            if name == "pause":
                c.circle(x + w / 2, y + h / 2, w / 2, kit.alpha(PLATE, a), border=1.5, border_color=kit.alpha((*metal, 255 if hot else 130), a))
                icons.draw(c, "pause", x + w / 2, y + h / 2, w * 0.46, kit.alpha(kit.TEXT, a))
                continue
            fill = (*kit.mix(PLATE, metal, 0.42 if down else 0.14 if hot else 0.0), 214 if down else PLATE[3])
            c.rect(x, y, w, h, kit.alpha(fill, a), radius=12)
            c.rect(x + 4, y + 4, w - 8, h - 8, (0, 0, 0, 0), radius=9, border=1.5, border_color=kit.alpha((*metal, 255 if down or hot else 130), a))
            flat, tone = w > h * 1.6, kit.alpha(kit.TEXT, a)
            s = min(h * 0.30, 26.0)
            size = max(15.0, min(20.0, h * 0.19))
            if flat:
                size = min(24.0, h * 0.34)
                wide = c.measure(NAMES[name], size, "semibold") + s * 1.6 + 14
                left = x + (w - wide) / 2
                self._sign(c, name, left + s * 0.8, y + h / 2, s * 0.8, tone, icons)
                c.text(NAMES[name], left + s * 1.6 + 14, y + h / 2, size, tone, weight="semibold", anchor="middle")
            else:
                word = "Turn" if name in ("ccw", "cw") else NAMES[name]
                fits = c.measure(word, size, "medium") < w - 16
                self._sign(c, name, x + w / 2, y + h * (0.42 if fits else 0.5), s, tone, icons)
                if fits:
                    c.text(word, x + w / 2, y + h * 0.80, size, kit.alpha((*metal, 255), a), weight="medium", align="center", anchor="middle")

    @staticmethod
    def _sign(c, name: str, x: float, y: float, s: float, tone, icons) -> None:
        """What a button does, as a picture ``s`` high and wide to either side."""
        thick = max(2.5, s * 0.16)
        if name in ("left", "right"):
            kit.chevron(c, x, y, s * 1.3, -1 if name == "left" else 1, tone, thick)
        elif name in ("down", "hard"):
            for dy in (-0.42, 0.28) if name == "down" else (-0.12,):
                c.line(x - s * 0.62, y + (dy - 0.22) * s, x, y + (dy + 0.34) * s, thick, tone)
                c.line(x + s * 0.62, y + (dy - 0.22) * s, x, y + (dy + 0.34) * s, thick, tone)
            if name == "hard":
                c.line(x - s * 0.66, y + s * 0.72, x + s * 0.66, y + s * 0.72, thick, tone)
        elif name == "hold":
            c.rect(x - s * 0.72, y - s * 0.72, s * 1.44, s * 1.44, (0, 0, 0, 0), radius=s * 0.26, border=thick, border_color=tone)
            c.rect(x - s * 0.26, y - s * 0.26, s * 0.52, s * 0.52, tone, radius=s * 0.10)
        else:
            icons.draw(c, "redo" if name == "cw" else "undo", x, y, s * 1.9, tone)

    # ------------------------------------------------------------------ before anything can be seen
    def loading(self, gfx, dt: float) -> None:
        """The first run takes a moment: its stones are being cut."""
        self.t += dt
        self.waited += dt
        W, H = self.view.ui_size
        look = self.view.look
        a = 1.0 if self.view.calm else ease((self.waited - WAIT) / 0.4)
        k = min(1.0, W / 900.0)
        c = gfx.begin_ui()
        c.rect(0, 0, W, H, (6, 6, 9))
        c.text(look.name, W / 2, H * 0.44, 64 * k, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")
        s, n = 15 * k, len(L.KINDS)
        for i, kind in enumerate(L.KINDS):                          # seven stones, one after the other
            beat = 1.0 if self.view.calm else 0.35 + 0.65 * max(0.0, math.sin(self.t * 3.2 - i * 0.7)) ** 2
            c.rect(W / 2 + (i - (n - 1) / 2) * s * 2.6 - s / 2, H * 0.44 + 56 * k, s, s, kit.alpha((*art3d.STONES[kind].light, int(255 * beat)), a), radius=2 * k, rotation=math.pi / 4)
        c.text("Cutting the stones", W / 2, H * 0.44 + 116 * k, 26 * k, kit.alpha((*look.metal, 255), a), weight="semibold", align="center", anchor="middle")
        c.end()
