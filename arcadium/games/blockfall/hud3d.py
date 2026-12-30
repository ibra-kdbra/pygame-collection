"""Blockfall's interface in the engine window, in UI pixels (1080 tall).

It lives in the hall's own window: what you hold and how it stands in the narrow light on the left, the next five on the right. What
has just happened is told under the window, where the stones throw their light, so nothing ever lies in front of the field. Whoever
plays by mouse or touch has buttons, to either side where there is room, and under the window where there is not.

This only reads the game's state; moments it should react to arrive through ``event``.
"""

from __future__ import annotations

import math

import pygame

from ...shell import kit
from . import art3d
from . import logic as L
from .game import MARATHON_GOAL

PLATE = (9, 9, 14, 176)
RED = (255, 104, 96)
NAMES = {"left": "Left", "right": "Right", "down": "Faster", "ccw": "Turn left", "cw": "Turn right", "hard": "Drop", "hold": "Hold", "pause": ""}
WAIT = 0.35                     # seconds before anybody is told that it takes a moment
NEWS = 1.6                      # seconds that news can be read
PLACE = 3.2                     # and the name of a hall
LAST = 10                       # seconds from which on Ultra's clock is red
SHADOW = (0, 2, 12)


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def clock(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m}:{s:02d}"


class Hud:
    def __init__(self, view):
        self.view, self.game = view, view.game
        self.t = self.waited = 0.0
        self.news: list | None = None                   # [words, what is said below them, seconds, how long]
        self.then: list | None = None                   # what is told after that
        self.ready_a = 0.0                              # how much of the words before the first piece is there
        self.touch_a = 0.0                              # and of the buttons
        self.score = float(view.game.score)             # the points as they are counted up
        self.buttons: dict = {}                         # name -> where it is
        self.size = None
        self._arrive()

    # ------------------------------------------------------------------ moments
    def _arrive(self) -> None:
        look = self.view.look
        self.then = [look.name, look.hour, 0.0, PLACE]

    def event(self, kind: str, **kw) -> None:
        if kind == "award":
            told = ["Back-to-back"] if kw["b2b"] else []
            if kw["combo"] >= 1:
                told.append(f"Combo x{kw['combo']}")
            told.append(f"+{kw['points']:,}")
            self.news = [kw["label"], "   ".join(told), 0.0, NEWS]
        elif kind == "hall":
            self._arrive()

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
            self.told = (sill + H) / 2 - 8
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
            self.told = sill + 38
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
        """How far over the lower edge trophies are told, on the left: over the buttons, if there are any."""
        self.layout()
        if self.touch_a < 0.02:
            return 40.0
        return self.view.ui_size[1] - min(self.buttons[n].top for n in ("left", "right", "down")) + 18.0

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g, calm = self.game, self.view.calm
        self.t += dt
        if self.news is None and g.started and g.state != "clear":
            self.news, self.then = self.then, None
        if self.news is not None:
            self.news[2] += dt
            if self.news[2] > self.news[3]:
                self.news = None
        waiting = float(not g.started)
        self.ready_a = kit.damp(self.ready_a, waiting, 9, dt) if self.t > 0.1 else waiting
        by_hand = float(g.input.last_device in ("mouse", "touch") or bool(g.vheld))
        self.touch_a = by_hand if calm else kit.damp(self.touch_a, by_hand, 10, dt)
        self.score = float(g.score) if calm or g.over or g.score < self.score else min(float(g.score), kit.damp(self.score, g.score + 0.6, 14, dt))

    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        self.layout()
        self.per = self.view.screen(1.0, 0.0)[0] - self.view.screen(0.0, 0.0)[0]            # pixels to a metre of the window
        c = gfx.begin_ui()
        self._left(c)
        self._put(c, "Next", art3d.LANCET, 5.02, 0.13, self._soft())
        self._tell(c)
        self._buttons(c, gfx.icons)
        self._prompt(c)
        c.end()

    def _soft(self) -> tuple:
        return (*self.view.look.metal, 235)

    def _put(self, c, text: str, x: float, y: float, size: float, tone=kit.TEXT, weight: str = "semibold", least: float = 15.0) -> None:
        """Words in the window, by its own metres."""
        px, py = self.view.screen(x, y)
        c.text(text, px, py, max(size * self.per, least), tone, weight=weight, align="center", shadow=(*SHADOW, (0, 0, 0, 150)))

    def _left(self, c) -> None:
        """What is held, and how it stands."""
        g, x, soft, calm = self.game, -art3d.LANCET, self._soft(), self.view.calm
        self._put(c, "Hold", x, 5.02, 0.13, soft)
        if g.hold_kind is None:
            self._put(c, "Empty", x, 4.52, 0.115, (*self.view.look.metal, 120))
        pop = 0.0 if calm else g.level_pop
        time, tone = clock(g.run_time), kit.TEXT
        if g.ultra:
            time = clock(math.ceil(g.time_left))
            if g.time_left <= LAST and not g.over:
                tone = kit.mix(kit.TEXT, RED, 1.0 if calm else 0.75 + 0.25 * math.sin(self.t * 8))
        rows = [("Score", f"{round(self.score):,}", kit.TEXT, 0.0), ("Level", str(g.level), kit.mix(kit.TEXT, self.view.look.metal, pop), pop),
                ("Lines", str(g.lines) if g.ultra else f"{min(g.lines, MARATHON_GOAL)} / {MARATHON_GOAL}", kit.TEXT, 0.0), ("Time", time, tone, 0.0)]
        for i, (name, value, tint, big) in enumerate(rows):
            y = 3.62 - i * 0.72
            self._put(c, name, x, y, 0.115, soft)
            self._put(c, value, x, y - 0.25, (0.23 if len(value) < 9 else 0.19) * (1 + 0.35 * big), tint, "bold", 20.0)
            if name == "Level":                          # and how far it is to the next one
                px, py = self.view.screen(x, y - 0.345)
                w, k = 0.62 * self.per, (g.lines % 10) / 10
                c.rect(px - w / 2, py, w, 3, (255, 255, 255, 44), radius=1.5)
                if k > 0:
                    c.rect(px - w / 2, py, w * k, 3, soft, radius=1.5)

    # ------------------------------------------------------------------ under the window
    def _tell(self, c) -> None:
        if self.news is None:
            return
        words, below, age, life = self.news
        a = min(1.0, age / 0.12, (life - age) / 0.35)
        if a <= 0.0:
            return
        k = min(1.0, self.view.ui_size[0] / 900.0)
        x = self.view.screen(0.0, 0.0)[0]
        big = 1.0 if self.view.calm else 1.0 + 0.18 * (1.0 - ease(age / 0.16))
        dark = (0, 0, 0, int(220 * a))
        c.text(words, x, self.told - 14 * k, 50 * k * big, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle", shadow=(0, 3, 18, dark))
        c.text(below, x, self.told + 30 * k, 26 * k, kit.alpha(kit.mix(self.view.look.metal, (255, 255, 255), 0.45), a), weight="semibold", align="center", anchor="middle", shadow=(0, 2, 12, dark))

    # ------------------------------------------------------------------ for mouse and touch
    def _buttons(self, c, icons) -> None:
        a, g = self.touch_a, self.game
        if a < 0.02:
            return
        metal = self.view.look.metal
        for name, spot in self.buttons.items():
            down, hot = name in g.vheld or name in g.vpressed, g.hover == name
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

    # ------------------------------------------------------------------ before the first piece
    def keys(self) -> list:
        """What does what, for whatever was used last."""
        dev = self.game.input.last_device
        if dev in ("mouse", "touch"):
            return []
        if dev == "gamepad":
            return [("D-pad", "Move, faster"), ("B  Y", "Turn"), ("A", "Drop"), ("X", "Hold")]
        return [("←  →", "Move"), ("↑", "Turn"), ("↓", "Faster"), ("Space", "Drop"), ("C", "Hold")]

    def _prompt(self, c) -> None:
        a = self.ready_a
        if a < 0.02:
            return
        g, (x, y) = self.game, self.view.screen(0.0, art3d.SILL + 3.0)
        o = max(0.62, min(1.0, self.per / 159.0))
        beat = 1.0 if self.view.calm else 0.86 + 0.14 * math.sin(self.t * 4)
        words = {"touch": "Touch to start", "mouse": "Click to start", "gamepad": "Press any button"}.get(g.input.last_device, "Press any key to start")
        c.text(words, x, y, 32 * o, kit.alpha(kit.TEXT, a * beat), weight="bold", align="center", anchor="middle", shadow=(0, 2, 14, (0, 0, 0, int(220 * a))))
        goal = "Two minutes: as many points as you can" if g.ultra else f"{MARATHON_GOAL} lines, from dawn to the stars"
        c.text(goal, x, y + 42 * o, 20 * o, kit.alpha(self._soft(), a), weight="medium", align="center", anchor="middle", shadow=(0, 2, 12, (0, 0, 0, int(220 * a))))
        for i, (key, what) in enumerate(self.keys()):
            line, size = y + (104 + i * 46) * o, 20 * o
            w = max(c.measure(key, size, "semibold") + 26 * o, 44 * o)
            c.rect(x - 14 * o - w, line - 18 * o, w, 36 * o, kit.alpha(PLATE, a), radius=7 * o, border=1.5, border_color=kit.alpha((*self.view.look.metal, 170), a))
            c.text(key, x - 14 * o - w / 2, line, size, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
            c.text(what, x + 4 * o, line, size, kit.alpha(kit.TEXT, a), weight="medium", anchor="middle", shadow=(0, 1, 8, (0, 0, 0, int(220 * a))))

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
