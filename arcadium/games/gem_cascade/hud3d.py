"""Gem Cascade's interface in the engine window, in UI pixels (1080 tall): numbers in the corners, buttons below them, and nothing
but short words on the board itself."""

from __future__ import annotations

import math

from ...shell import kit
from ...shell.brand import FONT
from . import art3d
from . import game as rules

WHITE, GOLD, LOW = (255, 250, 240), (255, 214, 140), (255, 128, 92)


def shade(a: float = 1.0) -> dict:
    return dict(shadow=(0, 2, 12, (0, 0, 0, int(200 * a))))


def invitation(device: str) -> tuple[str, list]:
    """How the device in use swaps two stones, and its keys."""
    if device == "gamepad":
        return "Swap two stones to start", [("D-pad", "Move"), ("A", "Pick up")]
    if device == "keyboard":
        return "Swap two stones to start", [("Arrows", "Move"), ("Enter", "Pick up"), ("H", "Hint")]
    return ("Swipe" if device == "touch" else "Drag") + " a stone onto its neighbour to start", []


class Hud:
    def __init__(self, view, icons):
        self.view, self.game, self.icons = view, view.game, icons
        self.best = self.game.best                  # before this run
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

    def buttons(self) -> dict:
        """What can be clicked or tapped: x, y, width and height."""
        w, h = self.view.ui_size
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
        """What of the interface is there: ``hint``, ``finish``, ``pause`` or None."""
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
        self._corners(c, w, x, y, up)
        if self.start_a > 0.02 and g.phase in ("intro", "idle"):
            self._start(c, w, h, up)
        self._buttons(c)
        self._words(c)
        c.end()

    def _corners(self, c, w: float, x: float, y: float, up: bool) -> None:
        g = self.game
        swell = 1.0 if g.reduced_motion else 1.0 + 0.10 * self.pop
        beaten = self.best is not None and g.points > self.best > 0
        c.text(f"{int(g.shown):,}", x, y, 64, GOLD if beaten else WHITE, weight="bold", **shade())
        level = c.text(f"Level {g.level}", x + 2, y + 40, 26 * swell, GOLD if self.pop > 0.1 else WHITE, weight="bold", **shade())[2]
        at = (x + 14 + level, y + 40) if up else (x + 2, y + 70)      # (beside it where the wall begins right below)
        c.text(f"Next at {rules.goal(g.level):,}", *at, 22, (*WHITE, 215), weight="semibold", **shade())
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
        if g.phase == "end":
            return
        on = self.at(g.input.mouse_pos) if g.input.last_device == "mouse" else None
        key = {"hint": "H", "finish": "C"} if g.input.last_device == "keyboard" else {}
        for name, (x, y, w, h) in self.buttons().items():
            c.rect(x, y, w, h, (14, 12, 14, 130), radius=h / 2)
            kit.pill(c, self.icons, x, y, w, h, {"hint": "Hint", "finish": "Finish"}.get(name, ""), icon={"hint": "bulb", "finish": "flag"}.get(name, name), hover=float(on == name), size=24)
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
        g, a = self.game, self.start_a
        words, keys = invitation(g.input.last_device)
        y = h - (150 if up else 74 if keys else 44)
        size = kit.fit_text(c, words, w - 60, 38, "bold", 20)
        c.gradient(0, h - 240, w, 240, (6, 6, 8, 0), (6, 6, 8, int(190 * a)))
        c.text(words, w / 2, y, size, (*WHITE, int(255 * a)), weight="bold", align="center", **shade(a))
        if keys and not up and a > 0.5:
            wide = [max(c.measure(k, 18, "semibold") + 18, 32) + 34 + c.measure(label, 20) for k, label in keys]
            x = w / 2 - sum(wide) / 2 + 12
            for (k, label), more in zip(keys, wide, strict=True):
                kit.keycap(c, x, y + 18, k, label, size=20, words=kit.TEXT)
                x += more
