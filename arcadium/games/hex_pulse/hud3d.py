"""Hex Pulse's interface in the engine window, in UI pixels (1080 tall).

The middle of the picture belongs to the game, so everything here keeps to the corners: the time on the left, the best
and the close calls on the right. How far the level is shows on the core itself. The HUD only reads the game's state;
moments it should react to arrive through ``event``.
"""

from __future__ import annotations

import math

from ...shell import kit
from ...shell.brand import FONT
from .game import PALETTE
from .render import SECTOR
from .track import HINTS, NAMES

MARGIN = 56.0
GOLD = (255, 206, 92)
WHITE = (255, 255, 255)


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def prompt(device: str) -> tuple[list, str]:
    """The keys for the device in use, and the line that invites the start."""
    if device == "gamepad":
        return [("Left stick", "Fly round the core")], "Move the stick to start"
    if device == "touch":
        return [], "Hold the left or right side to start"
    if device == "mouse":
        return [("Hold left or right side", "Fly round the core")], "Hold a side to start"
    return [("← →", "Fly round the core"), ("Esc", "Pause")], "Press ← or → to start"


def ending(game, gap_side: int | None, steps: int) -> tuple[str, str]:
    """What the end is called and what would have helped."""
    best = game.view.hud.best_at_start if game.view is not None else game.best
    t = game.t
    if best is not None and t > best:
        title = "New best"
    elif best is not None and best - t < 3.0:
        title = "So close"
    else:
        title = "Caught"
    if t < 5.0:
        tip = "Look for the dark opening in the next ring, and be there before it arrives."
    elif gap_side is None:
        tip = "Every wall has a way through."
    elif steps == 0:
        tip = "You were at the gap. Stay off its bright edges."
    else:
        way = "right" if gap_side > 0 else "left"
        tip = f"The way out was {'one side' if steps == 1 else f'{steps} sides'} to the {way}."
    return title, tip


class Hud:
    def __init__(self, view):
        self.view = view
        self.game = view.game
        self.t = 0.0
        self.start_a = 1.0
        self.end_age = 0.0
        self.word_age = 9.0
        self.pop = kit.Spring(0.0, 340.0)
        self.close_pop = kit.Spring(0.0, 340.0)
        self.close_age = 9.0
        self.best_at_start = self.game.best
        self.beat_best = False
        self.best_age = 9.0
        self.title, self.tip = "", ""

    def event(self, kind: str, **kw) -> None:
        if kind == "level":
            self.word_age = 0.0
            self.pop.velocity += 5.0
        elif kind == "close":
            self.close_pop.velocity += 6.0
            self.close_age = 0.0
        elif kind == "end":
            self.end_age = 0.0
            self.title, self.tip = ending(self.game, *self.escape())

    def escape(self) -> tuple[int | None, int]:
        """Which way the nearest gap lay (1 clockwise) and how many sides away it was."""
        g = self.game
        s = self.view.way_out()
        if s is None:
            return None, 0
        d = ((s + 0.5) * SECTOR - g.pa + math.pi) % math.tau - math.pi
        return (1 if d > 0 else -1), abs(round(d / SECTOR))

    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        for s in (self.pop, self.close_pop):
            s.update(dt)
        self.word_age += dt
        self.close_age += dt
        self.best_age += dt
        self.start_a += ((0.0 if g.started else 1.0) - self.start_a) * min(1.0, dt * 9)
        self.end_age = self.end_age + dt if g.dead else 0.0
        if not self.beat_best and self.best_at_start is not None and g.t > self.best_at_start > 0:
            self.beat_best, self.best_age = True, 0.0
            self.pop.velocity += 6.0

    # ------------------------------------------------------------------ frame
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g = self.game
        c = gfx.begin_ui(FONT)
        W, H = gfx.ui_size
        accent = tuple(PALETTE[self.view.stage][:3])
        away = 1.0 - _ease(self.end_age / 0.35) if g.dead else 1.0      # the corners make way for the end
        self._time(c, accent, away)
        self._right(c, W, accent, away)
        self._word(c, W, H, accent)
        self._start(c, W, H, accent)
        self._sides(c, W, H)
        self._end(c, W, H, accent)
        if g.flash.alpha >= 2:
            c.rect(0, 0, W, H, (*g.flash.color[:3], int(g.flash.alpha * 0.5)))
        c.end()

    def _time(self, c, accent, a: float) -> None:
        g = self.game
        if a < 0.02:
            return
        on = int(255 * a)
        big = 1.0 + 0.05 * max(0.0, self.pop.value)
        col = kit.mix(GOLD, WHITE, 0.25) if self.beat_best else kit.TEXT
        whole, tenth = f"{g.t:.1f}".split(".")
        size = 104 * big
        x = MARGIN
        c.text(whole, x, 132, size, (*col, on), weight="bold", shadow=(0, 4, 18, (0, 0, 0, int(150 * a))))
        x += c.measure(whole, size, "bold") + 4
        c.text(f".{tenth}", x, 132, 52 * big, (*col, int(190 * a)), weight="bold", shadow=(0, 4, 14, (0, 0, 0, int(150 * a))))
        c.text(NAMES[self.view.stage], MARGIN + 3, 174, 26, (*accent, on), weight="semibold")

    def _right(self, c, W: float, accent, a: float) -> None:
        g = self.game
        if a < 0.02:
            return
        on, dim = int(255 * a), int(215 * a)
        x = W - MARGIN
        best = self.best_at_start
        if self.beat_best:
            k = 1.0 + 0.12 * max(0.0, 1.0 - self.best_age / 0.4)
            c.text("New best", x, 92, 30 * k, (*GOLD, on), weight="bold", align="right")
        elif best is not None:
            c.text(f"{best:.1f}", x, 92, 34, (*kit.TEXT, on), weight="bold", align="right")
            c.text("Best", x - c.measure(f"{best:.1f}", 34, "bold") - 12, 92, 24, (*kit.DIM, dim), align="right")
            if g.started and best > 1:                          # how near it is, once it comes into reach
                k = max(0.0, min(1.0, g.t / best))
                c.rect(x - 150, 108, 150, 3, (255, 255, 255, int(46 * a)), radius=1.5)
                c.rect(x - 150, 108, 150 * k, 3, (*accent, on), radius=1.5)
        if g.close_calls:
            s = 1.0 + 0.16 * max(0.0, self.close_pop.value)
            hot = max(0.0, 1.0 - self.close_age / 0.5)
            col = kit.mix(kit.TEXT, GOLD, hot)
            n = f"{g.close_calls}"
            c.text(n, x, 156, 34 * s, (*col, on), weight="bold", align="right")
            c.text("Close call" if g.close_calls == 1 else "Close calls", x - c.measure(n, 34 * s, "bold") - 12, 156, 24, (*kit.DIM, dim), align="right")

    def _word(self, c, W: float, H: float, accent) -> None:
        """The new place and what is different there, at the foot of the picture: clear of the core and of what is coming."""
        g = self.game
        if g.dead or self.word_age > 2.6:
            return
        a = min(1.0, self.word_age / 0.12) * min(1.0, (2.6 - self.word_age) / 0.4)
        y = H - 118 + 18 * (1 - _ease(self.word_age / 0.3))
        shade = (0, 4, 18, (0, 0, 0, int(210 * a)))
        c.text(NAMES[g.stage], W / 2, y, 54, (*kit.TEXT, int(255 * a)), weight="bold", align="center", shadow=shade)
        c.text(HINTS[g.stage], W / 2, y + 44, 28, (*accent, int(255 * a)), weight="semibold", align="center", shadow=shade)

    def _start(self, c, W: float, H: float, accent) -> None:
        g, a = self.game, self.start_a
        if a < 0.02:
            return
        on = int(255 * a)
        keys, line = prompt(g.input.last_device)
        if g.reached and keys:
            keys = [keys[0], ("Up / down" if g.input.last_device == "gamepad" else "↑ ↓", "Begin in another place"), *keys[1:]]
        mode = g.mode or "Normal"
        if g.daily is not None:
            mode += "   Today's challenge"
        y = H - 232 + 24 * (1 - a)
        c.gradient(0, H - 420, W, 420, (0, 0, 0, 0), (0, 0, 0, int(225 * a)))
        c.text(mode, W / 2, y, 26, (*accent, on), weight="semibold", align="center")
        beat = 0.0 if g.reduced_motion else g.pulse
        c.text(line, W / 2, y + 54, 46, (*kit.TEXT, int(on * (0.82 + 0.18 * beat))), weight="bold", align="center")
        c.text(f"{NAMES[g.stage]}. {HINTS[g.stage]}", W / 2, y + 96, 26, (*kit.DIM, on), align="center")
        if keys and a > 0.5:
            widths = [max(c.measure(k, 18, "semibold") + 18, 32) + 36 + c.measure(label, 20) for k, label in keys]
            x = W / 2 - sum(widths) / 2 + 13
            for (k, label), w in zip(keys, widths, strict=True):
                kit.keycap(c, x, y + 124, k, label, size=20)
                x += w

    def _sides(self, c, W: float, H: float) -> None:
        """Touch and mouse: which side is held, and before the start where to hold."""
        g = self.game
        if g.dead or g.input.last_device not in ("touch", "mouse"):
            return
        for side, press in ((-1, g.press_l), (1, g.press_r)):
            idle = 0.35 * self.start_a
            a = max(idle, 0.75 * press)
            if a > 0.02:
                kit.chevron(c, W / 2 + side * (W / 2 - 84), H / 2, 54, side, (*kit.TEXT, int(255 * a)), 6.0)

    def _end(self, c, W: float, H: float, accent) -> None:
        g = self.game
        if not g.dead:
            return
        k = _ease((self.end_age - 0.18) / 0.35)
        if k <= 0:
            return
        on = int(255 * k)
        c.gradient(0, H - 480, W, 480, (0, 0, 0, 0), (0, 0, 0, int(235 * k)))
        y = H - 196 + 22 * (1 - k)
        col = GOLD if self.title == "New best" else kit.TEXT
        c.text(self.title, W / 2, y, 92, (*col, on), weight="bold", align="center")
        c.text(f"{g.t:.1f} sec   {NAMES[g.stage]}", W / 2, y + 48, 30, (*accent, on), weight="semibold", align="center")
        c.text(self.tip, W / 2, y + 96, 26, (*kit.DIM, on), align="center")
