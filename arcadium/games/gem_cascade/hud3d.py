"""Gem Cascade's interface in the engine window, in UI pixels (1080 tall): numbers in the corners, buttons below them, and nothing
but short words on the board itself. Before the first swap it says what is about to be played, and after the last a panel tells the run."""

from __future__ import annotations

import math

import numpy as np
import pygame

from ...engine import textures
from ...engine.canvas import Strokes
from ...shell import kit
from ...shell.brand import FONT
from . import art3d
from . import board as B
from . import game as rules

WHITE, GOLD, LOW = (255, 250, 240), (255, 214, 140), (255, 128, 92)
UNDER = 108.0                                       # below the panel at the end: its buttons or keys
ROOM, TOLD = 350.0, 376.0                           # how wide words can be beside the wall, and beside the drawing of a run
BARS = 80                                           # more swaps than this share bars in the drawing of a run
RULES = {"Timed": "Starts with your first swap", "Moves": "30 swaps, 4 more each level", "Zen": "No clock. Finish when you like"}


def shade(a: float = 1.0) -> dict:
    return dict(shadow=(0, 2, 12, (0, 0, 0, int(200 * a))))


def ease(k: float) -> float:
    return 1.0 - (1.0 - min(1.0, max(0.0, k))) ** 3


def invitation(device: str) -> tuple[str, list]:
    """How the device in use swaps two stones, and its keys."""
    if device == "gamepad":
        return "Swap two stones to start", [("D-pad", "Move"), ("A", "Pick up")]
    if device == "keyboard":
        return "Swap two stones to start", [("Arrows", "Move"), ("Enter", "Pick up"), ("H", "Hint")]
    return ("Swipe" if device == "touch" else "Drag") + " a stone onto its neighbour to start", []


def lesson(power: int) -> tuple[str, str]:
    """What a gold stone does, and how it is set off."""
    if power == B.PRISM:
        return "The prism takes every stone of one kind", "Swap it with a stone of that kind"
    what = {B.LINE_H: "its whole row", B.LINE_V: "its whole column"}.get(power, "everything within two steps")
    return f"This stone will clear {what}", "Match it to set it off"


def ending(game, best) -> tuple[str | None, str]:
    """How a run is headed when there is something to say (None: the plain title), and one thing to try next time."""
    title = None
    if best and game.points > best:
        title = "New best"
    elif best and game.points >= 0.9 * best:
        title = "So close"
    made, fired = game.specials_made, game.fired
    if not made:
        tip = "Match four in a row to make a gold stone that clears a whole line."
    elif fired < made / 2:
        tip = f"You set off {fired or 'none'} of your {made} gold stones. Match them to use them." if made > 1 else "You never set off your gold stone. Match it to use it."
    elif game.best_combo < 4:
        tip = "Swaps low on the wall drop more stones and start cascades."
    else:
        tip = "Swap two gold stones with each other and both go off."
    return title, tip


def bars(turns: list, most: int = BARS) -> list:
    """The swaps of a run as at most ``most`` bars: points, stones of each kind, and the level reached if it is a new one."""
    n = max(1, math.ceil(len(turns) / most))
    out, level = [], 1
    for i in range(0, len(turns), n):
        part = turns[i:i + n]
        out.append((sum(t[0] for t in part), [sum(k) for k in zip(*(t[1] for t in part), strict=True)], part[-1][3] if part[-1][3] > level else 0))
        level = max(level, part[-1][3])
    return out


class Pictures:
    """A small picture of each stone, drawn from the facets of its cut."""

    def __init__(self, ctx, size: int = 96):
        self.of = []
        light = np.array((-0.42, 0.62, 0.66))
        for kind in range(B.KINDS):
            _faces, m = art3d.stone(kind)
            p, n, idx = np.asarray(m.positions), np.asarray(m.normals), np.asarray(m.indices).reshape(-1, 3)
            big = pygame.Surface((size * 4, size * 4), pygame.SRCALPHA)
            colour = np.array(art3d.COLOURS[kind]) ** (1 / 2.2) * 255
            for tri in idx:
                way = n[tri[0]]
                if way[2] < 0.05:
                    continue
                k = 0.30 + 0.85 * max(0.0, float(way @ light)) ** 1.6
                shine = max(0.0, float(way @ light) - 0.86) * 2.6
                ink = np.clip(colour * k * (1 - shine) + 255 * shine, 0, 255)
                pygame.draw.polygon(big, (*ink.astype(int).tolist(), 255), [(size * 2 + x * size * 1.7, size * 2 - y * size * 1.7) for x, y in p[tri][:, :2].tolist()])
            self.of.append(textures.from_surface(ctx, pygame.transform.smoothscale(big, (size, size))))

    def release(self) -> None:
        for t in self.of:
            t.release()


class Hud:
    def __init__(self, view, icons, pictures):
        self.view, self.game, self.icons, self.pictures = view, view.game, icons, pictures
        self.best = self.game.best                  # before this run
        self.end_age, self.title, self.tip = 0.0, "", ""
        self.run = None, None                       # the drawing of the run, and where it was laid down
        self.start_a, self.pop, self.waited, self.level = 1.0, 0.0, 0.0, 1

    # ------------------------------------------------------------------ where things are
    @property
    def upright(self) -> bool:
        w, h = self.view.ui_size
        return w / h < art3d.ROOMY

    @property
    def low(self) -> float:
        """0 to 1: how little is left of the time or the swaps."""
        g = self.game
        if g.mode == "Zen" or not g.started or g.phase == "end":
            return 0.0
        left, few = (g.time_left, 10.0) if g.mode == "Timed" else (g.moves_left, 5.0)
        return min(1.0, max(0.0, 1.0 - (left - 1) / few)) if left <= few else 0.0

    def finish(self, title: str) -> tuple[str, str]:
        """The run is over: how it is headed, and the tip."""
        better, self.tip = ending(self.game, self.best)
        self.title = better or title
        return self.title, self.tip

    def panel(self) -> tuple[float, float, float, float]:
        """The panel at the end: x, y, width and height."""
        w, h = self.view.ui_size
        wide, high = min(1180.0, w - 56), 572.0 if w < 1000 else 372.0
        return w / 2 - wide / 2, h - UNDER - high, wide, high

    @property
    def above(self) -> float:
        """How far up trophy notices are at the end, where the panel may be in their way."""
        return 40.0 if self.panel()[0] > 320 else self.view.ui_size[1] - self.panel()[1] + 20

    def buttons(self) -> dict:
        """What can be clicked or tapped: x, y, width and height."""
        w, h = self.view.ui_size
        if self.game.phase == "end":
            if self.game.input.last_device not in ("mouse", "touch"):
                return {}
            return {"again": (w / 2 - 222, h - UNDER + 24, 236.0, 60.0), "results": (w / 2 + 32, h - UNDER + 24, 190.0, 60.0)}
        names = ["hint", *(["finish"] if self.game.mode == "Zen" else []), *(["pause"] if self.game.input.last_device == "touch" else [])]
        wide = {"hint": 150.0, "finish": 176.0, "pause": 60.0}
        if self.upright:                            # in a row under the wall
            x, out = w / 2 - (sum(wide[n] for n in names) + 18 * (len(names) - 1)) / 2, {}
            for n in names:
                out[n] = (x, h - 92, wide[n], 60.0)
                x += wide[n] + 18
            return out
        return {n: (56.0, 512.0 + 76 * i, wide[n], 60.0) for i, n in enumerate(names)}

    def at(self, pos):
        """What of the interface is there: ``hint``, ``finish``, ``pause``, ``again``, ``results`` or None."""
        return next((k for k, (x, y, w, h) in self.buttons().items() if x <= pos[0] <= x + w and y <= pos[1] <= y + h), None)

    # ------------------------------------------------------------------ frame
    def loading(self, gfx, dt: float) -> None:
        """The first run takes a moment: the fountain is being filled."""
        self.waited += dt
        a = min(1.0, max(0.0, (self.waited - 0.25) / 0.4))
        w, h = self.view.ui_size
        c = gfx.begin_ui(FONT)
        c.rect(0, 0, w, h, (9, 8, 10))
        c.text(self.game.info.title, w / 2, h * 0.46, 60, kit.alpha(WHITE, a), weight="bold", align="center")
        c.text("Letting the water in", w / 2, h * 0.46 + 50, 26, kit.alpha(GOLD, 0.85 * a), weight="semibold", align="center")
        c.end()

    def draw(self, gfx, dt: float) -> None:
        g = self.game
        self.start_a += ((0.0 if g.started or g.phase == "end" else 1.0) - self.start_a) * min(1.0, dt * 8)
        self.pop *= math.exp(-dt * 5)
        if g.level != self.level:
            self.level, self.pop = g.level, 1.0
        w, h = gfx.ui_size
        c = gfx.begin_ui(FONT)
        up = self.upright
        x, y = (36.0, 72.0) if up else (56.0, 92.0)
        c.gradient(0, 0, w, 150 if up else 190, (10, 8, 8, 150), (10, 8, 8, 0))
        self.end_age = self.end_age + dt if g.phase == "end" else 0.0
        gone = ease(self.end_age / 0.35)            # the numbers leave: the panel tells them
        if gone < 1.0 and not (gone and g.reduced_motion):
            with c.transform((0, -200 * gone)):
                self._corners(c, w, x, y, up)
        if self.start_a > 0.02 and g.phase in ("intro", "idle"):
            self._start(c, w, h, up)
        if g.lesson is not None:
            words, how = lesson(g.lesson[0])
            a = min(1.0, (rules.LESSON - g.lesson[2]) * 4, g.lesson[2] * 3)
            self._below(c, w, h, up, words, [], a, how)
        self._words(c)
        if g.phase == "end":
            self._end(c, w, h)
        self._buttons(c)
        c.end()

    def _corners(self, c, w: float, x: float, y: float, up: bool) -> None:
        g = self.game
        self._right(c, w, x, y, up)
        if self.start_a > 0.5 and g.phase != "end":
            a = self.start_a * 2 - 1
            name, rule = ("Today's challenge", "The same stones for everybody") if g.daily is not None else (g.mode, RULES[g.mode])
            room = w - 2 * x if up else ROOM
            c.text(name, x, y, kit.fit_text(c, name, room - (170 if up else 0), 56, "bold"), (*WHITE, int(255 * a)), weight="bold", **shade(a))
            for i, line in enumerate(kit.wrap(c, rule, room - (150 if up else 0), 24, "semibold")):
                c.text(line, x + 2, y + 42 + 31 * i, 24, (*WHITE, int(225 * a)), weight="semibold", **shade(a))
            return
        swell = 1.0 if g.reduced_motion else 1.0 + 0.10 * self.pop
        beaten = self.beaten
        c.text(f"{int(g.shown):,}", x, y, 64, GOLD if beaten else WHITE, weight="bold", **shade())
        level = c.text(f"Level {g.level}", x + 2, y + 40, 26 * swell, GOLD if self.pop > 0.1 else WHITE, weight="bold", **shade())[2]
        at = (x + 14 + level, y + 40) if up else (x + 2, y + 70)      # (beside it where the wall begins right below)
        c.text(f"Next at {rules.goal(g.level):,}", *at, 22, (*WHITE, 215), weight="semibold", **shade())

    @property
    def beaten(self) -> bool:
        return self.best is not None and self.game.points > self.best > 0

    def _right(self, c, w: float, x: float, y: float, up: bool) -> None:
        g, beaten = self.game, self.beaten
        if g.mode == "Zen":
            big, small = f"{g.cleared:,}", "Stone cleared" if g.cleared == 1 else "Stones cleared"
        elif g.mode == "Timed":
            big, small = rules.fmt_time(g.time_left), "Time left"
        else:
            big, small = str(g.moves_left), "Swap left" if g.moves_left == 1 else "Swaps left"
        low = self.low
        beat = 1.0 if g.reduced_motion or not low else 1.0 + 0.05 * abs(math.sin(g.time * 4))
        c.text(big, w - x, y, 64 * beat, LOW if low else WHITE, weight="bold", align="right", **shade())
        c.text(small, w - x, y + 40, 24, (*WHITE, 225), weight="semibold", align="right", **shade())
        if self.best and not up:
            c.text("New best" if beaten else f"Best {self.best:,}", w - x, y + 70, 22, GOLD if beaten else (*WHITE, 215), weight="semibold", align="right", **shade())

    def _buttons(self, c) -> None:
        g = self.game
        a = min(1.0, max(0.0, (self.end_age - 0.6) * 4)) if g.phase == "end" else 1.0
        if a < 0.05:
            return
        on = self.at(g.input.mouse_pos) if g.input.last_device == "mouse" else None
        key = {"hint": "H", "finish": "C"} if g.input.last_device == "keyboard" else {}
        for name, (x, y, w, h) in self.buttons().items():
            c.rect(x, y, w, h, (14, 12, 14, 130), radius=h / 2)
            words = {"hint": "Hint", "finish": "Finish", "again": "Play again", "results": "Results"}.get(name, "")
            icon = {"hint": "bulb", "finish": "flag", "again": "restart", "results": "trophy"}.get(name, name)
            kit.pill(c, self.icons, x, y, w, h, words, icon=icon, primary=name == "again", hover=float(on == name), size=24)
            if name in key and not self.upright:
                kit.keycap(c, x + w + 14, y + 14, key[name], "", size=18)

    def _words(self, c) -> None:
        g = self.game
        for px, py, text, _colour, size, life, most, sub, _sc in g.pops:
            sx, sy = self.view.project(art3d.wall(*art3d.cell((px - rules.BX) / rules.CELL - 0.5, (py - rules.BY) / rules.CELL - 0.5), 0.2))
            a = min(1.0, life / most * 3)
            c.text(text, sx, sy, size * 1.9, (*WHITE, int(255 * a)), weight="bold", align="center", **shade(a))
            if sub:
                c.text(f"Cascade {sub}", sx, sy + 40, 26, (*GOLD, int(255 * a)), weight="semibold", align="center", **shade(a))
        if g.banner is not None:
            text, _colour, size, life, most, sub, _p = g.banner
            a = max(0.0, min(1.0, life / 0.3, (most - life) / 0.12 + 0.05))
            x, y = self.view.project(art3d.wall(0.0, 2 * art3d.HALF - 1.1 * art3d.CELL, 0.2))
            c.glow(x, y, 260, (0, 0, 0, int(80 * a)))
            c.text(text, x, y, size * 2.1, (*WHITE, int(255 * a)), weight="bold", align="center", **shade(a))
            if sub:
                c.text(sub, x, y + 40, 30, (*GOLD, int(255 * a)), weight="semibold", align="center", **shade(a))

    def _start(self, c, w: float, h: float, up: bool) -> None:
        words, keys = invitation(self.game.input.last_device)
        self._below(c, w, h, up, words, keys, self.start_a)

    def _below(self, c, w: float, h: float, up: bool, words: str, keys: list, a: float, sub: str = "") -> None:
        """Words under the wall: a line, and below it keys or a second line."""
        more = bool(keys or sub) and not (up and not sub)
        y = h - (150 if up else 74 if more else 44)
        c.gradient(0, h - 240, w, 240, (6, 6, 8, 0), (6, 6, 8, int(190 * a)))
        c.text(words, w / 2, y, kit.fit_text(c, words, w - 60, 38, "bold", 20), (*WHITE, int(255 * a)), weight="bold", align="center", **shade(a))
        if sub:
            c.text(sub, w / 2, y + 38, 26, (*GOLD, int(255 * a)), weight="semibold", align="center", **shade(a))
        elif more and a > 0.5:
            self._keys(c, w / 2, y + 18, keys)

    @staticmethod
    def _keys(c, middle: float, y: float, keys: list) -> None:
        wide = [max(c.measure(k, 18, "semibold") + 18, 32) + 34 + c.measure(label, 20) for k, label in keys]
        x = middle - sum(wide) / 2 + 12
        for (k, label), more in zip(keys, wide, strict=True):
            kit.keycap(c, x, y, k, label, size=20, words=kit.TEXT)
            x += more

    # ------------------------------------------------------------------ the end
    def _end(self, c, W: float, H: float) -> None:
        """The run, told over the wall: what it came to, every swap of it, and the stones it took."""
        g, still = self.game, self.game.reduced_motion
        k = ease((self.end_age - 0.35) / 0.4)
        if k <= 0.0:
            return
        x, y, w, h = self.panel()
        narrow = W < 1000
        c.rect(0, 0, W, H, (6, 6, 8, int(96 * k)))
        c.gradient(0, y - 160, W, H - y + 160, (6, 6, 8, 0), (6, 6, 8, int(200 * k)))
        with c.transform((0, 0 if still else 36 * (1 - k))):
            kit.glass(c, x, y, w, h, radius=26, fill=(17, 15, 17, int(232 * k)), border=(255, 240, 215, int(44 * k)))
            if k < 0.6:
                return
            pad = 28 if narrow else 40
            left = w - 2 * pad if narrow else TOLD
            c.text(self.title, x + pad, y + 56, 36, GOLD if self.beaten else WHITE, weight="bold")
            up = 1.0 if still else ease((self.end_age - 0.6) / 0.9)
            c.text(f"{round(g.points * up):,}", x + pad - 3, y + 136, 84, WHITE, weight="bold")
            if self.beaten:
                words = f"{g.points - self.best:,} more than before"
            elif self.best:
                words = f"{self.best - g.points:,} below your best" if g.points < self.best else "The same as your best"
            else:
                words = f"Your first run in {g.mode}"
            c.text(words, x + pad, y + 176, 24, (*WHITE, 215), weight="semibold")
            facts = [("Level", str(g.level)), ("Longest cascade", f"x{g.best_combo}"), ("Gold stones", f"{g.specials_made}")]
            if narrow:
                self._bars(c, x + pad, y + 214, left, 112)
                self._stones(c, x + pad, y + 382, left)
                self._facts(c, x + w - pad, y + 56, facts, right=True)
                at = y + 506
            else:
                self._bars(c, x + pad + left + 44, y + 40, w - 2 * pad - left - 44, 158)
                self._stones(c, x + pad + left + 44, y + 264, w - 2 * pad - left - 44)
                self._facts(c, x + pad, y + 222, facts)
                at = y + 318
            for i, line in enumerate(kit.wrap(c, self.tip, left, 22, "medium", 2)):
                c.text(line, x + pad, at + 29 * i, 22, (*GOLD, 235), weight="medium")
        if self.end_age > 0.9 and not self.buttons():
            pad_ = g.input.last_device == "gamepad"
            self._keys(c, W / 2, H - UNDER + 36, [("A", "Play again"), ("Start", "Results")] if pad_ else [("Space", "Play again"), ("Enter", "Results")])

    @staticmethod
    def _facts(c, x: float, y: float, facts: list, right: bool = False) -> None:
        if right:                                   # (one below the other, beside the score)
            for i, (name, value) in enumerate(facts):
                c.text(f"{name}  {value}", x, y + 32 * i, 22, (*WHITE, 225), weight="semibold", align="right")
            return
        for name, value in facts:
            c.text(value, x, y + 6, 30, WHITE, weight="bold")
            x += max(c.text(name, x, y + 34, 19, (*WHITE, 170), weight="medium")[2], 40) + 32

    def _bars(self, c, x: float, y: float, w: float, h: float) -> None:
        """Every swap as a bar: as high as its points, in the colours of the stones it took. A new level is written under its swap."""
        g = self.game
        rows = bars(g.turns)
        top = max((r[0] for r in rows), default=0)
        c.text("Points from each swap" if len(g.turns) <= BARS else "Points along the run", x, y + 8, 20, (*WHITE, 190), weight="semibold")
        if not top:
            c.text("No swap was made", x, y + h / 2 + 20, 24, (*WHITE, 170), weight="medium")
            return
        step = min(34.0, w / len(rows))
        base, high = y + h, h - 52
        if self.run[1] != (at := (x, y, w, c.scale)):
            self.run = Strokes(), at
            with c.record(self.run[0]):
                for i, (points, kinds, _level) in enumerate(rows):
                    tall, foot = max(4.0, high * points / top), base
                    for kind, n in enumerate(kinds):
                        if n:
                            part = tall * n / sum(kinds)
                            foot -= part
                            ink = [int(232 * v ** (1 / 2.2)) for v in art3d.COLOURS[kind]]
                            c.rect(x + i * step, foot, step * 0.74, part, (*ink, 255), radius=min(2.0, part / 2))
        grown = 1.0 if g.reduced_motion else min(1.0, max(0.0, (self.end_age - 0.6) / 1.1))
        c.rect(x, base + 3, w, 1.5, (255, 255, 255, 46))
        c.replay(self.run[0], round(self.run[0].count * grown))
        if grown < 1.0:
            return
        best = max(range(len(rows)), key=lambda i: rows[i][0])
        words = f"+{top:,}"
        half = c.measure(words, 22, "bold") / 2
        c.text(words, min(x + w - half, max(x + half, x + (best + 0.37) * step)), base - high - 10, 22, WHITE, weight="bold", align="center")
        end = -99.0
        for i, (_points, _kinds, level) in enumerate(rows):
            at = x + (i + 0.37) * step
            if level and at - end > 74 and at < x + w - 26:
                at = max(at, x + 32)
                c.text(f"Level {level}", at, base + 25, 18, GOLD, weight="semibold", align="center")
                end = at

    def _stones(self, c, x: float, y: float, w: float) -> None:
        """How many stones of each kind were taken."""
        step = w / B.KINDS
        for kind in range(B.KINDS):
            n = sum(t[1][kind] for t in self.game.turns)
            size = min(52.0, step * 0.5)
            c.image(self.pictures.of[kind], x + kind * step, y, size, size)
            c.text(f"{n:,}", x + kind * step + size + 8, y + size / 2, 24 if step > 90 else 20, WHITE, weight="bold", anchor="middle")
        c.text(f"{self.game.cleared:,} stone{'s' * (self.game.cleared != 1)} cleared", x, y + 78, 20, (*WHITE, 190), weight="semibold")
