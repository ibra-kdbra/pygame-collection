"""Skyline Stack's interface in the engine window, in UI pixels (1080 tall).

The floors in the middle, the one number that matters, and under it the chain of perfect landings with a light for each
of the three it takes before the floors grow back. The climb on the left: the five heights and how far up the tower is.
What happened is said where it happened: over the roof.

It only reads the game's state; moments it should react to arrive through ``event``.
"""

from __future__ import annotations

import math

from ...shell import kit
from . import art3d, floor_color, rules

GOLD, CYAN, AMBER = (255, 212, 110), (150, 226, 255), (255, 190, 96)
GLASS = (14, 14, 30, 158)
MARGIN = 44.0
GAUGE, GAUGE_Y = 420.0, 330.0                        # how tall the climb is on the left, and where it begins
LAST = 60.0                                          # the floor at its top: as far as most ever get
ARRIVED = 2.6                                        # seconds the name of a new height is up
ABOVE = 176.0                                        # how far over the middle of the roof words stand: clear of the slab that comes next
BUSY = 0.35                                          # seconds the city is looked for before anybody is told to wait


def ease(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def pop(k: float) -> float:
    """0 to 1, a little too far on the way."""
    k = max(0.0, min(1.0, k)) - 1.0
    return 1.0 + 2.2 * k ** 3 + 1.2 * k ** 2


def how(device: str) -> str:
    return {"touch": "Tap to drop the floor", "gamepad": "Press A to drop the floor", "mouse": "Click to drop the floor"}.get(device, "Press Space to drop the floor")


class Note:
    """A word about something that just happened, over where it happened."""

    __slots__ = ("text", "colour", "size", "at", "age", "life", "line")

    def __init__(self, text: str, colour, size: float, at, life: float = 1.1, line: int = 0):
        self.text, self.colour, self.size, self.at, self.life, self.line = text, colour, size, at, life, line
        self.age = 0.0


class Hud:
    def __init__(self, view, host):
        self.view, self.game = view, view.game
        self.icons = host.gfx.icons
        self.t = 0.0
        self.notes: list[Note] = []
        self.shown = 0                                  # the number in the middle
        self.pulse = 9.0                                # seconds since it last went up
        self.chain, self.chain_a, self.chain_t = 0, 0.0, 9.0
        self.ready_a, self.tip_a = 0.0, 0.0
        self.place = art3d.place_at(0)
        self.arrived: list | None = None                # [name, floor, seconds]
        self.glow: list | None = None                   # a wash of colour at the end of a run: [colour, strength, seconds]
        self.waited = 0.0

    # ------------------------------------------------------------------ moments
    def event(self, kind: str, **kw) -> None:
        g = self.game
        if kind == "land":
            f = kw["floor"]
            roof = (f.c[0], (f.idx + 1) * rules.SLAB_H, f.c[1])
            self.pulse = 0.0
            if f.info.get("kind") == "perfect":
                n = kw["chain"]
                self.chain, self.chain_t = n, 0.0
                self.say("Perfect" if n < 2 else f"Perfect x{n}", GOLD, 34 + 2 * min(n, 8), roof)
                if f.info.get("grew"):
                    self.say("Floor grown", CYAN, 26, roof, line=1)
            if f.idx % 10 == 0:
                self.arrived = [f"Floor {f.idx}", "", 0.0]
            now = art3d.place_at(f.idx)
            if now is not self.place:
                self.place = now
                self.arrived = [now.name, f"FLOOR {f.idx}", 0.0]
        elif kind == "drop" and kw["drop"].kind == "miss" and g.zen:
            self.say("Missed, try again", AMBER, 32, (g.top.c[0], (g.top.idx + 1) * rules.SLAB_H, g.top.c[1]), 1.3)
        elif kind == "end":
            self.glow = [GOLD if kw["won"] else (255, 74, 64), 0.22 if kw["won"] else 0.2, 0.0]
            self.arrived = None

    def say(self, text: str, colour, size: float, at, life: float = 1.1, line: int = 0) -> None:
        """A word over the roof; what was said there before makes way. ``line``: the first or the second of two."""
        if line == 0:
            for n in self.notes:
                n.age = max(n.age, n.life - 0.12)
        self.notes = [*self.notes[-5:], Note(text, colour, size, at, life, line)]

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        g = self.game
        self.t += dt
        self.pulse += dt
        self.chain_t += dt
        self.shown = g.score
        for n in self.notes:
            n.age += dt
        self.notes = [n for n in self.notes if n.age < n.life]
        for a in (self.arrived, self.glow):
            if a is not None:
                a[2] += dt
        if self.arrived and self.arrived[2] > ARRIVED:
            self.arrived = None
        if g.combo:
            self.chain = g.combo
        self.chain_a = kit.damp(self.chain_a, float(g.combo > 0 and not g.over), 12, dt)
        self.ready_a = kit.damp(self.ready_a, float(not g.started), 9, dt)
        self.tip_a = kit.damp(self.tip_a, float(g.started and g.score < 3 and not g.over and g.hint_t < 4.5), 7, dt)

    def draw(self, gfx, dt: float) -> None:
        self.update(dt)
        W, H = self.view.ui_size
        c = gfx.begin_ui()
        self._wash(c, W, H)
        cx = W / 2
        half = min(cx, 960.0) - MARGIN                  # a wide screen keeps it all near the middle
        self._floors(c, cx)
        self._chain(c, cx)
        if W >= 900:
            self._climb(c, cx - half)
        self._corner(c, cx + half)
        self._arrival(c, cx)
        self._words(c)
        self._prompts(c, cx, H)
        c.end()

    def _wash(self, c, W: float, H: float) -> None:
        dark = self.view.dark
        if dark > 0.0:
            c.rect(0, 0, W, H, (6, 6, 16, int(255 * dark)))
        if self.glow is not None and not self.view.calm:
            colour, much, age = self.glow
            a = much * (1.0 - ease(age / 0.5))
            if a > 0.004:
                c.rect(0, 0, W, H, (*colour, int(255 * a)))

    def _shade(self) -> tuple:
        """A soft shade behind the figures, so that they read over lit windows and white cloud."""
        return (40, 24, 84, 130) if self.place.key == "clouds" else (6, 6, 24, 150)

    # ------------------------------------------------------------------ pieces
    def _floors(self, c, cx: float) -> None:
        c.shadow(cx - 110, 30, 220, 130, radius=60, blur=100, color=self._shade(), offset=(0, 0))
        k = 1.0 if self.view.calm else 1.0 + 0.16 * math.exp(-9 * self.pulse) * math.cos(min(self.pulse, 0.6) * 14)
        text = str(self.shown)
        c.text(text, cx + 3, 128, 112 * k, (0, 0, 0, 110), weight="bold", align="center")
        c.text(text, cx, 124, 112 * k, kit.TEXT, weight="bold", align="center")
        c.text("FLOOR" if self.shown == 1 else "FLOORS", cx, 160, 18, (226, 226, 240), weight="semibold", align="center", tracking=0.2)

    def _chain(self, c, cx: float) -> None:
        a = self.chain_a
        if a < 0.01 or not self.chain:
            return
        n, tilt = self.chain, math.pi / 4
        text = f"{n} perfect in a row" if n > 1 else "Perfect"
        w = c.measure(text, 22, "semibold") + 116
        y = 180 - (0.0 if self.view.calm else 10 * (1 - a))
        c.rect(cx - w / 2, y, w, 44, kit.alpha(GLASS, a), radius=22, border=1.5, border_color=(*GOLD, int(90 * a)))
        for k in range(rules.GROW_FROM):
            lit = k < n
            s = 12.0 * (1.0 if self.view.calm or k != min(n, rules.GROW_FROM) - 1 else 0.4 + 0.6 * pop(self.chain_t / 0.25))
            x = cx - w / 2 + 24 + k * 20
            c.rect(x - s / 2, y + 22 - s / 2, s, s, kit.alpha(GOLD if lit else (255, 255, 255, 50), a), radius=2.5, rotation=tilt, intensity=1.2 if lit else 1.0)
        c.text(text, cx - w / 2 + 88, y + 22, 22, kit.alpha(GOLD, a), weight="semibold", anchor="middle")

    def _climb(self, c, x: float) -> None:
        """The five heights, and where the tower is. In Zen the way ends at floor 50."""
        g = self.game
        top, tall = GAUGE_Y, GAUGE
        last = float(rules.ZEN_FLOORS) if g.zen else max(LAST, float(g.score))
        c.shadow(x - 60, top + 10, 240, tall - 20, radius=60, blur=110, color=self._shade(), offset=(0, 0))
        at = lambda f: top + tall * (1 - min(1.0, f / last))  # noqa: E731
        n = max(0.0, min(float(len(g.floors) - 1), self.view.climb)) if not g.over else float(g.score)
        c.rect(x, top, 6, tall, (255, 255, 255, 40), radius=3)
        steps = 28
        for k in range(steps):
            f0, f1 = k / steps * last, min((k + 1) / steps * last, n)
            if f0 < n:
                c.rect(x, at(f1), 6, at(f0) - at(f1) + 1, floor_color(int(f0)))
        for look in art3d.LOOKS.values():
            here = look is self.place
            c.circle(x + 3, at(look.floor), 7 if here else 5, kit.TEXT if n >= look.floor else (150, 150, 170))
            c.text(look.name, x + 24, at(look.floor), 19 if here else 16, kit.TEXT if here else (212, 212, 228, 180), weight="bold" if here else "medium", anchor="middle")
        if g.zen:
            self.icons.draw(c, "flag", x + 4, top - 26, 24, GOLD)
            c.text(f"{g.score} of {rules.ZEN_FLOORS}", x + 24, top - 26, 19, kit.TEXT, weight="semibold", anchor="middle")
        c.circle(x + 3, at(n), 10, floor_color(int(n)), intensity=1.3)
        c.ring(x + 3, at(n), 13, 2.5, kit.TEXT)

    def _corner(self, c, right: float) -> None:
        """What is being played, and the best so far."""
        g = self.game
        mode = "Daily challenge" if g.daily else g.mode or "Classic"
        c.shadow(right - 170, 34, 190, 60, radius=40, blur=80, color=self._shade(), offset=(0, 0))
        c.text(mode, right, 62, 26, kit.TEXT, weight="bold", align="right")
        if g.best is not None:
            c.text(f"Best {g.info.fmt(max(g.best, g.score), g.mode)}", right, 94, 21, (226, 226, 240), weight="medium", align="right")

    def _arrival(self, c, cx: float) -> None:
        if self.arrived is None:
            return
        name, over, age = self.arrived
        a = min(1.0, age / 0.25, (ARRIVED - age) / 0.5)
        y = 300 - (0.0 if self.view.calm else 16 * (1 - ease(age / 0.35)))
        size = 58 if over else 44
        w = c.measure(name, size, "bold")
        c.shadow(cx - w / 2, y - 40, w, 70, radius=34, blur=90, color=kit.alpha(self._shade(), a), offset=(0, 0))
        if over:
            c.text(over, cx, y - 44, 18, kit.alpha((232, 232, 244), a), weight="semibold", align="center", anchor="middle", tracking=0.24)
        c.text(name, cx, y, size, kit.alpha(kit.TEXT, a), weight="bold", align="center", anchor="middle")

    def _words(self, c) -> None:
        for n in self.notes:
            at = self.view.screen(*n.at)
            if at is None:
                continue
            k = n.age / n.life
            a = max(0.0, min(1.0, n.age / 0.07, (1.0 - k) * 3.0))
            still = self.view.calm
            size = n.size * (1.0 if still else 0.7 + 0.3 * pop(n.age / 0.2))
            y = at[1] - ABOVE + 44 * n.line - (0.0 if still else 46 * (1 - (1 - k) ** 2))
            c.text(n.text, at[0], y, size, kit.alpha(n.colour, a), weight="bold", align="center", anchor="middle", outline=0.07 * size, outline_color=(34, 20, 46, int(230 * a)),
                   shadow=(0, 2, 12, (0, 0, 0, int(170 * a))))

    def _pill(self, c, text: str, cx: float, y: float, a: float, size: float, strong: bool = False) -> None:
        if a <= 0.01:
            return
        w, h = c.measure(text, size, "semibold") + 60, size + 30
        c.rect(cx - w / 2, y - h / 2, w, h, kit.alpha(GLASS, a), radius=h / 2, border=1.2, border_color=(255, 255, 255, int(34 * a)))
        c.text(text, cx, y, size, kit.alpha(kit.TEXT if strong else (222, 222, 236), a), weight="semibold", align="center", anchor="middle")

    def _prompts(self, c, cx: float, H: float) -> None:
        g = self.game
        beat = 1.0 if self.view.calm else 0.88 + 0.12 * math.sin(self.t * 4)
        self._pill(c, how(g.input.last_device), cx, H - 122, self.ready_a * beat, 27, strong=True)
        self._pill(c, "Whatever hangs over is cut off", cx, H - 60, self.ready_a, 21)
        self._pill(c, "Zen: a miss costs nothing" if g.zen else f"{rules.GROW_FROM} perfect in a row, and the floors grow back", cx, H - 60, self.tip_a, 21)

    # ------------------------------------------------------------------ before anything can be seen
    def loading(self, gfx, dt: float) -> None:
        """The first game after the window opens waits a moment for its city."""
        self.t += dt
        self.waited += dt
        W, H = self.view.ui_size
        a = 1.0 if self.view.calm else ease((self.waited - BUSY) / 0.4)
        c = gfx.begin_ui()
        c.gradient(0, 0, W, H, (24, 22, 48), (62, 44, 78))
        # a tower that goes up while you wait: a floor of light at a time
        n = 7
        up = n if self.view.calm else (self.t * 2.2) % (n + 2)
        for k in range(n):
            on = max(0.0, min(1.0, up - k))
            w = 150 - k * 9
            y = H * 0.56 - k * 26 - (0.0 if self.view.calm else 26 * (1 - ease(on)))
            c.rect(W / 2 - w / 2, y, w, 20, kit.alpha(floor_color(k * 4), a * on), radius=3)
        c.text("Raising the city", W / 2, H * 0.56 + 84, 30, kit.alpha(kit.TEXT, a), weight="semibold", align="center", anchor="middle")
        c.end()
