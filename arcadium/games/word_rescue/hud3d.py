"""Word Rescue's HUD in the engine window, in UI pixels (1080 tall): a strip along the top, and the figures that rise off
the word.

Most of what the classic window draws as panels is on the desk instead: the balloons left, the letters tried, the hints
and the kind of word. The HUD only reads the game's state; moments it should react to arrive through ``event``.
"""

from __future__ import annotations

import math

from ...shell import kit
from . import words

AMBER, RED, GREEN = (255, 190, 96), (255, 92, 112), (112, 228, 158)
MARGIN = 92.0                   # from the edge of a 16:9 picture
ROW = 82.0                      # the figures' base line
NIGHT = (18, 11, 16)


def _fade(age: float, life: float) -> float:
    return max(0.0, min(1.0, (life - age) * 2.5 / life, age / 0.08))


class Hud:
    def __init__(self, view, host):
        self.view = view
        self.game = view.game
        self.icons = host.shared("icons")
        self.t = 0.0
        self.score = 0.0
        self.pop = kit.Spring(0.0, 260.0)
        self.life_age, self.life_way = 9.0, 0           # seconds since a life went (-1) or came back (+1)
        self.notes: list = []                           # [x, y, text, colour, size, age, life, rise]
        self.start_a = 1.0
        self.gain = 0                                   # what the last word brought

    # ------------------------------------------------------------------ moments
    def note(self, at, text: str, colour, size: float, life: float = 1.2, rise: float = 40.0) -> None:
        """A figure that rises from ``at`` (UI pixels) and fades."""
        self.notes = [*self.notes[-7:], [at[0], at[1], text, colour, size, 0.0, life, rise]]

    def event(self, kind: str, **kw) -> None:
        v = self.view
        if kind == "solved":
            x, y = v.project(*v.tile_top())
            self.note((x, y - 46), f"+{kw['gain']}", AMBER, 46, 1.35, 22)
            self.pop.velocity += 9.0
            self.gain = kw["gain"]
            if kw["won_back"]:
                self.life_age, self.life_way = 0.0, 1
        elif kind == "lost":
            x, y = v.project(*v.tile_top())
            self.note((x, y - 46), "Life lost", RED, 34, 1.7, 12)
            self.life_age, self.life_way = 0.0, -1
        elif kind == "hint":
            x, y = v.project(*v.tile_top(kw["index"]))
            self.note((x, y - 24), f"-{kw['cost']}", kit.TEXT, 25, 1.0, 22)

    def heart_at(self, i: int) -> tuple[float, float]:
        """The middle of life ``i``'s heart, in UI pixels."""
        W = self.view.ui_size[0]
        return W / 2 - (min(W / 2, 960) - MARGIN) + 17 + i * 44, 70.0

    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        self.score = kit.damp(self.score, g.score, 8, dt)
        self.pop.update(dt)
        self.life_age += dt
        self.start_a = kit.damp(self.start_a, 1.0 if g.guesses == 0 and g.words_solved == 0 else 0.0, 6, dt)
        for n in self.notes:
            n[5] += dt
        self.notes = [n for n in self.notes if n[5] < n[6]]

    # ------------------------------------------------------------------ drawing
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        W, _H = self.view.ui_size
        c = gfx.begin_ui()
        c.gradient(0, 0, W, 170, (12, 6, 12, 215), (12, 6, 12, 0))
        self._strip(c, W)
        for x, y, text, colour, size, age, life, rise in self.notes:
            a = _fade(age, life)
            k = 1.0 + 0.35 * max(0.0, 1.0 - age / 0.16)
            y -= rise * (1.0 - (1.0 - age / life) ** 2)
            w, h = c.measure(text, size * k, "bold") + size * 0.9, size * 1.45 * k
            c.shadow(x - w / 2, y - h / 2, w, h, radius=h / 2, blur=20, color=(0, 0, 0, int(120 * a)))
            c.rect(x - w / 2, y - h / 2, w, h, (26, 14, 20, int(228 * a)), radius=h / 2)
            c.text(text, x, y, size * k, kit.alpha(colour, a), weight="bold", align="center", anchor="middle")
        if self.start_a > 0.02:
            self._first(c)
        c.end()

    def _stat(self, c, label: str, value: str, x: float, align: str, colour=kit.TEXT) -> None:
        c.text(label, x, 40, 15, kit.DIM, weight="semibold", align=align, tracking=0.12)
        c.text(value, x, ROW, 38, colour, weight="bold", align=align)

    def _strip(self, c, W: float) -> None:
        from .game import MAX_LIVES

        g = self.game
        cx = W / 2
        half = min(cx, 960) - MARGIN                    # a narrow screen keeps everything on it
        x = cx - half
        # left: lives, words found, the run of words solved
        c.text("LIVES", x, 40, 15, kit.DIM, weight="semibold", tracking=0.12)
        for i in range(MAX_LIVES):
            on = i < g.lives
            fresh = max(0.0, 1.0 - self.life_age / 0.6) if i == (g.lives if self.life_way < 0 else g.lives - 1) else 0.0
            beat = 40 * (1.0 + 0.5 * fresh * abs(math.sin(self.life_age * 12)))
            colour = kit.mix(RED if on else kit.FAINT, RED if self.life_way < 0 else GREEN, fresh)
            self.icons.draw(c, "heart" if on else "heart_outline", *self.heart_at(i), beat, colour)
        self._stat(c, "WORDS", str(g.words_solved), x + 190, "left")
        self._stat(c, "STREAK", str(g.streak), x + 310, "left", AMBER if g.streak >= 2 else kit.TEXT)
        # middle: the score, and the best to beat
        best = g.best
        c.text("SCORE" if not best else f"SCORE   ·   BEST {best:,}", cx, 34, 15, kit.DIM, weight="semibold", align="center", tracking=0.14)
        c.text(f"{int(round(self.score)):,}", cx, 88, 52 * (1.0 + 0.16 * max(0.0, min(1.0, self.pop.value))), kit.TEXT, weight="bold",
               align="center", shadow=(0, 5, 16, (0, 0, 0, 150)))
        # right: the level, and what the word is worth as it stands
        worth = self.gain if g.state == "win" else g._value()
        self._stat(c, "THIS WORD", f"+{worth}", cx + half, "right", AMBER if worth else kit.FAINT)
        self._stat(c, "LEVEL", words.level_label(g.words_solved), cx + half - 178, "right")

    def _first(self, c) -> None:
        """Until the first guess: how to make it."""
        g, v = self.game, self.view
        text = {"gamepad": "Pick a letter with the D-pad, press A", "touch": "Tap a letter to guess it"}.get(
            g.input.last_device, "Type a letter, or click its key")
        x, y = v.pick_ui(270.0, 688.0)
        a = self.start_a
        w = c.measure(text, 23, "semibold") + 44
        c.rect(x - w / 2, y - 23, w, 46, (20, 12, 18, int(205 * a)), radius=23)
        c.text(text, x, y, 23, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")

    def loading(self, gfx, dt: float) -> None:
        """Only when the game is opened in the first moments: the desk is still being laid."""
        self.t += dt
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        c.gradient(0, 0, W, H, (40, 24, 28), NIGHT)
        c.text("WORD RESCUE", W / 2, H / 2 - 74, 22, AMBER, weight="semibold", align="center", anchor="middle", tracking=0.2)
        c.text("Opening the book", W / 2, H / 2 - 16, 64, kit.TEXT, weight="bold", align="center", anchor="middle")
        for i in range(3):
            k = 0.35 + 0.65 * max(0.0, math.sin(self.t * 5 - i * 0.8))
            c.circle(W / 2 + (i - 1) * 34, H / 2 + 74, 7, kit.alpha(AMBER, k))
        c.end()
