"""Hex Pulse's interface in the engine window, in UI pixels (1080 tall).

The middle of the picture belongs to the game, so everything here keeps to the edges. Before the first key: the five places
as pictures on the left, what the chosen one asks on the right. While flying: the time and the way through the places on the
left, the best and the close calls on the right. After the end: a panel with the way this run went. The HUD only reads the
game's state; moments it should react to arrive through ``event``.
"""

from __future__ import annotations

import math

from pathlib import Path

from ...engine import textures
from ...shell import kit
from ...shell.brand import FONT
from . import signs3d
from .game import PALETTE
from .render import SECTOR
from .track import HINTS, NAMES, PLACES

MARGIN = 56.0
GOLD = (255, 206, 92)
WHITE = (255, 255, 255)
SHADE = (0, 2, 12, (0, 0, 0, 170))       # under words that lie on the picture
FOLDER = Path(__file__).resolve().parents[2] / "assets" / "places" / "hex_pulse"
TILE = (216.0, 104.0)                    # a place's picture before the start, and
CHOSEN = (268.0, 136.0)                  # the chosen one
STRIP = 72.0                             # how high the way through the places is, in the panel at the end
GAP = 34.0                               # between two numbers in the panel at the end
LOW = 104.0                              # the foot of the picture under that panel: its buttons, and trophy notices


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
    elif best is not None and best >= 10.0 and best - t < 3.0:
        title = "So close"
    else:
        title = "Caught"
    if t < 5.0:
        tip = "Look for the opening in the next ring, and be there first."
    elif gap_side is None:
        tip = "Every wall has a way through."
    elif steps == 0:
        tip = "You were at the gap. Stay off its bright edges."
    else:
        way = "right" if gap_side > 0 else "left"
        tip = f"The way out was {'one side' if steps == 1 else f'{steps} sides'} to the {way}."
    return title, tip


class Pictures:
    """A picture of each place, made by ``tools/hex_pulse_shots.py --places``."""

    def __init__(self, ctx):
        self.of = [textures.load(ctx, FOLDER / f"{name}.jpg", repeat=False) for name in PLACES]

    def draw(self, c, place: int, x: float, y: float, w: float, h: float, color=WHITE, radius: float = 0.0) -> None:
        """The middle of it, cut to ``w`` by ``h``."""
        t = self.of[place]
        k = (w / h) / (t.width / t.height)
        u, v = min(1.0, k) / 2, min(1.0, 1 / k) / 2
        c.image(t, x, y, w, h, color=color, src=(0.5 - u, 0.5 - v, 0.5 + u, 0.5 + v), radius=radius)

    def release(self) -> None:
        for t in self.of:
            t.release()


class Hud:
    def __init__(self, view, icons, pictures):
        self.view = view
        self.game = view.game
        self.icons, self.pictures = icons, pictures
        self.t = 0.0
        self.start_a = 1.0
        self.end_age = 0.0
        self.word_age = 9.0
        self.rule_t = 0.0                    # how long the drawing of a rule has been going
        self.pop = kit.Spring(0.0, 340.0)
        self.close_pop = kit.Spring(0.0, 340.0)
        self.close_age = 9.0
        self.grown = [kit.Spring(1.0 if i == self.game.first else 0.0, 260.0) for i in range(len(PLACES))]
        self.best_at_start = self.game.best
        self.beat_best = False
        self.best_age = 9.0
        self.title, self.tip = "", ""

    def event(self, kind: str, **kw) -> None:
        if kind in ("level", "place"):
            self.rule_t = 0.0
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
        self.rule_t += dt
        for i, s in enumerate(self.grown):
            s.target = 1.0 if i == g.first else 0.0
        for s in (self.pop, self.close_pop, *self.grown):
            s.update(dt)
        self.word_age += dt
        self.close_age += dt
        self.best_age += dt
        self.start_a += ((0.0 if g.started else 1.0) - self.start_a) * min(1.0, dt * 9)
        self.end_age = self.end_age + dt if g.dead else 0.0
        if not self.beat_best and self.best_at_start is not None and g.t > self.best_at_start > 0:
            self.beat_best, self.best_age = True, 0.0
            self.pop.velocity += 6.0

    # ------------------------------------------------------------------ where things are
    @property
    def narrow(self) -> bool:
        return self.view.ui_size[0] < 1300

    def tiles(self) -> list[tuple[float, float, float, float]]:
        """The pictures of the places before the start, from the first at the top: x, y, width and height."""
        k = 0.68 if self.narrow else 1.0
        sizes = [tuple((a + (b - a) * s.value) * k for a, b in zip(TILE, CHOSEN, strict=True)) for s in self.grown]
        y = self.view.ui_size[1] / 2 - (sum(h for _w, h in sizes) + 14 * 4) / 2
        out = []
        for w, h in sizes:
            out.append((MARGIN, y, w, h))
            y += h + 14
        return out

    def panel(self) -> tuple[float, float, float, float]:
        """The panel after the end: x, y, width and height."""
        W, H = self.view.ui_size
        w, h = min(1180.0, W - 2 * MARGIN), 318.0
        return W / 2 - w / 2, H - LOW - h, w, h

    def buttons(self) -> dict:
        """What can be clicked or tapped under that panel: x, y, width and height."""
        W, H = self.view.ui_size
        return {"again": (W / 2 - 222, H - LOW + 22, 236, 58), "results": (W / 2 + 32, H - LOW + 22, 190, 58)}

    def pause_at(self) -> tuple[float, float, float]:
        """The pause button a touch screen gets: its middle and radius."""
        return self.view.ui_size[0] - MARGIN - 34, MARGIN + 34, 34.0

    def at(self, pos):
        """What of the interface is there: a place's number, ``again``, ``results``, ``pause``, or None. A place that has not
        been reached yet is something too, so that a tap on it does not start the game."""
        g = self.game
        x, y = pos
        inside = lambda r: r[0] <= x <= r[0] + r[2] and r[1] <= y <= r[1] + r[3]  # noqa: E731
        if g.dead:
            return next((k for k, r in self.buttons().items() if inside(r)), None) if self._pointed and self.end_age > 0.6 else None
        if g.input.last_device == "touch" and math.dist(pos, self.pause_at()[:2]) <= self.pause_at()[2] + 10:
            return "pause"
        if not g.started and g.daily is None:
            return next((i for i, r in enumerate(self.tiles()) if inside(r)), None)
        return None

    @property
    def _pointed(self) -> bool:
        return self.game.input.last_device in ("touch", "mouse")

    # ------------------------------------------------------------------ frame
    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        g = self.game
        c = gfx.begin_ui(FONT)
        W, H = gfx.ui_size
        accent = tuple(PALETTE[self.view.stage][:3])
        away = 1.0 - _ease(self.end_age / 0.35) if g.dead else 1.0      # the corners make way for the end
        for x in (0, W):                                                # and lie on a little shade, whatever is behind them
            c.glow(x, 0, 520, (0, 0, 0, int(165 * away)), softness=500)
        self._time(c, accent, away * (1 - self.start_a))
        self._right(c, W, accent, away)
        self._word(c, W, H, accent)
        self._start(c, W, H, accent)
        self._sides(c, W, H)
        self._end(c, W, H)
        if g.input.last_device == "touch" and away > 0.02:
            x, y, r = self.pause_at()
            c.circle(x, y, r, (0, 0, 0, int(110 * away)), border=1.2, border_color=(255, 255, 255, int(60 * away)))
            self.icons.draw(c, "pause", x, y, r * 0.95, kit.alpha(kit.TEXT, away))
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
        shade = (0, 3, 16, (0, 0, 0, int(150 * a)))
        x = MARGIN
        c.text(whole, x, 132, size, (*col, on), weight="bold", shadow=shade)
        x += c.measure(whole, size, "bold") + 4
        c.text(f".{tenth}", x, 132, 52 * big, (*col, int(190 * a)), weight="bold", shadow=shade)
        c.text(NAMES[self.view.stage], MARGIN + 3, 174, 26, (*kit.TEXT, on), weight="semibold", shadow=shade)
        # the way through the five places: behind you, here, and still to come
        done = 1 - g.fall / (g.track.end - g.track.start)
        for i in range(len(PLACES)):
            x = MARGIN + 3 + i * 42
            c.rect(x, 192, 36, 5, (255, 255, 255, int(70 * a)), radius=2.5)
            k = 1.0 if i < g.stage else max(0.0, min(1.0, done)) if i == g.stage else 0.0
            if k * 36 >= 5:
                c.rect(x, 192, 36 * k, 5, (*PALETTE[i][:3], on), radius=2.5)

    def _right(self, c, W: float, accent, a: float) -> None:
        g = self.game
        if a < 0.02:
            return
        on, dim = int(255 * a), int(225 * a)
        x = W - MARGIN - (90 if g.input.last_device == "touch" else 0)
        shade = (0, 2, 12, (0, 0, 0, int(150 * a)))
        best = self.best_at_start
        word = "Today's best" if g.daily is not None else "Best"
        if self.beat_best:
            k = 1.0 + 0.12 * max(0.0, 1.0 - self.best_age / 0.4)
            c.text("New best", x, 92, 30 * k, (*GOLD, on), weight="bold", align="right", shadow=shade)
        elif best is not None:
            c.text(f"{best:.1f}", x, 92, 34, (*kit.TEXT, on), weight="bold", align="right", shadow=shade)
            c.text(word, x - c.measure(f"{best:.1f}", 34, "bold") - 12, 92, 24, (*kit.TEXT, dim), align="right", shadow=shade)
            if g.started and best > 1:                          # how near it is, once it comes into reach
                k = max(0.0, min(1.0, g.t / best))
                c.rect(x - 150, 108, 150, 4, (255, 255, 255, int(70 * a)), radius=2)
                c.rect(x - 150, 108, 150 * k, 4, (*accent, on), radius=2)
        if g.close_calls:
            s = 1.0 + 0.16 * max(0.0, self.close_pop.value)
            hot = max(0.0, 1.0 - self.close_age / 0.5)
            col = kit.mix(kit.TEXT, GOLD, hot)
            n = f"{g.close_calls}"
            c.text(n, x, 156, 34 * s, (*col, on), weight="bold", align="right", shadow=shade)
            c.text("Close call" if g.close_calls == 1 else "Close calls", x - c.measure(n, 34 * s, "bold") - 12, 156, 24, (*kit.TEXT, dim), align="right", shadow=shade)
            if g.close_run > 1:
                c.text(f"{g.close_run} in a row", x, 192, 24, (*GOLD, on), weight="semibold", align="right", shadow=shade)

    def _word(self, c, W: float, H: float, accent) -> None:
        """The new place and what it asks, at the foot of the picture, and the drawing of it at the side: nothing solid lies
        over the floor, where walls are coming."""
        g = self.game
        if g.dead or self.word_age > 3.2:
            return
        a = min(1.0, self.word_age / 0.12) * min(1.0, (3.2 - self.word_age) / 0.4)
        up = 0.0 if g.reduced_motion else 18 * (1 - _ease(self.word_age / 0.3))
        on, y = int(255 * a), H - 112 + up
        shade = (0, 4, 18, (0, 0, 0, int(225 * a)))
        c.text(NAMES[g.stage], W / 2, y, 54, (*kit.TEXT, on), weight="bold", align="center", shadow=shade)
        c.text(HINTS[g.stage], W / 2, y + 44, 28, (*kit.TEXT, on), weight="semibold", align="center", shadow=shade)
        if not self.narrow:                                 # a narrow window has no room beside the floor
            size, x = 96.0, W - MARGIN - 236.0
            kit.glass(c, x, H / 2 - 118, 236, 236, fill=(10, 11, 18, int(176 * a)), border=(255, 255, 255, int(30 * a)), shadow=0.6 * a)
            signs3d.rule(c, x + 118, H / 2, size, g.stage, self.rule_t, accent, a, g.reduced_motion)

    # ------------------------------------------------------------------ before the start
    def _start(self, c, W: float, H: float, accent) -> None:
        g, a = self.game, self.start_a
        if a < 0.02:
            return
        on = int(255 * a)
        slide = 0.0 if g.reduced_motion else 40 * (1 - a)
        shade = (0, 3, 16, (0, 0, 0, int(170 * a)))
        if g.daily is None:
            c.gradient(0, 0, 420, H, (0, 0, 0, int(150 * a)), (0, 0, 0, 0), angle=0.0)
        c.text("Today's challenge" if g.daily is not None else g.mode or "Normal", MARGIN, 96, 44, (*kit.TEXT, on), weight="bold", shadow=shade)
        c.text("The same walls for everybody" if g.daily is not None else "Fly round the core. Be in the gap.", MARGIN + 2, 134, 24, (*kit.TEXT, int(215 * a)), shadow=shade)
        if g.daily is None:
            for i, (x, y, w, h) in enumerate(self.tiles()):
                self._tile(c, i, x - slide, y, w, h, a)
        self._card(c, W, H, accent, a, slide)
        keys, line = prompt(g.input.last_device)
        if g.reached and g.daily is None:
            if keys and not self._pointed:
                keys = [keys[0], ("Up / down" if g.input.last_device == "gamepad" else "↑ ↓", "Begin in another place"), *keys[1:]]
        y = H - 150 + 24 * (1 - a)
        c.gradient(0, H - 330, W, 330, (0, 0, 0, 0), (0, 0, 0, int(225 * a)))
        beat = 0.0 if g.reduced_motion else g.pulse
        c.text(line, W / 2, y, 46, (*kit.TEXT, int(on * (0.82 + 0.18 * beat))), weight="bold", align="center", shadow=shade)
        if keys and a > 0.5:
            size = 20
            widths = [max(c.measure(k, 18, "semibold") + 18, 32) + 36 + c.measure(label, size) for k, label in keys]
            x = W / 2 - sum(widths) / 2 + 13
            for (k, label), w in zip(keys, widths, strict=True):
                kit.keycap(c, x, y + 40, k, label, size=size)
                x += w

    def _tile(self, c, i: int, x: float, y: float, w: float, h: float, a: float) -> None:
        g = self.game
        k, on = max(0.0, min(1.0, self.grown[i].value)), int(255 * a)
        size = (21 + 5 * k) * (0.76 if self.narrow else 1.0)
        c.shadow(x, y, w, h, radius=16, blur=24, color=(0, 0, 0, int(130 * a)))
        if i > g.reached:                                       # still to be found
            self.pictures.draw(c, i, x, y, w, h, (44, 46, 58, on), 16)
            c.rect(x, y, w, h, (8, 9, 16, int(150 * a)), radius=16, border=1.2, border_color=(255, 255, 255, int(40 * a)))
            nxt = i == g.reached + 1
            self.icons.draw(c, "lock", x + w / 2, y + h * (0.36 if nxt else 0.5), size * 1.3, (*kit.TEXT, int((220 if nxt else 120) * a)))
            if nxt:
                words = f"Get past {NAMES[i - 1]}"
                c.text(words, x + w / 2, y + h * 0.78, kit.fit_text(c, words, w - 20, size * 0.88, "semibold", 13), (*kit.TEXT, int(230 * a)), weight="semibold", align="center")
            return
        tone = 150 + 105 * k
        self.pictures.draw(c, i, x, y, w, h, (tone, tone, tone, on), 16)
        c.gradient(x, y + h * 0.4, w, h * 0.6, (0, 0, 0, 0), (0, 0, 0, int(210 * a)), radius=16)
        c.text(NAMES[i], x + 14, y + h - 15, kit.fit_text(c, NAMES[i], w - 28, size, "bold", 13), (*kit.TEXT, on), weight="bold")
        c.rect(x, y, w, h, (0, 0, 0, 0), radius=16, border=1.2 + 2.2 * k, border_color=(*kit.mix((255, 255, 255), PALETTE[i][:3], k), int((60 + 195 * k) * a)))

    def _card(self, c, W: float, H: float, accent, a: float, slide: float) -> None:
        """What the chosen place asks."""
        g = self.game
        w, size = (196.0, 66.0) if self.narrow else (292.0, 96.0)
        lines = kit.wrap(c, HINTS[g.stage], w - 40, 19 if self.narrow else 24)
        head = 22 if self.narrow else 28
        h = 2 * size + 100 + len(lines) * head * 1.12
        x, y = W - MARGIN - w + slide, H / 2 - h / 2
        kit.glass(c, x, y, w, h, fill=(10, 11, 18, int(176 * a)), border=(255, 255, 255, int(30 * a)), shadow=0.6 * a)
        signs3d.rule(c, x + w / 2, y + 28 + size, size, g.stage, self.rule_t, accent, a, g.reduced_motion)
        y += 2 * size + 66
        c.text(NAMES[g.stage], x + w / 2, y, kit.fit_text(c, NAMES[g.stage], w - 32, head, "bold", 14), (*accent, int(255 * a)), weight="bold", align="center")
        for line in lines:
            y += head * 1.12
            c.text(line, x + w / 2, y, 19 if self.narrow else 24, (*kit.TEXT, int(235 * a)), align="center")

    def _sides(self, c, W: float, H: float) -> None:
        """Touch and mouse: which side is held, and before the start where to hold."""
        g = self.game
        if g.dead or not self._pointed:
            return
        a = self.start_a                                        # before the start they stand beside the line that says so
        beside = c.measure(prompt(g.input.last_device)[1], 46, "bold") / 2 + 60
        for side, press in ((-1, g.press_l), (1, g.press_r)):
            if a > 0.02:
                kit.chevron(c, W / 2 + side * beside, H - 166 + 24 * (1 - a), 40, side, (*kit.TEXT, int(220 * a)), 5.0)
            if press * (1 - a) > 0.02:
                kit.chevron(c, W / 2 + side * (W / 2 - 84), H / 2, 54, side, (*kit.TEXT, int(190 * press * (1 - a))), 6.0)

    # ------------------------------------------------------------------ after the end
    def _end(self, c, W: float, H: float) -> None:
        g = self.game
        if not g.dead:
            return
        a = _ease((self.end_age - 0.18) / 0.35)
        if a <= 0:
            return
        still, on = g.reduced_motion, int(255 * a)
        x, y, w, h = self.panel()
        y += 0.0 if still else 40 * (1 - a)
        c.gradient(0, H - 560, W, 560, (0, 0, 0, 0), (0, 0, 0, int(200 * a)))
        kit.glass(c, x, y, w, h, fill=(12, 13, 20, int(214 * a)), border=(255, 255, 255, int(34 * a)), shadow=a)
        run = 1.0 if still else _ease((self.end_age - 0.35) / 0.9)          # the time counts up as the way is drawn
        gold = self.title == "New best"
        px, right = x + 40, x + w - 40
        whole, tenth = f"{g.t * run:.1f}".split(".")
        room = c.measure(f"{int(g.t)}", 96, "bold") + c.measure(".0", 46, "bold")
        tx = px + c.measure(whole, 96, "bold") + 3
        c.text(whole, px, y + 104, 96, (*kit.TEXT, on), weight="bold")
        c.text(f".{tenth}", tx, y + 104, 46, (*kit.TEXT, int(190 * a)), weight="bold")
        c.text("seconds", px + 3, y + 134, 20, (*kit.DIM, on))
        tx = px + max(room, 128) + 36
        fx = right
        for n, label, dot, fw in reversed(self.facts(c, right - tx)):
            c.text(f"{n}", fx - fw, y + 74, 36, (*kit.TEXT, on), weight="bold")
            c.text(label, fx - fw, y + 104, 19, (*kit.DIM, on))
            if dot:
                c.circle(fx - fw + c.measure(f"{n}", 36, "bold") + 14, y + 62, 4.5, (*dot, on))
            fx -= fw + GAP
        c.text(self.title, tx, y + 74, 46, (*(GOLD if gold else kit.TEXT), on), weight="bold")
        for i, line in enumerate(kit.wrap(c, self.tip, fx - tx, 22, lines=2)):
            c.text(line, tx, y + 108 + i * 27, 22, (*kit.TEXT, int(215 * a)))
        self._way(c, px, y + 186, right - px, run, a)
        self._ways_on(c, W, H, a)

    def facts(self, c, room: float) -> list[tuple]:
        """What there is to count: number, word, the colour of its dots over the strip, width. As many as leave the title and
        the tip their place in ``room``."""
        g = self.game
        ice = sum(kind == "break" for _t, kind in g.marks)
        out = [(g.walls, "Wall" if g.walls == 1 else "Walls", None), (g.close_calls, "Close call" if g.close_calls == 1 else "Close calls", GOLD)]
        if ice:
            out.append((ice, "Ice broken", PALETTE[2][:3]))
        if g.best_run > 1:
            out.append((g.best_run, "In a row", None))
        out = [(n, label, dot, max(c.measure(f"{n}", 36, "bold") + (20 if dot else 0), c.measure(label, 19))) for n, label, dot in out]
        while sum(f[3] + GAP for f in out) > room - max(c.measure(self.title, 46, "bold"), 250):
            out.pop()
        return out

    def _way(self, c, x: float, y: float, w: float, run: float, a: float) -> None:
        """The run as a strip: the places by the time spent in them, a gold light over it for every close call, a pale one for ice
        that broke, and a flag where the best so far ended."""
        g = self.game
        best = self.best_at_start or 0.0
        whole = max(g.t, best, 1.0)
        at = lambda t: x + w * min(1.0, t / whole)  # noqa: E731
        now = g.t * run
        c.rect(x, y, w, STRIP, (255, 255, 255, int(16 * a)), radius=10)
        ends = [t for _p, t in g.visits[1:]] + [g.t]
        for (place, t0), t1 in zip(g.visits, ends, strict=True):
            if now <= t0:
                break
            x0, x1 = at(t0) + (2 if t0 else 0), at(min(t1, now))
            if x1 - x0 < 1:
                continue
            # the whole piece's picture, uncovered from the left
            full = max(1.0, at(t1) - x0)
            with c.clip(x0, y, x1 - x0, STRIP + 40):
                self.pictures.draw(c, place, x0, y, full, STRIP, (*WHITE, int(255 * a)), 10 if full > 24 else 2)
                if c.measure(NAMES[place], 18, "semibold") < full - 8:
                    c.text(NAMES[place], x0 + 4, y + STRIP + 25, 18, (*PALETTE[place][:3], int(255 * a)), weight="semibold")
        for t, kind in g.marks:
            if t <= now:
                c.circle(at(t), y - 12, 4.5, (*(GOLD if kind == "close" else PALETTE[2][:3]), int(255 * a)))
        if best > 0:
            bx = at(best)
            c.rect(bx - 1.5, y - 10, 3, STRIP + 16, (*kit.TEXT, int(255 * a)), radius=1.5)
            words = f"Best so far {best:.1f}" if self.beat_best else f"Best {best:.1f}"
            tw = c.measure(words, 18, "semibold")
            tx = max(x + tw, min(x + w, bx + tw / 2))
            c.rect(tx - tw - 6, y - 40, tw + 12, 26, (12, 13, 20, int(235 * a)), radius=6)
            c.text(words, tx, y - 21, 18, (*kit.TEXT, int(255 * a)), weight="semibold", align="right")

    def _ways_on(self, c, W: float, H: float, a: float) -> None:
        if self._pointed:
            for (key, r), icon in zip(self.buttons().items(), ("restart", None), strict=True):
                hover = 1.0 if self.at(self.game.input.mouse_pos) == key else 0.0
                kit.pill(c, self.icons, *r, "Fly again" if key == "again" else "Results", icon=icon, primary=key == "again", hover=hover)
            return
        pad = self.game.input.last_device == "gamepad"
        keys = [("View" if pad else "R", "Fly again"), ("A" if pad else "Enter", "Results")]
        widths = [max(c.measure(k, 22, "semibold") + 18, 36) + 36 + c.measure(label, 24) for k, label in keys]
        x = W / 2 - sum(widths) / 2 + 13
        if a > 0.5:
            for (k, label), w in zip(keys, widths, strict=True):
                kit.keycap(c, x, H - LOW + 30, k, label, size=24, words=kit.TEXT)
                x += w
